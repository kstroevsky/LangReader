#!/usr/bin/env python3
from __future__ import annotations

import copy
import json
import hashlib
import os
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

from build_representative_book_gold_manifest import build_gold_manifest
from freeze_representative_book_experiment import (
    CORRECT_YIELD_LOSS_CONTRASTS,
    PRODUCT_GUARDRAIL_RUN_IDS,
    REQUIRED_CONFIRMATORY_CHECKS,
    REQUIRED_ENDPOINT_CONTRACTS,
    REQUIRED_ENDPOINT_FIXED_THRESHOLDS,
    REQUIRED_ENDPOINT_IDS,
    REQUIRED_ENDPOINT_THRESHOLD_SOURCES,
    REQUIRED_RUN_CONFIGURATIONS,
    REQUIRED_SCENARIO_EVIDENCE,
    require_frozen_endpoint_registry,
    require_frozen_execution_prerequisites,
    require_frozen_scenario_registry,
    require_frozen_rules,
)
from representative_book_annotation_contract import resolve_occurrence_annotation
from run_representative_book_checkpoint_exports import (
    CHECKPOINTS,
    harness_sha256,
    validate_confirmatory_freeze,
)


def annotation_pass(
    annotator: str,
    *,
    lemma: str = "record",
    part: str = "noun",
) -> dict:
    return {
        "annotatorID": annotator,
        "submittedAtUTC": "2026-10-02T10:00:00Z",
        "reviewStatus": "approved",
        "goldLemma": lemma,
        "goldPartOfSpeech": part,
        "rejectionReason": None,
    }


def occurrence() -> dict:
    return {
        "occurrenceID": "book-u1-t0",
        "sourceUnitNumber": 1,
        "sampledUnitIndex": 0,
        "utf16Location": 0,
        "utf16Length": 6,
        "surface": "record",
        "goldLemma": "",
        "goldPartOfSpeech": "",
        "reviewStatus": "unreviewed",
        "annotationPasses": [],
        "adjudication": None,
    }


def expect_error(fn, contains: str) -> None:
    try:
        fn()
    except ValueError as error:
        if contains not in str(error):
            raise AssertionError(f"expected error containing {contains!r}, got {error!r}") from error
        return
    raise AssertionError(f"expected ValueError containing {contains!r}")


def frozen_endpoint_contract(endpoint_id: str) -> dict:
    source = REQUIRED_ENDPOINT_THRESHOLD_SOURCES[endpoint_id]
    threshold = None
    if source == "endpointRegistry.thresholdValue":
        threshold = REQUIRED_ENDPOINT_FIXED_THRESHOLDS.get(endpoint_id, 0.01)
    return {
        "endpointID": endpoint_id,
        **REQUIRED_ENDPOINT_CONTRACTS[endpoint_id],
        "requiredForRelease": True,
        "thresholdValue": threshold,
        "thresholdSource": source,
    }


def frozen_analysis_contracts() -> dict:
    return {
        "comparableCoverageAnalysis": {
            "status": "frozen",
            "panel": "representative",
            "contrast": "A-requested->B-requested",
            "coverageMetric": "usefulResolvedCoverage",
            "aggregation": "equal-work-family-macro",
            "maximumAbsoluteCoverageDifference": 0.05,
        },
        "automaticQualityNonInferiority": {
            "status": "frozen",
            "panel": "ordinaryOccurrence",
            "contrast": "B-requested->C-automatic",
            "aggregation": "equal-work-family-macro-with-dependency-group-bootstrap",
            "components": [
                {
                    "metric": "usefulResolvedCoverage",
                    "direction": "higher-is-better",
                    "nonInferiorityMargin": 0.02,
                },
                {
                    "metric": "b3F1",
                    "direction": "higher-is-better",
                    "nonInferiorityMargin": 0.01,
                },
            ],
        },
        "architectureNetBenefit": {
            "status": "frozen",
            "panel": "ordinaryOccurrence",
            "contrast": "A-requested->C-automatic",
            "aggregation": "equal-work-family-macro-with-dependency-group-bootstrap",
            "components": [
                {
                    "metric": "b3F1",
                    "direction": "higher-is-better",
                    "minimumBenefit": 0.01,
                },
            ],
        },
        "productGuardrailScope": {
            "candidateRunIDs": PRODUCT_GUARDRAIL_RUN_IDS,
            "correctOutputYieldLossContrasts": CORRECT_YIELD_LOSS_CONTRASTS,
        },
    }


def test_annotation_contract() -> None:
    row = occurrence()
    row["annotationPasses"] = [annotation_pass("rater-a"), annotation_pass("rater-b")]
    row["reviewStatus"] = "approved"
    row["goldLemma"] = "record"
    row["goldPartOfSpeech"] = "noun"
    resolved = resolve_occurrence_annotation(row, require_double_annotation=True)
    assert resolved["reviewStatus"] == "approved"
    assert resolved["annotationPassCount"] == 2
    assert resolved["agreement"] == "completeAgreement"
    assert len(set(resolved["annotationPassSHA256"])) == 2

    duplicate = occurrence()
    duplicate["annotationPasses"] = [annotation_pass("same"), annotation_pass("same")]
    expect_error(
        lambda: resolve_occurrence_annotation(duplicate, require_double_annotation=True),
        "distinct annotatorID",
    )

    disagreement = occurrence()
    disagreement["annotationPasses"] = [
        annotation_pass("rater-a", part="noun"),
        annotation_pass("rater-b", part="verb"),
    ]
    expect_error(
        lambda: resolve_occurrence_annotation(disagreement, require_double_annotation=True),
        "require adjudication",
    )
    disagreement["adjudication"] = {
        "adjudicatorID": "adjudicator",
        "adjudicatedAtUTC": "2026-10-02T11:00:00Z",
        "reviewStatus": "approved",
        "goldLemma": "record",
        "goldPartOfSpeech": "verb",
        "reason": "Context establishes an infinitival verb use.",
    }
    disagreement["reviewStatus"] = "approved"
    disagreement["goldLemma"] = "record"
    disagreement["goldPartOfSpeech"] = "verb"
    resolved = resolve_occurrence_annotation(disagreement, require_double_annotation=True)
    assert resolved["goldPartOfSpeech"] == "verb"
    assert resolved["agreement"] == "disagreementAdjudicated"

    sharp_s = occurrence()
    sharp_s["annotationPasses"] = [
        annotation_pass("rater-a", lemma="Straße"),
        annotation_pass("rater-b", lemma="Strasse"),
    ]
    expect_error(
        lambda: resolve_occurrence_annotation(sharp_s, require_double_annotation=True),
        "require adjudication",
    )


def test_gold_freeze_contract() -> None:
    corpus = {
        "protocolVersion": "self-test",
        "checkpoints": {"A": "a", "B": "b", "C": "c"},
        "samplingPolicies": {
            "ordinaryOccurrence": "representative-book-ordinary-occurrence-v2",
            "representative": "representative-book-representative-v2",
            "developmentChallenge": "representative-book-challenge-v3",
        },
        "documents": [
            {
                "documentID": "book",
                "workFamilyID": "work",
                "sourceSHA256": "a" * 64,
                "dataRole": "confirmatory",
                "documentFormat": "pdf",
                "language": "en",
            }
        ],
    }
    base = {
        "schemaVersion": 3,
        "panel": "ordinaryOccurrence",
        "candidateSelectionPolicyVersion": "representative-book-ordinary-occurrence-v2",
        "sampledTextSHA256": "b" * 64,
        "source": {
            "alias": "book",
            "sourceSHA256": "a" * 64,
            "languageCode": "en",
            "documentFormat": "pdf",
            "dataRole": "confirmatory",
            "sampledUnitNumbers": [1],
            "sampledTokenCount": 1,
        },
        "anchors": [{"occurrences": [occurrence()]}],
    }
    with tempfile.TemporaryDirectory() as raw:
        directory = Path(raw)
        draft_path = directory / "draft.json"
        draft_path.write_text(json.dumps(base), encoding="utf-8")
        draft = build_gold_manifest(
            corpus,
            [draft_path],
            "confirmatory",
            "ordinaryOccurrence",
            False,
            True,
        )
        assert draft["documents"][0]["unreviewedOccurrenceCount"] == 1
        expect_error(
            lambda: build_gold_manifest(
                corpus,
                [draft_path],
                "confirmatory",
                "ordinaryOccurrence",
                True,
                True,
            ),
            "independent annotation passes",
        )

        frozen_annotation = json.loads(json.dumps(base))
        frozen_occurrence = frozen_annotation["anchors"][0]["occurrences"][0]
        frozen_occurrence["annotationPasses"] = [
            annotation_pass("rater-a"),
            annotation_pass("rater-b"),
        ]
        frozen_occurrence["reviewStatus"] = "approved"
        frozen_occurrence["goldLemma"] = "record"
        frozen_occurrence["goldPartOfSpeech"] = "noun"
        frozen_path = directory / "frozen.json"
        frozen_path.write_text(json.dumps(frozen_annotation), encoding="utf-8")
        frozen = build_gold_manifest(
            corpus,
            [frozen_path],
            "confirmatory",
            "ordinaryOccurrence",
            True,
            True,
        )
        document = frozen["documents"][0]
        assert frozen["status"] == "frozen"
        assert document["doubleAnnotatedOccurrenceCount"] == 1
        assert document["agreementOccurrenceCount"] == 1


def test_frozen_rule_prerequisites() -> None:
    incomplete = {
        "analysisStatus": "development-not-frozen",
        "bootstrap": {},
    }
    expect_error(lambda: require_frozen_rules(incomplete), "not frozen")

    rules = {
        "analysisStatus": "frozen",
        **frozen_analysis_contracts(),
        "bootstrap": {
            "primaryCluster": "dependencyGroupID",
            "sensitivityCluster": "workFamilyID",
            "replicates": 1000,
        },
        "nonInferiorityMargins": {
            "assessmentInstability": 0.01,
            "falseMergeRate": 0.01,
            "adr0001FalseMergeRate": 0.01,
            "adr0001FalseSplitRate": 0.01,
        },
        "plannedStratification": ["language"],
        "missingDataPolicy": {"fixedDenominator": True},
        "stoppingEnrollmentRule": {"automaticSplitAdequacyTarget": 250},
        "retryPolicy": {
            "allowed": "infrastructure-only",
            "maximumInfrastructureRetriesPerScheduledRun": 1,
            "allowedInfrastructureFailureClasses": ["compiler-or-runner-interruption"],
        },
        "splitAdequacy": {
            "minimumEvaluableEventsPerLanguage": 50,
            "minimumEvaluableEventsPerDependencyGroup": 1,
        },
        "coverageGuardrails": {
            "minimumUsefulResolvedCoverageByLanguage": {"en": 0.8, "de": 0.8},
            "maximumCorrectOutputYieldLossByLanguage": {"en": 0.01, "de": 0.01},
            "maximumDirectEvidenceOnlyBurdenByLanguage": {"en": 0.2, "de": 0.2},
        },
        "mergeSafetyGuardrails": {
            "maximumPredictedMergeImpurity": 0.01,
            "maximumCollisionAffectedOccurrenceRate": 0.02,
        },
        "requiredConfirmatoryChecks": sorted(REQUIRED_CONFIRMATORY_CHECKS),
    }
    require_frozen_rules(rules)
    wrong_direction = copy.deepcopy(rules)
    wrong_direction["automaticQualityNonInferiority"]["components"][0][
        "direction"
    ] = "lower-is-better"
    expect_error(
        lambda: require_frozen_rules(wrong_direction),
        "invalid direction",
    )
    unsupported_component = copy.deepcopy(rules)
    unsupported_component["automaticQualityNonInferiority"]["components"][1][
        "metric"
    ] = "unsupportedMetric"
    expect_error(
        lambda: require_frozen_rules(unsupported_component),
        "is not executable",
    )
    no_lexical_component = copy.deepcopy(rules)
    no_lexical_component["automaticQualityNonInferiority"]["components"][1] = {
        "metric": "correctOutputYield",
        "direction": "higher-is-better",
        "nonInferiorityMargin": 0.01,
    }
    expect_error(
        lambda: require_frozen_rules(no_lexical_component),
        "coverage and lexical quality",
    )
    zero_net_benefit = copy.deepcopy(rules)
    zero_net_benefit["architectureNetBenefit"]["components"][0]["minimumBenefit"] = 0
    expect_error(
        lambda: require_frozen_rules(zero_net_benefit),
        "no positive frozen benefit",
    )
    wrong_net_direction = copy.deepcopy(rules)
    wrong_net_direction["architectureNetBenefit"]["components"][0][
        "direction"
    ] = "lower-is-better"
    expect_error(
        lambda: require_frozen_rules(wrong_net_direction),
        "invalid direction",
    )
    rules["splitAdequacy"]["minimumEvaluableEventsPerLanguage"] = None
    expect_error(lambda: require_frozen_rules(rules), "minimumEvaluableEventsPerLanguage")

    registry = {
        "schemaVersion": 1,
        "status": "frozen",
        "endpoints": [
            frozen_endpoint_contract(endpoint_id)
            for endpoint_id in sorted(REQUIRED_ENDPOINT_IDS)
        ],
    }
    performance_endpoint = next(
        endpoint
        for endpoint in registry["endpoints"]
        if endpoint["endpointID"] == "performance-budget"
    )
    performance_endpoint.update({
        "panel": "scenario",
        "contrast": "candidate-vs-frozen-budget",
        "metric": "performanceBudgetViolationCount",
        "direction": "lower-is-better",
        "thresholdValue": 0,
        "confidenceMethod": "measured-budget",
    })
    require_frozen_endpoint_registry(registry)
    registry["endpoints"][0]["evidenceKind"] = "wrongEvidenceKind"
    expect_error(
        lambda: require_frozen_endpoint_registry(registry),
        "incompatible evidenceKind",
    )
    registry["endpoints"][0]["evidenceKind"] = REQUIRED_ENDPOINT_CONTRACTS[
        registry["endpoints"][0]["endpointID"]
    ]["evidenceKind"]
    registry["endpoints"][0]["thresholdValue"] = None
    expect_error(
        lambda: require_frozen_endpoint_registry(registry),
        "has no frozen threshold",
    )
    non_material_registry = {
        "schemaVersion": 1,
        "status": "frozen",
        "endpoints": [
            frozen_endpoint_contract(endpoint_id)
            for endpoint_id in sorted(REQUIRED_ENDPOINT_IDS)
        ],
    }
    precision_benefit = next(
        endpoint
        for endpoint in non_material_registry["endpoints"]
        if endpoint["endpointID"] == "adr0001-b3-precision-benefit"
    )
    precision_benefit["thresholdValue"] = 0
    expect_error(
        lambda: require_frozen_endpoint_registry(non_material_registry),
        "must freeze a positive benefit",
    )


def test_execution_prerequisite_freeze_contract() -> None:
    repo = Path(__file__).resolve().parents[1]
    with tempfile.TemporaryDirectory() as raw:
        directory = Path(raw)

        def artifact(name: str, contents: bytes) -> dict:
            path = directory / name
            path.write_bytes(contents)
            return {
                "name": name,
                "path": str(path),
                "sha256": hashlib.sha256(contents).hexdigest(),
            }

        producer = artifact("producer.py", b"producer\n")
        check = artifact("check.swift", b"check\n")
        resource = artifact("resource.bin", b"resource\n")
        extraction = artifact("extraction.swift", b"extraction\n")
        assessment_policy = artifact(
            "assessment-policy.json",
            (json.dumps({
                "schemaVersion": 1,
                "status": "frozen",
                "policyVersion": "assessment-self-test-v1",
                "assessmentMode": {"kind": "targetCoverage", "target": 0.98},
                "responseSequence": {"evidence": "reportedUnknown", "maximumQuestions": 5},
                "algorithmVersion": 7,
                "difficultyPolicy": "fixed-zero-controlled-diagnostic",
                "seedPolicy": {
                    "kind": "productionInventoryDerived",
                    "sharedNumericSeedAcrossGoldAndPredicted": True,
                },
            }, sort_keys=True) + "\n").encode(),
        )
        assessment_evaluator = artifact("assessment-evaluator.swift", b"evaluator\n")
        assessment_evaluator_wrapper = artifact("assessment-evaluator.sh", b"wrapper\n")
        assessment_validation = artifact("assessment-validation.swift", b"validation\n")
        performance_capture = artifact("performance-capture.sh", b"capture\n")
        performance_validator = artifact("performance-validator.swift", b"validator\n")
        performance_benchmark_runner = artifact("performance-benchmark.sh", b"benchmark runner\n")
        performance_benchmark_source = artifact("performance-benchmark.swift", b"benchmark source\n")
        suites = {
            "schemaVersion": 1,
            "status": "frozen",
            "protocolVersion": "self-test",
            "suites": [
                {
                    "evidenceKind": kind,
                    "gateID": f"{kind}-gate",
                    "opportunityDefinition": "one named frozen scenario",
                    "minimumExercisedOpportunities": 1,
                    "producer": producer,
                    "checks": [{
                        **check,
                        "checkID": f"{kind}-check",
                        "command": ["true"],
                        "opportunityCount": 1,
                    }],
                }
                for kind in sorted(REQUIRED_SCENARIO_EVIDENCE)
            ],
        }
        assessment_suite = next(
            suite
            for suite in suites["suites"]
            if suite["evidenceKind"] == "assessmentConsequences"
        )
        assessment_suite["checks"] = []
        assessment_suite["assessmentContract"] = {
            "primaryEndpointID": "selectedDeckSymmetricDifferenceNormalizedByUnion",
            "responsePolicy": assessment_policy,
            "swiftEvaluatorWrapper": assessment_evaluator_wrapper,
            "swiftEvaluator": assessment_evaluator,
            "validationImplementation": assessment_validation,
        }
        performance_suite = next(
            suite
            for suite in suites["suites"]
            if suite["evidenceKind"] == "performance"
        )
        performance_suite["checks"] = []
        performance_suite["performanceContract"] = {
            "captureRunner": performance_capture,
            "validator": performance_validator,
            "benchmarkRunner": performance_benchmark_runner,
            "benchmarkSource": performance_benchmark_source,
        }
        suite_path = directory / "scenario-registry.json"
        suite_bytes = (json.dumps(suites, sort_keys=True) + "\n").encode()
        suite_path.write_bytes(suite_bytes)
        prerequisites = {
            "schemaVersion": 1,
            "status": "frozen",
            "protocolVersion": "self-test",
            "panelModeInventory": {
                "ordinaryOccurrence": REQUIRED_RUN_CONFIGURATIONS,
                "representative": REQUIRED_RUN_CONFIGURATIONS,
            },
            "dependencyGrouping": {
                "manifestField": "dependencyGroupID",
                "metadataReviewCompleted": True,
            },
            "runtime": {
                "macOSVersion": "test",
                "buildNumber": "test",
                "machineArchitecture": "arm64",
                "xcodeVersion": "test",
                "swiftVersion": "6",
                "locale": "en_US_POSIX",
                "buildConfiguration": "release",
                "networkPolicy": "offline",
            },
            "resources": {
                "resourceSnapshots": [resource],
                "extractionImplementations": [extraction],
            },
            "scenarioSuiteRegistry": {
                "path": str(suite_path),
                "sha256": hashlib.sha256(suite_bytes).hexdigest(),
            },
            "performance": {
                "repetitions": 3,
                "runOrder": [
                    "assessmentBenchmark",
                    "vocabularyPreparation",
                    "vocabularyPreparation",
                    "assessmentBenchmark",
                    "assessmentBenchmark",
                    "vocabularyPreparation",
                ],
                "coldWarmPolicy": "discard one warmup then measure",
                "budgets": {
                    "assessmentColdAllUnknownP95MS": 150.0,
                    "assessmentColdCoverage98P95MS": 150.0,
                    "mainThreadUninterruptedWorkP95MS": 16.0,
                    "visibleReadyRelativeAllowanceFraction": 0.10,
                    "visibleReadyMinimumAllowanceMS": 50.0,
                    "preparationPeakRSSDeltaKB": 1024.0,
                },
            },
            "releaseDecision": {
                "owner": "release-owner",
                "independentReviewer": "reviewer",
                "decisionRecordLocation": "private/decision.json",
            },
            "privateEvidenceArchive": {
                "location": "private/archive",
                "retentionPolicy": "retain through review",
                "accessVerified": True,
            },
            "reservationBoundaries": [
                {
                    "reservationID": "reservation-v18",
                    "consumedByRepresentativeBookExperiment": False,
                }
            ],
        }
        result = require_frozen_execution_prerequisites(
            prerequisites,
            repo,
            "self-test",
        )
        assert result["scenarioSuiteRegistrySHA256"] == hashlib.sha256(suite_bytes).hexdigest()
        assert result["assessmentEvidenceProducerSHA256"] == producer["sha256"]
        assert result["assessmentResponsePolicySHA256"] == assessment_policy["sha256"]
        assert result["assessmentResponsePolicyVersion"] == "assessment-self-test-v1"
        assert result["assessmentSwiftEvaluatorWrapperSHA256"] \
            == assessment_evaluator_wrapper["sha256"]
        assert result["assessmentSwiftEvaluatorSHA256"] == assessment_evaluator["sha256"]
        assert result["assessmentValidationImplementationSHA256"] == assessment_validation["sha256"]
        assert result["assessmentPrimaryInstabilityEndpointID"] \
            == "selectedDeckSymmetricDifferenceNormalizedByUnion"
        assert result["performanceCaptureRunnerSHA256"] == performance_capture["sha256"]
        assert result["performanceValidatorSHA256"] == performance_validator["sha256"]
        assert result["performanceBenchmarkRunnerSHA256"] == performance_benchmark_runner["sha256"]
        assert result["performanceBenchmarkSourceSHA256"] == performance_benchmark_source["sha256"]

        no_shared_seed_policy = artifact(
            "assessment-policy-no-shared-seed.json",
            (json.dumps({
                "schemaVersion": 1,
                "status": "frozen",
                "policyVersion": "assessment-self-test-v1",
                "assessmentMode": {"kind": "targetCoverage", "target": 0.98},
                "responseSequence": {"evidence": "reportedUnknown", "maximumQuestions": 5},
                "algorithmVersion": 7,
                "difficultyPolicy": "fixed-zero-controlled-diagnostic",
                "seedPolicy": {
                    "kind": "productionInventoryDerived",
                    "sharedNumericSeedAcrossGoldAndPredicted": False,
                },
            }, sort_keys=True) + "\n").encode(),
        )
        no_shared_seed = json.loads(json.dumps(suites))
        next(
            suite
            for suite in no_shared_seed["suites"]
            if suite["evidenceKind"] == "assessmentConsequences"
        )["assessmentContract"]["responsePolicy"] = no_shared_seed_policy
        expect_error(
            lambda: require_frozen_scenario_registry(
                no_shared_seed,
                repo,
                "self-test",
            ),
            "no frozen shared gold/predicted seed",
        )

        malformed_command = json.loads(json.dumps(suites))
        malformed_suite = next(
            suite
            for suite in malformed_command["suites"]
            if suite["evidenceKind"] != "assessmentConsequences"
        )
        malformed_suite["checks"][0]["command"] = []
        expect_error(
            lambda: require_frozen_scenario_registry(
                malformed_command,
                repo,
                "self-test",
            ),
            "has no command",
        )

        missing_opportunity_definition = json.loads(json.dumps(suites))
        del missing_opportunity_definition["suites"][0]["opportunityDefinition"]
        expect_error(
            lambda: require_frozen_scenario_registry(
                missing_opportunity_definition,
                repo,
                "self-test",
            ),
            "has no frozen opportunity definition",
        )

        missing_opportunity_count = json.loads(json.dumps(suites))
        opportunity_suite = next(
            suite
            for suite in missing_opportunity_count["suites"]
            if suite["evidenceKind"] != "assessmentConsequences"
        )
        del opportunity_suite["checks"][0]["opportunityCount"]
        expect_error(
            lambda: require_frozen_scenario_registry(
                missing_opportunity_count,
                repo,
                "self-test",
            ),
            "has no opportunity count",
        )

        prerequisites["privateEvidenceArchive"]["accessVerified"] = False
        expect_error(
            lambda: require_frozen_execution_prerequisites(
                prerequisites,
                repo,
                "self-test",
            ),
            "archive access",
        )


def test_invariant_suite_runner_contract() -> None:
    repo = Path(__file__).resolve().parents[1]
    with tempfile.TemporaryDirectory() as raw:
        directory = Path(raw)
        fixture_repo = directory / "frozen-source"
        source = fixture_repo / "Sources/LeafReaderCore/FrozenSource.swift"
        source.parent.mkdir(parents=True)
        source.write_text("// checkpoint C source\n", encoding="utf-8")
        subprocess.run(["git", "init", "-q", str(fixture_repo)], check=True)
        subprocess.run(
            ["git", "-C", str(fixture_repo), "add", "Sources/LeafReaderCore/FrozenSource.swift"],
            check=True,
        )
        subprocess.run(
            [
                "git", "-C", str(fixture_repo),
                "-c", "user.name=Representative Book Test",
                "-c", "user.email=representative-book-test@example.invalid",
                "commit", "-qm", "Synthetic checkpoint C",
            ],
            check=True,
        )
        checkpoint_c = subprocess.check_output(
            ["git", "-C", str(fixture_repo), "rev-parse", "HEAD"],
            text=True,
        ).strip()
        runner_path = fixture_repo / "scripts/run_representative_book_invariant_suite.py"
        runner_path.parent.mkdir(parents=True)
        shutil.copyfile(repo / "scripts/run_representative_book_invariant_suite.py", runner_path)
        runner_env = {
            **os.environ,
            "PYTHONPATH": os.pathsep.join(filter(None, [
                str(repo / "scripts"), os.environ.get("PYTHONPATH"),
            ])),
        }
        check_path = directory / "check.py"
        check_path.write_text("raise SystemExit(0)\n", encoding="utf-8")
        assessment_policy_path = directory / "assessment-policy.json"
        assessment_policy_path.write_text(
            json.dumps({
                "schemaVersion": 1,
                "status": "frozen",
                "policyVersion": "assessment-self-test-v1",
                "assessmentMode": {"kind": "targetCoverage", "target": 0.98},
                "responseSequence": {"evidence": "reportedUnknown", "maximumQuestions": 5},
                "algorithmVersion": 7,
                "difficultyPolicy": "fixed-zero-controlled-diagnostic",
                "seedPolicy": {
                    "kind": "productionInventoryDerived",
                    "sharedNumericSeedAcrossGoldAndPredicted": True,
                },
            }),
            encoding="utf-8",
        )
        assessment_evaluator_path = directory / "assessment-evaluator.swift"
        assessment_evaluator_path.write_text("evaluator\n", encoding="utf-8")
        assessment_evaluator_wrapper_path = directory / "assessment-evaluator.sh"
        assessment_evaluator_wrapper_path.write_text("wrapper\n", encoding="utf-8")
        assessment_validation_path = directory / "assessment-validation.swift"
        assessment_validation_path.write_text("validation\n", encoding="utf-8")
        performance_capture_path = directory / "performance-capture.sh"
        performance_capture_path.write_text("capture\n", encoding="utf-8")
        performance_validator_path = directory / "performance-validator.swift"
        performance_validator_path.write_text("validator\n", encoding="utf-8")
        performance_benchmark_runner_path = directory / "performance-benchmark.sh"
        performance_benchmark_runner_path.write_text("benchmark runner\n", encoding="utf-8")
        performance_benchmark_source_path = directory / "performance-benchmark.swift"
        performance_benchmark_source_path.write_text("benchmark source\n", encoding="utf-8")

        def reference(path: Path) -> dict:
            return {
                "path": str(path),
                "sha256": hashlib.sha256(path.read_bytes()).hexdigest(),
            }

        gate_id_by_kind = {
            "assessmentConsequences": "adr0001-assessment-instability",
            "languageRoutingInvariants": "routing-invariant-violations",
            "lexicalReconcilerNLPDegradation": "nlp-degradation-forbidden-splits",
            "controlledCrossFormatParity": "cross-format-parity",
            "performance": "performance-budget",
        }

        suites = {
            "schemaVersion": 1,
            "status": "frozen",
            "protocolVersion": "self-test",
            "suites": [
                {
                    "evidenceKind": kind,
                    "gateID": gate_id_by_kind[kind],
                    "opportunityDefinition": "one named frozen scenario",
                    "minimumExercisedOpportunities": 2,
                    "producer": reference(runner_path),
                    "checks": [
                        {
                            **reference(check_path),
                            "checkID": f"{kind}-check",
                            "command": [sys.executable, str(check_path)],
                            "opportunityCount": 2,
                        }
                    ],
                }
                for kind in sorted(REQUIRED_SCENARIO_EVIDENCE)
            ],
        }
        assessment_suite = next(
            suite
            for suite in suites["suites"]
            if suite["evidenceKind"] == "assessmentConsequences"
        )
        assessment_suite["checks"] = []
        assessment_suite["assessmentContract"] = {
            "primaryEndpointID": "selectedDeckSymmetricDifferenceNormalizedByUnion",
            "responsePolicy": reference(assessment_policy_path),
            "swiftEvaluatorWrapper": reference(assessment_evaluator_wrapper_path),
            "swiftEvaluator": reference(assessment_evaluator_path),
            "validationImplementation": reference(assessment_validation_path),
        }
        performance_suite = next(
            suite
            for suite in suites["suites"]
            if suite["evidenceKind"] == "performance"
        )
        performance_suite["checks"] = []
        performance_suite["performanceContract"] = {
            "captureRunner": reference(performance_capture_path),
            "validator": reference(performance_validator_path),
            "benchmarkRunner": reference(performance_benchmark_runner_path),
            "benchmarkSource": reference(performance_benchmark_source_path),
        }
        registry_path = directory / "scenario-registry.json"
        registry_path.write_text(
            json.dumps(suites, sort_keys=True) + "\n",
            encoding="utf-8",
        )
        freeze = {
            "status": "frozen",
            "protocolVersion": "self-test",
            "checkpoints": {**CHECKPOINTS, "C": checkpoint_c},
            "releaseEndpointContracts": {
                "routing-invariant-violations": frozen_endpoint_contract(
                    "routing-invariant-violations"
                )
            },
            "scenarioSuiteRegistrySHA256": hashlib.sha256(
                registry_path.read_bytes()
            ).hexdigest(),
        }
        freeze_path = directory / "freeze.json"
        freeze_path.write_text(json.dumps(freeze), encoding="utf-8")
        output_path = directory / "routing-evidence.json"
        command = [
            sys.executable,
            str(runner_path),
            "--freeze",
            str(freeze_path),
            "--registry",
            str(registry_path),
            "--evidence-kind",
            "languageRoutingInvariants",
            "--output",
            str(output_path),
        ]
        completed = subprocess.run(
            command,
            cwd=fixture_repo,
            check=False,
            capture_output=True,
            text=True,
            env=runner_env,
        )
        assert completed.returncode == 0, completed.stderr
        evidence = json.loads(output_path.read_text(encoding="utf-8"))
        assert evidence["status"] == "pass"
        assert evidence["exercisedOpportunityCount"] == 2
        assert evidence["scenarioSuiteRegistrySHA256"] == freeze[
            "scenarioSuiteRegistrySHA256"
        ]

        source.write_text("// altered checkpoint C source\n", encoding="utf-8")
        altered_source = subprocess.run(
            command, cwd=fixture_repo, capture_output=True, text=True, env=runner_env,
        )
        assert altered_source.returncode != 0
        assert "production sources differ from frozen checkpoint C" in altered_source.stderr
        source.write_text("// checkpoint C source\n", encoding="utf-8")

        untracked_source = fixture_repo / "Sources/LeafReaderApp/UntrackedSource.swift"
        untracked_source.parent.mkdir(parents=True)
        untracked_source.write_text("// untracked source\n", encoding="utf-8")
        untracked = subprocess.run(
            command, cwd=fixture_repo, capture_output=True, text=True, env=runner_env,
        )
        assert untracked.returncode != 0
        assert "untracked production sources prevent checkpoint C verification" in untracked.stderr
        untracked_source.unlink()

        registry_path.write_text(
            json.dumps({**suites, "tampered": True}, sort_keys=True) + "\n",
            encoding="utf-8",
        )
        tampered = subprocess.run(
            command,
            cwd=fixture_repo,
            check=False,
            capture_output=True,
            text=True,
            env=runner_env,
        )
        assert tampered.returncode != 0
        assert "scenario registry does not match" in tampered.stderr


def test_confirmatory_bundle_panel_binding() -> None:
    repo = Path(__file__).resolve().parents[1]
    bundle = {
        "panel": "ordinaryOccurrence",
        "sourceSHA256": "a" * 64,
        "annotationSHA256": "b" * 64,
        "sampledTextSHA256": "c" * 64,
        "candidateSelectionPolicyVersion": "representative-book-ordinary-occurrence-v2",
    }
    freeze = {
        "status": "frozen",
        "checkpoints": CHECKPOINTS,
        "corpusManifestSHA256": "d" * 64,
        "analysisRulesSHA256": "e" * 64,
        "analysisCodeSHA256": "f" * 64,
        "holdoutManifestSHA256": "0" * 64,
        "goldManifestSHA256ByPanel": {
            "ordinaryOccurrence": "1" * 64,
            "representative": "2" * 64,
        },
        "samplingPolicies": {
            "ordinaryOccurrence": "representative-book-ordinary-occurrence-v2",
            "representative": "representative-book-representative-v2",
        },
        "documents": [
            {
                "panel": "ordinaryOccurrence",
                "sourceSHA256": bundle["sourceSHA256"],
                "annotationSHA256": bundle["annotationSHA256"],
                "sampledTextSHA256": bundle["sampledTextSHA256"],
                "candidateSelectionPolicyVersion": bundle[
                    "candidateSelectionPolicyVersion"
                ],
            }
        ],
        "checkpointExportHarnessSHA256": {
            checkpoint: harness_sha256(repo, checkpoint) for checkpoint in CHECKPOINTS
        },
    }
    with tempfile.TemporaryDirectory() as raw:
        path = Path(raw) / "freeze.json"
        path.write_text(json.dumps(freeze), encoding="utf-8")
        validate_confirmatory_freeze(path, bundle, repo)
        wrong_panel = dict(bundle)
        wrong_panel["panel"] = "representative"
        expect_error(
            lambda: validate_confirmatory_freeze(path, wrong_panel, repo),
            "not part of the frozen gold population",
        )


def test_confirmatory_freeze_cli() -> None:
    repo = Path(__file__).resolve().parents[1]
    checkpoints = CHECKPOINTS
    corpus = {
        "protocolVersion": "self-test",
        "checkpoints": checkpoints,
        "samplingPolicies": {
            "ordinaryOccurrence": "representative-book-ordinary-occurrence-v2",
            "representative": "representative-book-representative-v2",
        },
        "documents": [
            {
                "documentID": "book",
                "sourceSHA256": "a" * 64,
                "dataRole": "confirmatory",
                "dependencyGroupID": "dependency-book",
            }
        ],
    }
    holdout = {
        "checkpoints": checkpoints,
        "samplingPolicies": corpus["samplingPolicies"],
        "documents": corpus["documents"],
    }
    rules = {
        "analysisStatus": "frozen",
        **frozen_analysis_contracts(),
        "bootstrap": {
            "primaryCluster": "dependencyGroupID",
            "sensitivityCluster": "workFamilyID",
            "replicates": 1000,
        },
        "nonInferiorityMargins": {
            "assessmentInstability": 0.01,
            "falseMergeRate": 0.01,
            "adr0001FalseMergeRate": 0.01,
            "adr0001FalseSplitRate": 0.01,
        },
        "plannedStratification": ["language"],
        "missingDataPolicy": {"fixedDenominator": True},
        "stoppingEnrollmentRule": {"automaticSplitAdequacyTarget": 250},
        "retryPolicy": {
            "allowed": "infrastructure-only",
            "maximumInfrastructureRetriesPerScheduledRun": 1,
            "allowedInfrastructureFailureClasses": ["compiler-or-runner-interruption"],
        },
        "splitAdequacy": {
            "minimumEvaluableEventsPerLanguage": 50,
            "minimumEvaluableEventsPerDependencyGroup": 1,
        },
        "coverageGuardrails": {
            "minimumUsefulResolvedCoverageByLanguage": {"en": 0.8, "de": 0.8},
            "maximumCorrectOutputYieldLossByLanguage": {"en": 0.01, "de": 0.01},
            "maximumDirectEvidenceOnlyBurdenByLanguage": {"en": 0.2, "de": 0.2},
        },
        "mergeSafetyGuardrails": {
            "maximumPredictedMergeImpurity": 0.01,
            "maximumCollisionAffectedOccurrenceRate": 0.02,
        },
        "requiredConfirmatoryChecks": sorted(REQUIRED_CONFIRMATORY_CHECKS),
    }
    registry = {
        "schemaVersion": 1,
        "status": "frozen",
        "protocolVersion": "self-test",
        "endpoints": [
            frozen_endpoint_contract(endpoint_id)
            for endpoint_id in sorted(REQUIRED_ENDPOINT_IDS)
        ],
    }
    performance_endpoint = next(
        endpoint
        for endpoint in registry["endpoints"]
        if endpoint["endpointID"] == "performance-budget"
    )
    performance_endpoint.update({
        "panel": "scenario",
        "contrast": "candidate-vs-frozen-budget",
        "metric": "performanceBudgetViolationCount",
        "direction": "lower-is-better",
        "thresholdValue": 0,
        "confidenceMethod": "measured-budget",
    })
    amendment = {
        "status": "frozen",
        "confirmatoryExecutionAuthorized": True,
        "protocolVersion": "self-test",
        "panels": {
            panel: {"policyVersion": policy}
            for panel, policy in corpus["samplingPolicies"].items()
        },
    }
    gold_by_panel = {}
    for panel, policy in corpus["samplingPolicies"].items():
        gold_by_panel[panel] = {
            "status": "frozen",
            "dataRole": "confirmatory",
            "panel": panel,
            "checkpoints": checkpoints,
            "annotationProtocolVersion": "independent-double-annotation-v1",
            "documents": [
                {
                    "documentID": "book",
                    "sourceSHA256": "a" * 64,
                    "annotationSHA256": ("b" if panel == "ordinaryOccurrence" else "c") * 64,
                    "sampledTextSHA256": ("d" if panel == "ordinaryOccurrence" else "e") * 64,
                    "candidateSelectionPolicyVersion": policy,
                    "annotationSchemaVersion": 3,
                    "approvedOccurrenceCount": 1,
                    "rejectedOccurrenceCount": 0,
                    "unreviewedOccurrenceCount": 0,
                    "doubleAnnotatedOccurrenceCount": 1,
                }
            ],
        }

    with tempfile.TemporaryDirectory() as raw:
        directory = Path(raw)

        def write(name: str, value: dict) -> Path:
            path = directory / name
            path.write_text(json.dumps(value), encoding="utf-8")
            return path

        corpus_path = write("corpus.json", corpus)
        holdout_path = write("holdout.json", holdout)
        rules_path = write("rules.json", rules)
        registry_path = write("registry.json", registry)
        amendment_path = write("amendment.json", amendment)
        ordinary_path = write("ordinary.json", gold_by_panel["ordinaryOccurrence"])
        representative_path = write("representative.json", gold_by_panel["representative"])
        producer_path = directory / "producer.py"
        producer_path.write_text("producer\n", encoding="utf-8")
        check_path = directory / "check.swift"
        check_path.write_text("check\n", encoding="utf-8")
        resource_path = directory / "resource.bin"
        resource_path.write_bytes(b"resource\n")
        extraction_path = directory / "extraction.swift"
        extraction_path.write_text("extraction\n", encoding="utf-8")
        assessment_policy_path = directory / "assessment-policy.json"
        assessment_policy_path.write_text(
            json.dumps({
                "schemaVersion": 1,
                "status": "frozen",
                "policyVersion": "assessment-self-test-v1",
                "assessmentMode": {"kind": "targetCoverage", "target": 0.98},
                "responseSequence": {"evidence": "reportedUnknown", "maximumQuestions": 5},
                "algorithmVersion": 7,
                "difficultyPolicy": "fixed-zero-controlled-diagnostic",
                "seedPolicy": {
                    "kind": "productionInventoryDerived",
                    "sharedNumericSeedAcrossGoldAndPredicted": True,
                },
            }),
            encoding="utf-8",
        )
        assessment_evaluator_path = directory / "assessment-evaluator.swift"
        assessment_evaluator_path.write_text("evaluator\n", encoding="utf-8")
        assessment_evaluator_wrapper_path = directory / "assessment-evaluator.sh"
        assessment_evaluator_wrapper_path.write_text("wrapper\n", encoding="utf-8")
        assessment_validation_path = directory / "assessment-validation.swift"
        assessment_validation_path.write_text("validation\n", encoding="utf-8")
        performance_capture_path = directory / "performance-capture.sh"
        performance_capture_path.write_text("capture\n", encoding="utf-8")
        performance_validator_path = directory / "performance-validator.swift"
        performance_validator_path.write_text("validator\n", encoding="utf-8")
        performance_benchmark_runner_path = directory / "performance-benchmark.sh"
        performance_benchmark_runner_path.write_text("benchmark runner\n", encoding="utf-8")
        performance_benchmark_source_path = directory / "performance-benchmark.swift"
        performance_benchmark_source_path.write_text("benchmark source\n", encoding="utf-8")

        def reference(path: Path, *, name: str | None = None) -> dict:
            return {
                **({"name": name} if name else {}),
                "path": str(path),
                "sha256": hashlib.sha256(path.read_bytes()).hexdigest(),
            }

        scenario_registry = {
            "schemaVersion": 1,
            "status": "frozen",
            "protocolVersion": "self-test",
            "suites": [
                {
                    "evidenceKind": kind,
                    "gateID": f"{kind}-gate",
                    "opportunityDefinition": "one named frozen scenario",
                    "minimumExercisedOpportunities": 1,
                    "producer": reference(producer_path),
                    "checks": [
                        {
                            **reference(check_path),
                            "checkID": f"{kind}-check",
                            "command": ["true"],
                            "opportunityCount": 1,
                        }
                    ],
                }
                for kind in sorted(REQUIRED_SCENARIO_EVIDENCE)
            ],
        }
        assessment_suite = next(
            suite
            for suite in scenario_registry["suites"]
            if suite["evidenceKind"] == "assessmentConsequences"
        )
        assessment_suite["checks"] = []
        assessment_suite["assessmentContract"] = {
            "primaryEndpointID": "selectedDeckSymmetricDifferenceNormalizedByUnion",
            "responsePolicy": reference(assessment_policy_path),
            "swiftEvaluatorWrapper": reference(assessment_evaluator_wrapper_path),
            "swiftEvaluator": reference(assessment_evaluator_path),
            "validationImplementation": reference(assessment_validation_path),
        }
        performance_suite = next(
            suite
            for suite in scenario_registry["suites"]
            if suite["evidenceKind"] == "performance"
        )
        performance_suite["checks"] = []
        performance_suite["performanceContract"] = {
            "captureRunner": reference(performance_capture_path),
            "validator": reference(performance_validator_path),
            "benchmarkRunner": reference(performance_benchmark_runner_path),
            "benchmarkSource": reference(performance_benchmark_source_path),
        }
        scenario_path = write("scenario-registry.json", scenario_registry)
        prerequisites = {
            "schemaVersion": 1,
            "status": "frozen",
            "protocolVersion": "self-test",
            "panelModeInventory": {
                "ordinaryOccurrence": REQUIRED_RUN_CONFIGURATIONS,
                "representative": REQUIRED_RUN_CONFIGURATIONS,
            },
            "dependencyGrouping": {
                "manifestField": "dependencyGroupID",
                "metadataReviewCompleted": True,
            },
            "runtime": {
                "macOSVersion": "test",
                "buildNumber": "test",
                "machineArchitecture": "arm64",
                "xcodeVersion": "test",
                "swiftVersion": "6",
                "locale": "en_US_POSIX",
                "buildConfiguration": "release",
                "networkPolicy": "offline",
            },
            "resources": {
                "resourceSnapshots": [reference(resource_path, name="resource")],
                "extractionImplementations": [
                    reference(extraction_path, name="extraction")
                ],
            },
            "scenarioSuiteRegistry": reference(scenario_path),
            "performance": {
                "repetitions": 3,
                "runOrder": [
                    "assessmentBenchmark",
                    "vocabularyPreparation",
                    "vocabularyPreparation",
                    "assessmentBenchmark",
                    "assessmentBenchmark",
                    "vocabularyPreparation",
                ],
                "coldWarmPolicy": "test",
                "budgets": {
                    "assessmentColdAllUnknownP95MS": 150.0,
                    "assessmentColdCoverage98P95MS": 150.0,
                    "mainThreadUninterruptedWorkP95MS": 16.0,
                    "visibleReadyRelativeAllowanceFraction": 0.10,
                    "visibleReadyMinimumAllowanceMS": 50.0,
                    "preparationPeakRSSDeltaKB": 1024.0,
                },
            },
            "releaseDecision": {
                "owner": "owner",
                "independentReviewer": "reviewer",
                "decisionRecordLocation": "private/decision.json",
            },
            "privateEvidenceArchive": {
                "location": "private/archive",
                "retentionPolicy": "retain",
                "accessVerified": True,
            },
            "reservationBoundaries": [
                {
                    "reservationID": "reservation-v18",
                    "consumedByRepresentativeBookExperiment": False,
                }
            ],
        }
        prerequisites_path = write("execution-prerequisites.json", prerequisites)
        output_path = directory / "freeze.json"
        command = [
            sys.executable,
            str(repo / "scripts/freeze_representative_book_experiment.py"),
            "--corpus-manifest",
            str(corpus_path),
            "--holdout-manifest",
            str(holdout_path),
            "--gold-manifest",
            str(ordinary_path),
            "--gold-manifest",
            str(representative_path),
            "--analysis-rules",
            str(rules_path),
            "--endpoint-registry",
            str(registry_path),
            "--sampling-amendment",
            str(amendment_path),
            "--execution-prerequisites",
            str(prerequisites_path),
            "--output",
            str(output_path),
        ]
        subprocess.run(command, cwd=repo, check=True, capture_output=True, text=True)
        freeze = json.loads(output_path.read_text(encoding="utf-8"))
        assert freeze["goldPanels"] == ["ordinaryOccurrence", "representative"]
        assert len(freeze["documents"]) == 2
        assert freeze["panelModeInventory"]["ordinaryOccurrence"] == REQUIRED_RUN_CONFIGURATIONS
        assert freeze["scenarioSuiteRegistrySHA256"] == hashlib.sha256(
            scenario_path.read_bytes()
        ).hexdigest()
        assert freeze["assessmentEvidenceProducerSHA256"] \
            == hashlib.sha256(producer_path.read_bytes()).hexdigest()
        assert freeze["assessmentResponsePolicySHA256"] \
            == hashlib.sha256(assessment_policy_path.read_bytes()).hexdigest()
        assert freeze["assessmentResponsePolicyVersion"] == "assessment-self-test-v1"
        assert freeze["assessmentSwiftEvaluatorSHA256"] \
            == hashlib.sha256(assessment_evaluator_path.read_bytes()).hexdigest()
        assert freeze["assessmentSwiftEvaluatorWrapperSHA256"] \
            == hashlib.sha256(assessment_evaluator_wrapper_path.read_bytes()).hexdigest()
        assert freeze["assessmentValidationImplementationSHA256"] \
            == hashlib.sha256(assessment_validation_path.read_bytes()).hexdigest()
        assert freeze["assessmentPrimaryInstabilityEndpointID"] \
            == "selectedDeckSymmetricDifferenceNormalizedByUnion"

        missing_command = list(command)
        second_gold_index = len(missing_command) - 1 - missing_command[::-1].index(
            "--gold-manifest"
        )
        del missing_command[second_gold_index:second_gold_index + 2]
        missing_panel = subprocess.run(
            missing_command,
            cwd=repo,
            check=False,
            capture_output=True,
            text=True,
        )
        assert missing_panel.returncode != 0
        assert "requires both scoring panels" in missing_panel.stderr


def main() -> None:
    test_annotation_contract()
    test_gold_freeze_contract()
    test_frozen_rule_prerequisites()
    test_execution_prerequisite_freeze_contract()
    test_invariant_suite_runner_contract()
    test_confirmatory_bundle_panel_binding()
    test_confirmatory_freeze_cli()
    print("representative-book experiment contract tests passed")


if __name__ == "__main__":
    main()
