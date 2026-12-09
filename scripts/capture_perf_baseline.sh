#!/usr/bin/env bash
# Captures a performance baseline by driving the real app.
#
# The app records nothing unless LEAFVOCAB_PERF=1. This runner records cold and
# warm process phases separately, with a fresh fixture path for each pair so a
# prior user session cannot silently turn the cold phase into a cache hit.
#
# Synthetic mode captures launch, main window, PDF open, first-page display,
# and theme apply. Private mode validates representative PDF/EPUB/DOCX fixtures,
# opens all of them, pauses for the database-backed and AI surfaces, and writes
# a path-free metadata sidecar next to the aggregate report.
#
#   scripts/capture_perf_baseline.sh <fixtures-dir> [<out-basepath>]
#   scripts/capture_perf_baseline.sh --document-fixtures <pdf> <epub> <docx> [<out-basepath>]
#   scripts/capture_perf_baseline.sh --matrix-fixtures <clean-pdf> <complex-pdf> <ocr-pdf> <normal-epub> <large-epub> [<out-basepath>]
#   scripts/capture_perf_baseline.sh --interaction-fixtures <pdf> <epub> [<out-basepath>]
#   scripts/capture_perf_baseline.sh --vocabulary-preparation-manifest <manifest.json> [<out-basepath>]
#   scripts/capture_perf_baseline.sh --private-manifest <manifest.json> [<out-basepath>]
#
# <fixtures-dir> must contain small.pdf and large.pdf (see make_perf_fixtures.swift).
# The private manifest must remain uncommitted; copy docs/perf/private-fixtures.example.json.
set -euo pipefail

ROOT_DIR="$(cd "$(dirname "$0")/.." && pwd)"
APP_NAME="Leaf Vocabulary"
APP_BINARY="$ROOT_DIR/$APP_NAME.app/Contents/MacOS/$APP_NAME"
MANIFEST_TOOL="$ROOT_DIR/scripts/private_perf_fixture_manifest.swift"
PREPARATION_MANIFEST_TOOL="$ROOT_DIR/scripts/vocabulary_preparation_fixture_manifest.py"
VALIDATOR="$ROOT_DIR/scripts/validate_perf_capture.swift"
export CLANG_MODULE_CACHE_PATH="${CLANG_MODULE_CACHE_PATH:-/private/tmp/leafreader-clang-cache}"

if [[ $# -lt 1 ]]; then
  echo "usage: $0 <fixtures-dir> [<out-basepath>]" >&2
  echo "       $0 --document-fixtures <pdf> <epub> <docx> [<out-basepath>]" >&2
  echo "       $0 --matrix-fixtures <clean-pdf> <complex-pdf> <ocr-pdf> <normal-epub> <large-epub> [<out-basepath>]" >&2
  echo "       $0 --interaction-fixtures <pdf> <epub> [<out-basepath>]" >&2
  echo "       $0 --private-manifest <manifest.json> [<out-basepath>]" >&2
  echo "       $0 --vocabulary-preparation-manifest <manifest.json> [<out-basepath>]" >&2
  exit 2
fi

PRIVATE_MODE=0
DOCUMENT_MODE=0
MATRIX_MODE=0
INTERACTION_MODE=0
PREPARATION_MODE=0
FIXTURE_FILES=()
PRIVATE_MANIFEST=""
PREPARATION_MANIFEST=""
if [[ "$1" == "--vocabulary-preparation-manifest" ]]; then
  if [[ $# -lt 2 ]]; then
    echo "--vocabulary-preparation-manifest requires a manifest path" >&2
    exit 2
  fi
  PREPARATION_MODE=1
  PREPARATION_MANIFEST="$2"
  OUT_BASE="${3:-$ROOT_DIR/docs/perf/vocabulary-preparation-capture}"
  python3 "$PREPARATION_MANIFEST_TOOL" validate "$PREPARATION_MANIFEST"
  while IFS= read -r fixture; do
    FIXTURE_FILES+=("$fixture")
  done < <(python3 "$PREPARATION_MANIFEST_TOOL" paths "$PREPARATION_MANIFEST")
elif [[ "$1" == "--interaction-fixtures" ]]; then
  if [[ $# -lt 3 || ! -f "$2" || "${2##*.}" != "pdf" || ! -f "$3" || "${3##*.}" != "epub" ]]; then
    echo "--interaction-fixtures requires readable PDF and EPUB paths" >&2
    exit 2
  fi
  INTERACTION_MODE=1
  FIXTURE_FILES=("$2" "$3")
  OUT_BASE="${4:-/tmp/leafreader-interaction-performance}"
elif [[ "$1" == "--matrix-fixtures" ]]; then
  if [[ $# -lt 6 ]]; then
    echo "--matrix-fixtures requires three PDF and two EPUB paths" >&2
    exit 2
  fi
  MATRIX_MODE=1
  FIXTURE_FILES=("$2" "$3" "$4" "$5" "$6")
  EXPECTED_EXTENSIONS=(pdf pdf pdf epub epub)
  for index in 0 1 2 3 4; do
    fixture="${FIXTURE_FILES[$index]}"
    expected_extension="${EXPECTED_EXTENSIONS[$index]}"
    if [[ ! -f "$fixture" || "${fixture##*.}" != "$expected_extension" ]]; then
      echo "Matrix fixture $fixture must be a readable .$expected_extension file" >&2
      exit 2
    fi
  done
  OUT_BASE="${7:-/tmp/leafreader-performance-matrix}"
elif [[ "$1" == "--document-fixtures" ]]; then
  if [[ $# -lt 4 ]]; then
    echo "--document-fixtures requires PDF, EPUB, and DOCX paths" >&2
    exit 2
  fi
  DOCUMENT_MODE=1
  FIXTURE_FILES=("$2" "$3" "$4")
  EXPECTED_EXTENSIONS=(pdf epub docx)
  for index in 0 1 2; do
    fixture="${FIXTURE_FILES[$index]}"
    expected_extension="${EXPECTED_EXTENSIONS[$index]}"
    if [[ ! -f "$fixture" || "${fixture##*.}" != "$expected_extension" ]]; then
      echo "Document fixture $fixture must be a readable .$expected_extension file" >&2
      exit 2
    fi
  done
  OUT_BASE="${5:-/tmp/leafreader-document-baseline}"
elif [[ "$1" == "--private-manifest" ]]; then
  if [[ $# -lt 2 ]]; then
    echo "--private-manifest requires a manifest path" >&2
    exit 2
  fi
  PRIVATE_MODE=1
  PRIVATE_MANIFEST="$2"
  OUT_BASE="${3:-$ROOT_DIR/docs/perf/representative-baseline}"
  swift "$MANIFEST_TOOL" validate "$PRIVATE_MANIFEST"
  while IFS= read -r fixture; do
    FIXTURE_FILES+=("$fixture")
  done < <(swift "$MANIFEST_TOOL" paths "$PRIVATE_MANIFEST")
else
  FIXTURES_DIR="$1"
  OUT_BASE="${2:-$ROOT_DIR/docs/perf/baseline}"
  for name in small.pdf large.pdf; do
    if [[ ! -f "$FIXTURES_DIR/$name" ]]; then
      echo "Missing fixture $FIXTURES_DIR/$name — run scripts/make_perf_fixtures.swift." >&2
      exit 2
    fi
    FIXTURE_FILES+=("$FIXTURES_DIR/$name")
  done
fi

if [[ ! -x "$APP_BINARY" ]]; then
  echo "No built app at $APP_BINARY — run scripts/build_app.sh first." >&2
  exit 2
fi
mkdir -p "$(dirname "$OUT_BASE")"
OUT_DIRECTORY="$(cd "$(dirname "$OUT_BASE")" && pwd)"
OUT_BASE="$OUT_DIRECTORY/$(basename "$OUT_BASE")"
RUN_DIRECTORY="$(mktemp -d "$(dirname "$OUT_BASE")/.perf-capture.XXXXXX")"
DOCX_CACHE_ROOT="$RUN_DIRECTORY/docx-cache"
mkdir -p "$DOCX_CACHE_ROOT"
RUN_STARTED="$(date +%s)"
PERFORMANCE_ENVIRONMENT_INSTALLED=0
RESOURCE_SAMPLER_PID=""
SOURCE_REVISION="$(git -C "$ROOT_DIR" rev-parse HEAD)"
if ! git -C "$ROOT_DIR" diff --quiet HEAD -- Sources Package.swift scripts/build_app.sh \
  || [[ -n "$(git -C "$ROOT_DIR" ls-files --others --exclude-standard -- Sources Package.swift scripts/build_app.sh)" ]]; then
  SOURCE_REVISION="$SOURCE_REVISION+dirty"
fi
CAPTURE_APP="$ROOT_DIR/$APP_NAME.app"
CAPTURE_APP_BINARY="$APP_BINARY"
if [[ "$PREPARATION_MODE" == "1" ]]; then
  source_app_sha256="$(shasum -a 256 "$APP_BINARY" | awk '{print $1}')"
  CAPTURE_APP="$RUN_DIRECTORY/$APP_NAME.app"
  CAPTURE_APP_BINARY="$CAPTURE_APP/Contents/MacOS/$APP_NAME"
  /usr/bin/ditto "$ROOT_DIR/$APP_NAME.app" "$CAPTURE_APP"
  copied_app_sha256="$(shasum -a 256 "$CAPTURE_APP_BINARY" | awk '{print $1}')"
  source_app_sha256_after_copy="$(shasum -a 256 "$APP_BINARY" | awk '{print $1}')"
  if [[ "$source_app_sha256" != "$source_app_sha256_after_copy" || "$copied_app_sha256" != "$source_app_sha256" ]]; then
    echo "Leaf Vocabulary executable changed while snapshotting the preparation capture app." >&2
    exit 1
  fi
fi
BUILD_SHA256="$(shasum -a 256 "$CAPTURE_APP_BINARY" | awk '{print $1}')"
CAPTURE_ARCHITECTURE="$(uname -m)"
RUN_ID="$(date -u +%Y%m%dT%H%M%SZ)-$$"
PERF_OPEN_WAIT="${LEAFREADER_PERF_OPEN_WAIT:-8}"
VOCABULARY_PREPARATION_WAIT="${LEAFREADER_VOCABULARY_PREPARATION_WAIT:-90}"
CONTROL_REPORT_SHA256=""
PREPARATION_REPORT_SHA256=""
PREPARATION_COMPLETION_SHA256=""
PREPARATION_COMPLETION="$RUN_DIRECTORY/preparation-completion.jsonl"
COMPARISON_RECEIPT="$RUN_DIRECTORY/comparison-receipt.json"

# Copies isolate the cold phase from existing document/session caches while the
# warm phase intentionally reopens the exact same paths.
CAPTURE_FIXTURES=()
fixture_index=0
for fixture in "${FIXTURE_FILES[@]}"; do
  extension="${fixture##*.}"
  copied_fixture="$RUN_DIRECTORY/fixture-$fixture_index.$extension"
  cp -p "$fixture" "$copied_fixture"
  CAPTURE_FIXTURES+=("$copied_fixture")
  fixture_index=$((fixture_index + 1))
done

compute_fixture_set() {
  for fixture in "${CAPTURE_FIXTURES[@]}"; do
    shasum -a 256 "$fixture"
  done | awk '{print $1}' | shasum -a 256 | awk '{print $1}'
}

FIXTURE_SET="$(compute_fixture_set)"

verify_capture_inputs() {
  local actual_build_sha256
  local actual_fixture_set
  actual_build_sha256="$(shasum -a 256 "$CAPTURE_APP_BINARY" | awk '{print $1}')"
  actual_fixture_set="$(compute_fixture_set)"
  if [[ "$actual_build_sha256" != "$BUILD_SHA256" ]]; then
    echo "Preparation capture executable changed during the comparison series." >&2
    exit 1
  fi
  if [[ "$actual_fixture_set" != "$FIXTURE_SET" ]]; then
    echo "Preparation capture fixture set changed during the comparison series." >&2
    exit 1
  fi
}

validate_capture() {
  swift -swift-version 6 -warnings-as-errors "$VALIDATOR" "$@"
}

write_comparison_receipt() {
  if [[ -z "$CONTROL_REPORT_SHA256" || -z "$PREPARATION_REPORT_SHA256" || -z "$PREPARATION_COMPLETION_SHA256" ]]; then
    echo "Cannot write comparison receipt before reports and completion evidence are flushed." >&2
    exit 1
  fi
  python3 - "$COMPARISON_RECEIPT" "$RUN_ID" "$RUN_STARTED" "$SOURCE_REVISION" "$BUILD_SHA256" "$FIXTURE_SET" \
    "$PERF_OPEN_WAIT" "$VOCABULARY_PREPARATION_WAIT" "$CAPTURE_ARCHITECTURE" \
    "$CONTROL_REPORT_SHA256" "$PREPARATION_REPORT_SHA256" "$PREPARATION_COMPLETION_SHA256" <<'PY'
import hashlib
import json
import sys

(
    output_path,
    series_id,
    started_at,
    source_revision,
    build_sha256,
    fixture_set,
    open_wait,
    preparation_wait,
    host_architecture,
    control_report_sha256,
    candidate_report_sha256,
    completion_sha256,
) = sys.argv[1:]

settings = {
    "LEAFREADER_PERF_OPEN_WAIT": open_wait,
    "LEAFREADER_VOCABULARY_PREPARATION_WAIT": preparation_wait,
    "LEAFVOCAB_PERF_DISABLE_SESSION_RESTORE": "1",
    "LEAFVOCAB_PREPARATION_AUTOMATION_SCOPE": "preparation",
    "LEAFREADER_DOCX_CACHE_SCOPE": "isolated-series",
    "capture_app_bundle": "frozen-series-copy",
    "capture_fixture_paths": "isolated-series-copies",
    "vocabulary_preparation_completion_evidence": "fixture-attempt-jsonl-v1",
    "host_architecture": host_architecture,
}
settings_payload = "".join(f"{key}={settings[key]}\n" for key in sorted(settings))
settings_sha256 = hashlib.sha256(settings_payload.encode()).hexdigest()
receipt = {
    "schema_version": 2,
    "series_id": series_id,
    "started_at_unix_seconds": int(started_at),
    "source_revision": source_revision,
    "build_sha256": build_sha256,
    "fixture_set": fixture_set,
    "configuration": "release",
    "settings": settings,
    "settings_sha256": settings_sha256,
    "control": {
        "phase": "control",
        "run_id": f"{series_id}-control",
        "report_sha256": control_report_sha256,
        "settings_sha256": settings_sha256,
    },
    "candidate": {
        "phase": "preparation",
        "run_id": f"{series_id}-preparation",
        "report_sha256": candidate_report_sha256,
        "settings_sha256": settings_sha256,
        "completion_sha256": completion_sha256,
    },
}
with open(output_path, "w", encoding="utf-8") as handle:
    json.dump(receipt, handle, indent=2, sort_keys=True)
    handle.write("\n")
PY
}

quit_app() { osascript -e "tell application \"$APP_NAME\" to quit" >/dev/null 2>&1 || true; }
app_is_running() { pgrep -x "$APP_NAME" >/dev/null; }
wait_gone() {
  for _ in $(seq 1 50); do pgrep -x "$APP_NAME" >/dev/null || return 0; sleep 0.2; done
}
clear_performance_environment() {
  if [[ "$PERFORMANCE_ENVIRONMENT_INSTALLED" == "1" ]]; then
    launchctl unsetenv LEAFVOCAB_PERF || true
    launchctl unsetenv LEAFVOCAB_PERF_OUT || true
    launchctl unsetenv LEAFVOCAB_PERF_PHASE || true
    launchctl unsetenv LEAFVOCAB_PERF_CONFIGURATION || true
    launchctl unsetenv LEAFVOCAB_PERF_SOURCE_REVISION || true
    launchctl unsetenv LEAFVOCAB_PERF_BUILD_SHA256 || true
    launchctl unsetenv LEAFVOCAB_PERF_FIXTURE_SET || true
    launchctl unsetenv LEAFVOCAB_PERF_RUN_ID || true
    launchctl unsetenv LEAFVOCAB_PERF_DISABLE_SESSION_RESTORE || true
    launchctl unsetenv LEAFVOCAB_PERF_AUTOMATION || true
    launchctl unsetenv LEAFVOCAB_PREPARATION_AUTOMATION || true
    launchctl unsetenv LEAFVOCAB_PREPARATION_COMPLETION_OUT || true
    launchctl unsetenv LEAFREADER_DOCX_CACHE_ROOT || true
  fi
}

stop_resource_sampler() {
  if [[ -n "$RESOURCE_SAMPLER_PID" ]]; then
    kill "$RESOURCE_SAMPLER_PID" >/dev/null 2>&1 || true
    wait "$RESOURCE_SAMPLER_PID" >/dev/null 2>&1 || true
    RESOURCE_SAMPLER_PID=""
  fi
}

start_resource_sampler() {
  local output_path="$1"
  local phase="$2"
  local process_id
  process_id="$(pgrep -x "$APP_NAME" | head -1)"
  if [[ -z "$process_id" ]]; then
    echo "Cannot start resource capture because $APP_NAME is not running." >&2
    exit 1
  fi
  echo "sample,epoch_seconds,rss_kb,cpu_percent,cpu_time,run_id,phase,source_revision,build_sha256,fixture_set" > "$output_path"
  (
    sample_index=0
    while kill -0 "$process_id" 2>/dev/null; do
      row="$(ps -p "$process_id" -o rss=,%cpu=,time= | awk '{$1=$1; print}')"
      [[ -n "$row" ]] || break
      epoch="$(perl -MTime::HiRes=time -e 'printf "%.6f", time')"
      read -r rss cpu cpu_time <<<"$row"
      echo "$sample_index,$epoch,$rss,$cpu,$cpu_time,$RUN_ID-$phase,$phase,$SOURCE_REVISION,$BUILD_SHA256,$FIXTURE_SET" >> "$output_path"
      sample_index=$((sample_index + 1))
      sleep 0.1
    done
  ) &
  RESOURCE_SAMPLER_PID=$!
}

cleanup_capture() {
  stop_resource_sampler
  clear_performance_environment
}
trap cleanup_capture EXIT

open_fixture() {
  local file="$1"
  echo "==> Opening $(basename "$file")"
  /usr/bin/open -a "$CAPTURE_APP" "$file"
  if [[ "$INTERACTION_MODE" == "1" ]]; then
    # Cold PDF extraction plus bounded NaturalLanguage indexing may legitimately
    # take more than 30 seconds on a thermally loaded machine. The automation
    # still gates the user-visible interactions independently of completion.
    sleep "${LEAFREADER_PERF_INTERACTION_WAIT:-60}"
  elif [[ "$PREPARATION_MODE" == "1" && "${CURRENT_PERF_PHASE:-}" == "preparation" ]]; then
    sleep "$VOCABULARY_PREPARATION_WAIT"
  elif [[ "$DOCUMENT_MODE" == "1" || "$MATRIX_MODE" == "1" || "$PREPARATION_MODE" == "1" ]]; then
    sleep "$PERF_OPEN_WAIT"
  else
    sleep 3
  fi
  if ! app_is_running; then
    echo "Performance capture app exited while opening $file." >&2
    exit 1
  fi
}

run_phase() {
  local phase="$1"
  if [[ "$PREPARATION_MODE" == "1" ]]; then
    verify_capture_inputs
  fi
  CURRENT_PERF_PHASE="$phase"
  local run_base="$RUN_DIRECTORY/$phase"
  local phase_started
  phase_started="$(date +%s)"

  echo "==> Starting $phase process phase"
  quit_app
  wait_gone
  launchctl setenv LEAFVOCAB_PERF 1
  launchctl setenv LEAFVOCAB_PERF_OUT "$run_base"
  launchctl setenv LEAFVOCAB_PERF_PHASE "$phase"
  launchctl setenv LEAFVOCAB_PERF_CONFIGURATION release
  launchctl setenv LEAFVOCAB_PERF_SOURCE_REVISION "$SOURCE_REVISION"
  launchctl setenv LEAFVOCAB_PERF_BUILD_SHA256 "$BUILD_SHA256"
  launchctl setenv LEAFVOCAB_PERF_FIXTURE_SET "$FIXTURE_SET"
  launchctl setenv LEAFVOCAB_PERF_RUN_ID "$RUN_ID-$phase"
  launchctl setenv LEAFVOCAB_PERF_DISABLE_SESSION_RESTORE 1
  # Cold and warm share only this capture pair's prepared-DOCX entry. The
  # directory starts empty because RUN_DIRECTORY is unique per invocation.
  launchctl setenv LEAFREADER_DOCX_CACHE_ROOT "$DOCX_CACHE_ROOT"
  if [[ "$INTERACTION_MODE" == "1" ]]; then
    launchctl setenv LEAFVOCAB_PERF_AUTOMATION 1
  elif [[ "$PREPARATION_MODE" == "1" && "$phase" == "preparation" ]]; then
    : > "$PREPARATION_COMPLETION"
    launchctl setenv LEAFVOCAB_PREPARATION_AUTOMATION 1
    launchctl setenv LEAFVOCAB_PREPARATION_COMPLETION_OUT "$PREPARATION_COMPLETION"
  else
    launchctl unsetenv LEAFVOCAB_PREPARATION_AUTOMATION || true
    launchctl unsetenv LEAFVOCAB_PREPARATION_COMPLETION_OUT || true
  fi
  PERFORMANCE_ENVIRONMENT_INSTALLED=1

  open -n "$CAPTURE_APP"
  for _ in $(seq 1 40); do
    app_is_running && break
    sleep 0.25
  done
  sleep 2
  if ! app_is_running; then
    echo "Performance capture app exited during $phase launch." >&2
    exit 1
  fi

  if [[ "$PREPARATION_MODE" == "1" ]]; then
    start_resource_sampler "$run_base.resources.csv" "$phase"
  fi

  for fixture in "${CAPTURE_FIXTURES[@]}"; do
    open_fixture "$fixture"
  done

  if [[ "$PRIVATE_MODE" == "1" && "$phase" == "warm" ]]; then
    private_checkpoint
  fi

  echo "==> Quitting $phase phase (flushes raw samples)"
  quit_app
  wait_gone
  stop_resource_sampler
  if [[ ! -f "$run_base.txt" || ! -f "$run_base.json" ]]; then
    echo "No $phase baseline written — the app did not flush $run_base.txt." >&2
    exit 1
  fi

  if [[ "$PREPARATION_MODE" == "1" ]]; then
    report_sha256="$(shasum -a 256 "$run_base.json" | awk '{print $1}')"
    if [[ "$phase" == "control" ]]; then
      CONTROL_REPORT_SHA256="$report_sha256"
      validate_capture documents "$run_base.json" --not-before "$phase_started" --expected-phase "$phase"
    else
      PREPARATION_REPORT_SHA256="$report_sha256"
      if [[ ! -s "$PREPARATION_COMPLETION" ]]; then
        echo "Vocabulary preparation completion evidence is missing or empty." >&2
        exit 1
      fi
      PREPARATION_COMPLETION_SHA256="$(shasum -a 256 "$PREPARATION_COMPLETION" | awk '{print $1}')"
    fi
  elif [[ "$INTERACTION_MODE" == "1" ]]; then
    validate_capture interactions "$run_base.json" --not-before "$phase_started" --expected-phase "$phase"
  elif [[ "$PRIVATE_MODE" == "1" && "$phase" == "warm" ]]; then
    validate_capture private "$run_base.json" --not-before "$phase_started" --expected-phase "$phase"
  elif [[ "$PRIVATE_MODE" == "1" ]]; then
    validate_capture documents "$run_base.json" --not-before "$phase_started" --expected-phase "$phase"
  elif [[ "$MATRIX_MODE" == "1" ]]; then
    validate_capture matrix "$run_base.json" --not-before "$phase_started" --expected-phase "$phase"
  elif [[ "$DOCUMENT_MODE" == "1" ]]; then
    validate_capture docx "$run_base.json" --not-before "$phase_started" --expected-phase "$phase"
  else
    validate_capture synthetic "$run_base.json" --not-before "$phase_started" --expected-phase "$phase"
  fi
}

private_checkpoint() {
  if [[ ! -t 0 ]]; then
    echo "Private capture needs an interactive terminal for its manual surface checkpoint." >&2
    echo "Open Shelf, Notes, Vocabulary Library, a long AI conversation, and selection tools, then run this command in Terminal." >&2
    exit 2
  fi
  echo
  echo "==> Exercise the representative data surfaces now"
  echo "    Open Shelf, Notes, Vocabulary Library, a long AI conversation,"
  echo "    selection tools, and switch theme. Press Return when complete."
  read -r
}

echo "==> Stopping any running instance"
quit_app
wait_gone
if [[ "$PREPARATION_MODE" == "1" ]]; then
  run_phase control
  run_phase preparation
  verify_capture_inputs
  write_comparison_receipt
  validate_capture vocabulary-preparation "$RUN_DIRECTORY/preparation.json" \
    --control "$RUN_DIRECTORY/control.json" \
    --not-before "$RUN_STARTED" \
    --expected-phase preparation \
    --comparison-receipt "$COMPARISON_RECEIPT" \
    --completion "$PREPARATION_COMPLETION"
elif [[ "$INTERACTION_MODE" == "1" ]]; then
  run_phase interaction
else
  run_phase cold
  run_phase warm
fi

if [[ "$PREPARATION_MODE" == "1" ]]; then
  mv "$RUN_DIRECTORY/control.txt" "$OUT_BASE.control.txt"
  mv "$RUN_DIRECTORY/control.json" "$OUT_BASE.control.json"
  mv "$RUN_DIRECTORY/preparation.txt" "$OUT_BASE.preparation.txt"
  mv "$RUN_DIRECTORY/preparation.json" "$OUT_BASE.preparation.json"
  mv "$RUN_DIRECTORY/control.resources.csv" "$OUT_BASE.control.resources.csv"
  mv "$RUN_DIRECTORY/preparation.resources.csv" "$OUT_BASE.preparation.resources.csv"
  mv "$PREPARATION_COMPLETION" "$OUT_BASE.preparation-completion.jsonl"
  mv "$COMPARISON_RECEIPT" "$OUT_BASE.comparison-receipt.json"
elif [[ "$INTERACTION_MODE" == "1" ]]; then
  mv "$RUN_DIRECTORY/interaction.txt" "$OUT_BASE.interaction.txt"
  mv "$RUN_DIRECTORY/interaction.json" "$OUT_BASE.interaction.json"
else
  mv "$RUN_DIRECTORY/cold.txt" "$OUT_BASE.cold.txt"
  mv "$RUN_DIRECTORY/cold.json" "$OUT_BASE.cold.json"
  mv "$RUN_DIRECTORY/warm.txt" "$OUT_BASE.warm.txt"
  mv "$RUN_DIRECTORY/warm.json" "$OUT_BASE.warm.json"
fi
if [[ "$PRIVATE_MODE" == "1" ]]; then
  swift "$MANIFEST_TOOL" metadata "$PRIVATE_MANIFEST" "$OUT_BASE.fixtures.json"
fi
rm -f "${CAPTURE_FIXTURES[@]}"
rm -rf "$DOCX_CACHE_ROOT"
if [[ "$PREPARATION_MODE" == "1" ]]; then
  rm -rf "$CAPTURE_APP"
fi
rmdir "$RUN_DIRECTORY"

echo
if [[ "$PREPARATION_MODE" == "1" ]]; then
  echo "Captured vocabulary preparation control and preparation reports at $OUT_BASE.{control,preparation}.{txt,json}"
  echo "Run-bound CPU/RSS series written to $OUT_BASE.{control,preparation}.resources.csv"
  echo "Fixture completion evidence written to $OUT_BASE.preparation-completion.jsonl"
  echo "Comparison receipt written to $OUT_BASE.comparison-receipt.json"
elif [[ "$INTERACTION_MODE" == "1" ]]; then
  echo "Captured interaction baseline ($OUT_BASE.interaction.txt):"
  cat "$OUT_BASE.interaction.txt"
  echo "Raw-sample JSON written to $OUT_BASE.interaction.json"
else
  echo "Captured cold baseline ($OUT_BASE.cold.txt):"
  cat "$OUT_BASE.cold.txt"
  echo
  echo "Captured warm baseline ($OUT_BASE.warm.txt):"
  cat "$OUT_BASE.warm.txt"
  echo
  echo "Raw-sample JSON written to $OUT_BASE.cold.json and $OUT_BASE.warm.json"
fi
if [[ "$PRIVATE_MODE" == "1" ]]; then
  echo "Path-free fixture metadata written to $OUT_BASE.fixtures.json"
fi
