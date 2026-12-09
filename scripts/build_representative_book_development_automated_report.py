#!/usr/bin/env python3
"""Build the probability-audit early machine-only development milestone.

This report deliberately contains no human-gold correctness claims.  It reuses
the scheduled-output normalization from the scalar analyzer so coverage,
abstention, conflict, and unavailable-run semantics cannot drift between the
early feasibility report and later audited analysis.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import math
from collections import Counter, defaultdict
from fractions import Fraction
from pathlib import Path

from analyze_representative_book_probability_audit import (
    _load_predictions, capture_scheduled_outputs, captured_output,
)
from build_representative_book_probability_audit import validate_design
from representative_book_lexical_identity import lexical_key
from representative_book_probability_audit_contract import (
    MODES,
    certificate_identity,
    digest,
    validate_certificate,
    validate_development_producer_outputs,
    validate_frame,
    validate_reference_output,
    validate_run_dispositions,
)


CONTRASTS = (
    ("A-requested", "B-requested"),
    ("B-requested", "C-automatic"),
)

RESOURCE_COST_FIELDS = {
    "sourceFrameGenerationWallSeconds",
    "stanzaModelDownloadWallSeconds",
    "machineReferenceColdWallSeconds",
    "machineReferenceWarmCacheWallSeconds",
    "scheduledCheckpointExportsWallSeconds",
}


def _fraction_map(values: dict[str, Fraction]) -> dict[str, float]:
    return {key: float(value) for key, value in sorted(values.items())}


def _resource_cost_summary(costs: dict | None) -> tuple[dict, str | None]:
    if costs is None:
        return {}, None
    if set(costs) != {"schemaVersion", "scope", "measurements", "notes"} \
            or costs.get("schemaVersion") != 1 \
            or costs.get("scope") != "development-machine-only-probability-audit":
        raise ValueError("unsupported development resource-cost record")
    measurements = costs.get("measurements")
    if not isinstance(measurements, dict) or not measurements \
            or not set(measurements) <= RESOURCE_COST_FIELDS:
        raise ValueError("resource-cost record has unsupported measurements")
    for name, value in measurements.items():
        if isinstance(value, bool) or not isinstance(value, (int, float)) \
                or not math.isfinite(float(value)) or value < 0:
            raise ValueError(f"invalid resource-cost measurement: {name}")
    notes = costs.get("notes")
    if not isinstance(notes, list) or any(not isinstance(note, str) or not note.strip() for note in notes):
        raise ValueError("resource-cost record requires nonempty text notes")
    normalized = {
        "schemaVersion": 1,
        "scope": costs["scope"],
        "measurements": {key: measurements[key] for key in sorted(measurements)},
        "notes": notes,
    }
    return normalized, digest(normalized)


def _prediction_summaries(frame: dict, design: dict, predictions: dict) -> tuple[dict, dict]:
    population = {row["itemID"]: row for row in design["population"]}
    if set(population) != set(predictions):
        raise ValueError("development report population differs from scheduled predictions")

    by_mode = {}
    for mode in MODES:
        counts: Counter[str] = Counter()
        pooled: defaultdict[str, Fraction] = defaultdict(Fraction)
        by_language: dict[str, defaultdict[str, Fraction]] = {
            "en": defaultdict(Fraction),
            "de": defaultdict(Fraction),
        }
        for item_id, by_run in predictions.items():
            row = population[item_id]
            status = by_run[mode]["status"]
            counts[status] += 1
            pooled[status] += Fraction(row["w"])
            by_language[row["language"]][status] += Fraction(row["q"])
        total = sum(counts.values())
        by_mode[mode] = {
            "occurrenceCount": total,
            "statusCounts": dict(sorted(counts.items())),
            "statusRates": {key: value / total for key, value in sorted(counts.items())},
            "pooledEqualWorkMassByStatus": _fraction_map(pooled),
            "languageEqualWorkMassByStatus": {
                language: _fraction_map(values) for language, values in by_language.items()
            },
            "assertedOccurrenceCount": counts["unique"] + counts["conflict"],
            "abstainedOccurrenceCount": counts["absent"],
            "unavailableOccurrenceCount": counts["unavailable"],
        }

    contrast_rows = {}
    for lhs, rhs in CONTRASTS:
        counts: Counter[str] = Counter()
        pooled: defaultdict[str, Fraction] = defaultdict(Fraction)
        by_language: dict[str, defaultdict[str, Fraction]] = {
            "en": defaultdict(Fraction),
            "de": defaultdict(Fraction),
        }
        for item_id, by_run in predictions.items():
            left = by_run[lhs]
            right = by_run[rhs]
            if left["status"] == "unavailable" or right["status"] == "unavailable":
                disposition = "unknownRunFailure"
            elif (left["status"], left.get("key")) == (right["status"], right.get("key")):
                disposition = "same"
            else:
                disposition = "changed"
            counts[disposition] += 1
            row = population[item_id]
            pooled[disposition] += Fraction(row["w"])
            by_language[row["language"]][disposition] += Fraction(row["q"])
        contrast_rows[f"{lhs}->{rhs}"] = {
            "occurrenceCounts": dict(sorted(counts.items())),
            "pooledEqualWorkMass": _fraction_map(pooled),
            "languageEqualWorkMass": {
                language: _fraction_map(values) for language, values in by_language.items()
            },
        }
    return by_mode, contrast_rows


def _machine_reference_proxy_summary(
    frame: dict,
    design: dict,
    reference: dict,
    predictions: dict,
) -> dict:
    """Describe model agreement with exact machine-reference keys without gold claims."""
    population = {row["itemID"]: row for row in design["population"]}
    documents = {doc["documentID"]: doc for doc in frame["documents"]}
    references = {
        item["itemID"]: item
        for document in reference["documents"]
        for item in document.get("items", [])
        if item.get("alignment") == "exactUnique"
    }
    result = {}
    for mode in MODES:
        counts: Counter[str] = Counter()
        pooled: defaultdict[str, Fraction] = defaultdict(Fraction)
        by_language: dict[str, defaultdict[str, Fraction]] = {
            "en": defaultdict(Fraction),
            "de": defaultdict(Fraction),
        }
        for item_id, reference_item in references.items():
            row = population[item_id]
            prediction = predictions[item_id][mode]
            if prediction["status"] == "unique":
                document = documents[row["documentID"]]
                reference_key = lexical_key(
                    document["language"],
                    reference_item["mappedLemma"],
                    reference_item["mappedPOS"],
                )
                category = "uniqueMatch" if prediction["key"] == reference_key else "uniqueMismatch"
            else:
                category = prediction["status"]
            counts[category] += 1
            pooled[category] += Fraction(row["w"])
            by_language[row["language"]][category] += Fraction(row["q"])
        result[mode] = {
            "exactUniqueReferenceOccurrenceCount": len(references),
            "proxyOutcomeCounts": dict(sorted(counts.items())),
            "pooledEqualWorkMassByProxyOutcome": _fraction_map(pooled),
            "languageEqualWorkMassByProxyOutcome": {
                language: _fraction_map(values) for language, values in by_language.items()
            },
        }
    return result


def _scheduled_output_summary(manifest: dict, *, output_bytes: dict[str, bytes]) -> dict:
    rows_by_mode: dict[str, list[dict]] = defaultdict(list)
    for row in manifest["runs"]:
        rows_by_mode[row["mode"]].append(row)
    result = {}
    for mode in MODES:
        dispositions = Counter(row["status"] for row in rows_by_mode[mode])
        split_events = 0
        emitted_records = 0
        for row in rows_by_mode[mode]:
            if row["status"] not in {"validOutput", "undetermined"}:
                continue
            path = Path(row["outputPath"])
            raw = captured_output(path, output_bytes)
            if hashlib.sha256(raw).hexdigest() != row["outputSHA256"]:
                raise ValueError("scheduled development output checksum mismatch")
            output = json.loads(raw)
            split_events += len(output.get("splitEvents", []))
            emitted_records += len(output.get("records", []))
        result[mode] = {
            "scheduledDocumentCount": len(rows_by_mode[mode]),
            "runDispositions": dict(sorted(dispositions.items())),
            "emittedRecordCount": emitted_records,
            "actualSplitEventCount": split_events,
        }
    return result


def validate_report_inputs(frame: dict, design: dict, reference: dict, manifest: dict,
                           pre_output_certificate: dict) -> None:
    validate_frame(frame)
    validate_design(frame, design)
    validate_reference_output(reference, frame)
    validate_run_dispositions(manifest, frame["documents"])
    validate_certificate(pre_output_certificate, phase="preOutput")
    validate_development_producer_outputs(pre_output_certificate, manifest, reference)
    if frame.get("role") != "development" or design.get("role") != "development":
        raise ValueError("early automated milestone is development-only")
    if manifest.get("frameSHA256") != frame["frameSHA256"]:
        raise ValueError("scheduled run manifest belongs to another development frame")
    if pre_output_certificate.get("frameSHA256") != frame["frameSHA256"] \
            or pre_output_certificate.get("auditDesignSHA256") != design["auditDesignSHA256"]:
        raise ValueError("pre-output certificate is not bound to this development report")
    required_actions = {"machineReference", "checkpointExports", "analysis"}
    if not required_actions <= set(pre_output_certificate.get("actionAuthorization", [])):
        raise ValueError("development certificate does not authorize all automated milestone actions")


def build_report(
    frame: dict,
    design: dict,
    reference: dict,
    manifest: dict,
    pre_output_certificate: dict,
    costs: dict | None = None,
    *, output_bytes: dict[str, bytes] | None = None,
) -> dict:
    validate_report_inputs(frame, design, reference, manifest, pre_output_certificate)
    if output_bytes is None:
        output_bytes = capture_scheduled_outputs(frame, manifest)
    predictions = _load_predictions(frame, manifest, output_bytes=output_bytes)
    prediction_modes, contrasts = _prediction_summaries(frame, design, predictions)
    proxy_diagnostics = _machine_reference_proxy_summary(frame, design, reference, predictions)
    resource_costs, resource_costs_sha = _resource_cost_summary(costs)
    alignments = Counter(
        item["alignment"]
        for document in reference["documents"]
        for item in document.get("items", [])
    )
    reference_total = sum(alignments.values())
    source_dispositions = Counter(document["disposition"] for document in frame["documents"])
    report = {
        "schemaVersion": 1,
        "artifactKind": "developmentAutomatedMilestone",
        "evidenceRoute": "probabilityAudit",
        "role": "development",
        "status": "provisionalMachineOnly",
        "releaseEvidenceAuthorized": False,
        "releaseDecision": "notAuthorized",
        "humanGoldUsed": False,
        "frameSHA256": frame["frameSHA256"],
        "auditDesignSHA256": design["auditDesignSHA256"],
        "referenceOutputSHA256": reference["referenceOutputSHA256"],
        "scheduledRunManifestSHA256": manifest["scheduledRunManifestSHA256"],
        "preOutputCertificateSHA256": certificate_identity(pre_output_certificate),
        "sourceCoverage": {
            "scheduledDocumentCount": len(frame["documents"]),
            "dispositions": dict(sorted(source_dispositions.items())),
            "eligibleOccurrenceCount": sum(document["occurrenceCount"] for document in frame["documents"]),
        },
        "referenceAlignment": {
            "occurrenceCount": reference_total,
            "alignmentCounts": dict(sorted(alignments.items())),
            "exactUniqueRate": (alignments["exactUnique"] / reference_total) if reference_total else None,
        },
        "scheduledOutputs": _scheduled_output_summary(manifest, output_bytes=output_bytes),
        "predictionCoverage": prediction_modes,
        "changedOutcomeMass": contrasts,
        "machineReferenceProxyDiagnostics": proxy_diagnostics,
        "resourceCosts": resource_costs,
        "resourceCostsSHA256": resource_costs_sha,
        "limitations": [
            "Machine-only development feasibility evidence; no human correctness labels were generated or inferred.",
            "Reference disagreements and exact-unique alignments are diagnostic proxies, not human gold.",
            "Machine-reference proxy matches/mismatches are descriptive diagnostics and do not estimate linguistic accuracy.",
            "Split-event counts measure event opportunity only; event precision/support gates remain unmeasured.",
            "The development precision preflight and this report cannot authorize confirmatory execution or release.",
        ],
    }
    report["developmentAutomatedMilestoneSHA256"] = digest(report)
    return report


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--frame", type=Path, required=True)
    parser.add_argument("--design", type=Path, required=True)
    parser.add_argument("--reference", type=Path, required=True)
    parser.add_argument("--scheduled-run-manifest", type=Path, required=True)
    parser.add_argument("--pre-output-certificate", type=Path, required=True)
    parser.add_argument("--costs", type=Path)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    load = lambda path: json.loads(path.read_text(encoding="utf-8"))
    report = build_report(
        load(args.frame),
        load(args.design),
        load(args.reference),
        load(args.scheduled_run_manifest),
        load(args.pre_output_certificate),
        load(args.costs) if args.costs else None,
    )
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(report, ensure_ascii=False, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    print(f"wrote provisional machine-only development milestone: {args.output}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
