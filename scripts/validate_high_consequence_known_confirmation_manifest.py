#!/usr/bin/env python3
"""Validate the frozen high-consequence confirmation feasibility reservation."""

from __future__ import annotations

import argparse
import copy
import hashlib
import json
from pathlib import Path


class ValidationError(ValueError):
    pass


EXPECTED_REVISION = "edf5106de2c45b680e8f9a0e9e4177798496c1bb"
MANIFEST_KEYS = {
    "schemaVersion",
    "dataRole",
    "reservationStatus",
    "seed",
    "sourceMechanismEvidence",
    "candidate",
    "workload",
    "decisionRule",
    "requiredExternalEvidence",
    "forbiddenAccess",
    "outcomes",
    "consumedAtRevision",
}
SOURCE_MECHANISM_EVIDENCE = {
    "analysis": "docs/plans/vocabulary-validation-evidence/warm-question-path-forensic-analysis-v2.json",
    "analysisSHA256": "a0d89e116959c49980c9a9070485659eacd74d1a9b9bcac87e53bb68ec245f09",
    "interpretation": "selected-case mechanism evidence only; acceptance cases use a fresh seed",
}
CANDIDATE = {
    "name": "high-consequence-known-double-confirmation-v1",
    "eligibility": "an answered item has known-supporting evidence and its occurrence count alone exceeds the target miss-mass budget",
    "missMassBudget": "floor((1 - targetCoverage) * assessableOccurrenceMass)",
    "confirmationTiming": "after the natural assessment path and before final deck publication",
    "independentArm": "draw occasion-1 evidence from the frozen response model using an independent deterministic seed",
    "fullyCorrelatedArm": "reuse the original evidence as a negative control",
    "selectionRule": "retain the production deck; additionally select an eligible item when its confirmation is missing, excluded, or does not support known",
    "posteriorAndThetaUpdated": False,
    "questionPathUpdated": False,
    "maximumTotalQuestions": 80,
    "productionActivation": False,
}
WORKLOAD = {
    "scenarios": [
        "stable-overlap",
        "noisy-history",
        "biased-self-verification",
        "easy-history-hard-evaluation",
        "hard-history-easy-evaluation",
        "changed-difficulty-distribution",
        "ability-drift",
        "low-lexical-overlap",
    ],
    "learnersPerScenario": 128,
    "plannedRows": 1024,
    "historyDocumentCount": 3,
    "lemmaCount": 60,
    "fixedBudget": 60,
    "targetCoverage": 0.98,
    "retainEveryRow": True,
}
DECISION_RULE = {
    "materialCoverageDegradation": -0.02,
    "independentArmMaximumMaterialTailCount": 0,
    "independentArmMinimumMeanCoverageDifference": -0.005,
    "independentArmMinimumMeanQuestionReduction": 0.5,
    "fullyCorrelatedArmIsNegativeControl": True,
    "reportConfirmationCountDistribution": True,
    "reportAddedKnownCardCountAndMass": True,
    "noApprovedUXCostThreshold": True,
    "passingDoesNotAuthorizeProduction": True,
    "failureAction": "retain adverse evidence; do not tune occurrence eligibility or confirmation semantics from this run",
}
REQUIRED_EXTERNAL_EVIDENCE = {
    "repeatResponseCorrelation": True,
    "userBurdenAcceptability": True,
    "realLearnerCoverageAndPrecision": True,
}
FORBIDDEN_ACCESS = {
    "selectedForensicCasesAsAcceptanceSet": True,
    "developmentConfirmation": True,
    "releaseHoldout": True,
    "consumedPOSHeldout": True,
    "privateGUIFixtures": True,
    "userDatabases": True,
}
OUTCOMES = {
    "executionSourceRevision": EXPECTED_REVISION,
    "semanticReport": "docs/plans/vocabulary-validation-evidence/high-consequence-known-confirmation-report-v1.json",
    "semanticReportSHA256": "a3b8ce50ed4baed22c9da656615d8f3a8a12f241f8684a3d4acba3dd1afb2b19",
    "analysis": "docs/plans/vocabulary-validation-evidence/high-consequence-known-confirmation-analysis-v1.json",
    "analysisSHA256": "5870bcbe34734a473b794294e96d2c48c523ec5aba73b8ab41346e38ed650d35",
    "retainedRuns": 1024,
    "eligibleRuns": 1013,
    "productionMaterialTailCount": 40,
    "independentArmMaterialTailCount": 32,
    "independentArmWorstCoverageDifference": -0.042226221791499374,
    "independentArmMeanQuestionReduction": 0.6259641610852745,
    "meanConfirmationCount": 5.350444225074037,
    "addedKnownCardCount": 274,
    "addedUnknownCardCount": 31,
    "candidatePass": False,
    "decision": "reject-feasibility-candidate",
}


def require(condition, message):
    if not condition:
        raise ValidationError(message)


def require_exact_keys(value, expected, message):
    require(isinstance(value, dict) and set(value) == set(expected), message)


def same_json(actual, expected):
    """Compare JSON values without Python's bool/int equality ambiguity."""
    if type(actual) is not type(expected):
        return False
    if isinstance(expected, dict):
        return set(actual) == set(expected) and all(
            same_json(actual[key], expected[key]) for key in expected
        )
    if isinstance(expected, list):
        return len(actual) == len(expected) and all(
            same_json(left, right) for left, right in zip(actual, expected)
        )
    return actual == expected


def verify_locked_file(root, relative_path, expected_path, expected_sha256, label):
    require(relative_path == expected_path, f"{label} path changed")
    path = Path(relative_path)
    require(not path.is_absolute(), f"{label} path must be relative")
    resolved_root = root.resolve()
    resolved_path = (resolved_root / path).resolve()
    try:
        resolved_path.relative_to(resolved_root)
    except ValueError as error:
        raise ValidationError(f"{label} path escapes repository root") from error
    require(resolved_path.is_file(), f"{label} missing")
    actual_sha256 = hashlib.sha256(resolved_path.read_bytes()).hexdigest()
    require(actual_sha256 == expected_sha256, f"{label} checksum mismatch")


def validate(manifest, root):
    require_exact_keys(manifest, MANIFEST_KEYS, "manifest schema changed")
    require(same_json(manifest["schemaVersion"], 1), "unsupported schema")
    require(
        manifest["dataRole"] == "diagnostic-development-feasibility",
        "invalid data role",
    )
    status = manifest["reservationStatus"]
    require(isinstance(status, str), "invalid reservation status")
    require(
        status in {"frozen-not-executed", "consumed-candidate-rejected"},
        "invalid reservation status",
    )
    require(same_json(manifest["seed"], 20260914), "reservation seed changed")

    source = manifest["sourceMechanismEvidence"]
    require_exact_keys(
        source,
        SOURCE_MECHANISM_EVIDENCE,
        "source mechanism evidence schema changed",
    )
    require(
        same_json(source, SOURCE_MECHANISM_EVIDENCE),
        "source mechanism evidence changed",
    )
    verify_locked_file(
        root,
        source["analysis"],
        SOURCE_MECHANISM_EVIDENCE["analysis"],
        SOURCE_MECHANISM_EVIDENCE["analysisSHA256"],
        "mechanism evidence",
    )

    for field, expected, message in (
        ("candidate", CANDIDATE, "candidate contract changed"),
        ("workload", WORKLOAD, "workload contract changed"),
        ("decisionRule", DECISION_RULE, "decision rule changed"),
    ):
        require_exact_keys(manifest[field], expected, f"{field} schema changed")
        require(same_json(manifest[field], expected), message)

    for field, expected in (
        ("requiredExternalEvidence", REQUIRED_EXTERNAL_EVIDENCE),
        ("forbiddenAccess", FORBIDDEN_ACCESS),
    ):
        boundary = manifest[field]
        require_exact_keys(boundary, expected, f"{field} schema changed")
        require(
            all(boundary[key] is True for key in expected),
            f"{field} requirement relaxed",
        )

    if status == "frozen-not-executed":
        require(manifest["outcomes"] is None, "unexecuted reservation contains outcomes")
        require(
            manifest["consumedAtRevision"] is None,
            "unexecuted reservation is marked consumed",
        )
        return

    require(
        manifest["consumedAtRevision"] == EXPECTED_REVISION,
        "consumed revision changed",
    )
    outcomes = manifest["outcomes"]
    require_exact_keys(outcomes, OUTCOMES, "consumed outcomes schema changed")
    require(same_json(outcomes, OUTCOMES), "consumed outcomes changed")
    for path_key, hash_key, label in (
        ("semanticReport", "semanticReportSHA256", "semantic report"),
        ("analysis", "analysisSHA256", "decision analysis"),
    ):
        verify_locked_file(
            root,
            outcomes[path_key],
            OUTCOMES[path_key],
            OUTCOMES[hash_key],
            label,
        )


def self_test(manifest, root):
    validate(manifest, root)

    def reject(path, replacement, expected_message):
        mutation = copy.deepcopy(manifest)
        target = mutation
        for key in path[:-1]:
            target = target[key]
        target[path[-1]] = replacement
        try:
            validate(mutation, root)
        except ValidationError as error:
            if str(error) != expected_message:
                raise AssertionError(
                    (path, expected_message, str(error))
                ) from error
        else:
            raise AssertionError(f"invalid high-consequence manifest passed: {path}")

    reject(("schemaVersion",), True, "unsupported schema")
    reject(("unexpectedField",), True, "manifest schema changed")
    reject(("seed",), 20260915, "reservation seed changed")
    reject(
        ("sourceMechanismEvidence", "analysis"),
        "../../outside.json",
        "source mechanism evidence changed",
    )
    reject(
        ("sourceMechanismEvidence", "analysisSHA256"),
        "0" * 64,
        "source mechanism evidence changed",
    )
    reject(("candidate", "selectionRule"), "select every item", "candidate contract changed")
    missing_candidate = dict(CANDIDATE)
    missing_candidate.pop("selectionRule")
    reject(("candidate",), missing_candidate, "candidate schema changed")
    extra_candidate = {**CANDIDATE, "unreviewedCandidateField": True}
    reject(("candidate",), extra_candidate, "candidate schema changed")
    reject(("workload", "fixedBudget"), 61, "workload contract changed")
    reject(("decisionRule", "independentArmMaximumMaterialTailCount"), 1, "decision rule changed")

    for field, expected in (
        ("requiredExternalEvidence", REQUIRED_EXTERNAL_EVIDENCE),
        ("forbiddenAccess", FORBIDDEN_ACCESS),
    ):
        reject((field,), {}, f"{field} schema changed")
        partial = dict(expected)
        partial.pop(next(iter(partial)))
        reject((field,), partial, f"{field} schema changed")
        extra = {**expected, "unreviewedBoundary": True}
        reject((field,), extra, f"{field} schema changed")
        first_key = next(iter(expected))
        non_boolean = dict(expected)
        non_boolean[first_key] = 1
        reject((field,), non_boolean, f"{field} requirement relaxed")
        relaxed = dict(expected)
        relaxed[first_key] = False
        reject((field,), relaxed, f"{field} requirement relaxed")

    reject(("reservationStatus",), [], "invalid reservation status")
    reject(("reservationStatus",), "available-again", "invalid reservation status")
    reject(("consumedAtRevision",), "HEAD", "consumed revision changed")
    reject(("outcomes", "retainedRuns"), 1023, "consumed outcomes changed")
    reject(("outcomes", "candidatePass"), True, "consumed outcomes changed")
    reject(("outcomes", "semanticReport"), "docs/other-report.json", "consumed outcomes changed")

    missing_outcome = copy.deepcopy(manifest["outcomes"])
    missing_outcome.pop("analysisSHA256")
    reject(("outcomes",), missing_outcome, "consumed outcomes schema changed")
    extra_outcome = {**manifest["outcomes"], "unreviewedResult": 1}
    reject(("outcomes",), extra_outcome, "consumed outcomes schema changed")

    reject(("reservationStatus",), "frozen-not-executed", "unexecuted reservation contains outcomes")

    try:
        verify_locked_file(
            root,
            "../outside.json",
            "../outside.json",
            "0" * 64,
            "self-test",
        )
    except ValidationError as error:
        if str(error) != "self-test path escapes repository root":
            raise AssertionError(
                f"unexpected path-containment failure: {error}"
            ) from error
    else:
        raise AssertionError("path-containment check accepted an outside path")


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("manifest", type=Path)
    parser.add_argument("--self-test", action="store_true")
    args = parser.parse_args()
    root = Path(__file__).resolve().parents[1]
    manifest = json.loads(args.manifest.read_text())
    if args.self_test:
        self_test(manifest, root)
        print("high-consequence known confirmation manifest self-test passed")
    else:
        validate(manifest, root)
        print("high-consequence known confirmation manifest valid")


if __name__ == "__main__":
    main()
