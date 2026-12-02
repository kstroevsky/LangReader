#!/usr/bin/env python3
"""Finite-frame, with-replacement exact simultaneous category bounds.

Intervals are conditional on fixed, correct reviewed labels. Empty reviewer slots
remain unknown, including repeated slots sharing one unreviewed occurrence.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import math
import statistics
from collections import Counter, defaultdict
from fractions import Fraction
from pathlib import Path

from representative_book_probability_audit_contract import (
    DISPOSITIONS,
    MODES,
    certificate_identity,
    digest,
    probability_audit_harness_sha256,
    require_hash,
    resolved_human_labels,
    validate_frame,
    validate_human_label_log,
    validate_reference_output,
    validate_certificate,
    validate_development_producer_outputs,
    validate_run_dispositions,
)
from build_representative_book_reference import validate_configuration_output
from run_representative_book_checkpoint_exports import harness_sha256
from representative_book_lexical_identity import lexical_key
from build_representative_book_probability_audit import validate_design

RESIDUALS = (-2, -1, 0, 1, 2)
CONTRASTS = (("A-requested", "B-requested"), ("B-requested", "C-automatic"))


def binomial_cdf(k: int, n: int, p: float) -> float:
    return math.fsum(math.comb(n, i) * p**i * (1-p)**(n-i) for i in range(k+1))


def cp_bounds(k: int, n: int, alpha: float) -> tuple[float, float]:
    if not (0 <= k <= n and 0 < alpha < 1):
        raise ValueError("invalid binomial confidence cell")
    if n == 0:
        return 0.0, 1.0
    lower = 0.0
    if k:
        lo, hi = 0.0, 1.0
        for _ in range(62):
            mid = (lo+hi)/2
            if binomial_cdf(k-1, n, mid) > 1-alpha/2:
                lo = mid
            else:
                hi = mid
        lower = (lo+hi)/2
    upper = 1.0
    if k < n:
        lo, hi = 0.0, 1.0
        for _ in range(62):
            mid = (lo+hi)/2
            if binomial_cdf(k, n, mid) > alpha/2:
                lo = mid
            else:
                hi = mid
        upper = (lo+hi)/2
    return lower, upper


def constrained_projection(
    classes: dict[Fraction, Fraction],
    intervals: dict[tuple[Fraction, int], tuple[float, float]],
    *,
    pooled: bool,
    residual_values: tuple[int, ...] = RESIDUALS,
) -> tuple[float, float]:
    """Project the joint category rectangle within each exactly known class mass."""
    bounds = []
    for coefficient, class_mass in classes.items():
        mass = float(class_mass)
        cells = [(r, *intervals[coefficient, r]) for r in residual_values]
        for minimize in (True, False):
            allocated = {r: lower for r, lower, _ in cells}
            spare = mass - sum(allocated.values())
            if spare < -1e-8 or sum(high for _, _, high in cells) < mass-1e-8:
                raise ValueError("empty simultaneous region: inconsistent category/class mass")
            for r, lower, upper in sorted(cells, key=lambda row: row[0], reverse=not minimize):
                extra = min(max(spare, 0), max(upper-lower, 0))
                allocated[r] += extra
                spare -= extra
            coefficient_value = float(coefficient) if pooled else 1.0
            bounds.append((minimize, sum(r * value * coefficient_value for r, value in allocated.items())))
    return sum(v for is_min, v in bounds if is_min), sum(v for is_min, v in bounds if not is_min)


def joint_region(
    population: list[dict],
    draws: list[dict],
    residuals: dict[str, int | None],
    alpha_per_cell: float,
    residual_values: tuple[int, ...] = RESIDUALS,
) -> dict:
    """Same region feeds both pooled and language projections; no available-case dropping."""
    by_id = {p["itemID"]: p for p in population}
    classes = defaultdict(Fraction)
    for row in population:
        classes[Fraction(row["kappa"])] += Fraction(row["q"])
    observed = Counter()
    unknown = Counter()
    for draw in draws:
        item_id = draw["itemID"]
        coefficient = Fraction(by_id[item_id]["kappa"])
        outcome = residuals.get(item_id)
        if outcome is None:
            unknown[coefficient] += 1
        else:
            if outcome not in residual_values:
                raise ValueError("invalid paired difference residual")
            observed[coefficient, outcome] += 1
    n = len(draws)
    intervals = {}
    for coefficient in classes:
        for r in residual_values:
            lo_count = observed[coefficient, r]
            hi_count = lo_count + unknown[coefficient]
            lo = cp_bounds(lo_count, n, alpha_per_cell)[0]
            hi = cp_bounds(hi_count, n, alpha_per_cell)[1]
            intervals[coefficient, r] = (lo, hi)
    pooled = constrained_projection(classes, intervals, pooled=True, residual_values=residual_values)
    language = constrained_projection(classes, intervals, pooled=False, residual_values=residual_values)
    known_language_sum = 0.0
    known_pooled_sum = 0.0
    unknown_language_low = unknown_language_high = 0.0
    unknown_pooled_low = unknown_pooled_high = 0.0
    for draw in draws:
        item_id = draw["itemID"]
        coefficient = float(Fraction(by_id[item_id]["kappa"]))
        outcome = residuals.get(item_id)
        if outcome is None:
            unknown_language_low += min(residual_values)
            unknown_language_high += max(residual_values)
            unknown_pooled_low += coefficient * min(residual_values)
            unknown_pooled_high += coefficient * max(residual_values)
        else:
            known_language_sum += outcome
            known_pooled_sum += coefficient * outcome
    point_language = (
        (known_language_sum + unknown_language_low) / n,
        (known_language_sum + unknown_language_high) / n,
    )
    point_pooled = (
        (known_pooled_sum + unknown_pooled_low) / n,
        (known_pooled_sum + unknown_pooled_high) / n,
    )
    census_language = census_pooled = None
    if population and all(residuals.get(row["itemID"]) is not None for row in population):
        census_language = float(sum(
            Fraction(row["q"]) * residuals[row["itemID"]] for row in population
        ))
        census_pooled = float(sum(
            Fraction(row["w"]) * residuals[row["itemID"]] for row in population
        ))
    return {
        "pooledResidualBounds": pooled,
        "languageResidualBounds": language,
        "pooledResidualPointSet": point_pooled,
        "languageResidualPointSet": point_language,
        "censusLanguageResidual": census_language,
        "censusPooledResidual": census_pooled,
        "unknownDrawSlots": sum(unknown.values()),
        "plannedDrawSlots": n,
        "realizedDrawResidualVariance": {
            "status": "measured" if n >= 2 and not unknown else "notMeasured",
            "knownDrawSlots": n - sum(unknown.values()),
            "languageSampleVariance": statistics.variance(
                [residuals[draw["itemID"]] for draw in draws]
            ) if n >= 2 and not unknown else None,
            "pooledContributionSampleVariance": statistics.variance(
                [float(Fraction(by_id[draw["itemID"]]["kappa"])) * residuals[draw["itemID"]]
                 for draw in draws]
            ) if n >= 2 and not unknown else None,
        },
        "classes": {str(k): str(v) for k, v in classes.items()},
        "residualValues": list(residual_values),
    }


def captured_output(path: Path, output_bytes: dict[str, bytes] | None) -> bytes:
    if output_bytes is None:
        return path.read_bytes()
    try:
        return output_bytes[str(path)]
    except KeyError as error:
        raise ValueError("scheduled output missing from captured snapshot") from error


def capture_scheduled_outputs(frame: dict, manifest: dict) -> dict[str, bytes]:
    validate_frame(frame)
    if frame.get("role") != "development" or manifest.get("role") != "development" \
            or manifest.get("frameSHA256") != frame["frameSHA256"]:
        raise ValueError("development diagnostic snapshot requires the exact development frame")
    validate_run_dispositions(manifest, frame["documents"])
    outputs = {}
    for row in manifest["runs"]:
        if row["status"] in {"validOutput", "undetermined"}:
            path = Path(row["outputPath"])
            if str(path) not in outputs:
                outputs[str(path)] = path.read_bytes()
    return outputs


def _load_predictions(frame: dict, exports: dict, *, output_bytes: dict[str, bytes] | None = None) -> dict:
    validate_frame(frame)
    if not isinstance(exports, dict):
        raise ValueError("scheduled outputs must be a document index or run manifest")
    if exports.get("artifactKind") == "scheduledRunManifest":
        if exports.get("frameSHA256") != frame["frameSHA256"]:
            raise ValueError("scheduled run manifest belongs to another frame")
        if exports.get("role") != frame["role"]:
            raise ValueError("scheduled run manifest role differs from frame")
        validate_run_dispositions(exports, frame["documents"])
        normalized = defaultdict(dict)
        for row in exports["runs"]:
            source = {"runStatus": row.get("status")}
            if row.get("status") in {"validOutput", "undetermined"}:
                source.update({"path": row.get("outputPath"), "sha256": row.get("outputSHA256")})
            normalized[row["documentID"]][row["mode"]] = source
        exports = dict(normalized)
    else:
        known_ids = {doc["documentID"] for doc in frame["documents"]}
        eligible_ids = {
            doc["documentID"] for doc in frame["documents"]
            if doc["disposition"] == "eligible"
        }
        if not eligible_ids <= set(exports) or not set(exports) <= known_ids:
            raise ValueError("scheduled document outputs do not match eligible frame documents")
    by_id = {}
    for doc in frame["documents"]:
        if doc["disposition"] != "eligible":
            continue
        scheduled = exports[doc["documentID"]]
        if not isinstance(scheduled, dict) or set(scheduled) != set(MODES):
            raise ValueError("every eligible document requires all scheduled checkpoint modes")
        result = {}
        for mode in MODES:
            source = scheduled[mode]
            if not isinstance(source, dict):
                raise ValueError("scheduled checkpoint output must be an object")
            run_status = source.get("runStatus", "validOutput")
            if run_status not in DISPOSITIONS or run_status == "noEligibleTokens":
                raise ValueError("unknown or missing scheduled checkpoint disposition")
            if run_status in {"modelFailure", "infrastructureFailure", "extractionFailure"}:
                result[mode] = {"runStatus": run_status, "records": {}}
                continue
            if not isinstance(source.get("path"), str) or not source["path"]:
                raise ValueError("scheduled checkpoint output is missing its path")
            path = Path(source["path"])
            raw = captured_output(path, output_bytes)
            if require_hash(source.get("sha256"), "output hash") != hashlib.sha256(raw).hexdigest():
                raise ValueError("scheduled output custody checksum mismatch")
            export = json.loads(raw)
            if not isinstance(export, dict) or not isinstance(export.get("records"), list):
                raise ValueError("scheduled checkpoint output has invalid records")
            if export.get("sourceSHA256") != doc["sourceSHA256"] or export.get("sampledTextSHA256") != doc["sampledTextSHA256"]:
                raise ValueError("export belongs to another source/frame")
            grouped = defaultdict(list)
            for rec in export["records"]:
                if not isinstance(rec, dict) or any(
                    type(rec.get(field)) is not int for field in
                    ("sampledUnitIndex", "utf16Location", "utf16Length")
                ) or rec["sampledUnitIndex"] < 0 or rec["utf16Location"] < 0 \
                        or rec["utf16Length"] <= 0 \
                        or not isinstance(rec.get("surface"), str) \
                        or (rec.get("finalLexicalKey") is not None and
                            not isinstance(rec["finalLexicalKey"], str)):
                    raise ValueError("scheduled checkpoint output contains malformed occurrence")
                key = (rec["sampledUnitIndex"], rec["utf16Location"], rec["utf16Length"])
                grouped[key].append(rec)
            if run_status == "undetermined" and export["records"]:
                raise ValueError("undetermined run must not emit lexical predictions")
            result[mode] = {"runStatus": run_status, "records": grouped}
        for item in doc["occurrences"]:
            key = (item["sampledUnitIndex"], item["utf16Location"], item["utf16Length"])
            predictions = {}
            for mode, run_result in result.items():
                if run_result["runStatus"] in {
                    "modelFailure", "infrastructureFailure", "extractionFailure", "undetermined"
                }:
                    predictions[mode] = {
                        "status": "unavailable",
                        "key": None,
                        "runStatus": run_result["runStatus"],
                    }
                    continue
                grouped = run_result["records"]
                rows = grouped.get(key, [])
                if any(r["surface"] != item["surface"] for r in rows):
                    raise ValueError("checkpoint span/surface mismatch")
                keys = set(r.get("finalLexicalKey") for r in rows if r.get("finalLexicalKey"))
                if len(keys) == 1:
                    predictions[mode] = {"status": "unique", "key": next(iter(keys))}
                elif len(keys) > 1:
                    predictions[mode] = {"status": "conflict", "key": None}
                else:
                    predictions[mode] = {"status": "absent", "key": None}
            by_id[item["itemID"]] = predictions
    return by_id


def _correctness(prediction: dict, key: str) -> int:
    return int(prediction["status"] == "unique" and prediction["key"] == key)


def _asserted(prediction: dict) -> int:
    if prediction["status"] == "unavailable":
        raise ValueError("asserted identity is undefined for unavailable output")
    return int(prediction["status"] in {"unique", "conflict"})


def _unavailable_output_mass(population: list[dict], predictions: dict,
                             modes: tuple[str, ...]) -> tuple[Fraction, Fraction]:
    language_mass = Fraction()
    pooled_mass = Fraction()
    for row in population:
        if any(predictions[row["itemID"]][mode]["status"] == "unavailable" for mode in modes):
            language_mass += Fraction(row["q"])
            pooled_mass += Fraction(row["w"])
    return language_mass, pooled_mass


def _deterministic_difference(lhs: dict, rhs: dict) -> int | None:
    if lhs["status"] == "unique" and rhs["status"] == "unique" and lhs["key"] == rhs["key"]:
        return 0
    if lhs["status"] in {"absent", "conflict"} and rhs["status"] in {"absent", "conflict"}:
        return 0
    return None


def _bounded_pair(value: tuple[float, float], lower: float = -1.0, upper: float = 1.0) -> list[float]:
    return [max(lower, value[0]), min(upper, value[1])]


def _status(values: list[str]) -> str:
    if not values or all(value == "notMeasured" for value in values):
        return "notMeasured"
    if any(value == "inconclusive" for value in values):
        return "inconclusive"
    return "measured"


def _derive_burden(asserted_delta: float | None, yield_bounds: list[float], point: float | None) -> dict:
    if asserted_delta is None:
        return {
            "assertedIdentityDelta": None,
            "unsafeBurdenDeltaBounds": None,
            "unsafeBurdenDeltaPoint": None,
            "unsafeBurdenReason": "asserted identity rate undefined for unavailable scheduled output",
        }
    bounds = [
        max(-1.0, asserted_delta - yield_bounds[1]),
        min(1.0, asserted_delta - yield_bounds[0]),
    ]
    return {
        "assertedIdentityDelta": asserted_delta,
        "unsafeBurdenDeltaBounds": bounds,
        "unsafeBurdenDeltaPoint": None if point is None else asserted_delta - point,
    }


def precision_preflight(frame: dict, design: dict) -> dict:
    """Outcome-free best-case precision diagnostic for the frozen draw design."""
    validate_design(frame, design)
    population_by_language = defaultdict(list)
    draws_by_language = defaultdict(list)
    for row in design["population"]:
        population_by_language[row["language"]].append(row)
    for row in design["draws"]:
        draws_by_language[row["language"]].append(row)
    family = design["simultaneousFamily"]
    alpha = float(design["cellAlpha"])
    contrasts = {}
    for lhs, rhs in CONTRASTS:
        contrast = f"{lhs}->{rhs}"
        languages = {}
        pooled_low = pooled_high = 0.0
        for language in ("en", "de"):
            population = population_by_language[language]
            draws = draws_by_language[language]
            if not population or not draws:
                languages[language] = {"status": "notMeasured"}
                continue
            lam = design["registeredLambdas"][contrast][language]
            residual_values = (-1, 0, 1) if lam == 0 else RESIDUALS
            frozen_cells = {
                (row["kappa"], row["residual"])
                for row in family
                if row["contrast"] == contrast and row["language"] == language
            }
            expected_cells = {
                (row["kappa"], residual)
                for row in population
                for residual in residual_values
            }
            if frozen_cells != expected_cells:
                raise ValueError("preflight confidence family differs from the frozen design")
            sampled_ids = {draw["itemID"] for draw in draws}
            perfect_residuals = {
                row["itemID"]: (0 if row["itemID"] in sampled_ids else None)
                for row in population
            }
            region = joint_region(
                population,
                draws,
                perfect_residuals,
                alpha,
                residual_values,
            )
            language_bounds = list(region["languageResidualBounds"])
            pooled_bounds = list(region["pooledResidualBounds"])
            pooled_low += pooled_bounds[0]
            pooled_high += pooled_bounds[1]
            languages[language] = {
                "status": "preflight",
                "plannedDrawSlots": len(draws),
                "uniqueSampledItems": len(sampled_ids),
                "kappaClassCount": len(region["classes"]),
                "residualValues": list(residual_values),
                "perfectResidualLanguageBounds": language_bounds,
                "perfectResidualLanguageWidth": language_bounds[1] - language_bounds[0],
                "perfectResidualPooledContributionBounds": pooled_bounds,
            }
        contrasts[contrast] = {
            "languages": languages,
            "perfectResidualPooledBounds": _bounded_pair((pooled_low, pooled_high)),
        }
    result = {
        "schemaVersion": 1,
        "evidenceRoute": "probabilityAudit",
        "artifactKind": "precisionPreflight",
        "frameSHA256": frame["frameSHA256"],
        "auditDesignSHA256": design["auditDesignSHA256"],
        "method": "bonferroni-joint-coefficient-residual-cp-v1",
        "familywiseAlpha": design["familywiseAlpha"],
        "inferenceFamilyCellCount": len(family),
        "cellAlpha": design["cellAlpha"],
        "scenario": "perfect-zero-residual-on-every-planned-draw",
        "contrasts": contrasts,
        "interpretation": (
            "Best-case sampling precision only. It uses no observed model outcomes or human labels, "
            "does not include annotation error, and cannot authorize a release claim."
        ),
    }
    result["precisionPreflightSHA256"] = digest(result)
    return result


def evaluate(frame: dict, design: dict, export_index: dict, references: dict, human_log: dict, lambdas: dict[str, dict[str, int]],
             *, output_bytes: dict[str, bytes] | None = None) -> dict:
    validate_design(frame, design)
    validate_reference_output(references, frame)
    validate_human_label_log(human_log, frame, design)
    if lambdas != design.get("registeredLambdas"):
        raise ValueError("analysis reference weights differ from the frozen audit design")
    references_by_id = {item["itemID"]: item for doc in references["documents"] for item in doc["items"]}
    labels = resolved_human_labels(human_log, design)
    predictions = _load_predictions(frame, export_index, output_bytes=output_bytes)
    pops = defaultdict(list)
    draws = defaultdict(list)
    for row in design["population"]:
        pops[row["language"]].append(row)
    for row in design["draws"]:
        draws[row["language"]].append(row)
    family = design.get("simultaneousFamily")
    if not isinstance(family, list) or not family:
        raise ValueError("audit design is missing its frozen simultaneous confidence family")
    number_cells = len(family)
    alpha = design.get("cellAlpha")
    if not isinstance(alpha, (int, float)) or not math.isclose(
        float(alpha), float(design.get("familywiseAlpha", 0)) / number_cells, rel_tol=0, abs_tol=1e-15
    ):
        raise ValueError("audit design has inconsistent frozen Bonferroni alpha allocation")
    report = {"schemaVersion": 1, "evidenceRoute": "probabilityAudit", "estimand": "fixedFrameEqualWorkYieldDelta",
              "method": "bonferroni-joint-coefficient-residual-cp-v1", "status": "inconclusive",
              "evidenceMaturity": "provisionalDevelopment" if frame["role"] == "development" else "unsealed",
              "frameSHA256": frame["frameSHA256"], "auditDesignSHA256": design["auditDesignSHA256"],
              "referenceOutputSHA256": references.get("referenceOutputSHA256"), "inferenceFamilyCellCount": number_cells,
              "perCellAlpha": alpha, "humanReliability": human_log["reliability"],
              "sourceDispositions": dict(sorted(Counter(doc["disposition"] for doc in frame["documents"]).items())),
              "contrasts": {}}
    docs = {d["documentID"]: d for d in frame["documents"]}
    for lhs, rhs in CONTRASTS:
        contrast = f"{lhs}->{rhs}"
        lang_results = {}
        for lang in ("en", "de"):
            if not pops[lang] or not draws[lang]:
                lang_results[lang] = {"status": "notMeasured"}
                continue
            lam = lambdas[contrast][lang]
            if lam not in (0,1):
                raise ValueError("reference weight must be frozen binary")
            residual_values = (-1, 0, 1) if lam == 0 else RESIDUALS
            expected_cells = {
                (row["kappa"], residual)
                for row in pops[lang]
                for residual in residual_values
            }
            frozen_cells = {
                (row["kappa"], row["residual"])
                for row in family
                if row.get("contrast") == contrast and row.get("language") == lang
            }
            if frozen_cells != expected_cells:
                raise ValueError("frozen simultaneous family differs from frame/lambda coefficient cells")
            residuals = {}
            language_machine = Fraction()
            pooled_machine = Fraction()
            language_asserted = Fraction()
            pooled_asserted = Fraction()
            language_unavailable, pooled_unavailable = _unavailable_output_mass(
                pops[lang], predictions, (lhs, rhs),
            )
            for row in pops[lang]:
                item = row["itemID"]
                doc = docs[row["documentID"]]
                pred = predictions[item]
                ref = references_by_id.get(item)
                def outcome(label):
                    deterministic = _deterministic_difference(pred[lhs], pred[rhs])
                    if deterministic is not None:
                        return deterministic
                    if pred[lhs]["status"] == "unavailable" or pred[rhs]["status"] == "unavailable":
                        return None
                    if label is None:
                        return None
                    if label["action"] == "invalid":
                        return 0
                    if label["action"] != "approve":
                        return None
                    correct = lexical_key(doc["language"], label["lemma"], label["pos"])
                    return _correctness(pred[rhs], correct) - _correctness(pred[lhs], correct)
                y = outcome(labels.get(item))
                m = 0
                if ref and ref["alignment"] == "exactUnique":
                    key = lexical_key(doc["language"], ref["mappedLemma"], ref["mappedPOS"])
                    m = _correctness(pred[rhs], key) - _correctness(pred[lhs], key)
                language_machine += Fraction(row["q"]) * lam * m
                pooled_machine += Fraction(row["w"]) * lam * m
                if not language_unavailable:
                    asserted_delta = _asserted(pred[rhs]) - _asserted(pred[lhs])
                    language_asserted += Fraction(row["q"]) * asserted_delta
                    pooled_asserted += Fraction(row["w"]) * asserted_delta
                residuals[item] = None if y is None else y-lam*m
            region = joint_region(
                pops[lang],
                draws[lang],
                residuals,
                float(alpha),
                residual_values,
            )
            language_proxy = float(language_machine)
            pooled_proxy = float(pooled_machine)
            region["languageProxyTerm"] = language_proxy
            region["pooledProxyTerm"] = pooled_proxy
            if region["censusLanguageResidual"] is not None:
                language_point = language_proxy + region["censusLanguageResidual"]
                language_bounds = [language_point, language_point]
            else:
                point_set = region["languageResidualPointSet"]
                language_bounds = _bounded_pair((
                    language_proxy + region["languageResidualBounds"][0],
                    language_proxy + region["languageResidualBounds"][1],
                ))
                language_point = (
                    language_proxy + point_set[0]
                    if point_set[0] == point_set[1]
                    else None
                )
                region["languagePointSet"] = [
                    language_proxy + point_set[0],
                    language_proxy + point_set[1],
                ]
            if region["censusPooledResidual"] is not None:
                pooled_point = pooled_proxy + region["censusPooledResidual"]
                pooled_bounds = [pooled_point, pooled_point]
            else:
                pooled_point_set = region["pooledResidualPointSet"]
                pooled_bounds = _bounded_pair((
                    pooled_proxy + region["pooledResidualBounds"][0],
                    pooled_proxy + region["pooledResidualBounds"][1],
                ))
                pooled_point = (
                    pooled_proxy + pooled_point_set[0]
                    if pooled_point_set[0] == pooled_point_set[1]
                    else None
                )
                region["pooledPointSetContribution"] = [
                    pooled_proxy + pooled_point_set[0],
                    pooled_proxy + pooled_point_set[1],
                ]
            region["languageBounds"] = language_bounds
            region["languageIntervalWidth"] = language_bounds[1] - language_bounds[0]
            region["languagePoint"] = language_point
            region["pooledBoundsContribution"] = pooled_bounds
            region["pooledPointContribution"] = pooled_point
            region.update(_derive_burden(
                None if language_unavailable else float(language_asserted), language_bounds, language_point,
            ))
            region["pooledAssertedIdentityDeltaContribution"] = None if pooled_unavailable else float(pooled_asserted)
            region["unavailableOutputMass"] = float(language_unavailable)
            region["pooledUnavailableOutputMassContribution"] = float(pooled_unavailable)
            region["lambda"] = lam
            region["status"] = "inconclusive" if region["unknownDrawSlots"] or language_unavailable else "measured"
            lang_results[lang] = region
        measured = [value for value in lang_results.values() if value.get("status") != "notMeasured"]
        if measured:
            pooled_bounds = _bounded_pair((
                sum(value["pooledBoundsContribution"][0] for value in measured),
                sum(value["pooledBoundsContribution"][1] for value in measured),
            ))
            pooled_point = (
                sum(value["pooledPointContribution"] for value in measured)
                if all(value["pooledPointContribution"] is not None for value in measured)
                else None
            )
            pooled_unavailable = sum(value["pooledUnavailableOutputMassContribution"] for value in measured)
            pooled_asserted = (
                None if pooled_unavailable
                else sum(value["pooledAssertedIdentityDeltaContribution"] for value in measured)
            )
            pooled = {
                "status": _status([value["status"] for value in measured]),
                "bounds": pooled_bounds,
                "intervalWidth": pooled_bounds[1] - pooled_bounds[0],
                "point": pooled_point,
                "unavailableOutputMass": pooled_unavailable,
                **_derive_burden(pooled_asserted, pooled_bounds, pooled_point),
            }
        else:
            pooled = {"status": "notMeasured"}
        report["contrasts"][contrast] = {"languages": lang_results, "pooled": pooled}

    first = report["contrasts"]["A-requested->B-requested"]
    second = report["contrasts"]["B-requested->C-automatic"]
    derived_languages = {}
    derived_pooled_unavailable = Fraction()
    for lang in ("en", "de"):
        lhs = first["languages"][lang]
        rhs = second["languages"][lang]
        if lhs.get("status") == "notMeasured" or rhs.get("status") == "notMeasured":
            derived_languages[lang] = {"status": "notMeasured"}
            continue
        bounds = _bounded_pair((lhs["languageBounds"][0] + rhs["languageBounds"][0],
                                lhs["languageBounds"][1] + rhs["languageBounds"][1]))
        point = (lhs["languagePoint"] + rhs["languagePoint"]
                 if lhs["languagePoint"] is not None and rhs["languagePoint"] is not None else None)
        language_unavailable, pooled_unavailable = _unavailable_output_mass(
            pops[lang], predictions, ("A-requested", "B-requested", "C-automatic"),
        )
        derived_pooled_unavailable += pooled_unavailable
        asserted = None if language_unavailable else lhs["assertedIdentityDelta"] + rhs["assertedIdentityDelta"]
        derived_languages[lang] = {
            "status": _status([lhs["status"], rhs["status"]]),
            "languageBounds": bounds,
            "languageIntervalWidth": bounds[1] - bounds[0],
            "realizedDrawResidualVariance": {"status": "notMeasured",
                                            "reason": "joint component covariance not estimated"},
            "languagePoint": point,
            "unavailableOutputMass": float(language_unavailable),
            "derivedFrom": ["A-requested->B-requested", "B-requested->C-automatic"],
            **_derive_burden(asserted, bounds, point),
        }
    if first["pooled"].get("status") != "notMeasured" and second["pooled"].get("status") != "notMeasured":
        p1, p2 = first["pooled"], second["pooled"]
        bounds = _bounded_pair((p1["bounds"][0] + p2["bounds"][0], p1["bounds"][1] + p2["bounds"][1]))
        point = p1["point"] + p2["point"] if p1["point"] is not None and p2["point"] is not None else None
        asserted = (None if derived_pooled_unavailable
                    else p1["assertedIdentityDelta"] + p2["assertedIdentityDelta"])
        derived_pooled = {
            "status": _status([p1["status"], p2["status"]]),
            "bounds": bounds,
            "intervalWidth": bounds[1] - bounds[0],
            "point": point,
            "unavailableOutputMass": float(derived_pooled_unavailable),
            "derivedFrom": ["A-requested->B-requested", "B-requested->C-automatic"],
            **_derive_burden(asserted, bounds, point),
        }
    else:
        derived_pooled = {"status": "notMeasured"}
    report["contrasts"]["A-requested->C-automatic"] = {
        "languages": derived_languages,
        "pooled": derived_pooled,
        "derived": True,
    }
    # Do not promote a provisional sample audit to an existing full-gold release gate.
    report["requiredLegacyReleaseGates"] = "notMeasured"
    report["releaseDecision"] = "inconclusive"
    return report


def validate_sealed_analysis_inputs(
    frame: dict,
    design: dict,
    manifest: dict,
    reference: dict,
    human_log: dict,
    parent: dict,
    seal: dict,
    reference_configuration_path: Path,
    archive_manifest_path: Path,
    repo_root: Path,
) -> dict[str, bytes] | None:
    return _validate_sealed_analysis_inputs(
        frame, design, manifest, reference, human_log, parent, seal,
        reference_configuration_path, archive_manifest_path, repo_root,
    )


def _validate_sealed_analysis_inputs(
    frame: dict, design: dict, manifest: dict, reference: dict, human_log: dict,
    parent: dict, seal: dict, reference_configuration_path: Path,
    archive_manifest_path: Path, repo_root: Path, *, development_archive: dict | None = None,
) -> dict[str, bytes] | None:
    for name, certificate in (("pre-output", parent), ("label/output", seal)):
        require_hash(certificate.get("certificateSHA256"), f"{name} certificateSHA256")
    validate_certificate(parent, phase="preOutput")
    validate_certificate(seal, phase="labelOutputSeal", parent=parent)
    if "analysis" not in parent["actionAuthorization"]:
        raise ValueError("pre-output certificate does not authorize correctness analysis")
    if parent["harnessSHA256"] != probability_audit_harness_sha256(repo_root):
        raise ValueError("analysis executable differs from the frozen audit harness")
    expected_exporters = {
        checkpoint: harness_sha256(repo_root, checkpoint) for checkpoint in ("A", "B", "C")
    }
    if parent.get("checkpointExportHarnessSHA256") != expected_exporters:
        raise ValueError("checkpoint exporter executables differ from the pre-output freeze")
    if parent["frameSHA256"] != frame["frameSHA256"] \
            or parent["auditDesignSHA256"] != design["auditDesignSHA256"] \
            or parent["role"] != frame["role"] \
            or design["role"] != frame["role"]:
        raise ValueError("analysis frame/design/role differs from pre-output freeze")
    validate_run_dispositions(manifest, frame["documents"])
    require_hash(manifest.get("scheduledRunManifestSHA256"), "scheduledRunManifestSHA256")
    validate_development_producer_outputs(parent, manifest, reference)
    validate_reference_output(reference, frame)
    validate_human_label_log(human_log, frame, design)
    if manifest.get("frameSHA256") != frame["frameSHA256"] \
            or manifest.get("role") != frame["role"] \
            or manifest["scheduledRunManifestSHA256"] != seal["scheduledRunManifestSHA256"]:
        raise ValueError("analysis scheduled outputs differ from label/output seal")
    if human_log["humanLabelLogSHA256"] != seal["humanLabelLogSHA256"] \
            or human_log["reliability"] != seal["humanReliability"]:
        raise ValueError("analysis human-label records differ from label/output seal")
    if reference["referenceOutputSHA256"] != seal["referenceOutputSHA256"]:
        raise ValueError("analysis machine reference differs from label/output seal")
    if "developmentProducerRunID" in parent:
        from serve_representative_book_probability_audit import validated_development_archive
        from freeze_representative_book_experiment import _build_probability_audit_label_output_seal

        archive = development_archive if development_archive is not None else validated_development_archive(
            archive_manifest_path, require_seal=True,
        )
        expected = _build_probability_audit_label_output_seal(
            parent=parent, frame=frame, design=design, run_manifest=manifest,
            human_log=human_log, reference_output=reference,
            reference_configuration_path=reference_configuration_path, archive_manifest_path=archive_manifest_path,
            development_archive=archive,
        )
        if expected != seal or archive["publishedSeal"] != seal:
            raise ValueError("analysis seal differs from the published private development seal")
        return archive["outputBytes"]
    configuration_hash = hashlib.sha256(reference_configuration_path.read_bytes()).hexdigest()
    if configuration_hash != parent["referenceConfigurationSHA256"]:
        raise ValueError("analysis reference configuration differs from pre-output freeze")
    configuration_index = json.loads(reference_configuration_path.read_text(encoding="utf-8"))
    validate_configuration_output(frame, configuration_index, reference)
    archive_hash = hashlib.sha256(archive_manifest_path.read_bytes()).hexdigest()
    if archive_hash != seal["archiveManifestSHA256"]:
        raise ValueError("analysis archive manifest differs from label/output seal")
    return None


def human_reference_comparison(design: dict, reference: dict, human_log: dict) -> dict:
    """Describe accepted blind labels by unique item and sampled draw slot."""
    labels = resolved_human_labels(human_log, design)
    references = {item["itemID"]: item for doc in reference["documents"] for item in doc["items"]}
    languages = {}
    for language in ("en", "de"):
        counts, slots, alignments = Counter(), Counter(), Counter()
        for row in design["population"]:
            item_id = row["itemID"]
            if row["language"] != language or item_id not in labels:
                continue
            label = labels[item_id]
            ref = references.get(item_id)
            alignment = ref["alignment"] if ref else "missingReference"
            alignments[alignment] += 1
            if label is None:
                category = "unresolvedOrAbsent"
            elif label["action"] == "cannotJudge":
                category = "cannotJudge"
            elif label["action"] == "invalid":
                category = "acceptedInvalid"
            elif alignment != "exactUnique":
                category = "approvedWithoutExactReference"
            else:
                human_key = lexical_key(language, label["lemma"], label["pos"])
                reference_key = lexical_key(language, ref["mappedLemma"], ref["mappedPOS"])
                category = "canonicalMatch" if human_key == reference_key else "canonicalMismatch"
            counts[category] += 1
            slots[category] += design["multiplicities"][item_id]
        denominator = counts["canonicalMatch"] + counts["canonicalMismatch"]
        languages[language] = {
            "plannedUniqueItems": sum(counts.values()), "plannedDrawSlots": sum(slots.values()),
            "uniqueItemDispositionCounts": dict(sorted(counts.items())),
            "drawSlotDispositionCounts": dict(sorted(slots.items())),
            "sampledUniqueItemAlignmentCounts": dict(sorted(alignments.items())),
            "comparableApprovedUniqueItems": denominator,
            "conditionalCanonicalAgreementRate": counts["canonicalMatch"] / denominator if denominator else None,
        }
    return {
        "languages": languages,
        "interpretation": "Descriptive agreement conditional on an accepted approved blind label and exact unique alignment. "
                          "This is separate from reviewer agreement and provides no population accuracy estimate.",
    }


def build_sealed_development_report(archive: dict, archive_path: Path, repo_root: Path) -> dict:
    """Build a deterministic report from a revalidated, locked private archive capture."""
    from build_representative_book_development_automated_report import build_report

    inputs, terminal, admission = archive["inputs"], archive["terminal"], archive["admission"]
    frame, design, reference, manifest, parent = (
        inputs[key] for key in ("frame", "design", "reference", "schedule", "certificate")
    )
    human_log, seal = terminal["humanLabelLog"], archive["publishedSeal"]
    output_bytes = _validate_sealed_analysis_inputs(
        frame, design, manifest, reference, human_log, parent, seal,
        archive["configurationPath"], archive_path, repo_root, development_archive=archive,
    )
    report = evaluate(frame, design, manifest, reference, human_log, design["registeredLambdas"],
                      output_bytes=output_bytes)
    automated = build_report(frame, design, reference, manifest, parent, inputs["costs"],
                             output_bytes=output_bytes)
    calibration_log = human_log["calibrationEvidence"]["sourceHumanLabelLog"]
    calibration_time = calibration_log["timerSummary"]
    terminal_time = human_log["timerSummary"]
    assignments = {row["actorID"]: row["role"] for row in admission["verification"]["assignments"]}
    phase_seconds = Counter()
    for reviewer, seconds in terminal_time["byReviewer"].items():
        elapsed = seconds - calibration_time["byReviewer"].get(reviewer, 0)
        if elapsed < -1e-8 or (elapsed > 1e-8 and reviewer not in assignments):
            raise ValueError("terminal effort differs from calibration or signed staffing")
        if reviewer in assignments:
            phase_seconds[assignments[reviewer]] += max(0, elapsed)
    if not math.isclose(sum(phase_seconds.values()) + calibration_time["personSeconds"],
                        terminal_time["personSeconds"], abs_tol=1e-7):
        raise ValueError("terminal effort does not reconcile with calibration and review phases")
    workload = admission["proposal"]["feasibility"]["reviewReadiness"]
    report.update({
        "artifactKind": "sealedDevelopmentProbabilityReport", "role": "development",
        "panel": frame["panel"], "evidenceMaturity": "sealedDevelopment",
        "releaseEvidenceAuthorized": False, "releaseBoundary": seal["releaseBoundary"],
        "labelOutputSealSHA256": certificate_identity(seal),
        "campaignSHA256": terminal["campaignSHA256"],
        "admissionSHA256": terminal["admissionSHA256"],
        "terminalSnapshotSHA256": terminal["terminalSnapshotSHA256"],
        "archiveManifestSHA256": archive["archiveManifestSHA256"],
        "registeredLambdas": design["registeredLambdas"],
        "sample": {"selectionAlgorithm": design["selectionAlgorithm"], "quotas": design["quotas"],
                   "plannedDrawSlots": len(design["draws"]), "uniqueItems": len(design["reviewOrder"])},
        "terminalDisposition": {key: terminal[key] for key in (
            "reason", "missingFirstReviewItemIDs", "missingSecondReviewItemIDs",
            "missingAdjudicationItemIDs", "unknownItemIDs",
        )},
        "humanReferenceComparison": human_reference_comparison(design, reference, human_log),
        "calibration": {
            "diagnosticJudgmentCount": sum(row["queue"] == "diagnostic" for row in calibration_log["entries"]),
            "qualificationStatusCounts": dict(Counter(row["status"] for row in calibration_log["qualifications"])),
            "signedQualifiedStaffCount": len(assignments),
        },
        "effort": {
            "plannedWorkload": workload,
            "projectedFullWorkloadPersonSeconds": (
                calibration_time["personSeconds"] + workload["adjudicationReserveSeconds"]
                + workload["forecastSecondsPerJudgment"] * workload["minimumProbabilityJudgmentsIncludingSecondReview"]
            ),
            "actualPersonSeconds": terminal_time["personSeconds"],
            "calibrationPersonSeconds": calibration_time["personSeconds"],
            "firstReviewPersonSeconds": phase_seconds["first"],
            "secondReviewPersonSeconds": phase_seconds["second"],
            "adjudicationPersonSeconds": phase_seconds["adjudicator"],
            "capReached": terminal_time["capReached"],
            "completedFirstReviewCount": sum(row["queue"] == "probability" and row["pass"] == "first"
                                             for row in human_log["entries"]),
            "completedSecondReviewCount": human_log["reliability"]["completedSecondReviewCount"],
            "completedAdjudicationCount": len(human_log["adjudications"]),
        },
        "machineOnlyDiagnostics": automated,
        "preReviewFeasibility": admission["proposal"]["feasibility"],
        "uncertainty": {
            "structuralDifferences": "exact within the available frozen outputs; unavailable runs remain unknown",
            "finiteFrameSampling": report["method"],
            "residualVariance": "descriptive sample variance over all realized draw slots when every residual is known "
                                "and at least two slots exist; multiplicities retained",
            "dependencyGroupSensitivity": "notMeasured",
            "measurementError": "notMeasured; intervals are conditional on the accepted labels",
        },
        "openDecisions": {
            "effectMargins": "unresolved", "qualifyingSupport": "unresolved",
            "completeScopeCertificationRoute": "unresolved", "independentCustody": "unresolved",
        },
    })
    report["developmentReportSHA256"] = digest(report)
    return report


def main() -> None:
    p = argparse.ArgumentParser()
    for name in ("frame", "design", "exports", "reference", "human-log", "lambdas"):
        p.add_argument("--" + name, type=Path)
    p.add_argument("--output", type=Path, required=True)
    p.add_argument("--preflight", action="store_true")
    p.add_argument("--label-output-seal", type=Path)
    p.add_argument("--pre-output-certificate", type=Path)
    p.add_argument("--reference-configuration", type=Path)
    p.add_argument("--archive-manifest", type=Path)
    args = p.parse_args()
    if args.preflight:
        if not args.frame or not args.design:
            p.error("--preflight requires --frame and --design")
        report = precision_preflight(
            json.loads(args.frame.read_text(encoding="utf-8")),
            json.loads(args.design.read_text(encoding="utf-8")),
        )
        args.output.write_text(json.dumps(report, indent=2, ensure_ascii=False) + "\n")
        print("wrote outcome-free probability-audit precision preflight")
        return
    required = {
        "--frame": args.frame,
        "--design": args.design,
        "--exports": args.exports,
        "--reference": args.reference,
        "--human-log": args.human_log,
        "--lambdas": args.lambdas,
    }
    missing = [name for name, value in required.items() if value is None]
    if missing:
        p.error("analysis requires " + ", ".join(missing))
    values = [json.loads(getattr(args, name.replace('-', '_')).read_text()) for name in ("frame","design","exports","reference","human-log","lambdas")]
    output_bytes = None
    if args.label_output_seal:
        sealed_required = {
            "--pre-output-certificate": args.pre_output_certificate,
            "--reference-configuration": args.reference_configuration,
            "--archive-manifest": args.archive_manifest,
        }
        missing = [name for name, value in sealed_required.items() if value is None]
        if missing:
            p.error("sealed analysis requires " + ", ".join(missing))
        parent = json.loads(args.pre_output_certificate.read_text(encoding="utf-8"))
        seal = json.loads(args.label_output_seal.read_text(encoding="utf-8"))
        output_bytes = validate_sealed_analysis_inputs(
            values[0], values[1], values[2], values[3], values[4], parent, seal,
            args.reference_configuration, args.archive_manifest, Path(__file__).resolve().parents[1],
        )
    report = evaluate(*values, output_bytes=output_bytes)
    if args.label_output_seal:
        report["labelOutputSealSHA256"] = certificate_identity(seal)
        report["evidenceMaturity"] = (
            "sealedDevelopment" if seal.get("purpose") == "developmentLimitedAudit" else "sealedConfirmatory"
        )
    args.output.write_text(json.dumps(report, indent=2, ensure_ascii=False) + "\n")
    print("probability audit is inconclusive for legacy release gates")


if __name__ == "__main__":
    main()
