#!/usr/bin/env python3
from __future__ import annotations

import argparse
import hashlib
import json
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
                "endpointID": "selectedDeckSymmetricDifferenceNormalizedByUnion",
                "value": diagnostics.get("selectedDeckSymmetricDifferenceNormalizedByUnion"),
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
            "endpointID": "selectedDeckSymmetricDifferenceNormalizedByUnion",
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


def validate_confirmatory_assessment_binding(
    freeze: dict,
    response_policy_path: Path,
) -> None:
    policy = json.loads(response_policy_path.read_text(encoding="utf-8"))
    expected = {
        "assessmentEvidenceProducerSHA256": sha256_file(Path(__file__).resolve()),
        "assessmentResponsePolicySHA256": sha256_file(response_policy_path),
        "assessmentSwiftEvaluatorSHA256": sha256_file(EVALUATOR_SOURCE),
        "assessmentValidationImplementationSHA256": sha256_file(VALIDATION_SOURCE),
    }
    for field, digest in expected.items():
        if freeze.get(field) != digest:
            raise ValueError(f"confirmatory freeze does not bind current {field}")
    if freeze.get("assessmentResponsePolicyVersion") != policy.get("policyVersion"):
        raise ValueError("confirmatory freeze does not bind current assessment response-policy version")
    if freeze.get("assessmentPrimaryInstabilityEndpointID") \
            != "selectedDeckSymmetricDifferenceNormalizedByUnion":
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
    if confirmatory:
        if args.analysis_rules is None or args.confirmatory_freeze is None:
            raise ValueError(
                "confirmatory assessment evidence requires --analysis-rules and --confirmatory-freeze"
            )
        validate_confirmatory_freeze(
            args.confirmatory_freeze,
            args.corpus_manifest,
            args.gold_manifest,
            args.analysis_rules,
            corpus["checkpoints"],
        )
        freeze = json.loads(args.confirmatory_freeze.read_text(encoding="utf-8"))
        validate_confirmatory_assessment_binding(freeze, args.response_policy)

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
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(
        json.dumps(evidence, indent=2, sort_keys=True) + "\n",
        encoding="utf-8",
    )
    print(f"wrote representative-book assessment evidence: {args.output}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
