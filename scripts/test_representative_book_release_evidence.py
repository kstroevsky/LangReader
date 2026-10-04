#!/usr/bin/env python3
from __future__ import annotations

from aggregate_representative_book_release_evidence import aggregate
from build_representative_book_assessment_evidence import (
    PRIMARY_ASSESSMENT_ENDPOINT,
    finalize_confirmatory_evidence,
)


FREEZE_SHA = "f" * 64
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


def evidence(
    kind: str,
    *,
    panel: str | None = None,
    status: str = "pass",
    freeze_sha: str = FREEZE_SHA,
    opportunities: int = 1,
) -> dict:
    value = {
        "schemaVersion": 1,
        "evidenceKind": kind,
        "freezeSHA256": freeze_sha,
        "protocolVersion": FREEZE["protocolVersion"],
        "checkpoints": FREEZE["checkpoints"],
        "status": status,
        "gateResults": [
            {
                "gateID": (
                    "adr0001-assessment-instability"
                    if kind == "assessmentConsequences"
                    else f"{kind}-gate"
                ),
                "required": True,
                "status": status,
            }
        ],
    }
    if panel is not None:
        value["panel"] = panel
    if kind != "naturalBookCheckpointAnalysis":
        value["exercisedOpportunityCount"] = opportunities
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
        value["gateResults"] = [
            {
                "gateID": "performance-budget",
                "required": True,
                "status": status,
                "metric": "performanceBudgetViolationCount",
                "direction": "lower-is-better",
                "thresholdValue": 0,
                "value": 0 if status == "pass" else 1,
            }
        ]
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
                "diagnostics": {PRIMARY_ASSESSMENT_ENDPOINT: row[run_id]},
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
                "panel": "ordinaryOccurrence",
                "contrast": "A-requested->B-requested",
                "metric": "assessmentInstabilityDelta",
                "direction": "lower-is-better",
                "thresholdValue": -0.1,
                "confidenceMethod": "dependency-group-bootstrap-95-two-sided",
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
    produced[2] = produced_assessment_evidence()
    assert produced[2]["status"] == "pass"
    assert produced[2]["gateResults"][0]["pointEstimate"] == -0.3
    assert aggregate(FREEZE, FREEZE_SHA, produced)["status"] == "pass"

    print("representative-book release evidence aggregator tests passed")


if __name__ == "__main__":
    main()
