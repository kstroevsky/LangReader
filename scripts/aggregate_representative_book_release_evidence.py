#!/usr/bin/env python3
from __future__ import annotations

import argparse
import hashlib
import json
from pathlib import Path


VALID_STATUSES = {"pass", "fail", "inconclusive", "notMeasured", "invalid"}
SCORING_PANEL_EVIDENCE = {
    "naturalBookCheckpointAnalysis": {"ordinaryOccurrence", "representative"},
    "assessmentConsequences": {"ordinaryOccurrence", "representative"},
}
ASSESSMENT_GATE_ID = "adr0001-assessment-instability"
ASSESSMENT_PRIMARY_ENDPOINT = "selectedDeckSymmetricDifferenceNormalizedByUnion"
PERFORMANCE_GATE_ID = "performance-budget"
SCENARIO_EVIDENCE = {
    "assessmentConsequences",
    "languageRoutingInvariants",
    "lexicalReconcilerNLPDegradation",
    "controlledCrossFormatParity",
    "performance",
}


def sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def requirement_keys(freeze: dict) -> list[tuple[str, str | None]]:
    checks = freeze.get("requiredConfirmatoryChecks")
    if not isinstance(checks, list):
        raise ValueError("freeze record is missing requiredConfirmatoryChecks")
    keys: list[tuple[str, str | None]] = []
    for check in checks:
        if check == "naturalBookCheckpointAnalysis":
            keys.extend(
                [
                    (check, "ordinaryOccurrence"),
                    (check, "representative"),
                ]
            )
        elif check == "assessmentConsequences":
            keys.append((check, "ordinaryOccurrence"))
        else:
            keys.append((check, None))
    return keys


def evidence_key(value: dict) -> tuple[str, str | None]:
    kind = value.get("evidenceKind")
    if not isinstance(kind, str) or not kind:
        raise ValueError("evidence artifact is missing evidenceKind")
    panel = value.get("panel")
    scoring_panels = SCORING_PANEL_EVIDENCE.get(kind)
    if scoring_panels is not None:
        if panel not in scoring_panels:
            raise ValueError(f"{kind} evidence must identify a frozen scoring panel")
        return kind, panel
    if panel is not None:
        raise ValueError(f"{kind} evidence must not masquerade as a lexical scoring panel")
    return kind, None


def validate_assessment_binding(
    value: dict,
    freeze: dict,
    key: tuple[str, str | None],
) -> None:
    response_policy = value.get("responsePolicy")
    if not isinstance(response_policy, dict):
        raise ValueError(f"{key}: assessment evidence has no response-policy binding")
    if response_policy.get("sha256") != freeze.get("assessmentResponsePolicySHA256"):
        raise ValueError(f"{key}: assessment response-policy hash differs from the freeze")
    if response_policy.get("policyVersion") != freeze.get("assessmentResponsePolicyVersion"):
        raise ValueError(f"{key}: assessment response-policy version differs from the freeze")

    primary_endpoint = value.get("primaryEndpoint")
    if not isinstance(primary_endpoint, dict) \
            or primary_endpoint.get("endpointID") != ASSESSMENT_PRIMARY_ENDPOINT \
            or primary_endpoint.get("endpointID") != freeze.get("assessmentPrimaryInstabilityEndpointID"):
        raise ValueError(f"{key}: assessment primary endpoint differs from the freeze")

    provenance = value.get("provenance")
    if not isinstance(provenance, dict):
        raise ValueError(f"{key}: assessment evidence has no provenance binding")
    expected_hashes = {
        "producerSHA256": "assessmentEvidenceProducerSHA256",
        "swiftEvaluatorWrapperSHA256": "assessmentSwiftEvaluatorWrapperSHA256",
        "swiftEvaluatorSHA256": "assessmentSwiftEvaluatorSHA256",
        "validationImplementationSHA256": "assessmentValidationImplementationSHA256",
    }
    for evidence_field, freeze_field in expected_hashes.items():
        if provenance.get(evidence_field) != freeze.get(freeze_field):
            raise ValueError(f"{key}: {evidence_field} differs from the freeze")

    if value.get("scenarioSuiteRegistrySHA256") != freeze.get("scenarioSuiteRegistrySHA256"):
        raise ValueError(f"{key}: assessment scenario registry differs from the freeze")
    if value.get("endpointRegistrySHA256") != freeze.get("endpointRegistrySHA256"):
        raise ValueError(f"{key}: assessment endpoint registry differs from the freeze")

    required_gate_ids = {
        gate.get("gateID")
        for gate in value.get("gateResults", [])
        if gate.get("required", True)
    }
    if key[1] == "ordinaryOccurrence":
        if required_gate_ids != {ASSESSMENT_GATE_ID}:
            raise ValueError(
                f"{key}: ordinary-occurrence assessment evidence must contain exactly the frozen primary gate"
            )
    elif required_gate_ids:
        raise ValueError(
            f"{key}: non-primary assessment panel must not contribute a required release gate"
        )


def validate_performance_binding(
    value: dict,
    freeze: dict,
    key: tuple[str, str | None],
) -> None:
    if value.get("performanceContract") != freeze.get("performance"):
        raise ValueError(f"{key}: performance contract differs from the freeze")
    provenance = value.get("provenance")
    if not isinstance(provenance, dict):
        raise ValueError(f"{key}: performance evidence has no provenance binding")
    expected_hashes = {
        "producerSHA256": "performanceEvidenceProducerSHA256",
        "captureRunnerSHA256": "performanceCaptureRunnerSHA256",
        "validatorSHA256": "performanceValidatorSHA256",
        "benchmarkRunnerSHA256": "performanceBenchmarkRunnerSHA256",
        "benchmarkSourceSHA256": "performanceBenchmarkSourceSHA256",
        "scenarioSuiteRegistrySHA256": "scenarioSuiteRegistrySHA256",
        "endpointRegistrySHA256": "endpointRegistrySHA256",
    }
    for evidence_field, freeze_field in expected_hashes.items():
        if provenance.get(evidence_field) != freeze.get(freeze_field):
            raise ValueError(f"{key}: {evidence_field} differs from the freeze")
    required_gates = [
        gate
        for gate in value.get("gateResults", [])
        if gate.get("required", True)
    ]
    if len(required_gates) != 1 or required_gates[0].get("gateID") != PERFORMANCE_GATE_ID:
        raise ValueError(f"{key}: performance evidence must contain exactly the frozen budget gate")
    gate = required_gates[0]
    if gate.get("metric") != "performanceBudgetViolationCount" \
            or gate.get("direction") != "lower-is-better" \
            or gate.get("thresholdValue") != 0:
        raise ValueError(f"{key}: performance budget gate semantics changed")


def validate_evidence(value: dict, freeze: dict, freeze_sha256: str) -> tuple[str, str | None]:
    key = evidence_key(value)
    if value.get("schemaVersion") != 1:
        raise ValueError(f"{key}: unsupported evidence schema")
    if value.get("freezeSHA256") != freeze_sha256:
        raise ValueError(f"{key}: evidence belongs to a different execution freeze")
    if value.get("protocolVersion") != freeze.get("protocolVersion"):
        raise ValueError(f"{key}: evidence protocol differs from the execution freeze")
    if value.get("checkpoints") != freeze.get("checkpoints"):
        raise ValueError(f"{key}: evidence checkpoint identities differ from the execution freeze")
    status = value.get("status")
    if status not in VALID_STATUSES:
        raise ValueError(f"{key}: invalid evidence status {status!r}")

    gate_results = value.get("gateResults")
    if not isinstance(gate_results, list) or not gate_results:
        raise ValueError(f"{key}: evidence has no gate results")
    required_gate_statuses = []
    gate_ids: set[str] = set()
    for gate in gate_results:
        gate_id = gate.get("gateID")
        gate_status = gate.get("status")
        if not isinstance(gate_id, str) or not gate_id:
            raise ValueError(f"{key}: gate result is missing gateID")
        if gate_id in gate_ids:
            raise ValueError(f"{key}: duplicate gateID {gate_id}")
        gate_ids.add(gate_id)
        if gate_status not in VALID_STATUSES:
            raise ValueError(f"{key}: gate {gate_id} has invalid status")
        if gate.get("required", True):
            required_gate_statuses.append(gate_status)

    expected_status = combine_statuses(required_gate_statuses)
    if status != expected_status:
        raise ValueError(
            f"{key}: artifact status {status!r} disagrees with required gate status {expected_status!r}"
        )

    if key[0] in SCENARIO_EVIDENCE:
        opportunity_count = value.get("exercisedOpportunityCount")
        if not isinstance(opportunity_count, int) or opportunity_count <= 0:
            raise ValueError(f"{key}: scenario evidence has no exercised opportunities")
    if key[0] == "assessmentConsequences":
        validate_assessment_binding(value, freeze, key)
    if key[0] == "performance":
        validate_performance_binding(value, freeze, key)
    return key


def combine_statuses(statuses: list[str]) -> str:
    if not statuses:
        return "inconclusive"
    if "invalid" in statuses:
        return "invalid"
    if "fail" in statuses:
        return "fail"
    if all(status == "pass" for status in statuses):
        return "pass"
    if all(status == "notMeasured" for status in statuses):
        return "notMeasured"
    return "inconclusive"


def aggregate(freeze: dict, freeze_sha256: str, evidence_values: list[dict]) -> dict:
    required = requirement_keys(freeze)
    by_key: dict[tuple[str, str | None], dict] = {}
    invalid_artifacts: list[str] = []
    for value in evidence_values:
        try:
            key = validate_evidence(value, freeze, freeze_sha256)
        except ValueError as error:
            invalid_artifacts.append(str(error))
            continue
        if key in by_key:
            invalid_artifacts.append(f"duplicate evidence artifact for {key}")
            continue
        by_key[key] = value

    rows = []
    statuses = []
    for kind, panel in required:
        key = (kind, panel)
        artifact = by_key.get(key)
        if artifact is None:
            status = "inconclusive"
            reason = "required evidence is missing"
        else:
            status = artifact["status"]
            reason = artifact.get("reason")
        statuses.append(status)
        rows.append(
            {
                "evidenceKind": kind,
                "panel": panel,
                "status": status,
                "reason": reason,
            }
        )

    overall_status = "invalid" if invalid_artifacts else combine_statuses(statuses)
    return {
        "schemaVersion": 1,
        "protocolVersion": freeze.get("protocolVersion"),
        "freezeSHA256": freeze_sha256,
        "status": overall_status,
        "requiredEvidence": rows,
        "invalidEvidence": invalid_artifacts,
        "decisionRule": (
            "Overall pass requires every required evidence artifact and every required gate to pass. "
            "Observed failures fail, incompatible evidence is invalid, and missing/not-measured/"
            "inconclusive evidence remains inconclusive."
        ),
    }


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--freeze", type=Path, required=True)
    parser.add_argument("--evidence", type=Path, action="append", default=[])
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()

    freeze = json.loads(args.freeze.read_text(encoding="utf-8"))
    if freeze.get("status") != "frozen":
        raise ValueError("release aggregation requires a frozen execution certificate")
    if freeze.get("releaseAggregatorCodeSHA256") != sha256_file(Path(__file__).resolve()):
        raise ValueError("release evidence aggregator changed after the execution freeze")
    evidence_values = [
        json.loads(path.read_text(encoding="utf-8")) for path in args.evidence
    ]
    report = aggregate(freeze, sha256_file(args.freeze), evidence_values)
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(
        json.dumps(report, indent=2, sort_keys=True) + "\n",
        encoding="utf-8",
    )
    print(f"wrote representative-book release evidence report: {args.output}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
