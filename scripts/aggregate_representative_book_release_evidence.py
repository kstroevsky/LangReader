#!/usr/bin/env python3
from __future__ import annotations

import argparse
import hashlib
import json
from pathlib import Path

from representative_book_probability_audit_contract import (
    certificate_identity,
    validate_certificate as validate_audit_certificate,
)

VALID_STATUSES = {"pass", "fail", "inconclusive", "notMeasured", "invalid"}
SCORING_PANEL_EVIDENCE = {
    "naturalBookCheckpointAnalysis": {"ordinaryOccurrence", "representative"},
    "assessmentConsequences": {"ordinaryOccurrence", "representative"},
}
ASSESSMENT_GATE_ID = "adr0001-assessment-instability"
ASSESSMENT_SEMANTIC_PARITY_GATE_ID = "b-to-c-requested-semantic-parity"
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


def expected_gate_contracts(
    freeze: dict,
    key: tuple[str, str | None],
) -> dict[str, dict]:
    contracts = freeze.get("releaseEndpointContracts")
    if not isinstance(contracts, dict) or not contracts:
        raise ValueError("freeze record is missing release endpoint contracts")
    expected_panel = key[1] if key[1] is not None else "scenario"
    return {
        endpoint_id: contract
        for endpoint_id, contract in contracts.items()
        if isinstance(contract, dict)
        and contract.get("requiredForRelease") is True
        and contract.get("evidenceKind") == key[0]
        and contract.get("panel") == expected_panel
    }


def validate_required_gate_contracts(
    value: dict,
    freeze: dict,
    key: tuple[str, str | None],
) -> None:
    expected = expected_gate_contracts(freeze, key)
    required = {
        gate.get("gateID"): gate
        for gate in value.get("gateResults", [])
        if gate.get("required", True)
    }
    if set(required) != set(expected):
        raise ValueError(
            f"{key}: required gate set differs from the frozen endpoint contracts"
        )
    for gate_id, contract in expected.items():
        gate = required[gate_id]
        for field in ("panel", "contrast", "metric", "direction", "confidenceMethod"):
            if gate.get(field) != contract.get(field):
                raise ValueError(f"{key}: gate {gate_id} has incompatible {field}")
        source = contract.get("thresholdSource", "endpointRegistry.thresholdValue")
        if gate.get("thresholdSource", "endpointRegistry.thresholdValue") != source:
            raise ValueError(f"{key}: gate {gate_id} has incompatible thresholdSource")
        if source == "endpointRegistry.thresholdValue" \
                and gate.get("thresholdValue") != contract.get("thresholdValue"):
            raise ValueError(f"{key}: gate {gate_id} has incompatible thresholdValue")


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
        expected_gate_ids = {
            ASSESSMENT_GATE_ID,
            ASSESSMENT_SEMANTIC_PARITY_GATE_ID,
        }
        if required_gate_ids != expected_gate_ids:
            raise ValueError(
                f"{key}: ordinary-occurrence assessment evidence must contain exactly the frozen assessment gates"
            )
        parity_gate = next(
            gate
            for gate in value["gateResults"]
            if gate.get("gateID") == ASSESSMENT_SEMANTIC_PARITY_GATE_ID
        )
        if parity_gate.get("metric") != "semanticParityMismatchCount" \
                or parity_gate.get("direction") != "lower-is-better" \
                or parity_gate.get("thresholdValue") != 0 \
                or parity_gate.get("confidenceMethod") != "exact-count":
            raise ValueError(f"{key}: requested semantic parity gate semantics changed")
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


def validate_natural_binding(
    value: dict,
    freeze: dict,
    key: tuple[str, str | None],
) -> None:
    panel = key[1]
    if value.get("dataRole") != "confirmatory" \
            or value.get("goldStatus") != "frozen" \
            or value.get("goldPanel") != panel:
        raise ValueError(f"{key}: natural evidence is not bound to frozen confirmatory gold")
    if value.get("endpointRegistrySHA256") != freeze.get("endpointRegistrySHA256"):
        raise ValueError(f"{key}: natural endpoint registry differs from the freeze")

    provenance = value.get("provenance")
    if not isinstance(provenance, dict):
        raise ValueError(f"{key}: natural evidence has no provenance binding")
    expected = {
        "corpusManifestSHA256": freeze.get("corpusManifestSHA256"),
        "goldManifestSHA256": freeze.get("goldManifestSHA256ByPanel", {}).get(panel),
        "analysisRulesSHA256": freeze.get("analysisRulesSHA256"),
        "analysisCodeSHA256": freeze.get("analysisCodeSHA256"),
        "checkpoints": freeze.get("checkpoints"),
        "checkpointExportHarnessSHA256": freeze.get("checkpointExportHarnessSHA256"),
    }
    for field, expected_value in expected.items():
        if provenance.get(field) != expected_value:
            raise ValueError(f"{key}: natural provenance {field} differs from the freeze")

    runtime = value.get("runtimeEnvironment")
    if not isinstance(runtime, dict) \
            or runtime.get("experimentHarnessSHA256ByCheckpoint") \
            != freeze.get("checkpointExportHarnessSHA256"):
        raise ValueError(f"{key}: natural checkpoint harness differs from the freeze")
    primary_estimand = value.get("primaryEstimand")
    if not isinstance(primary_estimand, dict) \
            or primary_estimand.get("unit") != "equal work-family macro":
        raise ValueError(f"{key}: natural primary estimand differs from the frozen analysis design")


def validate_evidence(value: dict, freeze: dict, freeze_sha256: str) -> tuple[str, str | None]:
    key = evidence_key(value)
    expected_schema = 3 if key[0] == "naturalBookCheckpointAnalysis" else 1
    if value.get("schemaVersion") != expected_schema:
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

    validate_required_gate_contracts(value, freeze, key)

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
    if key[0] == "naturalBookCheckpointAnalysis":
        validate_natural_binding(value, freeze, key)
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


def aggregate_probability_audit(
    pre_output: dict,
    seal: dict,
    evidence_values: list[dict],
) -> dict:
    validate_audit_certificate(pre_output, phase="preOutput")
    validate_audit_certificate(seal, phase="labelOutputSeal", parent=pre_output)
    invalid: list[str] = []
    rows: list[dict] = []
    if len(evidence_values) != 1:
        invalid.append("probability-audit aggregation requires exactly one scalar evidence artifact")
    else:
        value = evidence_values[0]
        try:
            if value.get("schemaVersion") != 1 \
                    or value.get("evidenceRoute") != "probabilityAudit":
                raise ValueError("unsupported probability-audit evidence schema/route")
            if value.get("frameSHA256") != seal.get("frameSHA256") \
                    or value.get("auditDesignSHA256") != seal.get("auditDesignSHA256"):
                raise ValueError("probability-audit evidence belongs to another frame/design")
            if value.get("referenceOutputSHA256") != seal.get("referenceOutputSHA256"):
                raise ValueError("probability-audit evidence uses a different machine reference")
            if value.get("labelOutputSealSHA256") != certificate_identity(seal):
                raise ValueError("probability-audit evidence is not bound to this label/output seal")
            if value.get("method") != "bonferroni-joint-coefficient-residual-cp-v1" \
                    or value.get("estimand") != "fixedFrameEqualWorkYieldDelta":
                raise ValueError("probability-audit evidence changed its frozen estimand/method")
            if value.get("status") not in VALID_STATUSES:
                raise ValueError("probability-audit evidence has invalid status")
            if value.get("releaseDecision") != "inconclusive" \
                    or value.get("requiredLegacyReleaseGates") != "notMeasured":
                raise ValueError("probability-audit scalar evidence attempted to satisfy legacy release gates")
            rows.append({
                "evidenceKind": "probabilityAuditFixedFrameScalars",
                "panel": "ordinaryOccurrence",
                "status": value["status"],
                "reason": "Audit-specific fixed-frame scalar evidence; legacy split/partition/assessment gates remain separate.",
            })
        except ValueError as error:
            invalid.append(str(error))
    rows.append({
        "evidenceKind": "legacyReleaseGates",
        "panel": None,
        "status": "notMeasured",
        "reason": "The first probability-audit route does not replace complete-gold split, partition, or assessment evidence.",
    })
    overall = "invalid" if invalid else "inconclusive"
    return {
        "schemaVersion": 1,
        "evidenceRoute": "probabilityAudit",
        "preOutputSHA256": certificate_identity(pre_output),
        "labelOutputSealSHA256": certificate_identity(seal),
        "status": overall,
        "requiredEvidence": rows,
        "invalidEvidence": invalid,
        "decisionRule": (
            "Probability-audit scalar evidence can inform development and registered fixed-frame scalar claims. "
            "Overall release remains inconclusive until every preserved legacy release gate is supplied by its compatible evidence route."
        ),
    }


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
    parser.add_argument("--pre-output-certificate", type=Path)
    parser.add_argument("--evidence", type=Path, action="append", default=[])
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()

    freeze = json.loads(args.freeze.read_text(encoding="utf-8"))
    evidence_values = [
        json.loads(path.read_text(encoding="utf-8")) for path in args.evidence
    ]
    if freeze.get("evidenceRoute") == "probabilityAudit":
        if args.pre_output_certificate is None:
            raise ValueError("probability-audit aggregation requires --pre-output-certificate")
        pre_output = json.loads(args.pre_output_certificate.read_text(encoding="utf-8"))
        report = aggregate_probability_audit(pre_output, freeze, evidence_values)
        args.output.parent.mkdir(parents=True, exist_ok=True)
        args.output.write_text(
            json.dumps(report, indent=2, sort_keys=True) + "\n",
            encoding="utf-8",
        )
        print(f"wrote representative-book probability-audit evidence report: {args.output}")
        return 0
    if freeze.get("status") != "frozen":
        raise ValueError("release aggregation requires a frozen execution certificate")
    if freeze.get("releaseAggregatorCodeSHA256") != sha256_file(Path(__file__).resolve()):
        raise ValueError("release evidence aggregator changed after the execution freeze")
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
