#!/usr/bin/env python3
from __future__ import annotations

import json
import subprocess
import sys
import tempfile
from pathlib import Path

from build_representative_book_gold_manifest import build_gold_manifest
from freeze_representative_book_experiment import (
    REQUIRED_CONFIRMATORY_CHECKS,
    REQUIRED_ENDPOINT_IDS,
    require_frozen_endpoint_registry,
    require_frozen_rules,
)
from representative_book_annotation_contract import resolve_occurrence_annotation
from run_representative_book_checkpoint_exports import (
    CHECKPOINTS,
    harness_sha256,
    validate_confirmatory_freeze,
)


def annotation_pass(
    annotator: str,
    *,
    lemma: str = "record",
    part: str = "noun",
) -> dict:
    return {
        "annotatorID": annotator,
        "submittedAtUTC": "2026-10-02T10:00:00Z",
        "reviewStatus": "approved",
        "goldLemma": lemma,
        "goldPartOfSpeech": part,
        "rejectionReason": None,
    }


def occurrence() -> dict:
    return {
        "occurrenceID": "book-u1-t0",
        "sourceUnitNumber": 1,
        "sampledUnitIndex": 0,
        "utf16Location": 0,
        "utf16Length": 6,
        "surface": "record",
        "goldLemma": "",
        "goldPartOfSpeech": "",
        "reviewStatus": "unreviewed",
        "annotationPasses": [],
        "adjudication": None,
    }


def expect_error(fn, contains: str) -> None:
    try:
        fn()
    except ValueError as error:
        if contains not in str(error):
            raise AssertionError(f"expected error containing {contains!r}, got {error!r}") from error
        return
    raise AssertionError(f"expected ValueError containing {contains!r}")


def test_annotation_contract() -> None:
    row = occurrence()
    row["annotationPasses"] = [annotation_pass("rater-a"), annotation_pass("rater-b")]
    row["reviewStatus"] = "approved"
    row["goldLemma"] = "record"
    row["goldPartOfSpeech"] = "noun"
    resolved = resolve_occurrence_annotation(row, require_double_annotation=True)
    assert resolved["reviewStatus"] == "approved"
    assert resolved["annotationPassCount"] == 2
    assert resolved["agreement"] == "completeAgreement"
    assert len(set(resolved["annotationPassSHA256"])) == 2

    duplicate = occurrence()
    duplicate["annotationPasses"] = [annotation_pass("same"), annotation_pass("same")]
    expect_error(
        lambda: resolve_occurrence_annotation(duplicate, require_double_annotation=True),
        "distinct annotatorID",
    )

    disagreement = occurrence()
    disagreement["annotationPasses"] = [
        annotation_pass("rater-a", part="noun"),
        annotation_pass("rater-b", part="verb"),
    ]
    expect_error(
        lambda: resolve_occurrence_annotation(disagreement, require_double_annotation=True),
        "require adjudication",
    )
    disagreement["adjudication"] = {
        "adjudicatorID": "adjudicator",
        "adjudicatedAtUTC": "2026-10-02T11:00:00Z",
        "reviewStatus": "approved",
        "goldLemma": "record",
        "goldPartOfSpeech": "verb",
        "reason": "Context establishes an infinitival verb use.",
    }
    disagreement["reviewStatus"] = "approved"
    disagreement["goldLemma"] = "record"
    disagreement["goldPartOfSpeech"] = "verb"
    resolved = resolve_occurrence_annotation(disagreement, require_double_annotation=True)
    assert resolved["goldPartOfSpeech"] == "verb"
    assert resolved["agreement"] == "disagreementAdjudicated"


def test_gold_freeze_contract() -> None:
    corpus = {
        "protocolVersion": "self-test",
        "checkpoints": {"A": "a", "B": "b", "C": "c"},
        "samplingPolicies": {
            "ordinaryOccurrence": "representative-book-ordinary-occurrence-v1",
            "representative": "representative-book-representative-v2",
            "developmentChallenge": "representative-book-challenge-v3",
        },
        "documents": [
            {
                "documentID": "book",
                "workFamilyID": "work",
                "sourceSHA256": "a" * 64,
                "dataRole": "confirmatory",
                "documentFormat": "pdf",
                "language": "en",
            }
        ],
    }
    base = {
        "schemaVersion": 3,
        "panel": "ordinaryOccurrence",
        "candidateSelectionPolicyVersion": "representative-book-ordinary-occurrence-v1",
        "sampledTextSHA256": "b" * 64,
        "source": {
            "alias": "book",
            "sourceSHA256": "a" * 64,
            "languageCode": "en",
            "documentFormat": "pdf",
            "dataRole": "confirmatory",
            "sampledUnitNumbers": [1],
            "sampledTokenCount": 1,
        },
        "anchors": [{"occurrences": [occurrence()]}],
    }
    with tempfile.TemporaryDirectory() as raw:
        directory = Path(raw)
        draft_path = directory / "draft.json"
        draft_path.write_text(json.dumps(base), encoding="utf-8")
        draft = build_gold_manifest(
            corpus,
            [draft_path],
            "confirmatory",
            "ordinaryOccurrence",
            False,
            True,
        )
        assert draft["documents"][0]["unreviewedOccurrenceCount"] == 1
        expect_error(
            lambda: build_gold_manifest(
                corpus,
                [draft_path],
                "confirmatory",
                "ordinaryOccurrence",
                True,
                True,
            ),
            "independent annotation passes",
        )

        frozen_annotation = json.loads(json.dumps(base))
        frozen_occurrence = frozen_annotation["anchors"][0]["occurrences"][0]
        frozen_occurrence["annotationPasses"] = [
            annotation_pass("rater-a"),
            annotation_pass("rater-b"),
        ]
        frozen_occurrence["reviewStatus"] = "approved"
        frozen_occurrence["goldLemma"] = "record"
        frozen_occurrence["goldPartOfSpeech"] = "noun"
        frozen_path = directory / "frozen.json"
        frozen_path.write_text(json.dumps(frozen_annotation), encoding="utf-8")
        frozen = build_gold_manifest(
            corpus,
            [frozen_path],
            "confirmatory",
            "ordinaryOccurrence",
            True,
            True,
        )
        document = frozen["documents"][0]
        assert frozen["status"] == "frozen"
        assert document["doubleAnnotatedOccurrenceCount"] == 1
        assert document["agreementOccurrenceCount"] == 1


def test_frozen_rule_prerequisites() -> None:
    incomplete = {
        "analysisStatus": "development-not-frozen",
        "bootstrap": {},
    }
    expect_error(lambda: require_frozen_rules(incomplete), "not frozen")

    rules = {
        "analysisStatus": "frozen",
        "bootstrap": {
            "primaryCluster": "dependencyGroupID",
            "sensitivityCluster": "workFamilyID",
            "replicates": 1000,
        },
        "nonInferiorityMargins": {
            "assessmentInstability": 0.01,
            "falseMergeRate": 0.01,
        },
        "plannedStratification": ["language"],
        "missingDataPolicy": {"fixedDenominator": True},
        "stoppingEnrollmentRule": {"automaticSplitAdequacyTarget": 250},
        "retryPolicy": {
            "allowed": "infrastructure-only",
            "maximumInfrastructureRetriesPerScheduledRun": 1,
            "allowedInfrastructureFailureClasses": ["compiler-or-runner-interruption"],
        },
        "splitAdequacy": {
            "minimumEvaluableEventsPerLanguage": 50,
            "minimumEvaluableEventsPerDependencyGroup": 1,
        },
        "coverageGuardrails": {
            "minimumUsefulResolvedCoverageByLanguage": {"en": 0.8, "de": 0.8},
            "maximumCorrectOutputYieldLossByLanguage": {"en": 0.01, "de": 0.01},
            "maximumDirectEvidenceOnlyBurdenByLanguage": {"en": 0.2, "de": 0.2},
        },
        "mergeSafetyGuardrails": {
            "maximumPredictedMergeImpurity": 0.01,
            "maximumCollisionAffectedOccurrenceRate": 0.02,
        },
        "requiredConfirmatoryChecks": sorted(REQUIRED_CONFIRMATORY_CHECKS),
    }
    require_frozen_rules(rules)
    rules["splitAdequacy"]["minimumEvaluableEventsPerLanguage"] = None
    expect_error(lambda: require_frozen_rules(rules), "minimumEvaluableEventsPerLanguage")

    registry = {
        "status": "frozen",
        "endpoints": [
            {
                "endpointID": endpoint_id,
                "requiredForRelease": True,
                "thresholdValue": 0.01,
            }
            for endpoint_id in sorted(REQUIRED_ENDPOINT_IDS)
        ],
    }
    require_frozen_endpoint_registry(registry)
    registry["endpoints"][0]["thresholdValue"] = None
    expect_error(
        lambda: require_frozen_endpoint_registry(registry),
        "has no frozen threshold",
    )


def test_confirmatory_bundle_panel_binding() -> None:
    repo = Path(__file__).resolve().parents[1]
    bundle = {
        "panel": "ordinaryOccurrence",
        "sourceSHA256": "a" * 64,
        "annotationSHA256": "b" * 64,
        "sampledTextSHA256": "c" * 64,
        "candidateSelectionPolicyVersion": "representative-book-ordinary-occurrence-v1",
    }
    freeze = {
        "status": "frozen",
        "checkpoints": CHECKPOINTS,
        "corpusManifestSHA256": "d" * 64,
        "analysisRulesSHA256": "e" * 64,
        "analysisCodeSHA256": "f" * 64,
        "holdoutManifestSHA256": "0" * 64,
        "goldManifestSHA256ByPanel": {
            "ordinaryOccurrence": "1" * 64,
            "representative": "2" * 64,
        },
        "samplingPolicies": {
            "ordinaryOccurrence": "representative-book-ordinary-occurrence-v1",
            "representative": "representative-book-representative-v2",
        },
        "documents": [
            {
                "panel": "ordinaryOccurrence",
                "sourceSHA256": bundle["sourceSHA256"],
                "annotationSHA256": bundle["annotationSHA256"],
                "sampledTextSHA256": bundle["sampledTextSHA256"],
                "candidateSelectionPolicyVersion": bundle[
                    "candidateSelectionPolicyVersion"
                ],
            }
        ],
        "checkpointExportHarnessSHA256": {
            checkpoint: harness_sha256(repo, checkpoint) for checkpoint in CHECKPOINTS
        },
    }
    with tempfile.TemporaryDirectory() as raw:
        path = Path(raw) / "freeze.json"
        path.write_text(json.dumps(freeze), encoding="utf-8")
        validate_confirmatory_freeze(path, bundle, repo)
        wrong_panel = dict(bundle)
        wrong_panel["panel"] = "representative"
        expect_error(
            lambda: validate_confirmatory_freeze(path, wrong_panel, repo),
            "not part of the frozen gold population",
        )


def test_confirmatory_freeze_cli() -> None:
    repo = Path(__file__).resolve().parents[1]
    checkpoints = CHECKPOINTS
    corpus = {
        "protocolVersion": "self-test",
        "checkpoints": checkpoints,
        "samplingPolicies": {
            "ordinaryOccurrence": "representative-book-ordinary-occurrence-v1",
            "representative": "representative-book-representative-v2",
        },
        "documents": [
            {
                "documentID": "book",
                "sourceSHA256": "a" * 64,
                "dataRole": "confirmatory",
            }
        ],
    }
    holdout = {
        "checkpoints": checkpoints,
        "samplingPolicies": corpus["samplingPolicies"],
        "documents": corpus["documents"],
    }
    rules = {
        "analysisStatus": "frozen",
        "bootstrap": {
            "primaryCluster": "dependencyGroupID",
            "sensitivityCluster": "workFamilyID",
            "replicates": 1000,
        },
        "nonInferiorityMargins": {
            "assessmentInstability": 0.01,
            "falseMergeRate": 0.01,
        },
        "plannedStratification": ["language"],
        "missingDataPolicy": {"fixedDenominator": True},
        "stoppingEnrollmentRule": {"automaticSplitAdequacyTarget": 250},
        "retryPolicy": {
            "allowed": "infrastructure-only",
            "maximumInfrastructureRetriesPerScheduledRun": 1,
            "allowedInfrastructureFailureClasses": ["compiler-or-runner-interruption"],
        },
        "splitAdequacy": {
            "minimumEvaluableEventsPerLanguage": 50,
            "minimumEvaluableEventsPerDependencyGroup": 1,
        },
        "coverageGuardrails": {
            "minimumUsefulResolvedCoverageByLanguage": {"en": 0.8, "de": 0.8},
            "maximumCorrectOutputYieldLossByLanguage": {"en": 0.01, "de": 0.01},
            "maximumDirectEvidenceOnlyBurdenByLanguage": {"en": 0.2, "de": 0.2},
        },
        "mergeSafetyGuardrails": {
            "maximumPredictedMergeImpurity": 0.01,
            "maximumCollisionAffectedOccurrenceRate": 0.02,
        },
        "requiredConfirmatoryChecks": sorted(REQUIRED_CONFIRMATORY_CHECKS),
    }
    registry = {
        "status": "frozen",
        "protocolVersion": "self-test",
        "endpoints": [
            {
                "endpointID": endpoint_id,
                "requiredForRelease": True,
                "thresholdValue": 0.01,
            }
            for endpoint_id in sorted(REQUIRED_ENDPOINT_IDS)
        ],
    }
    amendment = {
        "status": "frozen",
        "confirmatoryExecutionAuthorized": True,
        "protocolVersion": "self-test",
        "panels": {
            panel: {"policyVersion": policy}
            for panel, policy in corpus["samplingPolicies"].items()
        },
    }
    gold_by_panel = {}
    for panel, policy in corpus["samplingPolicies"].items():
        gold_by_panel[panel] = {
            "status": "frozen",
            "dataRole": "confirmatory",
            "panel": panel,
            "checkpoints": checkpoints,
            "annotationProtocolVersion": "independent-double-annotation-v1",
            "documents": [
                {
                    "documentID": "book",
                    "sourceSHA256": "a" * 64,
                    "annotationSHA256": ("b" if panel == "ordinaryOccurrence" else "c") * 64,
                    "sampledTextSHA256": ("d" if panel == "ordinaryOccurrence" else "e") * 64,
                    "candidateSelectionPolicyVersion": policy,
                    "annotationSchemaVersion": 3,
                    "approvedOccurrenceCount": 1,
                    "rejectedOccurrenceCount": 0,
                    "unreviewedOccurrenceCount": 0,
                    "doubleAnnotatedOccurrenceCount": 1,
                }
            ],
        }

    with tempfile.TemporaryDirectory() as raw:
        directory = Path(raw)

        def write(name: str, value: dict) -> Path:
            path = directory / name
            path.write_text(json.dumps(value), encoding="utf-8")
            return path

        corpus_path = write("corpus.json", corpus)
        holdout_path = write("holdout.json", holdout)
        rules_path = write("rules.json", rules)
        registry_path = write("registry.json", registry)
        amendment_path = write("amendment.json", amendment)
        ordinary_path = write("ordinary.json", gold_by_panel["ordinaryOccurrence"])
        representative_path = write("representative.json", gold_by_panel["representative"])
        output_path = directory / "freeze.json"
        command = [
            sys.executable,
            str(repo / "scripts/freeze_representative_book_experiment.py"),
            "--corpus-manifest",
            str(corpus_path),
            "--holdout-manifest",
            str(holdout_path),
            "--gold-manifest",
            str(ordinary_path),
            "--gold-manifest",
            str(representative_path),
            "--analysis-rules",
            str(rules_path),
            "--endpoint-registry",
            str(registry_path),
            "--sampling-amendment",
            str(amendment_path),
            "--output",
            str(output_path),
        ]
        subprocess.run(command, cwd=repo, check=True, capture_output=True, text=True)
        freeze = json.loads(output_path.read_text(encoding="utf-8"))
        assert freeze["goldPanels"] == ["ordinaryOccurrence", "representative"]
        assert len(freeze["documents"]) == 2

        missing_command = list(command)
        second_gold_index = len(missing_command) - 1 - missing_command[::-1].index(
            "--gold-manifest"
        )
        del missing_command[second_gold_index:second_gold_index + 2]
        missing_panel = subprocess.run(
            missing_command,
            cwd=repo,
            check=False,
            capture_output=True,
            text=True,
        )
        assert missing_panel.returncode != 0
        assert "requires both scoring panels" in missing_panel.stderr


def main() -> None:
    test_annotation_contract()
    test_gold_freeze_contract()
    test_frozen_rule_prerequisites()
    test_confirmatory_bundle_panel_binding()
    test_confirmatory_freeze_cli()
    print("representative-book experiment contract tests passed")


if __name__ == "__main__":
    main()
