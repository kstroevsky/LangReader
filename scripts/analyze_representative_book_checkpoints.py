#!/usr/bin/env python3
from __future__ import annotations

import argparse
import hashlib
import json
import math
import random
import unicodedata
from collections import defaultdict
from itertools import combinations
from pathlib import Path

from representative_book_annotation_contract import resolve_occurrence_annotation


RUNS = {
    "A-requested": ("A", "requested"),
    "B-requested": ("B", "requested"),
    "C-requested": ("C", "requested"),
    "C-automatic": ("C", "automatic"),
}
RUN_IDS = tuple(RUNS)
BOOTSTRAP_METRICS = (
    "correctOutputYield",
    "usefulResolvedCoverage",
    "incorrectResolvedBurden",
    "abstentionRate",
    "missingOutputRate",
    "jointLemmaPartOfSpeechAccuracyWhenResolved",
    "b3Precision",
    "b3Recall",
    "b3F1",
    "falseSplitPairRate",
    "falseMergePairRate",
    "predictedMergeImpurity",
    "collisionAffectedOccurrenceRate",
)
NATURAL_ENDPOINT_IDS_BY_PANEL = {
    "representative": {
        "adr0001-b3-precision-benefit",
        "adr0001-b3-recall-benefit",
        "adr0001-false-merge-noninferiority",
        "adr0001-false-split-noninferiority",
    },
    "ordinaryOccurrence": {
        "split-decision-precision",
        "split-decision-wilson-lower",
        "false-merge-noninferiority",
        "predicted-merge-impurity",
        "collision-affected-occurrence-rate",
        "useful-coverage",
        "correct-output-yield-loss",
        "direct-evidence-burden",
        "c-automatic-quality-noninferiority",
        "a-to-c-automatic-net-benefit",
    },
}
HIGHER_IS_BETTER_METRICS = {
    "correctOutputYield",
    "usefulResolvedCoverage",
    "jointLemmaPartOfSpeechAccuracyWhenResolved",
    "b3Precision",
    "b3Recall",
    "b3F1",
}
LOWER_IS_BETTER_METRICS = set(BOOTSTRAP_METRICS) - HIGHER_IS_BETTER_METRICS


def sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def ratio(numerator: int, denominator: int) -> float | None:
    return numerator / denominator if denominator else None


def ratio_zero(numerator: int, denominator: int) -> float:
    return numerator / denominator if denominator else 0.0


def wilson95(successes: int, total: int) -> dict | None:
    if total <= 0:
        return None
    z = 1.959963984540054
    p = successes / total
    denominator = 1 + z * z / total
    center = (p + z * z / (2 * total)) / denominator
    radius = z * math.sqrt(p * (1 - p) / total + z * z / (4 * total * total)) / denominator
    return {
        "lowerBound": max(0.0, center - radius),
        "upperBound": min(1.0, center + radius),
    }


def percentile(values: list[float], probability: float) -> float:
    if not values:
        raise ValueError("cannot compute percentile of an empty sample")
    ordered = sorted(values)
    if len(ordered) == 1:
        return ordered[0]
    position = probability * (len(ordered) - 1)
    lower = int(math.floor(position))
    upper = int(math.ceil(position))
    if lower == upper:
        return ordered[lower]
    weight = position - lower
    return ordered[lower] * (1 - weight) + ordered[upper] * weight


def canonical_lemma(value: str) -> str:
    return unicodedata.normalize("NFC", value.strip()).lower()


def escape_key_component(value: str) -> str:
    return value.replace("%", "%25").replace("|", "%7C")


def lexical_key(language: str, lemma: str, part_of_speech: str) -> str:
    return "|".join(
        escape_key_component(value)
        for value in (language.lower(), canonical_lemma(lemma), part_of_speech, "")
    )


def physical_occurrence_id(occurrence: dict) -> str:
    return (
        f"u{occurrence['sampledUnitIndex']}:"
        f"{occurrence['utf16Location']}:{occurrence['utf16Length']}"
    )


def prediction_for(rows: list[dict], expected_surface: str) -> dict:
    if rows and not any(row.get("surface") == expected_surface for row in rows):
        raise ValueError("checkpoint output surface does not match frozen gold occurrence range")
    keys = sorted(
        {
            row["finalLexicalKey"]
            for row in rows
            if isinstance(row.get("finalLexicalKey"), str) and row["finalLexicalKey"]
        }
    )
    states = sorted(
        {
            row["resolutionState"]
            for row in rows
            if isinstance(row.get("resolutionState"), str) and row["resolutionState"]
        }
    )
    routed = sorted(
        {
            row["routedLanguage"]
            for row in rows
            if isinstance(row.get("routedLanguage"), str) and row["routedLanguage"]
        }
    )
    detected = sorted(
        {
            row["detectedLanguage"]
            for row in rows
            if isinstance(row.get("detectedLanguage"), str) and row["detectedLanguage"]
        }
    )
    providers = sorted(
        {
            provider
            for row in rows
            for provider in row.get("providers", [])
            if isinstance(provider, str)
        }
    )
    policies = sorted(
        {
            row["assessmentIdentityPolicy"]
            for row in rows
            if isinstance(row.get("assessmentIdentityPolicy"), str)
            and row["assessmentIdentityPolicy"]
        }
    )
    return {
        "predictedLexicalKey": keys[0] if len(keys) == 1 else None,
        "distinctResolvedKeyCount": len(keys),
        "assignmentCount": len(rows),
        "duplicateAssignmentCount": max(0, len(rows) - 1),
        "hasConflictingResolvedAssignments": len(keys) > 1,
        "resolutionState": states[0] if len(states) == 1 else None,
        "assessmentIdentityPolicy": policies[0] if len(policies) == 1 else None,
        "routedLanguage": routed[0] if len(routed) == 1 else None,
        "detectedLanguage": detected[0] if len(detected) == 1 else None,
        "providers": providers,
    }


def b3_metrics(resolved: list[dict], checkpoint: str) -> tuple[float, float, float] | None:
    if not resolved:
        return None
    predicted: dict[tuple[str, str], list[dict]] = defaultdict(list)
    gold: dict[tuple[str, str], list[dict]] = defaultdict(list)
    for row in resolved:
        scope = row.get("_scope", row["documentID"])
        predicted[(scope, row["predictions"][checkpoint]["predictedLexicalKey"])].append(row)
        gold[(scope, row["goldLexicalKey"])].append(row)

    precision = 0.0
    recall = 0.0
    for row in resolved:
        scope = row.get("_scope", row["documentID"])
        predicted_cluster = predicted[(scope, row["predictions"][checkpoint]["predictedLexicalKey"])]
        gold_cluster = gold[(scope, row["goldLexicalKey"])]
        intersection = sum(
            candidate["goldLexicalKey"] == row["goldLexicalKey"]
            for candidate in predicted_cluster
        )
        precision += intersection / len(predicted_cluster)
        recall += intersection / len(gold_cluster)
    precision /= len(resolved)
    recall /= len(resolved)
    f1 = 2 * precision * recall / (precision + recall) if precision + recall else 0.0
    return precision, recall, f1


def pair_count(count: int) -> int:
    return count * (count - 1) // 2


def broad_false_merge_pairs(
    resolved: list[dict],
    checkpoint: str,
) -> tuple[int, int]:
    """Count cross-gold-key collisions across every resolved pair in one document scope."""
    by_scope: dict[str, list[dict]] = defaultdict(list)
    for row in resolved:
        by_scope[row.get("_scope", row["documentID"])].append(row)

    false_merge_pairs = 0
    different_gold_pairs = 0
    for rows in by_scope.values():
        gold_counts: dict[str, int] = defaultdict(int)
        predicted_gold_counts: dict[str, dict[str, int]] = defaultdict(lambda: defaultdict(int))
        for row in rows:
            gold_key = row["goldLexicalKey"]
            predicted_key = row["predictions"][checkpoint]["predictedLexicalKey"]
            gold_counts[gold_key] += 1
            predicted_gold_counts[predicted_key][gold_key] += 1

        different_gold_pairs += pair_count(len(rows)) - sum(
            pair_count(count) for count in gold_counts.values()
        )
        for counts_by_gold in predicted_gold_counts.values():
            predicted_count = sum(counts_by_gold.values())
            false_merge_pairs += pair_count(predicted_count) - sum(
                pair_count(count) for count in counts_by_gold.values()
            )
    return false_merge_pairs, different_gold_pairs


def predicted_merge_metrics(resolved: list[dict], run_id: str) -> tuple[float | None, float | None]:
    if not resolved:
        return None, None
    clusters: dict[tuple[str, str], list[dict]] = defaultdict(list)
    for row in resolved:
        scope = row.get("_scope", row["documentID"])
        predicted_key = row["predictions"][run_id]["predictedLexicalKey"]
        clusters[(scope, predicted_key)].append(row)

    minority_occurrences = 0
    collision_affected_occurrences = 0
    for rows in clusters.values():
        gold_counts: dict[str, int] = defaultdict(int)
        for row in rows:
            gold_counts[row["goldLexicalKey"]] += 1
        if len(gold_counts) <= 1:
            continue
        collision_affected_occurrences += len(rows)
        minority_occurrences += len(rows) - max(gold_counts.values())
    return (
        ratio(minority_occurrences, len(resolved)),
        ratio(collision_affected_occurrences, len(resolved)),
    )


def metrics(observations: list[dict], run_id: str) -> dict:
    total = len(observations)
    outcome_counts = {status: 0 for status in ("correct", "incorrect", "abstained", "missing")}
    for row in observations:
        prediction = row["predictions"][run_id]
        if prediction["assignmentCount"] == 0:
            outcome_counts["missing"] += 1
        elif prediction["hasConflictingResolvedAssignments"]:
            outcome_counts["incorrect"] += 1
        elif prediction["predictedLexicalKey"] is None:
            outcome_counts["abstained"] += 1
        elif prediction["predictedLexicalKey"] == row["goldLexicalKey"]:
            outcome_counts["correct"] += 1
        else:
            outcome_counts["incorrect"] += 1
    if sum(outcome_counts.values()) != total:
        raise AssertionError("C/W/U/M occurrence outcomes do not partition the fixed denominator")

    resolved = [
        row
        for row in observations
        if row["predictions"][run_id]["predictedLexicalKey"] is not None
        and not row["predictions"][run_id]["hasConflictingResolvedAssignments"]
    ]
    correct = [
        row
        for row in resolved
        if row["predictions"][run_id]["predictedLexicalKey"] == row["goldLexicalKey"]
    ]
    output_covered = [
        row for row in observations if row["predictions"][run_id]["assignmentCount"] > 0
    ]
    multi = [
        row
        for row in observations
        if row["predictions"][run_id]["distinctResolvedKeyCount"] > 1
    ]
    direct_evidence_only = sum(
        row["predictions"][run_id]["assessmentIdentityPolicy"] == "directEvidenceOnly"
        for row in observations
    )
    duplicate_assignment_occurrences = sum(
        row["predictions"][run_id]["duplicateAssignmentCount"] > 0
        for row in observations
    )

    anchors: dict[tuple[str, str], list[dict]] = defaultdict(list)
    for row in observations:
        scope = row.get("_scope", row["documentID"])
        anchors[(scope, row["goldAnchor"])].append(row)
    fully_resolved_anchor_count = sum(
        all(
            item["predictions"][run_id]["predictedLexicalKey"] is not None
            and not item["predictions"][run_id]["hasConflictingResolvedAssignments"]
            for item in rows
        )
        for rows in anchors.values()
    )
    gold_anchor_fragmentations = 0
    gold_anchor_fragmentations_on_multi_pos = 0
    false_split_pairs = 0
    same_gold_pairs = 0
    within_gold_lemma_false_merge_pairs = 0
    within_gold_lemma_different_gold_pairs = 0
    for rows in anchors.values():
        anchor_resolved = [
            row
            for row in rows
            if row["predictions"][run_id]["predictedLexicalKey"] is not None
            and not row["predictions"][run_id]["hasConflictingResolvedAssignments"]
        ]
        predicted_keys = {
            row["predictions"][run_id]["predictedLexicalKey"] for row in anchor_resolved
        }
        gold_keys = {row["goldLexicalKey"] for row in rows}
        if len(predicted_keys) > 1:
            gold_anchor_fragmentations += 1
            if len(gold_keys) > 1:
                gold_anchor_fragmentations_on_multi_pos += 1
        for lhs, rhs in combinations(anchor_resolved, 2):
            lhs_prediction = lhs["predictions"][run_id]["predictedLexicalKey"]
            rhs_prediction = rhs["predictions"][run_id]["predictedLexicalKey"]
            if lhs["goldLexicalKey"] == rhs["goldLexicalKey"]:
                same_gold_pairs += 1
                false_split_pairs += lhs_prediction != rhs_prediction
            else:
                within_gold_lemma_different_gold_pairs += 1
                within_gold_lemma_false_merge_pairs += lhs_prediction == rhs_prediction

    b3 = b3_metrics(resolved, run_id)
    false_merge_pairs, different_gold_pairs = broad_false_merge_pairs(resolved, run_id)
    merge_impurity, collision_affected = predicted_merge_metrics(resolved, run_id)
    ambiguous_occurrences = sum(
        row["predictions"][run_id]["resolutionState"] == "ambiguous"
        for row in observations
    )
    explicitly_unresolved_occurrences = sum(
        row["predictions"][run_id]["resolutionState"] == "unresolved"
        for row in observations
    )

    routed_available = [
        row
        for row in observations
        if row["predictions"][run_id]["routedLanguage"] is not None
    ]
    routed_correct = [
        row
        for row in routed_available
        if row["predictions"][run_id]["routedLanguage"] == row["language"]
    ]
    detected_available = [
        row
        for row in observations
        if row["predictions"][run_id]["detectedLanguage"] is not None
    ]
    detected_correct = [
        row
        for row in detected_available
        if row["predictions"][run_id]["detectedLanguage"] == row["language"]
    ]
    false_english = sum(
        row["language"] != "en"
        and (row["predictions"][run_id]["routedLanguage"] or "").split("-")[0] == "en"
        for row in observations
    )

    return {
        "occurrenceCount": total,
        "correctResolvedCount": outcome_counts["correct"],
        "incorrectResolvedCount": outcome_counts["incorrect"],
        "abstainedCount": outcome_counts["abstained"],
        "missingOutputCount": outcome_counts["missing"],
        "usefulResolvedCoverage": ratio_zero(
            outcome_counts["correct"] + outcome_counts["incorrect"], total
        ),
        "correctOutputYield": ratio_zero(outcome_counts["correct"], total),
        "incorrectResolvedBurden": ratio_zero(outcome_counts["incorrect"], total),
        "abstentionRate": ratio_zero(outcome_counts["abstained"], total),
        "missingOutputRate": ratio_zero(outcome_counts["missing"], total),
        "outputCoveredOccurrenceCount": len(output_covered),
        "outputOccurrenceCoverage": ratio_zero(len(output_covered), total),
        "resolvedOccurrenceCount": len(resolved),
        "resolvedOccurrenceCoverage": ratio_zero(len(resolved), total),
        "resolvedAnchorCount": fully_resolved_anchor_count,
        "goldAnchorCount": len(anchors),
        "resolvedAnchorCoverage": ratio_zero(fully_resolved_anchor_count, len(anchors)),
        "jointLemmaPartOfSpeechCorrectnessAllOccurrences": ratio_zero(len(correct), total),
        "jointLemmaPartOfSpeechAccuracyWhenResolved": ratio(len(correct), len(resolved)),
        "b3Precision": b3[0] if b3 else None,
        "b3Recall": b3[1] if b3 else None,
        "b3F1": b3[2] if b3 else None,
        "goldAnchorFragmentationCount": gold_anchor_fragmentations,
        "goldAnchorFragmentationOnMultiPOSCount": gold_anchor_fragmentations_on_multi_pos,
        "goldAnchorFragmentationDiagnosticPrecision": ratio(
            gold_anchor_fragmentations_on_multi_pos, gold_anchor_fragmentations
        ),
        "falseSplitPairRate": ratio(false_split_pairs, same_gold_pairs),
        "falseMergePairRate": ratio(false_merge_pairs, different_gold_pairs),
        "predictedMergeImpurity": merge_impurity,
        "collisionAffectedOccurrenceRate": collision_affected,
        "withinGoldLemmaFalseMergePairRate": ratio(
            within_gold_lemma_false_merge_pairs,
            within_gold_lemma_different_gold_pairs,
        ),
        "sameGoldPairCount": same_gold_pairs,
        "differentGoldPairCount": different_gold_pairs,
        "withinGoldLemmaDifferentGoldPairCount": within_gold_lemma_different_gold_pairs,
        "multipleResolvedAssignmentOccurrenceCount": len(multi),
        "duplicateAssignmentOccurrenceCount": duplicate_assignment_occurrences,
        "directEvidenceOnlyOccurrenceCount": direct_evidence_only,
        "directEvidenceOnlyBurden": ratio_zero(direct_evidence_only, total),
        "missingCheckpointOutputOccurrenceCount": outcome_counts["missing"],
        "ambiguousOccurrenceRate": ratio_zero(ambiguous_occurrences, total),
        "explicitlyUnresolvedOccurrenceRate": ratio_zero(explicitly_unresolved_occurrences, total),
        "routedLanguageCoverage": ratio_zero(len(routed_available), total),
        "routedLanguageAccuracyWhenResolved": ratio(len(routed_correct), len(routed_available)),
        "detectedLanguageCoverage": ratio_zero(len(detected_available), total),
        "detectedLanguageAccuracyWhenResolved": ratio(
            len(detected_correct), len(detected_available)
        ),
        "falseEnglishFallbackCount": false_english,
    }


def grouped_metrics(
    observations: list[dict],
    checkpoint: str,
    dimension: str,
) -> list[dict]:
    grouped: dict[str, list[dict]] = defaultdict(list)
    for row in observations:
        if dimension == "document":
            value = row["documentID"]
        else:
            value = str(row[dimension])
        grouped[value].append(row)
    return [
        {"value": value, "metrics": metrics(rows, checkpoint)}
        for value, rows in sorted(grouped.items())
    ]


def macro_mean(groups: list[dict]) -> dict:
    fields = (
        "usefulResolvedCoverage",
        "correctOutputYield",
        "incorrectResolvedBurden",
        "abstentionRate",
        "missingOutputRate",
        "directEvidenceOnlyBurden",
        "resolvedOccurrenceCoverage",
        "resolvedAnchorCoverage",
        "jointLemmaPartOfSpeechCorrectnessAllOccurrences",
        "jointLemmaPartOfSpeechAccuracyWhenResolved",
        "b3Precision",
        "b3Recall",
        "b3F1",
        "falseSplitPairRate",
        "falseMergePairRate",
        "predictedMergeImpurity",
        "collisionAffectedOccurrenceRate",
        "withinGoldLemmaFalseMergePairRate",
    )
    result: dict[str, float | None] = {}
    for field in fields:
        values = [
            row["metrics"][field]
            for row in groups
            if row["metrics"].get(field) is not None
        ]
        result[field] = sum(values) / len(values) if values else None
    return result


def equal_work_family_metrics(observations: list[dict], run_id: str) -> dict:
    by_document = defaultdict(list)
    for row in observations:
        family = row.get("workFamilyID")
        if not isinstance(family, str) or not family:
            raise ValueError("observation is missing workFamilyID")
        by_document[
            (row.get("_bootstrapDraw"), family, row["documentID"])
        ].append(row)

    by_family: dict[tuple[object, str], list[dict]] = defaultdict(list)
    for (draw, family, _document_id), rows in by_document.items():
        by_family[(draw, family)].append(metrics(rows, run_id))
    family_metrics = [
        macro_mean([{"metrics": document_metrics} for document_metrics in documents])
        for documents in by_family.values()
    ]
    return macro_mean([{"metrics": value} for value in family_metrics])


def paired_bootstrap(
    observations: list[dict],
    checkpoint_from: str,
    checkpoint_to: str,
    replicates: int | None,
    confidence: float,
    seed: int,
    cluster_field: str = "dependencyGroupID",
) -> dict:
    point_from = equal_work_family_metrics(observations, checkpoint_from)
    point_to = equal_work_family_metrics(observations, checkpoint_to)
    result = {
        "from": checkpoint_from,
        "to": checkpoint_to,
        "estimand": "equal-work-family-macro",
        "pointDeltas": {
            field: (
                point_to[field] - point_from[field]
                if point_to.get(field) is not None and point_from.get(field) is not None
                else None
            )
            for field in BOOTSTRAP_METRICS
        },
    }
    if not replicates:
        result["bootstrap"] = {
            "status": "notRun",
            "reason": "bootstrap replicate count is not frozen",
        }
        return result

    by_family: dict[str, list[dict]] = defaultdict(list)
    for row in observations:
        cluster = row.get(cluster_field)
        if not isinstance(cluster, str) or not cluster:
            raise ValueError(f"observation is missing bootstrap cluster {cluster_field}")
        by_family[cluster].append(row)
    families = sorted(by_family)
    if not families:
        raise ValueError(f"no {cluster_field} clusters are available for bootstrap")
    rng = random.Random(seed)
    samples: dict[str, list[float]] = {field: [] for field in BOOTSTRAP_METRICS}
    for _ in range(replicates):
        selected = [families[rng.randrange(len(families))] for _ in families]
        resampled: list[dict] = []
        for draw_index, family in enumerate(selected):
            for row in by_family[family]:
                clone = dict(row)
                clone["_scope"] = f"{draw_index}|{row['documentID']}"
                clone["_bootstrapDraw"] = draw_index
                resampled.append(clone)
        before = equal_work_family_metrics(resampled, checkpoint_from)
        after = equal_work_family_metrics(resampled, checkpoint_to)
        for field in BOOTSTRAP_METRICS:
            lhs = before.get(field)
            rhs = after.get(field)
            if lhs is not None and rhs is not None:
                samples[field].append(rhs - lhs)

    alpha = (1 - confidence) / 2
    intervals: dict[str, dict | None] = {}
    for field, values in samples.items():
        intervals[field] = (
            {
                "lowerBound": percentile(values, alpha),
                "upperBound": percentile(values, 1 - alpha),
                "replicateCount": len(values),
            }
            if values
            else None
        )
    result["bootstrap"] = {
        "status": "complete",
        "cluster": cluster_field,
        "confidence": confidence,
        "replicates": replicates,
        "seed": seed,
        "intervals": intervals,
    }
    return result


def dependency_group_ids(corpus: dict) -> tuple[dict[str, str], dict]:
    documents = corpus.get("documents", [])
    parent = {row["documentID"]: row["documentID"] for row in documents}

    def find(value: str) -> str:
        while parent[value] != value:
            parent[value] = parent[parent[value]]
            value = parent[value]
        return value

    def union(lhs: str, rhs: str) -> None:
        left = find(lhs)
        right = find(rhs)
        if left != right:
            parent[max(left, right)] = min(left, right)

    by_work: dict[str, list[str]] = defaultdict(list)
    by_author: dict[str, list[str]] = defaultdict(list)
    excluded_author_clusters: set[str] = set()
    for row in documents:
        document_id = row["documentID"]
        by_work[row["workFamilyID"]].append(document_id)
        author_cluster = str(row.get("authorCluster") or "").strip()
        normalized = author_cluster.casefold()
        generic = (
            not normalized
            or normalized in {"anonymous", "unknown", "unattributed", "various", "multiple"}
            or normalized.startswith("anonymous-")
            or normalized.startswith("unknown-")
            or normalized.startswith("unattributed-")
        )
        if generic:
            if author_cluster:
                excluded_author_clusters.add(author_cluster)
        else:
            by_author[author_cluster].append(document_id)

    for ids in [*by_work.values(), *by_author.values()]:
        for other in ids[1:]:
            union(ids[0], other)

    components: dict[str, list[str]] = defaultdict(list)
    for document_id in parent:
        components[find(document_id)].append(document_id)
    result: dict[str, str] = {}
    for ids in components.values():
        members = sorted(ids)
        group_id = "dependency-" + hashlib.sha256("|".join(members).encode()).hexdigest()[:16]
        for document_id in members:
            result[document_id] = group_id

    by_role: dict[str, set[str]] = defaultdict(set)
    for row in documents:
        by_role[row.get("dataRole", "unknown")].add(result[row["documentID"]])
    return result, {
        "method": "connectedComponents(workFamilyID, verifiedNonGenericAuthorCluster)",
        "excludedGenericAuthorClusters": sorted(excluded_author_clusters),
        "groupCount": len(components),
        "groupCountByDataRole": {role: len(groups) for role, groups in sorted(by_role.items())},
    }


def annotation_map(gold: dict, directories: list[Path]) -> dict[str, dict]:
    expected = {row["annotationSHA256"]: row for row in gold["documents"]}
    found: dict[str, dict] = {}
    for directory in directories:
        for path in sorted(directory.expanduser().resolve().rglob("*.json")):
            try:
                raw = path.read_bytes()
                digest = hashlib.sha256(raw).hexdigest()
                if digest not in expected:
                    continue
                value = json.loads(raw)
            except (OSError, json.JSONDecodeError):
                continue
            if digest in found:
                raise ValueError(f"duplicate copies of frozen annotation {digest}")
            found[digest] = value
    missing = sorted(set(expected) - set(found))
    if missing:
        raise ValueError(f"could not locate {len(missing)} frozen annotation files")
    return found


def export_path(root: Path, document_id: str, alias: str, run_id: str, single: bool) -> Path:
    checkpoint, language_mode = RUNS[run_id]
    name = f"checkpoint-{checkpoint.lower()}-{language_mode}.json"
    candidates = [
        root / document_id / name,
        root / alias / name,
    ]
    if single:
        candidates.append(root / name)
    existing = [path for path in candidates if path.exists()]
    if len(existing) != 1:
        raise ValueError(
            f"expected exactly one {run_id} export for {document_id}; found {len(existing)}"
        )
    return existing[0]


def validate_confirmatory_freeze(
    freeze_path: Path,
    corpus_path: Path,
    gold_path: Path,
    rules_path: Path,
    checkpoints: dict,
) -> None:
    freeze = json.loads(freeze_path.read_text(encoding="utf-8"))
    corpus = json.loads(corpus_path.read_text(encoding="utf-8"))
    gold = json.loads(gold_path.read_text(encoding="utf-8"))
    if freeze.get("status") != "frozen":
        raise ValueError("confirmatory freeze record is not frozen")
    if freeze.get("checkpoints") != checkpoints:
        raise ValueError("confirmatory freeze checkpoint revisions differ from the corpus")
    panel = gold.get("panel")
    if panel not in {"ordinaryOccurrence", "representative"}:
        raise ValueError("confirmatory analysis requires a frozen scoring panel")
    if panel not in freeze.get("goldPanels", []):
        raise ValueError(f"confirmatory freeze does not bind {panel} gold")
    expected = {
        "corpusManifestSHA256": sha256_file(corpus_path),
        "analysisRulesSHA256": sha256_file(rules_path),
        "analysisCodeSHA256": sha256_file(Path(__file__).resolve()),
    }
    for field, value in expected.items():
        if freeze.get(field) != value:
            raise ValueError(f"confirmatory freeze {field} does not match the current artifact")
    gold_hashes = freeze.get("goldManifestSHA256ByPanel", {})
    if gold_hashes.get(panel) != sha256_file(gold_path):
        raise ValueError(f"confirmatory freeze gold hash does not match {panel} gold")
    frozen_documents = {
        (
            row.get("documentID"),
            row.get("sourceSHA256"),
            row.get("annotationSHA256"),
            row.get("sampledTextSHA256"),
            row.get("candidateSelectionPolicyVersion"),
        )
        for row in freeze.get("documents", [])
        if row.get("panel") == panel
    }
    gold_documents = {
        (
            row.get("documentID"),
            row.get("sourceSHA256"),
            row.get("annotationSHA256"),
            row.get("sampledTextSHA256"),
            row.get("candidateSelectionPolicyVersion"),
        )
        for row in gold.get("documents", [])
    }
    if frozen_documents != gold_documents:
        raise ValueError("confirmatory freeze document/sample population differs from frozen gold")
    policies = {
        row.get("candidateSelectionPolicyVersion") for row in gold.get("documents", [])
    }
    expected_policy = corpus.get("samplingPolicies", {}).get(panel)
    if policies != {expected_policy} \
            or freeze.get("samplingPolicies", {}).get(panel) != expected_policy:
        raise ValueError("confirmatory freeze sampling policy differs from frozen gold/corpus")


def occurrence_count_band(count: int) -> str:
    if count <= 1:
        return "1"
    if count <= 3:
        return "2-3"
    if count <= 7:
        return "4-7"
    return "8+"


def add_gold_strata(observations: list[dict]) -> None:
    anchors: dict[tuple[str, str], list[dict]] = defaultdict(list)
    for row in observations:
        anchors[(row["documentID"], row["goldAnchor"])].append(row)
    for rows in anchors.values():
        gold_keys = {row["goldLexicalKey"] for row in rows}
        partition = "singlePOS" if len(gold_keys) == 1 else "multiplePOS"
        count_band = occurrence_count_band(len(rows))
        for row in rows:
            row["goldPartition"] = partition
            row["occurrenceCountBand"] = count_band


def build_observations(
    corpus: dict,
    gold: dict,
    annotations: dict[str, dict],
    exports_root: Path,
) -> tuple[list[dict], dict, dict]:
    corpus_by_id = {row["documentID"]: row for row in corpus["documents"]}
    dependency_ids, dependency_metadata = dependency_group_ids(corpus)
    single = len(gold["documents"]) == 1
    observations: list[dict] = []
    common_environment: dict | None = None
    harness_by_checkpoint: dict[str, str] = {}
    nlp_runtime_by_run: dict[str, set[str]] = defaultdict(set)
    language_selection_by_run: dict[str, set[str]] = defaultdict(set)
    dictionary_attestation_by_run: dict[str, set[str]] = defaultdict(set)
    run_evidence: dict[str, dict[str, dict]] = {run_id: {} for run_id in RUN_IDS}
    common_environment_fields = (
        "osVersion",
        "osBuildVersion",
        "machineArchitecture",
        "xcodeVersion",
        "swiftVersion",
    )
    for gold_document in gold["documents"]:
        document_id = gold_document["documentID"]
        document = corpus_by_id.get(document_id)
        if document is None:
            raise ValueError(f"gold document {document_id} is absent from corpus manifest")
        annotation = annotations[gold_document["annotationSHA256"]]
        source = annotation["source"]
        if annotation.get("panel") != gold.get("panel"):
            raise ValueError(f"{document_id}: annotation panel differs from gold manifest")
        if (
            annotation.get("candidateSelectionPolicyVersion")
            != gold_document["candidateSelectionPolicyVersion"]
        ):
            raise ValueError(
                f"{document_id}: annotation candidate-selection policy differs from gold manifest"
            )
        if source.get("sourceSHA256") != document["sourceSHA256"]:
            raise ValueError(f"{document_id}: annotation source hash differs from corpus")
        if annotation.get("sampledTextSHA256") != gold_document["sampledTextSHA256"]:
            raise ValueError(f"{document_id}: annotation sampled-text hash differs from frozen gold")
        if source.get("sampledUnitNumbers") != gold_document["sampledUnitNumbers"]:
            raise ValueError(f"{document_id}: annotation sampled units differ from frozen gold")

        export_records: dict[str, dict[str, list[dict]]] = {}
        for run_id in RUN_IDS:
            checkpoint, language_mode = RUNS[run_id]
            path = export_path(
                exports_root,
                document_id,
                str(gold_document.get("annotationAlias") or document_id),
                run_id,
                single,
            )
            value = json.loads(path.read_text(encoding="utf-8"))
            if value.get("schemaVersion") != 2:
                raise ValueError(f"{document_id}: {run_id} export schema mismatch")
            if value.get("checkpoint") != {
                "id": checkpoint,
                "revision": corpus["checkpoints"][checkpoint],
            }:
                raise ValueError(f"{document_id}: {run_id} checkpoint provenance mismatch")
            if value.get("languageMode") != language_mode:
                raise ValueError(f"{document_id}: {run_id} language mode mismatch")
            for field, expected in (
                ("sourceSHA256", document["sourceSHA256"]),
                ("annotationSHA256", gold_document["annotationSHA256"]),
                (
                    "candidateSelectionPolicyVersion",
                    gold_document["candidateSelectionPolicyVersion"],
                ),
                ("sampledTextSHA256", annotation["sampledTextSHA256"]),
                ("sampledUnitNumbers", source["sampledUnitNumbers"]),
                ("dataRole", document["dataRole"]),
            ):
                if value.get(field) != expected:
                    raise ValueError(f"{document_id}: {run_id} {field} mismatch")
            environment = value.get("environment")
            if not isinstance(environment, dict):
                raise ValueError(f"{document_id}: {run_id} has no runtime environment")
            current_common = {
                field: environment.get(field) for field in common_environment_fields
            }
            if any(not isinstance(item, str) or not item for item in current_common.values()):
                raise ValueError(
                    f"{document_id}: {run_id} runtime environment is incomplete"
                )
            if common_environment is None:
                common_environment = current_common
            elif common_environment != current_common:
                raise ValueError(
                    "representative-book exports do not share one OS/architecture/Xcode/Swift runtime"
                )
            harness_sha = environment.get("experimentHarnessSHA256")
            if not isinstance(harness_sha, str) or len(harness_sha) != 64:
                raise ValueError(f"{document_id}: {run_id} has no harness SHA-256")
            previous_harness = harness_by_checkpoint.setdefault(checkpoint, harness_sha)
            if previous_harness != harness_sha:
                raise ValueError(
                    f"checkpoint {checkpoint} experiment harness changed between documents"
                )
            for field, destination in (
                ("naturalLanguageRuntime", nlp_runtime_by_run),
                ("languageSelectionMode", language_selection_by_run),
                ("dictionaryAttestationState", dictionary_attestation_by_run),
            ):
                value_for_field = environment.get(field)
                if not isinstance(value_for_field, str) or not value_for_field:
                    raise ValueError(
                        f"{document_id}: {run_id} environment is missing {field}"
                    )
                destination[run_id].add(value_for_field)
            grouped: dict[str, list[dict]] = defaultdict(list)
            records = value.get("records")
            if not isinstance(records, list):
                raise ValueError(f"{document_id}: {run_id} records are missing")
            for record in records:
                grouped[record["physicalOccurrenceID"]].append(record)
            export_records[run_id] = grouped
            split_events = value.get("splitEvents")
            if not isinstance(split_events, list):
                raise ValueError(f"{document_id}: {run_id} split events are missing")
            language_decision = value.get("languageDecision")
            if not isinstance(language_decision, dict):
                raise ValueError(f"{document_id}: {run_id} language decision is missing")
            run_evidence[run_id][document_id] = {
                "splitEventCapability": value.get("splitEventCapability"),
                "splitEvents": split_events,
                "languageDecision": language_decision,
                "executionStatus": value.get("executionStatus"),
                "outputPhysicalOccurrenceIDs": sorted(grouped),
                "duplicatePhysicalOccurrenceIDs": sorted(
                    physical_id for physical_id, rows in grouped.items() if len(rows) > 1
                ),
                "recordsByPhysicalOccurrenceID": grouped,
            }

        seen_occurrences: set[str] = set()
        gold_physical_ids: set[str] = set()
        gold_ranges: list[tuple[int, int, int, str]] = []
        for anchor in annotation["anchors"]:
            for occurrence in anchor.get("occurrences", []):
                resolved_annotation = resolve_occurrence_annotation(
                    occurrence,
                    require_double_annotation=gold.get("dataRole") == "confirmatory",
                )
                if resolved_annotation["reviewStatus"] != "approved":
                    continue
                occurrence_id = occurrence["occurrenceID"]
                if occurrence_id in seen_occurrences:
                    raise ValueError(f"{document_id}: duplicate approved occurrence {occurrence_id}")
                seen_occurrences.add(occurrence_id)
                physical_id = physical_occurrence_id(occurrence)
                gold_physical_ids.add(physical_id)
                gold_ranges.append((
                    occurrence["sampledUnitIndex"],
                    occurrence["utf16Location"],
                    occurrence["utf16Length"],
                    physical_id,
                ))
                gold_lemma = canonical_lemma(resolved_annotation["goldLemma"])
                gold_pos = resolved_annotation["goldPartOfSpeech"]
                row = {
                    "documentID": document_id,
                    "workFamilyID": document["workFamilyID"],
                    "dependencyGroupID": dependency_ids[document_id],
                    "authorCluster": document.get("authorCluster"),
                    "genre": document["genre"],
                    "language": document["language"],
                    "documentFormat": document["documentFormat"],
                    "occurrenceID": occurrence_id,
                    "physicalOccurrenceID": physical_id,
                    "goldAnchor": f"{document['language']}|{gold_lemma}",
                    "goldLexicalKey": lexical_key(document["language"], gold_lemma, gold_pos),
                    "predictions": {},
                }
                for run_id in RUN_IDS:
                    row["predictions"][run_id] = prediction_for(
                        export_records[run_id].get(physical_id, []),
                        occurrence["surface"],
                    )
                observations.append(row)

        for run_id in RUN_IDS:
            evidence = run_evidence[run_id][document_id]
            grouped = evidence.pop("recordsByPhysicalOccurrenceID")
            output_ids = set(grouped)
            matched_ids = output_ids & gold_physical_ids
            extra_ids = output_ids - gold_physical_ids
            boundary_mismatch_ids: set[str] = set()
            for physical_id in extra_ids:
                for record in grouped[physical_id]:
                    start = record.get("utf16Location")
                    length = record.get("utf16Length")
                    unit = record.get("sampledUnitIndex")
                    if not all(isinstance(value, int) for value in (start, length, unit)):
                        continue
                    end = start + length
                    if any(
                        unit == gold_unit
                        and max(start, gold_start) < min(end, gold_start + gold_length)
                        for gold_unit, gold_start, gold_length, _ in gold_ranges
                    ):
                        boundary_mismatch_ids.add(physical_id)
            evidence["exactJoin"] = {
                "goldOccurrenceCount": len(gold_physical_ids),
                "uniqueOutputOccurrenceCount": len(output_ids),
                "matchedGoldOccurrenceCount": len(matched_ids),
                "extraOutputOccurrenceCount": len(extra_ids),
                "extraOutputPhysicalOccurrenceIDs": sorted(extra_ids),
                "duplicateOutputOccurrenceCount": len(
                    evidence["duplicatePhysicalOccurrenceIDs"]
                ),
                "boundaryMismatchOutputCount": len(boundary_mismatch_ids),
                "boundaryMismatchPhysicalOccurrenceIDs": sorted(boundary_mismatch_ids),
                "predictionToGoldJoinPrecision": ratio(len(matched_ids), len(output_ids)),
            }
    if not observations:
        raise ValueError("no approved gold occurrences were available for analysis")
    add_gold_strata(observations)
    return observations, {
        "commonRuntime": common_environment,
        "experimentHarnessSHA256ByCheckpoint": harness_by_checkpoint,
        "naturalLanguageRuntimeByRun": {
            run_id: sorted(values)
            for run_id, values in nlp_runtime_by_run.items()
        },
        "languageSelectionModesByRun": {
            run_id: sorted(values)
            for run_id, values in language_selection_by_run.items()
        },
        "dictionaryAttestationStatesByRun": {
            run_id: sorted(values)
            for run_id, values in dictionary_attestation_by_run.items()
        },
        "dependencyGrouping": dependency_metadata,
    }, run_evidence


def split_event_metrics(
    observations: list[dict],
    run_evidence: dict[str, dict[str, dict]],
    run_id: str,
) -> dict:
    by_document: dict[str, dict[str, dict]] = defaultdict(dict)
    language_by_document: dict[str, str] = {}
    dependency_by_document: dict[str, str] = {}
    for row in observations:
        by_document[row["documentID"]][row["physicalOccurrenceID"]] = row
        language_by_document[row["documentID"]] = row["language"]
        dependency_by_document[row["documentID"]] = row["dependencyGroupID"]

    evidence_by_document = run_evidence[run_id]
    capabilities = {
        evidence.get("splitEventCapability") for evidence in evidence_by_document.values()
    }
    if capabilities == {"unavailableHistoricalBaseline"}:
        return {
            "status": "unavailableHistoricalBaseline",
            "actualSplitEventCount": None,
            "evaluableActualSplitEventCount": None,
            "correctActualSplitEventCount": None,
            "incorrectActualSplitEventCount": None,
            "unassessableActualSplitEventCount": None,
            "splitPrecisionEvaluable": None,
            "splitPrecisionEvaluableWilson95": None,
            "splitPrecisionConservative": None,
            "splitPrecisionConservativeWilson95": None,
        }
    if capabilities != {"actualReconcilerEvents"}:
        raise ValueError(f"{run_id}: inconsistent split-event capabilities: {sorted(capabilities)}")

    actual = 0
    evaluable = 0
    correct = 0
    incorrect = 0
    unassessable = 0
    missing_gold_member_events = 0
    mixed_gold_anchor_events = 0
    single_gold_identity_events = 0
    assigned_members = 0
    correct_child_assignments = 0
    gold_evaluable_members = 0
    evaluable_by_language: dict[str, int] = defaultdict(int)
    actual_by_language: dict[str, int] = defaultdict(int)
    evaluable_by_dependency: dict[str, int] = defaultdict(int)

    for document_id, evidence in evidence_by_document.items():
        gold_by_physical = by_document.get(document_id, {})
        language = language_by_document.get(document_id, "unknown")
        for event in evidence.get("splitEvents", []):
            actual += 1
            actual_by_language[language] += 1
            member_ids = event.get("memberPhysicalOccurrenceIDs", [])
            if not member_ids or any(member_id not in gold_by_physical for member_id in member_ids):
                unassessable += 1
                missing_gold_member_events += 1
                continue
            gold_rows = [gold_by_physical[member_id] for member_id in member_ids]
            evaluable += 1
            evaluable_by_language[language] += 1
            evaluable_by_dependency[dependency_by_document[document_id]] += 1
            gold_anchors = {row["goldAnchor"] for row in gold_rows}
            gold_keys = {row["goldLexicalKey"] for row in gold_rows}
            if len(gold_anchors) != 1:
                incorrect += 1
                mixed_gold_anchor_events += 1
                continue
            if len(gold_keys) <= 1:
                incorrect += 1
                single_gold_identity_events += 1
                continue

            correct += 1
            gold_evaluable_members += len(gold_rows)
            assigned_key_by_member: dict[str, str] = {}
            for child in event.get("children", []):
                child_key = child.get("lexicalKey")
                if not isinstance(child_key, str):
                    continue
                for member_id in child.get("assignedPhysicalOccurrenceIDs", []):
                    assigned_key_by_member[member_id] = child_key
            assigned_members += len(assigned_key_by_member)
            correct_child_assignments += sum(
                assigned_key_by_member.get(row["physicalOccurrenceID"]) == row["goldLexicalKey"]
                for row in gold_rows
                if row["physicalOccurrenceID"] in assigned_key_by_member
            )

    return {
        "status": "measured",
        "actualSplitEventCount": actual,
        "evaluableActualSplitEventCount": evaluable,
        "correctActualSplitEventCount": correct,
        "incorrectActualSplitEventCount": incorrect,
        "unassessableActualSplitEventCount": unassessable,
        "missingGoldMembershipEventCount": missing_gold_member_events,
        "mixedGoldAnchorIncorrectEventCount": mixed_gold_anchor_events,
        "singleGoldIdentityIncorrectEventCount": single_gold_identity_events,
        "splitAssessability": ratio(evaluable, actual),
        "splitPrecisionEvaluable": ratio(correct, evaluable),
        "splitPrecisionEvaluableWilson95": wilson95(correct, evaluable),
        "splitPrecisionConservative": ratio(correct, actual),
        "splitPrecisionConservativeWilson95": wilson95(correct, actual),
        "actualSplitEventCountByLanguage": dict(sorted(actual_by_language.items())),
        "evaluableActualSplitEventCountByLanguage": dict(sorted(evaluable_by_language.items())),
        "evaluableActualSplitEventCountByDependencyGroup": dict(
            sorted(evaluable_by_dependency.items())
        ),
        "goldEvaluableMemberCountOnCorrectSplitEvents": gold_evaluable_members,
        "assignedMemberCountOnCorrectSplitEvents": assigned_members,
        "correctChildAssignmentCount": correct_child_assignments,
        "assignedMemberCoverage": ratio(assigned_members, gold_evaluable_members),
        "childAssignmentAccuracyWhenAssigned": ratio(
            correct_child_assignments, assigned_members
        ),
        "correctChildAssignmentYield": ratio(
            correct_child_assignments, gold_evaluable_members
        ),
    }


def language_decision_metrics(
    observations: list[dict],
    run_evidence: dict[str, dict[str, dict]],
    run_id: str,
) -> dict:
    expected_by_document: dict[str, str] = {}
    for row in observations:
        expected_by_document[row["documentID"]] = row["language"]
    decisions = run_evidence[run_id]
    checkpoint, mode = RUNS[run_id]
    if mode != "automatic":
        return {
            "status": "notApplicableRequestedLanguage",
            "documentCount": len(decisions),
            "detectionCoverage": None,
            "detectionAccuracyWhenResolved": None,
            "routingAccuracyWhenResolved": None,
            "falseEnglishFallbackCount": None,
        }

    resolved_detection = 0
    correct_detection = 0
    resolved_routing = 0
    correct_routing = 0
    false_english = 0
    undetermined = 0
    for document_id, evidence in decisions.items():
        expected = expected_by_document.get(document_id)
        if expected is None:
            raise ValueError(f"{run_id}: language decision has no gold document {document_id}")
        decision = evidence["languageDecision"]
        detected = decision.get("detectedLanguage")
        routed = decision.get("routedLanguage")
        if decision.get("status") == "undetermined":
            undetermined += 1
            if detected is not None or routed is not None:
                raise ValueError(
                    f"{run_id}: undetermined language decision leaked requested-language routing"
                )
        if isinstance(detected, str) and detected:
            resolved_detection += 1
            correct_detection += detected.lower() == expected.lower()
        if isinstance(routed, str) and routed:
            resolved_routing += 1
            correct_routing += routed.lower() == expected.lower()
            false_english += expected.split("-")[0].lower() != "en" \
                and routed.split("-")[0].lower() == "en"
    document_count = len(decisions)
    return {
        "status": "measured",
        "checkpoint": checkpoint,
        "documentCount": document_count,
        "undeterminedDocumentCount": undetermined,
        "detectionCoverage": ratio_zero(resolved_detection, document_count),
        "detectionAccuracyWhenResolved": ratio(correct_detection, resolved_detection),
        "routingCoverage": ratio_zero(resolved_routing, document_count),
        "routingAccuracyWhenResolved": ratio(correct_routing, resolved_routing),
        "falseEnglishFallbackCount": false_english,
    }


def join_metrics(run_evidence: dict[str, dict[str, dict]], run_id: str) -> dict:
    joins = [evidence["exactJoin"] for evidence in run_evidence[run_id].values()]
    output = sum(row["uniqueOutputOccurrenceCount"] for row in joins)
    matched = sum(row["matchedGoldOccurrenceCount"] for row in joins)
    return {
        "goldOccurrenceCount": sum(row["goldOccurrenceCount"] for row in joins),
        "uniqueOutputOccurrenceCount": output,
        "matchedGoldOccurrenceCount": matched,
        "extraOutputOccurrenceCount": sum(row["extraOutputOccurrenceCount"] for row in joins),
        "duplicateOutputOccurrenceCount": sum(
            row["duplicateOutputOccurrenceCount"] for row in joins
        ),
        "boundaryMismatchOutputCount": sum(
            row["boundaryMismatchOutputCount"] for row in joins
        ),
        "predictionToGoldJoinPrecision": ratio(matched, output),
    }


def is_number(value: object) -> bool:
    return isinstance(value, (int, float)) and not isinstance(value, bool) \
        and math.isfinite(float(value))


def combine_gate_statuses(statuses: list[str]) -> str:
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


def natural_endpoint_contracts(freeze: dict, panel: str) -> dict[str, dict]:
    contracts = freeze.get("releaseEndpointContracts")
    if not isinstance(contracts, dict):
        raise ValueError("confirmatory freeze has no release endpoint contracts")
    selected = {
        endpoint_id: contract
        for endpoint_id, contract in contracts.items()
        if isinstance(contract, dict)
        and contract.get("requiredForRelease") is True
        and contract.get("evidenceKind") == "naturalBookCheckpointAnalysis"
        and contract.get("panel") == panel
    }
    expected = NATURAL_ENDPOINT_IDS_BY_PANEL.get(panel)
    if expected is None:
        raise ValueError(f"unsupported natural-book scoring panel: {panel}")
    if set(selected) != expected:
        raise ValueError(
            f"{panel}: frozen natural endpoint set differs from the analyzer contract"
        )
    return selected


def rule_threshold(rules: dict, source: str) -> object:
    prefix = "analysisRules."
    if not source.startswith(prefix):
        raise ValueError(f"unsupported analysis threshold source: {source}")
    value: object = rules
    for component in source[len(prefix):].split("."):
        if not isinstance(value, dict) or component not in value:
            raise ValueError(f"analysis threshold source is missing: {source}")
        value = value[component]
    return value


def gate_result(
    contract: dict,
    status: str,
    *,
    threshold_value: object | None = None,
    **diagnostics: object,
) -> dict:
    source = contract.get("thresholdSource", "endpointRegistry.thresholdValue")
    if source == "endpointRegistry.thresholdValue":
        threshold_value = contract.get("thresholdValue")
    result = {
        "gateID": contract["endpointID"],
        "required": True,
        "status": status,
        "panel": contract["panel"],
        "contrast": contract["contrast"],
        "metric": contract["metric"],
        "direction": contract["direction"],
        "confidenceMethod": contract["confidenceMethod"],
        "thresholdSource": source,
        "thresholdValue": threshold_value,
    }
    result.update(diagnostics)
    return result


def bootstrap_interval(
    comparison: dict,
    metric: str,
    expected_replicates: int,
) -> tuple[dict | None, str | None]:
    bootstrap = comparison.get("bootstrap", {})
    if bootstrap.get("status") != "complete":
        return None, "dependency-group bootstrap is incomplete"
    interval = bootstrap.get("intervals", {}).get(metric)
    if not isinstance(interval, dict):
        return None, f"{metric} bootstrap interval is undefined"
    if interval.get("replicateCount") != expected_replicates:
        return None, (
            f"{metric} has {interval.get('replicateCount')} valid bootstrap replicates; "
            f"{expected_replicates} are required"
        )
    if not is_number(interval.get("lowerBound")) or not is_number(interval.get("upperBound")):
        return None, f"{metric} bootstrap interval bounds are invalid"
    return interval, None


def bootstrap_component_status(
    interval: dict | None,
    direction: str,
    threshold: float,
    semantics: str,
) -> str:
    if interval is None:
        return "inconclusive"
    if semantics == "noninferiority":
        if direction == "higher-is-better":
            return "pass" if float(interval["lowerBound"]) >= -threshold else "fail"
        if direction == "lower-is-better":
            return "pass" if float(interval["upperBound"]) <= threshold else "fail"
    elif semantics == "benefit":
        if direction == "higher-is-better":
            return "pass" if float(interval["lowerBound"]) >= threshold else "fail"
        if direction == "lower-is-better":
            return "pass" if float(interval["upperBound"]) <= -threshold else "fail"
    raise ValueError(f"unsupported bootstrap component semantics: {semantics}/{direction}")


def split_support_reasons(
    split: dict,
    observations: list[dict],
    rules: dict,
) -> list[str]:
    reasons: list[str] = []
    if split.get("status") != "measured":
        return ["actual split events are unavailable for this run"]

    overall_target = rules.get("stoppingEnrollmentRule", {}).get(
        "automaticSplitAdequacyTarget"
    )
    evaluable = split.get("evaluableActualSplitEventCount", 0) or 0
    if not isinstance(overall_target, int) or overall_target <= 0:
        reasons.append("overall evaluable split-event support target is not frozen")
    elif evaluable < overall_target:
        reasons.append(
            f"evaluable split-event support {evaluable} is below frozen target {overall_target}"
        )

    adequacy = rules.get("splitAdequacy", {})
    language_minimum = adequacy.get("minimumEvaluableEventsPerLanguage")
    languages = sorted({row["language"] for row in observations})
    by_language = split.get("evaluableActualSplitEventCountByLanguage", {})
    if not isinstance(language_minimum, int) or language_minimum <= 0:
        reasons.append("per-language split support minimum is not frozen")
    else:
        low_languages = [
            language
            for language in languages
            if int(by_language.get(language, 0)) < language_minimum
        ]
        if low_languages:
            reasons.append(
                "split support is below the frozen per-language minimum for "
                + ", ".join(low_languages)
            )

    dependency_minimum = adequacy.get("minimumEvaluableEventsPerDependencyGroup")
    dependencies = sorted({row["dependencyGroupID"] for row in observations})
    by_dependency = split.get("evaluableActualSplitEventCountByDependencyGroup", {})
    if not isinstance(dependency_minimum, int) or dependency_minimum <= 0:
        reasons.append("dependency-group split support minimum is not frozen")
    else:
        low_dependencies = [
            dependency
            for dependency in dependencies
            if int(by_dependency.get(dependency, 0)) < dependency_minimum
        ]
        if low_dependencies:
            reasons.append(
                "split support is below the frozen dependency-group minimum for "
                f"{len(low_dependencies)} group(s)"
            )
    return reasons


def split_endpoint_status(
    split: dict,
    support_reasons: list[str],
    *,
    threshold: float,
    use_wilson_lower: bool,
) -> tuple[str, list[str], float | None, float | None]:
    interval = split.get("splitPrecisionEvaluableWilson95")
    conservative_interval = split.get("splitPrecisionConservativeWilson95")
    evaluable_value = (
        interval.get("lowerBound")
        if use_wilson_lower and isinstance(interval, dict)
        else split.get("splitPrecisionEvaluable")
    )
    conservative_value = (
        conservative_interval.get("lowerBound")
        if use_wilson_lower and isinstance(conservative_interval, dict)
        else split.get("splitPrecisionConservative")
    )
    reasons = list(support_reasons)
    observed_wrong = split.get("incorrectActualSplitEventCount", 0) or 0
    unassessable = split.get("unassessableActualSplitEventCount", 0) or 0

    if not is_number(evaluable_value):
        reasons.append("split endpoint is undefined")
        return "inconclusive", reasons, None, None
    if float(evaluable_value) < threshold and observed_wrong > 0:
        return (
            "fail",
            ["observed evaluable split decisions violate the frozen endpoint"],
            float(evaluable_value),
            float(conservative_value) if is_number(conservative_value) else None,
        )
    if reasons:
        return (
            "inconclusive",
            reasons,
            float(evaluable_value),
            float(conservative_value) if is_number(conservative_value) else None,
        )
    if is_number(conservative_value) and float(conservative_value) >= threshold:
        return "pass", [], float(evaluable_value), float(conservative_value)
    if unassessable > 0 and float(evaluable_value) >= threshold:
        return (
            "inconclusive",
            ["unassessable split events prevent conservative certification"],
            float(evaluable_value),
            float(conservative_value) if is_number(conservative_value) else None,
        )
    return (
        "fail",
        ["split endpoint does not satisfy the frozen threshold"],
        float(evaluable_value),
        float(conservative_value) if is_number(conservative_value) else None,
    )


def representative_gate_results(
    report: dict,
    rules: dict,
    freeze: dict,
) -> list[dict]:
    contracts = natural_endpoint_contracts(freeze, "representative")
    comparable = rules.get("comparableCoverageAnalysis", {})
    if comparable.get("status") != "frozen":
        raise ValueError("comparable-coverage analysis is not frozen")
    maximum_difference = comparable.get("maximumAbsoluteCoverageDifference")
    if not is_number(maximum_difference):
        raise ValueError("comparable-coverage band is not frozen")

    comparison = report["pairedDeltas"]["A-requested->B-requested"][
        "dependencyGroupPrimary"
    ]
    coverage_delta = comparison["pointDeltas"].get("usefulResolvedCoverage")
    coverage_comparable = (
        is_number(coverage_delta)
        and abs(float(coverage_delta)) <= float(maximum_difference)
    )
    expected_replicates = rules.get("bootstrap", {}).get("replicates")
    if not isinstance(expected_replicates, int) or expected_replicates <= 0:
        raise ValueError("bootstrap replicate count is not frozen")

    endpoints = (
        ("adr0001-b3-precision-benefit", "b3Precision"),
        ("adr0001-b3-recall-benefit", "b3Recall"),
    )
    results = []
    for endpoint_id, metric in endpoints:
        contract = contracts[endpoint_id]
        threshold = contract.get("thresholdValue")
        if not is_number(threshold):
            raise ValueError(f"{endpoint_id}: improvement threshold is not frozen")
        interval, interval_reason = bootstrap_interval(
            comparison,
            metric,
            expected_replicates,
        )
        reasons: list[str] = []
        if not is_number(coverage_delta):
            reasons.append("comparable useful-coverage delta is undefined")
        elif not coverage_comparable:
            reasons.append("native operating points fall outside the frozen coverage band")
        if interval_reason:
            reasons.append(interval_reason)
        status = (
            "inconclusive"
            if reasons
            else "pass"
            if float(interval["lowerBound"]) >= float(threshold)
            else "fail"
        )
        results.append(
            gate_result(
                contract,
                status,
                value=comparison["pointDeltas"].get(metric),
                confidenceInterval=interval,
                coverageComparison={
                    "metric": "usefulResolvedCoverage",
                    "delta": coverage_delta,
                    "maximumAbsoluteDifference": maximum_difference,
                    "comparable": coverage_comparable,
                },
                reasons=reasons,
            )
        )
    for endpoint_id, metric in (
        ("adr0001-false-merge-noninferiority", "falseMergePairRate"),
        ("adr0001-false-split-noninferiority", "falseSplitPairRate"),
    ):
        contract = contracts[endpoint_id]
        margin = rule_threshold(rules, contract["thresholdSource"])
        if not is_number(margin):
            raise ValueError(f"{endpoint_id}: safety margin is not frozen")
        interval, reason = bootstrap_interval(
            comparison,
            metric,
            expected_replicates,
        )
        status = (
            "inconclusive"
            if interval is None
            else "pass"
            if float(interval["upperBound"]) <= float(margin)
            else "fail"
        )
        results.append(
            gate_result(
                contract,
                status,
                threshold_value=margin,
                value=comparison["pointDeltas"].get(metric),
                confidenceInterval=interval,
                reasons=[reason] if reason else [],
            )
        )
    return results


def ordinary_gate_results(
    report: dict,
    observations: list[dict],
    rules: dict,
    freeze: dict,
) -> list[dict]:
    contracts = natural_endpoint_contracts(freeze, "ordinaryOccurrence")
    scope = rules.get("productGuardrailScope", {})
    candidate_runs = scope.get("candidateRunIDs")
    yield_contrasts = scope.get("correctOutputYieldLossContrasts")
    if candidate_runs != ["B-requested", "C-requested", "C-automatic"]:
        raise ValueError("candidate run scope is not frozen as expected")
    if not isinstance(yield_contrasts, list) or not yield_contrasts:
        raise ValueError("correct-output yield-loss contrasts are not frozen")
    expected_replicates = rules.get("bootstrap", {}).get("replicates")
    if not isinstance(expected_replicates, int) or expected_replicates <= 0:
        raise ValueError("bootstrap replicate count is not frozen")
    confidence = float(rules.get("bootstrap", {}).get("confidenceInterval", 0.95))
    seed = int(rules.get("bootstrap", {}).get("seed", 20261002))

    results: list[dict] = []

    for endpoint_id, use_wilson_lower in (
        ("split-decision-precision", False),
        ("split-decision-wilson-lower", True),
    ):
        contract = contracts[endpoint_id]
        threshold = contract.get("thresholdValue")
        if not is_number(threshold):
            raise ValueError(f"{endpoint_id}: split threshold is not frozen")
        run_results = []
        for run_id in candidate_runs:
            split = report["runReports"][run_id]["splitEvents"]
            support_reasons = split_support_reasons(split, observations, rules)
            status, reasons, value, conservative_value = split_endpoint_status(
                split,
                support_reasons,
                threshold=float(threshold),
                use_wilson_lower=use_wilson_lower,
            )
            run_results.append(
                {
                    "runID": run_id,
                    "status": status,
                    "value": value,
                    "conservativeValue": conservative_value,
                    "evaluableSplitEventCount": split.get("evaluableActualSplitEventCount"),
                    "unassessableSplitEventCount": split.get("unassessableActualSplitEventCount"),
                    "reasons": reasons,
                }
            )
        numeric_values = [
            row["value"] for row in run_results if is_number(row["value"])
        ]
        results.append(
            gate_result(
                contract,
                combine_gate_statuses([row["status"] for row in run_results]),
                value=min(numeric_values) if numeric_values else None,
                runResults=run_results,
            )
        )

    contract = contracts["false-merge-noninferiority"]
    margin = rule_threshold(rules, contract["thresholdSource"])
    if not is_number(margin):
        raise ValueError("false-merge non-inferiority margin is not frozen")
    comparison = report["pairedDeltas"]["B-requested->C-requested"][
        "dependencyGroupPrimary"
    ]
    interval, reason = bootstrap_interval(
        comparison,
        "falseMergePairRate",
        expected_replicates,
    )
    status = (
        "inconclusive"
        if interval is None
        else "pass"
        if float(interval["upperBound"]) <= float(margin)
        else "fail"
    )
    results.append(
        gate_result(
            contract,
            status,
            threshold_value=margin,
            value=comparison["pointDeltas"].get("falseMergePairRate"),
            confidenceInterval=interval,
            reasons=[reason] if reason else [],
        )
    )

    for endpoint_id, metric in (
        ("predicted-merge-impurity", "predictedMergeImpurity"),
        ("collision-affected-occurrence-rate", "collisionAffectedOccurrenceRate"),
    ):
        contract = contracts[endpoint_id]
        threshold = rule_threshold(rules, contract["thresholdSource"])
        if not is_number(threshold):
            raise ValueError(f"{endpoint_id}: merge-safety threshold is not frozen")
        run_results = []
        for run_id in candidate_runs:
            value = equal_work_family_metrics(observations, run_id).get(metric)
            status = (
                "inconclusive"
                if not is_number(value)
                else "pass"
                if float(value) <= float(threshold)
                else "fail"
            )
            run_results.append({"runID": run_id, "status": status, "value": value})
        numeric_values = [
            row["value"] for row in run_results if is_number(row["value"])
        ]
        results.append(
            gate_result(
                contract,
                combine_gate_statuses([row["status"] for row in run_results]),
                threshold_value=threshold,
                value=max(numeric_values) if numeric_values else None,
                runResults=run_results,
            )
        )

    for endpoint_id, metric in (
        ("useful-coverage", "usefulResolvedCoverage"),
        ("direct-evidence-burden", "directEvidenceOnlyBurden"),
    ):
        contract = contracts[endpoint_id]
        thresholds = rule_threshold(rules, contract["thresholdSource"])
        if not isinstance(thresholds, dict) or not thresholds:
            raise ValueError(f"{endpoint_id}: per-language thresholds are not frozen")
        cell_results = []
        for run_id in candidate_runs:
            for language, threshold in sorted(thresholds.items()):
                if not is_number(threshold):
                    raise ValueError(f"{endpoint_id}: {language} threshold is not frozen")
                scoped = [row for row in observations if row["language"] == language]
                value = equal_work_family_metrics(scoped, run_id).get(metric) if scoped else None
                if not is_number(value):
                    status = "inconclusive"
                elif contract["direction"] == "higher-is-better":
                    status = "pass" if float(value) >= float(threshold) else "fail"
                else:
                    status = "pass" if float(value) <= float(threshold) else "fail"
                cell_results.append(
                    {
                        "runID": run_id,
                        "language": language,
                        "status": status,
                        "value": value,
                        "thresholdValue": threshold,
                    }
                )
        results.append(
            gate_result(
                contract,
                combine_gate_statuses([row["status"] for row in cell_results]),
                threshold_value=thresholds,
                cells=cell_results,
            )
        )

    contract = contracts["correct-output-yield-loss"]
    yield_thresholds = rule_threshold(rules, contract["thresholdSource"])
    if not isinstance(yield_thresholds, dict) or not yield_thresholds:
        raise ValueError("correct-output yield-loss thresholds are not frozen")
    yield_cells = []
    for contrast_index, contrast in enumerate(yield_contrasts):
        try:
            reference, candidate = contrast.split("->", 1)
        except ValueError as error:
            raise ValueError(f"invalid frozen yield-loss contrast: {contrast}") from error
        if reference not in RUNS or candidate not in RUNS:
            raise ValueError(f"unsupported frozen yield-loss contrast: {contrast}")
        for language_index, (language, threshold) in enumerate(sorted(yield_thresholds.items())):
            if not is_number(threshold):
                raise ValueError(f"yield-loss threshold for {language} is not frozen")
            scoped = [row for row in observations if row["language"] == language]
            if not scoped:
                yield_cells.append(
                    {
                        "contrast": contrast,
                        "language": language,
                        "status": "inconclusive",
                        "value": None,
                        "confidenceInterval": None,
                        "thresholdValue": threshold,
                        "reasons": ["no approved occurrences exist for the required language"],
                    }
                )
                continue
            comparison = paired_bootstrap(
                scoped,
                reference,
                candidate,
                expected_replicates,
                confidence,
                seed + 1000 + contrast_index * 10 + language_index,
                cluster_field="dependencyGroupID",
            )
            interval, reason = bootstrap_interval(
                comparison,
                "correctOutputYield",
                expected_replicates,
            )
            delta = comparison["pointDeltas"].get("correctOutputYield")
            loss_interval = (
                {
                    "lowerBound": -float(interval["upperBound"]),
                    "upperBound": -float(interval["lowerBound"]),
                    "replicateCount": interval["replicateCount"],
                }
                if interval is not None
                else None
            )
            loss = -float(delta) if is_number(delta) else None
            status = (
                "inconclusive"
                if loss_interval is None or loss is None
                else "pass"
                if float(loss_interval["upperBound"]) <= float(threshold)
                else "fail"
            )
            yield_cells.append(
                {
                    "contrast": contrast,
                    "language": language,
                    "status": status,
                    "value": loss,
                    "confidenceInterval": loss_interval,
                    "thresholdValue": threshold,
                    "reasons": [reason] if reason else [],
                }
            )
    results.append(
        gate_result(
            contract,
            combine_gate_statuses([row["status"] for row in yield_cells]),
            threshold_value=yield_thresholds,
            cells=yield_cells,
        )
    )

    contract = contracts["c-automatic-quality-noninferiority"]
    automatic = rules.get("automaticQualityNonInferiority", {})
    if automatic.get("status") != "frozen":
        raise ValueError("automatic-quality non-inferiority analysis is not frozen")
    comparison = report["pairedDeltas"]["B-requested->C-automatic"][
        "dependencyGroupPrimary"
    ]
    component_results = []
    for component in automatic.get("components", []):
        metric = component.get("metric")
        direction = component.get("direction")
        margin = component.get("nonInferiorityMargin")
        if metric not in BOOTSTRAP_METRICS or not is_number(margin):
            raise ValueError(f"unsupported frozen automatic-quality component: {metric}")
        expected_direction = (
            "higher-is-better"
            if metric in HIGHER_IS_BETTER_METRICS
            else "lower-is-better"
        )
        if direction != expected_direction:
            raise ValueError(f"automatic-quality direction is incompatible for {metric}")
        interval, reason = bootstrap_interval(comparison, metric, expected_replicates)
        delta = comparison["pointDeltas"].get(metric)
        status = bootstrap_component_status(
            interval,
            direction,
            float(margin),
            "noninferiority",
        )
        component_results.append(
            {
                "metric": metric,
                "direction": direction,
                "nonInferiorityMargin": margin,
                "status": status,
                "value": delta,
                "confidenceInterval": interval,
                "reasons": [reason] if reason else [],
            }
        )
    if not component_results:
        raise ValueError("automatic-quality non-inferiority has no frozen components")
    automatic_status = combine_gate_statuses(
        [row["status"] for row in component_results]
    )
    violation_count = sum(row["status"] == "fail" for row in component_results)
    results.append(
        gate_result(
            contract,
            automatic_status,
            value=violation_count,
            componentResults=component_results,
            inconclusiveComponentCount=sum(
                row["status"] == "inconclusive" for row in component_results
            ),
        )
    )

    contract = contracts["a-to-c-automatic-net-benefit"]
    net_benefit = rules.get("architectureNetBenefit", {})
    if net_benefit.get("status") != "frozen":
        raise ValueError("architecture net-benefit analysis is not frozen")
    comparison = report["pairedDeltas"]["A-requested->C-automatic"][
        "dependencyGroupPrimary"
    ]
    net_component_results = []
    for component in net_benefit.get("components", []):
        metric = component.get("metric")
        direction = component.get("direction")
        minimum_benefit = component.get("minimumBenefit")
        if metric not in BOOTSTRAP_METRICS \
                or not is_number(minimum_benefit) \
                or float(minimum_benefit) <= 0:
            raise ValueError(f"unsupported frozen architecture net-benefit component: {metric}")
        expected_direction = (
            "higher-is-better"
            if metric in HIGHER_IS_BETTER_METRICS
            else "lower-is-better"
        )
        if direction != expected_direction:
            raise ValueError(f"architecture net-benefit direction is incompatible for {metric}")
        interval, reason = bootstrap_interval(comparison, metric, expected_replicates)
        delta = comparison["pointDeltas"].get(metric)
        status = bootstrap_component_status(
            interval,
            direction,
            float(minimum_benefit),
            "benefit",
        )
        net_component_results.append(
            {
                "metric": metric,
                "direction": direction,
                "minimumBenefit": minimum_benefit,
                "status": status,
                "value": delta,
                "confidenceInterval": interval,
                "reasons": [reason] if reason else [],
            }
        )
    if not net_component_results:
        raise ValueError("architecture net-benefit has no frozen components")
    net_status = combine_gate_statuses(
        [row["status"] for row in net_component_results]
    )
    results.append(
        gate_result(
            contract,
            net_status,
            value=sum(row["status"] == "fail" for row in net_component_results),
            componentResults=net_component_results,
            inconclusiveComponentCount=sum(
                row["status"] == "inconclusive" for row in net_component_results
            ),
        )
    )
    return results


def finalize_confirmatory_natural_evidence(
    report: dict,
    observations: list[dict],
    rules: dict,
    freeze: dict,
    freeze_sha256: str,
) -> dict:
    panel = report.get("goldPanel")
    if panel == "representative":
        gates = representative_gate_results(report, rules, freeze)
    elif panel == "ordinaryOccurrence":
        gates = ordinary_gate_results(report, observations, rules, freeze)
    else:
        raise ValueError("confirmatory natural evidence has an unsupported scoring panel")
    report.update(
        {
            "evidenceKind": "naturalBookCheckpointAnalysis",
            "panel": panel,
            "freezeSHA256": freeze_sha256,
            "endpointRegistrySHA256": freeze.get("endpointRegistrySHA256"),
            "gateResults": gates,
            "status": combine_gate_statuses([gate["status"] for gate in gates]),
        }
    )
    return report


def analyze(
    corpus: dict,
    gold: dict,
    observations: list[dict],
    rules: dict,
    run_evidence: dict[str, dict[str, dict]],
) -> dict:
    macro_dimensions = rules.get("reporting", {}).get(
        "macroGroupings",
        ["document", "workFamilyID", "genre", "language", "documentFormat"],
    )
    dimensions = list(
        dict.fromkeys([
            *macro_dimensions,
            *rules.get("plannedStratification", []),
            "dependencyGroupID",
        ])
    )
    run_reports: dict[str, dict] = {}
    for run_id in RUN_IDS:
        strata = {
            dimension: grouped_metrics(observations, run_id, dimension)
            for dimension in dimensions
        }
        run_reports[run_id] = {
            "micro": metrics(observations, run_id),
            "strata": strata,
            "macroMeans": {
                dimension: macro_mean(groups)
                for dimension, groups in strata.items()
            },
            "splitEvents": split_event_metrics(observations, run_evidence, run_id),
            "languageDecision": language_decision_metrics(observations, run_evidence, run_id),
            "exactJoin": join_metrics(run_evidence, run_id),
        }

    bootstrap = rules.get("bootstrap", {})
    replicates = bootstrap.get("replicates")
    confidence = float(bootstrap.get("confidenceInterval", 0.95))
    seed = int(bootstrap.get("seed", 20261002))
    paired = {}
    comparisons = (
        ("A-requested", "B-requested"),
        ("B-requested", "C-requested"),
        ("B-requested", "C-automatic"),
        ("A-requested", "C-requested"),
        ("C-requested", "C-automatic"),
    )
    for index, (lhs, rhs) in enumerate(comparisons):
        paired[f"{lhs}->{rhs}"] = {
            "dependencyGroupPrimary": paired_bootstrap(
                observations,
                lhs,
                rhs,
                replicates,
                confidence,
                seed + index,
                cluster_field="dependencyGroupID",
            ),
            "workFamilySensitivity": paired_bootstrap(
                observations,
                lhs,
                rhs,
                replicates,
                confidence,
                seed + 100 + index,
                cluster_field="workFamilyID",
            ),
        }

    gates = rules.get("hardGates", {})
    stopping_rule = rules.get("stoppingEnrollmentRule", {})
    split_target = stopping_rule.get("automaticSplitAdequacyTarget")
    split_adequacy_rules = rules.get("splitAdequacy", {})
    language_minimum = split_adequacy_rules.get("minimumEvaluableEventsPerLanguage")
    dependency_minimum = split_adequacy_rules.get(
        "minimumEvaluableEventsPerDependencyGroup"
    )
    gate_reports = {}
    for run_id in ("B-requested", "C-requested", "C-automatic"):
        split = run_reports[run_id]["splitEvents"]
        precision = split.get("splitPrecisionEvaluable")
        interval = split.get("splitPrecisionEvaluableWilson95")
        conservative = split.get("splitPrecisionConservative")
        conservative_interval = split.get("splitPrecisionConservativeWilson95")
        observed_wrong = split.get("incorrectActualSplitEventCount", 0) or 0
        evaluable = split.get("evaluableActualSplitEventCount", 0) or 0
        unassessable = split.get("unassessableActualSplitEventCount", 0) or 0
        precision_target = gates.get("splitPrecisionMinimum")
        wilson_target = gates.get("splitPrecisionWilson95LowerMinimum")

        status = "inconclusive"
        reasons: list[str] = []
        if split.get("status") != "measured":
            reasons.append("actual split events are unavailable for this run")
        elif not isinstance(split_target, int) or split_target <= 0:
            reasons.append("overall evaluable split-event support target is not frozen")
        elif evaluable < split_target:
            reasons.append(
                f"evaluable split-event support {evaluable} is below frozen target {split_target}"
            )
        if not isinstance(language_minimum, int) or language_minimum <= 0:
            reasons.append("per-language split support minimum is not frozen")
        elif any(
            count < language_minimum
            for count in split.get("evaluableActualSplitEventCountByLanguage", {}).values()
        ):
            reasons.append("at least one language is below its frozen split support minimum")
        if not isinstance(dependency_minimum, int) or dependency_minimum <= 0:
            reasons.append("dependency-group split support minimum is not frozen")
        elif any(
            count < dependency_minimum
            for count in split.get(
                "evaluableActualSplitEventCountByDependencyGroup", {}
            ).values()
        ):
            reasons.append("at least one dependency group is below its frozen split support minimum")

        observed_precision_failure = (
            isinstance(precision_target, (int, float))
            and isinstance(wilson_target, (int, float))
            and precision is not None
            and interval is not None
            and (
                precision < precision_target
                or interval["lowerBound"] < wilson_target
            )
        )
        if observed_precision_failure and observed_wrong > 0:
            status = "fail"
            reasons = ["observed evaluable split decisions violate the frozen precision gate"]
        elif not reasons:
            conservative_pass = (
                isinstance(precision_target, (int, float))
                and isinstance(wilson_target, (int, float))
                and conservative is not None
                and conservative_interval is not None
                and conservative >= precision_target
                and conservative_interval["lowerBound"] >= wilson_target
            )
            if conservative_pass:
                status = "pass"
            elif unassessable > 0:
                status = "inconclusive"
                reasons.append(
                    "conservative split gate fails only after counting unassessable events as incorrect"
                )
            else:
                status = "fail"
                reasons.append("split precision gate is not satisfied")

        gate_reports[run_id] = {
            "status": status,
            "reasons": reasons,
            "minimumEvaluableEvents": split_target,
            "minimumEvaluableEventsPerLanguage": language_minimum,
            "minimumEvaluableEventsPerDependencyGroup": dependency_minimum,
            "splitPrecisionTarget": precision_target,
            "splitPrecisionWilson95LowerTarget": wilson_target,
            "evaluableSplitEventCount": evaluable,
            "unassessableSplitEventCount": unassessable,
            "splitPrecisionEvaluable": precision,
            "splitPrecisionEvaluableWilson95": interval,
            "splitPrecisionConservative": conservative,
            "splitPrecisionConservativeWilson95": conservative_interval,
        }

    margins = rules.get("nonInferiorityMargins", {})
    false_merge_margin = margins.get("falseMergeRate")
    primary_b_to_c = paired["B-requested->C-requested"]["dependencyGroupPrimary"]
    false_merge_interval = (
        primary_b_to_c.get("bootstrap", {})
        .get("intervals", {})
        .get("falseMergePairRate")
        if primary_b_to_c.get("bootstrap", {}).get("status") == "complete"
        else None
    )
    if isinstance(false_merge_margin, (int, float)):
        false_merge_noninferiority = {
            "status": "evaluated" if false_merge_interval is not None else "notEvaluable",
            "direction": "lower-is-better",
            "maximumAcceptableIncrease": false_merge_margin,
            "delta": primary_b_to_c["pointDeltas"]["falseMergePairRate"],
            "bootstrapInterval": false_merge_interval,
            "passed": (
                false_merge_interval is not None
                and false_merge_interval["upperBound"] <= false_merge_margin
            ),
        }
    else:
        false_merge_noninferiority = {
            "status": "marginNotFrozen",
            "direction": "lower-is-better",
            "maximumAcceptableIncrease": None,
        }

    decision_metrics = (
        ("correctOutputYield", None),
        ("usefulResolvedCoverage", None),
        ("incorrectResolvedBurden", None),
        ("abstentionRate", None),
        ("missingOutputRate", None),
        ("directEvidenceOnlyBurden", None),
        ("b3Precision", None),
        ("b3Recall", None),
        ("b3F1", None),
        ("falseSplitPairRate", None),
        ("falseMergePairRate", "nonInferiority:falseMergeRate"),
        ("predictedMergeImpurity", None),
        ("collisionAffectedOccurrenceRate", None),
        ("withinGoldLemmaFalseMergePairRate", None),
    )
    decision_table = []
    for field, gate in decision_metrics:
        values = {
            run_id: run_reports[run_id]["micro"].get(field)
            for run_id in RUN_IDS
        }
        decision_table.append(
            {
                "metric": field,
                **values,
                "A-requested->B-requested": (
                    values["B-requested"] - values["A-requested"]
                    if values["A-requested"] is not None
                    and values["B-requested"] is not None
                    else None
                ),
                "B-requested->C-requested": (
                    values["C-requested"] - values["B-requested"]
                    if values["B-requested"] is not None
                    and values["C-requested"] is not None
                    else None
                ),
                "C-requested->C-automatic": (
                    values["C-automatic"] - values["C-requested"]
                    if values["C-requested"] is not None
                    and values["C-automatic"] is not None
                    else None
                ),
                "gate": gate,
                "comparisonScope": (
                    "requested-language A/B/C isolates adapter/reconciliation changes; "
                    "C requested-to-automatic isolates language-detection effects"
                ),
            }
        )

    routing = {
        run_id: run_reports[run_id]["languageDecision"] for run_id in RUN_IDS
    }
    join_diagnostics = {run_id: run_reports[run_id]["exactJoin"] for run_id in RUN_IDS}

    return {
        "schemaVersion": 3,
        "protocolVersion": corpus.get("protocolVersion"),
        "checkpoints": corpus.get("checkpoints"),
        "dataRole": gold.get("dataRole"),
        "goldPanel": gold.get("panel"),
        "goldStatus": gold.get("status"),
        "approvedOccurrenceCount": len(observations),
        "runReports": run_reports,
        "primaryEstimand": {
            "unit": "equal work-family macro",
            "description": (
                "Each work family receives equal weight in the primary descriptive lexical estimand; "
                "dependency groups are used for uncertainty, not as estimand weights."
            ),
            "runValues": {
                run_id: equal_work_family_metrics(observations, run_id)
                for run_id in RUN_IDS
            },
        },
        "pairedDeltas": paired,
        "decisionTable": decision_table,
        "actualSplitGateDiagnostics": gate_reports,
        "nonInferiorityDiagnostics": {
            "falseMergeRateBRequestedToCRequested": false_merge_noninferiority,
            "assessmentInstabilityBRequestedToCRequested": {
                "status": "notMeasuredByThisAnalyzer",
                "frozenMargin": margins.get("assessmentInstability"),
            },
        },
        "routingDiagnostics": routing,
        "exactJoinDiagnostics": join_diagnostics,
        "metricInterpretation": {
            "samplingPopulation": (
                "Ordinary-occurrence estimates apply to every eligible lexical token inside the "
                "frozen selected scoring source units, including singletons and varied inflections; "
                "they are not whole-library exposure estimates without valid design weights."
                if gold.get("panel") == "ordinaryOccurrence"
                else
                "Reconciliation-panel estimates apply to repeated canonical-surface candidates "
                "with at least two sampled occurrences that are eligible for lexical reconciliation; "
                "they are not estimates over arbitrary vocabulary occurrences in all books."
            ),
            "fixedDenominatorOutcomes": (
                "Every approved occurrence is exactly one of correct resolved, incorrect/conflicting "
                "resolved, explicit abstention/residual, or missing exact-range output."
            ),
            "b3AndPairMetrics": (
                "B3 and pair-error metrics use resolved occurrences; interpret them jointly with "
                "usefulResolvedCoverage, correctOutputYield, abstentionRate, and missingOutputRate."
            ),
            "actualSplitEvents": (
                "Split precision counts emitted VocabularyLexicalReconciler resolvedSplit operations. "
                "Gold-anchor fragmentation from occurrence assignments remains a diagnostic only."
            ),
            "falseMergePairRate": (
                "Rate of resolved within-document occurrence pairs with different gold lexical keys "
                "that collide on the same predicted lexical key, including cross-lemma collisions."
            ),
            "predictedMergeImpurity": (
                "Occurrence-weighted minority-gold mass inside impure predicted clusters; "
                "collisionAffectedOccurrenceRate reports all occurrences touched by such clusters."
            ),
            "withinGoldLemmaFalseMergePairRate": (
                "Narrow diagnostic restricted to different gold lexical keys within the same gold lemma anchor."
            ),
        },
        "notMeasuredByThisAnalyzer": [
            "automatic splits with NLP deliberately unavailable",
            "definition-provider routing",
            "difficulty-provider routing",
            "cross-language persistence/cache isolation",
            "assessment question-path and deck consequences",
            "controlled PDF/EPUB/DOCX semantic parity",
        ],
    }


def self_test() -> None:
    def prediction(
        key: str | None,
        *,
        routed_language: str | None = "en",
        detected_language: str | None = None,
        assignment_count: int = 1,
        resolution_state: str | None = None,
        assessment_identity_policy: str | None = None,
    ) -> dict:
        return {
            "predictedLexicalKey": key,
            "distinctResolvedKeyCount": 1 if key else 0,
            "assignmentCount": assignment_count,
            "duplicateAssignmentCount": 0,
            "hasConflictingResolvedAssignments": False,
            "resolutionState": resolution_state or ("resolvedSingle" if key else "unresolved"),
            "assessmentIdentityPolicy": assessment_identity_policy,
            "routedLanguage": routed_language,
            "detectedLanguage": detected_language,
            "providers": [],
        }

    noun = lexical_key("en", "record", "noun")
    verb = lexical_key("en", "record", "verb")
    old = lexical_key("en", "record", "unknown")
    archive_noun = lexical_key("en", "archive", "noun")
    archive_old = lexical_key("en", "archive", "unknown")
    orphan_noun = lexical_key("en", "orphan", "noun")
    orphan_old = lexical_key("en", "orphan", "unknown")
    draft_noun = lexical_key("en", "draft", "noun")
    draft_old = lexical_key("en", "draft", "unknown")
    observations: list[dict] = []
    for index, gold_key in enumerate((noun, verb)):
        observations.append(
            {
                "documentID": "book-1",
                "workFamilyID": "work-1",
                "dependencyGroupID": "dependency-1",
                "authorCluster": "author-1",
                "genre": "fiction",
                "language": "en",
                "documentFormat": "pdf",
                "occurrenceID": str(index),
                "physicalOccurrenceID": f"p{index}",
                "goldAnchor": "en|record",
                "goldLexicalKey": gold_key,
                "predictions": {
                    "A-requested": prediction(old, detected_language=None),
                    "B-requested": prediction(gold_key, detected_language=None),
                    "C-requested": prediction(gold_key, detected_language=None),
                    "C-automatic": prediction(
                        gold_key,
                        routed_language="en",
                        detected_language="en",
                    ),
                },
            }
        )
    observations.append(
        {
            "documentID": "book-1",
            "workFamilyID": "work-1",
            "dependencyGroupID": "dependency-1",
            "authorCluster": "author-1",
            "genre": "fiction",
            "language": "en",
            "documentFormat": "pdf",
            "occurrenceID": "2",
            "physicalOccurrenceID": "p2",
            "goldAnchor": "en|archive",
            "goldLexicalKey": archive_noun,
            "predictions": {
                "A-requested": prediction(archive_old, detected_language=None),
                "B-requested": prediction(archive_noun, detected_language=None),
                "C-requested": prediction(archive_noun, detected_language=None),
                "C-automatic": prediction(
                    noun,
                    routed_language="en",
                    detected_language="en",
                ),
            },
        }
    )
    observations.extend(
        [
            {
                "documentID": "book-2",
                "workFamilyID": "work-2",
                "dependencyGroupID": "dependency-2",
                "authorCluster": "author-2",
                "genre": "nonfiction",
                "language": "en",
                "documentFormat": "epub",
                "occurrenceID": "3",
                "physicalOccurrenceID": "p3",
                "goldAnchor": "en|orphan",
                "goldLexicalKey": orphan_noun,
                "predictions": {
                    "A-requested": prediction(orphan_old, detected_language=None),
                    "B-requested": prediction(orphan_noun, detected_language=None),
                    "C-requested": prediction(orphan_noun, detected_language=None),
                    "C-automatic": prediction(
                        None,
                        routed_language="en",
                        detected_language="en",
                        assignment_count=0,
                    ),
                },
            },
            {
                "documentID": "book-2",
                "workFamilyID": "work-2",
                "dependencyGroupID": "dependency-2",
                "authorCluster": "author-2",
                "genre": "nonfiction",
                "language": "en",
                "documentFormat": "epub",
                "occurrenceID": "4",
                "physicalOccurrenceID": "p4",
                "goldAnchor": "en|draft",
                "goldLexicalKey": draft_noun,
                "predictions": {
                    "A-requested": prediction(draft_old, detected_language=None),
                    "B-requested": prediction(draft_noun, detected_language=None),
                    "C-requested": prediction(draft_noun, detected_language=None),
                    "C-automatic": prediction(
                        None,
                        routed_language="en",
                        detected_language="en",
                        assessment_identity_policy="directEvidenceOnly",
                    ),
                },
            },
        ]
    )
    add_gold_strata(observations)
    if {row["goldPartition"] for row in observations} != {"singlePOS", "multiplePOS"}:
        raise AssertionError("self-test gold partition stratification changed")
    if {row["occurrenceCountBand"] for row in observations} != {"1", "2-3"}:
        raise AssertionError("self-test occurrence-count stratification changed")
    before = metrics(observations, "A-requested")
    after = metrics(observations, "B-requested")
    contaminated = metrics(observations, "C-automatic")
    if before["withinGoldLemmaFalseMergePairRate"] != 1.0:
        raise AssertionError("self-test baseline within-lemma false merge was not detected")
    if contaminated["withinGoldLemmaFalseMergePairRate"] != 0.0:
        raise AssertionError("self-test within-lemma metric incorrectly counted cross-lemma collision")
    if contaminated["falseMergePairRate"] != 1 / 3:
        raise AssertionError("self-test broad false-merge metric missed cross-lemma collision")
    if contaminated["predictedMergeImpurity"] != 1 / 3:
        raise AssertionError("self-test predicted-merge impurity changed")
    if contaminated["collisionAffectedOccurrenceRate"] != 2 / 3:
        raise AssertionError("self-test collision-affected occurrence rate changed")
    if (
        contaminated["correctResolvedCount"],
        contaminated["incorrectResolvedCount"],
        contaminated["abstainedCount"],
        contaminated["missingOutputCount"],
    ) != (2, 1, 1, 1):
        raise AssertionError("self-test C/W/U/M fixed denominator partition changed")
    if after["jointLemmaPartOfSpeechAccuracyWhenResolved"] != 1.0:
        raise AssertionError("self-test correct split was not scored correctly")
    if after["goldAnchorFragmentationCount"] != 1:
        raise AssertionError("self-test gold-anchor fragmentation diagnostic changed")

    requested_decision = {
        "mode": "requested",
        "requestedLanguage": "en",
        "detectedLanguage": None,
        "routedLanguage": "en",
        "provenance": "requestedLanguage",
        "status": "resolved",
        "undeterminedReason": None,
    }
    automatic_decision = {
        "mode": "automatic",
        "requestedLanguage": "en",
        "detectedLanguage": "en",
        "routedLanguage": "en",
        "provenance": "languageRecognizer",
        "status": "resolved",
        "undeterminedReason": None,
    }
    split_event = {
        "decisionID": "self-test-split",
        "anchorKey": "en|record",
        "resolutionState": "resolvedSplit",
        "memberPhysicalOccurrenceIDs": ["p0", "p1"],
        "children": [
            {"lexicalKey": noun, "assignedPhysicalOccurrenceIDs": ["p0"]},
            {"lexicalKey": verb, "assignedPhysicalOccurrenceIDs": ["p1"]},
        ],
        "residualPhysicalOccurrenceIDs": [],
        "support": [],
        "providers": [],
        "reconcilerVersion": "self-test",
    }
    run_evidence: dict[str, dict[str, dict]] = {run_id: {} for run_id in RUN_IDS}
    for run_id in RUN_IDS:
        for document_id in ("book-1", "book-2"):
            run_evidence[run_id][document_id] = {
                "splitEventCapability": (
                    "unavailableHistoricalBaseline"
                    if run_id == "A-requested"
                    else "actualReconcilerEvents"
                ),
                "splitEvents": (
                    [split_event]
                    if run_id == "C-requested" and document_id == "book-1"
                    else []
                ),
                "languageDecision": (
                    automatic_decision if run_id == "C-automatic" else requested_decision
                ),
                "executionStatus": "completed",
                "exactJoin": {
                    "goldOccurrenceCount": 3 if document_id == "book-1" else 2,
                    "uniqueOutputOccurrenceCount": 3 if document_id == "book-1" else 2,
                    "matchedGoldOccurrenceCount": 3 if document_id == "book-1" else 2,
                    "extraOutputOccurrenceCount": 0,
                    "duplicateOutputOccurrenceCount": 0,
                    "boundaryMismatchOutputCount": 0,
                    "predictionToGoldJoinPrecision": 1.0,
                },
            }

    b_split = split_event_metrics(observations, run_evidence, "B-requested")
    c_split = split_event_metrics(observations, run_evidence, "C-requested")
    if b_split["actualSplitEventCount"] != 0:
        raise AssertionError("gold-anchor fragmentation was incorrectly treated as an actual split event")
    if c_split["actualSplitEventCount"] != 1 or c_split["correctActualSplitEventCount"] != 1:
        raise AssertionError("self-test actual split decision accounting changed")
    if c_split["childAssignmentAccuracyWhenAssigned"] != 1.0:
        raise AssertionError("self-test split child-assignment scoring changed")

    boot = paired_bootstrap(
        observations,
        "A-requested",
        "B-requested",
        50,
        0.95,
        7,
        cluster_field="dependencyGroupID",
    )
    if boot["bootstrap"]["status"] != "complete":
        raise AssertionError("self-test bootstrap did not run")
    report = analyze(
        {"protocolVersion": "self-test"},
        {"dataRole": "development", "panel": "representative", "status": "development"},
        observations,
        {
            "bootstrap": {"replicates": None},
            "hardGates": {
                "splitPrecisionMinimum": 0.98,
                "splitPrecisionWilson95LowerMinimum": 0.95,
            },
            "stoppingEnrollmentRule": {"automaticSplitAdequacyTarget": 250},
            "splitAdequacy": {
                "minimumEvaluableEventsPerLanguage": None,
                "minimumEvaluableEventsPerDependencyGroup": None,
            },
        },
        run_evidence,
    )
    if report["routingDiagnostics"]["C-requested"]["status"] != "notApplicableRequestedLanguage":
        raise AssertionError("self-test requested-language routing was treated as detection evidence")
    automatic_routing = report["routingDiagnostics"]["C-automatic"]
    if automatic_routing["detectionAccuracyWhenResolved"] != 1.0:
        raise AssertionError("self-test automatic language accuracy was not evaluated against gold")
    if report["actualSplitGateDiagnostics"]["C-requested"]["status"] != "inconclusive":
        raise AssertionError("self-test unfrozen per-stratum split support did not stay inconclusive")

    support_observations = list(observations)
    support_observations.append({
        **observations[0],
        "documentID": "book-de",
        "workFamilyID": "work-de",
        "dependencyGroupID": "dependency-de",
        "language": "de",
    })
    support_rules = {
        "stoppingEnrollmentRule": {"automaticSplitAdequacyTarget": 1},
        "splitAdequacy": {
            "minimumEvaluableEventsPerLanguage": 1,
            "minimumEvaluableEventsPerDependencyGroup": 1,
        },
    }
    missing_stratum_reasons = split_support_reasons(
        c_split,
        support_observations,
        support_rules,
    )
    if not any("de" in reason for reason in missing_stratum_reasons):
        raise AssertionError("zero-event required language disappeared from split support accounting")
    if not any("dependency-group" in reason for reason in missing_stratum_reasons):
        raise AssertionError("zero-event dependency group disappeared from split support accounting")

    representative_contracts = {
        endpoint_id: {
            "endpointID": endpoint_id,
            "evidenceKind": "naturalBookCheckpointAnalysis",
            "panel": "representative",
            "contrast": "A-requested->B-requested",
            "metric": metric,
            "direction": "higher-is-better",
            "confidenceMethod": "dependency-group-bootstrap-95-two-sided",
            "requiredForRelease": True,
            "thresholdValue": 0.01,
        }
        for endpoint_id, metric in (
            ("adr0001-b3-precision-benefit", "b3PrecisionAtComparableUsefulCoverage"),
            ("adr0001-b3-recall-benefit", "b3RecallAtComparableUsefulCoverage"),
        )
    }
    representative_contracts.update({
        "adr0001-false-merge-noninferiority": {
            "endpointID": "adr0001-false-merge-noninferiority",
            "evidenceKind": "naturalBookCheckpointAnalysis",
            "panel": "representative",
            "contrast": "A-requested->B-requested",
            "metric": "falseMergePairRateDelta",
            "direction": "lower-is-better",
            "confidenceMethod": "dependency-group-bootstrap-95-two-sided",
            "requiredForRelease": True,
            "thresholdValue": None,
            "thresholdSource": "analysisRules.nonInferiorityMargins.adr0001FalseMergeRate",
        },
        "adr0001-false-split-noninferiority": {
            "endpointID": "adr0001-false-split-noninferiority",
            "evidenceKind": "naturalBookCheckpointAnalysis",
            "panel": "representative",
            "contrast": "A-requested->B-requested",
            "metric": "falseSplitPairRateDelta",
            "direction": "lower-is-better",
            "confidenceMethod": "dependency-group-bootstrap-95-two-sided",
            "requiredForRelease": True,
            "thresholdValue": None,
            "thresholdSource": "analysisRules.nonInferiorityMargins.adr0001FalseSplitRate",
        },
    })
    representative_freeze = {"releaseEndpointContracts": representative_contracts}
    representative_rules = {
        "bootstrap": {"replicates": 50},
        "nonInferiorityMargins": {
            "adr0001FalseMergeRate": 0.01,
            "adr0001FalseSplitRate": 0.01,
        },
        "comparableCoverageAnalysis": {
            "status": "frozen",
            "maximumAbsoluteCoverageDifference": 0.05,
        },
    }
    representative_report = {
        "pairedDeltas": {
            "A-requested->B-requested": {
                "dependencyGroupPrimary": {
                    "pointDeltas": {
                        "usefulResolvedCoverage": 0.01,
                        "b3Precision": 0.03,
                        "b3Recall": 0.04,
                        "falseMergePairRate": -0.02,
                        "falseSplitPairRate": -0.02,
                    },
                    "bootstrap": {
                        "status": "complete",
                        "intervals": {
                            "b3Precision": {
                                "lowerBound": 0.02,
                                "upperBound": 0.04,
                                "replicateCount": 50,
                            },
                            "b3Recall": {
                                "lowerBound": 0.02,
                                "upperBound": 0.06,
                                "replicateCount": 50,
                            },
                            "falseMergePairRate": {
                                "lowerBound": -0.04,
                                "upperBound": -0.01,
                                "replicateCount": 50,
                            },
                            "falseSplitPairRate": {
                                "lowerBound": -0.03,
                                "upperBound": 0.0,
                                "replicateCount": 50,
                            },
                        },
                    },
                }
            }
        }
    }
    representative_gates = representative_gate_results(
        representative_report,
        representative_rules,
        representative_freeze,
    )
    if any(gate["status"] != "pass" for gate in representative_gates):
        raise AssertionError("self-test comparable-coverage benefit gates did not pass")
    representative_report["pairedDeltas"]["A-requested->B-requested"][
        "dependencyGroupPrimary"
    ]["pointDeltas"]["usefulResolvedCoverage"] = 0.20
    incomparable_gates = representative_gate_results(
        representative_report,
        representative_rules,
        representative_freeze,
    )
    incomparable_b3_gates = [
        gate
        for gate in incomparable_gates
        if gate["gateID"] in {
            "adr0001-b3-precision-benefit",
            "adr0001-b3-recall-benefit",
        }
    ]
    if any(gate["status"] != "inconclusive" for gate in incomparable_b3_gates):
        raise AssertionError("out-of-band coverage did not make B3 benefit inconclusive")
    representative_report["pairedDeltas"]["A-requested->B-requested"][
        "dependencyGroupPrimary"
    ]["pointDeltas"]["usefulResolvedCoverage"] = 0.01
    representative_report["pairedDeltas"]["A-requested->B-requested"][
        "dependencyGroupPrimary"
    ]["bootstrap"]["intervals"]["b3Precision"]["replicateCount"] = 49
    incomplete_bootstrap_gates = representative_gate_results(
        representative_report,
        representative_rules,
        representative_freeze,
    )
    precision_gate = next(
        gate
        for gate in incomplete_bootstrap_gates
        if gate["gateID"] == "adr0001-b3-precision-benefit"
    )
    if precision_gate["status"] != "inconclusive":
        raise AssertionError("incomplete bootstrap replicates were silently accepted")
    if bootstrap_component_status(
        {"lowerBound": -0.005, "upperBound": 0.005},
        "higher-is-better",
        0.01,
        "noninferiority",
    ) != "pass":
        raise AssertionError("higher-is-better non-inferiority interval semantics changed")
    if bootstrap_component_status(
        {"lowerBound": 0.02, "upperBound": 0.04},
        "higher-is-better",
        0.01,
        "benefit",
    ) != "pass":
        raise AssertionError("higher-is-better net-benefit interval semantics changed")
    if bootstrap_component_status(
        {"lowerBound": -0.04, "upperBound": -0.02},
        "lower-is-better",
        0.01,
        "benefit",
    ) != "pass":
        raise AssertionError("lower-is-better net-benefit interval semantics changed")
    if bootstrap_component_status(
        {"lowerBound": -0.005, "upperBound": 0.02},
        "lower-is-better",
        0.01,
        "noninferiority",
    ) != "fail":
        raise AssertionError("lower-is-better non-inferiority failure semantics changed")
    print("representative-book checkpoint analyzer self-test passed")


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--corpus-manifest", type=Path)
    parser.add_argument("--gold-manifest", type=Path)
    parser.add_argument("--analysis-rules", type=Path)
    parser.add_argument("--annotation-dir", type=Path, action="append", default=[])
    parser.add_argument("--exports-root", type=Path)
    parser.add_argument("--output", type=Path)
    parser.add_argument("--confirmatory-freeze", type=Path)
    parser.add_argument("--self-test", action="store_true")
    args = parser.parse_args()

    if args.self_test:
        self_test()
        return 0
    required = (
        args.corpus_manifest,
        args.gold_manifest,
        args.analysis_rules,
        args.exports_root,
        args.output,
    )
    if any(value is None for value in required) or not args.annotation_dir:
        parser.error(
            "--corpus-manifest, --gold-manifest, --analysis-rules, --annotation-dir, "
            "--exports-root, and --output are required"
        )

    corpus = json.loads(args.corpus_manifest.read_text(encoding="utf-8"))
    gold = json.loads(args.gold_manifest.read_text(encoding="utf-8"))
    rules = json.loads(args.analysis_rules.read_text(encoding="utf-8"))
    freeze = None
    if gold.get("checkpoints") != corpus.get("checkpoints"):
        raise ValueError("gold and corpus checkpoint provenance differ")
    if gold.get("dataRole") == "confirmatory":
        if gold.get("status") != "frozen":
            raise ValueError("confirmatory analysis requires frozen gold")
        if gold.get("panel") not in {"ordinaryOccurrence", "representative"}:
            raise ValueError("confirmatory analysis requires a frozen scoring-panel gold manifest")
        if rules.get("analysisStatus") != "frozen":
            raise ValueError("confirmatory analysis requires frozen analysis rules")
        if args.confirmatory_freeze is None:
            raise ValueError("confirmatory analysis requires --confirmatory-freeze")
        validate_confirmatory_freeze(
            args.confirmatory_freeze,
            args.corpus_manifest,
            args.gold_manifest,
            args.analysis_rules,
            corpus["checkpoints"],
        )
        freeze = json.loads(args.confirmatory_freeze.read_text(encoding="utf-8"))

    annotations = annotation_map(gold, args.annotation_dir)
    observations, runtime_environment, run_evidence = build_observations(
        corpus,
        gold,
        annotations,
        args.exports_root.resolve(),
    )
    if gold.get("dataRole") == "confirmatory":
        if (
            runtime_environment["experimentHarnessSHA256ByCheckpoint"]
            != freeze.get("checkpointExportHarnessSHA256")
        ):
            raise ValueError(
                "checkpoint exports were not produced by the harness frozen before confirmatory execution"
            )
    report = analyze(corpus, gold, observations, rules, run_evidence)
    report["runtimeEnvironment"] = runtime_environment
    report["provenance"] = {
        "corpusManifestSHA256": sha256_file(args.corpus_manifest),
        "goldManifestSHA256": sha256_file(args.gold_manifest),
        "analysisRulesSHA256": sha256_file(args.analysis_rules),
        "analysisCodeSHA256": sha256_file(Path(__file__).resolve()),
        "checkpoints": corpus["checkpoints"],
    }
    if freeze is not None:
        report["provenance"]["checkpointExportHarnessSHA256"] = runtime_environment[
            "experimentHarnessSHA256ByCheckpoint"
        ]
        finalize_confirmatory_natural_evidence(
            report,
            observations,
            rules,
            freeze,
            sha256_file(args.confirmatory_freeze),
        )
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(
        json.dumps(report, indent=2, sort_keys=True) + "\n",
        encoding="utf-8",
    )
    print(f"wrote representative-book checkpoint analysis: {args.output}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
