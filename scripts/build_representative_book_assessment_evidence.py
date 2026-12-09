#!/usr/bin/env python3
from __future__ import annotations

import argparse
import hashlib
import json
import math
import random
import subprocess
import tempfile
from collections import defaultdict
from pathlib import Path

from analyze_representative_book_checkpoints import (
    RUNS,
    RUN_IDS,
    annotation_map,
    build_observations,
    export_path,
    percentile,
    sha256_file,
    validate_confirmatory_freeze,
)


ROOT = Path(__file__).resolve().parents[1]
DEFAULT_RESPONSE_POLICY = (
    ROOT
    / "docs/plans/vocabulary-validation-evidence/representative-book-assessment-response-policy-v1.json"
)
EVALUATOR = ROOT / "scripts/evaluate_representative_book_assessment.sh"
EVALUATOR_SOURCE = ROOT / "scripts/evaluate_representative_book_assessment.swift"
VALIDATION_SOURCE = (
    ROOT
    / "Sources/LeafReaderValidation/Vocabulary/VocabularyAssessmentConsequenceEvaluator.swift"
)
PRIMARY_ASSESSMENT_ENDPOINT = "selectedDeckSymmetricDifferenceNormalizedByUnion"
ASSESSMENT_RELEASE_GATE_ID = "adr0001-assessment-instability"
ASSESSMENT_RELEASE_METRIC = "assessmentInstabilityDelta"
SEMANTIC_PARITY_GATE_ID = "b-to-c-requested-semantic-parity"
SEMANTIC_PARITY_METRIC = "semanticParityMismatchCount"
PRIMARY_ASSESSMENT_PANEL = "ordinaryOccurrence"
ASSESSMENT_CONTRASTS = (
    ("A-requested", "B-requested"),
    ("B-requested", "C-requested"),
    ("A-requested", "C-requested"),
    ("C-requested", "C-automatic"),
)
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
    "unknown",
}


def canonical_json_sha256(value: object) -> str:
    payload = json.dumps(
        value,
        sort_keys=True,
        ensure_ascii=False,
        separators=(",", ":"),
    ).encode("utf-8")
    return hashlib.sha256(payload).hexdigest()


def requested_semantic_component_sha256(
    records: list[dict],
    approved_ids: set[str],
    field: str,
) -> str:
    values_by_occurrence: dict[str, list[object]] = {
        physical_id: [] for physical_id in approved_ids
    }
    for record in records:
        physical_id = record.get("physicalOccurrenceID")
        if physical_id not in values_by_occurrence:
            continue
        values_by_occurrence[physical_id].append(record.get(field))
    projection = [
        {
            "physicalOccurrenceID": physical_id,
            "values": sorted(
                values,
                key=lambda value: (
                    value is not None,
                    "" if value is None else str(value),
                ),
            ),
        }
        for physical_id, values in sorted(values_by_occurrence.items())
    ]
    return canonical_json_sha256(projection)


def _nonempty(value: object) -> str | None:
    if not isinstance(value, str):
        return None
    trimmed = value.strip()
    return trimmed or None


def _unescape_lexical_component(value: str) -> str:
    return value.replace("%7C", "|").replace("%25", "%")


def lexical_key_identity(value: object) -> tuple[str, str] | None:
    if not isinstance(value, str):
        return None
    parts = value.split("|")
    if len(parts) != 4 or parts[2] not in VALID_POS:
        return None
    lemma = _unescape_lexical_component(parts[1])
    return (lemma, parts[2]) if lemma else None


def candidate_descriptor(
    canonical_key: str,
    records: list[dict],
    *,
    identity_policy: str,
) -> dict:
    parsed = lexical_key_identity(canonical_key)
    if parsed is not None:
        display_lemma, part_of_speech = parsed
    else:
        display_lemma = next(
            (
                value
                for record in records
                if (value := _nonempty(record.get("lemmaOrAnchor"))) is not None
            ),
            None,
        )
        if display_lemma is None:
            display_lemma = next(
                (
                    value
                    for record in records
                    if (value := _nonempty(record.get("surface"))) is not None
                ),
                canonical_key,
            )
        observed_parts = {
            value
            for record in records
            if (value := _nonempty(record.get("predictedPartOfSpeech"))) in VALID_POS
        }
        part_of_speech = observed_parts.pop() if len(observed_parts) == 1 else "unknown"
    return {
        "canonicalKey": canonical_key,
        "displayLemma": display_lemma,
        "partOfSpeech": part_of_speech,
        "identityPolicy": identity_policy,
        "occurrenceCount": len(records),
    }


def gold_inventory(rows: list[dict]) -> list[dict]:
    by_key: dict[str, list[dict]] = defaultdict(list)
    for row in rows:
        by_key[row["goldLexicalKey"]].append(row)
    result = []
    for key, grouped in sorted(by_key.items()):
        parsed = lexical_key_identity(key)
        if parsed is None:
            raise ValueError(f"gold lexical key is not a coarse lexical identity: {key}")
        lemma, part_of_speech = parsed
        result.append({
            "canonicalKey": key,
            "displayLemma": lemma,
            "partOfSpeech": part_of_speech,
            "identityPolicy": "fullInference",
            "occurrenceCount": len(grouped),
        })
    return result


def _record_order(record: dict) -> tuple[int, int, int, str]:
    values = (
        record.get("sampledUnitIndex"),
        record.get("utf16Location"),
        record.get("utf16Length"),
    )
    if any(not isinstance(value, int) or isinstance(value, bool) for value in values):
        raise ValueError("checkpoint record has an invalid source range")
    return (*values, str(record.get("assignmentID") or ""))


def predicted_inventory(records: list[dict], approved_physical_ids: set[str]) -> list[dict]:
    direct_key_by_record_id: dict[int, str] = {}
    by_anchor: dict[str, list[dict]] = defaultdict(list)
    for record in records:
        anchor_key = _nonempty(record.get("anchorKey"))
        if anchor_key is not None:
            by_anchor[anchor_key].append(record)
    for anchor_key, anchor_records in by_anchor.items():
        for ordinal, record in enumerate(sorted(anchor_records, key=_record_order)):
            state = _nonempty(record.get("resolutionState"))
            residual = state in {"resolvedSingle", "resolvedSplit"} \
                and not _nonempty(record.get("finalLexicalKey"))
            direct_key_by_record_id[id(record)] = (
                anchor_key
                + ("|residual" if residual else "")
                + f"|direct|{ordinal}"
            )

    by_candidate: dict[tuple[str, str], list[dict]] = defaultdict(list)
    for record in records:
        physical_id = _nonempty(record.get("physicalOccurrenceID"))
        if physical_id not in approved_physical_ids:
            continue
        final_key = _nonempty(record.get("finalLexicalKey"))
        policy = _nonempty(record.get("assessmentIdentityPolicy"))
        if final_key is not None:
            if policy not in (None, "fullInference"):
                raise ValueError(
                    f"resolved checkpoint record {physical_id} has incompatible assessment policy {policy}"
                )
            by_candidate[(final_key, "fullInference")].append(record)
            continue
        if policy not in (None, "directEvidenceOnly"):
            raise ValueError(
                f"unresolved checkpoint record {physical_id} has incompatible assessment policy {policy}"
            )
        direct_key = direct_key_by_record_id.get(id(record))
        if direct_key is None:
            raise ValueError(
                f"unresolved checkpoint record {physical_id} has no anchor for direct-evidence identity"
            )
        by_candidate[(direct_key, "directEvidenceOnly")].append(record)

    result = []
    for (key, policy), grouped in sorted(by_candidate.items()):
        if policy == "directEvidenceOnly" and len(grouped) != 1:
            raise ValueError(f"direct-evidence identity {key} is not occurrence-specific")
        result.append(candidate_descriptor(key, grouped, identity_policy=policy))
    return result


def validate_response_policy(policy: dict, *, confirmatory: bool) -> dict:
    if policy.get("schemaVersion") != 1:
        raise ValueError("unsupported representative-book assessment response-policy schema")
    if policy.get("status") not in {"development-not-frozen", "frozen"}:
        raise ValueError("assessment response policy has invalid status")
    version = _nonempty(policy.get("policyVersion"))
    if version is None:
        raise ValueError("assessment response policy has no policyVersion")
    mode = policy.get("assessmentMode")
    if not isinstance(mode, dict) or mode.get("kind") != "targetCoverage":
        raise ValueError("assessment response policy must use targetCoverage mode")
    target = mode.get("target")
    if not isinstance(target, (int, float)) or isinstance(target, bool) \
            or not 0 < float(target) <= 1:
        raise ValueError("assessment response policy has invalid target coverage")
    sequence = policy.get("responseSequence")
    if not isinstance(sequence, dict) or sequence.get("evidence") != "reportedUnknown":
        raise ValueError("assessment response policy must use reportedUnknown responses")
    maximum_questions = sequence.get("maximumQuestions")
    if not isinstance(maximum_questions, int) or isinstance(maximum_questions, bool) \
            or maximum_questions < 0:
        raise ValueError("assessment response policy has invalid maximum question count")
    algorithm_version = policy.get("algorithmVersion")
    if not isinstance(algorithm_version, int) or isinstance(algorithm_version, bool) \
            or algorithm_version <= 0:
        raise ValueError("assessment response policy has invalid algorithmVersion")
    if policy.get("difficultyPolicy") != "fixed-zero-controlled-diagnostic":
        raise ValueError("assessment response policy changed its controlled difficulty policy")
    seed = policy.get("seedPolicy")
    if not isinstance(seed, dict) or seed.get("kind") != "productionInventoryDerived":
        raise ValueError("assessment response policy changed production seed semantics")
    shared_seed = seed.get("sharedNumericSeedAcrossGoldAndPredicted")
    if not isinstance(shared_seed, bool):
        raise ValueError("assessment response policy does not declare shared-seed capability")
    if confirmatory:
        if policy.get("status") != "frozen":
            raise ValueError("confirmatory assessment evidence requires a frozen response policy")
        if shared_seed is not True:
            raise ValueError(
                "confirmatory assessment evidence is blocked: shared numeric gold/predicted seed control is unresolved"
            )
    return {
        "policyVersion": version,
        "targetCoverage": float(target),
        "maximumQuestionCount": maximum_questions,
        "algorithmVersion": algorithm_version,
        "sharedNumericSeedAcrossGoldAndPredicted": shared_seed,
    }


def run_swift_evaluator(fixture: dict) -> dict:
    with tempfile.TemporaryDirectory(prefix="leafreader-assessment-") as raw:
        directory = Path(raw)
        fixture_path = directory / "fixture.json"
        report_path = directory / "report.json"
        fixture_path.write_text(
            json.dumps(fixture, indent=2, sort_keys=True) + "\n",
            encoding="utf-8",
        )
        process = subprocess.run(
            ["bash", str(EVALUATOR), str(fixture_path), str(report_path)],
            cwd=ROOT,
            text=True,
            capture_output=True,
            check=False,
        )
        if process.returncode != 0:
            detail = process.stderr.strip() or process.stdout.strip() or "unknown evaluator failure"
            raise ValueError(f"representative-book assessment evaluator failed: {detail}")
        try:
            report = json.loads(report_path.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError) as error:
            raise ValueError("assessment evaluator did not produce a valid report") from error
    if report.get("schemaVersion") != 1 or not isinstance(report.get("results"), list):
        raise ValueError("assessment evaluator report schema mismatch")
    return report


def is_number(value: object) -> bool:
    return isinstance(value, (int, float)) and not isinstance(value, bool) \
        and math.isfinite(float(value))


def _mean(values: list[float]) -> float:
    if not values:
        raise ValueError("cannot average an empty assessment population")
    return sum(values) / len(values)


def assessment_documents(comparisons: list[dict]) -> list[dict]:
    by_document: dict[str, dict] = {}
    for comparison in comparisons:
        document_id = _nonempty(comparison.get("documentID"))
        run_id = _nonempty(comparison.get("runID"))
        work_family_id = _nonempty(comparison.get("workFamilyID"))
        dependency_group_id = _nonempty(comparison.get("dependencyGroupID"))
        diagnostics = comparison.get("diagnostics")
        if document_id is None or run_id not in RUN_IDS:
            raise ValueError("assessment comparison is missing document/run identity")
        if work_family_id is None or dependency_group_id is None:
            raise ValueError(f"{document_id}: assessment comparison is missing dependence metadata")
        if not isinstance(diagnostics, dict):
            raise ValueError(f"{document_id}|{run_id}: assessment diagnostics are missing")
        value = diagnostics.get(PRIMARY_ASSESSMENT_ENDPOINT)
        if not is_number(value) or not 0 <= float(value) <= 1:
            raise ValueError(
                f"{document_id}|{run_id}: primary assessment instability is not a finite proportion"
            )

        document = by_document.setdefault(
            document_id,
            {
                "documentID": document_id,
                "workFamilyID": work_family_id,
                "dependencyGroupID": dependency_group_id,
                "languageCode": comparison.get("languageCode"),
                "runValues": {},
            },
        )
        if document["workFamilyID"] != work_family_id \
                or document["dependencyGroupID"] != dependency_group_id:
            raise ValueError(f"{document_id}: assessment dependence metadata changed across runs")
        if run_id in document["runValues"]:
            raise ValueError(f"{document_id}: duplicate assessment comparison for {run_id}")
        document["runValues"][run_id] = float(value)

    for document in by_document.values():
        missing = set(RUN_IDS) - set(document["runValues"])
        if missing:
            raise ValueError(
                f"{document['documentID']}: assessment comparison set is incomplete: {sorted(missing)}"
            )
    return [by_document[key] for key in sorted(by_document)]


def requested_semantic_parity(comparisons: list[dict]) -> dict:
    requested_runs = {"B-requested", "C-requested"}
    by_document: dict[str, dict[str, dict]] = defaultdict(dict)
    for comparison in comparisons:
        run_id = comparison.get("runID")
        if run_id not in requested_runs:
            continue
        document_id = _nonempty(comparison.get("documentID"))
        if document_id is None:
            raise ValueError("requested semantic parity comparison has no document ID")
        if run_id in by_document[document_id]:
            raise ValueError(f"{document_id}: duplicate requested semantic parity run {run_id}")
        by_document[document_id][run_id] = comparison

    rows = []
    mismatch_count = 0
    mismatch_document_count = 0
    component_names = (
        "lexicalPartition",
        "resolutionState",
        "assessmentIdentityPolicy",
        "candidatePopulation",
        "assessmentPath",
    )
    for document_id in sorted(by_document):
        runs = by_document[document_id]
        if set(runs) != requested_runs:
            raise ValueError(f"{document_id}: B/C requested semantic parity population is incomplete")
        before = runs["B-requested"]
        after = runs["C-requested"]
        before_components = before.get("requestedSemanticComponents")
        after_components = after.get("requestedSemanticComponents")
        if not isinstance(before_components, dict) or not isinstance(after_components, dict):
            raise ValueError(f"{document_id}: requested semantic component hashes are missing")
        before_diagnostics = before.get("diagnostics")
        after_diagnostics = after.get("diagnostics")
        if not isinstance(before_diagnostics, dict) or not isinstance(after_diagnostics, dict):
            raise ValueError(f"{document_id}: requested assessment diagnostics are missing")

        values = {
            "lexicalPartition": (
                before_components.get("lexicalPartitionSHA256"),
                after_components.get("lexicalPartitionSHA256"),
            ),
            "resolutionState": (
                before_components.get("resolutionStateSHA256"),
                after_components.get("resolutionStateSHA256"),
            ),
            "assessmentIdentityPolicy": (
                before_components.get("assessmentIdentityPolicySHA256"),
                after_components.get("assessmentIdentityPolicySHA256"),
            ),
            "candidatePopulation": (
                before.get("inventorySHA256"),
                after.get("inventorySHA256"),
            ),
            "assessmentPath": (
                before_diagnostics.get("predictedQuestionPath"),
                after_diagnostics.get("predictedQuestionPath"),
            ),
        }
        for name in component_names[:-1]:
            lhs, rhs = values[name]
            if not isinstance(lhs, str) or len(lhs) != 64 \
                    or not isinstance(rhs, str) or len(rhs) != 64:
                raise ValueError(f"{document_id}: {name} semantic parity hash is malformed")
        for path in values["assessmentPath"]:
            if not isinstance(path, list) or any(not isinstance(item, str) for item in path):
                raise ValueError(f"{document_id}: assessment-path parity value is malformed")

        mismatches = [name for name in component_names if values[name][0] != values[name][1]]
        mismatch_count += len(mismatches)
        mismatch_document_count += int(bool(mismatches))
        rows.append({
            "documentID": document_id,
            "mismatchComponents": mismatches,
        })

    if not rows:
        raise ValueError("requested semantic parity has no document opportunities")
    return {
        "status": "measured",
        "comparison": "B-requested->C-requested",
        "componentNames": list(component_names),
        "documentCount": len(rows),
        "componentOpportunityCount": len(rows) * len(component_names),
        "semanticParityMismatchCount": mismatch_count,
        "mismatchDocumentCount": mismatch_document_count,
        "documents": rows,
    }


def equal_work_macro(documents: list[dict], run_id: str) -> float:
    by_work: dict[tuple[object, str], list[float]] = defaultdict(list)
    for document in documents:
        work_family_id = document["workFamilyID"]
        draw_id = document.get("_bootstrapDraw")
        by_work[(draw_id, work_family_id)].append(float(document["runValues"][run_id]))
    work_means = [_mean(values) for values in by_work.values()]
    return _mean(work_means)


def assessment_contrast(
    documents: list[dict],
    checkpoint_from: str,
    checkpoint_to: str,
) -> dict:
    from_value = equal_work_macro(documents, checkpoint_from)
    to_value = equal_work_macro(documents, checkpoint_to)
    return {
        "from": checkpoint_from,
        "to": checkpoint_to,
        "fromValue": from_value,
        "toValue": to_value,
        "pointDelta": to_value - from_value,
    }


def paired_assessment_bootstrap(
    documents: list[dict],
    checkpoint_from: str,
    checkpoint_to: str,
    replicates: int | None,
    confidence: float,
    seed: int,
    *,
    cluster_field: str,
) -> dict:
    result = assessment_contrast(documents, checkpoint_from, checkpoint_to)
    if not isinstance(replicates, int) or isinstance(replicates, bool) or replicates <= 0:
        result["bootstrap"] = {
            "status": "notRun",
            "reason": "bootstrap replicate count is not frozen",
        }
        return result

    by_cluster: dict[str, list[dict]] = defaultdict(list)
    for document in documents:
        cluster = _nonempty(document.get(cluster_field))
        if cluster is None:
            raise ValueError(f"assessment document is missing bootstrap cluster {cluster_field}")
        by_cluster[cluster].append(document)
    clusters = sorted(by_cluster)
    if not clusters:
        raise ValueError(f"no {cluster_field} clusters are available for assessment bootstrap")

    rng = random.Random(seed)
    deltas: list[float] = []
    for _ in range(replicates):
        selected = [clusters[rng.randrange(len(clusters))] for _ in clusters]
        resampled: list[dict] = []
        for draw_index, cluster in enumerate(selected):
            for document in by_cluster[cluster]:
                clone = dict(document)
                clone["_bootstrapDraw"] = draw_index
                resampled.append(clone)
        deltas.append(
            assessment_contrast(resampled, checkpoint_from, checkpoint_to)["pointDelta"]
        )

    alpha = (1 - confidence) / 2
    result["bootstrap"] = {
        "status": "complete",
        "cluster": cluster_field,
        "confidence": confidence,
        "replicates": replicates,
        "validReplicateCount": len(deltas),
        "validReplicateFraction": len(deltas) / replicates,
        "interval": {
            "lowerBound": percentile(deltas, alpha),
            "upperBound": percentile(deltas, 1 - alpha),
        },
        "seed": seed,
    }
    return result


def assessment_analysis(comparisons: list[dict], rules: dict) -> dict:
    documents = assessment_documents(comparisons)
    bootstrap = rules.get("bootstrap", {})
    replicates = bootstrap.get("replicates")
    confidence = float(bootstrap.get("confidenceInterval", 0.95))
    seed = int(bootstrap.get("seed", 20261002))
    primary_cluster = bootstrap.get("primaryCluster", "dependencyGroupID")
    sensitivity_cluster = bootstrap.get("sensitivityCluster", "workFamilyID")
    contrasts = {}
    for index, (lhs, rhs) in enumerate(ASSESSMENT_CONTRASTS):
        key = f"{lhs}->{rhs}"
        contrasts[key] = {
            "dependencyGroupPrimary": paired_assessment_bootstrap(
                documents,
                lhs,
                rhs,
                replicates,
                confidence,
                seed + index,
                cluster_field=primary_cluster,
            ),
            "workFamilySensitivity": paired_assessment_bootstrap(
                documents,
                lhs,
                rhs,
                replicates,
                confidence,
                seed + 100 + index,
                cluster_field=sensitivity_cluster,
            ),
        }

    return {
        "primaryEstimand": {
            "unit": "equal work-family macro",
            "description": (
                "Assessment instability is computed per document against gold, documents are averaged "
                "within work family, and work families receive equal weight. Dependency groups define "
                "the primary bootstrap uncertainty rather than the estimand weighting."
            ),
            "runValues": {
                run_id: equal_work_macro(documents, run_id) for run_id in RUN_IDS
            },
        },
        "contrasts": contrasts,
        "requestedSemanticParity": requested_semantic_parity(comparisons),
        "support": {
            "documentCount": len(documents),
            "workFamilyCount": len({row["workFamilyID"] for row in documents}),
            "dependencyGroupCount": len({row["dependencyGroupID"] for row in documents}),
        },
    }


def require_assessment_endpoints(endpoint_registry: dict) -> dict[str, dict]:
    if endpoint_registry.get("schemaVersion") != 1 \
            or endpoint_registry.get("status") != "frozen":
        raise ValueError("confirmatory assessment requires a frozen endpoint registry")
    by_id = {
        endpoint.get("endpointID"): endpoint
        for endpoint in endpoint_registry.get("endpoints", [])
        if isinstance(endpoint, dict)
    }
    expected_by_id = {
        ASSESSMENT_RELEASE_GATE_ID: {
            "evidenceKind": "assessmentConsequences",
            "panel": PRIMARY_ASSESSMENT_PANEL,
            "contrast": "A-requested->B-requested",
            "metric": ASSESSMENT_RELEASE_METRIC,
            "direction": "lower-is-better",
            "confidenceMethod": "dependency-group-bootstrap-95-two-sided",
            "requiredForRelease": True,
        },
        SEMANTIC_PARITY_GATE_ID: {
            "evidenceKind": "assessmentConsequences",
            "panel": PRIMARY_ASSESSMENT_PANEL,
            "contrast": "B-requested->C-requested",
            "metric": SEMANTIC_PARITY_METRIC,
            "direction": "lower-is-better",
            "confidenceMethod": "exact-count",
            "requiredForRelease": True,
        },
    }
    result = {}
    for endpoint_id, expected in expected_by_id.items():
        endpoint = by_id.get(endpoint_id)
        if not isinstance(endpoint, dict):
            raise ValueError(f"frozen endpoint registry is missing assessment gate {endpoint_id}")
        for field, value in expected.items():
            if endpoint.get(field) != value:
                raise ValueError(f"assessment endpoint {endpoint_id} has incompatible {field}")
        if not is_number(endpoint.get("thresholdValue")):
            raise ValueError(f"assessment endpoint {endpoint_id} has no frozen threshold")
        result[endpoint_id] = endpoint
    if result[SEMANTIC_PARITY_GATE_ID]["thresholdValue"] != 0:
        raise ValueError("requested semantic parity threshold must remain zero")
    return result


def assessment_gate_result(analysis: dict, endpoint: dict) -> dict:
    primary = analysis["contrasts"]["A-requested->B-requested"]["dependencyGroupPrimary"]
    bootstrap = primary.get("bootstrap", {})
    threshold = float(endpoint["thresholdValue"])
    point = primary.get("pointDelta")
    interval = bootstrap.get("interval") if isinstance(bootstrap, dict) else None
    upper = interval.get("upperBound") if isinstance(interval, dict) else None

    status = "inconclusive"
    reason = "assessment bootstrap uncertainty is unavailable"
    if is_number(point) and float(point) > threshold:
        status = "fail"
        reason = "observed A-to-B assessment-instability delta exceeds the frozen threshold"
    elif bootstrap.get("status") == "complete" and is_number(upper):
        if float(upper) <= threshold:
            status = "pass"
            reason = "upper dependency-group bootstrap bound satisfies the frozen threshold"
        else:
            reason = (
                "point estimate satisfies the frozen threshold but the upper dependency-group "
                "bootstrap bound does not establish it"
            )

    return {
        "gateID": ASSESSMENT_RELEASE_GATE_ID,
        "required": True,
        "status": status,
        "reason": reason,
        "panel": PRIMARY_ASSESSMENT_PANEL,
        "contrast": endpoint["contrast"],
        "metric": endpoint["metric"],
        "direction": endpoint["direction"],
        "thresholdValue": threshold,
        "thresholdSource": endpoint.get(
            "thresholdSource",
            "endpointRegistry.thresholdValue",
        ),
        "pointEstimate": point,
        "confidenceMethod": endpoint["confidenceMethod"],
        "confidenceInterval": interval,
    }


def semantic_parity_gate_result(analysis: dict, endpoint: dict) -> dict:
    parity = analysis.get("requestedSemanticParity")
    if not isinstance(parity, dict) or parity.get("status") != "measured":
        raise ValueError("requested semantic parity analysis is unavailable")
    mismatch_count = parity.get(SEMANTIC_PARITY_METRIC)
    if not isinstance(mismatch_count, int) or isinstance(mismatch_count, bool) \
            or mismatch_count < 0:
        raise ValueError("requested semantic parity mismatch count is invalid")
    threshold = endpoint.get("thresholdValue")
    if threshold != 0:
        raise ValueError("requested semantic parity threshold must remain zero")
    status = "pass" if mismatch_count == 0 else "fail"
    return {
        "gateID": SEMANTIC_PARITY_GATE_ID,
        "required": True,
        "status": status,
        "reason": (
            "B-requested and C-requested are identical across all frozen semantic parity components"
            if status == "pass"
            else "B-requested and C-requested differ on one or more frozen semantic parity components"
        ),
        "panel": PRIMARY_ASSESSMENT_PANEL,
        "contrast": endpoint["contrast"],
        "metric": endpoint["metric"],
        "direction": endpoint["direction"],
        "thresholdValue": 0,
        "thresholdSource": endpoint.get(
            "thresholdSource",
            "endpointRegistry.thresholdValue",
        ),
        "value": mismatch_count,
        "confidenceMethod": endpoint["confidenceMethod"],
        "componentOpportunityCount": parity["componentOpportunityCount"],
        "mismatchDocumentCount": parity["mismatchDocumentCount"],
    }


def validate_confirmatory_analysis_contract(freeze: dict, rules: dict) -> None:
    if rules.get("analysisStatus") != "frozen":
        raise ValueError("confirmatory assessment requires frozen analysis rules")
    bootstrap = rules.get("bootstrap")
    if not isinstance(bootstrap, dict):
        raise ValueError("confirmatory assessment analysis rules have no bootstrap contract")
    primary_cluster = bootstrap.get("primaryCluster")
    sensitivity_cluster = bootstrap.get("sensitivityCluster")
    replicates = bootstrap.get("replicates")
    confidence = bootstrap.get("confidenceInterval")
    seed = bootstrap.get("seed")
    if primary_cluster != "dependencyGroupID" \
            or primary_cluster != freeze.get("bootstrapPrimaryCluster"):
        raise ValueError("confirmatory assessment primary bootstrap cluster is not frozen")
    if sensitivity_cluster != "workFamilyID" \
            or sensitivity_cluster != freeze.get("bootstrapSensitivityCluster"):
        raise ValueError("confirmatory assessment sensitivity bootstrap cluster is not frozen")
    if not isinstance(replicates, int) or isinstance(replicates, bool) or replicates <= 0 \
            or replicates != freeze.get("bootstrapReplicates"):
        raise ValueError("confirmatory assessment bootstrap replicate count is not frozen")
    if not is_number(confidence) or abs(float(confidence) - 0.95) > 1e-12:
        raise ValueError("confirmatory assessment requires the frozen 95% bootstrap interval")
    if not isinstance(seed, int) or isinstance(seed, bool):
        raise ValueError("confirmatory assessment bootstrap seed is not frozen")


def build_assessment_evidence(
    corpus: dict,
    gold: dict,
    annotations: dict[str, dict],
    exports_root: Path,
    response_policy: dict,
    response_policy_sha256: str,
) -> dict:
    observations, runtime_environment, _ = build_observations(
        corpus,
        gold,
        annotations,
        exports_root,
    )
    policy = validate_response_policy(
        response_policy,
        confirmatory=gold.get("dataRole") == "confirmatory",
    )
    rows_by_document: dict[str, list[dict]] = defaultdict(list)
    for row in observations:
        rows_by_document[row["documentID"]].append(row)

    corpus_by_id = {row["documentID"]: row for row in corpus["documents"]}
    single = len(gold["documents"]) == 1
    fixture_comparisons: list[dict] = []
    metadata_by_id: dict[str, dict] = {}
    for gold_document in gold["documents"]:
        document_id = gold_document["documentID"]
        document = corpus_by_id.get(document_id)
        if document is None:
            raise ValueError(f"gold document {document_id} is absent from corpus manifest")
        document_rows = rows_by_document.get(document_id, [])
        approved_ids = {row["physicalOccurrenceID"] for row in document_rows}
        gold_candidates = gold_inventory(document_rows)
        for run_id in RUN_IDS:
            checkpoint, language_mode = RUNS[run_id]
            path = export_path(
                exports_root,
                document_id,
                str(gold_document.get("annotationAlias") or document_id),
                run_id,
                single,
            )
            export = json.loads(path.read_text(encoding="utf-8"))
            records = export.get("records")
            if not isinstance(records, list):
                raise ValueError(f"{document_id}: {run_id} export records are missing")
            predicted_candidates = predicted_inventory(records, approved_ids)
            comparison_id = f"{document_id}|{run_id}"
            fixture_comparisons.append({
                "comparisonID": comparison_id,
                "languageCode": document["language"],
                "maximumQuestionCount": policy["maximumQuestionCount"],
                "targetCoverage": policy["targetCoverage"],
                "algorithmVersion": policy["algorithmVersion"],
                "goldCandidates": gold_candidates,
                "predictedCandidates": predicted_candidates,
            })
            metadata_by_id[comparison_id] = {
                "documentID": document_id,
                "workFamilyID": document.get("workFamilyID"),
                "dependencyGroupID": document.get("dependencyGroupID"),
                "panel": gold.get("panel"),
                "checkpoint": checkpoint,
                "checkpointRevision": corpus["checkpoints"][checkpoint],
                "languageMode": language_mode,
                "runID": run_id,
                "languageCode": document["language"],
                "sourceSHA256": document["sourceSHA256"],
                "annotationSHA256": gold_document["annotationSHA256"],
                "sampledTextSHA256": gold_document["sampledTextSHA256"],
                "goldInventorySHA256": canonical_json_sha256(gold_candidates),
                "inventorySHA256": canonical_json_sha256(predicted_candidates),
                "requestedSemanticComponents": {
                    "lexicalPartitionSHA256": requested_semantic_component_sha256(
                        records,
                        approved_ids,
                        "finalLexicalKey",
                    ),
                    "resolutionStateSHA256": requested_semantic_component_sha256(
                        records,
                        approved_ids,
                        "resolutionState",
                    ),
                    "assessmentIdentityPolicySHA256": requested_semantic_component_sha256(
                        records,
                        approved_ids,
                        "assessmentIdentityPolicy",
                    ),
                },
                "responsePolicySHA256": response_policy_sha256,
                "checkpointExportSHA256": sha256_file(path),
                "approvedGoldOccurrenceCount": len(approved_ids),
            }

    fixture = {"schemaVersion": 1, "comparisons": fixture_comparisons}
    evaluated = run_swift_evaluator(fixture)
    results_by_id: dict[str, dict] = {}
    for result in evaluated["results"]:
        comparison_id = result.get("comparisonID") if isinstance(result, dict) else None
        diagnostics = result.get("diagnostics") if isinstance(result, dict) else None
        if not isinstance(comparison_id, str) or not isinstance(diagnostics, dict):
            raise ValueError("assessment evaluator emitted a malformed comparison result")
        if comparison_id in results_by_id:
            raise ValueError(f"assessment evaluator duplicated comparison {comparison_id}")
        results_by_id[comparison_id] = diagnostics
    if set(results_by_id) != set(metadata_by_id):
        raise ValueError("assessment evaluator result population differs from scheduled comparisons")

    comparisons = []
    for comparison_id in sorted(metadata_by_id):
        metadata = metadata_by_id[comparison_id]
        diagnostics = results_by_id[comparison_id]
        if diagnostics.get("goldOccurrenceDenominator") != metadata["approvedGoldOccurrenceCount"]:
            raise ValueError(
                f"{comparison_id}: assessment gold denominator differs from approved scoring membership"
            )
        comparisons.append({
            **metadata,
            "diagnostics": diagnostics,
            "primaryInstabilityEndpoint": {
                "endpointID": PRIMARY_ASSESSMENT_ENDPOINT,
                "value": diagnostics.get(PRIMARY_ASSESSMENT_ENDPOINT),
                "definition": (
                    "selected-deck symmetric-difference cardinality divided by the gold/predicted "
                    "selected-deck union cardinality; both-empty is zero"
                ),
                "acceptanceThreshold": None,
                "status": "development-unfrozen",
            },
        })

    return {
        "schemaVersion": 1,
        "evidenceKind": "assessmentConsequences",
        "metricVersion": "representative-book-assessment-consequence-v1",
        "protocolVersion": corpus.get("protocolVersion"),
        "dataRole": gold.get("dataRole"),
        "panel": gold.get("panel"),
        "status": (
            "development-only-inconclusive"
            if gold.get("dataRole") != "confirmatory"
            else "confirmatory-measured"
        ),
        "responsePolicy": {
            "policyVersion": policy["policyVersion"],
            "sha256": response_policy_sha256,
            "sharedNumericSeedAcrossGoldAndPredicted":
                policy["sharedNumericSeedAcrossGoldAndPredicted"],
        },
        "primaryEndpoint": {
            "endpointID": PRIMARY_ASSESSMENT_ENDPOINT,
            "acceptanceThreshold": None,
            "status": "development-unfrozen",
        },
        "comparisons": comparisons,
        "runtimeEnvironment": runtime_environment,
        "provenance": {
            "corpusManifestSHA256": canonical_json_sha256(corpus),
            "goldManifestSHA256": canonical_json_sha256(gold),
            "producerSHA256": sha256_file(Path(__file__).resolve()),
            "swiftEvaluatorSHA256": sha256_file(EVALUATOR_SOURCE),
            "swiftEvaluatorWrapperSHA256": sha256_file(EVALUATOR),
            "validationImplementationSHA256": sha256_file(VALIDATION_SOURCE),
            "checkpoints": corpus.get("checkpoints"),
        },
        "limitations": [
            "The fixed reportedUnknown response trajectory is a controlled diagnostic, not real-learner evidence.",
            "Production assessment derives its predictive seed from each inventory. Shared numeric gold/predicted seed control remains unresolved and blocks confirmatory use of this development policy.",
            "The instability acceptance threshold remains unfrozen; this artifact cannot by itself pass ADR-0001.",
        ],
    }


def finalize_confirmatory_evidence(
    evidence: dict,
    *,
    freeze: dict,
    freeze_sha256: str,
    rules: dict,
    endpoint_registry: dict,
    endpoint_registry_sha256: str,
) -> dict:
    panel = evidence.get("panel")
    if panel not in {"ordinaryOccurrence", "representative"}:
        raise ValueError("confirmatory assessment evidence requires a frozen scoring panel")
    if endpoint_registry.get("protocolVersion") != evidence.get("protocolVersion"):
        raise ValueError("assessment endpoint registry targets a different protocol")
    if endpoint_registry_sha256 != freeze.get("endpointRegistrySHA256"):
        raise ValueError("confirmatory assessment endpoint registry differs from the execution freeze")
    validate_confirmatory_analysis_contract(freeze, rules)

    analysis = assessment_analysis(evidence["comparisons"], rules)
    support = analysis["support"]
    if support["documentCount"] <= 0:
        raise ValueError("confirmatory assessment evidence has no document opportunities")

    if panel == PRIMARY_ASSESSMENT_PANEL:
        endpoints = require_assessment_endpoints(endpoint_registry)
        assessment_endpoint = endpoints[ASSESSMENT_RELEASE_GATE_ID]
        gate_results = [
            assessment_gate_result(analysis, assessment_endpoint),
            semantic_parity_gate_result(analysis, endpoints[SEMANTIC_PARITY_GATE_ID]),
        ]
        statuses = {gate["status"] for gate in gate_results}
        status = (
            "fail"
            if "fail" in statuses
            else "pass"
            if statuses == {"pass"}
            else "inconclusive"
        )
        primary_endpoint = {
            "endpointID": PRIMARY_ASSESSMENT_ENDPOINT,
            "releaseGateID": ASSESSMENT_RELEASE_GATE_ID,
            "acceptanceThreshold": assessment_endpoint["thresholdValue"],
            "status": gate_results[0]["status"],
        }
        limitations = [
            "The fixed reportedUnknown response trajectory is a controlled diagnostic, not real-learner evidence.",
            "The frozen ordinary-occurrence artifact carries both the ADR-0001 assessment-instability gate and exact B-to-C requested semantic-parity gate; reconciliation-panel diagnostics remain separate.",
        ]
    else:
        gate_results = [
            {
                "gateID": "assessment-consequences-representative-diagnostic",
                "required": False,
                "status": "pass",
                "reason": (
                    "reconciliation-panel assessment diagnostics were measured but are not the frozen "
                    "ADR-0001 assessment release endpoint"
                ),
                "panel": panel,
            }
        ]
        status = "inconclusive"
        primary_endpoint = {
            "endpointID": PRIMARY_ASSESSMENT_ENDPOINT,
            "releaseGateID": None,
            "acceptanceThreshold": None,
            "status": "diagnostic-only",
        }
        limitations = [
            "The fixed reportedUnknown response trajectory is a controlled diagnostic, not real-learner evidence.",
            "This reconciliation-panel artifact is diagnostic-only; only ordinary-occurrence assessment evidence can satisfy the frozen ADR-0001 release gate.",
        ]

    result = dict(evidence)
    result.update({
        "freezeSHA256": freeze_sha256,
        "checkpoints": freeze.get("checkpoints"),
        "status": status,
        "exercisedOpportunityCount": support["documentCount"],
        "scenarioSuiteRegistrySHA256": freeze.get("scenarioSuiteRegistrySHA256"),
        "endpointRegistrySHA256": endpoint_registry_sha256,
        "gateResults": gate_results,
        "primaryEndpoint": primary_endpoint,
        "analysis": analysis,
        "limitations": limitations,
    })
    result["provenance"] = {
        **result["provenance"],
        "analysisRulesSHA256": freeze.get("analysisRulesSHA256"),
        "endpointRegistrySHA256": endpoint_registry_sha256,
    }
    return result


def validate_confirmatory_assessment_binding(
    freeze: dict,
    response_policy_path: Path,
    endpoint_registry_path: Path,
) -> None:
    policy = json.loads(response_policy_path.read_text(encoding="utf-8"))
    expected = {
        "assessmentEvidenceProducerSHA256": sha256_file(Path(__file__).resolve()),
        "assessmentResponsePolicySHA256": sha256_file(response_policy_path),
        "assessmentSwiftEvaluatorWrapperSHA256": sha256_file(EVALUATOR),
        "assessmentSwiftEvaluatorSHA256": sha256_file(EVALUATOR_SOURCE),
        "assessmentValidationImplementationSHA256": sha256_file(VALIDATION_SOURCE),
    }
    for field, digest in expected.items():
        if freeze.get(field) != digest:
            raise ValueError(f"confirmatory freeze does not bind current {field}")
    if freeze.get("endpointRegistrySHA256") != sha256_file(endpoint_registry_path):
        raise ValueError("confirmatory freeze does not bind the current endpoint registry")
    if freeze.get("assessmentResponsePolicyVersion") != policy.get("policyVersion"):
        raise ValueError("confirmatory freeze does not bind current assessment response-policy version")
    if freeze.get("assessmentPrimaryInstabilityEndpointID") != PRIMARY_ASSESSMENT_ENDPOINT:
        raise ValueError("confirmatory freeze does not bind the assessment primary instability endpoint")


def self_test() -> None:
    records = [
        {
            "assignmentID": "a0",
            "physicalOccurrenceID": "p0",
            "sampledUnitIndex": 0,
            "utf16Location": 0,
            "utf16Length": 4,
            "surface": "lead",
            "lemmaOrAnchor": "lead",
            "anchorKey": "anchor|en|lemma|lead",
            "predictedPartOfSpeech": None,
            "finalLexicalKey": None,
            "resolutionState": "unresolved",
            "assessmentIdentityPolicy": "directEvidenceOnly",
        },
        {
            "assignmentID": "a1",
            "physicalOccurrenceID": "p1",
            "sampledUnitIndex": 0,
            "utf16Location": 10,
            "utf16Length": 4,
            "surface": "lead",
            "lemmaOrAnchor": "lead",
            "anchorKey": "anchor|en|lemma|lead",
            "predictedPartOfSpeech": None,
            "finalLexicalKey": None,
            "resolutionState": "unresolved",
            "assessmentIdentityPolicy": "directEvidenceOnly",
        },
        {
            "assignmentID": "a2",
            "physicalOccurrenceID": "p2",
            "sampledUnitIndex": 0,
            "utf16Location": 20,
            "utf16Length": 4,
            "surface": "lead",
            "lemmaOrAnchor": "lead",
            "anchorKey": "anchor|en|lemma|lead",
            "predictedPartOfSpeech": None,
            "finalLexicalKey": None,
            "resolutionState": "resolvedSplit",
            "assessmentIdentityPolicy": "directEvidenceOnly",
        },
    ]
    middle = predicted_inventory(records, {"p1"})
    if [row["canonicalKey"] for row in middle] != ["anchor|en|lemma|lead|direct|1"]:
        raise AssertionError("direct-evidence ordinal was recomputed after scoring-panel filtering")
    residual = predicted_inventory(records, {"p2"})
    if [row["canonicalKey"] for row in residual] != [
        "anchor|en|lemma|lead|residual|direct|2"
    ]:
        raise AssertionError("resolved residual direct-evidence identity changed")
    gold = gold_inventory([
        {"goldLexicalKey": "en|lead|noun|"},
        {"goldLexicalKey": "en|lead|noun|"},
    ])
    if gold != [{
        "canonicalKey": "en|lead|noun|",
        "displayLemma": "lead",
        "partOfSpeech": "noun",
        "identityPolicy": "fullInference",
        "occurrenceCount": 2,
    }]:
        raise AssertionError("gold assessment inventory aggregation changed")
    policy = json.loads(DEFAULT_RESPONSE_POLICY.read_text(encoding="utf-8"))
    validate_response_policy(policy, confirmatory=False)
    try:
        validate_response_policy(policy, confirmatory=True)
    except ValueError as error:
        if "frozen response policy" not in str(error):
            raise
    else:
        raise AssertionError("development response policy incorrectly became confirmatory-eligible")
    frozen_policy = json.loads(json.dumps(policy))
    frozen_policy["status"] = "frozen"
    try:
        validate_response_policy(frozen_policy, confirmatory=True)
    except ValueError as error:
        if "shared numeric" not in str(error):
            raise
    else:
        raise AssertionError("unresolved shared seed incorrectly became confirmatory-eligible")

    comparisons = []
    fixture_values = {
        "book-1": {
            "workFamilyID": "work-1",
            "dependencyGroupID": "dependency-1",
            "values": {
                "A-requested": 0.8,
                "B-requested": 0.6,
                "C-requested": 0.6,
                "C-automatic": 0.6,
            },
        },
        "book-2": {
            "workFamilyID": "work-1",
            "dependencyGroupID": "dependency-1",
            "values": {
                "A-requested": 0.4,
                "B-requested": 0.2,
                "C-requested": 0.2,
                "C-automatic": 0.2,
            },
        },
        "book-3": {
            "workFamilyID": "work-2",
            "dependencyGroupID": "dependency-2",
            "values": {
                "A-requested": 0.6,
                "B-requested": 0.3,
                "C-requested": 0.3,
                "C-automatic": 0.3,
            },
        },
    }
    for document_id, fixture_value in fixture_values.items():
        for run_id, value in fixture_value["values"].items():
            comparisons.append({
                "documentID": document_id,
                "workFamilyID": fixture_value["workFamilyID"],
                "dependencyGroupID": fixture_value["dependencyGroupID"],
                "runID": run_id,
                "languageCode": "en",
                "inventorySHA256": "i" * 64,
                "requestedSemanticComponents": {
                    "lexicalPartitionSHA256": "l" * 64,
                    "resolutionStateSHA256": "r" * 64,
                    "assessmentIdentityPolicySHA256": "p" * 64,
                },
                "diagnostics": {
                    PRIMARY_ASSESSMENT_ENDPOINT: value,
                    "predictedQuestionPath": ["question-1", "question-2"],
                },
            })
    rules = {
        "bootstrap": {
            "primaryCluster": "dependencyGroupID",
            "sensitivityCluster": "workFamilyID",
            "confidenceInterval": 0.95,
            "replicates": 100,
            "seed": 7,
        }
    }
    analysis = assessment_analysis(comparisons, rules)
    if abs(analysis["primaryEstimand"]["runValues"]["A-requested"] - 0.6) > 1e-12:
        raise AssertionError("assessment primary estimand stopped using equal-work weighting")
    primary = analysis["contrasts"]["A-requested->B-requested"]["dependencyGroupPrimary"]
    if abs(primary["pointDelta"] - (-0.25)) > 1e-12:
        raise AssertionError("assessment A-to-B gold-relative instability delta changed")
    endpoint = {
        "contrast": "A-requested->B-requested",
        "metric": ASSESSMENT_RELEASE_METRIC,
        "direction": "lower-is-better",
        "confidenceMethod": "dependency-group-bootstrap-95-two-sided",
        "thresholdValue": -0.1,
    }
    if assessment_gate_result(analysis, endpoint)["status"] != "pass":
        raise AssertionError("clearly favorable assessment instability failed its release gate")
    endpoint["thresholdValue"] = -0.22
    if assessment_gate_result(analysis, endpoint)["status"] != "inconclusive":
        raise AssertionError("uncertain assessment instability did not remain inconclusive")
    endpoint["thresholdValue"] = -0.3
    if assessment_gate_result(analysis, endpoint)["status"] != "fail":
        raise AssertionError("observed assessment threshold violation did not fail")
    parity_endpoint = {
        "contrast": "B-requested->C-requested",
        "metric": SEMANTIC_PARITY_METRIC,
        "direction": "lower-is-better",
        "confidenceMethod": "exact-count",
        "thresholdValue": 0,
    }
    if semantic_parity_gate_result(analysis, parity_endpoint)["status"] != "pass":
        raise AssertionError("exact B-to-C requested semantic parity did not pass")
    mismatched = json.loads(json.dumps(comparisons))
    next(
        row
        for row in mismatched
        if row["documentID"] == "book-1" and row["runID"] == "C-requested"
    )["inventorySHA256"] = "x" * 64
    mismatch_analysis = assessment_analysis(mismatched, rules)
    mismatch_gate = semantic_parity_gate_result(mismatch_analysis, parity_endpoint)
    if mismatch_gate["status"] != "fail" or mismatch_gate["value"] != 1:
        raise AssertionError("B-to-C requested semantic mismatch did not fail exactly once")
    print("representative-book assessment evidence producer self-test passed")


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--corpus-manifest", type=Path)
    parser.add_argument("--gold-manifest", type=Path)
    parser.add_argument("--annotation-dir", type=Path, action="append", default=[])
    parser.add_argument("--exports-root", type=Path)
    parser.add_argument("--response-policy", type=Path, default=DEFAULT_RESPONSE_POLICY)
    parser.add_argument("--output", type=Path)
    parser.add_argument("--analysis-rules", type=Path)
    parser.add_argument("--endpoint-registry", type=Path)
    parser.add_argument("--confirmatory-freeze", type=Path)
    parser.add_argument("--self-test", action="store_true")
    args = parser.parse_args()

    if args.self_test:
        self_test()
        return 0
    required = (args.corpus_manifest, args.gold_manifest, args.exports_root, args.output)
    if any(value is None for value in required) or not args.annotation_dir:
        parser.error(
            "--corpus-manifest, --gold-manifest, --annotation-dir, --exports-root, and --output are required"
        )

    corpus = json.loads(args.corpus_manifest.read_text(encoding="utf-8"))
    gold = json.loads(args.gold_manifest.read_text(encoding="utf-8"))
    response_policy = json.loads(args.response_policy.read_text(encoding="utf-8"))
    if gold.get("checkpoints") != corpus.get("checkpoints"):
        raise ValueError("gold and corpus checkpoint provenance differ")
    confirmatory = gold.get("dataRole") == "confirmatory"
    validate_response_policy(response_policy, confirmatory=confirmatory)
    rules = None
    endpoint_registry = None
    freeze = None
    if confirmatory:
        if args.analysis_rules is None or args.endpoint_registry is None \
                or args.confirmatory_freeze is None:
            raise ValueError(
                "confirmatory assessment evidence requires --analysis-rules, --endpoint-registry, "
                "and --confirmatory-freeze"
            )
        rules = json.loads(args.analysis_rules.read_text(encoding="utf-8"))
        endpoint_registry = json.loads(args.endpoint_registry.read_text(encoding="utf-8"))
        validate_confirmatory_freeze(
            args.confirmatory_freeze,
            args.corpus_manifest,
            args.gold_manifest,
            args.analysis_rules,
            corpus["checkpoints"],
        )
        freeze = json.loads(args.confirmatory_freeze.read_text(encoding="utf-8"))
        validate_confirmatory_assessment_binding(
            freeze,
            args.response_policy,
            args.endpoint_registry,
        )

    annotations = annotation_map(gold, args.annotation_dir)
    evidence = build_assessment_evidence(
        corpus,
        gold,
        annotations,
        args.exports_root.resolve(),
        response_policy,
        sha256_file(args.response_policy),
    )
    evidence["provenance"]["corpusManifestSHA256"] = sha256_file(args.corpus_manifest)
    evidence["provenance"]["goldManifestSHA256"] = sha256_file(args.gold_manifest)
    if confirmatory:
        assert freeze is not None and rules is not None and endpoint_registry is not None
        evidence = finalize_confirmatory_evidence(
            evidence,
            freeze=freeze,
            freeze_sha256=sha256_file(args.confirmatory_freeze),
            rules=rules,
            endpoint_registry=endpoint_registry,
            endpoint_registry_sha256=sha256_file(args.endpoint_registry),
        )
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(
        json.dumps(evidence, indent=2, sort_keys=True) + "\n",
        encoding="utf-8",
    )
    print(f"wrote representative-book assessment evidence: {args.output}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
