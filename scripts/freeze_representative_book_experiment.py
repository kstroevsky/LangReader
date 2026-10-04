#!/usr/bin/env python3
from __future__ import annotations

import argparse
import hashlib
import json
import math
from datetime import datetime, timezone
from pathlib import Path

from run_representative_book_checkpoint_exports import harness_sha256


REQUIRED_CONFIRMATORY_CHECKS = {
    "naturalBookCheckpointAnalysis",
    "lexicalReconcilerNLPDegradation",
    "languageRoutingInvariants",
    "controlledCrossFormatParity",
    "assessmentConsequences",
    "performance",
}

REQUIRED_ENDPOINT_CONTRACTS = {
    "adr0001-b3-precision-benefit": {
        "evidenceKind": "naturalBookCheckpointAnalysis",
        "panel": "representative",
        "contrast": "A-requested->B-requested",
        "metric": "b3PrecisionAtComparableUsefulCoverage",
        "direction": "higher-is-better",
        "confidenceMethod": "dependency-group-bootstrap-95-two-sided",
    },
    "adr0001-b3-recall-benefit": {
        "evidenceKind": "naturalBookCheckpointAnalysis",
        "panel": "representative",
        "contrast": "A-requested->B-requested",
        "metric": "b3RecallAtComparableUsefulCoverage",
        "direction": "higher-is-better",
        "confidenceMethod": "dependency-group-bootstrap-95-two-sided",
    },
    "adr0001-false-merge-noninferiority": {
        "evidenceKind": "naturalBookCheckpointAnalysis",
        "panel": "representative",
        "contrast": "A-requested->B-requested",
        "metric": "falseMergePairRateDelta",
        "direction": "lower-is-better",
        "confidenceMethod": "dependency-group-bootstrap-95-two-sided",
    },
    "adr0001-false-split-noninferiority": {
        "evidenceKind": "naturalBookCheckpointAnalysis",
        "panel": "representative",
        "contrast": "A-requested->B-requested",
        "metric": "falseSplitPairRateDelta",
        "direction": "lower-is-better",
        "confidenceMethod": "dependency-group-bootstrap-95-two-sided",
    },
    "adr0001-assessment-instability": {
        "evidenceKind": "assessmentConsequences",
        "panel": "ordinaryOccurrence",
        "contrast": "A-requested->B-requested",
        "metric": "assessmentInstabilityDelta",
        "direction": "lower-is-better",
        "confidenceMethod": "dependency-group-bootstrap-95-two-sided",
    },
    "split-decision-precision": {
        "evidenceKind": "naturalBookCheckpointAnalysis",
        "panel": "ordinaryOccurrence",
        "contrast": "per-candidate-mode",
        "metric": "actualSplitDecisionPrecision",
        "direction": "higher-is-better",
        "confidenceMethod": "wilson-95-two-sided",
    },
    "split-decision-wilson-lower": {
        "evidenceKind": "naturalBookCheckpointAnalysis",
        "panel": "ordinaryOccurrence",
        "contrast": "per-candidate-mode",
        "metric": "actualSplitDecisionPrecisionWilson95Lower",
        "direction": "higher-is-better",
        "confidenceMethod": "wilson-95-two-sided",
    },
    "false-merge-noninferiority": {
        "evidenceKind": "naturalBookCheckpointAnalysis",
        "panel": "ordinaryOccurrence",
        "contrast": "B-requested->C-requested",
        "metric": "falseMergePairRateDelta",
        "direction": "lower-is-better",
        "confidenceMethod": "dependency-group-bootstrap-95-two-sided",
    },
    "predicted-merge-impurity": {
        "evidenceKind": "naturalBookCheckpointAnalysis",
        "panel": "ordinaryOccurrence",
        "contrast": "per-candidate-mode",
        "metric": "predictedMergeImpurity",
        "direction": "lower-is-better",
        "confidenceMethod": "frozen-operating-point",
    },
    "collision-affected-occurrence-rate": {
        "evidenceKind": "naturalBookCheckpointAnalysis",
        "panel": "ordinaryOccurrence",
        "contrast": "per-candidate-mode",
        "metric": "collisionAffectedOccurrenceRate",
        "direction": "lower-is-better",
        "confidenceMethod": "frozen-operating-point",
    },
    "useful-coverage": {
        "evidenceKind": "naturalBookCheckpointAnalysis",
        "panel": "ordinaryOccurrence",
        "contrast": "per-candidate-mode-and-language",
        "metric": "usefulResolvedCoverage",
        "direction": "higher-is-better",
        "confidenceMethod": "frozen-operating-point",
    },
    "correct-output-yield-loss": {
        "evidenceKind": "naturalBookCheckpointAnalysis",
        "panel": "ordinaryOccurrence",
        "contrast": "paired-candidate-mode-and-language",
        "metric": "correctOutputYieldLoss",
        "direction": "lower-is-better",
        "confidenceMethod": "dependency-group-bootstrap-95-two-sided",
    },
    "direct-evidence-burden": {
        "evidenceKind": "naturalBookCheckpointAnalysis",
        "panel": "ordinaryOccurrence",
        "contrast": "per-candidate-mode-and-language",
        "metric": "directEvidenceOnlyBurden",
        "direction": "lower-is-better",
        "confidenceMethod": "frozen-operating-point",
    },
    "b-to-c-requested-semantic-parity": {
        "evidenceKind": "assessmentConsequences",
        "panel": "ordinaryOccurrence",
        "contrast": "B-requested->C-requested",
        "metric": "semanticParityMismatchCount",
        "direction": "lower-is-better",
        "confidenceMethod": "exact-count",
    },
    "c-automatic-quality-noninferiority": {
        "evidenceKind": "naturalBookCheckpointAnalysis",
        "panel": "ordinaryOccurrence",
        "contrast": "B-requested->C-automatic",
        "metric": "integratedLexicalQualityViolationCount",
        "direction": "lower-is-better",
        "confidenceMethod": "dependency-group-bootstrap-95-two-sided",
    },
    "a-to-c-automatic-net-benefit": {
        "evidenceKind": "naturalBookCheckpointAnalysis",
        "panel": "ordinaryOccurrence",
        "contrast": "A-requested->C-automatic",
        "metric": "integratedNetBenefitViolationCount",
        "direction": "lower-is-better",
        "confidenceMethod": "dependency-group-bootstrap-95-two-sided",
    },
    "routing-invariant-violations": {
        "evidenceKind": "languageRoutingInvariants",
        "panel": "scenario",
        "contrast": "C",
        "metric": "routingInvariantViolationCount",
        "direction": "lower-is-better",
        "confidenceMethod": "exact-count",
    },
    "nlp-degradation-forbidden-splits": {
        "evidenceKind": "lexicalReconcilerNLPDegradation",
        "panel": "scenario",
        "contrast": "B-and-C",
        "metric": "automaticSplitsWhenRequiredNLPUnavailable",
        "direction": "lower-is-better",
        "confidenceMethod": "exact-count",
    },
    "cross-format-parity": {
        "evidenceKind": "controlledCrossFormatParity",
        "panel": "scenario",
        "contrast": "PDF-EPUB-DOCX",
        "metric": "controlledSemanticParityMismatchCount",
        "direction": "lower-is-better",
        "confidenceMethod": "exact-count",
    },
    "performance-budget": {
        "evidenceKind": "performance",
        "panel": "scenario",
        "contrast": "candidate-vs-frozen-budget",
        "metric": "performanceBudgetViolationCount",
        "direction": "lower-is-better",
        "confidenceMethod": "measured-budget",
    },
}
REQUIRED_ENDPOINT_IDS = set(REQUIRED_ENDPOINT_CONTRACTS)
REQUIRED_ENDPOINT_THRESHOLD_SOURCES = {
    endpoint_id: "endpointRegistry.thresholdValue"
    for endpoint_id in REQUIRED_ENDPOINT_IDS
}
REQUIRED_ENDPOINT_THRESHOLD_SOURCES.update({
    "adr0001-false-merge-noninferiority": (
        "analysisRules.nonInferiorityMargins.adr0001FalseMergeRate"
    ),
    "adr0001-false-split-noninferiority": (
        "analysisRules.nonInferiorityMargins.adr0001FalseSplitRate"
    ),
    "false-merge-noninferiority": "analysisRules.nonInferiorityMargins.falseMergeRate",
    "predicted-merge-impurity": (
        "analysisRules.mergeSafetyGuardrails.maximumPredictedMergeImpurity"
    ),
    "collision-affected-occurrence-rate": (
        "analysisRules.mergeSafetyGuardrails.maximumCollisionAffectedOccurrenceRate"
    ),
    "useful-coverage": (
        "analysisRules.coverageGuardrails.minimumUsefulResolvedCoverageByLanguage"
    ),
    "correct-output-yield-loss": (
        "analysisRules.coverageGuardrails.maximumCorrectOutputYieldLossByLanguage"
    ),
    "direct-evidence-burden": (
        "analysisRules.coverageGuardrails.maximumDirectEvidenceOnlyBurdenByLanguage"
    ),
})
REQUIRED_ENDPOINT_FIXED_THRESHOLDS = {
    "split-decision-precision": 0.98,
    "split-decision-wilson-lower": 0.95,
    "b-to-c-requested-semantic-parity": 0,
    "c-automatic-quality-noninferiority": 0,
    "a-to-c-automatic-net-benefit": 0,
    "routing-invariant-violations": 0,
    "nlp-degradation-forbidden-splits": 0,
    "cross-format-parity": 0,
    "performance-budget": 0,
}

REQUIRED_RUN_CONFIGURATIONS = [
    "A-requested",
    "B-requested",
    "C-requested",
    "C-automatic",
]

REQUIRED_SCENARIO_EVIDENCE = {
    "assessmentConsequences",
    "languageRoutingInvariants",
    "lexicalReconcilerNLPDegradation",
    "controlledCrossFormatParity",
    "performance",
}

ASSESSMENT_PRIMARY_ENDPOINT = "selectedDeckSymmetricDifferenceNormalizedByUnion"
METRIC_SPECIFIC_SCENARIO_EVIDENCE = {"assessmentConsequences", "performance"}
PERFORMANCE_REQUIRED_BUDGETS = {
    "assessmentColdAllUnknownP95MS",
    "assessmentColdCoverage98P95MS",
    "mainThreadUninterruptedWorkP95MS",
    "visibleReadyRelativeAllowanceFraction",
    "visibleReadyMinimumAllowanceMS",
    "preparationPeakRSSDeltaKB",
}
PRODUCT_GUARDRAIL_RUN_IDS = ["B-requested", "C-requested", "C-automatic"]
CORRECT_YIELD_LOSS_CONTRASTS = [
    "A-requested->B-requested",
    "B-requested->C-requested",
    "B-requested->C-automatic",
    "A-requested->C-automatic",
]
AUTOMATIC_QUALITY_METRIC_DIRECTIONS = {
    "correctOutputYield": "higher-is-better",
    "usefulResolvedCoverage": "higher-is-better",
    "incorrectResolvedBurden": "lower-is-better",
    "abstentionRate": "lower-is-better",
    "missingOutputRate": "lower-is-better",
    "jointLemmaPartOfSpeechAccuracyWhenResolved": "higher-is-better",
    "b3Precision": "higher-is-better",
    "b3Recall": "higher-is-better",
    "b3F1": "higher-is-better",
    "falseSplitPairRate": "lower-is-better",
    "falseMergePairRate": "lower-is-better",
    "predictedMergeImpurity": "lower-is-better",
    "collisionAffectedOccurrenceRate": "lower-is-better",
}
AUTOMATIC_QUALITY_LEXICAL_METRICS = {
    "incorrectResolvedBurden",
    "jointLemmaPartOfSpeechAccuracyWhenResolved",
    "b3Precision",
    "b3Recall",
    "b3F1",
    "falseSplitPairRate",
    "falseMergePairRate",
    "predictedMergeImpurity",
    "collisionAffectedOccurrenceRate",
}


def sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def is_number(value: object) -> bool:
    return isinstance(value, (int, float)) and not isinstance(value, bool) \
        and math.isfinite(float(value))


def is_positive_int(value: object) -> bool:
    return isinstance(value, int) and not isinstance(value, bool) and value > 0


def resolve_artifact_path(repo_root: Path, raw_path: object) -> Path:
    if not isinstance(raw_path, str) or not raw_path.strip():
        raise ValueError("frozen artifact reference is missing a path")
    path = Path(raw_path)
    return path if path.is_absolute() else repo_root / path


def require_hashed_artifact(repo_root: Path, value: dict, label: str) -> Path:
    path = resolve_artifact_path(repo_root, value.get("path"))
    expected_sha = value.get("sha256")
    if not isinstance(expected_sha, str) or len(expected_sha) != 64:
        raise ValueError(f"{label} is missing a frozen SHA-256")
    if not path.is_file():
        raise ValueError(f"{label} does not exist: {path}")
    actual_sha = sha256_file(path)
    if actual_sha != expected_sha:
        raise ValueError(f"{label} SHA-256 mismatch")
    return path


def require_frozen_scenario_registry(
    registry: dict,
    repo_root: Path,
    protocol_version: object,
) -> dict:
    if registry.get("schemaVersion") != 1 or registry.get("status") != "frozen":
        raise ValueError("scenario suite registry is not frozen")
    if registry.get("protocolVersion") != protocol_version:
        raise ValueError("scenario suite registry targets a different protocol")
    suites = registry.get("suites")
    if not isinstance(suites, list) or not suites:
        raise ValueError("scenario suite registry has no suites")
    by_kind: dict[str, dict] = {}
    for suite in suites:
        kind = suite.get("evidenceKind")
        if not isinstance(kind, str) or not kind:
            raise ValueError("scenario suite is missing evidenceKind")
        if kind in by_kind:
            raise ValueError(f"duplicate scenario suite for {kind}")
        by_kind[kind] = suite
        if not isinstance(suite.get("gateID"), str) or not suite["gateID"].strip():
            raise ValueError(f"scenario suite {kind} has no frozen gateID")
        if not isinstance(suite.get("opportunityDefinition"), str) \
                or not suite["opportunityDefinition"].strip():
            raise ValueError(f"scenario suite {kind} has no frozen opportunity definition")
        if not is_positive_int(suite.get("minimumExercisedOpportunities")):
            raise ValueError(f"scenario suite {kind} has no frozen opportunity minimum")
        producer = suite.get("producer")
        if not isinstance(producer, dict):
            raise ValueError(f"scenario suite {kind} has no evidence producer")
        require_hashed_artifact(repo_root, producer, f"scenario suite {kind} producer")
        dependencies = suite.get("dependencies", [])
        if not isinstance(dependencies, list):
            raise ValueError(f"scenario suite {kind} dependencies are malformed")
        for dependency_index, dependency in enumerate(dependencies):
            if not isinstance(dependency, dict):
                raise ValueError(
                    f"scenario suite {kind} dependency {dependency_index} is malformed"
                )
            require_hashed_artifact(
                repo_root,
                dependency,
                f"scenario suite {kind} dependency {dependency_index}",
            )
        checks = suite.get("checks")
        if not isinstance(checks, list):
            raise ValueError(f"scenario suite {kind} checks are malformed")
        if kind not in METRIC_SPECIFIC_SCENARIO_EVIDENCE and not checks:
            raise ValueError(f"scenario suite {kind} has no frozen checks")
        if kind in METRIC_SPECIFIC_SCENARIO_EVIDENCE and checks:
            raise ValueError(
                f"{kind} scenario suite is metric-specific and must not use invariant checks"
            )
        for index, check in enumerate(checks):
            if not isinstance(check, dict):
                raise ValueError(f"scenario suite {kind} check {index} is malformed")
            if not isinstance(check.get("checkID"), str) or not check["checkID"].strip():
                raise ValueError(f"scenario suite {kind} check {index} has no checkID")
            command = check.get("command")
            if not isinstance(command, list) or not command \
                    or any(not isinstance(value, str) or not value for value in command):
                raise ValueError(f"scenario suite {kind} check {check['checkID']} has no command")
            if not is_positive_int(check.get("opportunityCount")):
                raise ValueError(
                    f"scenario suite {kind} check {check['checkID']} has no opportunity count"
                )
            require_hashed_artifact(
                repo_root,
                check,
                f"scenario suite {kind} check {check['checkID']}",
            )
    missing = REQUIRED_SCENARIO_EVIDENCE - set(by_kind)
    if missing:
        raise ValueError(
            "scenario suite registry is missing required evidence kinds: "
            + ", ".join(sorted(missing))
        )
    assessment = by_kind["assessmentConsequences"]
    contract = assessment.get("assessmentContract")
    if not isinstance(contract, dict):
        raise ValueError("assessment scenario suite has no frozen assessment contract")
    if contract.get("primaryEndpointID") != ASSESSMENT_PRIMARY_ENDPOINT:
        raise ValueError("assessment scenario suite has the wrong frozen primary endpoint")
    response_policy = contract.get("responsePolicy")
    swift_evaluator_wrapper = contract.get("swiftEvaluatorWrapper")
    swift_evaluator = contract.get("swiftEvaluator")
    validation_implementation = contract.get("validationImplementation")
    if not isinstance(response_policy, dict):
        raise ValueError("assessment scenario suite has no frozen response policy")
    if not isinstance(swift_evaluator_wrapper, dict):
        raise ValueError("assessment scenario suite has no frozen Swift evaluator wrapper")
    if not isinstance(swift_evaluator, dict):
        raise ValueError("assessment scenario suite has no frozen Swift evaluator")
    if not isinstance(validation_implementation, dict):
        raise ValueError("assessment scenario suite has no frozen Validation implementation")
    response_policy_path = require_hashed_artifact(
        repo_root,
        response_policy,
        "assessment response policy",
    )
    swift_evaluator_wrapper_path = require_hashed_artifact(
        repo_root,
        swift_evaluator_wrapper,
        "assessment Swift evaluator wrapper",
    )
    swift_evaluator_path = require_hashed_artifact(
        repo_root,
        swift_evaluator,
        "assessment Swift evaluator",
    )
    validation_implementation_path = require_hashed_artifact(
        repo_root,
        validation_implementation,
        "assessment Validation implementation",
    )
    try:
        policy = json.loads(response_policy_path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as error:
        raise ValueError("assessment response policy is not valid JSON") from error
    if policy.get("schemaVersion") != 1 or policy.get("status") != "frozen":
        raise ValueError("assessment response policy is not frozen")
    policy_version = policy.get("policyVersion")
    if not isinstance(policy_version, str) or not policy_version.strip():
        raise ValueError("assessment response policy has no frozen policyVersion")
    assessment_mode = policy.get("assessmentMode")
    target = assessment_mode.get("target") if isinstance(assessment_mode, dict) else None
    if not isinstance(assessment_mode, dict) or assessment_mode.get("kind") != "targetCoverage" \
            or not is_number(target) or not 0 < float(target) <= 1:
        raise ValueError("assessment response policy has no frozen target-coverage mode")
    response_sequence = policy.get("responseSequence")
    if not isinstance(response_sequence, dict) \
            or response_sequence.get("evidence") != "reportedUnknown" \
            or not isinstance(response_sequence.get("maximumQuestions"), int) \
            or isinstance(response_sequence.get("maximumQuestions"), bool) \
            or response_sequence["maximumQuestions"] < 0:
        raise ValueError("assessment response policy has no frozen reportedUnknown trajectory")
    if not is_positive_int(policy.get("algorithmVersion")):
        raise ValueError("assessment response policy has no frozen algorithm version")
    if policy.get("difficultyPolicy") != "fixed-zero-controlled-diagnostic":
        raise ValueError("assessment response policy has the wrong frozen difficulty policy")
    seed_policy = policy.get("seedPolicy")
    if not isinstance(seed_policy, dict) \
            or seed_policy.get("kind") != "productionInventoryDerived" \
            or seed_policy.get("sharedNumericSeedAcrossGoldAndPredicted") is not True:
        raise ValueError("assessment response policy has no frozen shared gold/predicted seed")
    producer_path = resolve_artifact_path(repo_root, assessment["producer"]["path"])
    bindings = {
        "assessmentEvidenceProducerSHA256": sha256_file(producer_path),
        "assessmentResponsePolicySHA256": sha256_file(response_policy_path),
        "assessmentResponsePolicyVersion": policy_version,
        "assessmentSwiftEvaluatorWrapperSHA256": sha256_file(swift_evaluator_wrapper_path),
        "assessmentSwiftEvaluatorSHA256": sha256_file(swift_evaluator_path),
        "assessmentValidationImplementationSHA256": sha256_file(validation_implementation_path),
        "assessmentPrimaryInstabilityEndpointID": ASSESSMENT_PRIMARY_ENDPOINT,
    }

    performance = by_kind["performance"]
    performance_contract = performance.get("performanceContract")
    if not isinstance(performance_contract, dict):
        raise ValueError("performance scenario suite has no frozen performance contract")
    performance_artifacts = {
        "performanceCaptureRunnerSHA256": (
            "captureRunner",
            "performance capture runner",
        ),
        "performanceValidatorSHA256": (
            "validator",
            "performance validator",
        ),
        "performanceBenchmarkRunnerSHA256": (
            "benchmarkRunner",
            "performance benchmark runner",
        ),
        "performanceBenchmarkSourceSHA256": (
            "benchmarkSource",
            "performance benchmark source",
        ),
    }
    performance_producer_path = resolve_artifact_path(
        repo_root,
        performance["producer"]["path"],
    )
    bindings["performanceEvidenceProducerSHA256"] = sha256_file(performance_producer_path)
    for output_field, (contract_field, label) in performance_artifacts.items():
        artifact = performance_contract.get(contract_field)
        if not isinstance(artifact, dict):
            raise ValueError(f"performance scenario suite has no frozen {contract_field}")
        path = require_hashed_artifact(repo_root, artifact, label)
        bindings[output_field] = sha256_file(path)
    return bindings


def require_frozen_execution_prerequisites(
    prerequisites: dict,
    repo_root: Path,
    protocol_version: object,
) -> dict:
    if prerequisites.get("schemaVersion") != 1 or prerequisites.get("status") != "frozen":
        raise ValueError("execution prerequisites are not frozen")
    if prerequisites.get("protocolVersion") != protocol_version:
        raise ValueError("execution prerequisites target a different protocol")

    panels = prerequisites.get("panelModeInventory")
    if not isinstance(panels, dict):
        raise ValueError("execution prerequisites are missing panel/mode inventory")
    for panel in ("ordinaryOccurrence", "representative"):
        if panels.get(panel) != REQUIRED_RUN_CONFIGURATIONS:
            raise ValueError(f"execution prerequisites have incomplete run modes for {panel}")

    dependency = prerequisites.get("dependencyGrouping", {})
    if dependency.get("manifestField") != "dependencyGroupID" \
            or dependency.get("metadataReviewCompleted") is not True:
        raise ValueError("dependency-group mapping has not completed metadata review")

    runtime = prerequisites.get("runtime", {})
    for field in (
        "macOSVersion",
        "buildNumber",
        "machineArchitecture",
        "xcodeVersion",
        "swiftVersion",
        "locale",
        "buildConfiguration",
        "networkPolicy",
    ):
        if not isinstance(runtime.get(field), str) or not runtime[field].strip():
            raise ValueError(f"runtime prerequisite {field} is not frozen")

    resources = prerequisites.get("resources", {})
    for collection_name in ("resourceSnapshots", "extractionImplementations"):
        artifacts = resources.get(collection_name)
        if not isinstance(artifacts, list) or not artifacts:
            raise ValueError(f"execution prerequisites have no {collection_name}")
        for index, artifact in enumerate(artifacts):
            if not isinstance(artifact, dict):
                raise ValueError(f"{collection_name} entry {index} is malformed")
            require_hashed_artifact(
                repo_root,
                artifact,
                f"{collection_name} entry {artifact.get('name', index)}",
            )

    scenario_reference = prerequisites.get("scenarioSuiteRegistry")
    if not isinstance(scenario_reference, dict):
        raise ValueError("execution prerequisites have no scenario suite registry")
    scenario_path = require_hashed_artifact(
        repo_root,
        scenario_reference,
        "scenario suite registry",
    )
    scenario_registry = json.loads(scenario_path.read_text(encoding="utf-8"))
    assessment_bindings = require_frozen_scenario_registry(
        scenario_registry,
        repo_root,
        protocol_version,
    )

    performance = prerequisites.get("performance", {})
    repetitions = performance.get("repetitions")
    if not is_positive_int(repetitions):
        raise ValueError("performance repetitions are not frozen")
    run_order = performance.get("runOrder")
    if not isinstance(run_order, list) or len(run_order) != repetitions * 2:
        raise ValueError("performance run order must schedule both workloads for every repetition")
    if run_order.count("assessmentBenchmark") != repetitions \
            or run_order.count("vocabularyPreparation") != repetitions:
        raise ValueError("performance run order is not balanced across required workloads")
    if not isinstance(performance.get("coldWarmPolicy"), str) or not performance["coldWarmPolicy"].strip():
        raise ValueError("performance cold/warm policy is not frozen")
    budgets = performance.get("budgets")
    if not isinstance(budgets, dict) or not budgets:
        raise ValueError("performance budgets are not frozen")
    missing_budgets = PERFORMANCE_REQUIRED_BUDGETS - set(budgets)
    if missing_budgets:
        raise ValueError(
            "performance budgets are missing: " + ", ".join(sorted(missing_budgets))
        )
    for name in PERFORMANCE_REQUIRED_BUDGETS:
        value = budgets[name]
        if not is_number(value) or value < 0:
            raise ValueError(f"performance budget {name} is not frozen")
    if budgets["visibleReadyRelativeAllowanceFraction"] > 1:
        raise ValueError("visible-ready relative allowance must be a fraction")

    release = prerequisites.get("releaseDecision", {})
    for field in ("owner", "independentReviewer", "decisionRecordLocation"):
        if not isinstance(release.get(field), str) or not release[field].strip():
            raise ValueError(f"release-decision {field} is not frozen")

    archive = prerequisites.get("privateEvidenceArchive", {})
    if archive.get("accessVerified") is not True:
        raise ValueError("private evidence archive access has not been verified")
    for field in ("location", "retentionPolicy"):
        if not isinstance(archive.get(field), str) or not archive[field].strip():
            raise ValueError(f"private evidence archive {field} is not frozen")

    reservations = prerequisites.get("reservationBoundaries")
    if not isinstance(reservations, list) or not reservations:
        raise ValueError("reservation boundaries are not frozen")
    for reservation in reservations:
        if not isinstance(reservation, dict) or not isinstance(reservation.get("reservationID"), str):
            raise ValueError("reservation boundary entry is malformed")
        if reservation.get("consumedByRepresentativeBookExperiment") is not False:
            raise ValueError(
                f"reservation {reservation.get('reservationID')} has been consumed or is unspecified"
            )

    return {
        "scenarioSuiteRegistrySHA256": sha256_file(scenario_path),
        "scenarioSuiteRegistryPath": prerequisites["scenarioSuiteRegistry"]["path"],
        **assessment_bindings,
    }


def require_frozen_rules(rules: dict) -> None:
    if rules.get("analysisStatus") != "frozen":
        raise ValueError("analysis rules are not frozen")
    bootstrap = rules.get("bootstrap", {})
    if bootstrap.get("primaryCluster") != "dependencyGroupID":
        raise ValueError("primary bootstrap cluster must be dependencyGroupID")
    if bootstrap.get("sensitivityCluster") != "workFamilyID":
        raise ValueError("bootstrap sensitivity cluster must be workFamilyID")
    if not is_positive_int(bootstrap.get("replicates")):
        raise ValueError("bootstrap replicate count must be a positive frozen integer")
    margins = rules.get("nonInferiorityMargins", {})
    required_margins = {
        "assessmentInstability",
        "falseMergeRate",
        "adr0001FalseMergeRate",
        "adr0001FalseSplitRate",
    }
    missing_margins = required_margins - set(margins)
    if missing_margins:
        raise ValueError(
            "non-inferiority margins are missing: " + ", ".join(sorted(missing_margins))
        )
    for name in sorted(required_margins):
        value = margins[name]
        if not is_number(value) or value < 0:
            raise ValueError(f"non-inferiority margin {name} is not frozen")
    comparable = rules.get("comparableCoverageAnalysis")
    if not isinstance(comparable, dict) or comparable.get("status") != "frozen":
        raise ValueError("comparable-coverage analysis is not frozen")
    if comparable.get("panel") != "representative" \
            or comparable.get("contrast") != "A-requested->B-requested" \
            or comparable.get("coverageMetric") != "usefulResolvedCoverage" \
            or comparable.get("aggregation") != "equal-work-family-macro":
        raise ValueError("comparable-coverage analysis contract is incompatible")
    maximum_coverage_difference = comparable.get("maximumAbsoluteCoverageDifference")
    if not is_number(maximum_coverage_difference) \
            or not 0 <= maximum_coverage_difference <= 1:
        raise ValueError("comparable-coverage analysis has no frozen coverage band")
    automatic = rules.get("automaticQualityNonInferiority")
    if not isinstance(automatic, dict) or automatic.get("status") != "frozen":
        raise ValueError("automatic-quality non-inferiority analysis is not frozen")
    if automatic.get("panel") != "ordinaryOccurrence" \
            or automatic.get("contrast") != "B-requested->C-automatic" \
            or automatic.get("aggregation") != (
                "equal-work-family-macro-with-dependency-group-bootstrap"
            ):
        raise ValueError("automatic-quality non-inferiority contract is incompatible")
    components = automatic.get("components")
    if not isinstance(components, list) or not components:
        raise ValueError("automatic-quality non-inferiority has no frozen components")
    seen_components = set()
    for component in components:
        if not isinstance(component, dict):
            raise ValueError("automatic-quality component is malformed")
        metric = component.get("metric")
        if not isinstance(metric, str) or not metric or metric in seen_components:
            raise ValueError("automatic-quality component metric is missing or duplicated")
        seen_components.add(metric)
        direction = component.get("direction")
        margin = component.get("nonInferiorityMargin")
        expected_direction = AUTOMATIC_QUALITY_METRIC_DIRECTIONS.get(metric)
        if expected_direction is None:
            raise ValueError(f"automatic-quality component {metric} is not executable")
        if direction != expected_direction:
            raise ValueError(f"automatic-quality component {metric} has invalid direction")
        if not is_number(margin) or margin < 0:
            raise ValueError(f"automatic-quality component {metric} has no frozen margin")
    if "usefulResolvedCoverage" not in seen_components \
            or not (seen_components & AUTOMATIC_QUALITY_LEXICAL_METRICS):
        raise ValueError("automatic-quality contract must include coverage and lexical quality")
    net_benefit = rules.get("architectureNetBenefit")
    if not isinstance(net_benefit, dict) or net_benefit.get("status") != "frozen":
        raise ValueError("architecture net-benefit analysis is not frozen")
    if net_benefit.get("panel") != "ordinaryOccurrence" \
            or net_benefit.get("contrast") != "A-requested->C-automatic" \
            or net_benefit.get("aggregation") != (
                "equal-work-family-macro-with-dependency-group-bootstrap"
            ):
        raise ValueError("architecture net-benefit contract is incompatible")
    net_components = net_benefit.get("components")
    if not isinstance(net_components, list) or not net_components:
        raise ValueError("architecture net-benefit has no frozen components")
    seen_net_components = set()
    for component in net_components:
        if not isinstance(component, dict):
            raise ValueError("architecture net-benefit component is malformed")
        metric = component.get("metric")
        if not isinstance(metric, str) or not metric or metric in seen_net_components:
            raise ValueError("architecture net-benefit metric is missing or duplicated")
        seen_net_components.add(metric)
        expected_direction = AUTOMATIC_QUALITY_METRIC_DIRECTIONS.get(metric)
        if expected_direction is None:
            raise ValueError(f"architecture net-benefit component {metric} is not executable")
        if component.get("direction") != expected_direction:
            raise ValueError(f"architecture net-benefit component {metric} has invalid direction")
        minimum_benefit = component.get("minimumBenefit")
        if not is_number(minimum_benefit) or minimum_benefit <= 0:
            raise ValueError(
                f"architecture net-benefit component {metric} has no positive frozen benefit"
            )
    if not (seen_net_components & AUTOMATIC_QUALITY_LEXICAL_METRICS):
        raise ValueError("architecture net-benefit must include lexical quality")
    guardrail_scope = rules.get("productGuardrailScope")
    if not isinstance(guardrail_scope, dict):
        raise ValueError("product guardrail scope is missing")
    if guardrail_scope.get("candidateRunIDs") != PRODUCT_GUARDRAIL_RUN_IDS:
        raise ValueError("product guardrail candidate runs are not frozen")
    if guardrail_scope.get("correctOutputYieldLossContrasts") != CORRECT_YIELD_LOSS_CONTRASTS:
        raise ValueError("correct-output yield-loss contrasts are not frozen")
    for field in (
        "plannedStratification",
        "missingDataPolicy",
        "stoppingEnrollmentRule",
        "retryPolicy",
    ):
        value = rules.get(field)
        if value in (None, "", [], {}):
            raise ValueError(f"analysis rules are missing frozen {field}")
    retry = rules.get("retryPolicy", {})
    retry_count = retry.get("maximumInfrastructureRetriesPerScheduledRun")
    if not isinstance(retry_count, int) or isinstance(retry_count, bool) or retry_count < 0:
        raise ValueError("retry policy must freeze a non-negative infrastructure retry count")
    retry_classes = retry.get("allowedInfrastructureFailureClasses")
    if not isinstance(retry_classes, list) or not retry_classes \
            or any(not isinstance(value, str) or not value.strip() for value in retry_classes):
        raise ValueError("retry policy must freeze explicit infrastructure failure classes")
    stopping = rules.get("stoppingEnrollmentRule", {})
    target = stopping.get("automaticSplitAdequacyTarget") if isinstance(stopping, dict) else None
    if not is_positive_int(target):
        raise ValueError("stopping/enrollment rule must freeze a positive automatic-split adequacy target")
    split_adequacy = rules.get("splitAdequacy", {})
    for field in (
        "minimumEvaluableEventsPerLanguage",
        "minimumEvaluableEventsPerDependencyGroup",
    ):
        value = split_adequacy.get(field)
        if not is_positive_int(value):
            raise ValueError(f"split adequacy {field} is not frozen")
    coverage = rules.get("coverageGuardrails", {})
    for family in (
        "minimumUsefulResolvedCoverageByLanguage",
        "maximumCorrectOutputYieldLossByLanguage",
        "maximumDirectEvidenceOnlyBurdenByLanguage",
    ):
        values = coverage.get(family)
        if not isinstance(values, dict):
            raise ValueError(f"coverage guardrail {family} is missing")
        for language in ("en", "de"):
            value = values.get(language)
            if not is_number(value) or not 0 <= value <= 1:
                raise ValueError(f"coverage guardrail {family}.{language} is not frozen")
    merge = rules.get("mergeSafetyGuardrails", {})
    for field in (
        "maximumPredictedMergeImpurity",
        "maximumCollisionAffectedOccurrenceRate",
    ):
        value = merge.get(field)
        if not is_number(value) or not 0 <= value <= 1:
            raise ValueError(f"merge safety guardrail {field} is not frozen")
    checks = rules.get("requiredConfirmatoryChecks")
    if not isinstance(checks, list) or not REQUIRED_CONFIRMATORY_CHECKS.issubset(checks):
        raise ValueError("analysis rules do not require the complete confirmatory evidence set")


def require_frozen_endpoint_registry(registry: dict) -> None:
    if registry.get("schemaVersion") != 1 or registry.get("status") != "frozen":
        raise ValueError("endpoint registry is not frozen")
    endpoints = registry.get("endpoints")
    if not isinstance(endpoints, list) or not endpoints:
        raise ValueError("endpoint registry has no endpoints")
    endpoint_ids: set[str] = set()
    for endpoint in endpoints:
        endpoint_id = endpoint.get("endpointID")
        if not isinstance(endpoint_id, str) or not endpoint_id:
            raise ValueError("endpoint registry contains an endpoint without endpointID")
        if endpoint_id in endpoint_ids:
            raise ValueError(f"endpoint registry contains duplicate endpointID {endpoint_id}")
        endpoint_ids.add(endpoint_id)
        contract = REQUIRED_ENDPOINT_CONTRACTS.get(endpoint_id)
        if contract is not None:
            for field, expected in contract.items():
                if endpoint.get(field) != expected:
                    raise ValueError(
                        f"required endpoint {endpoint_id} has incompatible {field}"
                    )
            if endpoint.get("requiredForRelease") is not True:
                raise ValueError(f"required endpoint {endpoint_id} is not required for release")
            source = endpoint.get("thresholdSource", "endpointRegistry.thresholdValue")
            if source != REQUIRED_ENDPOINT_THRESHOLD_SOURCES[endpoint_id]:
                raise ValueError(f"required endpoint {endpoint_id} has incompatible thresholdSource")
        if endpoint.get("requiredForRelease") is True:
            threshold = endpoint.get("thresholdValue")
            source = endpoint.get("thresholdSource", "endpointRegistry.thresholdValue")
            if source == "endpointRegistry.thresholdValue" and not is_number(threshold):
                raise ValueError(f"required endpoint {endpoint_id} has no frozen threshold")
            if source != "endpointRegistry.thresholdValue" and threshold is not None:
                raise ValueError(f"required endpoint {endpoint_id} duplicates its analysis threshold")
        fixed_threshold = REQUIRED_ENDPOINT_FIXED_THRESHOLDS.get(endpoint_id)
        if fixed_threshold is not None and endpoint.get("thresholdValue") != fixed_threshold:
            raise ValueError(f"required endpoint {endpoint_id} has incompatible thresholdValue")
        if endpoint_id in {
            "adr0001-b3-precision-benefit",
            "adr0001-b3-recall-benefit",
        } and (not is_number(endpoint.get("thresholdValue")) or endpoint["thresholdValue"] <= 0):
            raise ValueError(f"required endpoint {endpoint_id} must freeze a positive benefit")
    missing = REQUIRED_ENDPOINT_IDS - endpoint_ids
    if missing:
        raise ValueError(
            "endpoint registry is missing required endpoints: " + ", ".join(sorted(missing))
        )


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--corpus-manifest", type=Path, required=True)
    parser.add_argument("--holdout-manifest", type=Path, required=True)
    parser.add_argument("--gold-manifest", type=Path, action="append", required=True)
    parser.add_argument("--analysis-rules", type=Path, required=True)
    parser.add_argument("--endpoint-registry", type=Path, required=True)
    parser.add_argument("--sampling-amendment", type=Path, required=True)
    parser.add_argument("--execution-prerequisites", type=Path, required=True)
    parser.add_argument(
        "--analysis-code",
        type=Path,
        default=Path(__file__).resolve().with_name("analyze_representative_book_checkpoints.py"),
    )
    parser.add_argument(
        "--release-aggregator-code",
        type=Path,
        default=Path(__file__).resolve().with_name(
            "aggregate_representative_book_release_evidence.py"
        ),
    )
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()

    corpus = json.loads(args.corpus_manifest.read_text(encoding="utf-8"))
    holdout = json.loads(args.holdout_manifest.read_text(encoding="utf-8"))
    gold_entries = [
        (path, json.loads(path.read_text(encoding="utf-8")))
        for path in args.gold_manifest
    ]
    rules = json.loads(args.analysis_rules.read_text(encoding="utf-8"))
    endpoint_registry = json.loads(args.endpoint_registry.read_text(encoding="utf-8"))
    sampling_amendment = json.loads(args.sampling_amendment.read_text(encoding="utf-8"))
    execution_prerequisites = json.loads(
        args.execution_prerequisites.read_text(encoding="utf-8")
    )
    repo_root = Path(__file__).resolve().parents[1]
    require_frozen_rules(rules)
    require_frozen_endpoint_registry(endpoint_registry)
    if endpoint_registry.get("protocolVersion") != corpus.get("protocolVersion"):
        raise ValueError("endpoint registry targets a different protocol")
    if sampling_amendment.get("status") != "frozen":
        raise ValueError("sampling/protocol amendment is not frozen")
    if sampling_amendment.get("confirmatoryExecutionAuthorized") is not True:
        raise ValueError("sampling/protocol amendment does not authorize confirmatory execution")
    if sampling_amendment.get("protocolVersion") != corpus.get("protocolVersion"):
        raise ValueError("sampling/protocol amendment targets a different protocol")
    prerequisite_hashes = require_frozen_execution_prerequisites(
        execution_prerequisites,
        repo_root,
        corpus.get("protocolVersion"),
    )

    gold_by_panel: dict[str, tuple[Path, dict]] = {}
    for path, gold in gold_entries:
        panel = gold.get("panel")
        if panel in gold_by_panel:
            raise ValueError(f"duplicate confirmatory gold manifest for panel {panel!r}")
        if gold.get("status") != "frozen" or gold.get("dataRole") != "confirmatory":
            raise ValueError(f"{path}: confirmatory gold manifest must be frozen")
        if panel not in {"ordinaryOccurrence", "representative"}:
            raise ValueError(f"{path}: unsupported confirmatory gold panel {panel!r}")
        if gold.get("checkpoints") != corpus.get("checkpoints"):
            raise ValueError(f"{path}: gold manifest checkpoint provenance differs from corpus")
        if gold.get("annotationProtocolVersion") != "independent-double-annotation-v1":
            raise ValueError(f"{path}: confirmatory gold is missing the frozen double-annotation protocol")
        gold_by_panel[panel] = (path, gold)
    required_panels = {"ordinaryOccurrence", "representative"}
    if set(gold_by_panel) != required_panels:
        missing = ", ".join(sorted(required_panels - set(gold_by_panel)))
        raise ValueError(f"confirmatory freeze requires both scoring panels; missing: {missing}")

    if holdout.get("checkpoints") != corpus.get("checkpoints"):
        raise ValueError("holdout checkpoint provenance differs from corpus")
    expected_sampling_policies = {
        panel: corpus.get("samplingPolicies", {}).get(panel)
        for panel in sorted(required_panels)
    }
    if any(not isinstance(value, str) or not value for value in expected_sampling_policies.values()):
        raise ValueError("corpus manifest is missing one or more confirmatory sampling policies")
    if holdout.get("samplingPolicies") != expected_sampling_policies:
        raise ValueError("holdout sampling policies differ from the frozen corpus policies")
    amended_policies = {
        panel: sampling_amendment.get("panels", {}).get(panel, {}).get("policyVersion")
        for panel in required_panels
    }
    if amended_policies != expected_sampling_policies:
        raise ValueError("sampling/protocol amendment policies differ from the corpus policies")

    corpus_confirmatory = {
        row["documentID"]: row["sourceSHA256"]
        for row in corpus.get("documents", [])
        if row.get("dataRole") == "confirmatory"
    }
    holdout_documents = {
        row["documentID"]: row["sourceSHA256"] for row in holdout.get("documents", [])
    }
    if holdout_documents != corpus_confirmatory:
        raise ValueError("holdout document set differs from the frozen confirmatory corpus")
    confirmatory_rows = [
        row for row in corpus.get("documents", []) if row.get("dataRole") == "confirmatory"
    ]
    if any(
        not isinstance(row.get("dependencyGroupID"), str)
        or not row["dependencyGroupID"].strip()
        for row in confirmatory_rows
    ):
        raise ValueError("confirmatory corpus has documents without dependencyGroupID")
    for panel, (_, gold) in gold_by_panel.items():
        expected_policy = expected_sampling_policies[panel]
        gold_documents = {
            row["documentID"]: row["sourceSHA256"] for row in gold.get("documents", [])
        }
        if gold_documents != corpus_confirmatory:
            raise ValueError(f"frozen {panel} gold does not cover the complete confirmatory corpus")
        for row in gold.get("documents", []):
            if row.get("candidateSelectionPolicyVersion") != expected_policy:
                raise ValueError(
                    f"{panel} gold document {row.get('documentID')} does not use policy {expected_policy}"
                )
            if row.get("annotationSchemaVersion") != 3:
                raise ValueError(
                    f"{panel} gold document {row.get('documentID')} lacks schema-v3 annotation provenance"
                )
            if row.get("unreviewedOccurrenceCount") != 0:
                raise ValueError(
                    f"{panel} gold document {row.get('documentID')} still has unreviewed occurrences"
                )
            scoring_count = (
                row.get("approvedOccurrenceCount", 0)
                + row.get("rejectedOccurrenceCount", 0)
            )
            if row.get("doubleAnnotatedOccurrenceCount") != scoring_count:
                raise ValueError(
                    f"{panel} gold document {row.get('documentID')} is not independently double annotated"
                )

    frozen_documents = []
    for panel in sorted(gold_by_panel):
        _, gold = gold_by_panel[panel]
        frozen_documents.extend(
            {
                "panel": panel,
                "documentID": row["documentID"],
                "sourceSHA256": row["sourceSHA256"],
                "annotationSHA256": row["annotationSHA256"],
                "sampledTextSHA256": row["sampledTextSHA256"],
                "candidateSelectionPolicyVersion": row["candidateSelectionPolicyVersion"],
            }
            for row in sorted(gold["documents"], key=lambda value: value["documentID"])
        )
    representative_path, _ = gold_by_panel["representative"]
    release_endpoint_contracts = {}
    for endpoint in endpoint_registry["endpoints"]:
        endpoint_id = endpoint.get("endpointID")
        if endpoint_id not in REQUIRED_ENDPOINT_IDS:
            continue
        contract = dict(endpoint)
        contract["thresholdSource"] = endpoint.get(
            "thresholdSource",
            "endpointRegistry.thresholdValue",
        )
        release_endpoint_contracts[endpoint_id] = contract
    output = {
        "schemaVersion": 2,
        "status": "frozen",
        "protocolVersion": corpus.get("protocolVersion"),
        "frozenAtUTC": datetime.now(timezone.utc).replace(microsecond=0).isoformat(),
        "checkpoints": corpus["checkpoints"],
        "documentIDs": sorted(corpus_confirmatory),
        "documents": frozen_documents,
        "goldPanels": sorted(gold_by_panel),
        "samplingPolicies": expected_sampling_policies,
        "goldManifestSHA256ByPanel": {
            panel: sha256_file(path)
            for panel, (path, _) in sorted(gold_by_panel.items())
        },
        "goldAnnotationProtocolVersionByPanel": {
            panel: gold["annotationProtocolVersion"]
            for panel, (_, gold) in sorted(gold_by_panel.items())
        },
        "goldPanel": "representative",
        "samplingPolicy": expected_sampling_policies["representative"],
        "corpusManifestSHA256": sha256_file(args.corpus_manifest),
        "holdoutManifestSHA256": sha256_file(args.holdout_manifest),
        "goldManifestSHA256": sha256_file(representative_path),
        "analysisRulesSHA256": sha256_file(args.analysis_rules),
        "endpointRegistrySHA256": sha256_file(args.endpoint_registry),
        "releaseEndpointContracts": release_endpoint_contracts,
        "samplingAmendmentSHA256": sha256_file(args.sampling_amendment),
        "executionPrerequisitesSHA256": sha256_file(args.execution_prerequisites),
        **prerequisite_hashes,
        "analysisCodeSHA256": sha256_file(args.analysis_code),
        "releaseAggregatorCodeSHA256": sha256_file(args.release_aggregator_code),
        "checkpointExportHarnessSHA256": {
            checkpoint: harness_sha256(Path(__file__).resolve().parents[1], checkpoint)
            for checkpoint in ("A", "B", "C")
        },
        "bootstrapReplicates": rules["bootstrap"]["replicates"],
        "bootstrapPrimaryCluster": rules["bootstrap"]["primaryCluster"],
        "bootstrapSensitivityCluster": rules["bootstrap"]["sensitivityCluster"],
        "plannedStratification": rules["plannedStratification"],
        "splitAdequacy": rules["splitAdequacy"],
        "coverageGuardrails": rules["coverageGuardrails"],
        "mergeSafetyGuardrails": rules["mergeSafetyGuardrails"],
        "nonInferiorityMargins": rules["nonInferiorityMargins"],
        "comparableCoverageAnalysis": rules["comparableCoverageAnalysis"],
        "automaticQualityNonInferiority": rules["automaticQualityNonInferiority"],
        "architectureNetBenefit": rules["architectureNetBenefit"],
        "productGuardrailScope": rules["productGuardrailScope"],
        "missingDataPolicy": rules["missingDataPolicy"],
        "stoppingEnrollmentRule": rules["stoppingEnrollmentRule"],
        "retryPolicy": rules["retryPolicy"],
        "requiredConfirmatoryChecks": rules.get("requiredConfirmatoryChecks", []),
        "panelModeInventory": execution_prerequisites["panelModeInventory"],
        "runtime": execution_prerequisites["runtime"],
        "resources": execution_prerequisites["resources"],
        "performance": execution_prerequisites["performance"],
        "releaseDecision": execution_prerequisites["releaseDecision"],
        "privateEvidenceArchive": execution_prerequisites["privateEvidenceArchive"],
        "reservationBoundaries": execution_prerequisites["reservationBoundaries"],
    }
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(output, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    print(f"wrote frozen confirmatory experiment record: {args.output}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
