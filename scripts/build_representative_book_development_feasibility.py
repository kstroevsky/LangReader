#!/usr/bin/env python3
"""Development-only transition, split-support, and audit-feasibility diagnostics.

Reads only a previously frozen development frame and its scheduled outputs.
Synthetic outcomes are never stored as reviewer labels or release evidence.
The private output can contain work-family and document-level counts.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import math
from collections import Counter, defaultdict
from fractions import Fraction
from pathlib import Path
from statistics import NormalDist

from analyze_representative_book_probability_audit import (
    RESIDUALS,
    _correctness,
    _deterministic_difference,
    _load_predictions,
    capture_scheduled_outputs,
    captured_output,
    joint_region,
    precision_preflight,
)
from build_representative_book_development_automated_report import build_report, validate_report_inputs
from build_representative_book_probability_audit import make_design
from representative_book_lexical_identity import lexical_key
from representative_book_probability_audit_contract import MODES, digest

CONTRASTS = (("A-requested", "B-requested"), ("B-requested", "C-automatic"))
MIN_EVALUABLE_SPLIT_EVENTS = 250
SPLIT_PRECISION_MINIMUM = Fraction(98, 100)
SPLIT_WILSON_LOWER_MINIMUM = 0.95
SPLIT_EVALUABILITY_ASSUMPTIONS = (Fraction(1), Fraction(49, 50), Fraction(9, 10), Fraction(4, 5))


def _wilson_lower(correct: int, total: int) -> float:
    if not 0 <= correct <= total or total == 0:
        raise ValueError("Wilson interval requires a nonempty count and feasible successes")
    z = NormalDist().inv_cdf(0.975)
    proportion = correct / total
    correction = z * z / total
    return (
        proportion + correction / 2
        - z * math.sqrt(proportion * (1 - proportion) / total + correction / (4 * total))
    ) / (1 + correction)


def _split_claim_preflight(emitted: int) -> dict:
    """Hypothetical support/precision arithmetic, without correctness or evaluability labels."""
    if emitted < 0:
        raise ValueError("negative emitted split-event count")
    evaluable_examples = {}
    for count in (250, 300, 400):
        required = next(
            correct for correct in range(count + 1)
            if Fraction(correct, count) >= SPLIT_PRECISION_MINIMUM
            and _wilson_lower(correct, count) >= SPLIT_WILSON_LOWER_MINIMUM
        )
        evaluable_examples[str(count)] = {
            "minimumCorrectAmongEvaluable": required,
            "maximumIncorrectAmongEvaluable": count - required,
            "wilsonLowerAtMinimum": _wilson_lower(required, count),
        }
    scenarios = {}
    for fraction in SPLIT_EVALUABILITY_ASSUMPTIONS:
        minimum_emitted = math.ceil(Fraction(MIN_EVALUABLE_SPLIT_EVENTS) / fraction)
        scenarios[f"{fraction.numerator}/{fraction.denominator}"] = {
            "hypotheticalEvaluabilityFraction": float(fraction),
            "minimumEmittedFor250Evaluable": minimum_emitted,
            "additionalEmittedAboveCurrent": max(0, minimum_emitted - emitted),
            "bestPossibleAllEventPrecisionAtRate": float(fraction),
            "allEvent98PercentGateFeasibleAtRate": fraction >= SPLIT_PRECISION_MINIMUM,
        }
    return {
        "status": "hypotheticalNoHumanLabels",
        "minimumEvaluable": MIN_EVALUABLE_SPLIT_EVENTS,
        "precisionThreshold": float(SPLIT_PRECISION_MINIMUM),
        "twoSidedWilson95LowerThreshold": SPLIT_WILSON_LOWER_MINIMUM,
        "evaluableSampleSizeExamples": evaluable_examples,
        "evaluabilityAssumptions": scenarios,
    }


def _mass_summary(item_ids: list[str], population: dict[str, dict]) -> dict:
    counts = Counter()
    pooled = defaultdict(Fraction)
    language_mass = defaultdict(lambda: defaultdict(Fraction))
    for item_id in item_ids:
        row = population[item_id]
        counts[row["language"]] += 1
        pooled[row["language"]] += Fraction(row["w"])
        language_mass[row["language"]]["selected"] += Fraction(row["q"])
    return {
        "occurrenceCount": len(item_ids),
        "occurrencesByLanguage": dict(sorted(counts.items())),
        "pooledEqualWorkMass": float(sum(pooled.values())),
        "languageEqualWorkMass": {
            lang: float(values["selected"]) for lang, values in sorted(language_mass.items())
        },
    }


def _possible_differences(left: dict, right: dict) -> tuple[int, ...] | None:
    """Feasible right-minus-left supportable-yield differences, without gold."""
    if "unavailable" in (left["status"], right["status"]):
        return None
    known = _deterministic_difference(left, right)
    if known is not None:
        return (known,)
    if left["status"] == "unique" and right["status"] == "unique":
        return (-1, 0, 1)
    if left["status"] == "unique":
        return (-1, 0)
    if right["status"] == "unique":
        return (0, 1)
    raise ValueError("unexpected non-resolution contrast")


def _weighted_bounds(
    ids: list[str], population: dict[str, dict], predictions: dict,
    left_mode: str, right_mode: str,
) -> dict:
    """Outcome-free bounds on the fixed-frame difference, conditional on a valid run."""
    low = high = Fraction()
    per_language = defaultdict(lambda: [Fraction(), Fraction()])
    uncertain = 0
    unavailable = 0
    for item_id in ids:
        row = population[item_id]
        possible = _possible_differences(
            predictions[item_id][left_mode], predictions[item_id][right_mode]
        )
        if possible is None:
            unavailable += 1
            continue
        uncertain += len(possible) > 1
        low += Fraction(row["w"]) * min(possible)
        high += Fraction(row["w"]) * max(possible)
        per_language[row["language"]][0] += Fraction(row["q"]) * min(possible)
        per_language[row["language"]][1] += Fraction(row["q"]) * max(possible)
    return {
        "rightMinusLeftPooledBounds": [float(low), float(high)] if not unavailable else None,
        "rightMinusLeftLanguageBounds": {
            lang: [float(x) for x in bound] for lang, bound in sorted(per_language.items())
        } if not unavailable else None,
        "goldDependentOccurrences": uncertain,
        "unavailableOccurrences": unavailable,
    }


def _synthetic_difference(possible: tuple[int, ...], item_id: str, scenario: str) -> int:
    if scenario == "favorLeft":
        return min(possible)
    if scenario == "favorRight":
        return max(possible)
    if scenario == "mixed":
        index = int(hashlib.sha256(("synthetic-mixed-v1|" + item_id).encode()).hexdigest(), 16)
        return possible[index % len(possible)]
    raise ValueError("unknown synthetic scenario")


def _synthetic_precision(design: dict, predictions: dict) -> dict:
    """Exact registered CP intervals on fabricated, structurally feasible outcomes."""
    by_language = {
        language: [row for row in design["population"] if row["language"] == language]
        for language in ("en", "de")
    }
    draws = {
        language: [row for row in design["draws"] if row["language"] == language]
        for language in ("en", "de")
    }
    result = {}
    for left_mode, right_mode in CONTRASTS:
        contrast = f"{left_mode}->{right_mode}"
        result[contrast] = {}
        for scenario in ("favorLeft", "favorRight", "mixed", "mixed20PercentUnknown"):
            language_results = {}
            pooled_lower = pooled_upper = 0.0
            for language in ("en", "de"):
                population = by_language[language]
                if not population or not draws[language]:
                    language_results[language] = {"status": "notMeasured"}
                    continue
                possible_by_id = {
                    row["itemID"]: _possible_differences(
                        predictions[row["itemID"]][left_mode],
                        predictions[row["itemID"]][right_mode],
                    )
                    for row in population
                }
                # If every outcome follows from the checkpoint outputs, the
                # fixed-frame contrast is exact and needs no sampling interval.
                if all(value is not None and len(value) == 1 for value in possible_by_id.values()):
                    language_point = float(sum(
                        Fraction(row["q"]) * possible_by_id[row["itemID"]][0]
                        for row in population
                    ))
                    pooled_point = float(sum(
                        Fraction(row["w"]) * possible_by_id[row["itemID"]][0]
                        for row in population
                    ))
                    pooled_lower += pooled_point
                    pooled_upper += pooled_point
                    language_results[language] = {
                        "bounds": [language_point, language_point],
                        "width": 0.0,
                        "unknownDrawSlots": 0,
                        "basis": "deterministicFullFrame",
                    }
                    continue
                synthetic = {}
                for row in population:
                    item_id = row["itemID"]
                    possible = possible_by_id[item_id]
                    if possible is None:
                        synthetic[item_id] = None
                    else:
                        synthetic[item_id] = _synthetic_difference(
                            possible, item_id, "mixed" if scenario.startswith("mixed") else scenario
                        )
                observed = {
                    row["itemID"]: synthetic[row["itemID"]] for row in draws[language]
                }
                if scenario == "mixed20PercentUnknown":
                    for item_id in observed:
                        possible = possible_by_id[item_id]
                        # A known deterministic difference needs no reviewer response.
                        if possible is not None and len(possible) > 1 and (
                            int(hashlib.sha256(("synthetic-unknown-v1|" + item_id).encode()).hexdigest(), 16) % 5
                        ) == 0:
                            observed[item_id] = None
                lam = design["registeredLambdas"][contrast][language]
                if lam != 0:
                    raise ValueError("synthetic feasibility currently requires the registered zero-reference lambda")
                region = joint_region(
                    population, draws[language], observed, design["cellAlpha"],
                    (-1, 0, 1),
                )
                pool_bounds = region["pooledResidualBounds"]
                lang_bounds = region["languageResidualBounds"]
                pooled_lower += pool_bounds[0]
                pooled_upper += pool_bounds[1]
                language_results[language] = {
                    "bounds": [max(-1, lang_bounds[0]), min(1, lang_bounds[1])],
                    "width": min(1, lang_bounds[1]) - max(-1, lang_bounds[0]),
                    "unknownDrawSlots": region["unknownDrawSlots"],
                    "basis": "syntheticJointCP",
                    "syntheticFullFrameDifference": region["censusLanguageResidual"]
                    if scenario != "mixed20PercentUnknown" else None,
                }
            bounds = [max(-1, pooled_lower), min(1, pooled_upper)]
            result[contrast][scenario] = {
                "pooledBounds": bounds,
                "pooledWidth": bounds[1] - bounds[0],
                "languages": language_results,
            }
    return result


def _lambda_one_synthetic_precision(
    frame: dict, design: dict, reference: dict, predictions: dict
) -> dict:
    """Separate hypothetical binary-reference design on the same frozen draws.

    The registered lambda-zero design and its feasibility artifact are untouched.
    Invented outcomes are used only for precision sensitivity, never as labels.
    """
    hypothetical_lambdas = {
        f"{left}->{right}": {"en": 1, "de": 1}
        for left, right in CONTRASTS
    }
    candidate = make_design(
        frame,
        seed=design["seed"],
        quotas=design["quotas"],
        diagnostic_ids=design["diagnosticIDs"],
        time_limit_person_seconds=design["timeLimitPersonSeconds"],
        forecast_seconds_per_judgment=design["reviewBudget"]["forecastSecondsPerJudgment"],
        adjudication_reserve_seconds=design["reviewBudget"]["adjudicationReserveSeconds"],
        lambdas=hypothetical_lambdas,
    )
    if (candidate["population"] != design["population"]
            or candidate["draws"] != design["draws"]
            or candidate["reviewOrder"] != design["reviewOrder"]):
        raise ValueError("hypothetical reference design changed the frozen sample")

    reference_items = {
        item["itemID"]: item
        for document in reference["documents"]
        for item in document["items"]
    }
    documents = {document["documentID"]: document for document in frame["documents"]}
    by_language = {
        language: [row for row in design["population"] if row["language"] == language]
        for language in ("en", "de")
    }
    draws = {
        language: [row for row in design["draws"] if row["language"] == language]
        for language in ("en", "de")
    }
    result = {}
    for left, right in CONTRASTS:
        contrast = f"{left}->{right}"
        result[contrast] = {}
        for scenario in ("favorLeft", "favorRight", "mixed", "mixed20PercentUnknown"):
            languages = {}
            pooled_low = pooled_high = 0.0
            for language in ("en", "de"):
                population = by_language[language]
                if not population or not draws[language]:
                    languages[language] = {"status": "notMeasured"}
                    continue
                outcomes = {}
                proxy = {}
                fully_determined = True
                for row in population:
                    item_id = row["itemID"]
                    possibilities = _possible_differences(
                        predictions[item_id][left], predictions[item_id][right]
                    )
                    fully_determined = (
                        fully_determined and possibilities is not None
                        and len(possibilities) == 1
                    )
                    outcomes[item_id] = (
                        None if possibilities is None else _synthetic_difference(
                            possibilities, item_id,
                            "mixed" if scenario.startswith("mixed") else scenario,
                        )
                    )
                    machine = reference_items[item_id]
                    mapped_key = (
                        lexical_key(
                            documents[row["documentID"]]["language"],
                            machine["mappedLemma"], machine["mappedPOS"],
                        )
                        if machine["alignment"] == "exactUnique" else None
                    )
                    proxy[item_id] = (
                        _correctness(predictions[item_id][right], mapped_key)
                        - _correctness(predictions[item_id][left], mapped_key)
                        if mapped_key is not None else 0
                    )
                if fully_determined:
                    language_point = float(sum(
                        Fraction(row["q"]) * outcomes[row["itemID"]]
                        for row in population
                    ))
                    pooled_point = float(sum(
                        Fraction(row["w"]) * outcomes[row["itemID"]]
                        for row in population
                    ))
                    pooled_low += pooled_point
                    pooled_high += pooled_point
                    languages[language] = {
                        "bounds": [language_point, language_point],
                        "proxyTerm": float(sum(
                            Fraction(row["q"]) * proxy[row["itemID"]]
                            for row in population
                        )),
                        "unknownDrawSlots": 0,
                        "basis": "deterministicFullFrame",
                    }
                    continue
                sampled = {draw["itemID"]: outcomes[draw["itemID"]] for draw in draws[language]}
                if scenario == "mixed20PercentUnknown":
                    for item_id in sampled:
                        possibilities = _possible_differences(
                            predictions[item_id][left], predictions[item_id][right]
                        )
                        if possibilities is not None and len(possibilities) > 1 and (
                            int(hashlib.sha256(("synthetic-unknown-v1|" + item_id).encode()).hexdigest(), 16) % 5
                        ) == 0:
                            sampled[item_id] = None
                residual = {
                    item_id: None if outcome is None else outcome - proxy[item_id]
                    for item_id, outcome in sampled.items()
                }
                region = joint_region(
                    population, draws[language], residual,
                    candidate["cellAlpha"], RESIDUALS,
                )
                language_proxy = float(sum(
                    Fraction(row["q"]) * proxy[row["itemID"]] for row in population
                ))
                pooled_proxy = float(sum(
                    Fraction(row["w"]) * proxy[row["itemID"]] for row in population
                ))
                low, high = region["pooledResidualBounds"]
                pooled_low += pooled_proxy + low
                pooled_high += pooled_proxy + high
                lang_low, lang_high = region["languageResidualBounds"]
                languages[language] = {
                    "bounds": [max(-1.0, language_proxy + lang_low),
                               min(1.0, language_proxy + lang_high)],
                    "proxyTerm": language_proxy,
                    "unknownDrawSlots": region["unknownDrawSlots"],
                    "basis": "hypotheticalBinaryProxyJointCP",
                }
            bounds = [max(-1.0, pooled_low), min(1.0, pooled_high)]
            result[contrast][scenario] = {
                "pooledBounds": bounds,
                "pooledWidth": bounds[1] - bounds[0],
                "languages": languages,
            }

    artifact = {
        "artifactKind": "hypotheticalLambdaOneDevelopmentSensitivity",
        "role": "development",
        "humanGoldUsed": False,
        "releaseEvidenceAuthorized": False,
        "syntheticScenarioPolicy": "deterministic-feasible-extremes-and-hash-mixed-v1",
        "syntheticScenarioCountPerContrast": 4,
        "monteCarloTrialCount": 0,
        "monteCarloUncertainty": None,
        "registeredDesignSeed": design["seed"],
        "frameSHA256": frame["frameSHA256"],
        "registeredAuditDesignSHA256": design["auditDesignSHA256"],
        "referenceOutputSHA256": reference["referenceOutputSHA256"],
        "hypotheticalAuditDesignSHA256": candidate["auditDesignSHA256"],
        "hypotheticalFamilyCellCount": len(candidate["simultaneousFamily"]),
        "hypotheticalCellAlpha": candidate["cellAlpha"],
        "method": "bonferroni-joint-coefficient-residual-cp-v1",
        "scenarios": result,
    }
    artifact["hypotheticalSensitivitySHA256"] = digest(artifact)
    return artifact


def _transition_diagnostics(frame: dict, design: dict, reference: dict, predictions: dict) -> dict:
    population = {row["itemID"]: row for row in design["population"]}
    by_document = {doc["documentID"]: doc for doc in frame["documents"]}
    reference_alignment = {
        item["itemID"]: item["alignment"]
        for doc in reference["documents"] for item in doc.get("items", [])
    }
    results = {}
    for left_mode, right_mode in CONTRASTS:
        contrast = f"{left_mode}->{right_mode}"
        matrix = defaultdict(list)
        change_kinds = defaultdict(list)
        by_language = defaultdict(lambda: defaultdict(list))
        by_format = defaultdict(lambda: defaultdict(list))
        by_work = defaultdict(lambda: defaultdict(list))
        by_reference_alignment = defaultdict(lambda: defaultdict(list))
        for item_id, by_mode in predictions.items():
            left = by_mode[left_mode]
            right = by_mode[right_mode]
            status = f"{left['status']}->{right['status']}"
            kind = (
                "unavailable" if "unavailable" in (left["status"], right["status"])
                else "statusChange" if left["status"] != right["status"]
                else "changedLexicalKey" if left.get("key") != right.get("key")
                else "same"
            )
            row = population[item_id]
            document = by_document[row["documentID"]]
            matrix[status].append(item_id)
            change_kinds[kind].append(item_id)
            by_language[row["language"]][kind].append(item_id)
            by_format[document["sourceFormat"]][kind].append(item_id)
            by_work[row["workFamilyID"]][kind].append(item_id)
            by_reference_alignment[reference_alignment[item_id]][kind].append(item_id)
        results[contrast] = {
            "statusTransitions": {
                name: _mass_summary(ids, population) for name, ids in sorted(matrix.items())
            },
            "changeKinds": {
                name: _mass_summary(ids, population) for name, ids in sorted(change_kinds.items())
            },
            "byLanguage": {
                lang: {name: _mass_summary(ids, population) for name, ids in sorted(kinds.items())}
                for lang, kinds in sorted(by_language.items())
            },
            "bySourceFormat": {
                fmt: {name: _mass_summary(ids, population) for name, ids in sorted(kinds.items())}
                for fmt, kinds in sorted(by_format.items())
            },
            "byWorkFamily": {
                work: {name: _mass_summary(ids, population) for name, ids in sorted(kinds.items())}
                for work, kinds in sorted(by_work.items())
            },
            "byMachineReferenceAlignment": {
                alignment: {
                    name: _mass_summary(ids, population) for name, ids in sorted(kinds.items())
                }
                for alignment, kinds in sorted(by_reference_alignment.items())
            },
            "outcomeFreeSupportableYield": _weighted_bounds(
                list(predictions), population, predictions, left_mode, right_mode
            ),
        }
    return results


def _lemma_anchor_group_observation(records: list[dict], anchor_key: str) -> dict:
    """Describe emitted group support, without duplicating Core's resolution decision."""
    contexts_by_part = defaultdict(set)
    assigned_parts = set()
    anchor_fields = anchor_key.split("|", 3)
    if (len(anchor_fields) != 4 or anchor_fields[0] != "anchor"
            or anchor_fields[2] != "lemma" or not anchor_fields[1]
            or not anchor_fields[3]):
        raise ValueError("invalid resolved-lemma group anchor")
    for record in records:
        fingerprint = record.get("contextFingerprint")
        if not isinstance(fingerprint, str) or not 1 <= len(fingerprint) <= 16 or any(
            character not in "0123456789abcdef" for character in fingerprint
        ):
            raise ValueError("invalid lemma-anchor group context fingerprint")
        analyses = record.get("analyses")
        if not isinstance(analyses, list):
            raise ValueError("invalid lemma-anchor group analyses inventory")
        parts = set()
        for analysis in analyses:
            if not isinstance(analysis, dict) or analysis.get("confidence") not in {
                "unavailable", "insufficient", "usable", "strong"
            } or analysis.get("partOfSpeech") not in {
                "noun", "verb", "adjective", "adverb", "pronoun", "determiner",
                "preposition", "conjunction", "interjection", "particle", "other", "unknown"
            }:
                raise ValueError("invalid lemma-anchor group analysis evidence")
            if (analysis["confidence"] in {"usable", "strong"}
                    and analysis["partOfSpeech"] != "unknown"):
                parts.add(analysis["partOfSpeech"])
        if len(parts) == 1:
            contexts_by_part[next(iter(parts))].add(fingerprint)
        final_key = record.get("finalLexicalKey")
        if final_key is not None:
            if record.get("assessmentIdentityPolicy") != "fullInference":
                raise ValueError("lemma-anchor group assignment lacks full inference")
            identity = final_key.split("|") if isinstance(final_key, str) else []
            if (len(identity) != 4 or identity[0] != anchor_fields[1]
                    or identity[1] != anchor_fields[3]
                    or identity[2] not in {
                        "noun", "verb", "adjective", "adverb", "pronoun", "determiner",
                        "preposition", "conjunction", "interjection", "particle", "other"
                    }):
                raise ValueError("lemma-anchor group assigned child identity mismatch")
            assigned_parts.add(identity[2])
    maximum_contexts = max((len(contexts) for contexts in contexts_by_part.values()), default=0)
    return {
        "eligiblePartCount": (
            "zero" if not contexts_by_part else "one" if len(contexts_by_part) == 1
            else "multiple"
        ),
        "maximumDistinctContextsForOnePart": (
            "zero" if maximum_contexts == 0 else "one" if maximum_contexts == 1
            else "twoOrMore"
        ),
        "hasAssignedMember": "yes" if assigned_parts else "no",
        "assignedParts": sorted(assigned_parts),
    }


def _unique_to_absent_diagnostics(
    frame: dict, design: dict, manifest: dict, predictions: dict,
    *, output_bytes: dict[str, bytes] | None = None,
) -> dict:
    """Join A→B losses to B's emitted state without treating it as a cause or gold."""
    population = {row["itemID"]: row for row in design["population"]}
    documents = {doc["documentID"]: doc for doc in frame["documents"]}
    lost_ids = {
        item_id for item_id, modes in predictions.items()
        if modes["A-requested"]["status"] == "unique"
        and modes["B-requested"]["status"] == "absent"
    }
    dimensions = {
        name: defaultdict(list) for name in (
            "resolutionState", "assessmentIdentityPolicy", "providerObservation",
            "recordMultiplicity", "language", "sourceFormat", "workFamily", "document",
            "statePolicyProvider", "analysisConfidence", "analysisConfidenceSignature",
            "usableAnalysisPOS", "statePolicyConfidence", "anchorBasis",
            "anchorBasisStateConfidence",
        )
    }
    lemma_dimensions = {
        name: defaultdict(list) for name in (
            "memberEligiblePOS", "groupEligiblePartCount",
            "groupMaximumDistinctContextsForOnePart", "groupHasAssignedMember",
            "stateAndContextSupport", "stateAndAssignedMember",
            "stateAndChildCompatibility",
        )
    }
    lemma_ids = set()
    counted = set()
    for run in manifest["runs"]:
        if run["mode"] != "B-requested" or run["status"] != "validOutput":
            continue
        document = documents[run["documentID"]]
        if document["disposition"] != "eligible":
            continue
        source = Path(run["outputPath"])
        raw = captured_output(source, output_bytes)
        if hashlib.sha256(raw).hexdigest() != run["outputSHA256"]:
            raise ValueError("unique-to-absent output checksum mismatch")
        export = json.loads(raw)
        if (export.get("sourceSHA256") != document["sourceSHA256"]
                or export.get("sampledTextSHA256") != document["sampledTextSHA256"]):
            raise ValueError("unique-to-absent output belongs to a different document")
        records = export.get("records")
        if not isinstance(records, list):
            raise ValueError("unique-to-absent output lacks an occurrence inventory")
        by_range = defaultdict(list)
        by_anchor = defaultdict(list)
        for record in records:
            if not isinstance(record, dict):
                raise ValueError("invalid unique-to-absent occurrence record")
            by_range[(record.get("sampledUnitIndex"), record.get("utf16Location"),
                      record.get("utf16Length"))].append(record)
            if isinstance(record.get("anchorKey"), str):
                by_anchor[record["anchorKey"]].append(record)
        lemma_group_cache = {}
        for occurrence in document["occurrences"]:
            item_id = occurrence["itemID"]
            if item_id not in lost_ids:
                continue
            key = (occurrence["sampledUnitIndex"], occurrence["utf16Location"],
                   occurrence["utf16Length"])
            matched = by_range.get(key, [])
            if any(record.get("surface") != occurrence["surface"] or
                   record.get("finalLexicalKey") for record in matched):
                raise ValueError("unique-to-absent records disagree with matched absence")
            if len(matched) == 1:
                record = matched[0]
                state = record.get("resolutionState") or "notEmitted"
                policy = record.get("assessmentIdentityPolicy") or "notEmitted"
                providers = record.get("providers")
                if not isinstance(providers, list) or any(
                    not isinstance(provider, str) for provider in providers
                ):
                    raise ValueError("invalid unique-to-absent provider evidence")
                provider_observation = "+".join(sorted(set(providers))) or "noneObserved"
                analyses = record.get("analyses")
                if not isinstance(analyses, list):
                    raise ValueError("invalid unique-to-absent analyses inventory")
                confidences = set()
                analysis_sources = set()
                usable_parts = set()
                for analysis in analyses:
                    if not isinstance(analysis, dict) or not isinstance(analysis.get("lemma"), str):
                        raise ValueError("invalid unique-to-absent analysis evidence")
                    confidence = analysis.get("confidence")
                    source = analysis.get("source")
                    part = analysis.get("partOfSpeech")
                    score = analysis.get("rawScore")
                    if (not isinstance(confidence, str)
                            or confidence not in {"unavailable", "insufficient", "usable", "strong"}
                            or not isinstance(source, str)
                            or source not in {"appleNaturalLanguage", "deterministicMorphology",
                                              "lexicalAttestation", "validationFixture"}
                            or not isinstance(part, str)
                            or part not in {"noun", "verb", "adjective", "adverb", "pronoun",
                                            "determiner", "preposition", "conjunction",
                                            "interjection", "particle", "other", "unknown"}
                            or (score is not None and
                                (isinstance(score, bool) or not isinstance(score, (int, float))
                                 or not math.isfinite(score)))):
                        raise ValueError("invalid unique-to-absent analysis evidence")
                    confidences.add(confidence)
                    analysis_sources.add(source)
                    if confidence in {"usable", "strong"}:
                        usable_parts.add(part)
                if set(providers) != analysis_sources or len(providers) != len(set(providers)):
                    raise ValueError("unique-to-absent providers disagree with analyses")
                anchor_key = record.get("anchorKey")
                anchor_fields = anchor_key.split("|", 3) if isinstance(anchor_key, str) else []
                if (len(anchor_fields) != 4 or anchor_fields[0] != "anchor"
                        or anchor_fields[1] != document["language"]
                        or anchor_fields[2] not in {"lemma", "surface"}
                        or not anchor_fields[3]):
                    raise ValueError("invalid unique-to-absent lexical anchor")
                anchor_basis = anchor_fields[2]
                confidence_signature = "+".join(sorted(confidences)) or "noAnalyses"
                if "strong" in confidences:
                    analysis_confidence = "strongObserved"
                elif "usable" in confidences:
                    analysis_confidence = "usableObserved"
                elif confidences == {"insufficient", "unavailable"}:
                    analysis_confidence = "mixedUnavailableInsufficient"
                elif confidences:
                    analysis_confidence = next(iter(confidences)) + "Only"
                else:
                    analysis_confidence = "noAnalyses"
                usable_pos = ("knownPOS" if usable_parts - {"unknown"} else
                              "unknownPOSOnly" if usable_parts else "noneUsable")
            else:
                state = "noRecord" if not matched else "multipleRecords"
                policy = state
                provider_observation = "notAttributable"
                analysis_confidence = state
                confidence_signature = state
                usable_pos = state
                anchor_basis = state
            attributes = {
                "resolutionState": state,
                "assessmentIdentityPolicy": policy,
                "providerObservation": provider_observation,
                "analysisConfidence": analysis_confidence,
                "analysisConfidenceSignature": confidence_signature,
                "usableAnalysisPOS": usable_pos,
                "anchorBasis": anchor_basis,
                "recordMultiplicity": "zero" if not matched else "one" if len(matched) == 1 else "multiple",
                "language": population[item_id]["language"],
                "sourceFormat": document["sourceFormat"],
                "workFamily": document["workFamilyID"],
                "document": document["documentID"],
                "statePolicyProvider": f"{state}|{policy}|{provider_observation}",
                "statePolicyConfidence": f"{state}|{policy}|{analysis_confidence}",
                "anchorBasisStateConfidence": f"{anchor_basis}|{state}|{analysis_confidence}",
            }
            for name, value in attributes.items():
                dimensions[name][value].append(item_id)
            if anchor_basis == "lemma":
                if anchor_key not in lemma_group_cache:
                    lemma_group_cache[anchor_key] = _lemma_anchor_group_observation(
                        by_anchor[anchor_key], anchor_key
                    )
                observation = lemma_group_cache[anchor_key]
                known_parts = usable_parts - {"unknown"}
                member_pos = (
                    "none" if not known_parts else "one" if len(known_parts) == 1
                    else "conflicting"
                )
                selected_parts = set(observation["assignedParts"])
                if not selected_parts:
                    compatibility = "noAssignedChild"
                else:
                    if ((state == "resolvedSingle" and len(selected_parts) != 1)
                            or (state == "resolvedSplit" and len(selected_parts) < 2)
                            or state not in {"resolvedSingle", "resolvedSplit"}):
                        raise ValueError("lemma-anchor group resolved state disagrees with children")
                    if not known_parts:
                        compatibility = "noUsableKnownPOS"
                    elif len(known_parts) > 1:
                        compatibility = "conflictingUsableKnownPOS"
                    elif known_parts.isdisjoint(selected_parts):
                        compatibility = "singleUsablePOSUnsupportedByChildren"
                    else:
                        compatibility = "singleUsablePOSMatchesChild"
                lemma_attributes = {
                    "memberEligiblePOS": member_pos,
                    "groupEligiblePartCount": observation["eligiblePartCount"],
                    "groupMaximumDistinctContextsForOnePart": (
                        observation["maximumDistinctContextsForOnePart"]
                    ),
                    "groupHasAssignedMember": observation["hasAssignedMember"],
                    "stateAndContextSupport": (
                        f"{state}|{observation['maximumDistinctContextsForOnePart']}"
                    ),
                    "stateAndAssignedMember": f"{state}|{observation['hasAssignedMember']}",
                    "stateAndChildCompatibility": f"{state}|{compatibility}",
                }
                for name, value in lemma_attributes.items():
                    lemma_dimensions[name][value].append(item_id)
                lemma_ids.add(item_id)
            counted.add(item_id)
    if counted != lost_ids:
        raise ValueError("unique-to-absent loss inventory does not cover eligible outputs")
    return {
        "transition": "A-requested->B-requested",
        "status": "machineObservationOnly",
        "total": _mass_summary(sorted(lost_ids), population),
        "breakdowns": {
            name: {
                label: _mass_summary(ids, population) for label, ids in sorted(groups.items())
            }
            for name, groups in dimensions.items()
        },
        "resolvedLemmaAnchorLosses": {
            "total": _mass_summary(sorted(lemma_ids), population),
            "breakdowns": {
                name: {
                    label: _mass_summary(ids, population)
                    for label, ids in sorted(groups.items())
                }
                for name, groups in lemma_dimensions.items()
            },
        },
        "providerAvailabilityEstablished": False,
        "causalReasonEstablished": False,
        "authorDependencyGroupsEstablished": False,
    }


def _abstention_diagnostics(frame: dict, design: dict, predictions: dict) -> dict:
    population = {row["itemID"]: row for row in design["population"]}
    docs = {doc["documentID"]: doc for doc in frame["documents"]}
    result = {}
    for mode in MODES:
        buckets = defaultdict(lambda: defaultdict(list))
        for item_id, by_mode in predictions.items():
            row = population[item_id]
            status = by_mode[mode]["status"]
            buckets[("language", row["language"])][status].append(item_id)
            buckets[("format", docs[row["documentID"]]["sourceFormat"])][status].append(item_id)
            buckets[("work", row["workFamilyID"])][status].append(item_id)
        result[mode] = {}
        for dimension in ("language", "format", "work"):
            result[mode][f"by{dimension.title()}"] = {
                label: {s: _mass_summary(ids, population) for s, ids in sorted(statuses.items())}
                for (kind, label), statuses in sorted(buckets.items())
                if kind == dimension
            }
    return result


def _split_event_diagnostics(
    frame: dict, manifest: dict, *, output_bytes: dict[str, bytes] | None = None,
) -> dict:
    documents = {doc["documentID"]: doc for doc in frame["documents"]}
    result = {}
    mode_signatures = {}
    for mode in MODES:
        per_document = Counter()
        per_work = Counter()
        per_language = Counter()
        per_format = Counter()
        per_source_unit_kind = Counter()
        per_provider_set = Counter()
        states = Counter()
        event_member_sizes = []
        signatures = set()
        # Physical IDs are scoped to one sampled bundle. Multiple disjoint
        # bundles of a document can contain the same local physical ID.
        seen_source_occurrences = set()
        overlapping_support_count = 0
        events_with_shared_support = 0
        for run in manifest["runs"]:
            if run["mode"] != mode or run["status"] not in {"validOutput", "undetermined"}:
                continue
            path = Path(run["outputPath"])
            raw = captured_output(path, output_bytes)
            if hashlib.sha256(raw).hexdigest() != run["outputSHA256"]:
                raise ValueError("split-event output checksum mismatch")
            export = json.loads(raw)
            events = export.get("splitEvents")
            if not isinstance(events, list):
                raise ValueError("invalid split-event array")
            records = export.get("records")
            if not isinstance(records, list):
                raise ValueError("split-event output has invalid occurrence inventory")
            if mode == "A-requested":
                # Historical A can assign several POS keys to one physical
                # occurrence. It has no reconciliation split events.
                if events:
                    raise ValueError("checkpoint A unexpectedly emitted split events")
                continue
            sampled_units = export.get("sampledUnitNumbers")
            if (not isinstance(sampled_units, list) or not sampled_units
                    or any(type(unit) is not int or unit < 0 for unit in sampled_units)
                    or len(set(sampled_units)) != len(sampled_units)):
                raise ValueError("split-event output has invalid sampled source units")
            occurrences = {}
            for record in records:
                if not isinstance(record, dict) or not isinstance(record.get("physicalOccurrenceID"), str):
                    raise ValueError("split-event output has invalid physical occurrence identity")
                physical_id = record["physicalOccurrenceID"]
                if not physical_id or physical_id in occurrences:
                    raise ValueError("split-event output has duplicate physical occurrence identity")
                occurrences[physical_id] = record
            seen = set()
            for event in events:
                if not isinstance(event, dict):
                    raise ValueError("invalid split event")
                decision_id = event.get("decisionID")
                members = event.get("memberPhysicalOccurrenceIDs")
                if not isinstance(decision_id, str) or not decision_id or decision_id in seen:
                    raise ValueError("duplicate or invalid split decision identity")
                if not isinstance(members, list) or not members or any(
                    not isinstance(member, str) or not member for member in members
                ) or len(members) != len(set(members)):
                    raise ValueError("split event has invalid membership")
                state = event.get("resolutionState")
                if state != "resolvedSplit":
                    raise ValueError("split event has invalid resolution state")
                anchor = event.get("anchorKey")
                children = event.get("children")
                residuals = event.get("residualPhysicalOccurrenceIDs")
                if not isinstance(anchor, str) or not anchor or not isinstance(children, list) \
                        or len(children) < 2 or not isinstance(residuals, list):
                    raise ValueError("split event has invalid partition")
                if not set(members) <= occurrences.keys():
                    raise ValueError("split event references missing physical occurrence")
                if any(occurrences[member].get("anchorKey") != anchor for member in members):
                    raise ValueError("split event member belongs to another anchor")
                stable_members = {}
                for member in members:
                    occurrence = occurrences[member]
                    unit = occurrence.get("sourceUnitNumber")
                    location = occurrence.get("utf16Location")
                    length = occurrence.get("utf16Length")
                    if (type(unit) is not int or unit < 0
                            or type(location) is not int or location < 0
                            or type(length) is not int or length <= 0):
                        raise ValueError("split event member lacks stable source occurrence identity")
                    sampled_index = occurrence.get("sampledUnitIndex")
                    if (type(sampled_index) is not int or not 0 <= sampled_index < len(sampled_units)
                            or sampled_units[sampled_index] != unit):
                        raise ValueError("split event member contradicts sampled source-unit mapping")
                    stable_members[member] = (run["documentID"], unit, location, length)
                if len(set(stable_members.values())) != len(members):
                    raise ValueError("split event has duplicate stable source occurrence identity")
                assignments = []
                child_keys = set()
                for child in children:
                    if not isinstance(child, dict) or not isinstance(child.get("lexicalKey"), str) \
                            or not child["lexicalKey"] or child["lexicalKey"] in child_keys:
                        raise ValueError("split event has invalid child identity")
                    child_keys.add(child["lexicalKey"])
                    child_members = child.get("assignedPhysicalOccurrenceIDs")
                    if not isinstance(child_members, list) or not child_members:
                        raise ValueError("split event has invalid child assignment")
                    assignments.extend(child_members)
                    if any(not isinstance(member, str) or member not in occurrences for member in child_members):
                        raise ValueError("split event child references missing physical occurrence")
                    if any(occurrences[member].get("finalLexicalKey") != child["lexicalKey"]
                           or occurrences[member].get("assessmentIdentityPolicy") != "fullInference"
                           or occurrences[member].get("resolutionState") != state
                           for member in child_members):
                        raise ValueError("split event child disagrees with occurrence assignment")
                if any(not isinstance(member, str) or member not in occurrences for member in residuals):
                    raise ValueError("split event residual references missing physical occurrence")
                if len(assignments + residuals) != len(set(assignments + residuals)) \
                        or set(assignments + residuals) != set(members):
                    raise ValueError("split event partition does not cover membership exactly")
                if any(occurrences[member].get("finalLexicalKey") is not None
                       or occurrences[member].get("assessmentIdentityPolicy") != "directEvidenceOnly"
                       or occurrences[member].get("resolutionState") != state
                       for member in residuals):
                    raise ValueError("split event residual disagrees with occurrence assignment")
                providers = event.get("providers")
                if not isinstance(providers, list) or any(
                    not isinstance(provider, str) or not provider for provider in providers
                ) or len(providers) != len(set(providers)):
                    raise ValueError("split event has invalid provider provenance")
                per_provider_set["+".join(sorted(providers)) or "none"] += 1
                signatures.add((
                    run["documentID"], anchor, tuple(sorted(stable_members.values())),
                    tuple(sorted((child["lexicalKey"], tuple(sorted(
                        stable_members[member] for member in child["assignedPhysicalOccurrenceIDs"])))
                                 for child in children)),
                    tuple(sorted(stable_members[member] for member in residuals)),
                ))
                source_support = set(stable_members.values())
                repeated = source_support & seen_source_occurrences
                overlapping_support_count += len(repeated)
                events_with_shared_support += bool(repeated)
                seen_source_occurrences.update(source_support)
                seen.add(decision_id)
                states[state] += 1
                event_member_sizes.append(len(members))
            doc = documents[run["documentID"]]
            per_document[run["documentID"]] += len(events)
            per_work[doc["workFamilyID"]] += len(events)
            per_language[doc["language"]] += len(events)
            per_format[doc["sourceFormat"]] += len(events)
            per_source_unit_kind[export["sourceUnitKind"]] += len(events)
        count = sum(per_document.values())
        mode_signatures[mode] = signatures
        candidate_mode = mode != "A-requested"
        active_work_counts = [v for v in per_work.values() if v]
        active_doc_counts = [v for v in per_document.values() if v]
        result[mode] = {
            "actualEmittedEvents": count,
            "maxPossibleEvaluableEvents": count,
            "minimumEvaluableEventsForClaim": (
                MIN_EVALUABLE_SPLIT_EVENTS if candidate_mode else None
            ),
            "minimumAdditionalEmittedEventsForClaim": (
                max(0, MIN_EVALUABLE_SPLIT_EVENTS - count) if candidate_mode else None
            ),
            "workFamiliesWithEvents": len(active_work_counts),
            "documentsWithEvents": len(active_doc_counts),
            "topWorkEventShare": max(active_work_counts) / count if count else None,
            "topDocumentEventShare": max(active_doc_counts) / count if count else None,
            "effectiveWorkCountFromConcentration": (
                count ** 2 / sum(x * x for x in active_work_counts) if count else 0
            ),
            "byLanguage": dict(sorted(per_language.items())),
            "bySourceFormat": dict(sorted(per_format.items())),
            "bySourceUnitKind": dict(sorted(per_source_unit_kind.items())),
            "byProviderSet": dict(sorted(per_provider_set.items())),
            "byWorkFamily": dict(sorted(per_work.items())),
            "byDocument": dict(sorted(per_document.items())),
            "resolutionStates": dict(sorted(states.items())),
            "eventMemberCountRange": [
                min(event_member_sizes), max(event_member_sizes)
            ] if event_member_sizes else None,
            "uniquePhysicalOccurrencesInEvents": len(seen_source_occurrences),
            "physicalSupportReusedAcrossEvents": overlapping_support_count,
            "eventsWithOverlappingPhysicalSupport": events_with_shared_support,
            "hypotheticalClaimPreflight": _split_claim_preflight(count) if candidate_mode else None,
            "eventPrecisionEvaluated": False,
        }
    result["crossModeComparisons"] = {
        f"{left}->{right}": {
            "sameCompleteEventPartition": len(mode_signatures[left] & mode_signatures[right]),
            "onlyInLeft": len(mode_signatures[left] - mode_signatures[right]),
            "onlyInRight": len(mode_signatures[right] - mode_signatures[left]),
        }
        for left, right in (
            ("B-requested", "C-requested"),
            ("B-requested", "C-automatic"),
            ("C-requested", "C-automatic"),
        )
    }
    return result


def build_feasibility_report(
    frame: dict, design: dict, reference: dict, manifest: dict, certificate: dict,
    *, output_bytes: dict[str, bytes] | None = None, costs: dict | None = None,
) -> dict:
    # Reuse all existing development-only custody and role checks.
    if output_bytes is None:
        validate_report_inputs(frame, design, reference, manifest, certificate)
        output_bytes = capture_scheduled_outputs(frame, manifest)
    milestone = build_report(frame, design, reference, manifest, certificate, costs, output_bytes=output_bytes)
    predictions = _load_predictions(frame, manifest, output_bytes=output_bytes)
    transitions = _transition_diagnostics(frame, design, reference, predictions)
    loss_attribution = _unique_to_absent_diagnostics(frame, design, manifest, predictions, output_bytes=output_bytes)
    abstentions = _abstention_diagnostics(frame, design, predictions)
    event_support = _split_event_diagnostics(frame, manifest, output_bytes=output_bytes)
    precision = precision_preflight(frame, design)
    synthetic = _synthetic_precision(design, predictions)
    first_pass = len(design["reviewOrder"])
    second_pass = math.ceil(first_pass * Fraction(design["secondReview"]["fraction"]))
    report = {
        "schemaVersion": 1,
        "artifactKind": "developmentMachineFeasibility",
        "role": "development",
        "status": "provisionalMachineOnly",
        "humanGoldUsed": False,
        "releaseEvidenceAuthorized": False,
        "frameSHA256": frame["frameSHA256"],
        "auditDesignSHA256": design["auditDesignSHA256"],
        "referenceOutputSHA256": reference["referenceOutputSHA256"],
        "scheduledRunManifestSHA256": manifest["scheduledRunManifestSHA256"],
        "preOutputCertificateSHA256": milestone["preOutputCertificateSHA256"],
        "developmentAutomatedMilestoneSHA256": milestone["developmentAutomatedMilestoneSHA256"],
        "transitions": transitions,
        "uniqueToAbsentExportObservations": loss_attribution,
        "abstentions": abstentions,
        "splitEventSupport": event_support,
        "perfectZeroResidualPreflight": precision,
        "syntheticSensitivity": synthetic,
        "reviewReadiness": {
            "budgetStatus": design["reviewBudget"]["status"],
            "probabilityDrawSlots": len(design["draws"]),
            "uniqueFirstPassItems": first_pass,
            "diagnosticItemsCurrentlySelected": len(design["diagnosticIDs"]),
            "minimumPlannedSecondReviewSlots": second_pass,
            "minimumProbabilityJudgmentsIncludingSecondReview": first_pass + second_pass,
            "maximumActivePersonSeconds": design["timeLimitPersonSeconds"],
            "forecastSecondsPerJudgment": design["reviewBudget"]["forecastSecondsPerJudgment"],
            "adjudicationReserveSeconds": design["reviewBudget"]["adjudicationReserveSeconds"],
            "humanQualificationAndCalibrationVerified": False,
            "blindReviewWorkflowImplemented": True,
            "humanReviewAuthorizedByCertificate": "humanProbabilityReview" in certificate["actionAuthorization"],
        },
        "limitations": [
            "Fixed development ordinary-occurrence frame; no confirmatory sources were inspected.",
            "Machine transition and split-event counts are not human-validated accuracy or safety results.",
            "Emitted B state and provider observations do not establish why an A assignment disappeared.",
            "Split events arise from scheduled exports; their membership and evaluability await human review.",
            "Synthetic feasibility scenarios use invented numeric correctness, never machine references as gold.",
            "The outcome difference is right minus left; alignment groupings describe machine coverage only.",
            "Exact CP interval projections are conditional on correct labels and the frozen design.",
            "Review quality, active-person timing, event precision, and release prerequisites remain unverified.",
        ],
    }
    report["developmentMachineFeasibilitySHA256"] = digest(report)
    return report


def main() -> None:
    parser = argparse.ArgumentParser()
    for name in ("frame", "design", "reference", "scheduled-run-manifest", "pre-output-certificate"):
        parser.add_argument("--" + name, type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--lambda-one-output", type=Path,
                        help="separate private hypothetical binary-reference sensitivity")
    args = parser.parse_args()
    if args.lambda_one_output and args.lambda_one_output.resolve() == args.output.resolve():
        parser.error("hypothetical sensitivity must have a separate output path")
    load = lambda path: json.loads(path.read_text(encoding="utf-8"))
    frame = load(args.frame)
    design = load(args.design)
    reference = load(args.reference)
    manifest = load(args.scheduled_run_manifest)
    certificate = load(args.pre_output_certificate)
    validate_report_inputs(frame, design, reference, manifest, certificate)
    output_bytes = capture_scheduled_outputs(frame, manifest)
    report = build_feasibility_report(
        frame, design, reference, manifest, certificate, output_bytes=output_bytes,
    )
    hypothetical = (
        _lambda_one_synthetic_precision(
            frame, design, reference, _load_predictions(frame, manifest, output_bytes=output_bytes)
        )
        if args.lambda_one_output else None
    )
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(
        json.dumps(report, ensure_ascii=False, sort_keys=True, indent=2) + "\n",
        encoding="utf-8",
    )
    if hypothetical is not None:
        args.lambda_one_output.parent.mkdir(parents=True, exist_ok=True)
        args.lambda_one_output.write_text(
            json.dumps(hypothetical, ensure_ascii=False, sort_keys=True, indent=2) + "\n",
            encoding="utf-8",
        )
        print(f"wrote private hypothetical binary sensitivity: {args.lambda_one_output}")
    print(f"wrote private machine-only development feasibility: {args.output}")


if __name__ == "__main__":
    main()
