#!/usr/bin/env python3
"""Development-only Monte Carlo precision sensitivity on a frozen audit frame.

Synthetic fixed-frame outcomes and proxy values never become reviewer labels.
Each trial independently redraws the registered language quotas with replacement.
"""
from __future__ import annotations

import argparse
import hashlib
import itertools
import json
import math
import random
from collections import defaultdict
from fractions import Fraction
from pathlib import Path

from analyze_representative_book_probability_audit import cp_bounds, joint_region
from build_representative_book_probability_audit import make_design, validate_design


SCENARIOS = (
    "noErrors", "effectiveProxy", "ineffectiveProxy",
    "sparseUnknown", "difficultyDependentUnknown", "allUnknown",
)


def _unit_hash(seed: str, item_id: str, purpose: str) -> float:
    raw = hashlib.sha256(
        f"synthetic-probability-outcomes-v2|{seed}|{item_id}|{purpose}".encode()
    ).digest()
    return int.from_bytes(raw[:8], "big") / 2**64


def _synthetic_outcome(seed: str, contrast: str, item_id: str, scenario: str) -> tuple[int, int, bool]:
    if scenario == "noErrors":
        return 0, 0, False
    difficulty = _unit_hash(seed, item_id, "difficulty")
    # Derive both paired contrasts from the same binary A/B/C labels. This
    # preserves the shared B endpoint and permits same-item A->C telescoping.
    if difficulty < .65:
        a = b = c = 0
    else:
        patterns = ((0, 1, 1), (1, 0, 0), (0, 0, 1),
                    (1, 1, 0), (0, 1, 0), (1, 0, 1))
        a, b, c = patterns[int(_unit_hash(seed, item_id, "pattern") * len(patterns))]
    truth = {
        "A-requested->B-requested": b - a,
        "B-requested->C-automatic": c - b,
    }[contrast]
    proxy = -truth if scenario == "ineffectiveProxy" else truth
    unknown = (
        scenario == "allUnknown"
        or (scenario == "sparseUnknown" and _unit_hash(seed, item_id, "missing") < .1)
        or (scenario == "difficultyDependentUnknown" and difficulty >= .65)
    )
    return truth, proxy, unknown


def _compressed_population(
    population: list[dict], draws: list[dict],
    *, by_id: dict | None = None, class_totals: dict | None = None,
) -> list[dict]:
    """Preserve every observed q/kappa and the exact unsampled class masses.

    joint_region only consumes individual rows for drawn IDs and exact q mass
    per kappa class. Coalescing unsampled rows preserves both projections.
    """
    rows = by_id if by_id is not None else {row["itemID"]: row for row in population}
    if class_totals is None:
        totals = defaultdict(Fraction)
        for row in population:
            totals[Fraction(row["kappa"])] += Fraction(row["q"])
    else:
        totals = class_totals.copy()
    selected = [rows[item_id] for item_id in dict.fromkeys(draw["itemID"] for draw in draws)]
    for row in selected:
        totals[Fraction(row["kappa"])] -= Fraction(row["q"])
    result = selected.copy()
    for index, (coefficient, remainder) in enumerate(sorted(totals.items())):
        if remainder < 0:
            raise ValueError("draw selection exceeds sampling mass")
        if remainder:
            result.append({
                "itemID": f"__synthetic_unsampled_{index}",
                "q": str(remainder), "w": str(remainder * coefficient),
                "kappa": str(coefficient),
            })
    return result


def _sample_draws(
    population: list[dict], quota: int, rng: random.Random, cumulative_weights: list[float],
) -> list[dict]:
    selected = rng.choices(population, cum_weights=cumulative_weights, k=quota)
    return [{"itemID": row["itemID"]} for row in selected]


def _summary(values: list[float], hits: int) -> dict:
    n = len(values)
    mean = math.fsum(values) / n
    variance = math.fsum((value - mean) ** 2 for value in values) / (n - 1) if n > 1 else 0.0
    return {
        "meanWidth": mean,
        "meanWidthMonteCarloSE": math.sqrt(variance / n),
        "coverageTrials": hits,
        "empiricalCoverage": hits / n,
        "coverageMonteCarloSE": math.sqrt((hits / n) * (1 - hits / n) / n),
        "coverageExactBinomial95": list(cp_bounds(hits, n, .05)),
    }


def simulate(frame: dict, design: dict, *, seed: str, trials: int) -> dict:
    if not isinstance(seed, str) or not seed or not isinstance(trials, int) or not 1 <= trials <= 10000:
        raise ValueError("simulation requires a nonempty seed and 1–10000 trials")
    validate_design(frame, design)
    if design["role"] != "development" or any(
        lam != 0 for languages in design["registeredLambdas"].values() for lam in languages.values()
    ):
        raise ValueError("simulation requires a frozen development lambda-zero design")
    alternate = make_design(
        frame,
        seed=design["seed"], quotas=design["quotas"],
        diagnostic_ids=design["diagnosticIDs"],
        time_limit_person_seconds=design["timeLimitPersonSeconds"],
        forecast_seconds_per_judgment=design["reviewBudget"]["forecastSecondsPerJudgment"],
        adjudication_reserve_seconds=design["reviewBudget"]["adjudicationReserveSeconds"],
        lambdas={contrast: {"en": 1, "de": 1} for contrast in design["inferenceFamily"]},
    )
    if any(alternate[field] != design[field] for field in ("population", "draws", "reviewOrder")):
        raise ValueError("hypothetical lambda-one design changed the frozen draw schedule")

    populations = {
        lang: [
            {**row, "_qFloat": float(Fraction(row["q"])), "_wFloat": float(Fraction(row["w"]))}
            for row in design["population"] if row["language"] == lang
        ]
        for lang in ("en", "de")
    }
    if any(not populations[lang] or design["quotas"][lang] == 0 for lang in populations):
        raise ValueError("simulation requires positive EN and DE development strata")
    contrasts = design["inferenceFamily"]
    by_id = {lang: {row["itemID"]: row for row in population} for lang, population in populations.items()}
    class_totals = {}
    cumulative_weights = {}
    for lang, population in populations.items():
        class_totals[lang] = defaultdict(Fraction)
        for row in population:
            class_totals[lang][Fraction(row["kappa"])] += Fraction(row["q"])
        cumulative_weights[lang] = list(itertools.accumulate(row["_qFloat"] for row in population))
    # Common random draws make scenario and lambda comparisons paired. Prepare
    # the expensive population compression once per trial, before scenarios.
    sample_plan = []
    for trial in range(trials):
        rng = random.Random(f"synthetic-probability-mc-v1|{seed}|{trial}")
        sampled = {
            lang: _sample_draws(population, design["quotas"][lang], rng, cumulative_weights[lang])
            for lang, population in populations.items()
        }
        compact = {
            lang: _compressed_population(
                population, sampled[lang], by_id=by_id[lang], class_totals=class_totals[lang]
            )
            for lang, population in populations.items()
        }
        sample_plan.append((sampled, compact))
    result = {
        "status": "syntheticDevelopmentOnly", "seed": seed, "trials": trials,
        "frameSHA256": frame["frameSHA256"],
        "registeredDesignSHA256": design["auditDesignSHA256"],
        "hypotheticalDesignSHA256": alternate["auditDesignSHA256"],
        "quotas": design["quotas"],
        "simulationPolicy": "fixed-frame-coherent-A-B-C-binary-with-replacement-v2",
        "scenarios": {},
    }
    for scenario in SCENARIOS:
        outcomes = {
            contrast: {
                row["itemID"]: _synthetic_outcome(seed, contrast, row["itemID"], scenario)
                for row in design["population"]
            }
            for contrast in contrasts
        }
        truth = {}
        proxy_total = {}
        for contrast in contrasts:
            for lang, population in populations.items():
                truth[contrast, lang] = math.fsum(
                    row["_qFloat"] * outcomes[contrast][row["itemID"]][0]
                    for row in population
                )
                proxy_total[contrast, lang] = math.fsum(
                    row["_qFloat"] * outcomes[contrast][row["itemID"]][1]
                    for row in population
                )
                truth[contrast, lang, "pooled"] = math.fsum(
                    row["_wFloat"] * outcomes[contrast][row["itemID"]][0]
                    for row in population
                )
                proxy_total[contrast, lang, "pooled"] = math.fsum(
                    row["_wFloat"] * outcomes[contrast][row["itemID"]][1]
                    for row in population
                )

        scenario_report = {}
        for label, variant in (("lambdaZero", design), ("hypotheticalLambdaOne", alternate)):
            widths = {contrast: {"pooled": [], "en": [], "de": []} for contrast in contrasts}
            covers = {contrast: {"pooled": 0, "en": 0, "de": 0} for contrast in contrasts}
            family_hits = 0
            unknown_counts = []
            for sampled, compact in sample_plan:
                family_ok = True
                for contrast in contrasts:
                    pooled_lower = pooled_upper = 0.0
                    for lang in populations:
                        lam = variant["registeredLambdas"][contrast][lang]
                        observed = {
                            draw["itemID"]: (
                                None if outcomes[contrast][draw["itemID"]][2]
                                else outcomes[contrast][draw["itemID"]][0]
                                     - lam * outcomes[contrast][draw["itemID"]][1]
                            )
                            for draw in sampled[lang]
                        }
                        region = joint_region(
                            compact[lang], sampled[lang], observed, variant["cellAlpha"],
                            (-1, 0, 1) if lam == 0 else (-2, -1, 0, 1, 2),
                        )
                        low, high = region["languageResidualBounds"]
                        proxy = lam * proxy_total[contrast, lang]
                        low, high = max(-1.0, low + proxy), min(1.0, high + proxy)
                        included = low - 1e-10 <= truth[contrast, lang] <= high + 1e-10
                        covers[contrast][lang] += included
                        family_ok &= included
                        widths[contrast][lang].append(max(0.0, high - low))
                        pool_low, pool_high = region["pooledResidualBounds"]
                        pooled_lower += pool_low + lam * proxy_total[contrast, lang, "pooled"]
                        pooled_upper += pool_high + lam * proxy_total[contrast, lang, "pooled"]
                        if contrast == contrasts[0]:
                            unknown_counts.append(region["unknownDrawSlots"])
                    pooled_lower, pooled_upper = max(-1.0, pooled_lower), min(1.0, pooled_upper)
                    target = sum(truth[contrast, lang, "pooled"] for lang in populations)
                    included = pooled_lower - 1e-10 <= target <= pooled_upper + 1e-10
                    covers[contrast]["pooled"] += included
                    family_ok &= included
                    widths[contrast]["pooled"].append(max(0.0, pooled_upper - pooled_lower))
                family_hits += family_ok
            family_coverage = _summary([0.0] * trials, family_hits)
            scenario_report[label] = {
                "designSHA256": variant["auditDesignSHA256"],
                "simultaneousCells": len(variant["simultaneousFamily"]),
                "contrasts": {
                    contrast: {
                        target: _summary(widths[contrast][target], covers[contrast][target])
                        for target in ("pooled", "en", "de")
                    }
                    for contrast in contrasts
                },
                "jointCoverage": {
                    "trialsCovered": family_hits,
                    "empiricalCoverage": family_coverage["empiricalCoverage"],
                    "monteCarloSE": family_coverage["coverageMonteCarloSE"],
                    "exactBinomial95": family_coverage["coverageExactBinomial95"],
                },
                "meanUnknownDrawSlotsPerTrial": math.fsum(unknown_counts) / trials,
            }
        result["scenarios"][scenario] = scenario_report
    return result


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--frame", type=Path, required=True)
    parser.add_argument("--design", type=Path, required=True)
    parser.add_argument("--seed", required=True)
    parser.add_argument("--trials", type=int, default=200)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    frame = json.loads(args.frame.read_text(encoding="utf-8"))
    design = json.loads(args.design.read_text(encoding="utf-8"))
    report = simulate(frame, design, seed=args.seed, trials=args.trials)
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(report, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    print(f"wrote synthetic precision report for {args.trials} trials")


if __name__ == "__main__":
    main()
