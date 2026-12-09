#!/usr/bin/env python3
from __future__ import annotations

import argparse
import hashlib
import json
import os
import re
import subprocess
import sys
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
REGISTRY = ROOT / "docs/plans/vocabulary-validation-evidence/representative-book-scenario-suite-registry-v1.json"
RUNNER = "scripts/run_representative_book_invariant_suite.py"
XCTEST_RUNNER = "scripts/run_swift_xctest_filter.py"
LIBRARY_RUNNER = "scripts/test_vocabulary_library_record_provider.sh"
PROTOCOL = "representative-book-validation-v1"
INVARIANT_KINDS = {
    "languageRoutingInvariants",
    "lexicalReconcilerNLPDegradation",
    "controlledCrossFormatParity",
}
METRIC_SPECIFIC_KINDS = {"assessmentConsequences", "performance"}
BLOCKED_KINDS: set[str] = set()
REQUIRED_KINDS = INVARIANT_KINDS | METRIC_SPECIFIC_KINDS | BLOCKED_KINDS
ASSESSMENT_PRODUCER = "scripts/build_representative_book_assessment_evidence.py"
ASSESSMENT_ANALYZER = "scripts/analyze_representative_book_checkpoints.py"
ASSESSMENT_EVALUATOR_WRAPPER = "scripts/evaluate_representative_book_assessment.sh"
ASSESSMENT_EVALUATOR = "scripts/evaluate_representative_book_assessment.swift"
ASSESSMENT_VALIDATION = (
    "Sources/LeafReaderValidation/Vocabulary/VocabularyAssessmentConsequenceEvaluator.swift"
)
ASSESSMENT_POLICY = (
    "docs/plans/vocabulary-validation-evidence/representative-book-assessment-response-policy-v1.json"
)
ASSESSMENT_PRIMARY_ENDPOINT = "selectedDeckSymmetricDifferenceNormalizedByUnion"
PERFORMANCE_PRODUCER = "scripts/build_representative_book_performance_evidence.py"
PERFORMANCE_CAPTURE_RUNNER = "scripts/capture_perf_baseline.sh"
PERFORMANCE_VALIDATOR = "scripts/validate_perf_capture.swift"
PERFORMANCE_BENCHMARK_RUNNER = "scripts/benchmark_vocabulary_assessment.sh"
PERFORMANCE_BENCHMARK_SOURCE = "scripts/benchmark_vocabulary_assessment.swift"


def sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def require(condition: bool, message: str) -> None:
    if not condition:
        raise ValueError(message)


def artifact_path(value: dict, label: str) -> Path:
    raw_path = value.get("path")
    require(isinstance(raw_path, str) and bool(raw_path), f"{label} has no path")
    path = Path(raw_path)
    path = path if path.is_absolute() else ROOT / path
    require(path.is_file(), f"{label} does not exist: {path}")
    expected = value.get("sha256")
    require(isinstance(expected, str) and len(expected) == 64, f"{label} has no SHA-256")
    require(sha256_file(path) == expected, f"{label} SHA-256 mismatch")
    return path


def parse_xctest_command(command: object) -> tuple[str, int] | None:
    if not isinstance(command, list):
        return None
    if len(command) != 6 or command[:2] != ["python3", XCTEST_RUNNER]:
        return None
    if command[2] != "--filter" or command[4] != "--expected-tests":
        return None
    test_filter = command[3]
    expected = command[5]
    if not isinstance(test_filter, str) or "." not in test_filter:
        return None
    try:
        expected_count = int(expected)
    except (TypeError, ValueError):
        return None
    return test_filter, expected_count


def validate_xctest_filter(check: dict, source_path: Path) -> None:
    parsed = parse_xctest_command(check.get("command"))
    require(parsed is not None, f"{check.get('checkID')}: unsupported XCTest command")
    test_filter, expected_count = parsed
    require(expected_count == 1, f"{check.get('checkID')}: expected-test count must be one")
    class_name, method_name = test_filter.rsplit(".", 1)
    text = source_path.read_text(encoding="utf-8")
    require(
        re.search(rf"\b(?:final\s+)?class\s+{re.escape(class_name)}\b", text) is not None,
        f"{check.get('checkID')}: XCTest class is not present in frozen source",
    )
    require(
        re.search(rf"\bfunc\s+{re.escape(method_name)}\s*\(", text) is not None,
        f"{check.get('checkID')}: XCTest method is not present in frozen source",
    )


def validate_invariant_suite(suite: dict) -> None:
    kind = suite["evidenceKind"]
    require(
        suite.get("developmentStatus") == "executable-development-inventory",
        f"{kind}: executable suite has wrong development status",
    )
    require(isinstance(suite.get("gateID"), str) and suite["gateID"], f"{kind}: no gateID")
    require(
        isinstance(suite.get("opportunityDefinition"), str) and suite["opportunityDefinition"].strip(),
        f"{kind}: no opportunity definition",
    )
    minimum = suite.get("minimumExercisedOpportunities")
    require(isinstance(minimum, int) and not isinstance(minimum, bool) and minimum > 0, f"{kind}: no opportunity minimum")

    producer = suite.get("producer")
    require(isinstance(producer, dict), f"{kind}: no producer")
    producer_path = artifact_path(producer, f"{kind} producer")
    require(producer_path.resolve() == (ROOT / RUNNER).resolve(), f"{kind}: wrong producer")

    dependencies = suite.get("dependencies")
    require(isinstance(dependencies, list) and dependencies, f"{kind}: no frozen dependencies")
    dependency_paths = {
        artifact_path(value, f"{kind} dependency {index}").resolve()
        for index, value in enumerate(dependencies)
    }
    require((ROOT / XCTEST_RUNNER).resolve() in dependency_paths, f"{kind}: XCTest runner is not frozen")

    checks = suite.get("checks")
    require(isinstance(checks, list) and checks, f"{kind}: no checks")
    check_ids: set[str] = set()
    total_opportunities = 0
    for index, check in enumerate(checks):
        require(isinstance(check, dict), f"{kind}: malformed check {index}")
        check_id = check.get("checkID")
        require(isinstance(check_id, str) and check_id, f"{kind}: check {index} has no ID")
        require(check_id not in check_ids, f"{kind}: duplicate checkID {check_id}")
        check_ids.add(check_id)
        count = check.get("opportunityCount")
        require(isinstance(count, int) and not isinstance(count, bool) and count > 0, f"{check_id}: invalid opportunity count")
        total_opportunities += count
        source_path = artifact_path(check, f"{kind} check {check_id}")

        command = check.get("command")
        if command == ["bash", LIBRARY_RUNNER]:
            require(kind == "languageRoutingInvariants", f"{check_id}: library runner is in wrong suite")
            require((ROOT / LIBRARY_RUNNER).resolve() in dependency_paths, f"{check_id}: library runner is not frozen")
        else:
            validate_xctest_filter(check, source_path)

    require(
        total_opportunities == minimum,
        f"{kind}: opportunity minimum {minimum} differs from complete frozen inventory {total_opportunities}",
    )


def validate_blocked_suite(suite: dict) -> None:
    kind = suite["evidenceKind"]
    require(
        isinstance(suite.get("developmentStatus"), str)
        and suite["developmentStatus"].startswith("blocked-"),
        f"{kind}: unresolved metric suite must remain explicitly blocked",
    )
    require(suite.get("opportunityDefinition") is None, f"{kind}: opportunity definition was invented")
    require(suite.get("minimumExercisedOpportunities") is None, f"{kind}: opportunity minimum was invented")
    require(suite.get("producer") is None, f"{kind}: producer was invented")
    require(suite.get("dependencies") == [], f"{kind}: dependencies were invented")
    require(suite.get("checks") == [], f"{kind}: checks were invented")


def validate_assessment_suite(suite: dict) -> None:
    kind = suite["evidenceKind"]
    require(
        suite.get("developmentStatus")
        == "metric-specific-producer-ready-blocked-on-frozen-seed-threshold-and-opportunity-contract",
        f"{kind}: metric-specific producer readiness status changed",
    )
    require(suite.get("gateID") == "adr0001-assessment-instability", f"{kind}: wrong gateID")
    require(
        suite.get("opportunityDefinition") is None,
        f"{kind}: opportunity definition was invented before freeze",
    )
    require(
        suite.get("minimumExercisedOpportunities") is None,
        f"{kind}: opportunity minimum was invented before freeze",
    )
    require(suite.get("checks") == [], f"{kind}: metric-specific suite must not use invariant checks")

    producer = suite.get("producer")
    require(isinstance(producer, dict), f"{kind}: metric-specific producer is missing")
    producer_path = artifact_path(producer, f"{kind} producer")
    require(
        producer_path.resolve() == (ROOT / ASSESSMENT_PRODUCER).resolve(),
        f"{kind}: wrong metric-specific producer",
    )

    dependencies = suite.get("dependencies")
    require(isinstance(dependencies, list) and dependencies, f"{kind}: dependencies are missing")
    dependency_paths = {
        artifact_path(value, f"{kind} dependency {index}").resolve()
        for index, value in enumerate(dependencies)
    }
    for required_path in (
        ASSESSMENT_ANALYZER,
        ASSESSMENT_EVALUATOR_WRAPPER,
        ASSESSMENT_EVALUATOR,
        ASSESSMENT_VALIDATION,
        ASSESSMENT_POLICY,
    ):
        require(
            (ROOT / required_path).resolve() in dependency_paths,
            f"{kind}: required dependency is not frozen: {required_path}",
        )

    contract = suite.get("assessmentContract")
    require(isinstance(contract, dict), f"{kind}: assessment contract is missing")
    require(
        contract.get("primaryEndpointID") == ASSESSMENT_PRIMARY_ENDPOINT,
        f"{kind}: assessment primary endpoint changed",
    )
    contract_paths = {
        "responsePolicy": ASSESSMENT_POLICY,
        "swiftEvaluatorWrapper": ASSESSMENT_EVALUATOR_WRAPPER,
        "swiftEvaluator": ASSESSMENT_EVALUATOR,
        "validationImplementation": ASSESSMENT_VALIDATION,
    }
    for field, required_path in contract_paths.items():
        value = contract.get(field)
        require(isinstance(value, dict), f"{kind}: assessment contract is missing {field}")
        path = artifact_path(value, f"{kind} assessment contract {field}")
        require(path.resolve() == (ROOT / required_path).resolve(), f"{kind}: wrong {field}")

    policy = json.loads((ROOT / ASSESSMENT_POLICY).read_text(encoding="utf-8"))
    require(
        policy.get("status") == "development-not-frozen",
        f"{kind}: development registry must not silently freeze the response policy",
    )
    seed_policy = policy.get("seedPolicy")
    require(
        isinstance(seed_policy, dict)
        and seed_policy.get("sharedNumericSeedAcrossGoldAndPredicted") is False,
        f"{kind}: unresolved shared-seed prerequisite changed without a frozen amendment",
    )


def validate_performance_suite(suite: dict) -> None:
    kind = suite["evidenceKind"]
    require(
        suite.get("developmentStatus")
        == "metric-specific-producer-ready-blocked-on-frozen-repetitions-run-order-budgets-and-capture",
        f"{kind}: metric-specific producer readiness status changed",
    )
    require(suite.get("gateID") == "performance-budget", f"{kind}: wrong gateID")
    require(
        suite.get("opportunityDefinition") is None,
        f"{kind}: opportunity definition was invented before freeze",
    )
    require(
        suite.get("minimumExercisedOpportunities") is None,
        f"{kind}: opportunity minimum was invented before freeze",
    )
    require(suite.get("checks") == [], f"{kind}: metric-specific suite must not use invariant checks")

    producer = suite.get("producer")
    require(isinstance(producer, dict), f"{kind}: metric-specific producer is missing")
    producer_path = artifact_path(producer, f"{kind} producer")
    require(
        producer_path.resolve() == (ROOT / PERFORMANCE_PRODUCER).resolve(),
        f"{kind}: wrong metric-specific producer",
    )

    dependencies = suite.get("dependencies")
    require(isinstance(dependencies, list) and dependencies, f"{kind}: dependencies are missing")
    dependency_paths = {
        artifact_path(value, f"{kind} dependency {index}").resolve()
        for index, value in enumerate(dependencies)
    }
    required_dependencies = (
        PERFORMANCE_CAPTURE_RUNNER,
        PERFORMANCE_VALIDATOR,
        PERFORMANCE_BENCHMARK_RUNNER,
        PERFORMANCE_BENCHMARK_SOURCE,
    )
    for required_path in required_dependencies:
        require(
            (ROOT / required_path).resolve() in dependency_paths,
            f"{kind}: required dependency is not frozen: {required_path}",
        )

    contract = suite.get("performanceContract")
    require(isinstance(contract, dict), f"{kind}: performance contract is missing")
    contract_paths = {
        "captureRunner": PERFORMANCE_CAPTURE_RUNNER,
        "validator": PERFORMANCE_VALIDATOR,
        "benchmarkRunner": PERFORMANCE_BENCHMARK_RUNNER,
        "benchmarkSource": PERFORMANCE_BENCHMARK_SOURCE,
    }
    for field, required_path in contract_paths.items():
        value = contract.get(field)
        require(isinstance(value, dict), f"{kind}: performance contract is missing {field}")
        path = artifact_path(value, f"{kind} performance contract {field}")
        require(path.resolve() == (ROOT / required_path).resolve(), f"{kind}: wrong {field}")


def validate_registry(value: dict) -> None:
    require(value.get("schemaVersion") == 1, "unsupported scenario registry schema")
    require(value.get("status") == "development-not-frozen", "development registry status changed")
    require(value.get("protocolVersion") == PROTOCOL, "scenario registry protocol changed")
    suites = value.get("suites")
    require(isinstance(suites, list), "scenario registry suites are missing")
    by_kind: dict[str, dict] = {}
    for suite in suites:
        require(isinstance(suite, dict), "scenario suite is malformed")
        kind = suite.get("evidenceKind")
        require(isinstance(kind, str) and kind in REQUIRED_KINDS, f"unexpected scenario evidence kind: {kind!r}")
        require(kind not in by_kind, f"duplicate scenario evidence kind: {kind}")
        by_kind[kind] = suite
    require(set(by_kind) == REQUIRED_KINDS, "scenario registry is missing required evidence kinds")
    for kind in sorted(INVARIANT_KINDS):
        validate_invariant_suite(by_kind[kind])
    validate_assessment_suite(by_kind["assessmentConsequences"])
    validate_performance_suite(by_kind["performance"])
    for kind in sorted(BLOCKED_KINDS):
        validate_blocked_suite(by_kind[kind])


def execute_invariant_suites(value: dict) -> None:
    env = {
        **os.environ,
        "CLANG_MODULE_CACHE_PATH": os.environ.get(
            "CLANG_MODULE_CACHE_PATH",
            "/private/tmp/leafreader-clang-cache",
        ),
    }
    for suite in value["suites"]:
        if suite["evidenceKind"] not in INVARIANT_KINDS:
            continue
        exercised = 0
        print(f"==> {suite['evidenceKind']}")
        for check in suite["checks"]:
            command = check["command"]
            # Static validation above restricts execution to the checked XCTest
            # wrapper and the one standalone library aggregation wrapper.
            subprocess.run(command, cwd=ROOT, env=env, check=True)
            exercised += check["opportunityCount"]
            print(f"    passed {check['checkID']} (+{check['opportunityCount']})")
        require(
            exercised == suite["minimumExercisedOpportunities"],
            f"{suite['evidenceKind']}: execution denominator changed",
        )


def self_test() -> None:
    assert parse_xctest_command([
        "python3",
        XCTEST_RUNNER,
        "--filter",
        "SampleTests.testOne",
        "--expected-tests",
        "1",
    ]) == ("SampleTests.testOne", 1)
    assert parse_xctest_command(["swift", "test"]) is None


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--registry", type=Path, default=REGISTRY)
    parser.add_argument("--execute", action="store_true")
    parser.add_argument("--self-test", action="store_true")
    args = parser.parse_args()
    if args.self_test:
        self_test()
        print("representative-book scenario registry validator self-test passed")
        return 0
    value = json.loads(args.registry.read_text(encoding="utf-8"))
    validate_registry(value)
    print("representative-book development scenario registry is internally consistent")
    if args.execute:
        execute_invariant_suites(value)
        print("representative-book development invariant suites passed")
    return 0


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except ValueError as error:
        print(error, file=sys.stderr)
        raise SystemExit(2)
