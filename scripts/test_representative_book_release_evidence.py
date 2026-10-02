#!/usr/bin/env python3
from __future__ import annotations

from aggregate_representative_book_release_evidence import aggregate


FREEZE_SHA = "f" * 64
FREEZE = {
    "protocolVersion": "self-test",
    "checkpoints": {"A": "a", "B": "b", "C": "c"},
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
                "gateID": f"{kind}-gate",
                "required": True,
                "status": status,
            }
        ],
    }
    if panel is not None:
        value["panel"] = panel
    if kind != "naturalBookCheckpointAnalysis":
        value["exercisedOpportunityCount"] = opportunities
    return value


def complete_evidence() -> list[dict]:
    return [
        evidence("naturalBookCheckpointAnalysis", panel="ordinaryOccurrence"),
        evidence("naturalBookCheckpointAnalysis", panel="representative"),
        evidence("assessmentConsequences"),
        evidence("languageRoutingInvariants"),
        evidence("lexicalReconcilerNLPDegradation"),
        evidence("controlledCrossFormatParity"),
        evidence("performance"),
    ]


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
    unexercised[2] = evidence("assessmentConsequences", opportunities=0)
    assert aggregate(FREEZE, FREEZE_SHA, unexercised)["status"] == "invalid"

    print("representative-book release evidence aggregator tests passed")


if __name__ == "__main__":
    main()
