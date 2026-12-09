#!/usr/bin/env python3
"""Versioned, private representative-book fixed-frame audit contracts.

This route deliberately cannot satisfy the historical exhaustive-gold release gates.
Only reviewed metadata (without text, tokens or labels) may be committed.
"""
from __future__ import annotations

import hashlib
import json
import math
import random
import time
from pathlib import Path

from representative_book_annotation_contract import VALID_POS
from representative_book_lexical_identity import canonical_lemma

SCHEMA = 1
ROUTES = {"exhaustiveGold", "probabilityAudit"}
PHASES = {"preOutput", "labelOutputSeal"}
ROLES = {"development", "confirmatory"}
PANELS = {"ordinaryOccurrence", "representative", "challenge"}
DISPOSITIONS = {"validOutput", "undetermined", "modelFailure", "extractionFailure", "infrastructureFailure", "noEligibleTokens"}
MODES = ("A-requested", "B-requested", "C-requested", "C-automatic")
AUDIT_ACTIONS = {"machineReference", "checkpointExports", "humanProbabilityReview", "analysis"}
SHA_HEX = set("0123456789abcdef")
AUDIT_HARNESS_FILES = (
    "scripts/representative_book_lexical_identity.py",
    "scripts/representative_book_probability_audit_contract.py",
    "scripts/build_representative_book_probability_audit.py",
    "scripts/build_representative_book_reference.py",
    "scripts/serve_representative_book_probability_audit.py",
    "scripts/analyze_representative_book_probability_audit.py",
    "scripts/build_representative_book_development_automated_report.py",
    "scripts/build_representative_book_development_audit_inventory.py",
    "scripts/build_representative_book_development_feasibility.py",
    "scripts/prepare_representative_book_development_calibration.py",
    "scripts/verify_representative_book_development_calibration_authorization.py",
    "scripts/verify_representative_book_development_probability_authorization.py",
    "scripts/run_representative_book_checkpoint_exports.py",
    "scripts/freeze_representative_book_experiment.py",
    "scripts/aggregate_representative_book_release_evidence.py",
)


def sha(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def digest(value: object) -> str:
    return hashlib.sha256(json.dumps(value, sort_keys=True, ensure_ascii=False, separators=(",", ":")).encode()).hexdigest()


def probability_audit_harness_sha256(repo_root: Path) -> str:
    hashes = {}
    for relative in AUDIT_HARNESS_FILES:
        path = repo_root / relative
        if not path.is_file():
            raise ValueError(f"probability-audit harness file is missing: {relative}")
        hashes[relative] = sha(path)
    return digest(hashes)


def require_hash(value: object, name: str) -> str:
    if not isinstance(value, str) or len(value) != 64 or set(value) - SHA_HEX:
        raise ValueError(f"{name} must be a lowercase SHA-256")
    return value


def require_route(value: dict) -> str:
    route = value.get("evidenceRoute", "exhaustiveGold")
    if route not in ROUTES:
        raise ValueError(f"unsupported evidenceRoute: {route!r}")
    return route


def select_second_review(design: dict, submitted_first_ids: list[str]) -> list[str]:
    roster = sorted(set(submitted_first_ids))
    if len(roster) != len(submitted_first_ids) or not set(roster) <= set(design["reviewOrder"]):
        raise ValueError("invalid first-pass submission roster")
    rng = random.Random(design["secondReview"]["seed"])
    return sorted(rng.sample(roster, math.ceil(len(roster) / 5)))


def first_pass_roster_seal(design: dict, submitted_first_ids: list[str]) -> dict:
    roster = sorted(set(submitted_first_ids))
    second = select_second_review(design, submitted_first_ids)
    value = {
        "schemaVersion": SCHEMA,
        "artifactKind": "firstPassRosterSeal",
        "auditDesignSHA256": design["auditDesignSHA256"],
        "firstPassItemIDs": roster,
        "secondReviewItemIDs": second,
        "secondReviewCount": len(second),
        "selectionPolicy": design["secondReview"],
    }
    value["rosterSealSHA256"] = digest(value)
    return value


def validate_calibration_evidence(evidence: dict, frame: dict, design: dict) -> dict:
    """Verify immutable development calibration before reusing it for another design."""
    from build_representative_book_probability_audit import validate_design

    if not isinstance(evidence, dict) or evidence.get("schemaVersion") != SCHEMA \
            or evidence.get("artifactKind") != "humanCalibrationEvidence":
        raise ValueError("invalid calibration evidence")
    expected = require_hash(evidence.get("calibrationEvidenceSHA256"), "calibrationEvidenceSHA256")
    if digest({k: v for k, v in evidence.items() if k != "calibrationEvidenceSHA256"}) != expected:
        raise ValueError("calibration evidence was modified after sealing")
    source_frame = evidence.get("sourceFrame")
    source_design = evidence.get("sourceDesign")
    source_log = evidence.get("sourceHumanLabelLog")
    if not all(isinstance(value, dict) for value in (source_frame, source_design, source_log)):
        raise ValueError("calibration evidence lacks its source frame, design or label log")
    validate_design(source_frame, source_design)
    if source_design["role"] != "development" \
            or source_frame["panel"] != frame["panel"] \
            or source_frame["identityPolicy"] != frame["identityPolicy"]:
        raise ValueError("calibration source is incompatible with the target audit")
    if design["role"] == "development":
        common = lambda value: {
            key: item for key, item in value.items()
            if key not in {"reviewBudget", "auditDesignSHA256"}
        }
        if source_frame != frame or common(source_design) != common(design) \
                or source_design["reviewBudget"]["status"] != "calibrationRequired" \
                or (design != source_design and design["reviewBudget"]["status"] != "frozen"):
            raise ValueError("development calibration requires an unchanged frame and design selection")
    if source_log.get("calibrationEvidence") is not None \
            or any(row.get("queue") != "diagnostic" for row in source_log.get("entries", [])) \
            or source_log.get("adjudications") \
            or source_log.get("firstPassRosterSeal"):
        raise ValueError("calibration source must contain only diagnostic review")
    validate_human_label_log(source_log, source_frame, source_design)
    if source_log["timerSummary"]["activeReviewers"]:
        raise ValueError("pause all calibration sessions before sealing their evidence")
    if not any(row.get("status") == "qualified" for row in source_log["qualifications"]):
        raise ValueError("calibration evidence has no passed human qualification")
    return source_log


def identity(occ: dict, doc: dict) -> str:
    fields = (doc["documentID"], doc["sourceSHA256"], doc["sampledTextSHA256"],
              occ["sourceUnitNumber"], occ["sampledUnitIndex"],
              occ["utf16Location"], occ["utf16Length"])
    return digest(fields)


def frame_from_templates(corpus: dict, annotations: dict[str, dict], *, role: str,
                         panel: str = "ordinaryOccurrence") -> dict:
    if role not in ROLES or panel not in PANELS:
        raise ValueError("unsupported role or panel")
    documents = []
    seen = set()
    for doc in corpus["documents"]:
        if doc["dataRole"] != role:
            continue
        key = doc["documentID"]
        row = {"documentID": key, "workFamilyID": doc["workFamilyID"],
               "language": doc["language"], "dataRole": role, "panel": panel,
               "sourceSHA256": require_hash(doc["sourceSHA256"], "sourceSHA256"),
               "sourceFormat": doc["documentFormat"]}
        if key not in annotations:
            row.update(disposition="extractionFailure", occurrenceCount=0, occurrences=[],
                       failureReason="no verified frame template supplied")
        else:
            a = annotations[key]
            src = a["source"]
            if a.get("panel") != panel or src.get("sourceSHA256") != doc["sourceSHA256"] or src.get("dataRole") != role:
                raise ValueError(f"frame source/panel/role mismatch: {key}")
            occ = []
            for anchor in a["anchors"]:
                for item in anchor["occurrences"]:
                    unit = {k: item[k] for k in ("sourceUnitNumber", "sampledUnitIndex", "utf16Location", "utf16Length", "surface", "context", "contextFingerprint")}
                    unit["itemID"] = identity(item, {"documentID": key, "sourceSHA256": doc["sourceSHA256"], "sampledTextSHA256": a["sampledTextSHA256"]})
                    if unit["itemID"] in seen:
                        raise ValueError("duplicate physical occurrence in frame")
                    seen.add(unit["itemID"])
                    occ.append(unit)
            row.update(disposition="eligible" if occ else "noEligibleTokens", occurrenceCount=len(occ), occurrences=occ,
                       sampledTextSHA256=require_hash(a["sampledTextSHA256"], "sampledTextSHA256"),
                       candidateSelectionPolicyVersion=a["candidateSelectionPolicyVersion"],
                       sourceUnitCount=src["sourceUnitCount"],
                       sampledUnitNumbers=src["sampledUnitNumbers"])
        documents.append(row)
    if len(documents) != sum(d["dataRole"] == role for d in corpus["documents"]):
        raise ValueError("scheduled source disposition count mismatch")
    result = {"schemaVersion": SCHEMA, "evidenceRoute": "probabilityAudit", "artifactKind": "sourceFrame",
              "role": role, "panel": panel, "sourceManifestSHA256": digest(corpus), "documents": documents,
              "processingScope": "sampledTextAndIndex", "languageProbeScope": "sampledTextDiagnostic",
              "identityPolicy": "lowercase-lemma-coarse-pos-v1"}
    result["frameSHA256"] = digest(result)
    return result


def validate_frame(frame: dict) -> None:
    if frame.get("schemaVersion") != SCHEMA or require_route(frame) != "probabilityAudit" or frame.get("artifactKind") != "sourceFrame":
        raise ValueError("unsupported audit frame contract")
    require_hash(frame.get("frameSHA256"), "frameSHA256")
    if digest({k: v for k, v in frame.items() if k != "frameSHA256"}) != frame["frameSHA256"]:
        raise ValueError("frame modified after identity was assigned")
    seen_docs, seen_items = set(), set()
    for doc in frame["documents"]:
        if doc["documentID"] in seen_docs:
            raise ValueError("duplicate document")
        seen_docs.add(doc["documentID"])
        if doc["disposition"] not in {"eligible", "noEligibleTokens", "extractionFailure"}:
            raise ValueError("unknown source disposition")
        if doc["occurrenceCount"] != len(doc["occurrences"]):
            raise ValueError("occurrence count mismatch")
        if doc["disposition"] != "eligible" and doc["occurrences"]:
            raise ValueError("failed source contains a fabricated population")
        sampled_units = doc.get("sampledUnitNumbers", [])
        if doc["disposition"] == "eligible" and (
            not isinstance(sampled_units, list)
            or not sampled_units
            or any(type(unit) is not int for unit in sampled_units)
        ):
            raise ValueError("eligible source has invalid sampled-unit numbers")
        for o in doc["occurrences"]:
            unit_index = o.get("sampledUnitIndex")
            source_unit = o.get("sourceUnitNumber")
            location = o.get("utf16Location")
            length = o.get("utf16Length")
            if (type(unit_index) is not int or not 0 <= unit_index < len(sampled_units)
                    or type(source_unit) is not int
                    or source_unit != sampled_units[unit_index]):
                raise ValueError("physical occurrence does not belong to its sampled unit")
            if (type(location) is not int or location < 0
                    or type(length) is not int or length <= 0):
                raise ValueError("physical occurrence has invalid UTF-16 range")
            if o["itemID"] in seen_items or o["itemID"] != identity(o, doc):
                raise ValueError("duplicate or tampered physical occurrence")
            seen_items.add(o["itemID"])


def _normalized_source_context(text: str, graphemes: list[int], start_index: int,
                               end_index: int) -> tuple[str, int | None, int | None]:
    """Match Swift Character whitespace splitting and locate the original target."""
    left_index = max(0, start_index - 90)
    right_index = min(len(graphemes) - 1, end_index + 90)
    result: list[str] = []
    utf16_offset = 0
    target_start = None
    target_end = None
    pending_space = False
    for index in range(left_index, right_index):
        start = graphemes[index]
        cluster = text[start:graphemes[index + 1]]
        if cluster[0].isspace():
            pending_space = bool(result)
            continue
        if pending_space:
            result.append(" ")
            utf16_offset += 1
            pending_space = False
        if index == start_index:
            target_start = utf16_offset
        result.append(cluster)
        utf16_offset += len(cluster.encode("utf-16-le")) // 2
        if index + 1 == end_index:
            target_end = utf16_offset
    return "".join(result), target_start, target_end


def validate_frame_source_bundles(frame: dict, bundle_index: dict[str, str], *,
                                  context_ranges: dict[str, tuple[int, int]] | None = None,
                                  bundle_bytes: dict[str, bytes] | None = None,
                                  ) -> dict[str, list[str]]:
    """Verify frozen physical occurrences against private, source-bound sample bundles.

    The candidate producer measures spans in UTF-16 and builds context from 90
    Swift Character (extended grapheme cluster) positions on either side.
    """
    validate_frame(frame)
    if not isinstance(bundle_index, dict):
        raise ValueError("source bundle index must map document IDs to bundle paths")
    try:
        import regex  # Unicode extended grapheme clusters, matching Swift Character boundaries.
    except ImportError as exc:
        raise RuntimeError("source bundle validation requires the Python 'regex' package") from exc

    verified: dict[str, list[str]] = {}
    for doc in frame["documents"]:
        if doc["disposition"] != "eligible":
            continue
        doc_id = doc["documentID"]
        path = bundle_index.get(doc_id)
        if not isinstance(path, str) or not path:
            raise ValueError(f"source bundle missing for eligible frame document {doc_id}")
        try:
            raw = Path(path).read_bytes() if bundle_bytes is None else bundle_bytes[doc_id]
            bundle = json.loads(raw.decode("utf-8"))
        except (OSError, UnicodeError, json.JSONDecodeError) as exc:
            raise ValueError(f"source bundle unreadable for {doc_id}") from exc
        if not isinstance(bundle, dict) or any(
            bundle.get(bundle_key) != doc.get(doc_key)
            for bundle_key, doc_key in (
                ("sourceSHA256", "sourceSHA256"),
                ("sampledTextSHA256", "sampledTextSHA256"),
                ("languageCode", "language"),
                ("documentFormat", "sourceFormat"),
                ("dataRole", "dataRole"),
                ("panel", "panel"),
                ("candidateSelectionPolicyVersion", "candidateSelectionPolicyVersion"),
                ("sourceUnitCount", "sourceUnitCount"),
                ("sampledUnitNumbers", "sampledUnitNumbers"),
            )
        ) or bundle.get("schemaVersion") != 2 or bundle.get("containsExtractedProse") is not True:
            raise ValueError(f"source bundle provenance differs from frame for {doc_id}")
        texts = bundle.get("sampledTexts")
        if (not isinstance(texts, list) or len(texts) != len(doc["sampledUnitNumbers"])
                or any(not isinstance(text, str) for text in texts)):
            raise ValueError(f"source bundle sampled units malformed for {doc_id}")
        actual_hash = hashlib.sha256("\n\x1e\n".join(texts).encode("utf-8")).hexdigest()
        if actual_hash != doc["sampledTextSHA256"]:
            raise ValueError(f"source bundle sampled text hash mismatch for {doc_id}")

        occurrences_by_unit: dict[int, list[dict]] = {}
        for item in doc["occurrences"]:
            occurrences_by_unit.setdefault(item["sampledUnitIndex"], []).append(item)
        for unit_index, occurrences in occurrences_by_unit.items():
            text = texts[unit_index]
            utf16 = [0]
            for char in text:
                utf16.append(utf16[-1] + (2 if ord(char) > 0xFFFF else 1))
            offsets = {offset: index for index, offset in enumerate(utf16)}
            graphemes = [match.start() for match in regex.finditer(r"\X", text)] + [len(text)]
            grapheme_indices = {offset: index for index, offset in enumerate(graphemes)}
            for item in occurrences:
                start = offsets.get(item["utf16Location"])
                end = offsets.get(item["utf16Location"] + item["utf16Length"])
                if start is None or end is None or start >= end:
                    raise ValueError(f"occurrence UTF-16 boundary invalid for {doc_id}")
                if text[start:end] != item["surface"]:
                    raise ValueError(f"occurrence source span mismatch for {doc_id}")
                if start not in grapheme_indices or end not in grapheme_indices:
                    raise ValueError(f"occurrence grapheme boundary invalid for {doc_id}")
                expected_context, context_start, context_end = _normalized_source_context(
                    text, graphemes, grapheme_indices[start], grapheme_indices[end]
                )
                if item["context"] != expected_context:
                    raise ValueError(f"occurrence source context mismatch for {doc_id}")
                if hashlib.sha256(item["context"].encode("utf-8")).hexdigest() != item["contextFingerprint"]:
                    raise ValueError(f"occurrence context fingerprint mismatch for {doc_id}")
                if context_ranges is not None:
                    if context_start is None or context_end is None \
                            or context_start >= context_end \
                            or item["surface"].encode("utf-16-le") != item["context"].encode("utf-16-le")[
                                2 * context_start:2 * context_end]:
                        raise ValueError(f"occurrence context target span mismatch for {doc_id}")
                    context_ranges[item["itemID"]] = (context_start, context_end - context_start)
        verified[doc_id] = texts
    return verified


def validate_reference_output(value: dict, frame: dict) -> None:
    validate_frame(frame)
    if value.get("schemaVersion") != SCHEMA \
            or value.get("evidenceRoute") != "probabilityAudit" \
            or value.get("artifactKind") != "machineReference" \
            or value.get("referenceIsHumanGold") is not False:
        raise ValueError("unsupported machine-reference artifact")
    if value.get("frameSHA256") != frame["frameSHA256"]:
        raise ValueError("machine reference belongs to another frame")
    expected_hash = value.get("referenceOutputSHA256")
    require_hash(expected_hash, "referenceOutputSHA256")
    if digest({k: v for k, v in value.items() if k != "referenceOutputSHA256"}) != expected_hash:
        raise ValueError("machine reference modified after identity was assigned")
    documents = {row["documentID"]: row for row in value.get("documents", [])}
    if set(documents) != {row["documentID"] for row in frame["documents"]}:
        raise ValueError("machine reference must account for every frame document")
    for doc in frame["documents"]:
        output = documents[doc["documentID"]]
        if output.get("sourceSHA256") != doc["sourceSHA256"] \
                or output.get("disposition") != doc["disposition"]:
            raise ValueError("machine-reference source disposition differs from frame")
        items = output.get("items", [])
        if doc["disposition"] != "eligible":
            if items:
                raise ValueError("failed/no-token source has fabricated machine-reference items")
            continue
        expected_ids = {item["itemID"] for item in doc["occurrences"]}
        actual_ids = [item.get("itemID") for item in items]
        if len(actual_ids) != len(expected_ids) or set(actual_ids) != expected_ids:
            raise ValueError("machine reference does not cover the complete eligible frame")
        for item in items:
            if item.get("referenceIsHumanGold") is not False:
                raise ValueError("machine reference may not populate human-gold provenance")
            if item.get("alignment") not in {
                "exactUnique", "multipleAnalyses", "boundaryMismatch", "noReference", "unavailableMapping"
            }:
                raise ValueError("machine reference has an unsupported alignment disposition")
            if item["alignment"] == "exactUnique":
                if not isinstance(item.get("mappedLemma"), str) or not item["mappedLemma"].strip() \
                        or item.get("mappedPOS") not in VALID_POS:
                    raise ValueError("exact machine reference requires a mapped lemma/coarse POS")


def human_response_key(entry: dict) -> tuple[str, ...]:
    action = entry.get("action")
    if action == "approve":
        return ("approve", canonical_lemma(entry.get("lemma", "")), str(entry.get("pos") or ""))
    if action in {"invalid", "cannotJudge"}:
        return (action,)
    raise ValueError("human response has invalid action")


def replay_timer_summary(
    events: list[dict],
    *,
    now: float | None = None,
    session_limit_seconds: float | None = None,
    person_time_cap_seconds: float | None = None,
) -> dict:
    """Replay reviewer timer events under the frozen session and person-time caps."""
    current = time.time() if now is None else float(now)
    indexed = list(enumerate(events))
    indexed.sort(key=lambda pair: (float(pair[1]["epochSeconds"]), pair[0]))
    if indexed:
        current = max(current, float(indexed[-1][1]["epochSeconds"]))

    active_since: dict[str, float] = {}
    total = 0.0
    by_reviewer: dict[str, float] = {}
    cap_reached = False
    cursor = float(indexed[0][1]["epochSeconds"]) if indexed else current

    session_limit = (
        float(session_limit_seconds)
        if isinstance(session_limit_seconds, (int, float)) and session_limit_seconds > 0
        else None
    )
    person_cap = (
        float(person_time_cap_seconds)
        if isinstance(person_time_cap_seconds, (int, float)) and person_time_cap_seconds >= 0
        else None
    )

    def accrue_until(target: float) -> None:
        nonlocal cursor, total, cap_reached
        target = max(cursor, float(target))
        while cursor < target and active_since and not cap_reached:
            boundary = target
            if session_limit is not None:
                boundary = min(
                    boundary,
                    min(started + session_limit for started in active_since.values()),
                )
            delta = max(0.0, boundary - cursor)
            if delta > 0:
                if person_cap is not None:
                    remaining = max(0.0, person_cap - total)
                    if remaining <= 0:
                        cap_reached = True
                        active_since.clear()
                        cursor = boundary
                        break
                    seconds_to_cap = remaining / len(active_since)
                    if seconds_to_cap <= delta:
                        for reviewer in active_since:
                            by_reviewer[reviewer] = by_reviewer.get(reviewer, 0.0) + seconds_to_cap
                        total = person_cap
                        cursor += seconds_to_cap
                        cap_reached = True
                        active_since.clear()
                        break
                for reviewer in active_since:
                    by_reviewer[reviewer] = by_reviewer.get(reviewer, 0.0) + delta
                total += delta * len(active_since)
                cursor = boundary
            if session_limit is not None:
                expired = [
                    reviewer
                    for reviewer, started in active_since.items()
                    if started + session_limit <= cursor + 1e-12
                ]
                for reviewer in expired:
                    active_since.pop(reviewer, None)
            if delta == 0 and boundary >= target:
                break
        cursor = max(cursor, target)

    for _, event in indexed:
        timestamp = float(event["epochSeconds"])
        accrue_until(timestamp)
        if cap_reached:
            continue
        reviewer = event["reviewerID"]
        if event["action"] == "start":
            active_since.setdefault(reviewer, timestamp)
        elif event["action"] == "pause":
            active_since.pop(reviewer, None)
    accrue_until(current)

    return {
        "personSeconds": total,
        "byReviewer": by_reviewer,
        "activeReviewers": sorted(active_since),
        "sessionLimitSeconds": session_limit,
        "personTimeCapSeconds": person_cap,
        "capReached": cap_reached or (person_cap is not None and total >= person_cap),
        "asOfEpochSeconds": current,
    }


def human_reliability_summary(value: dict) -> dict:
    entries = value.get("entries", [])
    first = {
        entry["itemID"]: entry
        for entry in entries
        if entry.get("queue") == "probability" and entry.get("pass") == "first"
    }
    second = {
        entry["itemID"]: entry
        for entry in entries
        if entry.get("queue") == "probability" and entry.get("pass") == "second"
    }
    adjudications = {entry["itemID"]: entry for entry in value.get("adjudications", [])}
    roster = value.get("firstPassRosterSeal")
    planned_second = set(roster.get("secondReviewItemIDs", [])) if isinstance(roster, dict) else set()
    completed_second = planned_second & set(second)
    disagreements = {
        item_id
        for item_id in completed_second
        if item_id in first and human_response_key(first[item_id]) != human_response_key(second[item_id])
    }
    agreements = completed_second - disagreements
    missing_second = planned_second - set(second)
    missing_adjudication = disagreements - set(adjudications)
    if not isinstance(roster, dict) or not planned_second:
        status = "unverified"
    elif missing_second:
        status = "incomplete"
    elif missing_adjudication:
        status = "unresolvedDisagreements"
    else:
        status = "measured"
    timer = value.get("timerSummary", {})
    return {
        "status": status,
        "plannedSecondReviewCount": len(planned_second),
        "completedSecondReviewCount": len(completed_second),
        "missingSecondReviewItemIDs": sorted(missing_second),
        "agreementCount": len(agreements),
        "disagreementCount": len(disagreements),
        "agreementRate": (
            len(agreements) / len(completed_second) if completed_second else None
        ),
        "disagreementItemIDs": sorted(disagreements),
        "adjudicatedDisagreementCount": len(disagreements & set(adjudications)),
        "missingAdjudicationItemIDs": sorted(missing_adjudication),
        "timeCapReached": timer.get("capReached") is True,
    }


def resolved_human_labels(value: dict, design: dict) -> dict[str, dict | None]:
    """Resolve accepted labels while leaving incomplete reliability work explicitly unknown."""
    entries = value.get("entries", [])
    first = {
        entry["itemID"]: entry
        for entry in entries
        if entry.get("queue") == "probability" and entry.get("pass") == "first"
    }
    second = {
        entry["itemID"]: entry
        for entry in entries
        if entry.get("queue") == "probability" and entry.get("pass") == "second"
    }
    adjudications = {entry["itemID"]: entry for entry in value.get("adjudications", [])}
    roster = value.get("firstPassRosterSeal") or {}
    planned_second = set(roster.get("secondReviewItemIDs", []))
    labels: dict[str, dict | None] = {}
    for item_id in design.get("reviewOrder", []):
        primary = first.get(item_id)
        if primary is None:
            labels[item_id] = None
            continue
        if item_id not in planned_second:
            labels[item_id] = primary
            continue
        independent = second.get(item_id)
        if independent is None:
            labels[item_id] = None
            continue
        if human_response_key(primary) == human_response_key(independent):
            labels[item_id] = primary
            continue
        labels[item_id] = adjudications.get(item_id)
    return labels


def validate_human_label_log(value: dict, frame: dict, design: dict) -> None:
    validate_frame(frame)
    if value.get("schemaVersion") != SCHEMA \
            or value.get("evidenceRoute") != "probabilityAudit" \
            or value.get("artifactKind") != "humanLabelLog":
        raise ValueError("unsupported human-label log")
    if value.get("frameSHA256") != frame["frameSHA256"] \
            or value.get("auditDesignSHA256") != design.get("auditDesignSHA256"):
        raise ValueError("human-label log belongs to another frame/design")
    expected = value.get("humanLabelLogSHA256")
    require_hash(expected, "humanLabelLogSHA256")
    if digest({k: v for k, v in value.items() if k != "humanLabelLogSHA256"}) != expected:
        raise ValueError("human-label log modified after identity was assigned")
    frame_ids = {
        item["itemID"]
        for doc in frame["documents"]
        for item in doc.get("occurrences", [])
    }
    probability_ids = set(design.get("reviewOrder", []))
    diagnostic_ids = set(design.get("diagnosticIDs", []))
    calibration = value.get("calibrationEvidence")
    source_log = validate_calibration_evidence(calibration, frame, design) if calibration is not None else None
    prior_diagnostics = sum(
        entry.get("queue") == "diagnostic" for entry in source_log["entries"]
    ) if source_log is not None else 0
    if design["role"] == "development" and prior_diagnostics + sum(
        entry.get("queue") == "diagnostic" for entry in value.get("entries", [])
    ) > 50:
        raise ValueError("development diagnostic judgment ceiling (50) exceeded")
    seen: set[tuple[str, ...]] = set()
    first_entries: dict[str, dict] = {}
    second_entries: dict[str, dict] = {}
    reviewers = {row.get("reviewerID"): row for row in value.get("reviewers", [])}
    item_languages = {
        item["itemID"]: doc["language"]
        for doc in frame["documents"]
        for item in doc.get("occurrences", [])
    }
    qualifications = value.get("qualifications")
    if not isinstance(qualifications, list):
        raise ValueError("human-label log must preserve reviewer qualifications")
    qualification_by_reviewer_language: dict[tuple[str, str], dict] = {}
    if source_log is not None:
        for source_reviewer in source_log["reviewers"]:
            reviewer = reviewers.get(source_reviewer["reviewerID"])
            if reviewer is None or reviewer.get("languages") != source_reviewer["languages"] \
                    or reviewer.get("ontologyAcknowledged") is not True:
                raise ValueError("inherited calibration reviewer registration changed")
        for prior in source_log["qualifications"]:
            if prior["status"] == "qualified":
                qualification_by_reviewer_language[(prior["reviewerID"], prior["language"])] = prior
    for qualification in qualifications:
        if qualification.get("schemaVersion") != 1 \
                or qualification.get("artifactKind") != "humanReviewerQualification" \
                or qualification.get("humanProvenance") is not True:
            raise ValueError("reviewer qualification lacks immutable human provenance")
        if qualification.get("frameSHA256") != frame["frameSHA256"] \
                or qualification.get("auditDesignSHA256") != design.get("auditDesignSHA256"):
            raise ValueError("reviewer qualification belongs to another frame/design")
        reviewer = qualification.get("reviewerID")
        language = qualification.get("language")
        registration = reviewers.get(reviewer)
        if not isinstance(reviewer, str) or not reviewer.strip() \
                or language not in {"en", "de"} \
                or not isinstance(registration, dict) \
                or registration.get("ontologyAcknowledged") is not True \
                or language not in registration.get("languages", []):
            raise ValueError("reviewer qualification lacks matching registration/language competence")
        calibration_ids = qualification.get("calibrationItemIDs")
        if not isinstance(calibration_ids, list) or not calibration_ids \
                or len(calibration_ids) != len(set(calibration_ids)) \
                or not set(calibration_ids) <= diagnostic_ids \
                or any(item_languages.get(item_id) != language for item_id in calibration_ids):
            raise ValueError("reviewer qualification has invalid frozen calibration items")
        calibration_submission_hashes = qualification.get(
            "calibrationSubmissionSHA256ByItemID"
        )
        if not isinstance(calibration_submission_hashes, dict) \
                or set(calibration_submission_hashes) != set(calibration_ids):
            raise ValueError("reviewer qualification lacks exact calibration-submission bindings")
        for item_id, submission_hash in calibration_submission_hashes.items():
            require_hash(
                submission_hash,
                f"reviewer qualification calibration submission {item_id}",
            )
        result = qualification.get("calibrationResult")
        if result not in {
            "passedKnownReferenceCalibration",
            "didNotPassKnownReferenceCalibration",
        }:
            raise ValueError("reviewer qualification has invalid calibration result")
        expected_status = (
            "qualified" if result == "passedKnownReferenceCalibration" else "exploratory"
        )
        if qualification.get("status") != expected_status:
            raise ValueError("reviewer qualification status disagrees with calibration result")
        require_hash(
            qualification.get("calibrationReferenceSHA256"),
            "reviewer qualification calibrationReferenceSHA256",
        )
        limitations = qualification.get("limitations")
        if not isinstance(limitations, list) \
                or any(not isinstance(item, str) or not item.strip() for item in limitations):
            raise ValueError("reviewer qualification limitations are invalid")
        if not isinstance(qualification.get("recordedAtUTC"), str) \
                or not qualification["recordedAtUTC"].strip():
            raise ValueError("reviewer qualification lacks a recorded timestamp")
        qualification_hash = qualification.get("qualificationSHA256")
        require_hash(qualification_hash, "reviewer qualification qualificationSHA256")
        if digest({
            key: item
            for key, item in qualification.items()
            if key != "qualificationSHA256"
        }) != qualification_hash:
            raise ValueError("reviewer qualification was modified after identity was assigned")
        qualification_key = (reviewer, language)
        if qualification_key in qualification_by_reviewer_language:
            raise ValueError("reviewer qualification is duplicated for one reviewer/language")
        qualification_by_reviewer_language[qualification_key] = qualification
    for entry in value.get("entries", []):
        queue = entry.get("queue")
        review_pass = entry.get("pass")
        item_id = entry.get("itemID")
        if queue == "diagnostic" and source_log is not None and design["role"] == "development" and any(
            prior["reviewerID"] == entry.get("reviewerID") and prior["itemID"] == item_id
            for prior in source_log["entries"]
        ):
            raise ValueError("diagnostic judgment was already recorded during calibration")
        if entry.get("humanProvenance") is not True:
            raise ValueError("human-label entry lacks human provenance")
        if entry.get("frameSHA256") != frame["frameSHA256"] \
                or entry.get("auditDesignSHA256") != design.get("auditDesignSHA256"):
            raise ValueError("human-label entry belongs to another frame/design")
        if queue not in {"probability", "diagnostic"} or review_pass not in {"first", "second"}:
            raise ValueError("human-label entry has invalid queue/pass")
        if queue == "diagnostic" and review_pass != "first":
            raise ValueError("diagnostic queue cannot masquerade as independent second review")
        allowed = probability_ids if queue == "probability" else diagnostic_ids
        if item_id not in frame_ids or item_id not in allowed:
            raise ValueError("human-label entry is outside its frozen review queue")
        reviewer = entry.get("reviewerID")
        key = (
            (queue, review_pass, item_id)
            if queue == "probability"
            else (queue, review_pass, item_id, str(reviewer))
        )
        if key in seen:
            raise ValueError("duplicate human-label response for one queue/pass/item")
        seen.add(key)
        if not isinstance(reviewer, str) or not reviewer.strip():
            raise ValueError("human-label entry has no reviewer identity")
        registration = reviewers.get(reviewer)
        if not isinstance(registration, dict) \
                or registration.get("ontologyAcknowledged") is not True \
                or item_languages.get(item_id) not in registration.get("languages", []):
            raise ValueError("human-label entry reviewer lacks recorded language/ontology qualification")
        if queue == "probability":
            qualification = qualification_by_reviewer_language.get(
                (reviewer, item_languages[item_id])
            )
            if not isinstance(qualification, dict) \
                    or qualification.get("status") != "qualified" \
                    or qualification.get("calibrationResult") != "passedKnownReferenceCalibration":
                raise ValueError(
                    "probability human-label entry lacks recorded passed calibration"
                )
        action = entry.get("action")
        if action not in {"approve", "invalid", "cannotJudge"}:
            raise ValueError("human-label entry has invalid action")
        if action == "approve":
            if not isinstance(entry.get("lemma"), str) or not entry["lemma"].strip() \
                    or entry.get("pos") not in VALID_POS:
                raise ValueError("approved human label requires lemma and allowed coarse POS")
        elif not isinstance(entry.get("reason"), str) or not entry["reason"].strip():
            raise ValueError("invalid/cannot-judge human response requires a reason")
        forbidden = {
            "referenceLabel", "machineLabel", "checkpoint", "checkpointIdentity",
            "confidence", "splitDecision", "firstPassAnswer",
        }
        if any(field in entry for field in forbidden):
            raise ValueError("blind human-label payload contains forbidden machine/earlier-answer fields")
        if queue == "probability" and review_pass == "first":
            first_entries[item_id] = entry
        elif queue == "probability" and review_pass == "second":
            second_entries[item_id] = entry
    diagnostic_submissions = {
        (entry.get("reviewerID"), entry.get("itemID")): digest(entry)
        for entry in value.get("entries", [])
        if entry.get("queue") == "diagnostic" and entry.get("pass") == "first"
    }
    for qualification in qualifications:
        reviewer = qualification["reviewerID"]
        for item_id in qualification["calibrationItemIDs"]:
            actual_hash = diagnostic_submissions.get((reviewer, item_id))
            expected_hash = qualification["calibrationSubmissionSHA256ByItemID"][item_id]
            if actual_hash is None:
                raise ValueError(
                    "reviewer qualification lacks completed diagnostic calibration responses"
                )
            if actual_hash != expected_hash:
                raise ValueError(
                    "reviewer qualification calibration-submission binding changed"
                )
    for item_id, second in second_entries.items():
        first = first_entries.get(item_id)
        if first is None:
            raise ValueError("second-review response has no first-pass response")
        if first["reviewerID"] == second["reviewerID"]:
            raise ValueError("independent second review must use a distinct reviewer")
    roster = value.get("firstPassRosterSeal")
    if first_entries and roster is None:
        raise ValueError("probability first-pass labels require a sealed randomized roster")
    if roster is not None:
        expected_roster = first_pass_roster_seal(design, sorted(first_entries))
        if roster != expected_roster:
            raise ValueError("first-pass roster seal differs from frozen randomized selection")
        if not set(second_entries) <= set(expected_roster["secondReviewItemIDs"]):
            raise ValueError("second-review response lies outside the frozen randomized roster")
    seen_adjudications: set[str] = set()
    for adjudication in value.get("adjudications", []):
        item_id = adjudication.get("itemID")
        if item_id in seen_adjudications:
            raise ValueError("duplicate adjudication for one probability item")
        seen_adjudications.add(item_id)
        if adjudication.get("artifactKind") != "humanAuditAdjudication" \
                or adjudication.get("humanProvenance") is not True:
            raise ValueError("adjudication lacks human provenance")
        if adjudication.get("frameSHA256") != frame["frameSHA256"] \
                or adjudication.get("auditDesignSHA256") != design.get("auditDesignSHA256"):
            raise ValueError("adjudication belongs to another frame/design")
        first = first_entries.get(item_id)
        second = second_entries.get(item_id)
        if first is None or second is None \
                or human_response_key(first) == human_response_key(second):
            raise ValueError("adjudication requires a completed independent disagreement")
        reviewer = adjudication.get("reviewerID")
        registration = reviewers.get(reviewer)
        if not isinstance(reviewer, str) or not reviewer.strip() \
                or not isinstance(registration, dict) \
                or registration.get("ontologyAcknowledged") is not True \
                or item_languages.get(item_id) not in registration.get("languages", []):
            raise ValueError("adjudicator lacks recorded language/ontology qualification")
        qualification = qualification_by_reviewer_language.get(
            (reviewer, item_languages[item_id])
        )
        if not isinstance(qualification, dict) \
                or qualification.get("status") != "qualified" \
                or qualification.get("calibrationResult") != "passedKnownReferenceCalibration":
            raise ValueError("adjudicator lacks recorded passed calibration")
        if adjudication.get("firstSubmissionSHA256") != digest(first) \
                or adjudication.get("secondSubmissionSHA256") != digest(second):
            raise ValueError("adjudication does not bind the original independent submissions")
        action = adjudication.get("action")
        if action == "approve":
            if not isinstance(adjudication.get("lemma"), str) or not adjudication["lemma"].strip() \
                    or adjudication.get("pos") not in VALID_POS:
                raise ValueError("approved adjudication requires lemma and allowed coarse POS")
        elif action not in {"invalid", "cannotJudge"}:
            raise ValueError("adjudication has invalid action")
        if not isinstance(adjudication.get("reason"), str) or not adjudication["reason"].strip():
            raise ValueError("adjudication requires a reason")
    timer_events = value.get("timerEvents")
    recorded_timer_summary = value.get("timerSummary")
    if not isinstance(timer_events, list) or not isinstance(recorded_timer_summary, dict) \
            or not isinstance(recorded_timer_summary.get("personSeconds"), (int, float)) \
            or not isinstance(recorded_timer_summary.get("capReached"), bool) \
            or not isinstance(recorded_timer_summary.get("asOfEpochSeconds"), (int, float)):
        raise ValueError("human-label log must preserve timer events and a valid timer summary")
    for event in timer_events:
        if event.get("action") not in {"start", "pause"} \
                or event.get("reviewerID") not in reviewers \
                or not isinstance(event.get("epochSeconds"), (int, float)):
            raise ValueError("human-label log contains an invalid timer event")
    if source_log is not None and design["role"] == "development":
        source_events = source_log["timerEvents"]
        if timer_events[:len(source_events)] != source_events:
            raise ValueError("development timer history must include calibration time")
    expected_timer_summary = replay_timer_summary(
        timer_events,
        now=float(recorded_timer_summary["asOfEpochSeconds"]),
        session_limit_seconds=design.get("sessionLimitSeconds"),
        person_time_cap_seconds=design.get("timeLimitPersonSeconds"),
    )
    if recorded_timer_summary != expected_timer_summary:
        raise ValueError("human-label timer summary does not replay from immutable timer events")
    expected_reliability = human_reliability_summary(value)
    if value.get("reliability") != expected_reliability:
        raise ValueError("human-label reliability summary does not match immutable review records")


def certificate_identity(value: dict) -> str:
    return value.get("certificateSHA256") or digest(value)


def development_producer_binding(certificate: dict, source_bundle_binding: str) -> dict:
    """Identify one explicitly frozen regeneration and its exact source bundles."""
    validate_certificate(certificate, phase="preOutput")
    if source_bundle_binding != certificate.get("developmentSourceBundleBindingSHA256"):
        raise ValueError("source bundle bytes differ from the frozen development producer")
    return {
        "developmentProducerRunID": require_hash(certificate.get("developmentProducerRunID"), "developmentProducerRunID"),
        "preOutputCertificateSHA256": require_hash(certificate.get("certificateSHA256"), "certificateSHA256"),
        "sourceBundleBindingSHA256": require_hash(source_bundle_binding, "sourceBundleBindingSHA256"),
    }


def read_development_source_bundles(frame: dict, bundle_index: dict[str, str]) -> tuple[dict[str, bytes], str]:
    validate_frame(frame)
    if frame.get("role") != "development" or frame.get("panel") != "ordinaryOccurrence" \
            or any(doc.get("dataRole") != "development" or doc.get("panel") != "ordinaryOccurrence"
                   for doc in frame["documents"]):
        raise ValueError("producer-bound regeneration is development ordinary-occurrence only")
    eligible = {doc["documentID"] for doc in frame["documents"] if doc["disposition"] == "eligible"}
    if not isinstance(bundle_index, dict) or set(bundle_index) != eligible:
        raise ValueError("producer bundle index differs from eligible frame documents")
    try:
        captured = {doc_id: Path(path).read_bytes() for doc_id, path in bundle_index.items()}
    except (OSError, TypeError) as exc:
        raise ValueError("producer source bundle unreadable") from exc
    validate_frame_source_bundles(frame, bundle_index, bundle_bytes=captured)
    return captured, digest({doc_id: hashlib.sha256(raw).hexdigest() for doc_id, raw in captured.items()})


def development_source_bundle_binding(frame: dict, bundle_index: dict[str, str]) -> str:
    return read_development_source_bundles(frame, bundle_index)[1]


def development_package_path(root: Path, path: Path) -> Path:
    """Keep a regenerated package's inputs and outputs under its private root."""
    def canonical_alias(value: Path) -> Path:
        value = value.absolute()
        if ".." in value.parts:
            raise ValueError("producer path contains parent traversal")
        for alias in (Path("/var"), Path("/tmp")):
            canonical = Path("/private") / alias.name
            if value.is_relative_to(alias) and alias.resolve() == canonical:
                return canonical / value.relative_to(alias)
        return value

    lexical_root = root.absolute()
    root = canonical_alias(root)
    path = canonical_alias(path)
    if any(component.is_symlink() for component in (root, *root.parents)) \
            or not root.is_dir() or root.stat().st_mode & 0o077 \
            or "confirmatory" in root.parts:
        raise ValueError("regeneration requires an existing private development package directory")
    if path == root or not path.is_relative_to(root) or not path.resolve().is_relative_to(root):
        raise ValueError("producer path must stay within its private development package")
    for component in (path, *path.parents):
        if component == root:
            break
        if component.is_symlink():
            raise ValueError("producer path contains a symlink or parent traversal")
    return lexical_root / path.relative_to(root)


def development_package_bundles(root: Path, bundle_index: dict[str, str]) -> dict[str, str]:
    if not isinstance(bundle_index, dict):
        raise ValueError("producer bundle index must be an object")
    return {
        doc_id: str(development_package_path(root, Path(path) if Path(path).is_absolute() else root / path))
        for doc_id, path in bundle_index.items()
    }


DEVELOPMENT_REGENERATION_INPUTS = ("source-frame.json", "audit-design.json",
                                   "reference-configurations.json", "bundle-index.json",
                                   "pre-output-certificate.json")


def validate_development_regeneration_selection(root: Path, frame: dict, bundle_index: dict[str, str],
                                                certificate: dict, binding: dict) -> dict:
    """Require a published campaign selection before either bound producer can start."""
    if root.name != "regeneration" or root.parent.name != ".development-audit-campaign" \
            or root.parent.is_symlink() or root.is_symlink() or not root.parent.is_dir() \
            or root.parent.stat().st_mode & 0o077:
        raise ValueError("bound producers require the selected canonical campaign regeneration")
    development_package_path(root, root / DEVELOPMENT_REGENERATION_INPUTS[0])
    path = root.parent / "regeneration-selection.json"
    if path.is_symlink() or not path.is_file() or path.stat().st_mode & 0o777 != 0o600 \
            or path.stat().st_nlink != 1:
        raise ValueError("select the development regeneration before starting either producer")
    record = json.loads(path.read_bytes())
    if not isinstance(record, dict) or record.get("schemaVersion") != 1 \
            or record.get("artifactKind") != "developmentRegenerationSelection" \
            or record.get("role") != "development" \
            or record.get("selectionSHA256") != digest({
                key: value for key, value in record.items() if key != "selectionSHA256"
            }):
        raise ValueError("development regeneration selection failed integrity validation")
    for field in ("campaignSHA256", "authorizationVerificationSHA256", "frozenAuditDesignSHA256",
                  "calibrationEvidenceSHA256"):
        require_hash(record.get(field), field)
    if not isinstance(record.get("operatorID"), str) or not record["operatorID"].strip():
        raise ValueError("regeneration selection requires the named operator")
    root_status = root.stat()
    if (record.get("packageRoot"), record.get("packageDevice"), record.get("packageInode")) != (
        str(root.resolve()), root_status.st_dev, root_status.st_ino,
    ) or record.get("producerBinding") != binding:
        raise ValueError("regeneration selection differs from the selected package or producer identity")
    raw = {}
    for name in DEVELOPMENT_REGENERATION_INPUTS:
        selected = development_package_path(root, root / name)
        if not selected.is_file() or selected.stat().st_nlink != 1:
            raise ValueError("regeneration requires independent regular input files")
        raw[name] = selected.read_bytes()
    hashes = {name: hashlib.sha256(value).hexdigest() for name, value in raw.items()}
    if hashes != record.get("inputFileSHA256") or json.loads(raw["source-frame.json"]) != frame \
            or json.loads(raw["pre-output-certificate.json"]) != certificate \
            or json.loads(raw["audit-design.json"]).get("auditDesignSHA256") != record["frozenAuditDesignSHA256"] \
            or hashes["reference-configurations.json"] != certificate["referenceConfigurationSHA256"]:
        raise ValueError("regeneration inputs differ from the pre-output selection")
    selected_bundles = development_package_bundles(root, json.loads(raw["bundle-index.json"]))
    if selected_bundles != bundle_index:
        raise ValueError("producer bundle paths differ from the selected bundle index")
    if any(not Path(bundle).is_file() or Path(bundle).stat().st_nlink != 1
           for bundle in selected_bundles.values()):
        raise ValueError("regeneration requires independent regular source bundle files")
    return record


def validate_development_producer_outputs(certificate: dict, manifest: dict, reference: dict,
                                          *, source_bundle_binding: str | None = None) -> None:
    """Legacy evidence remains readable; bound evidence must form an exact pair."""
    if "developmentProducerRunID" not in certificate:
        if "developmentProducerBinding" in manifest or "developmentProducerBinding" in reference:
            raise ValueError("producer-bound outputs require their own pre-output certificate")
        return
    binding = manifest.get("developmentProducerBinding")
    if not isinstance(binding, dict):
        raise ValueError("regenerated schedule lacks development producer binding")
    expected = development_producer_binding(
        certificate, source_bundle_binding if source_bundle_binding is not None
        else binding.get("sourceBundleBindingSHA256"),
    )
    if binding != expected or reference.get("developmentProducerBinding") != expected:
        raise ValueError("schedule and reference do not share the frozen development producer identity")


def validate_certificate(value: dict, *, phase: str, parent: dict | None = None) -> None:
    if value.get("schemaVersion") != SCHEMA or value.get("evidenceRoute") != "probabilityAudit" or value.get("phase") != phase or phase not in PHASES:
        raise ValueError("unsupported audit certificate/phase")
    if value.get("role") not in ROLES or value.get("purpose") not in {"developmentLimitedAudit", "confirmatoryReleaseEvaluation"}:
        raise ValueError("unsupported audit certificate purpose/role")
    if value["purpose"] == "developmentLimitedAudit" and value["role"] != "development":
        raise ValueError("development certificate cannot authorize holdout")
    for field in ("frameSHA256", "auditDesignSHA256", "referenceConfigurationSHA256", "harnessSHA256", "rulesSHA256", "reservationInventorySHA256"):
        require_hash(value.get(field), field)
    certificate_hash = value.get("certificateSHA256")
    if certificate_hash is not None:
        require_hash(certificate_hash, "certificateSHA256")
        if digest({k: v for k, v in value.items() if k != "certificateSHA256"}) != certificate_hash:
            raise ValueError("audit certificate modified after identity was assigned")
    if phase == "preOutput":
        if parent is not None:
            raise ValueError("pre-output certificate cannot have a parent")
        actions = value.get("actionAuthorization")
        if value.get("status") != "frozen" or not isinstance(actions, list) or not actions:
            raise ValueError("pre-output actions must be explicitly frozen and authorized")
        if len(set(actions)) != len(actions) or not set(actions) <= AUDIT_ACTIONS:
            raise ValueError("pre-output certificate has invalid/duplicate action authorization")
        if "developmentProducerRunID" in value or "developmentSourceBundleBindingSHA256" in value:
            require_hash(value.get("developmentProducerRunID"), "developmentProducerRunID")
            require_hash(value.get("developmentSourceBundleBindingSHA256"), "developmentSourceBundleBindingSHA256")
            require_hash(certificate_hash, "certificateSHA256")
            if value["purpose"] != "developmentLimitedAudit" or set(actions) != AUDIT_ACTIONS:
                raise ValueError("development regeneration requires all four development audit actions")
        if value["purpose"] == "confirmatoryReleaseEvaluation":
            if value.get("role") != "confirmatory" \
                    or value.get("legacyReleasePrerequisitesVerified") is not True:
                raise ValueError("confirmation requires every original release prerequisite")
            bindings = value.get("releasePrerequisiteBindings")
            required_bindings = {
                "corpusManifestSHA256",
                "holdoutManifestSHA256",
                "endpointRegistrySHA256",
                "samplingAmendmentSHA256",
                "executionPrerequisitesSHA256",
                "analysisCodeSHA256",
                "releaseAggregatorCodeSHA256",
                "scenarioSuiteRegistrySHA256",
            }
            if not isinstance(bindings, dict) or not required_bindings <= set(bindings):
                raise ValueError("confirmation is missing frozen release-prerequisite bindings")
            for name, bound_hash in bindings.items():
                if name.endswith("SHA256"):
                    require_hash(bound_hash, f"releasePrerequisiteBindings.{name}")
        elif value.get("releasePrerequisiteBindings") is not None:
            raise ValueError("development certificate cannot claim confirmatory prerequisite bindings")
    else:
        if not parent:
            raise ValueError("label seal requires pre-output certificate")
        validate_certificate(parent, phase="preOutput")
        if value.get("status") != "sealed":
            raise ValueError("label/output certificate must be sealed")
        if value.get("preOutputSHA256") != certificate_identity(parent):
            raise ValueError("label seal parent mismatch")
        for field in ("frameSHA256", "auditDesignSHA256", "referenceConfigurationSHA256", "harnessSHA256", "rulesSHA256", "reservationInventorySHA256", "role", "purpose"):
            if value.get(field) != parent.get(field):
                raise ValueError(f"label seal changed frozen {field}")
        if value.get("releaseBoundary") != parent.get("releaseBoundary"):
            raise ValueError("label seal changed frozen releaseBoundary")
        guided_fields = {"developmentTerminalSnapshotSHA256", "developmentAdmissionSHA256",
                         "developmentProducerBinding"}
        if "developmentProducerRunID" in parent:
            for field in ("developmentTerminalSnapshotSHA256", "developmentAdmissionSHA256"):
                require_hash(value.get(field), field)
            if value.get("developmentProducerBinding") != development_producer_binding(
                parent, parent["developmentSourceBundleBindingSHA256"],
            ) or parent.get("releaseBoundary") != "development evidence only; holdout and overall release pass are unauthorized":
                raise ValueError("guided development seal changed the producer or release boundary")
        elif guided_fields & set(value):
            raise ValueError("guided development seal requires a producer-bound pre-output certificate")
        for field in ("scheduledRunManifestSHA256", "humanLabelLogSHA256", "referenceOutputSHA256", "archiveManifestSHA256"):
            require_hash(value.get(field), field)
        reliability = value.get("humanReliability")
        if not isinstance(reliability, dict) or reliability.get("status") not in {
            "unverified", "incomplete", "unresolvedDisagreements", "measured"
        }:
            raise ValueError("label/output certificate is missing a valid human-reliability disposition")
        missing_first = value.get("missingFirstReviewItemIDs")
        if not isinstance(missing_first, list) \
                or any(not isinstance(item_id, str) or not item_id for item_id in missing_first):
            raise ValueError("label/output certificate has invalid missing-first-review identities")


def validate_run_dispositions(value: dict, source_documents: list[dict]) -> None:
    if value.get("schemaVersion") != SCHEMA or value.get("evidenceRoute") != "probabilityAudit":
        raise ValueError("unsupported run-disposition record")
    manifest_hash = value.get("scheduledRunManifestSHA256")
    if manifest_hash is not None:
        require_hash(manifest_hash, "scheduledRunManifestSHA256")
        if digest({k: v for k, v in value.items() if k != "scheduledRunManifestSHA256"}) != manifest_hash:
            raise ValueError("scheduled-run manifest modified after identity was assigned")
    expected = {(d["documentID"], mode) for d in source_documents for mode in MODES}
    actual = [(d.get("documentID"), d.get("mode")) for d in value.get("runs", [])]
    if len(actual) != len(expected) or set(actual) != expected:
        raise ValueError("every scheduled document/mode needs exactly one disposition")
    for row in value["runs"]:
        if row.get("status") not in DISPOSITIONS:
            raise ValueError("invalid scheduled output disposition")
        require_hash(row.get("sourceSHA256"), "run sourceSHA256")
        matching = next(d for d in source_documents if d["documentID"] == row["documentID"])
        if row["sourceSHA256"] != matching["sourceSHA256"]:
            raise ValueError("run source differs from frame")
        if "developmentProducerBinding" in value and (
            (matching["disposition"] != "eligible" and row["status"] != matching["disposition"])
            or (matching["disposition"] == "eligible" and row["status"] == "extractionFailure")
        ):
            raise ValueError("bound run disposition differs from source frame disposition")
        if row["status"] == "noEligibleTokens" and matching["disposition"] != "noEligibleTokens":
            raise ValueError("only an empty source frame document can have no eligible tokens")
        if row["status"] in {"validOutput", "undetermined"}:
            require_hash(row.get("outputSHA256"), "outputSHA256")
            if row["status"] == "undetermined" and not row.get("reason"):
                raise ValueError("undetermined run requires a reason")
        elif not row.get("reason"):
            raise ValueError("failed run requires a reason")
