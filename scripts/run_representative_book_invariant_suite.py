#!/usr/bin/env python3
from __future__ import annotations

import argparse
import hashlib
import json
import os
import subprocess
import sys
from pathlib import Path

from freeze_representative_book_experiment import (
    require_frozen_scenario_registry,
    sha256_file,
)


ROOT = Path(__file__).resolve().parents[1]
EXACT_INVARIANT_KINDS = {
    "languageRoutingInvariants",
    "lexicalReconcilerNLPDegradation",
    "controlledCrossFormatParity",
}


def frozen_gate_contract(freeze: dict, gate_id: str, evidence_kind: str) -> dict:
    contracts = freeze.get("releaseEndpointContracts")
    if not isinstance(contracts, dict):
        raise ValueError("scenario evidence freeze has no release endpoint contracts")
    contract = contracts.get(gate_id)
    if not isinstance(contract, dict):
        raise ValueError(f"scenario evidence freeze has no endpoint contract for {gate_id}")
    if contract.get("evidenceKind") != evidence_kind or contract.get("panel") != "scenario":
        raise ValueError(f"scenario endpoint contract {gate_id} targets different evidence")
    return contract


def require_checkpoint_c_source_identity(freeze: dict, repo_root: Path) -> None:
    checkpoints = freeze.get("checkpoints")
    if not isinstance(checkpoints, dict):
        raise ValueError("scenario evidence freeze is missing checkpoint identities")
    revision = checkpoints.get("C")
    if not isinstance(revision, str) or not revision:
        raise ValueError("scenario evidence freeze is missing checkpoint C")
    comparison = subprocess.run(
        [
            "git",
            "diff",
            "--quiet",
            revision,
            "--",
            "Sources/LeafReaderCore",
            "Sources/LeafReaderApp",
        ],
        cwd=repo_root,
        check=False,
    )
    if comparison.returncode == 1:
        raise ValueError("production sources differ from frozen checkpoint C")
    if comparison.returncode != 0:
        raise ValueError("could not verify production sources against frozen checkpoint C")
    untracked = subprocess.run(
        [
            "git",
            "ls-files",
            "--others",
            "--exclude-standard",
            "--",
            "Sources/LeafReaderCore",
            "Sources/LeafReaderApp",
        ],
        cwd=repo_root,
        check=True,
        capture_output=True,
        text=True,
    )
    if untracked.stdout.strip():
        raise ValueError("untracked production sources prevent checkpoint C verification")


def require_runner_is_frozen_producer(suite: dict, repo_root: Path) -> None:
    producer = suite.get("producer")
    if not isinstance(producer, dict):
        raise ValueError("scenario suite is missing its frozen producer")
    raw_path = producer.get("path")
    if not isinstance(raw_path, str) or not raw_path:
        raise ValueError("scenario suite producer is missing its path")
    producer_path = Path(raw_path)
    if not producer_path.is_absolute():
        producer_path = repo_root / producer_path
    if producer_path.resolve() != Path(__file__).resolve():
        raise ValueError("invariant suite registry does not freeze this runner as producer")


def combine(statuses: list[str]) -> str:
    if "fail" in statuses:
        return "fail"
    if statuses and all(status == "pass" for status in statuses):
        return "pass"
    return "inconclusive"


def execute_suite(
    suite: dict,
    *,
    repo_root: Path,
    runner=subprocess.run,
) -> tuple[str, int, list[dict]]:
    results: list[dict] = []
    exercised = 0
    statuses: list[str] = []
    for check in suite["checks"]:
        command = check["command"]
        completed = runner(
            command,
            cwd=repo_root,
            check=False,
            capture_output=True,
            text=True,
            env={
                **os.environ,
                "CLANG_MODULE_CACHE_PATH": os.environ.get(
                    "CLANG_MODULE_CACHE_PATH",
                    "/private/tmp/leafreader-clang-cache",
                ),
            },
        )
        status = "pass" if completed.returncode == 0 else "fail"
        opportunity_count = check["opportunityCount"]
        exercised += opportunity_count
        statuses.append(status)
        results.append(
            {
                "checkID": check["checkID"],
                "status": status,
                "opportunityCount": opportunity_count,
                "command": command,
                "returnCode": completed.returncode,
                "stdoutSHA256": hashlib.sha256(completed.stdout.encode()).hexdigest(),
                "stderrSHA256": hashlib.sha256(completed.stderr.encode()).hexdigest(),
            }
        )
    status = combine(statuses)
    if exercised < suite["minimumExercisedOpportunities"] and status == "pass":
        status = "inconclusive"
    return status, exercised, results


def build_evidence(
    *,
    freeze: dict,
    freeze_sha256: str,
    registry_sha256: str,
    suite: dict,
    repo_root: Path,
    runner=subprocess.run,
) -> dict:
    kind = suite["evidenceKind"]
    if kind not in EXACT_INVARIANT_KINDS:
        raise ValueError(
            f"{kind} requires a metric-specific producer; the invariant runner cannot score it"
        )
    status, exercised, results = execute_suite(suite, repo_root=repo_root, runner=runner)
    minimum = suite["minimumExercisedOpportunities"]
    summary_status = status
    reason = None
    if exercised < minimum and status != "fail":
        summary_status = "inconclusive"
        reason = f"exercised {exercised} opportunities; frozen minimum is {minimum}"
    gate_id = suite.get("gateID")
    if not isinstance(gate_id, str) or not gate_id:
        raise ValueError(f"scenario suite {kind} is missing gateID")
    gate_contract = frozen_gate_contract(freeze, gate_id, kind)
    return {
        "schemaVersion": 1,
        "evidenceKind": kind,
        "freezeSHA256": freeze_sha256,
        "protocolVersion": freeze["protocolVersion"],
        "checkpoints": freeze["checkpoints"],
        "status": summary_status,
        "reason": reason,
        "exercisedOpportunityCount": exercised,
        "minimumExercisedOpportunityCount": minimum,
        "scenarioSuiteRegistrySHA256": registry_sha256,
        "gateResults": [
            {
                "gateID": gate_id,
                "required": True,
                "status": summary_status,
                "panel": gate_contract["panel"],
                "contrast": gate_contract["contrast"],
                "metric": gate_contract["metric"],
                "direction": gate_contract["direction"],
                "thresholdValue": gate_contract.get("thresholdValue"),
                "thresholdSource": gate_contract.get(
                    "thresholdSource",
                    "endpointRegistry.thresholdValue",
                ),
                "confidenceMethod": gate_contract["confidenceMethod"],
            },
            *[
                {
                    "gateID": result["checkID"],
                    "required": False,
                    "status": result["status"],
                }
                for result in results
            ],
        ],
        "checks": results,
    }


def self_test() -> None:
    class Result:
        def __init__(self, returncode: int) -> None:
            self.returncode = returncode
            self.stdout = "stdout"
            self.stderr = "stderr" if returncode else ""

    suite = {
        "evidenceKind": "languageRoutingInvariants",
        "gateID": "routing-invariant-violations",
        "minimumExercisedOpportunities": 2,
        "checks": [
            {"checkID": "one", "command": ["one"], "opportunityCount": 1},
            {"checkID": "two", "command": ["two"], "opportunityCount": 1},
        ],
    }
    freeze = {
        "protocolVersion": "self-test",
        "checkpoints": {"A": "a", "B": "b", "C": "c"},
        "releaseEndpointContracts": {
            "routing-invariant-violations": {
                "endpointID": "routing-invariant-violations",
                "evidenceKind": "languageRoutingInvariants",
                "panel": "scenario",
                "contrast": "C",
                "metric": "routingInvariantViolationCount",
                "direction": "lower-is-better",
                "thresholdValue": 0,
                "thresholdSource": "endpointRegistry.thresholdValue",
                "confidenceMethod": "exact-count",
                "requiredForRelease": True,
            }
        },
    }
    passing = build_evidence(
        freeze=freeze,
        freeze_sha256="f" * 64,
        registry_sha256="r" * 64,
        suite=suite,
        repo_root=ROOT,
        runner=lambda *args, **kwargs: Result(0),
    )
    assert passing["status"] == "pass"
    assert passing["exercisedOpportunityCount"] == 2

    calls = 0

    def one_failure(*args, **kwargs):
        nonlocal calls
        calls += 1
        return Result(1 if calls == 2 else 0)

    failing = build_evidence(
        freeze=freeze,
        freeze_sha256="f" * 64,
        registry_sha256="r" * 64,
        suite=suite,
        repo_root=ROOT,
        runner=one_failure,
    )
    assert failing["status"] == "fail"
    suite["minimumExercisedOpportunities"] = 3
    short = build_evidence(
        freeze=freeze,
        freeze_sha256="f" * 64,
        registry_sha256="r" * 64,
        suite=suite,
        repo_root=ROOT,
        runner=lambda *args, **kwargs: Result(0),
    )
    assert short["status"] == "inconclusive"

    metric_specific = dict(suite)
    metric_specific["evidenceKind"] = "assessmentConsequences"
    try:
        build_evidence(
            freeze=freeze,
            freeze_sha256="f" * 64,
            registry_sha256="r" * 64,
            suite=metric_specific,
            repo_root=ROOT,
            runner=lambda *args, **kwargs: Result(0),
        )
    except ValueError as error:
        assert "metric-specific producer" in str(error)
    else:
        raise AssertionError("metric-specific evidence unexpectedly used invariant runner")


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--freeze", type=Path)
    parser.add_argument("--registry", type=Path)
    parser.add_argument("--evidence-kind", choices=sorted(EXACT_INVARIANT_KINDS))
    parser.add_argument("--output", type=Path)
    parser.add_argument("--self-test", action="store_true")
    args = parser.parse_args()
    if args.self_test:
        self_test()
        print("representative-book invariant suite runner self-test passed")
        return 0
    if not all((args.freeze, args.registry, args.evidence_kind, args.output)):
        parser.error("--freeze, --registry, --evidence-kind, and --output are required")

    freeze = json.loads(args.freeze.read_text(encoding="utf-8"))
    if freeze.get("status") != "frozen":
        raise ValueError("scenario evidence requires a frozen execution certificate")
    freeze_sha = sha256_file(args.freeze)
    registry_sha = sha256_file(args.registry)
    if registry_sha != freeze.get("scenarioSuiteRegistrySHA256"):
        raise ValueError("scenario registry does not match the frozen execution certificate")
    require_checkpoint_c_source_identity(freeze, ROOT)
    registry = json.loads(args.registry.read_text(encoding="utf-8"))
    require_frozen_scenario_registry(registry, ROOT, freeze.get("protocolVersion"))
    suites = {
        suite["evidenceKind"]: suite for suite in registry["suites"]
    }
    suite = suites[args.evidence_kind]
    require_runner_is_frozen_producer(suite, ROOT)
    evidence = build_evidence(
        freeze=freeze,
        freeze_sha256=freeze_sha,
        registry_sha256=registry_sha,
        suite=suite,
        repo_root=ROOT,
    )
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(
        json.dumps(evidence, indent=2, sort_keys=True) + "\n",
        encoding="utf-8",
    )
    print(f"wrote representative-book {args.evidence_kind} evidence: {args.output}")
    return 0 if evidence["status"] == "pass" else 1


if __name__ == "__main__":
    raise SystemExit(main())
