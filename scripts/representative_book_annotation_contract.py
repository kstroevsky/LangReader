#!/usr/bin/env python3
from __future__ import annotations

import hashlib
import json

from representative_book_lexical_identity import canonical_lemma


VALID_POS = {
    "noun",
    "verb",
    "adjective",
    "adverb",
    "pronoun",
    "determiner",
    "preposition",
    "conjunction",
    "interjection",
    "particle",
    "other",
}


def _nonempty(value: object) -> str | None:
    if not isinstance(value, str):
        return None
    trimmed = value.strip()
    return trimmed or None


def _pass_digest(value: dict) -> str:
    payload = json.dumps(
        value,
        sort_keys=True,
        ensure_ascii=False,
        separators=(",", ":"),
    ).encode("utf-8")
    return hashlib.sha256(payload).hexdigest()


def _validated_label(value: dict, label: str) -> dict:
    annotator = _nonempty(value.get("annotatorID"))
    timestamp = _nonempty(value.get("submittedAtUTC"))
    status = _nonempty(value.get("reviewStatus"))
    if annotator is None:
        raise ValueError(f"{label}: annotatorID is required")
    if timestamp is None:
        raise ValueError(f"{label}: submittedAtUTC is required")
    if status not in {"approved", "rejected"}:
        raise ValueError(f"{label}: reviewStatus must be approved or rejected")

    lemma = _nonempty(value.get("goldLemma"))
    part = _nonempty(value.get("goldPartOfSpeech"))
    rejection_reason = _nonempty(value.get("rejectionReason"))
    if status == "approved":
        if lemma is None:
            raise ValueError(f"{label}: approved annotation requires goldLemma")
        if part not in VALID_POS:
            raise ValueError(f"{label}: approved annotation has invalid goldPartOfSpeech")
    elif rejection_reason is None:
        raise ValueError(f"{label}: rejected annotation requires rejectionReason")

    return {
        "annotatorID": annotator,
        "submittedAtUTC": timestamp,
        "reviewStatus": status,
        "goldLemma": lemma,
        "goldPartOfSpeech": part,
        "rejectionReason": rejection_reason,
        "digestSHA256": _pass_digest(value),
    }


def _same_label(lhs: dict, rhs: dict) -> bool:
    if lhs["reviewStatus"] != rhs["reviewStatus"]:
        return False
    if lhs["reviewStatus"] == "rejected":
        return True
    return (
        canonical_lemma(lhs["goldLemma"]) == canonical_lemma(rhs["goldLemma"])
        and lhs["goldPartOfSpeech"] == rhs["goldPartOfSpeech"]
    )


def _validated_adjudication(value: object) -> dict:
    if not isinstance(value, dict):
        raise ValueError("disagreeing annotation passes require adjudication")
    adjudicator = _nonempty(value.get("adjudicatorID"))
    timestamp = _nonempty(value.get("adjudicatedAtUTC"))
    reason = _nonempty(value.get("reason"))
    status = _nonempty(value.get("reviewStatus"))
    if adjudicator is None:
        raise ValueError("adjudication requires adjudicatorID")
    if timestamp is None:
        raise ValueError("adjudication requires adjudicatedAtUTC")
    if reason is None:
        raise ValueError("adjudication requires a reason")
    if status not in {"approved", "rejected"}:
        raise ValueError("adjudication reviewStatus must be approved or rejected")
    lemma = _nonempty(value.get("goldLemma"))
    part = _nonempty(value.get("goldPartOfSpeech"))
    if status == "approved":
        if lemma is None:
            raise ValueError("approved adjudication requires goldLemma")
        if part not in VALID_POS:
            raise ValueError("approved adjudication has invalid goldPartOfSpeech")
    return {
        "adjudicatorID": adjudicator,
        "adjudicatedAtUTC": timestamp,
        "reason": reason,
        "reviewStatus": status,
        "goldLemma": lemma,
        "goldPartOfSpeech": part,
    }


def resolve_occurrence_annotation(
    occurrence: dict,
    *,
    require_double_annotation: bool,
) -> dict:
    passes = occurrence.get("annotationPasses")
    if not isinstance(passes, list):
        passes = []

    if not passes:
        if require_double_annotation:
            raise ValueError("confirmatory occurrence has no independent annotation passes")
        status = _nonempty(occurrence.get("reviewStatus")) or "unreviewed"
        if status == "approved":
            lemma = _nonempty(occurrence.get("goldLemma"))
            part = _nonempty(occurrence.get("goldPartOfSpeech"))
            if lemma is None or part not in VALID_POS:
                raise ValueError("legacy approved occurrence has invalid gold label")
            return {
                "reviewStatus": "approved",
                "goldLemma": lemma,
                "goldPartOfSpeech": part,
                "rejectionReason": None,
                "annotationPassCount": 0,
                "annotationPassSHA256": [],
                "agreement": "legacySingleAnnotation",
                "adjudicated": False,
            }
        if status == "rejected":
            return {
                "reviewStatus": "rejected",
                "goldLemma": None,
                "goldPartOfSpeech": None,
                "rejectionReason": _nonempty(occurrence.get("rejectionReason")),
                "annotationPassCount": 0,
                "annotationPassSHA256": [],
                "agreement": "legacySingleAnnotation",
                "adjudicated": False,
            }
        if status == "unreviewed":
            return {
                "reviewStatus": "unreviewed",
                "goldLemma": None,
                "goldPartOfSpeech": None,
                "rejectionReason": None,
                "annotationPassCount": 0,
                "annotationPassSHA256": [],
                "agreement": "notAnnotated",
                "adjudicated": False,
            }
        raise ValueError(f"unsupported legacy reviewStatus {status!r}")

    if len(passes) != 2 and not require_double_annotation:
        return {
            "reviewStatus": "unreviewed",
            "goldLemma": None,
            "goldPartOfSpeech": None,
            "rejectionReason": None,
            "annotationPassCount": len(passes),
            "annotationPassSHA256": [
                _pass_digest(value) for value in passes if isinstance(value, dict)
            ],
            "agreement": "annotationInProgress",
            "adjudicated": False,
        }
    if len(passes) != 2:
        raise ValueError("annotationPasses must contain exactly two independent passes")
    validated = [
        _validated_label(value, f"annotation pass {index + 1}")
        for index, value in enumerate(passes)
        if isinstance(value, dict)
    ]
    if len(validated) != 2:
        raise ValueError("annotationPasses entries must be objects")
    if validated[0]["annotatorID"] == validated[1]["annotatorID"]:
        raise ValueError("independent annotation passes must use distinct annotatorID values")

    if _same_label(validated[0], validated[1]):
        final = validated[0]
        agreement = "completeAgreement"
        adjudicated = False
        supplied_adjudication = occurrence.get("adjudication")
        if supplied_adjudication not in (None, {}):
            adjudication = _validated_adjudication(supplied_adjudication)
            if (
                adjudication["reviewStatus"] != final["reviewStatus"]
                or (
                    final["reviewStatus"] == "approved"
                    and (
                        canonical_lemma(adjudication["goldLemma"])
                        != canonical_lemma(final["goldLemma"])
                        or adjudication["goldPartOfSpeech"] != final["goldPartOfSpeech"]
                    )
                )
            ):
                raise ValueError("adjudication may not override agreeing independent passes")
    else:
        final = _validated_adjudication(occurrence.get("adjudication"))
        agreement = "disagreementAdjudicated"
        adjudicated = True

    legacy_status = _nonempty(occurrence.get("reviewStatus"))
    if require_double_annotation and legacy_status != final["reviewStatus"]:
        raise ValueError(
            "final reviewStatus must materialize the resolved double annotation before freeze"
        )
    if legacy_status not in (None, "unreviewed", final["reviewStatus"]):
        raise ValueError("legacy reviewStatus conflicts with resolved double annotation")
    if final["reviewStatus"] == "approved":
        legacy_lemma = _nonempty(occurrence.get("goldLemma"))
        legacy_part = _nonempty(occurrence.get("goldPartOfSpeech"))
        if require_double_annotation and (
            legacy_lemma is None or legacy_part is None
        ):
            raise ValueError(
                "final goldLemma/goldPartOfSpeech must materialize the resolved double annotation before freeze"
            )
        if legacy_lemma is not None and canonical_lemma(legacy_lemma) != canonical_lemma(final["goldLemma"]):
            raise ValueError("legacy goldLemma conflicts with resolved double annotation")
        if legacy_part is not None and legacy_part != final["goldPartOfSpeech"]:
            raise ValueError("legacy goldPartOfSpeech conflicts with resolved double annotation")

    return {
        "reviewStatus": final["reviewStatus"],
        "goldLemma": final.get("goldLemma"),
        "goldPartOfSpeech": final.get("goldPartOfSpeech"),
        "rejectionReason": final.get("rejectionReason"),
        "annotationPassCount": 2,
        "annotationPassSHA256": [row["digestSHA256"] for row in validated],
        "agreement": agreement,
        "adjudicated": adjudicated,
    }
