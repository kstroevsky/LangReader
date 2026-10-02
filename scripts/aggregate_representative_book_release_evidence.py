#!/usr/bin/env python3
from __future__ import annotations

import argparse
import hashlib
import json
from pathlib import Path


VALID_STATUSES = {"pass", "fail", "inconclusive", "notMeasured", "invalid"}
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
        else:
            keys.append((check, None))
    return keys


def evidence_key(value: dict) -> tuple[str, str | None]:
    kind = value.get("evidenceKind")
    if not isinstance(kind, str) or not kind:
        raise ValueError("evidence artifact is missing evidenceKind")
    panel = value.get("panel")
    if kind == "naturalBookCheckpointAnalysis":
        if panel not in {"ordinaryOccurrence", "representative"}:
            raise ValueError("natural-book evidence must identify a frozen scoring panel")
        return kind, panel
    if panel is not None:
        raise ValueError(f"{kind} evidence must not masquerade as a lexical scoring panel")
    return kind, None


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
