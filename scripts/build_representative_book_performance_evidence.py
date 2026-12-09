#!/usr/bin/env python3
from __future__ import annotations

import argparse
import csv
import hashlib
import json
import math
import subprocess
import tempfile
from datetime import datetime
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
PERF_VALIDATOR = ROOT / "scripts/validate_perf_capture.swift"
CAPTURE_RUNNER = ROOT / "scripts/capture_perf_baseline.sh"
BENCHMARK_RUNNER = ROOT / "scripts/benchmark_vocabulary_assessment.sh"
BENCHMARK_SOURCE = ROOT / "scripts/benchmark_vocabulary_assessment.swift"
EVIDENCE_KIND = "performance"
GATE_ID = "performance-budget"
REQUIRED_BUDGETS = {
    "assessmentColdAllUnknownP95MS",
    "assessmentColdCoverage98P95MS",
    "mainThreadUninterruptedWorkP95MS",
    "visibleReadyRelativeAllowanceFraction",
    "visibleReadyMinimumAllowanceMS",
    "preparationPeakRSSDeltaKB",
}
VISIBLE_READY_EVENTS = (
    "documentVisibleReady",
    "pdfVisibleReady",
    "epubVisibleReady",
    "docxVisibleReady",
)


def sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def is_number(value: object) -> bool:
    return isinstance(value, (int, float)) and not isinstance(value, bool) \
        and math.isfinite(float(value))


def percentile(values: list[float], quantile: float) -> float:
    if not values:
        raise ValueError("cannot compute a percentile without samples")
    ordered = sorted(values)
    if len(ordered) == 1:
        return ordered[0]
    position = min(max(quantile, 0), 1) * (len(ordered) - 1)
    lower = math.floor(position)
    upper = math.ceil(position)
    if lower == upper:
        return ordered[lower]
    fraction = position - lower
    return ordered[lower] + ((ordered[upper] - ordered[lower]) * fraction)


def median(values: list[float]) -> float:
    ordered = sorted(values)
    if not ordered:
        raise ValueError("cannot compute a median without samples")
    middle = len(ordered) // 2
    if len(ordered) % 2:
        return ordered[middle]
    return (ordered[middle - 1] + ordered[middle]) / 2


def load_report(path: Path) -> dict:
    try:
        value = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as error:
        raise ValueError(f"invalid performance JSON: {path}") from error
    if not isinstance(value, dict):
        raise ValueError(f"performance report is not an object: {path}")
    return value


def freeze_epoch(freeze: dict) -> float:
    raw = freeze.get("frozenAtUTC")
    if not isinstance(raw, str) or not raw:
        raise ValueError("performance freeze has no frozenAtUTC timestamp")
    try:
        parsed = datetime.fromisoformat(raw.replace("Z", "+00:00"))
    except ValueError as error:
        raise ValueError("performance freeze has an invalid frozenAtUTC timestamp") from error
    if parsed.tzinfo is None:
        raise ValueError("performance freeze timestamp is not timezone-aware")
    return parsed.timestamp()


def require_post_freeze(path: Path, not_before: float, label: str) -> None:
    try:
        modified = path.stat().st_mtime
    except OSError as error:
        raise ValueError(f"{label} is unreadable: {path}") from error
    if modified < not_before:
        raise ValueError(f"{label} predates the confirmatory freeze: {path}")


def validate_source_revision(metadata: dict, checkpoint_revision: str, label: str) -> None:
    if metadata.get("configuration") != "release":
        raise ValueError(f"{label}: performance evidence must use Release configuration")
    if metadata.get("source_revision") != checkpoint_revision:
        raise ValueError(
            f"{label}: source revision {metadata.get('source_revision')!r} differs from frozen C "
            f"checkpoint {checkpoint_revision!r}"
        )


def benchmark_result(report: dict, budgets: dict, checkpoint_revision: str, label: str) -> dict:
    if report.get("schemaVersion") != 2:
        raise ValueError(f"{label}: assessment benchmark must use schemaVersion 2")
    metadata = report.get("metadata")
    if not isinstance(metadata, dict):
        raise ValueError(f"{label}: assessment benchmark metadata are missing")
    validate_source_revision(metadata, checkpoint_revision, label)
    if metadata.get("coverage_stopping_computation") != "full-every-answer":
        raise ValueError(f"{label}: performance evidence must measure production full-every-answer stopping")

    cases = report.get("cases")
    if not isinstance(cases, list):
        raise ValueError(f"{label}: assessment benchmark cases are missing")
    required = {
        ("all-unknown", "cold"): "assessmentColdAllUnknownP95MS",
        ("coverage-98", "cold"): "assessmentColdCoverage98P95MS",
    }
    measured: dict[str, dict] = {}
    violations = []
    for (mode, profile), budget_name in required.items():
        matching = [
            row
            for row in cases
            if row.get("lemmaCount") == 10_000
            and row.get("mode") == mode
            and row.get("profile", "cold") == profile
        ]
        if len(matching) != 1:
            raise ValueError(f"{label}: expected one 10,000-item {mode}/{profile} benchmark case")
        p95 = matching[0].get("p95MS")
        if not is_number(p95) or float(p95) < 0:
            raise ValueError(f"{label}: {mode}/{profile} p95 is invalid")
        budget = float(budgets[budget_name])
        passed = float(p95) <= budget
        measured[budget_name] = {
            "measuredP95MS": float(p95),
            "budgetMS": budget,
            "status": "pass" if passed else "fail",
        }
        if not passed:
            violations.append(budget_name)
    return {
        "metadata": metadata,
        "measurements": measured,
        "budgetViolations": violations,
    }


def event_rows(report: dict, label: str) -> dict[str, dict]:
    if report.get("schema_version") != 2:
        raise ValueError(f"{label}: real-app capture must use schema_version 2")
    events = report.get("events")
    if not isinstance(events, list) or not events:
        raise ValueError(f"{label}: real-app performance events are missing")
    result = {}
    for row in events:
        name = row.get("event") if isinstance(row, dict) else None
        samples = row.get("samples_ms") if isinstance(row, dict) else None
        if not isinstance(name, str) or not name or name in result:
            raise ValueError(f"{label}: malformed or duplicate performance event")
        if not isinstance(samples, list) or not samples \
                or any(not is_number(value) or float(value) < 0 for value in samples):
            raise ValueError(f"{label}: {name} has invalid raw samples")
        if row.get("count") != len(samples):
            raise ValueError(f"{label}: {name} count differs from raw samples")
        result[name] = row
    return result


def parse_resource_capture(path: Path, label: str) -> dict:
    expected_fields = [
        "sample",
        "epoch_seconds",
        "rss_kb",
        "cpu_percent",
        "cpu_time",
        "run_id",
        "phase",
        "source_revision",
        "build_sha256",
        "fixture_set",
    ]
    try:
        with path.open(newline="", encoding="utf-8") as handle:
            reader = csv.DictReader(handle)
            if reader.fieldnames != expected_fields:
                raise ValueError(f"{label}: resource capture header changed")
            rows = list(reader)
    except OSError as error:
        raise ValueError(f"{label}: resource capture is unreadable") from error
    if not rows:
        raise ValueError(f"{label}: resource capture has no samples")

    identity_fields = ("run_id", "phase", "source_revision", "build_sha256", "fixture_set")
    identity = {field: rows[0][field] for field in identity_fields}
    if any(not identity[field] for field in identity_fields):
        raise ValueError(f"{label}: resource capture identity is incomplete")
    rss_values = []
    for index, row in enumerate(rows):
        if row["sample"] != str(index):
            raise ValueError(f"{label}: resource sample sequence is not contiguous")
        if any(row[field] != identity[field] for field in identity_fields):
            raise ValueError(f"{label}: resource capture mixes run identities")
        try:
            rss = float(row["rss_kb"])
            cpu = float(row["cpu_percent"])
            epoch = float(row["epoch_seconds"])
        except ValueError as error:
            raise ValueError(f"{label}: resource capture has non-numeric samples") from error
        if not all(math.isfinite(value) for value in (rss, cpu, epoch)) or rss < 0 or cpu < 0:
            raise ValueError(f"{label}: resource capture has invalid samples")
        rss_values.append(rss)
    return {
        **identity,
        "sampleCount": len(rows),
        "peakRSSKB": max(rss_values),
    }


def run_app_validator(control_path: Path, preparation_path: Path, not_before: float) -> None:
    process = subprocess.run(
        [
            "swift",
            str(PERF_VALIDATOR),
            "vocabulary-preparation",
            str(preparation_path),
            "--control",
            str(control_path),
            "--expected-phase",
            "preparation",
            "--not-before",
            str(not_before),
        ],
        cwd=ROOT,
        text=True,
        capture_output=True,
        check=False,
    )
    if process.returncode != 0:
        detail = process.stderr.strip() or process.stdout.strip() or "unknown validator failure"
        raise ValueError(f"vocabulary-preparation performance capture failed validation: {detail}")


def preparation_result(
    control: dict,
    preparation: dict,
    control_resource: dict,
    preparation_resource: dict,
    budgets: dict,
    checkpoint_revision: str,
    label: str,
) -> dict:
    control_metadata = control.get("metadata")
    preparation_metadata = preparation.get("metadata")
    if not isinstance(control_metadata, dict) or not isinstance(preparation_metadata, dict):
        raise ValueError(f"{label}: real-app capture metadata are missing")
    validate_source_revision(control_metadata, checkpoint_revision, f"{label} control")
    validate_source_revision(preparation_metadata, checkpoint_revision, f"{label} preparation")
    if control_metadata.get("phase") != "control" or preparation_metadata.get("phase") != "preparation":
        raise ValueError(f"{label}: real-app capture phases are incorrect")
    for field in ("build_sha256", "fixture_set"):
        if control_metadata.get(field) != preparation_metadata.get(field):
            raise ValueError(f"{label}: control/preparation {field} differs")

    resource_pairs = (
        (control_resource, control_metadata, "control"),
        (preparation_resource, preparation_metadata, "preparation"),
    )
    for resource, metadata, phase in resource_pairs:
        for field in ("run_id", "phase", "source_revision", "build_sha256", "fixture_set"):
            if resource.get(field) != metadata.get(field):
                raise ValueError(f"{label}: {phase} resource {field} differs from timing capture")

    control_events = event_rows(control, f"{label} control")
    preparation_events = event_rows(preparation, f"{label} preparation")
    violations = []
    measurements: dict[str, object] = {}

    main_thread = preparation_events.get("mainThreadUninterruptedWork")
    if main_thread is None:
        raise ValueError(f"{label}: preparation capture lacks mainThreadUninterruptedWork")
    main_thread_p95 = percentile([float(value) for value in main_thread["samples_ms"]], 0.95)
    main_thread_budget = float(budgets["mainThreadUninterruptedWorkP95MS"])
    main_thread_passed = main_thread_p95 <= main_thread_budget
    measurements["mainThreadUninterruptedWorkP95MS"] = {
        "measuredMS": main_thread_p95,
        "budgetMS": main_thread_budget,
        "status": "pass" if main_thread_passed else "fail",
    }
    if not main_thread_passed:
        violations.append("mainThreadUninterruptedWorkP95MS")

    relative_allowance = float(budgets["visibleReadyRelativeAllowanceFraction"])
    minimum_allowance = float(budgets["visibleReadyMinimumAllowanceMS"])
    visible_ready = {}
    for event in VISIBLE_READY_EVENTS:
        if event not in control_events or event not in preparation_events:
            raise ValueError(f"{label}: both phases must contain {event}")
        control_median = median([float(value) for value in control_events[event]["samples_ms"]])
        preparation_median = median(
            [float(value) for value in preparation_events[event]["samples_ms"]]
        )
        allowance = max(control_median * relative_allowance, minimum_allowance)
        passed = preparation_median <= control_median + allowance
        visible_ready[event] = {
            "controlMedianMS": control_median,
            "preparationMedianMS": preparation_median,
            "allowanceMS": allowance,
            "status": "pass" if passed else "fail",
        }
        if not passed:
            violations.append(f"{event}ControlAllowance")
    measurements["visibleReadyControlAllowances"] = visible_ready

    rss_delta = float(preparation_resource["peakRSSKB"]) - float(control_resource["peakRSSKB"])
    rss_budget = float(budgets["preparationPeakRSSDeltaKB"])
    rss_passed = rss_delta <= rss_budget
    measurements["preparationPeakRSSDeltaKB"] = {
        "controlPeakRSSKB": float(control_resource["peakRSSKB"]),
        "preparationPeakRSSKB": float(preparation_resource["peakRSSKB"]),
        "measuredDeltaKB": rss_delta,
        "budgetDeltaKB": rss_budget,
        "status": "pass" if rss_passed else "fail",
    }
    if not rss_passed:
        violations.append("preparationPeakRSSDeltaKB")

    return {
        "controlMetadata": control_metadata,
        "preparationMetadata": preparation_metadata,
        "controlResource": control_resource,
        "preparationResource": preparation_resource,
        "measurements": measurements,
        "budgetViolations": violations,
    }


def require_frozen_performance_contract(freeze: dict) -> dict:
    if freeze.get("status") != "frozen":
        raise ValueError("performance evidence requires a frozen experiment record")
    performance = freeze.get("performance")
    if not isinstance(performance, dict):
        raise ValueError("performance freeze contract is missing")
    repetitions = performance.get("repetitions")
    if not isinstance(repetitions, int) or isinstance(repetitions, bool) or repetitions <= 0:
        raise ValueError("performance repetitions are not frozen")
    budgets = performance.get("budgets")
    if not isinstance(budgets, dict):
        raise ValueError("performance budgets are not frozen")
    missing = REQUIRED_BUDGETS - set(budgets)
    if missing:
        raise ValueError("performance budgets are missing: " + ", ".join(sorted(missing)))
    for name in REQUIRED_BUDGETS:
        value = budgets[name]
        if not is_number(value) or float(value) < 0:
            raise ValueError(f"performance budget {name} is invalid")
    relative = float(budgets["visibleReadyRelativeAllowanceFraction"])
    if relative > 1:
        raise ValueError("visible-ready relative allowance must be a fraction")
    run_order = performance.get("runOrder")
    if not isinstance(run_order, list) or len(run_order) != repetitions * 2:
        raise ValueError("performance run order must schedule both workloads for every repetition")
    if run_order.count("assessmentBenchmark") != repetitions \
            or run_order.count("vocabularyPreparation") != repetitions:
        raise ValueError("performance run order is not balanced across required workloads")
    cold_warm_policy = performance.get("coldWarmPolicy")
    if not isinstance(cold_warm_policy, str) or not cold_warm_policy.strip():
        raise ValueError("performance cold/warm policy is not frozen")
    return performance


def validate_freeze_bindings(freeze: dict) -> None:
    expected = {
        "performanceEvidenceProducerSHA256": sha256_file(Path(__file__).resolve()),
        "performanceCaptureRunnerSHA256": sha256_file(CAPTURE_RUNNER),
        "performanceValidatorSHA256": sha256_file(PERF_VALIDATOR),
        "performanceBenchmarkRunnerSHA256": sha256_file(BENCHMARK_RUNNER),
        "performanceBenchmarkSourceSHA256": sha256_file(BENCHMARK_SOURCE),
    }
    for field, digest in expected.items():
        if freeze.get(field) != digest:
            raise ValueError(f"confirmatory freeze does not bind current {field}")


def build_evidence(
    *,
    freeze: dict,
    freeze_sha256: str,
    benchmark_paths: list[Path],
    control_paths: list[Path],
    preparation_paths: list[Path],
    control_resource_paths: list[Path],
    preparation_resource_paths: list[Path],
    validate_app_captures: bool = True,
) -> dict:
    performance = require_frozen_performance_contract(freeze)
    validate_freeze_bindings(freeze)
    not_before = freeze_epoch(freeze)
    repetitions = performance["repetitions"]
    groups = {
        "assessment benchmark": benchmark_paths,
        "preparation control": control_paths,
        "preparation capture": preparation_paths,
        "control resource": control_resource_paths,
        "preparation resource": preparation_resource_paths,
    }
    for label, values in groups.items():
        if len(values) != repetitions:
            raise ValueError(f"expected {repetitions} {label} reports; found {len(values)}")
        for index, path in enumerate(values):
            require_post_freeze(path, not_before, f"{label} repetition {index + 1}")

    checkpoint_revision = freeze.get("checkpoints", {}).get("C")
    if not isinstance(checkpoint_revision, str) or not checkpoint_revision:
        raise ValueError("performance freeze has no C checkpoint revision")
    budgets = performance["budgets"]
    benchmark_runs = []
    preparation_runs = []
    all_violations = []
    for index, path in enumerate(benchmark_paths):
        result = benchmark_result(
            load_report(path),
            budgets,
            checkpoint_revision,
            f"assessment benchmark repetition {index + 1}",
        )
        result["pathSHA256"] = sha256_file(path)
        result["repetition"] = index + 1
        benchmark_runs.append(result)
        all_violations.extend(
            f"assessment[{index + 1}].{name}" for name in result["budgetViolations"]
        )

    for index, (control_path, preparation_path, control_resource_path, preparation_resource_path) \
            in enumerate(zip(
                control_paths,
                preparation_paths,
                control_resource_paths,
                preparation_resource_paths,
            )):
        if validate_app_captures:
            run_app_validator(control_path, preparation_path, not_before)
        result = preparation_result(
            load_report(control_path),
            load_report(preparation_path),
            parse_resource_capture(control_resource_path, f"control resources repetition {index + 1}"),
            parse_resource_capture(
                preparation_resource_path,
                f"preparation resources repetition {index + 1}",
            ),
            budgets,
            checkpoint_revision,
            f"vocabulary preparation repetition {index + 1}",
        )
        result["repetition"] = index + 1
        result["controlSHA256"] = sha256_file(control_path)
        result["preparationSHA256"] = sha256_file(preparation_path)
        result["controlResourceSHA256"] = sha256_file(control_resource_path)
        result["preparationResourceSHA256"] = sha256_file(preparation_resource_path)
        preparation_runs.append(result)
        all_violations.extend(
            f"preparation[{index + 1}].{name}" for name in result["budgetViolations"]
        )

    status = "pass" if not all_violations else "fail"
    return {
        "schemaVersion": 1,
        "evidenceKind": EVIDENCE_KIND,
        "freezeSHA256": freeze_sha256,
        "protocolVersion": freeze.get("protocolVersion"),
        "checkpoints": freeze.get("checkpoints"),
        "status": status,
        "exercisedOpportunityCount": repetitions * 2,
        "gateResults": [
            {
                "gateID": GATE_ID,
                "required": True,
                "status": status,
                "panel": "scenario",
                "contrast": "candidate-vs-frozen-budget",
                "metric": "performanceBudgetViolationCount",
                "direction": "lower-is-better",
                "thresholdValue": 0,
                "thresholdSource": "endpointRegistry.thresholdValue",
                "confidenceMethod": "measured-budget",
                "value": len(all_violations),
                "violations": all_violations,
            }
        ],
        "performanceContract": performance,
        "assessmentBenchmarkRuns": benchmark_runs,
        "vocabularyPreparationRuns": preparation_runs,
        "provenance": {
            "producerSHA256": sha256_file(Path(__file__).resolve()),
            "captureRunnerSHA256": sha256_file(CAPTURE_RUNNER),
            "validatorSHA256": sha256_file(PERF_VALIDATOR),
            "benchmarkRunnerSHA256": sha256_file(BENCHMARK_RUNNER),
            "benchmarkSourceSHA256": sha256_file(BENCHMARK_SOURCE),
            "scenarioSuiteRegistrySHA256": freeze.get("scenarioSuiteRegistrySHA256"),
            "endpointRegistrySHA256": freeze.get("endpointRegistrySHA256"),
        },
        "interpretation": (
            "Every retained repetition must satisfy every frozen timing and memory budget. "
            "No favorable repetition may replace a failing one."
        ),
    }


def self_test() -> None:
    budgets = {
        "assessmentColdAllUnknownP95MS": 150.0,
        "assessmentColdCoverage98P95MS": 150.0,
        "mainThreadUninterruptedWorkP95MS": 16.0,
        "visibleReadyRelativeAllowanceFraction": 0.10,
        "visibleReadyMinimumAllowanceMS": 50.0,
        "preparationPeakRSSDeltaKB": 1024.0,
    }
    report = {
        "schemaVersion": 2,
        "metadata": {
            "configuration": "release",
            "source_revision": "candidate",
            "coverage_stopping_computation": "full-every-answer",
        },
        "cases": [
            {
                "lemmaCount": 10_000,
                "mode": "all-unknown",
                "profile": "cold",
                "p95MS": 100.0,
            },
            {
                "lemmaCount": 10_000,
                "mode": "coverage-98",
                "profile": "cold",
                "p95MS": 120.0,
            },
        ],
    }
    assert benchmark_result(report, budgets, "candidate", "self-test")["budgetViolations"] == []
    report["cases"][1]["p95MS"] = 151.0
    assert benchmark_result(report, budgets, "candidate", "self-test")["budgetViolations"] \
        == ["assessmentColdCoverage98P95MS"]

    freeze = {
        "status": "frozen",
        "performance": {
            "repetitions": 2,
            "runOrder": [
                "assessmentBenchmark",
                "vocabularyPreparation",
                "vocabularyPreparation",
                "assessmentBenchmark",
            ],
            "coldWarmPolicy": "same-machine control paired with preparation capture",
            "budgets": budgets,
        },
    }
    require_frozen_performance_contract(freeze)
    invalid = json.loads(json.dumps(freeze))
    invalid["performance"]["budgets"].pop("preparationPeakRSSDeltaKB")
    try:
        require_frozen_performance_contract(invalid)
    except ValueError as error:
        if "performance budgets are missing" not in str(error):
            raise
    else:
        raise AssertionError("missing memory budget incorrectly became confirmatory-eligible")

    with tempfile.TemporaryDirectory() as raw:
        directory = Path(raw)
        benchmark_path = directory / "benchmark.json"
        report["cases"][1]["p95MS"] = 120.0
        benchmark_path.write_text(json.dumps(report), encoding="utf-8")

        def capture_report(phase: str, *, main_thread: bool) -> dict:
            events = []
            for event in VISIBLE_READY_EVENTS:
                events.append({
                    "event": event,
                    "count": 2,
                    "samples_ms": [100.0, 110.0] if phase == "control" else [105.0, 115.0],
                })
            if main_thread:
                events.append({
                    "event": "mainThreadUninterruptedWork",
                    "count": 3,
                    "samples_ms": [5.0, 6.0, 7.0],
                })
            return {
                "schema_version": 2,
                "metadata": {
                    "configuration": "release",
                    "source_revision": "candidate",
                    "build_sha256": "build",
                    "fixture_set": "fixtures",
                    "run_id": f"run-{phase}",
                    "phase": phase,
                },
                "events": events,
            }

        control_path = directory / "control.json"
        preparation_path = directory / "preparation.json"
        control_path.write_text(json.dumps(capture_report("control", main_thread=False)), encoding="utf-8")
        preparation_path.write_text(
            json.dumps(capture_report("preparation", main_thread=True)),
            encoding="utf-8",
        )

        resource_header = (
            "sample,epoch_seconds,rss_kb,cpu_percent,cpu_time,run_id,phase,"
            "source_revision,build_sha256,fixture_set\n"
        )
        control_resource = directory / "control.resources.csv"
        preparation_resource = directory / "preparation.resources.csv"
        control_resource.write_text(
            resource_header
            + "0,1.0,1000,10,00:01,run-control,control,candidate,build,fixtures\n",
            encoding="utf-8",
        )
        preparation_resource.write_text(
            resource_header
            + "0,2.0,1500,20,00:02,run-preparation,preparation,candidate,build,fixtures\n",
            encoding="utf-8",
        )

        full_freeze = {
            **freeze,
            "protocolVersion": "self-test",
            "frozenAtUTC": "1970-01-01T00:00:00+00:00",
            "checkpoints": {"A": "a", "B": "b", "C": "candidate"},
            "scenarioSuiteRegistrySHA256": "s" * 64,
            "endpointRegistrySHA256": "e" * 64,
            "performanceEvidenceProducerSHA256": sha256_file(Path(__file__).resolve()),
            "performanceCaptureRunnerSHA256": sha256_file(CAPTURE_RUNNER),
            "performanceValidatorSHA256": sha256_file(PERF_VALIDATOR),
            "performanceBenchmarkRunnerSHA256": sha256_file(BENCHMARK_RUNNER),
            "performanceBenchmarkSourceSHA256": sha256_file(BENCHMARK_SOURCE),
        }
        full_freeze["performance"]["repetitions"] = 1
        full_freeze["performance"]["runOrder"] = [
            "assessmentBenchmark",
            "vocabularyPreparation",
        ]
        evidence = build_evidence(
            freeze=full_freeze,
            freeze_sha256="f" * 64,
            benchmark_paths=[benchmark_path],
            control_paths=[control_path],
            preparation_paths=[preparation_path],
            control_resource_paths=[control_resource],
            preparation_resource_paths=[preparation_resource],
            validate_app_captures=False,
        )
        if evidence["status"] != "pass" or evidence["gateResults"][0]["value"] != 0:
            raise AssertionError("complete synthetic performance evidence did not pass")
        measured_delta = evidence["vocabularyPreparationRuns"][0]["measurements"][
            "preparationPeakRSSDeltaKB"
        ]["measuredDeltaKB"]
        if measured_delta != 500.0:
            raise AssertionError("run-bound memory delta changed")
    print("representative-book performance evidence producer self-test passed")


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--freeze", type=Path)
    parser.add_argument("--assessment-benchmark", type=Path, action="append", default=[])
    parser.add_argument("--preparation-control", type=Path, action="append", default=[])
    parser.add_argument("--preparation-report", type=Path, action="append", default=[])
    parser.add_argument("--control-resources", type=Path, action="append", default=[])
    parser.add_argument("--preparation-resources", type=Path, action="append", default=[])
    parser.add_argument("--output", type=Path)
    parser.add_argument("--self-test", action="store_true")
    args = parser.parse_args()
    if args.self_test:
        self_test()
        return 0
    if args.freeze is None or args.output is None:
        parser.error("--freeze and --output are required")
    freeze = load_report(args.freeze)
    evidence = build_evidence(
        freeze=freeze,
        freeze_sha256=sha256_file(args.freeze),
        benchmark_paths=args.assessment_benchmark,
        control_paths=args.preparation_control,
        preparation_paths=args.preparation_report,
        control_resource_paths=args.control_resources,
        preparation_resource_paths=args.preparation_resources,
    )
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(evidence, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    print(f"wrote representative-book performance evidence: {args.output}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
