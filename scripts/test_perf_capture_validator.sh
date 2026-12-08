#!/usr/bin/env bash
set -euo pipefail

root="$(cd "$(dirname "$0")/.." && pwd)"
validator_source="$root/scripts/validate_perf_capture.swift"
fixtures="$root/scripts/perf_validator_fixtures"
temp_dir="$(mktemp -d "${TMPDIR:-/tmp}/leafreader-perf-validator.XXXXXX")"
trap 'rm -rf "$temp_dir"' EXIT
validator="$temp_dir/validate-perf-capture"

swiftc -swift-version 6 -warnings-as-errors "$validator_source" -o "$validator"

expect_rejected() {
  local label="$1"
  shift
  local stdout_path="$temp_dir/$label.stdout"
  local stderr_path="$temp_dir/$label.stderr"
  local status

  set +e
  "$validator" "$@" >"$stdout_path" 2>"$stderr_path"
  status=$?
  set -e

  if [[ "$status" -ne 1 ]]; then
    echo "validator rejection for $label exited $status instead of structured status 1" >&2
    cat "$stderr_path" >&2
    exit 1
  fi
  if ! rg -q '^Invalid performance capture:' "$stderr_path"; then
    echo "validator rejection for $label did not produce a structured validation error" >&2
    cat "$stderr_path" >&2
    exit 1
  fi
}

"$validator" synthetic "$fixtures/valid-synthetic.json"
"$validator" synthetic "$fixtures/valid-synthetic.json" --expected-phase cold
"$validator" documents "$fixtures/valid-documents.json"
"$validator" docx "$fixtures/valid-docx-cold.json" --expected-phase cold
"$validator" docx "$fixtures/valid-docx-warm.json" --expected-phase warm
"$validator" matrix "$fixtures/valid-matrix.json"
"$validator" interactions "$fixtures/valid-interactions.json"

for fixture in invalid.json missing-event.json undersampled.json invalid-raw-samples.json missing-visible-ready.json; do
  expect_rejected "${fixture%.json}" synthetic "$fixtures/$fixture"
done
expect_rejected interaction-threshold interactions "$fixtures/interaction-threshold-regression.json"
expect_rejected scroll-degradation interactions "$fixtures/scroll-degradation-regression.json"
expect_rejected wrong-phase synthetic "$fixtures/valid-synthetic.json" --expected-phase warm
expect_rejected wrong-docx-phase docx "$fixtures/valid-docx-warm.json" --expected-phase cold
expect_rejected stale-synthetic synthetic "$fixtures/valid-synthetic.json" --not-before "$(($(date +%s) + 60))"

python3 - "$fixtures" "$temp_dir" <<'PY'
import copy
import hashlib
import json
import os
from pathlib import Path
import sys
import time

fixtures = Path(sys.argv[1])
output = Path(sys.argv[2])
base_candidate = json.loads((fixtures / "valid-preparation.json").read_text())
base_control = json.loads((fixtures / "valid-preparation-control.json").read_text())
threshold_candidate = json.loads((fixtures / "preparation-threshold-regression.json").read_text())
base_start = int(time.time()) - 60
settings = {
    "LEAFREADER_PERF_OPEN_WAIT": "8",
    "LEAFREADER_VOCABULARY_PREPARATION_WAIT": "90",
    "LEAFVOCAB_PERF_DISABLE_SESSION_RESTORE": "1",
    "LEAFVOCAB_PREPARATION_AUTOMATION_SCOPE": "preparation",
    "LEAFREADER_DOCX_CACHE_SCOPE": "isolated-series",
    "capture_app_bundle": "frozen-series-copy",
    "capture_fixture_paths": "isolated-series-copies",
    "vocabulary_preparation_completion_evidence": "fixture-attempt-jsonl-v1",
    "host_architecture": "test-architecture",
}

def sha256_bytes(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()

def settings_sha256(values: dict[str, str]) -> str:
    payload = "".join(f"{key}={values[key]}\n" for key in sorted(values))
    return sha256_bytes(payload.encode())

def write_json(path: Path, value: object) -> None:
    path.write_text(json.dumps(value, indent=2, allow_nan=True) + "\n")

def uuid_text(value: int) -> str:
    return f"00000000-0000-0000-0000-{value:012x}"

def completion_attempt(slot: int, attempt_index: int, identity_seed: int, outcome: str = "success") -> list[dict[str, object]]:
    common = {
        "schema_version": 1,
        "capture_run_id": "comparison-1-preparation",
        "fixture_slot": slot,
        "attempt_index": attempt_index,
        "attempt_id": uuid_text(identity_seed),
        "request_id": uuid_text(identity_seed + 1000),
    }
    return [
        {**common, "state": "started"},
        {**common, "state": "terminal", "outcome": outcome},
    ]

def valid_completion_records() -> list[dict[str, object]]:
    records: list[dict[str, object]] = []
    for slot in range(6):
        records.extend(completion_attempt(slot, 0, slot + 1))
    return records

def write_completion(path: Path, records: list[dict[str, object]]) -> None:
    payload = "".join(json.dumps(record, sort_keys=True) + "\n" for record in records)
    path.write_text(payload)

def refresh_settings_hash(receipt: dict[str, object]) -> None:
    digest = settings_sha256(receipt["settings"])
    receipt["settings_sha256"] = digest
    receipt["control"]["settings_sha256"] = digest
    receipt["candidate"]["settings_sha256"] = digest

def write_case(
    name: str,
    candidate: dict[str, object],
    control: dict[str, object],
    *,
    started_at: int = base_start,
    completion_records=None,
    mutate_receipt=None,
    after_receipt=None,
) -> None:
    candidate_path = output / f"{name}.candidate.json"
    control_path = output / f"{name}.control.json"
    completion_path = output / f"{name}.completion.jsonl"
    receipt_path = output / f"{name}.receipt.json"
    write_json(candidate_path, candidate)
    write_json(control_path, control)
    write_completion(completion_path, copy.deepcopy(valid_completion_records() if completion_records is None else completion_records))
    digest = settings_sha256(settings)
    receipt = {
        "schema_version": 2,
        "series_id": "comparison-1",
        "started_at_unix_seconds": started_at,
        "source_revision": "abc123",
        "build_sha256": "deadbeef",
        "fixture_set": "preparation-v1",
        "configuration": "release",
        "settings": copy.deepcopy(settings),
        "settings_sha256": digest,
        "control": {
            "phase": "control",
            "run_id": "comparison-1-control",
            "report_sha256": sha256_bytes(control_path.read_bytes()),
            "settings_sha256": digest,
        },
        "candidate": {
            "phase": "preparation",
            "run_id": "comparison-1-preparation",
            "report_sha256": sha256_bytes(candidate_path.read_bytes()),
            "settings_sha256": digest,
            "completion_sha256": sha256_bytes(completion_path.read_bytes()),
        },
    }
    if mutate_receipt is not None:
        mutate_receipt(receipt)
    write_json(receipt_path, receipt)
    if after_receipt is not None:
        after_receipt(candidate_path, control_path, completion_path, receipt_path, started_at)

write_case("valid", copy.deepcopy(base_candidate), copy.deepcopy(base_control))

threshold_positive = copy.deepcopy(base_candidate)
for event in threshold_positive["events"]:
    if event["event"] == "mainThreadUninterruptedWork":
        event["samples_ms"] = [2, 3, 4, 5, 5, 6, 16, 16]
        event["count"] = 8
        event["min_ms"] = 2
        event["median_ms"] = 5
        event["mean_ms"] = 7.1
        event["max_ms"] = 16
        break
write_case("threshold-positive", threshold_positive, copy.deepcopy(base_control))

control = copy.deepcopy(base_control)
control["metadata"]["source_revision"] = "different-revision"
write_case("wrong-source", copy.deepcopy(base_candidate), control)

control = copy.deepcopy(base_control)
control["metadata"]["build_sha256"] = "different-binary"
write_case("wrong-build", copy.deepcopy(base_candidate), control)

control = copy.deepcopy(base_control)
control["metadata"]["fixture_set"] = "different-fixtures"
write_case("wrong-fixture", copy.deepcopy(base_candidate), control)

write_case("wrong-configuration", copy.deepcopy(base_candidate), copy.deepcopy(base_control), mutate_receipt=lambda receipt: receipt.__setitem__("configuration", "debug"))

def wrong_settings(receipt):
    receipt["control"]["settings_sha256"] = "0" * 64

write_case("wrong-settings", copy.deepcopy(base_candidate), copy.deepcopy(base_control), mutate_receipt=wrong_settings)

def missing_setting(receipt):
    del receipt["settings"]["host_architecture"]
    refresh_settings_hash(receipt)

write_case("missing-setting", copy.deepcopy(base_candidate), copy.deepcopy(base_control), mutate_receipt=missing_setting)

candidate = copy.deepcopy(base_candidate)
candidate["metadata"]["phase"] = "other-candidate-phase"
write_case("wrong-candidate-phase", candidate, copy.deepcopy(base_control))

control = copy.deepcopy(base_control)
control["metadata"]["phase"] = "other-control-phase"
write_case("wrong-control-phase", copy.deepcopy(base_candidate), control)

control = copy.deepcopy(base_control)
control["metadata"]["run_id"] = "comparison-2-control"
write_case("wrong-series", copy.deepcopy(base_candidate), control)

def stale_control(candidate_path, control_path, _completion_path, _receipt_path, started_at):
    os.utime(candidate_path, (started_at + 1, started_at + 1))
    os.utime(control_path, (started_at - 1, started_at - 1))

stale_start = int(time.time())
write_case("stale-control", copy.deepcopy(base_candidate), copy.deepcopy(base_control), started_at=stale_start, after_receipt=stale_control)

control = copy.deepcopy(base_control)
control["schema_version"] = 999
write_case("malformed-control", copy.deepcopy(base_candidate), control)

control = copy.deepcopy(base_control)
control["events"][2]["samples_ms"] = []
write_case("empty-control-samples", copy.deepcopy(base_candidate), control)

control = copy.deepcopy(base_control)
control["events"][2]["samples_ms"][0] = -1
write_case("negative-control-samples", copy.deepcopy(base_candidate), control)

control = copy.deepcopy(base_control)
control["events"][2]["samples_ms"][0] = float("nan")
write_case("nonfinite-control-samples", copy.deepcopy(base_candidate), control)

control = copy.deepcopy(base_control)
control["events"].append(copy.deepcopy(control["events"][0]))
write_case("duplicate-control-row", copy.deepcopy(base_candidate), control)

control = copy.deepcopy(base_control)
control["events"][2]["median_ms"] = 999
write_case("inconsistent-control-summary", copy.deepcopy(base_candidate), control)

candidate = copy.deepcopy(base_candidate)
candidate["schema_version"] = 999
write_case("candidate-corruption", candidate, copy.deepcopy(base_control))

write_case("threshold-negative", copy.deepcopy(threshold_candidate), copy.deepcopy(base_control))

def substitute_candidate(candidate_path, _control_path, _completion_path, _receipt_path, _started_at):
    candidate_path.write_bytes(candidate_path.read_bytes() + b" \n")

write_case("report-substitution", copy.deepcopy(base_candidate), copy.deepcopy(base_control), after_receipt=substitute_candidate)

failed = valid_completion_records()
failed[1]["outcome"] = "failure"
write_case("failed-completion", copy.deepcopy(base_candidate), copy.deepcopy(base_control), completion_records=failed)

cancelled = valid_completion_records()
cancelled[1]["outcome"] = "cancelled_or_stale"
write_case("cancelled-completion", copy.deepcopy(base_candidate), copy.deepcopy(base_control), completion_records=cancelled)

incomplete = valid_completion_records()
incomplete[1]["outcome"] = "incomplete"
write_case("incomplete-completion", copy.deepcopy(base_candidate), copy.deepcopy(base_control), completion_records=incomplete)

absent_slot = [record for record in valid_completion_records() if record["fixture_slot"] != 5]
write_case("absent-slot", copy.deepcopy(base_candidate), copy.deepcopy(base_control), completion_records=absent_slot)

duplicate_success = valid_completion_records()
duplicate_success.append(copy.deepcopy(duplicate_success[1]))
write_case("duplicate-success", copy.deepcopy(base_candidate), copy.deepcopy(base_control), completion_records=duplicate_success)

conflicting_terminal = valid_completion_records()
conflict = copy.deepcopy(conflicting_terminal[1])
conflict["outcome"] = "failure"
conflicting_terminal.append(conflict)
write_case("conflicting-terminal", copy.deepcopy(base_candidate), copy.deepcopy(base_control), completion_records=conflicting_terminal)

retry_success = [*completion_attempt(0, 0, 1, "failure"), *completion_attempt(0, 1, 101, "success")]
for slot in range(1, 6):
    retry_success.extend(completion_attempt(slot, 0, slot + 1))
write_case("retry-success", copy.deepcopy(base_candidate), copy.deepcopy(base_control), completion_records=retry_success)

delayed_retry_terminal = [retry_success[0], retry_success[2], retry_success[3], retry_success[1], *retry_success[4:]]
delayed_retry_terminal.append(copy.deepcopy(delayed_retry_terminal[1]))
write_case("delayed-retry-terminal", copy.deepcopy(base_candidate), copy.deepcopy(base_control), completion_records=delayed_retry_terminal)

old_request_success = [
    completion_attempt(0, 0, 1)[0],
    completion_attempt(0, 1, 101)[0],
    completion_attempt(0, 0, 1)[1],
]
for slot in range(1, 6):
    old_request_success.extend(completion_attempt(slot, 0, slot + 1))
write_case("old-request-success", copy.deepcopy(base_candidate), copy.deepcopy(base_control), completion_records=old_request_success)

request_mismatch = valid_completion_records()
request_mismatch[1]["request_id"] = uuid_text(9999)
write_case("request-mismatch", copy.deepcopy(base_candidate), copy.deepcopy(base_control), completion_records=request_mismatch)

reused_request = valid_completion_records()
reused_request[2]["request_id"] = reused_request[0]["request_id"]
reused_request[3]["request_id"] = reused_request[0]["request_id"]
write_case("reused-request", copy.deepcopy(base_candidate), copy.deepcopy(base_control), completion_records=reused_request)

reused_retry_request = copy.deepcopy(retry_success)
reused_retry_request[2]["request_id"] = reused_retry_request[0]["request_id"]
reused_retry_request[3]["request_id"] = reused_retry_request[0]["request_id"]
write_case("reused-retry-request", copy.deepcopy(base_candidate), copy.deepcopy(base_control), completion_records=reused_retry_request)

out_of_order_retry = retry_success[2:4] + retry_success[:2] + retry_success[4:]
write_case("out-of-order-retry", copy.deepcopy(base_candidate), copy.deepcopy(base_control), completion_records=out_of_order_retry)

terminal_without_start = valid_completion_records()[1:]
write_case("terminal-without-start", copy.deepcopy(base_candidate), copy.deepcopy(base_control), completion_records=terminal_without_start)

def substitute_completion(_candidate_path, _control_path, completion_path, _receipt_path, _started_at):
    completion_path.write_bytes(completion_path.read_bytes() + b"\n")

write_case("completion-substitution", copy.deepcopy(base_candidate), copy.deepcopy(base_control), after_receipt=substitute_completion)
PY

comparison_args=(
  vocabulary-preparation
  "$temp_dir/valid.candidate.json"
  --control "$temp_dir/valid.control.json"
  --comparison-receipt "$temp_dir/valid.receipt.json"
  --completion "$temp_dir/valid.completion.jsonl"
)
"$validator" "${comparison_args[@]}"
"$validator" vocabulary-preparation \
  "$temp_dir/threshold-positive.candidate.json" \
  --control "$temp_dir/threshold-positive.control.json" \
  --comparison-receipt "$temp_dir/threshold-positive.receipt.json" \
  --completion "$temp_dir/threshold-positive.completion.jsonl"
"$validator" vocabulary-preparation \
  "$temp_dir/duplicate-success.candidate.json" \
  --control "$temp_dir/duplicate-success.control.json" \
  --comparison-receipt "$temp_dir/duplicate-success.receipt.json" \
  --completion "$temp_dir/duplicate-success.completion.jsonl"
"$validator" vocabulary-preparation \
  "$temp_dir/retry-success.candidate.json" \
  --control "$temp_dir/retry-success.control.json" \
  --comparison-receipt "$temp_dir/retry-success.receipt.json" \
  --completion "$temp_dir/retry-success.completion.jsonl"
"$validator" vocabulary-preparation \
  "$temp_dir/delayed-retry-terminal.candidate.json" \
  --control "$temp_dir/delayed-retry-terminal.control.json" \
  --comparison-receipt "$temp_dir/delayed-retry-terminal.receipt.json" \
  --completion "$temp_dir/delayed-retry-terminal.completion.jsonl"
expect_rejected missing-receipt vocabulary-preparation \
  "$temp_dir/valid.candidate.json" \
  --control "$temp_dir/valid.control.json" \
  --completion "$temp_dir/valid.completion.jsonl"
expect_rejected missing-completion vocabulary-preparation \
  "$temp_dir/valid.candidate.json" \
  --control "$temp_dir/valid.control.json" \
  --comparison-receipt "$temp_dir/valid.receipt.json"

for case_name in \
  wrong-source \
  wrong-build \
  wrong-fixture \
  wrong-configuration \
  wrong-settings \
  missing-setting \
  wrong-candidate-phase \
  wrong-control-phase \
  wrong-series \
  stale-control \
  malformed-control \
  empty-control-samples \
  negative-control-samples \
  nonfinite-control-samples \
  duplicate-control-row \
  inconsistent-control-summary \
  candidate-corruption \
  threshold-negative \
  report-substitution \
  failed-completion \
  cancelled-completion \
  incomplete-completion \
  absent-slot \
  conflicting-terminal \
  old-request-success \
  request-mismatch \
  reused-request \
  reused-retry-request \
  out-of-order-retry \
  terminal-without-start \
  completion-substitution; do
  expect_rejected "$case_name" vocabulary-preparation \
    "$temp_dir/$case_name.candidate.json" \
    --control "$temp_dir/$case_name.control.json" \
    --comparison-receipt "$temp_dir/$case_name.receipt.json" \
    --completion "$temp_dir/$case_name.completion.jsonl"
done

echo "Performance capture validator tests passed."
