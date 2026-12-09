#!/usr/bin/env python3
from __future__ import annotations

import argparse
import hashlib
import json
import statistics
import tempfile
from pathlib import Path

from run_representative_book_checkpoint_exports import CHECKPOINTS, harness_sha256


ROOT = Path(__file__).resolve().parents[1]
MEASUREMENT_PANELS = ("ordinaryOccurrence", "representative")
EVENT_YIELD_PANEL = "representative"
RUN_IDS = ("B-requested", "C-requested", "C-automatic")


def sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def load_json(path: Path) -> dict:
    value = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(value, dict):
        raise ValueError(f"expected JSON object: {path}")
    return value


def pilot_analysis_identity(pilot: dict) -> dict:
    checkpoints = pilot.get("checkpoints")
    if checkpoints != CHECKPOINTS:
        raise ValueError("development pilot checkpoint identity does not match the export harness")
    contract = pilot.get("measurementContract")
    if not isinstance(contract, dict):
        raise ValueError("development pilot is missing measurementContract")
    identity = contract.get("analysisIdentity")
    if not isinstance(identity, dict):
        raise ValueError("development pilot is missing analysisIdentity")
    if identity.get("reportSchemaVersion") != 3:
        raise ValueError("development pilot must require analysis report schemaVersion 3")
    for field in ("analysisCode", "analysisRules"):
        artifact = identity.get(field)
        if not isinstance(artifact, dict):
            raise ValueError(f"development pilot is missing {field} identity")
        path = artifact.get("path")
        digest = artifact.get("sha256")
        if not isinstance(path, str) or not path:
            raise ValueError(f"development pilot {field} path is invalid")
        if not isinstance(digest, str) or len(digest) != 64:
            raise ValueError(f"development pilot {field} SHA-256 is invalid")
    harnesses = identity.get("checkpointExportHarnessSHA256")
    if not isinstance(harnesses, dict) or set(harnesses) != set(CHECKPOINTS):
        raise ValueError("development pilot checkpoint harness identity is incomplete")
    if any(not isinstance(value, str) or len(value) != 64 for value in harnesses.values()):
        raise ValueError("development pilot checkpoint harness SHA-256 is invalid")
    return identity


def validate_local_pilot_contract(pilot: dict) -> None:
    identity = pilot_analysis_identity(pilot)
    for field in ("analysisCode", "analysisRules"):
        artifact = identity[field]
        path = ROOT / artifact["path"]
        if not path.is_file():
            raise ValueError(f"development pilot {field} artifact does not exist: {artifact['path']}")
        if sha256_file(path) != artifact["sha256"]:
            raise ValueError(f"development pilot {field} SHA-256 is stale")
    expected_harnesses = {
        checkpoint: harness_sha256(ROOT, checkpoint) for checkpoint in CHECKPOINTS
    }
    if identity["checkpointExportHarnessSHA256"] != expected_harnesses:
        raise ValueError("development pilot checkpoint export harness identity is stale")


def pilot_documents(pilot: dict) -> dict[str, dict]:
    bounded = pilot.get("boundedPilot")
    if not isinstance(bounded, dict):
        raise ValueError("development pilot is missing boundedPilot")
    rows = bounded.get("documents")
    if not isinstance(rows, list) or not rows:
        raise ValueError("development pilot has no bounded documents")
    result: dict[str, dict] = {}
    for row in rows:
        if not isinstance(row, dict):
            raise ValueError("development pilot document must be an object")
        document_id = row.get("documentID")
        if not isinstance(document_id, str) or not document_id:
            raise ValueError("development pilot document is missing documentID")
        if document_id in result:
            raise ValueError(f"duplicate development pilot document {document_id}")
        language = row.get("language")
        document_format = row.get("documentFormat")
        if language not in {"en", "de"} or document_format not in {"pdf", "epub"}:
            raise ValueError(f"unsupported pilot language/format for {document_id}")
        result[document_id] = row
    cells = {(row["language"], row["documentFormat"]) for row in result.values()}
    expected_cells = {("en", "pdf"), ("en", "epub"), ("de", "pdf"), ("de", "epub")}
    if cells != expected_cells:
        raise ValueError("bounded pilot must contain one EN/DE PDF/EPUB document per cell")
    return result


def expected_occurrences(document: dict, panel: str) -> int:
    field = {
        "ordinaryOccurrence": "ordinaryOccurrenceCount",
        "representative": "reconciliationOccurrenceCount",
    }[panel]
    value = document.get(field)
    if not isinstance(value, int) or value <= 0:
        raise ValueError(f"pilot document has invalid {field}")
    return value


def summarize_gold(
    pilot_by_id: dict[str, dict],
    gold_paths: list[Path],
    protocol_version: str,
    checkpoints: dict,
) -> tuple[dict, dict[str, dict]]:
    by_key: dict[tuple[str, str], dict] = {}
    by_hash: dict[str, dict] = {}
    for path in gold_paths:
        gold = load_json(path)
        if gold.get("schemaVersion") != 2:
            raise ValueError(f"pilot gold must use schemaVersion 2: {path}")
        if gold.get("protocolVersion") != protocol_version:
            raise ValueError(f"pilot gold protocol differs from the pilot contract: {path}")
        if gold.get("checkpoints") != checkpoints:
            raise ValueError(f"pilot gold checkpoint identity differs from the pilot contract: {path}")
        if gold.get("dataRole") != "development":
            raise ValueError(f"pilot gold must be development-only: {path}")
        panel = gold.get("panel")
        if panel not in MEASUREMENT_PANELS:
            raise ValueError(f"unsupported pilot gold panel {panel!r}: {path}")
        for row in gold.get("documents", []):
            if not isinstance(row, dict):
                raise ValueError(f"invalid gold document row: {path}")
            document_id = row.get("documentID")
            pilot_document = pilot_by_id.get(document_id)
            if pilot_document is None:
                continue
            if row.get("sourceSHA256") != pilot_document.get("sourceSHA256"):
                raise ValueError(f"pilot gold source hash mismatch for {document_id}/{panel}")
            if panel == "ordinaryOccurrence" and row.get("sampledTextSHA256") != pilot_document.get(
                "sampledTextSHA256"
            ):
                raise ValueError(f"pilot gold sampled-text hash mismatch for {document_id}/{panel}")
            approved = row.get("approvedOccurrenceCount")
            rejected = row.get("rejectedOccurrenceCount")
            unreviewed = row.get("unreviewedOccurrenceCount")
            if not all(isinstance(value, int) and value >= 0 for value in (approved, rejected, unreviewed)):
                raise ValueError(f"invalid pilot annotation counts for {document_id}/{panel}")
            total = approved + rejected + unreviewed
            expected = expected_occurrences(pilot_document, panel)
            if total != expected:
                raise ValueError(
                    f"pilot gold occurrence count mismatch for {document_id}/{panel}: "
                    f"expected {expected}, found {total}"
                )
            normalized = {
                "documentID": document_id,
                "panel": panel,
                "approved": approved,
                "rejected": rejected,
                "unreviewed": unreviewed,
                "reviewed": approved + rejected,
                "expected": expected,
                "sourceSHA256": row.get("sourceSHA256"),
                "sampledTextSHA256": row.get("sampledTextSHA256"),
                "annotationSHA256": row.get("annotationSHA256"),
                "goldManifestSHA256": sha256_file(path),
            }
            key = (document_id, panel)
            previous = by_key.get(key)
            if previous is not None:
                comparable_fields = (
                    "approved",
                    "rejected",
                    "unreviewed",
                    "expected",
                    "sourceSHA256",
                    "sampledTextSHA256",
                    "annotationSHA256",
                )
                if any(previous.get(field) != normalized.get(field) for field in comparable_fields):
                    raise ValueError(f"conflicting pilot gold for {document_id}/{panel}")
            else:
                by_key[key] = normalized
        by_hash[sha256_file(path)] = gold

    panel_summaries = {}
    for panel in MEASUREMENT_PANELS:
        rows = [
            by_key[(document_id, panel)]
            for document_id in pilot_by_id
            if (document_id, panel) in by_key
        ]
        expected_total = sum(expected_occurrences(row, panel) for row in pilot_by_id.values())
        reviewed = sum(row["reviewed"] for row in rows)
        rejected = sum(row["rejected"] for row in rows)
        unreviewed = expected_total - reviewed
        complete_documents = sum(row["unreviewed"] == 0 for row in rows)
        panel_summaries[panel] = {
            "expectedDocumentCount": len(pilot_by_id),
            "presentDocumentCount": len(rows),
            "completeDocumentCount": complete_documents,
            "expectedOccurrenceCount": expected_total,
            "reviewedOccurrenceCount": reviewed,
            "rejectedOccurrenceCount": rejected,
            "unreviewedOccurrenceCount": unreviewed,
            "rejectionRateAmongReviewed": None if reviewed == 0 else rejected / reviewed,
            "status": (
                "complete"
                if len(rows) == len(pilot_by_id) and complete_documents == len(pilot_by_id)
                else "incomplete"
            ),
        }
    return panel_summaries, by_hash


def summarize_timing(
    pilot_by_id: dict[str, dict],
    timing: dict | None,
) -> dict:
    if timing is not None:
        if timing.get("schemaVersion") != 1:
            raise ValueError("timing log must use schemaVersion 1")
        if timing.get("dataRole") != "development" or timing.get("containsExtractedProse") is not False:
            raise ValueError("timing log must be development-only and prose-free")
    rows = [] if timing is None else timing.get("sessions")
    if rows is None:
        rows = []
    if not isinstance(rows, list):
        raise ValueError("timing log sessions must be an array")
    seen: set[tuple[str, str]] = set()
    values: list[float] = []
    by_cell: dict[str, list[float]] = {}
    covered_occurrences = 0
    complete_sessions = 0
    for row in rows:
        if not isinstance(row, dict):
            raise ValueError("timing session must be an object")
        document_id = row.get("documentID")
        panel = row.get("panel")
        if panel not in MEASUREMENT_PANELS or document_id not in pilot_by_id:
            raise ValueError("timing session does not match the bounded pilot")
        key = (document_id, panel)
        if key in seen:
            raise ValueError(f"duplicate timing session for {document_id}/{panel}")
        seen.add(key)
        document = pilot_by_id[document_id]
        if row.get("sourceSHA256") != document.get("sourceSHA256"):
            raise ValueError(f"timing source hash mismatch for {document_id}/{panel}")
        reviewed = row.get("reviewedOccurrenceCount")
        seconds = row.get("activeAnnotationSeconds")
        if not isinstance(reviewed, int) or reviewed <= 0:
            raise ValueError("timing reviewedOccurrenceCount must be positive")
        if not isinstance(seconds, (int, float)) or seconds <= 0:
            raise ValueError("timing activeAnnotationSeconds must be positive")
        expected = expected_occurrences(document, panel)
        if reviewed > expected:
            raise ValueError(f"timing occurrence count exceeds pilot sample for {document_id}/{panel}")
        if reviewed == expected:
            complete_sessions += 1
        rate = float(seconds) / reviewed
        values.append(rate)
        covered_occurrences += reviewed
        cell = f"{document['language']}-{document['documentFormat']}-{panel}"
        by_cell.setdefault(cell, []).append(rate)

    expected_sessions = len(pilot_by_id) * len(MEASUREMENT_PANELS)
    return {
        "expectedSessionCount": expected_sessions,
        "presentSessionCount": len(rows),
        "completeSessionCount": complete_sessions,
        "coveredOccurrenceCount": covered_occurrences,
        "secondsPerReviewedOccurrence": numeric_summary(values),
        "secondsPerReviewedOccurrenceByCell": {
            key: numeric_summary(cell_values) for key, cell_values in sorted(by_cell.items())
        },
        "status": (
            "complete"
            if len(rows) == expected_sessions and complete_sessions == expected_sessions
            else "incomplete"
        ),
    }


def numeric_summary(values: list[float]) -> dict:
    if not values:
        return {
            "count": 0,
            "mean": None,
            "median": None,
            "sampleVariance": None,
            "minimum": None,
            "maximum": None,
        }
    return {
        "count": len(values),
        "mean": statistics.fmean(values),
        "median": statistics.median(values),
        "sampleVariance": statistics.variance(values) if len(values) > 1 else None,
        "minimum": min(values),
        "maximum": max(values),
    }


def summarize_event_yield(
    pilot_by_id: dict[str, dict],
    gold_by_hash: dict[str, dict],
    analysis_paths: list[Path],
    protocol_version: str,
    checkpoints: dict,
    expected_identity: dict,
) -> dict:
    rows = []
    covered_documents: set[str] = set()
    shared_runtime_identity: dict | None = None
    for path in analysis_paths:
        report = load_json(path)
        if report.get("dataRole") != "development":
            raise ValueError(f"pilot analysis must be development-only: {path}")
        if report.get("goldPanel") != EVENT_YIELD_PANEL:
            continue
        if report.get("schemaVersion") != expected_identity["reportSchemaVersion"]:
            raise ValueError(f"pilot analysis schema differs from the measurement contract: {path}")
        if report.get("protocolVersion") != protocol_version:
            raise ValueError(f"pilot analysis protocol differs from the measurement contract: {path}")
        if report.get("checkpoints") != checkpoints:
            raise ValueError(f"pilot analysis checkpoint identity differs from the pilot contract: {path}")
        provenance = report.get("provenance")
        if not isinstance(provenance, dict):
            raise ValueError(f"pilot analysis is missing provenance: {path}")
        if provenance.get("checkpoints") != checkpoints:
            raise ValueError(f"pilot analysis provenance has different checkpoints: {path}")
        if provenance.get("analysisCodeSHA256") != expected_identity["analysisCode"]["sha256"]:
            raise ValueError(f"pilot analysis code identity differs from the measurement contract: {path}")
        if provenance.get("analysisRulesSHA256") != expected_identity["analysisRules"]["sha256"]:
            raise ValueError(f"pilot analysis rules identity differs from the measurement contract: {path}")
        runtime = report.get("runtimeEnvironment")
        if not isinstance(runtime, dict):
            raise ValueError(f"pilot analysis is missing runtime environment: {path}")
        if runtime.get("experimentHarnessSHA256ByCheckpoint") != expected_identity[
            "checkpointExportHarnessSHA256"
        ]:
            raise ValueError(f"pilot analysis export harness identity differs from the measurement contract: {path}")
        current_runtime_identity = {
            field: runtime.get(field)
            for field in (
                "commonRuntime",
                "naturalLanguageRuntimeByRun",
                "languageSelectionModesByRun",
                "dictionaryAttestationStatesByRun",
            )
        }
        if any(not isinstance(value, dict) for value in current_runtime_identity.values()):
            raise ValueError(f"pilot analysis runtime identity is incomplete: {path}")
        if shared_runtime_identity is None:
            shared_runtime_identity = current_runtime_identity
        elif shared_runtime_identity != current_runtime_identity:
            raise ValueError("pilot event-yield reports do not share one runtime identity")
        gold_sha = provenance.get("goldManifestSHA256")
        gold = gold_by_hash.get(gold_sha)
        if gold is None:
            raise ValueError(f"pilot analysis gold manifest was not supplied: {path}")
        if gold.get("dataRole") != "development" or gold.get("panel") != EVENT_YIELD_PANEL:
            raise ValueError(f"pilot analysis references incompatible gold: {path}")
        gold_documents = [row for row in gold.get("documents", []) if isinstance(row, dict)]
        document_ids = [
            row.get("documentID")
            for row in gold_documents
            if row.get("documentID") in pilot_by_id
        ]
        if not document_ids:
            continue
        if len(document_ids) != 1:
            raise ValueError(
                "pilot event-yield analysis must use one pilot document per report so document variance remains observable"
            )
        document_id = document_ids[0]
        if document_id in covered_documents:
            raise ValueError(f"duplicate event-yield analysis for pilot document {document_id}")
        covered_documents.add(document_id)
        approved = report.get("approvedOccurrenceCount")
        if not isinstance(approved, int) or approved <= 0:
            raise ValueError(f"pilot analysis has no approved occurrences: {path}")
        gold_row = next(row for row in gold_documents if row.get("documentID") == document_id)
        if approved != gold_row.get("approvedOccurrenceCount"):
            raise ValueError(f"pilot analysis approved-occurrence count differs from gold: {path}")
        for run_id in RUN_IDS:
            split = report.get("runReports", {}).get(run_id, {}).get("splitEvents")
            if not isinstance(split, dict) or split.get("status") != "measured":
                raise ValueError(f"pilot analysis has no measured split events for {run_id}: {path}")
            actual = split.get("actualSplitEventCount")
            evaluable = split.get("evaluableActualSplitEventCount")
            if not isinstance(actual, int) or actual < 0 or not isinstance(evaluable, int) or evaluable < 0:
                raise ValueError(f"pilot analysis has invalid split-event counts for {run_id}: {path}")
            if evaluable > actual:
                raise ValueError(f"pilot analysis has more evaluable than actual split events for {run_id}: {path}")
            rows.append(
                {
                    "documentID": document_id,
                    "runID": run_id,
                    "actualSplitEventCount": actual,
                    "evaluableSplitEventCount": evaluable,
                    "approvedOccurrenceCount": approved,
                    "actualSplitEventsPer100ApprovedOccurrences": 100.0 * actual / approved,
                    "evaluableSplitEventsPer100ApprovedOccurrences": 100.0 * evaluable / approved,
                }
            )

    by_run = {}
    for run_id in RUN_IDS:
        run_rows = [row for row in rows if row["runID"] == run_id]
        by_run[run_id] = {
            "documentCount": len(run_rows),
            "actualSplitEventCount": sum(row["actualSplitEventCount"] for row in run_rows),
            "evaluableSplitEventCount": sum(row["evaluableSplitEventCount"] for row in run_rows),
            "actualSplitEventsPer100ApprovedOccurrences": numeric_summary(
                [row["actualSplitEventsPer100ApprovedOccurrences"] for row in run_rows]
            ),
            "evaluableSplitEventsPer100ApprovedOccurrences": numeric_summary(
                [row["evaluableSplitEventsPer100ApprovedOccurrences"] for row in run_rows]
            ),
        }
    return {
        "panel": EVENT_YIELD_PANEL,
        "expectedDocumentCount": len(pilot_by_id),
        "presentDocumentCount": len(covered_documents),
        "analysisIdentity": {
            "reportSchemaVersion": expected_identity["reportSchemaVersion"],
            "analysisCodeSHA256": expected_identity["analysisCode"]["sha256"],
            "analysisRulesSHA256": expected_identity["analysisRules"]["sha256"],
            "checkpoints": checkpoints,
            "checkpointExportHarnessSHA256": expected_identity["checkpointExportHarnessSHA256"],
            "runtimeEnvironment": shared_runtime_identity,
        },
        "runs": by_run,
        "status": "complete" if len(covered_documents) == len(pilot_by_id) else "incomplete",
    }


def build_report(
    pilot_path: Path,
    gold_paths: list[Path],
    timing_path: Path | None,
    analysis_paths: list[Path],
) -> dict:
    pilot = load_json(pilot_path)
    if pilot.get("protocolVersion") != "representative-book-validation-v1":
        raise ValueError("unsupported representative-book pilot protocol")
    if pilot.get("holdoutPredictionsRun") is not False:
        raise ValueError("development pilot evidence cannot consume holdout predictions")
    expected_identity = pilot_analysis_identity(pilot)
    pilot_by_id = pilot_documents(pilot)
    annotation, gold_by_hash = summarize_gold(
        pilot_by_id,
        gold_paths,
        pilot["protocolVersion"],
        pilot["checkpoints"],
    )
    timing = summarize_timing(pilot_by_id, load_json(timing_path) if timing_path else None)
    event_yield = summarize_event_yield(
        pilot_by_id,
        gold_by_hash,
        analysis_paths,
        pilot["protocolVersion"],
        pilot["checkpoints"],
        expected_identity,
    )
    complete = (
        all(annotation[panel]["status"] == "complete" for panel in MEASUREMENT_PANELS)
        and timing["status"] == "complete"
        and event_yield["status"] == "complete"
    )
    return {
        "schemaVersion": 1,
        "evidenceKind": "representativeBookDevelopmentPilotMeasurement",
        "protocolVersion": pilot["protocolVersion"],
        "dataRole": "development",
        "containsExtractedProse": False,
        "holdoutPredictionsRun": False,
        "pilotContractSHA256": sha256_file(pilot_path),
        "status": "complete" if complete else "incomplete",
        "requiredMeasurementPanels": list(MEASUREMENT_PANELS),
        "annotation": annotation,
        "timing": timing,
        "eventYield": event_yield,
        "decisionBoundary": (
            "Development workload/event-yield evidence only. It may justify later sample budgets and support minima, "
            "but it does not freeze confirmatory thresholds or authorize holdout execution."
        ),
    }


def self_test() -> None:
    with tempfile.TemporaryDirectory(prefix="representative-book-pilot-evidence-") as temp:
        root = Path(temp)
        documents = []
        for language, fmt, ordinal in (("en", "pdf", 1), ("en", "epub", 2), ("de", "pdf", 3), ("de", "epub", 4)):
            documents.append(
                {
                    "documentID": f"doc-{ordinal}",
                    "language": language,
                    "documentFormat": fmt,
                    "sourceSHA256": f"{ordinal}" * 64,
                    "sampledTextSHA256": f"{ordinal + 4}" * 64,
                    "ordinaryOccurrenceCount": 10,
                    "reconciliationOccurrenceCount": 4,
                }
            )
        pilot = {
            "protocolVersion": "representative-book-validation-v1",
            "checkpoints": dict(CHECKPOINTS),
            "holdoutPredictionsRun": False,
            "measurementContract": {
                "analysisIdentity": {
                    "reportSchemaVersion": 3,
                    "analysisCode": {"path": "analysis.py", "sha256": "a" * 64},
                    "analysisRules": {"path": "rules.json", "sha256": "b" * 64},
                    "checkpointExportHarnessSHA256": {
                        "A": "c" * 64,
                        "B": "d" * 64,
                        "C": "e" * 64,
                    },
                }
            },
            "boundedPilot": {"documents": documents},
        }
        pilot_path = root / "pilot.json"
        pilot_path.write_text(json.dumps(pilot), encoding="utf-8")

        gold_paths = []
        for panel, total in (("ordinaryOccurrence", 10), ("representative", 4)):
            gold = {
                "schemaVersion": 2,
                "protocolVersion": pilot["protocolVersion"],
                "checkpoints": pilot["checkpoints"],
                "dataRole": "development",
                "panel": panel,
                "documents": [
                    {
                        "documentID": row["documentID"],
                        "sourceSHA256": row["sourceSHA256"],
                        "sampledTextSHA256": row["sampledTextSHA256"],
                        "annotationSHA256": hashlib.sha256(
                            f"{panel}:{row['documentID']}".encode("utf-8")
                        ).hexdigest(),
                        "approvedOccurrenceCount": total - 1,
                        "rejectedOccurrenceCount": 1,
                        "unreviewedOccurrenceCount": 0,
                    }
                    for row in documents
                ],
            }
            path = root / f"gold-{panel}.json"
            path.write_text(json.dumps(gold), encoding="utf-8")
            gold_paths.append(path)

        timing = {
            "schemaVersion": 1,
            "dataRole": "development",
            "containsExtractedProse": False,
            "sessions": [
                {
                    "documentID": row["documentID"],
                    "panel": panel,
                    "sourceSHA256": row["sourceSHA256"],
                    "reviewedOccurrenceCount": 10 if panel == "ordinaryOccurrence" else 4,
                    "activeAnnotationSeconds": 20 if panel == "ordinaryOccurrence" else 8,
                }
                for row in documents
                for panel in MEASUREMENT_PANELS
            ],
        }
        timing_path = root / "timing.json"
        timing_path.write_text(json.dumps(timing), encoding="utf-8")

        analysis_paths = []
        representative_gold = load_json(gold_paths[1])
        for row in representative_gold["documents"]:
            single_gold = {
                "schemaVersion": 2,
                "protocolVersion": pilot["protocolVersion"],
                "checkpoints": pilot["checkpoints"],
                "dataRole": "development",
                "panel": "representative",
                "documents": [row],
            }
            single_path = root / f"single-{row['documentID']}.json"
            single_path.write_text(json.dumps(single_gold), encoding="utf-8")
            # Event-yield reports intentionally bind one-document gold manifests.
            report = {
                "schemaVersion": 3,
                "protocolVersion": pilot["protocolVersion"],
                "checkpoints": pilot["checkpoints"],
                "dataRole": "development",
                "goldPanel": "representative",
                "approvedOccurrenceCount": 3,
                "runtimeEnvironment": {
                    "commonRuntime": {
                        "osVersion": "test",
                        "osBuildVersion": "test",
                        "machineArchitecture": "arm64",
                        "xcodeVersion": "test",
                        "swiftVersion": "test",
                    },
                    "experimentHarnessSHA256ByCheckpoint": pilot["measurementContract"][
                        "analysisIdentity"
                    ]["checkpointExportHarnessSHA256"],
                    "naturalLanguageRuntimeByRun": {run_id: ["test"] for run_id in RUN_IDS},
                    "languageSelectionModesByRun": {run_id: ["test"] for run_id in RUN_IDS},
                    "dictionaryAttestationStatesByRun": {run_id: ["test"] for run_id in RUN_IDS},
                },
                "provenance": {
                    "goldManifestSHA256": sha256_file(single_path),
                    "checkpoints": pilot["checkpoints"],
                    "analysisCodeSHA256": "a" * 64,
                    "analysisRulesSHA256": "b" * 64,
                },
                "runReports": {
                    run_id: {
                        "splitEvents": {
                            "status": "measured",
                            "actualSplitEventCount": 1,
                            "evaluableActualSplitEventCount": 1,
                        }
                    }
                    for run_id in RUN_IDS
                },
            }
            analysis = root / f"analysis-{row['documentID']}.json"
            analysis.write_text(json.dumps(report), encoding="utf-8")
            analysis_paths.append(analysis)
            gold_paths.append(single_path)

        report = build_report(pilot_path, gold_paths, timing_path, analysis_paths)
        if report["status"] != "complete":
            raise AssertionError("complete development pilot evidence was not recognized")
        if report["annotation"]["ordinaryOccurrence"]["rejectionRateAmongReviewed"] != 0.1:
            raise AssertionError("pilot rejection-rate aggregation changed")
        if report["timing"]["secondsPerReviewedOccurrence"]["mean"] != 2.0:
            raise AssertionError("pilot annotation timing aggregation changed")
        if report["eventYield"]["runs"]["B-requested"]["actualSplitEventCount"] != 4:
            raise AssertionError("pilot split-event yield aggregation changed")

        incomplete = build_report(pilot_path, [], None, [])
        if incomplete["status"] != "incomplete":
            raise AssertionError("empty pilot evidence unexpectedly completed")

        invalid_empty_timing = {
            "schemaVersion": 1,
            "dataRole": "confirmatory",
            "containsExtractedProse": False,
            "sessions": [],
        }
        invalid_empty_timing_path = root / "timing-invalid-empty.json"
        invalid_empty_timing_path.write_text(json.dumps(invalid_empty_timing), encoding="utf-8")
        try:
            build_report(pilot_path, gold_paths, invalid_empty_timing_path, analysis_paths)
        except ValueError:
            pass
        else:
            raise AssertionError("invalid empty timing log unexpectedly passed")

        partial_timing = dict(timing)
        partial_timing["sessions"] = [dict(row) for row in timing["sessions"]]
        partial_timing["sessions"][0]["reviewedOccurrenceCount"] -= 1
        partial_timing_path = root / "timing-partial.json"
        partial_timing_path.write_text(json.dumps(partial_timing), encoding="utf-8")
        partial_report = build_report(pilot_path, gold_paths, partial_timing_path, analysis_paths)
        if partial_report["timing"]["status"] != "incomplete":
            raise AssertionError("partial timing session unexpectedly completed")

        mismatched_analysis = load_json(analysis_paths[0])
        mismatched_analysis["approvedOccurrenceCount"] += 1
        mismatched_analysis_path = root / "analysis-mismatched-approved.json"
        mismatched_analysis_path.write_text(json.dumps(mismatched_analysis), encoding="utf-8")
        try:
            build_report(pilot_path, gold_paths, timing_path, [mismatched_analysis_path, *analysis_paths[1:]])
        except ValueError:
            pass
        else:
            raise AssertionError("analysis/gold approved-occurrence mismatch unexpectedly passed")

        mismatched_identity = load_json(analysis_paths[0])
        mismatched_identity["provenance"]["analysisRulesSHA256"] = "f" * 64
        mismatched_identity_path = root / "analysis-mismatched-identity.json"
        mismatched_identity_path.write_text(json.dumps(mismatched_identity), encoding="utf-8")
        try:
            build_report(pilot_path, gold_paths, timing_path, [mismatched_identity_path, *analysis_paths[1:]])
        except ValueError:
            pass
        else:
            raise AssertionError("mixed pilot analysis identity unexpectedly passed")

        mismatched_runtime = load_json(analysis_paths[0])
        mismatched_runtime["runtimeEnvironment"]["commonRuntime"]["osBuildVersion"] = "different"
        mismatched_runtime_path = root / "analysis-mismatched-runtime.json"
        mismatched_runtime_path.write_text(json.dumps(mismatched_runtime), encoding="utf-8")
        try:
            build_report(pilot_path, gold_paths, timing_path, [mismatched_runtime_path, *analysis_paths[1:]])
        except ValueError:
            pass
        else:
            raise AssertionError("mixed pilot runtime identity unexpectedly passed")

        tampered = load_json(gold_paths[0])
        tampered["documents"][0]["approvedOccurrenceCount"] -= 1
        tampered_path = root / "tampered.json"
        tampered_path.write_text(json.dumps(tampered), encoding="utf-8")
        try:
            build_report(pilot_path, [tampered_path], None, [])
        except ValueError:
            pass
        else:
            raise AssertionError("tampered pilot annotation count unexpectedly passed")
    print("representative-book development pilot evidence self-test passed")


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--pilot-contract", type=Path)
    parser.add_argument("--gold-manifest", type=Path, action="append", default=[])
    parser.add_argument("--timing-log", type=Path)
    parser.add_argument("--analysis-report", type=Path, action="append", default=[])
    parser.add_argument("--output", type=Path)
    parser.add_argument("--self-test", action="store_true")
    parser.add_argument("--check-contract", action="store_true")
    args = parser.parse_args()
    if args.self_test:
        self_test()
        return 0
    if args.check_contract:
        if args.pilot_contract is None:
            parser.error("--check-contract requires --pilot-contract")
        validate_local_pilot_contract(load_json(args.pilot_contract.resolve()))
        print("representative-book development pilot measurement contract is current")
        return 0
    if args.pilot_contract is None or args.output is None:
        parser.error("--pilot-contract and --output are required")
    report = build_report(
        args.pilot_contract.resolve(),
        [path.resolve() for path in args.gold_manifest],
        args.timing_log.resolve() if args.timing_log else None,
        [path.resolve() for path in args.analysis_report],
    )
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(report, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    print(f"wrote representative-book development pilot evidence: {args.output}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
