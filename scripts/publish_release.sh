#!/usr/bin/env bash
set -euo pipefail

usage() {
  echo "Usage: $0 <version> --receipt <accepted-release-receipt.json> [--with-speech-models] [--push-wiki] [--cleanup-releases[=N]] [--dry-run]" >&2
}

fail() {
  echo "Release publication failed: $*" >&2
  exit 1
}

if [[ $# -lt 1 ]]; then
  usage
  exit 1
fi

VERSION="$1"
shift
RECEIPT_PATH=""
UPLOAD_SPEECH_MODELS=0
PUSH_WIKI=0
CLEANUP_RELEASES=0
CLEANUP_KEEP=8
DRY_RUN=0

while [[ $# -gt 0 ]]; do
  case "$1" in
    --receipt)
      [[ $# -ge 2 ]] || fail "--receipt requires a path"
      RECEIPT_PATH="$2"
      shift 2
      ;;
    --receipt=*)
      RECEIPT_PATH="${1#*=}"
      shift
      ;;
    --with-speech-models)
      UPLOAD_SPEECH_MODELS=1
      shift
      ;;
    --push-wiki)
      PUSH_WIKI=1
      shift
      ;;
    --cleanup-releases)
      CLEANUP_RELEASES=1
      shift
      ;;
    --cleanup-releases=*)
      CLEANUP_RELEASES=1
      CLEANUP_KEEP="${1#*=}"
      shift
      ;;
    --dry-run)
      DRY_RUN=1
      shift
      ;;
    *)
      echo "Unknown option: $1" >&2
      usage
      exit 1
      ;;
  esac
done

ROOT_DIR="$(cd "$(dirname "$0")/.." && pwd -P)"
CHECK_SCRIPT="$ROOT_DIR/scripts/check.sh"
RECEIPT_VALIDATOR="$ROOT_DIR/scripts/validate_release_receipt.py"
SPEECH_MODEL_ASSETS=(
  "$ROOT_DIR/docs/tts/kokoro-coreml-macos-arm64.tar.gz"
  "$ROOT_DIR/docs/tts/piper-tts-macos-arm64.tar.gz"
  "$ROOT_DIR/docs/tts/supertonic-coreml-macos-arm64.tar.gz"
  "$ROOT_DIR/docs/tts/speech-models-manifest.json"
)

cd "$ROOT_DIR"

[[ "$VERSION" =~ ^[0-9]+(\.[0-9]+)+$ ]] || fail "invalid version: $VERSION"
[[ -n "$RECEIPT_PATH" ]] || fail "--receipt is required so publication can bind to reviewed acceptance"
[[ "$CLEANUP_KEEP" =~ ^[0-9]+$ && "$CLEANUP_KEEP" -ge 1 ]] || fail "--cleanup-releases keep count must be a positive integer"
[[ -x "$CHECK_SCRIPT" ]] || fail "check script not found or not executable: $CHECK_SCRIPT"
[[ -f "$RECEIPT_VALIDATOR" ]] || fail "release receipt validator not found: $RECEIPT_VALIDATOR"

VALIDATOR_ARGS=(
  "$RECEIPT_VALIDATOR"
  "$RECEIPT_PATH"
  --root "$ROOT_DIR"
  --version "$VERSION"
)
if [[ "$UPLOAD_SPEECH_MODELS" -eq 1 ]]; then
  for asset in "${SPEECH_MODEL_ASSETS[@]}"; do
    VALIDATOR_ARGS+=(--require-additional-artifact "$asset")
  done
fi

PACKAGE_PATH=""
PACKAGE_SHA256=""
PACKAGE_SIZE=""
EXPECTED_BUNDLE_IDENTIFIER=""
EXPECTED_SHORT_VERSION=""
EXPECTED_BUNDLE_VERSION=""
EXPECTED_ARCHITECTURES=""
EXPECTED_EXECUTABLE_SHA256=""
EXPECTED_INSTALLER_IDENTITY=""
SOURCE_COMMIT=""
SOURCE_BRANCH=""
SOURCE_REMOTE=""
SOURCE_REMOTE_URL=""
SOURCE_REMOTE_PUSH_URL=""
APPCAST_PATH=""
APPCAST_SHA256=""
APPCAST_SIGNATURE=""
APPCAST_LENGTH=""
APPCAST_DOWNLOAD_URL=""
GITHUB_REPOSITORY=""
TAG=""
AUTHORITY_REFERENCE=""
ADDITIONAL_ARTIFACT_PATHS=()
ADDITIONAL_ARTIFACT_SHA256S=()
ADDITIONAL_ARTIFACT_SIZES=()

while IFS=$'\t' read -r key value extra1 extra2; do
  case "$key" in
    package_path) PACKAGE_PATH="$value" ;;
    package_sha256) PACKAGE_SHA256="$value" ;;
    package_size) PACKAGE_SIZE="$value" ;;
    bundle_identifier) EXPECTED_BUNDLE_IDENTIFIER="$value" ;;
    short_version) EXPECTED_SHORT_VERSION="$value" ;;
    bundle_version) EXPECTED_BUNDLE_VERSION="$value" ;;
    architectures) EXPECTED_ARCHITECTURES="$value" ;;
    executable_sha256) EXPECTED_EXECUTABLE_SHA256="$value" ;;
    installer_identity) EXPECTED_INSTALLER_IDENTITY="$value" ;;
    source_commit) SOURCE_COMMIT="$value" ;;
    source_branch) SOURCE_BRANCH="$value" ;;
    source_remote) SOURCE_REMOTE="$value" ;;
    source_remote_url) SOURCE_REMOTE_URL="$value" ;;
    source_remote_push_url) SOURCE_REMOTE_PUSH_URL="$value" ;;
    appcast_path) APPCAST_PATH="$value" ;;
    appcast_sha256) APPCAST_SHA256="$value" ;;
    appcast_signature) APPCAST_SIGNATURE="$value" ;;
    appcast_length) APPCAST_LENGTH="$value" ;;
    appcast_download_url) APPCAST_DOWNLOAD_URL="$value" ;;
    github_repository) GITHUB_REPOSITORY="$value" ;;
    tag) TAG="$value" ;;
    authority_reference) AUTHORITY_REFERENCE="$value" ;;
    additional_artifact)
      ADDITIONAL_ARTIFACT_PATHS+=("$value")
      ADDITIONAL_ARTIFACT_SHA256S+=("$extra1")
      ADDITIONAL_ARTIFACT_SIZES+=("$extra2")
      ;;
  esac
done < <(python3 "${VALIDATOR_ARGS[@]}")

[[ -n "$PACKAGE_PATH" && -n "$PACKAGE_SHA256" && -n "$SOURCE_COMMIT" && -n "$TAG" ]] || fail "release receipt validator returned incomplete identity"

if [[ -n "$(git status --porcelain --untracked-files=all)" ]]; then
  echo "Working tree is not clean. Commit or stash current changes before publishing $VERSION." >&2
  git status --short
  exit 1
fi

CURRENT_COMMIT="$(git rev-parse HEAD)"
[[ "$CURRENT_COMMIT" == "$SOURCE_COMMIT" ]] || fail "receipt source commit is $SOURCE_COMMIT, current HEAD is $CURRENT_COMMIT"
CURRENT_BRANCH="$(git branch --show-current)"
[[ "$CURRENT_BRANCH" == "$SOURCE_BRANCH" ]] || fail "receipt source branch is $SOURCE_BRANCH, current branch is $CURRENT_BRANCH"
CURRENT_REMOTE_URL="$(git remote get-url "$SOURCE_REMOTE")"
[[ "$CURRENT_REMOTE_URL" == "$SOURCE_REMOTE_URL" ]] || fail "receipt fetch remote URL does not match $SOURCE_REMOTE"
CURRENT_REMOTE_PUSH_URL="$(git remote get-url --push "$SOURCE_REMOTE")"
[[ "$CURRENT_REMOTE_PUSH_URL" == "$SOURCE_REMOTE_PUSH_URL" ]] || fail "receipt push remote URL does not match $SOURCE_REMOTE"

case "$APPCAST_PATH" in
  "$ROOT_DIR"/*) ;;
  *) fail "appcast must be inside the accepted source tree: $APPCAST_PATH" ;;
esac
APPCAST_RELATIVE_PATH="${APPCAST_PATH#$ROOT_DIR/}"
git ls-files --error-unmatch -- "$APPCAST_RELATIVE_PATH" >/dev/null 2>&1 || fail "appcast is not tracked by Git: $APPCAST_RELATIVE_PATH"
COMMITTED_APPCAST_SHA256="$(git show "$SOURCE_COMMIT:$APPCAST_RELATIVE_PATH" | shasum -a 256 | awk '{print $1}')"
[[ "$COMMITTED_APPCAST_SHA256" == "$APPCAST_SHA256" ]] || fail "accepted source commit does not contain the receipt-bound appcast bytes"

if ! grep -q "## What's New in $VERSION" README.md; then
  fail "README.md must include release notes section: ## What's New in $VERSION"
fi

RUNTIME_ASSETS_RELEASE_TAG="$(sed -n 's/.*static let runtimeAssetsReleaseTag = "\([^"]*\)".*/\1/p' Sources/LeafReaderApp/Platform/SpeechRuntime/SpeechRuntimeModel.swift | head -1)"
[[ -n "$RUNTIME_ASSETS_RELEASE_TAG" ]] || fail "unable to read SpeechRuntimeModel.runtimeAssetsReleaseTag"
if [[ "$RUNTIME_ASSETS_RELEASE_TAG" == "$TAG" && "$UPLOAD_SPEECH_MODELS" -ne 1 ]]; then
  fail "SpeechRuntimeModel.runtimeAssetsReleaseTag points at $TAG, but --with-speech-models was not provided"
fi
if [[ "$UPLOAD_SPEECH_MODELS" -eq 1 && "$RUNTIME_ASSETS_RELEASE_TAG" != "$TAG" ]]; then
  fail "refusing to upload speech model assets to $TAG because runtimeAssetsReleaseTag is $RUNTIME_ASSETS_RELEASE_TAG"
fi

command -v gh >/dev/null 2>&1 || fail "GitHub CLI is required: gh"
gh api user >/dev/null 2>&1 || fail "GitHub CLI cannot access GitHub API"

echo "==> Running deterministic source checks"
"$CHECK_SCRIPT" --no-build
./scripts/bump_version.sh --check "$VERSION"

STAGING_DIR="$(mktemp -d "${TMPDIR:-/tmp}/leafreader-release-publish.XXXXXX")"
cleanup_staging() {
  rm -rf "$STAGING_DIR"
}
trap cleanup_staging EXIT

PACKAGE_NAME="$(basename "$PACKAGE_PATH")"
STAGED_PKG="$STAGING_DIR/$PACKAGE_NAME"
cp -p "$PACKAGE_PATH" "$STAGED_PKG"
STAGED_SHA256="$(shasum -a 256 "$STAGED_PKG" | awk '{print $1}')"
STAGED_SIZE="$(stat -f '%z' "$STAGED_PKG")"
[[ "$STAGED_SHA256" == "$PACKAGE_SHA256" ]] || fail "staged package SHA-256 changed after receipt validation"
[[ "$STAGED_SIZE" == "$PACKAGE_SIZE" ]] || fail "staged package size changed after receipt validation"
chmod a-w "$STAGED_PKG"

echo "==> Rechecking exact accepted package"
LEAFREADER_EXPECTED_BUNDLE_IDENTIFIER="$EXPECTED_BUNDLE_IDENTIFIER" \
LEAFREADER_EXPECTED_EXECUTABLE_SHA256="$EXPECTED_EXECUTABLE_SHA256" \
LEAFREADER_EXPECTED_APP_ARCHITECTURES="$EXPECTED_ARCHITECTURES" \
LEAFREADER_EXPECTED_INSTALLER_IDENTITY="$EXPECTED_INSTALLER_IDENTITY" \
  ./scripts/smoke_release_pkg.sh "$STAGED_PKG" "$VERSION"

LOCAL_TAG_SHA=""
if git show-ref --verify --quiet "refs/tags/$TAG"; then
  LOCAL_TAG_SHA="$(git rev-list -n 1 "$TAG")"
  [[ "$LOCAL_TAG_SHA" == "$SOURCE_COMMIT" ]] || fail "local tag $TAG points at $LOCAL_TAG_SHA, expected $SOURCE_COMMIT"
fi

if ! REMOTE_TAG_LINES="$(git ls-remote --tags "$SOURCE_REMOTE" "refs/tags/$TAG" "refs/tags/$TAG^{}" 2>&1)"; then
  echo "$REMOTE_TAG_LINES" >&2
  fail "unable to inspect remote tag $TAG"
fi
REMOTE_TAG_SHA="$(printf '%s\n' "$REMOTE_TAG_LINES" | awk '$2 ~ /\^\{\}$/ {print $1; exit}')"
if [[ -z "$REMOTE_TAG_SHA" ]]; then
  REMOTE_TAG_SHA="$(printf '%s\n' "$REMOTE_TAG_LINES" | awk 'NF >= 2 {print $1; exit}')"
fi
if [[ -n "$REMOTE_TAG_SHA" && "$REMOTE_TAG_SHA" != "$SOURCE_COMMIT" ]]; then
  fail "remote tag $TAG points at $REMOTE_TAG_SHA, expected $SOURCE_COMMIT"
fi

git push --dry-run "$SOURCE_REMOTE" "$SOURCE_COMMIT:refs/heads/$SOURCE_BRANCH" >/dev/null
if [[ -z "$REMOTE_TAG_SHA" ]]; then
  git push --dry-run "$SOURCE_REMOTE" "$SOURCE_COMMIT:refs/tags/$TAG" >/dev/null
fi

echo "Accepted release receipt verified."
echo "Version: $VERSION"
echo "Source: $SOURCE_COMMIT ($SOURCE_BRANCH via $SOURCE_REMOTE)"
echo "Package: $PACKAGE_PATH"
echo "SHA256: $PACKAGE_SHA256"
echo "Appcast: $APPCAST_PATH"
echo "GitHub release: $GITHUB_REPOSITORY $TAG"
echo "Publication authority: $AUTHORITY_REFERENCE"

if [[ "$DRY_RUN" -eq 1 ]]; then
  echo "Dry run complete. No tag, push, release, upload, wiki, or cleanup mutation was performed."
  exit 0
fi

if [[ -z "$LOCAL_TAG_SHA" ]]; then
  git tag "$TAG" "$SOURCE_COMMIT"
fi
if [[ -z "$REMOTE_TAG_SHA" ]]; then
  git push "$SOURCE_REMOTE" "refs/tags/$TAG:refs/tags/$TAG"
fi

RELEASE_NOTES="Leaf Reader $VERSION release.

SHA256: $PACKAGE_SHA256"
if gh release view "$TAG" --repo "$GITHUB_REPOSITORY" >/dev/null 2>&1; then
  echo "GitHub Release $TAG already exists; continuing the reviewed publication."
else
  gh release create "$TAG" --repo "$GITHUB_REPOSITORY" --verify-tag --title "Leaf Reader $VERSION" --notes "$RELEASE_NOTES"
fi
gh release edit "$TAG" --repo "$GITHUB_REPOSITORY" --title "Leaf Reader $VERSION" --notes "$RELEASE_NOTES"
gh release upload "$TAG" "$STAGED_PKG" --repo "$GITHUB_REPOSITORY" --clobber

verify_remote_asset() {
  local asset_name="$1"
  local expected_sha="$2"
  local expected_size="$3"
  local download_dir="$STAGING_DIR/download-$asset_name"
  rm -rf "$download_dir"
  mkdir -p "$download_dir"
  gh release download "$TAG" --repo "$GITHUB_REPOSITORY" --pattern "$asset_name" --dir "$download_dir" --clobber
  local downloaded="$download_dir/$asset_name"
  [[ -f "$downloaded" ]] || fail "downloaded release asset is missing: $asset_name"
  local actual_sha
  local actual_size
  actual_sha="$(shasum -a 256 "$downloaded" | awk '{print $1}')"
  actual_size="$(stat -f '%z' "$downloaded")"
  [[ "$actual_sha" == "$expected_sha" ]] || fail "uploaded asset SHA-256 mismatch for $asset_name"
  [[ "$actual_size" == "$expected_size" ]] || fail "uploaded asset size mismatch for $asset_name"
}

verify_remote_asset "$PACKAGE_NAME" "$PACKAGE_SHA256" "$PACKAGE_SIZE"

lookup_additional_artifact() {
  local requested_path="$1"
  EXPECTED_ADDITIONAL_SHA=""
  EXPECTED_ADDITIONAL_SIZE=""
  local index
  for index in "${!ADDITIONAL_ARTIFACT_PATHS[@]}"; do
    if [[ "${ADDITIONAL_ARTIFACT_PATHS[$index]}" == "$requested_path" ]]; then
      EXPECTED_ADDITIONAL_SHA="${ADDITIONAL_ARTIFACT_SHA256S[$index]}"
      EXPECTED_ADDITIONAL_SIZE="${ADDITIONAL_ARTIFACT_SIZES[$index]}"
      return 0
    fi
  done
  return 1
}

if [[ "$UPLOAD_SPEECH_MODELS" -eq 1 ]]; then
  for asset in "${SPEECH_MODEL_ASSETS[@]}"; do
    lookup_additional_artifact "$asset" || fail "accepted receipt does not contain speech asset identity: $asset"
    CURRENT_ASSET_SHA="$(shasum -a 256 "$asset" | awk '{print $1}')"
    CURRENT_ASSET_SIZE="$(stat -f '%z' "$asset")"
    [[ "$CURRENT_ASSET_SHA" == "$EXPECTED_ADDITIONAL_SHA" ]] || fail "speech asset changed after receipt validation: $asset"
    [[ "$CURRENT_ASSET_SIZE" == "$EXPECTED_ADDITIONAL_SIZE" ]] || fail "speech asset size changed after receipt validation: $asset"
    gh release upload "$TAG" "$asset" --repo "$GITHUB_REPOSITORY" --clobber
    verify_remote_asset "$(basename "$asset")" "$EXPECTED_ADDITIONAL_SHA" "$EXPECTED_ADDITIONAL_SIZE"
  done
else
  echo "Skipping speech model assets; app code points to $RUNTIME_ASSETS_RELEASE_TAG."
fi

git push "$SOURCE_REMOTE" "$SOURCE_COMMIT:refs/heads/$SOURCE_BRANCH"

if [[ "$PUSH_WIKI" -eq 1 ]]; then
  ./scripts/update_wiki.sh --push
else
  echo "Skipping GitHub Wiki push. Use --push-wiki to sync docs/wiki after publishing."
fi

if [[ "$CLEANUP_RELEASES" -eq 1 ]]; then
  ./scripts/cleanup_releases.sh --keep "$CLEANUP_KEEP" --apply
else
  ./scripts/cleanup_releases.sh --keep "$CLEANUP_KEEP"
fi

echo "Published accepted artifact for $VERSION"
echo "Release: https://github.com/$GITHUB_REPOSITORY/releases/tag/$TAG"
echo "Package: $PACKAGE_PATH"
echo "SHA256: $PACKAGE_SHA256"
