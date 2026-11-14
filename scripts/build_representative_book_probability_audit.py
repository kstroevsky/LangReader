#!/usr/bin/env python3
"""Reproducible with-replacement equal-work probability selection (private outputs)."""
from __future__ import annotations

import argparse
import json
import math
import random
from collections import Counter, defaultdict
from fractions import Fraction
from pathlib import Path

from representative_book_probability_audit_contract import SCHEMA, digest, frame_from_templates, validate_frame


def rational(value: Fraction) -> str:
    return f"{value.numerator}/{value.denominator}"


def make_design(
    frame: dict,
    *,
    seed: str,
    quotas: dict[str, int],
    diagnostic_ids: list[str] | None = None,
    time_limit_person_seconds: int | None = None,
    forecast_seconds_per_judgment: float | None = None,
    adjudication_reserve_seconds: int | None = None,
    lambdas: dict[str, dict[str, int]] | None = None,
) -> dict:
    validate_frame(frame)
    role = frame["role"]
    max_slots = 100 if role == "development" else 200
    max_diagnostics = 50 if role == "development" else 0
    if sum(quotas.values()) > max_slots or set(quotas) != {"en", "de"} or min(quotas.values()) < 0:
        raise ValueError("campaign slot ceiling or language policy violated")
    diagnostics = diagnostic_ids or []
    if len(diagnostics) > max_diagnostics or len(set(diagnostics)) != len(diagnostics):
        raise ValueError("diagnostic budget or uniqueness violated")
    if role == "development":
        if time_limit_person_seconds not in (None, 5400):
            raise ValueError("development person-time ceiling is fixed at 5400 seconds")
        time_limit_person_seconds = 5400
    elif not isinstance(time_limit_person_seconds, int) or time_limit_person_seconds <= 0:
        raise ValueError("confirmatory audit requires a frozen positive person-time ceiling")
    if forecast_seconds_per_judgment is not None and forecast_seconds_per_judgment <= 0:
        raise ValueError("review-time forecast must be positive")
    if adjudication_reserve_seconds is not None and adjudication_reserve_seconds < 0:
        raise ValueError("adjudication reserve cannot be negative")
    registered_lambdas = lambdas or {
        "A-requested->B-requested": {"en": 0, "de": 0},
        "B-requested->C-automatic": {"en": 0, "de": 0},
    }
    expected_contrasts = {"A-requested->B-requested", "B-requested->C-automatic"}
    if set(registered_lambdas) != expected_contrasts:
        raise ValueError("audit lambda registry must cover the frozen primary contrast family exactly")
    for contrast, by_language in registered_lambdas.items():
        if set(by_language) != {"en", "de"} or any(value not in (0, 1) for value in by_language.values()):
            raise ValueError(f"{contrast}: reference weights must be frozen binary EN/DE values")
    languages = defaultdict(lambda: defaultdict(list))
    items = {}
    for doc in frame["documents"]:
        if doc["disposition"] == "eligible":
            languages[doc["language"]][doc["workFamilyID"]].append(doc)
            for item in doc["occurrences"]:
                items[item["itemID"]] = (doc, item)
    if any(item not in items for item in diagnostics):
        raise ValueError("diagnostic item outside frame")
    all_works = {d["workFamilyID"] for d in frame["documents"] if d["disposition"] == "eligible"}
    all_docs_by_work = Counter(d["workFamilyID"] for d in frame["documents"] if d["disposition"] == "eligible")
    if not all_works:
        raise ValueError("audit has no eligible frame")
    population, draws = [], []
    rng = random.Random(f"equal-work-with-replacement-v1|{seed}")
    for lang in sorted(quotas):
        grouped = languages.get(lang, {})
        if quotas[lang] and not grouped:
            raise ValueError(f"empty language stratum: {lang}")
        if grouped and not quotas[lang]:
            raise ValueError(f"positive-mass language stratum requires draws: {lang}")
        works = sorted(grouped)
        for work in works:
            for doc in sorted(grouped[work], key=lambda d: d["documentID"]):
                for occ in doc["occurrences"]:
                    q = Fraction(1, len(works) * len(grouped[work]) * doc["occurrenceCount"])
                    w = Fraction(1, len(all_works) * all_docs_by_work[work] * doc["occurrenceCount"])
                    population.append({"itemID": occ["itemID"], "documentID": doc["documentID"], "workFamilyID": work,
                                       "language": lang, "q": rational(q), "w": rational(w),
                                       "kappa": rational(w / q),
                                       "inclusionProbability": str(float(1-(1-float(q))**quotas[lang]))})
        for slot in range(quotas[lang]):
            work = rng.choice(works)
            doc = rng.choice(sorted(grouped[work], key=lambda d: d["documentID"]))
            occ = rng.choice(doc["occurrences"])
            draws.append({"drawID": f"{lang}:{slot}", "slot": slot, "language": lang, "itemID": occ["itemID"]})
    by_id = {row["itemID"]: row for row in population}
    for lang in quotas:
        if population:
            q_total = sum((Fraction(row["q"]) for row in population if row["language"] == lang), Fraction())
            if languages.get(lang) and q_total != 1:
                raise ValueError("language sampling probabilities do not sum to one")
    if sum(Fraction(p["w"]) for p in population) != 1:
        raise ValueError("pooled equal-work weights do not sum to one")
    multiplicities = Counter(draw["itemID"] for draw in draws)
    review_ids = list(dict.fromkeys(draw["itemID"] for draw in draws))
    rng.shuffle(review_ids)
    simultaneous_family = []
    for contrast in sorted(registered_lambdas):
        for lang in ("en", "de"):
            residual_values = (
                (-1, 0, 1)
                if registered_lambdas[contrast][lang] == 0
                else (-2, -1, 0, 1, 2)
            )
            coefficients = sorted(
                {row["kappa"] for row in population if row["language"] == lang},
                key=Fraction,
            )
            for coefficient in coefficients:
                for residual in residual_values:
                    simultaneous_family.append({
                        "contrast": contrast,
                        "language": lang,
                        "kappa": coefficient,
                        "residual": residual,
                    })
    if not simultaneous_family:
        raise ValueError("audit has no inferential coefficient/residual family")
    budget_frozen = (
        forecast_seconds_per_judgment is not None
        and adjudication_reserve_seconds is not None
    )
    result = {"schemaVersion": SCHEMA, "artifactKind": "auditDesign", "evidenceRoute": "probabilityAudit",
              "frameSHA256": frame["frameSHA256"], "role": role, "panel": frame["panel"],
              "selectionAlgorithm": "independent-uniform-work-document-occurrence-v1",
              "jointInclusionPolicy": "1-(1-q_i)^n-(1-q_j)^n+(1-q_i-q_j)^n",
              "seed": seed, "quotas": quotas, "population": population, "draws": draws,
              "reviewOrder": review_ids, "multiplicities": dict(sorted(multiplicities.items())),
              "diagnosticIDs": diagnostics, "secondReview": {"fraction": "1/5", "rounding": "ceil", "seed": digest(["secondReview", seed])},
              "timeLimitPersonSeconds": time_limit_person_seconds,
              "sessionLimitSeconds": 600, "identityPolicy": frame["identityPolicy"],
              "uncertaintyPolicy": "bonferroni-joint-coefficient-residual-cp-v1",
              "inferenceFamily": ["A-requested->B-requested", "B-requested->C-automatic"],
              "simultaneousFamily": simultaneous_family,
              "familywiseAlpha": 0.05,
              "cellAlpha": 0.05 / len(simultaneous_family),
              "lambdaPolicy": "predeclared-binary-only",
              "registeredLambdas": registered_lambdas,
              "reviewBudget": {
                  "status": "frozen" if budget_frozen else "calibrationRequired",
                  "forecastSecondsPerJudgment": forecast_seconds_per_judgment,
                  "adjudicationReserveSeconds": adjudication_reserve_seconds,
                  "firstPassStopRule": "reserve-ceil-20pct-second-review-plus-adjudication-v1",
                  "correctnessIndependent": True,
              }}
    result["auditDesignSHA256"] = digest(result)
    return result


def validate_design(frame: dict, design: dict) -> None:
    validate_frame(frame)
    if design.get("schemaVersion") != SCHEMA or design.get("evidenceRoute") != "probabilityAudit":
        raise ValueError("unsupported audit design")
    if design.get("frameSHA256") != frame["frameSHA256"]:
        raise ValueError("design belongs to another frame")
    if digest({k:v for k,v in design.items() if k != "auditDesignSHA256"}) != design.get("auditDesignSHA256"):
        raise ValueError("audit design was modified")
    rebuilt = make_design(
        frame,
        seed=design["seed"],
        quotas=design["quotas"],
        diagnostic_ids=design["diagnosticIDs"],
        time_limit_person_seconds=design["timeLimitPersonSeconds"],
        forecast_seconds_per_judgment=design["reviewBudget"]["forecastSecondsPerJudgment"],
        adjudication_reserve_seconds=design["reviewBudget"]["adjudicationReserveSeconds"],
        lambdas=design["registeredLambdas"],
    )
    if rebuilt != design:
        raise ValueError("audit design is not reproducible")


def select_second_review(design: dict, submitted_first_ids: list[str]) -> list[str]:
    roster = sorted(set(submitted_first_ids))
    if len(roster) != len(submitted_first_ids) or not set(roster) <= set(design["reviewOrder"]):
        raise ValueError("invalid first-pass submission roster")
    rng = random.Random(design["secondReview"]["seed"])
    return sorted(rng.sample(roster, math.ceil(len(roster) / 5)))


def first_pass_roster_seal(design: dict, submitted_first_ids: list[str]) -> dict:
    roster = sorted(set(submitted_first_ids))
    if len(roster) != len(submitted_first_ids) or not set(roster) <= set(design["reviewOrder"]):
        raise ValueError("invalid first-pass submission roster")
    second = select_second_review(design, roster)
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


def main() -> None:
    p = argparse.ArgumentParser()
    p.add_argument("--frame", type=Path)
    p.add_argument("--corpus", type=Path)
    p.add_argument("--annotation-index", type=Path, help="private JSON mapping documentID to annotation template path")
    p.add_argument("--role", choices=["development", "confirmatory"])
    p.add_argument("--panel", choices=["ordinaryOccurrence", "representative", "challenge"], default="ordinaryOccurrence")
    p.add_argument("--seed", required=True)
    p.add_argument("--en", type=int, default=None)
    p.add_argument("--de", type=int, default=None)
    p.add_argument("--time-limit-person-seconds", type=int)
    p.add_argument("--forecast-seconds-per-judgment", type=float)
    p.add_argument("--adjudication-reserve-seconds", type=int)
    p.add_argument("--lambdas", type=Path, help="optional frozen binary lambda registry JSON")
    p.add_argument("--output", type=Path, required=True)
    p.add_argument("--frame-output", type=Path)
    args = p.parse_args()
    if args.frame:
        frame = json.loads(args.frame.read_text())
    elif args.corpus and args.annotation_index and args.role:
        corpus = json.loads(args.corpus.read_text())
        index = json.loads(args.annotation_index.read_text())
        frames = {k: json.loads(Path(v).read_text()) for k,v in index.items()}
        frame = frame_from_templates(corpus, frames, role=args.role, panel=args.panel)
        if args.frame_output:
            args.frame_output.write_text(json.dumps(frame, indent=2, ensure_ascii=False) + "\n")
    else:
        p.error("supply --frame or --corpus --annotation-index --role")
    default = 50 if frame["role"] == "development" else 100
    result = make_design(
        frame,
        seed=args.seed,
        quotas={"en": args.en if args.en is not None else default,
                "de": args.de if args.de is not None else default},
        time_limit_person_seconds=args.time_limit_person_seconds,
        forecast_seconds_per_judgment=args.forecast_seconds_per_judgment,
        adjudication_reserve_seconds=args.adjudication_reserve_seconds,
        lambdas=json.loads(args.lambdas.read_text()) if args.lambdas else None,
    )
    args.output.write_text(json.dumps(result, indent=2, ensure_ascii=False) + "\n")
    print("audit design written to private path; keep frame and design out of Git")


if __name__ == "__main__":
    main()
