#!/usr/bin/env bash
set -euo pipefail

if [[ $# -lt 1 || $# -gt 2 || "${1:-}" == "-h" || "${1:-}" == "--help" ]]; then
  echo "Usage: $0 <version|pkg-path> [expected-version]" >&2
  exit 1
fi

ROOT_DIR="$(cd "$(dirname "$0")/.." && pwd)"
INPUT="$1"
EXPECTED_VERSION="${2:-}"
EXPECTED_BUNDLE_IDENTIFIER="${LEAFREADER_EXPECTED_BUNDLE_IDENTIFIER:-}"
EXPECTED_EXECUTABLE_SHA256="${LEAFREADER_EXPECTED_EXECUTABLE_SHA256:-}"
EXPECTED_APP_ARCHITECTURES="${LEAFREADER_EXPECTED_APP_ARCHITECTURES:-arm64,x86_64}"
EXPECTED_INSTALLER_IDENTITY="${LEAFREADER_EXPECTED_INSTALLER_IDENTITY:-}"

if [[ -f "$INPUT" ]]; then
  PKG_PATH="$INPUT"
  if [[ -z "$EXPECTED_VERSION" ]]; then
    PKG_NAME="$(basename "$PKG_PATH")"
    EXPECTED_VERSION="$(sed -n 's/^LeafReader-\([0-9][0-9.]*\)\.pkg$/\1/p' <<< "$PKG_NAME")"
  fi
else
  EXPECTED_VERSION="$INPUT"
  PKG_PATH="$ROOT_DIR/release/$EXPECTED_VERSION/LeafReader-$EXPECTED_VERSION.pkg"
fi

if [[ -z "$EXPECTED_VERSION" ]]; then
  echo "Unable to infer expected version. Pass it as the second argument." >&2
  exit 1
fi

if [[ ! "$EXPECTED_VERSION" =~ ^[0-9]+(\.[0-9]+)+$ ]]; then
  echo "Invalid expected version: $EXPECTED_VERSION" >&2
  exit 1
fi

if [[ ! -f "$PKG_PATH" ]]; then
  echo "Release pkg not found: $PKG_PATH" >&2
  exit 1
fi

TMP_DIR="$(mktemp -d "${TMPDIR:-/tmp}/leafreader-pkg-smoke.XXXXXX")"
cleanup() {
  rm -rf "$TMP_DIR"
}
trap cleanup EXIT

echo "==> Checking package signature"
PKG_SIGNATURE_OUTPUT="$(pkgutil --check-signature "$PKG_PATH")"
if [[ -n "$EXPECTED_INSTALLER_IDENTITY" ]] && ! grep -Fq -- "$EXPECTED_INSTALLER_IDENTITY" <<< "$PKG_SIGNATURE_OUTPUT"; then
  echo "Release pkg installer identity does not match expected identity: $EXPECTED_INSTALLER_IDENTITY" >&2
  exit 1
fi
spctl --assess --type install "$PKG_PATH" >/dev/null
xcrun stapler validate "$PKG_PATH" >/dev/null

echo "==> Expanding package payload"
pkgutil --expand-full "$PKG_PATH" "$TMP_DIR/pkg"

APP_PATH="$TMP_DIR/pkg/Payload/Applications/Leaf Reader.app"
INFO_PLIST="$APP_PATH/Contents/Info.plist"
EXECUTABLE="$APP_PATH/Contents/MacOS/Leaf Reader"
ECDICT_DB="$APP_PATH/Contents/Resources/ECDICT/ecdict.db"
SPEECH_RUNTIMES="$APP_PATH/Contents/Resources/SpeechRuntimes"
SPARKLE_FRAMEWORK="$APP_PATH/Contents/Frameworks/Sparkle.framework"

[[ -d "$APP_PATH" ]] || {
  echo "Expanded app missing: $APP_PATH" >&2
  exit 1
}
[[ -f "$INFO_PLIST" ]] || {
  echo "Info.plist missing from expanded app" >&2
  exit 1
}
[[ -x "$EXECUTABLE" ]] || {
  echo "App executable missing or not executable: $EXECUTABLE" >&2
  exit 1
}
APP_ARCHS="$(lipo -archs "$EXECUTABLE")"
IFS=',' read -r -a EXPECTED_ARCH_LIST <<< "$EXPECTED_APP_ARCHITECTURES"
for expected_arch in "${EXPECTED_ARCH_LIST[@]}"; do
  [[ -n "$expected_arch" ]] || continue
  if [[ " $APP_ARCHS " != *" $expected_arch "* ]]; then
    echo "Release app executable is missing $expected_arch architecture: $APP_ARCHS" >&2
    exit 1
  fi
done

SHORT_VERSION="$(/usr/libexec/PlistBuddy -c 'Print :CFBundleShortVersionString' "$INFO_PLIST")"
BUNDLE_VERSION="$(/usr/libexec/PlistBuddy -c 'Print :CFBundleVersion' "$INFO_PLIST")"
BUNDLE_IDENTIFIER="$(/usr/libexec/PlistBuddy -c 'Print :CFBundleIdentifier' "$INFO_PLIST")"
[[ "$SHORT_VERSION" == "$EXPECTED_VERSION" ]] || {
  echo "CFBundleShortVersionString is $SHORT_VERSION, expected $EXPECTED_VERSION" >&2
  exit 1
}
[[ "$BUNDLE_VERSION" == "$EXPECTED_VERSION" ]] || {
  echo "CFBundleVersion is $BUNDLE_VERSION, expected $EXPECTED_VERSION" >&2
  exit 1
}
if [[ -n "$EXPECTED_BUNDLE_IDENTIFIER" && "$BUNDLE_IDENTIFIER" != "$EXPECTED_BUNDLE_IDENTIFIER" ]]; then
  echo "CFBundleIdentifier is $BUNDLE_IDENTIFIER, expected $EXPECTED_BUNDLE_IDENTIFIER" >&2
  exit 1
fi
if [[ -n "$EXPECTED_EXECUTABLE_SHA256" ]]; then
  EXECUTABLE_SHA256="$(shasum -a 256 "$EXECUTABLE" | awk '{print $1}')"
  [[ "$EXECUTABLE_SHA256" == "$EXPECTED_EXECUTABLE_SHA256" ]] || {
    echo "Release app executable SHA-256 is $EXECUTABLE_SHA256, expected $EXPECTED_EXECUTABLE_SHA256" >&2
    exit 1
  }
fi

echo "==> Checking bundled resources"
[[ -f "$APP_PATH/Contents/Resources/AIPrompts.json" ]] || {
  echo "AIPrompts.json missing from expanded app" >&2
  exit 1
}
[[ -f "$APP_PATH/Contents/Resources/AppIcon.icns" ]] || {
  echo "AppIcon.icns missing from expanded app" >&2
  exit 1
}
[[ -f "$ECDICT_DB" ]] || {
  echo "ECDICT database missing from expanded app" >&2
  exit 1
}
ECDICT_COUNT="$(sqlite3 "file:$ECDICT_DB?mode=ro&immutable=1" 'select count(*) from stardict;' 2>/dev/null || true)"
[[ "$ECDICT_COUNT" =~ ^[0-9]+$ && "$ECDICT_COUNT" -gt 0 ]] || {
  echo "ECDICT database has no stardict rows" >&2
  exit 1
}

for runtime in piper-tts-runtime kokoro-coreml supertonic-coreml; do
  [[ -e "$SPEECH_RUNTIMES/$runtime" ]] || {
    echo "Speech runtime missing from expanded app: $runtime" >&2
    exit 1
  }
done

[[ -d "$SPARKLE_FRAMEWORK" ]] || {
  echo "Sparkle.framework missing from expanded app" >&2
  exit 1
}
[[ -L "$SPARKLE_FRAMEWORK/Versions/Current" ]] || {
  echo "Sparkle.framework Versions/Current symlink was not preserved" >&2
  exit 1
}
for framework_link in Sparkle Resources; do
  [[ -L "$SPARKLE_FRAMEWORK/$framework_link" ]] || {
    echo "Sparkle.framework $framework_link symlink was not preserved" >&2
    exit 1
  }
done

echo "==> Checking expanded app signature"
codesign --verify --deep --strict "$APP_PATH"

PKG_SIZE="$(du -h "$PKG_PATH" | awk '{print $1}')"
APP_SIZE="$(du -sh "$APP_PATH" | awk '{print $1}')"
echo "Release pkg smoke test passed."
echo "Version: $EXPECTED_VERSION"
echo "Package: $PKG_PATH ($PKG_SIZE)"
echo "Expanded app: $APP_SIZE"
echo "App architectures: $APP_ARCHS"
echo "ECDICT rows: $ECDICT_COUNT"
