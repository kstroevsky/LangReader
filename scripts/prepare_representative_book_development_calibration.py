#!/usr/bin/env python3
"""Prepare source-bound development diagnostics from independently supplied references.

Preparation is machine-only. Reference approval, reviewer authorization, and
qualification are separate human decisions and are never inferred here.
"""
from __future__ import annotations

from pathlib import Path

from build_representative_book_development_audit_inventory import private_file
from build_representative_book_probability_audit import make_design, validate_design
from representative_book_annotation_contract import VALID_POS
from representative_book_probability_audit_contract import digest, require_hash, sha


def prepare_package(frame: dict, original: dict, reference: dict, root: Path,
                    reference_file_sha256: str) -> tuple[dict, dict]:
    """Return an immutable calibration design and a key-free preparation receipt."""
    validate_design(frame, original)
    if frame["role"] != "development" or frame["panel"] != "ordinaryOccurrence" \
            or original["role"] != "development" \
            or original["reviewBudget"]["status"] != "calibrationRequired" \
            or original["diagnosticIDs"]:
        raise ValueError("calibration preparation requires the original unmodified development draw")
    if not isinstance(reference, dict) or reference.get("schemaVersion") != 1 \
            or reference.get("artifactKind") != "independentDiagnosticReference" \
            or reference.get("role") != "development" \
            or reference.get("sourceMethod") != "independentHumanAnnotation" \
            or reference.get("frameSHA256") != frame["frameSHA256"]:
        raise ValueError("independent diagnostic reference must match the frozen development frame")
    rubric = reference.get("rubric")
    if not isinstance(rubric, dict) or set(rubric) != {"en", "de"} \
            or any(not isinstance(rubric[language], str) or len(rubric[language].strip()) < 30
                   for language in ("en", "de")):
        raise ValueError("calibration requires a documented decision procedure for both languages")
    rows = reference.get("items")
    if not isinstance(rows, list) or not rows:
        raise ValueError("independent diagnostic reference has no items")
    eligible = {
        item["itemID"]: doc["language"]
        for doc in frame["documents"] if doc["disposition"] == "eligible"
        for item in doc["occurrences"]
    }
    candidates = {"en": [], "de": []}
    seen = set()
    used_for_probability = set(original["reviewOrder"])
    for row in rows:
        if not isinstance(row, dict):
            raise ValueError("malformed independent diagnostic entry")
        item_id = row.get("itemID")
        language = row.get("language")
        if not isinstance(item_id, str) or item_id in seen \
                or eligible.get(item_id) != language:
            raise ValueError("diagnostic item is duplicated or outside its frozen language frame")
        seen.add(item_id)
        if not isinstance(row.get("lemma"), str) or not row["lemma"].strip() \
                or row.get("pos") not in VALID_POS:
            raise ValueError("independent diagnostic key lacks a valid lemma and coarse POS")
        assessor, verifier = row.get("assessorID"), row.get("verifierID")
        if not isinstance(assessor, str) or not assessor.strip() \
                or not isinstance(verifier, str) or not verifier.strip() or assessor == verifier:
            raise ValueError("diagnostic reference requires distinct named assessor and verifier")
        evidence = row.get("verificationEvidencePath")
        if not isinstance(evidence, str) or not evidence:
            raise ValueError("independent diagnostic verification evidence is missing")
        verified_file = private_file(root, Path(evidence), "independent reference verification")
        if sha(verified_file) != require_hash(row.get("verificationEvidenceSHA256"),
                                             "independent reference verification SHA256"):
            raise ValueError("independent reference verification evidence changed")
        if item_id not in used_for_probability:
            candidates[language].append(item_id)

    # Tutorial and two scored calibration examples per language, outside the
    # probability roster to prevent answer-key exposure from tainting the audit.
    chosen = {}
    for language in ("en", "de"):
        ids = sorted(candidates[language], key=lambda item_id: (
            digest(["developmentDiagnosticSelectionV1", original["seed"], language, item_id]), item_id
        ))
        if len(ids) < 3:
            raise ValueError("independent off-roster reference coverage is insufficient for both languages")
        chosen[language] = {"tutorial": ids[0], "calibration": ids[1:3]}

    ids = [chosen[lang]["tutorial"] for lang in ("en", "de")]
    ids.extend(item_id for lang in ("en", "de") for item_id in chosen[lang]["calibration"])
    prepared = make_design(
        frame, seed=original["seed"], quotas=original["quotas"],
        diagnostic_ids=ids, time_limit_person_seconds=original["timeLimitPersonSeconds"],
        forecast_seconds_per_judgment=None, adjudication_reserve_seconds=None,
        lambdas=original["registeredLambdas"],
    )
    validate_design(frame, prepared)
    for field in original:
        if field not in {"diagnosticIDs", "auditDesignSHA256"} and prepared[field] != original[field]:
            raise ValueError("calibration preparation changed the original probability design")
    receipt = {
        "schemaVersion": 1, "artifactKind": "developmentCalibrationPreparation",
        "role": "development", "frameSHA256": frame["frameSHA256"],
        "originalAuditDesignSHA256": original["auditDesignSHA256"],
        "calibrationAuditDesignSHA256": prepared["auditDesignSHA256"],
        "independentReferenceFileSHA256": require_hash(
            reference_file_sha256, "independent reference file SHA256"),
        "rubricSHA256": digest(rubric),
        "diagnostics": chosen,
        "authorization": "pendingIndependentOperatorApproval",
    }
    receipt["preparationSHA256"] = digest(receipt)
    return prepared, receipt
