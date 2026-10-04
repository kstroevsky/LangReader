#!/usr/bin/env python3
from __future__ import annotations

from aggregate_representative_book_release_evidence import aggregate
from analyze_representative_book_checkpoints import finalize_confirmatory_natural_evidence
from build_representative_book_assessment_evidence import (
    PRIMARY_ASSESSMENT_ENDPOINT,
    finalize_confirmatory_evidence,
)
from freeze_representative_book_experiment import (
    REQUIRED_ENDPOINT_CONTRACTS,
    REQUIRED_ENDPOINT_FIXED_THRESHOLDS,
    REQUIRED_ENDPOINT_THRESHOLD_SOURCES,
)


FREEZE_SHA = "f" * 64
RELEASE_ENDPOINT_CONTRACTS = {}
for _endpoint_id, _contract in REQUIRED_ENDPOINT_CONTRACTS.items():
    _source = REQUIRED_ENDPOINT_THRESHOLD_SOURCES[_endpoint_id]
    _threshold = None
    if _source == "endpointRegistry.thresholdValue":
        _threshold = REQUIRED_ENDPOINT_FIXED_THRESHOLDS.get(_endpoint_id, 0.01)
        if _endpoint_id == "adr0001-assessment-instability":
            _threshold = -0.1
    RELEASE_ENDPOINT_CONTRACTS[_endpoint_id] = {
        "endpointID": _endpoint_id,
        **_contract,
        "requiredForRelease": True,
        "thresholdValue": _threshold,
        "thresholdSource": _source,
    }
FREEZE = {
    "protocolVersion": "self-test",
    "checkpoints": {"A": "a", "B": "b", "C": "c"},
    "assessmentEvidenceProducerSHA256": "p" * 64,
    "assessmentResponsePolicySHA256": "r" * 64,
    "assessmentResponsePolicyVersion": "self-test-policy",
    "assessmentSwiftEvaluatorWrapperSHA256": "w" * 64,
    "assessmentSwiftEvaluatorSHA256": "s" * 64,
    "assessmentValidationImplementationSHA256": "v" * 64,
    "assessmentPrimaryInstabilityEndpointID":
        "selectedDeckSymmetricDifferenceNormalizedByUnion",
    "scenarioSuiteRegistrySHA256": "g" * 64,
    "endpointRegistrySHA256": "e" * 64,
    "corpusManifestSHA256": "m" * 64,
    "goldManifestSHA256ByPanel": {
        "ordinaryOccurrence": "o" * 64,
        "representative": "h" * 64,
    },
    "analysisRulesSHA256": "a" * 64,
    "analysisCodeSHA256": "n" * 64,
    "checkpointExportHarnessSHA256": {
        "A": "1" * 64,
        "B": "2" * 64,
        "C": "3" * 64,
    },
    "releaseEndpointContracts": RELEASE_ENDPOINT_CONTRACTS,
    "bootstrapReplicates": 100,
    "bootstrapPrimaryCluster": "dependencyGroupID",
    "bootstrapSensitivityCluster": "workFamilyID",
    "performanceEvidenceProducerSHA256": "q" * 64,
    "performanceCaptureRunnerSHA256": "c" * 64,
    "performanceValidatorSHA256": "d" * 64,
    "performanceBenchmarkRunnerSHA256": "b" * 64,
    "performanceBenchmarkSourceSHA256": "x" * 64,
    "performance": {
        "repetitions": 2,
        "runOrder": [
            "assessmentBenchmark",
            "vocabularyPreparation",
            "vocabularyPreparation",
            "assessmentBenchmark",
        ],
        "coldWarmPolicy": "same-machine paired control/preparation",
        "budgets": {
            "assessmentColdAllUnknownP95MS": 150.0,
            "assessmentColdCoverage98P95MS": 150.0,
            "mainThreadUninterruptedWorkP95MS": 16.0,
            "visibleReadyRelativeAllowanceFraction": 0.10,
            "visibleReadyMinimumAllowanceMS": 50.0,
            "preparationPeakRSSDeltaKB": 1000.0,
        },
    },
    "requiredConfirmatoryChecks": [
        "naturalBookCheckpointAnalysis",
        "assessmentConsequences",
        "languageRoutingInvariants",
        "lexicalReconcilerNLPDegradation",
        "controlledCrossFormatParity",
        "performance",
    ],
}


def synthetic_gate_results(
    kind: str,
    panel: str | None,
    status: str,
) -> list[dict]:
    expected_panel = panel if panel is not None else "scenario"
    gates = []
    for gate_id, contract in RELEASE_ENDPOINT_CONTRACTS.items():
        if contract["evidenceKind"] != kind or contract["panel"] != expected_panel:
            continue
        gate = {
            "gateID": gate_id,
            "required": True,
            "status": status,
            "panel": contract["panel"],
            "contrast": contract["contrast"],
            "metric": contract["metric"],
            "direction": contract["direction"],
            "confidenceMethod": contract["confidenceMethod"],
            "thresholdSource": contract["thresholdSource"],
            "thresholdValue": contract["thresholdValue"],
        }
        gates.append(gate)
    if gates:
        return gates
    return [
        {
            "gateID": f"{kind}-{panel or 'scenario'}-diagnostic",
            "required": False,
            "status": "pass",
        }
    ]


def evidence(
    kind: str,
    *,
    panel: str | None = None,
    status: str = "pass",
    freeze_sha: str = FREEZE_SHA,
    opportunities: int = 1,
) -> dict:
    value = {
        "schemaVersion": 3 if kind == "naturalBookCheckpointAnalysis" else 1,
        "evidenceKind": kind,
        "freezeSHA256": freeze_sha,
        "protocolVersion": FREEZE["protocolVersion"],
        "checkpoints": FREEZE["checkpoints"],
        "status": status,
        "gateResults": synthetic_gate_results(kind, panel, status),
    }
    if panel is not None:
        value["panel"] = panel
    if kind != "naturalBookCheckpointAnalysis":
        value["exercisedOpportunityCount"] = opportunities
    if kind == "naturalBookCheckpointAnalysis":
        value.update({
            "dataRole": "confirmatory",
            "goldStatus": "frozen",
            "goldPanel": panel,
            "endpointRegistrySHA256": FREEZE["endpointRegistrySHA256"],
            "primaryEstimand": {"unit": "equal work-family macro"},
            "runtimeEnvironment": {
                "experimentHarnessSHA256ByCheckpoint":
                    FREEZE["checkpointExportHarnessSHA256"],
            },
            "provenance": {
                "corpusManifestSHA256": FREEZE["corpusManifestSHA256"],
                "goldManifestSHA256": FREEZE["goldManifestSHA256ByPanel"][panel],
                "analysisRulesSHA256": FREEZE["analysisRulesSHA256"],
                "analysisCodeSHA256": FREEZE["analysisCodeSHA256"],
                "checkpoints": FREEZE["checkpoints"],
                "checkpointExportHarnessSHA256":
                    FREEZE["checkpointExportHarnessSHA256"],
            },
        })
    if kind == "assessmentConsequences":
        value.update({
            "responsePolicy": {
                "policyVersion": FREEZE["assessmentResponsePolicyVersion"],
                "sha256": FREEZE["assessmentResponsePolicySHA256"],
            },
            "primaryEndpoint": {
                "endpointID": FREEZE["assessmentPrimaryInstabilityEndpointID"],
            },
            "scenarioSuiteRegistrySHA256": FREEZE["scenarioSuiteRegistrySHA256"],
            "endpointRegistrySHA256": FREEZE["endpointRegistrySHA256"],
            "provenance": {
                "producerSHA256": FREEZE["assessmentEvidenceProducerSHA256"],
                "swiftEvaluatorWrapperSHA256":
                    FREEZE["assessmentSwiftEvaluatorWrapperSHA256"],
                "swiftEvaluatorSHA256": FREEZE["assessmentSwiftEvaluatorSHA256"],
                "validationImplementationSHA256":
                    FREEZE["assessmentValidationImplementationSHA256"],
            },
        })
    if kind == "performance":
        value["gateResults"][0]["value"] = 0 if status == "pass" else 1
        value.update({
            "performanceContract": FREEZE["performance"],
            "provenance": {
                "producerSHA256": FREEZE["performanceEvidenceProducerSHA256"],
                "captureRunnerSHA256": FREEZE["performanceCaptureRunnerSHA256"],
                "validatorSHA256": FREEZE["performanceValidatorSHA256"],
                "benchmarkRunnerSHA256": FREEZE["performanceBenchmarkRunnerSHA256"],
                "benchmarkSourceSHA256": FREEZE["performanceBenchmarkSourceSHA256"],
                "scenarioSuiteRegistrySHA256": FREEZE["scenarioSuiteRegistrySHA256"],
                "endpointRegistrySHA256": FREEZE["endpointRegistrySHA256"],
            },
        })
    return value


def complete_evidence() -> list[dict]:
    return [
        evidence("naturalBookCheckpointAnalysis", panel="ordinaryOccurrence"),
        evidence("naturalBookCheckpointAnalysis", panel="representative"),
        evidence("assessmentConsequences", panel="ordinaryOccurrence"),
        evidence("languageRoutingInvariants"),
        evidence("lexicalReconcilerNLPDegradation"),
        evidence("controlledCrossFormatParity"),
        evidence("performance"),
    ]


def produced_natural_representative_evidence() -> dict:
    report = {
        "schemaVersion": 3,
        "protocolVersion": FREEZE["protocolVersion"],
        "checkpoints": FREEZE["checkpoints"],
        "dataRole": "confirmatory",
        "goldPanel": "representative",
        "goldStatus": "frozen",
        "primaryEstimand": {"unit": "equal work-family macro"},
        "runtimeEnvironment": {
            "experimentHarnessSHA256ByCheckpoint":
                FREEZE["checkpointExportHarnessSHA256"],
        },
        "provenance": {
            "corpusManifestSHA256": FREEZE["corpusManifestSHA256"],
            "goldManifestSHA256": FREEZE["goldManifestSHA256ByPanel"]["representative"],
            "analysisRulesSHA256": FREEZE["analysisRulesSHA256"],
            "analysisCodeSHA256": FREEZE["analysisCodeSHA256"],
            "checkpoints": FREEZE["checkpoints"],
            "checkpointExportHarnessSHA256": FREEZE["checkpointExportHarnessSHA256"],
        },
        "pairedDeltas": {
            "A-requested->B-requested": {
                "dependencyGroupPrimary": {
                    "pointDeltas": {
                        "usefulResolvedCoverage": 0.01,
                        "b3Precision": 0.03,
                        "b3Recall": 0.04,
                        "falseMergePairRate": -0.02,
                        "falseSplitPairRate": -0.02,
                    },
                    "bootstrap": {
                        "status": "complete",
                        "intervals": {
                            "b3Precision": {
                                "lowerBound": 0.02,
                                "upperBound": 0.04,
                                "replicateCount": FREEZE["bootstrapReplicates"],
                            },
                            "b3Recall": {
                                "lowerBound": 0.02,
                                "upperBound": 0.06,
                                "replicateCount": FREEZE["bootstrapReplicates"],
                            },
                            "falseMergePairRate": {
                                "lowerBound": -0.04,
                                "upperBound": -0.01,
                                "replicateCount": FREEZE["bootstrapReplicates"],
                            },
                            "falseSplitPairRate": {
                                "lowerBound": -0.03,
                                "upperBound": 0.0,
                                "replicateCount": FREEZE["bootstrapReplicates"],
                            },
                        },
                    },
                }
            }
        },
    }
    rules = {
        "bootstrap": {"replicates": FREEZE["bootstrapReplicates"]},
        "nonInferiorityMargins": {
            "adr0001FalseMergeRate": 0.01,
            "adr0001FalseSplitRate": 0.01,
        },
        "comparableCoverageAnalysis": {
            "status": "frozen",
            "maximumAbsoluteCoverageDifference": 0.05,
        },
    }
    return finalize_confirmatory_natural_evidence(
        report,
        [],
        rules,
        FREEZE,
        FREEZE_SHA,
    )


def produced_assessment_evidence() -> dict:
    comparisons = []
    values = {
        "book-en": {
            "workFamilyID": "work-en",
            "dependencyGroupID": "dependency-en",
            "A-requested": 0.4,
            "B-requested": 0.1,
            "C-requested": 0.1,
            "C-automatic": 0.1,
        },
        "book-de": {
            "workFamilyID": "work-de",
            "dependencyGroupID": "dependency-de",
            "A-requested": 0.5,
            "B-requested": 0.2,
            "C-requested": 0.2,
            "C-automatic": 0.2,
        },
    }
    for document_id, row in values.items():
        for run_id in (
            "A-requested",
            "B-requested",
            "C-requested",
            "C-automatic",
        ):
            comparisons.append({
                "documentID": document_id,
                "workFamilyID": row["workFamilyID"],
                "dependencyGroupID": row["dependencyGroupID"],
                "languageCode": "en" if document_id.endswith("en") else "de",
                "runID": run_id,
                "inventorySHA256": "i" * 64,
                "requestedSemanticComponents": {
                    "lexicalPartitionSHA256": "l" * 64,
                    "resolutionStateSHA256": "r" * 64,
                    "assessmentIdentityPolicySHA256": "p" * 64,
                },
                "diagnostics": {
                    PRIMARY_ASSESSMENT_ENDPOINT: row[run_id],
                    "predictedQuestionPath": ["question-1", "question-2"],
                },
            })
    base = {
        "schemaVersion": 1,
        "evidenceKind": "assessmentConsequences",
        "protocolVersion": FREEZE["protocolVersion"],
        "dataRole": "confirmatory",
        "panel": "ordinaryOccurrence",
        "responsePolicy": {
            "policyVersion": FREEZE["assessmentResponsePolicyVersion"],
            "sha256": FREEZE["assessmentResponsePolicySHA256"],
        },
        "comparisons": comparisons,
        "provenance": {
            "producerSHA256": FREEZE["assessmentEvidenceProducerSHA256"],
            "swiftEvaluatorWrapperSHA256":
                FREEZE["assessmentSwiftEvaluatorWrapperSHA256"],
            "swiftEvaluatorSHA256": FREEZE["assessmentSwiftEvaluatorSHA256"],
            "validationImplementationSHA256":
                FREEZE["assessmentValidationImplementationSHA256"],
        },
    }
    rules = {
        "analysisStatus": "frozen",
        "bootstrap": {
            "primaryCluster": "dependencyGroupID",
            "sensitivityCluster": "workFamilyID",
            "confidenceInterval": 0.95,
            "replicates": 100,
            "seed": 11,
        }
    }
    registry = {
        "schemaVersion": 1,
        "status": "frozen",
        "protocolVersion": FREEZE["protocolVersion"],
        "endpoints": [
            {
                "endpointID": "adr0001-assessment-instability",
                "evidenceKind": "assessmentConsequences",
                "panel": "ordinaryOccurrence",
                "contrast": "A-requested->B-requested",
                "metric": "assessmentInstabilityDelta",
                "direction": "lower-is-better",
                "thresholdValue": -0.1,
                "confidenceMethod": "dependency-group-bootstrap-95-two-sided",
                "requiredForRelease": True,
            },
            {
                "endpointID": "b-to-c-requested-semantic-parity",
                "evidenceKind": "assessmentConsequences",
                "panel": "ordinaryOccurrence",
                "contrast": "B-requested->C-requested",
                "metric": "semanticParityMismatchCount",
                "direction": "lower-is-better",
                "thresholdValue": 0,
                "confidenceMethod": "exact-count",
                "requiredForRelease": True,
            }
        ],
    }
    return finalize_confirmatory_evidence(
        base,
        freeze={
            **FREEZE,
            "analysisRulesSHA256": "a" * 64,
        },
        freeze_sha256=FREEZE_SHA,
        rules=rules,
        endpoint_registry=registry,
        endpoint_registry_sha256=FREEZE["endpointRegistrySHA256"],
    )


def main() -> None:
    values = complete_evidence()
    assert aggregate(FREEZE, FREEZE_SHA, values)["status"] == "pass"

    missing = values[:-1]
    report = aggregate(FREEZE, FREEZE_SHA, missing)
    assert report["status"] == "inconclusive"
    assert report["requiredEvidence"][-1]["evidenceKind"] == "performance"

    failed = complete_evidence()
    failed[-1] = evidence("performance", status="fail")
    assert aggregate(FREEZE, FREEZE_SHA, failed)["status"] == "fail"

    not_measured = complete_evidence()
    not_measured[-1] = evidence("performance", status="notMeasured")
    assert aggregate(FREEZE, FREEZE_SHA, not_measured)["status"] == "inconclusive"

    mismatched = complete_evidence()
    mismatched[0] = evidence(
        "naturalBookCheckpointAnalysis",
        panel="ordinaryOccurrence",
        freeze_sha="0" * 64,
    )
    assert aggregate(FREEZE, FREEZE_SHA, mismatched)["status"] == "invalid"

    unexercised = complete_evidence()
    unexercised[2] = evidence(
        "assessmentConsequences",
        panel="ordinaryOccurrence",
        opportunities=0,
    )
    assert aggregate(FREEZE, FREEZE_SHA, unexercised)["status"] == "invalid"

    representative_only = [
        value
        for value in complete_evidence()
        if value.get("evidenceKind") != "assessmentConsequences"
    ]
    representative_only.append(
        evidence(
            "assessmentConsequences",
            panel="representative",
            status="inconclusive",
        )
    )
    representative_only[-1]["gateResults"][0]["required"] = False
    report = aggregate(FREEZE, FREEZE_SHA, representative_only)
    assert report["status"] == "inconclusive"
    assessment_row = next(
        row
        for row in report["requiredEvidence"]
        if row["evidenceKind"] == "assessmentConsequences"
    )
    assert assessment_row["panel"] == "ordinaryOccurrence"
    assert assessment_row["reason"] == "required evidence is missing"

    separated_panels = complete_evidence() + [
        evidence(
            "assessmentConsequences",
            panel="representative",
            status="inconclusive",
        )
    ]
    separated_panels[-1]["gateResults"][0]["required"] = False
    assert aggregate(FREEZE, FREEZE_SHA, separated_panels)["status"] == "pass"

    wrong_binding = complete_evidence()
    wrong_binding[2]["responsePolicy"]["sha256"] = "0" * 64
    assert aggregate(FREEZE, FREEZE_SHA, wrong_binding)["status"] == "invalid"

    produced = complete_evidence()
    produced[1] = produced_natural_representative_evidence()
    produced[2] = produced_assessment_evidence()
    assert produced[1]["status"] == "pass"
    assert all(gate["status"] == "pass" for gate in produced[1]["gateResults"])
    assert produced[2]["status"] == "pass"
    assert produced[2]["gateResults"][0]["pointEstimate"] == -0.3
    assert aggregate(FREEZE, FREEZE_SHA, produced)["status"] == "pass"

    wrong_natural_provenance = complete_evidence()
    wrong_natural_provenance[1] = produced_natural_representative_evidence()
    wrong_natural_provenance[1]["provenance"]["analysisCodeSHA256"] = "0" * 64
    assert aggregate(FREEZE, FREEZE_SHA, wrong_natural_provenance)["status"] == "invalid"

    print("representative-book release evidence aggregator tests passed")


if __name__ == "__main__":
    main()
