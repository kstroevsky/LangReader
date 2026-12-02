#!/usr/bin/env python3
from __future__ import annotations

import copy
import hashlib
import itertools
import json
import math
import os
import subprocess
import sys
import tempfile
import threading
from types import ModuleType, SimpleNamespace
from concurrent.futures import ThreadPoolExecutor
from fractions import Fraction
from pathlib import Path
from unittest.mock import patch

from aggregate_representative_book_release_evidence import aggregate_probability_audit
from analyze_representative_book_probability_audit import (
    _deterministic_difference,
    _load_predictions,
    binomial_cdf,
    capture_scheduled_outputs,
    cp_bounds,
    evaluate,
    human_reference_comparison,
    joint_region,
    precision_preflight,
    validate_sealed_analysis_inputs,
)
from build_representative_book_probability_audit import (
    make_design,
    select_second_review,
    validate_design,
)
from build_representative_book_development_automated_report import build_report as build_automated_report
from build_representative_book_development_feasibility import (
    _lemma_anchor_group_observation,
    _lambda_one_synthetic_precision,
    _possible_differences,
    _split_claim_preflight,
    _split_event_diagnostics,
    _synthetic_precision,
    _transition_diagnostics,
    _unique_to_absent_diagnostics,
    _weighted_bounds,
    _wilson_lower,
    build_feasibility_report,
)
from simulate_representative_book_probability_audit import (
    SCENARIOS, _compressed_population, _synthetic_outcome, simulate,
)
from build_representative_book_reference import (
    REFERENCE_ALIGNMENT_POLICY,
    REFERENCE_CONTEXT_POLICY,
    REFERENCE_NORMALIZATION_POLICY,
    REFERENCE_PIPELINE_VERSION,
    UPOS,
    align,
    cached_tokens,
    configuration_record,
    run_reference,
    write_bound_development_reference,
    stanza_config,
)
from freeze_representative_book_experiment import (
    build_probability_audit_label_output_seal,
    build_probability_audit_preoutput_certificate,
    validate_probability_audit_reservation_inventory,
)
import validate_vocabulary_development_confirmation_reservation_v19 as reservation_v19
from representative_book_lexical_identity import canonical_lemma, lexical_key
from representative_book_probability_audit_contract import (
    DEVELOPMENT_REGENERATION_INPUTS,
    MODES,
    certificate_identity,
    development_producer_binding,
    development_package_path,
    validate_development_regeneration_selection,
    read_development_source_bundles,
    validate_development_producer_outputs,
    digest,
    human_reliability_summary,
    resolved_human_labels,
    identity,
    validate_certificate,
    validate_frame,
    validate_frame_source_bundles,
    validate_human_label_log,
    validate_reference_output,
    validate_run_dispositions,
)
import run_representative_book_checkpoint_exports as checkpoint_exports
from run_representative_book_checkpoint_exports import (
    file_sha256,
    validate_probability_audit_execution_certificate,
)
from serve_representative_book_probability_audit import (
    JSONLJournalIntegrityError,
    _first_pass_assignments,
    _settle_first_pass_assignments,
    _reserve_allows_optional_diagnostic,
    append_jsonl,
    blind_item,
    claim_first_pass_item,
    export_calibration_evidence,
    export_human_label_log,
    import_calibration_evidence,
    next_item,
    read_jsonl,
    record_reviewer_qualification,
    record_timer_event,
    register_reviewer,
    renew_first_pass_assignment,
    review_progress,
    save_adjudication,
    save_submission,
    seal_first_pass,
    submit_first_pass_assignment,
    timer_summary,
    review_timer_summary,
    validate_adjudication,
    validate_submission,
)


ROOT = Path(__file__).resolve().parents[1]


def expect_error(fn, contains: str) -> None:
    try:
        fn()
    except (ValueError, TypeError) as error:
        if contains not in str(error):
            raise AssertionError(f"expected {contains!r}, got {error!r}") from error
        return
    raise AssertionError(f"expected error containing {contains!r}")


def make_frame() -> dict:
    specs = [
        ("en-trans", "translated", "en", "1"),
        ("de-trans", "translated", "de", "2"),
        ("en-only", "english-only", "en", "3"),
        ("de-only", "german-only", "de", "4"),
    ]
    documents = []
    for doc_id, work, language, digit in specs:
        document = {
            "documentID": doc_id,
            "workFamilyID": work,
            "language": language,
            "dataRole": "development",
            "panel": "ordinaryOccurrence",
            "sourceSHA256": digit * 64,
            "sourceFormat": "pdf" if language == "en" else "epub",
            "sampledTextSHA256": (str((int(digit) + 4) % 10)) * 64,
            "candidateSelectionPolicyVersion": "representative-book-ordinary-occurrence-v2",
            "sourceUnitCount": 1,
            "sampledUnitNumbers": [1],
            "disposition": "eligible",
            "occurrenceCount": 2,
            "occurrences": [],
        }
        for ordinal in range(2):
            occurrence = {
                "sourceUnitNumber": 1,
                "sampledUnitIndex": 0,
                "utf16Location": ordinal * 10,
                "utf16Length": 5,
                "surface": f"word{ordinal}",
                "context": f"context word{ordinal}",
                "contextFingerprint": digest([doc_id, ordinal]),
            }
            occurrence["itemID"] = identity(occurrence, document)
            document["occurrences"].append(occurrence)
        documents.append(document)
    frame = {
        "schemaVersion": 1,
        "evidenceRoute": "probabilityAudit",
        "artifactKind": "sourceFrame",
        "role": "development",
        "panel": "ordinaryOccurrence",
        "sourceManifestSHA256": "a" * 64,
        "documents": documents,
        "processingScope": "sampledTextAndIndex",
        "languageProbeScope": "sampledTextDiagnostic",
        "identityPolicy": "lowercase-lemma-coarse-pos-v1",
    }
    frame["frameSHA256"] = digest(frame)
    validate_frame(frame)
    return frame


def make_reference(frame: dict) -> dict:
    value = {
        "schemaVersion": 1,
        "evidenceRoute": "probabilityAudit",
        "artifactKind": "machineReference",
        "frameSHA256": frame["frameSHA256"],
        "referenceIsHumanGold": False,
        "configurations": {},
        "documents": [],
    }
    for doc in frame["documents"]:
        value["documents"].append({
            "documentID": doc["documentID"],
            "sourceSHA256": doc["sourceSHA256"],
            "disposition": doc["disposition"],
            "items": [
                {
                    "itemID": item["itemID"],
                    "alignment": "noReference",
                    "mappedLemma": None,
                    "mappedPOS": None,
                    "rawReference": None,
                    "referenceIsHumanGold": False,
                }
                for item in doc["occurrences"]
            ],
        })
    value["referenceOutputSHA256"] = digest(value)
    validate_reference_output(value, frame)
    return value


def test_identity_and_frame() -> None:
    assert canonical_lemma(" Straße ") == "straße"
    assert canonical_lemma("Straße") != canonical_lemma("Strasse")
    assert lexical_key("de", "Straße", "noun") != lexical_key("de", "Strasse", "noun")
    frame = make_frame()
    tampered = copy.deepcopy(frame)
    tampered["documents"][0]["occurrences"][0]["surface"] = "changed"
    expect_error(lambda: validate_frame(tampered), "modified")
    for mutation, message in (
        ({"utf16Location": -1}, "invalid UTF-16 range"),
        ({"utf16Length": 0}, "invalid UTF-16 range"),
        ({"utf16Length": -1}, "invalid UTF-16 range"),
        ({"utf16Location": True}, "invalid UTF-16 range"),
        ({"sampledUnitIndex": -1}, "sampled unit"),
        ({"sampledUnitIndex": 1}, "sampled unit"),
        ({"sourceUnitNumber": 2}, "sampled unit"),
    ):
        malformed = copy.deepcopy(frame)
        item = malformed["documents"][0]["occurrences"][0]
        item.update(mutation)
        item["itemID"] = identity(item, malformed["documents"][0])
        malformed["frameSHA256"] = digest({
            key: value for key, value in malformed.items() if key != "frameSHA256"
        })
        expect_error(lambda malformed=malformed: validate_frame(malformed), message)


def test_physical_sample_bundle_validation() -> None:
    text0 = "Start 😀 e\u0301 Straße End \u0329"
    text1 = "a" * 120 + " Tiger " + "b" * 120
    texts = [text0, text1]
    sampled_hash = hashlib.sha256("\n\x1e\n".join(texts).encode("utf-8")).hexdigest()
    document = {
        "documentID": "en-physical", "workFamilyID": "physical", "language": "en",
        "dataRole": "development", "panel": "ordinaryOccurrence",
        "sourceSHA256": "1" * 64, "sourceFormat": "pdf",
        "sampledTextSHA256": sampled_hash,
        "candidateSelectionPolicyVersion": "representative-book-ordinary-occurrence-v2",
        "sourceUnitCount": 2, "sampledUnitNumbers": [1, 2],
        "disposition": "eligible", "occurrences": [], "occurrenceCount": 2,
    }
    for unit_index, surface, context in (
        (0, "Straße", "Start 😀 e\u0301 Straße End"),
        (1, "Tiger", "a" * 89 + " Tiger " + "b" * 89),
    ):
        text = texts[unit_index]
        start = text.index(surface)
        occurrence = {
            "sourceUnitNumber": unit_index + 1, "sampledUnitIndex": unit_index,
            "utf16Location": len(text[:start].encode("utf-16-le")) // 2,
            "utf16Length": len(surface.encode("utf-16-le")) // 2,
            "surface": surface, "context": context,
            "contextFingerprint": hashlib.sha256(context.encode("utf-8")).hexdigest(),
        }
        occurrence["itemID"] = identity(occurrence, document)
        document["occurrences"].append(occurrence)
    frame = {
        "schemaVersion": 1, "evidenceRoute": "probabilityAudit", "artifactKind": "sourceFrame",
        "role": "development", "panel": "ordinaryOccurrence",
        "sourceManifestSHA256": "a" * 64, "documents": [document],
        "processingScope": "sampledTextAndIndex", "languageProbeScope": "sampledTextDiagnostic",
        "identityPolicy": "lowercase-lemma-coarse-pos-v1",
    }
    frame["frameSHA256"] = digest(frame)
    bundle = {
        "schemaVersion": 2, "panel": document["panel"],
        "sourceSHA256": document["sourceSHA256"],
        "sampledTextSHA256": sampled_hash, "languageCode": document["language"],
        "documentFormat": document["sourceFormat"], "dataRole": document["dataRole"],
        "candidateSelectionPolicyVersion": document["candidateSelectionPolicyVersion"],
        "sourceUnitCount": 2, "sampledUnitNumbers": [1, 2],
        "sampledTexts": texts, "containsExtractedProse": True,
    }

    def modified_frame(**mutation) -> dict:
        changed = copy.deepcopy(frame)
        item = changed["documents"][0]["occurrences"][0]
        item.update(mutation)
        item["itemID"] = identity(item, changed["documents"][0])
        changed["frameSHA256"] = digest({key: value for key, value in changed.items() if key != "frameSHA256"})
        return changed

    with tempfile.TemporaryDirectory() as raw:
        directory = Path(raw)
        path = directory / "bundle.json"
        path.write_text(json.dumps(bundle, ensure_ascii=False), encoding="utf-8")
        index = {document["documentID"]: str(path)}
        assert validate_frame_source_bundles(frame, index) == {document["documentID"]: texts}
        expect_error(lambda: validate_frame_source_bundles(frame, {}), "source bundle missing")
        expect_error(lambda: validate_frame_source_bundles(frame, {document["documentID"]: str(directory / "absent.json")}), "unreadable")
        expect_error(lambda: validate_frame_source_bundles(modified_frame(utf16Location=7), index), "UTF-16 boundary")
        expect_error(lambda: validate_frame_source_bundles(modified_frame(utf16Location=1000), index), "UTF-16 boundary")
        expect_error(lambda: validate_frame_source_bundles(modified_frame(surface="wrong"), index), "source span")
        expect_error(lambda: validate_frame_source_bundles(modified_frame(context="wrong"), index), "source context")
        expect_error(lambda: validate_frame_source_bundles(modified_frame(contextFingerprint="f" * 64), index), "context fingerprint")
        tampered_bundle = copy.deepcopy(bundle)
        tampered_bundle["sampledTexts"][0] += "!"
        path.write_text(json.dumps(tampered_bundle), encoding="utf-8")
        expect_error(lambda: validate_frame_source_bundles(frame, index), "sampled text hash")
        path.write_text("{invalid", encoding="utf-8")
        expect_error(lambda: validate_frame_source_bundles(frame, index), "unreadable")
        path.write_text(json.dumps(bundle), encoding="utf-8")
        tampered_bundle = {**bundle, "sourceUnitCount": 99}
        path.write_text(json.dumps(tampered_bundle), encoding="utf-8")
        expect_error(lambda: validate_frame_source_bundles(frame, index), "provenance differs")

        frame_path = directory / "frame.json"
        design_path = directory / "design.json"
        index_path = directory / "index.json"
        frame_path.write_text(json.dumps(frame), encoding="utf-8")
        design_path.write_text(json.dumps(make_design(frame, seed="physical", quotas={"en": 2, "de": 0})), encoding="utf-8")
        index_path.write_text(json.dumps(index), encoding="utf-8")
        result = subprocess.run([
            sys.executable, str(ROOT / "scripts/serve_representative_book_probability_audit.py"),
            "--frame", str(frame_path), "--bundle-index", str(index_path),
            "--design", str(design_path), "--state-dir", str(directory / "state"),
            "--register-reviewer", "test", "--languages", "en",
        ], capture_output=True, text=True, check=False)
        assert result.returncode != 0 and "provenance differs" in result.stderr
        assert not (directory / "state" / "reviewers.jsonl").exists()


def test_equal_work_design() -> None:
    frame = make_frame()
    diagnostic = frame["documents"][0]["occurrences"][0]["itemID"]
    design = make_design(
        frame,
        seed="unit-test",
        quotas={"en": 20, "de": 20},
        diagnostic_ids=[diagnostic],
        forecast_seconds_per_judgment=12,
        adjudication_reserve_seconds=120,
    )
    validate_design(frame, design)
    assert design["familywiseAlpha"] == 0.05
    assert math.isclose(
        design["cellAlpha"],
        design["familywiseAlpha"] / len(design["simultaneousFamily"]),
        rel_tol=0,
        abs_tol=1e-15,
    )
    assert {row["residual"] for row in design["simultaneousFamily"]} == {-1, 0, 1}
    assert len({draw["drawID"] for draw in design["draws"]}) == 40
    assert sum(Fraction(row["w"]) for row in design["population"]) == 1
    for language in ("en", "de"):
        rows = [row for row in design["population"] if row["language"] == language]
        assert sum(Fraction(row["q"]) for row in rows) == 1
        by_work = {}
        for row in rows:
            by_work.setdefault(row["workFamilyID"], Fraction())
            by_work[row["workFamilyID"]] += Fraction(row["q"])
        assert set(by_work.values()) == {Fraction(1, 2)}
    en = [row for row in design["population"] if row["language"] == "en"]
    pooled_en_by_work = {}
    for row in en:
        pooled_en_by_work.setdefault(row["workFamilyID"], Fraction())
        pooled_en_by_work[row["workFamilyID"]] += Fraction(row["w"])
    assert pooled_en_by_work["translated"] == Fraction(1, 6)
    assert pooled_en_by_work["english-only"] == Fraction(1, 3)
    roster = list(dict.fromkeys(row["itemID"] for row in design["draws"]))
    selected = select_second_review(design, roster)
    assert len(selected) == math.ceil(len(roster) / 5)

    preflight = precision_preflight(frame, design)
    assert preflight["scenario"] == "perfect-zero-residual-on-every-planned-draw"
    assert preflight["inferenceFamilyCellCount"] == len(design["simultaneousFamily"])
    assert preflight["contrasts"]["A-requested->B-requested"]["languages"]["en"][
        "perfectResidualLanguageWidth"
    ] > 0

    budget_pending = make_design(
        frame,
        seed="budget-pending",
        quotas={"en": 1, "de": 1},
        forecast_seconds_per_judgment=12,
    )
    assert budget_pending["reviewBudget"]["status"] == "calibrationRequired"
    assert _reserve_allows_optional_diagnostic(budget_pending, 0, 0) is False
    for invalid in (True, False, "12", 0, -1, float("nan"), float("inf"),
                    float("-inf"), 10**400):
        expect_error(lambda invalid=invalid: make_design(
            frame, seed="invalid-forecast", quotas={"en": 1, "de": 1},
            forecast_seconds_per_judgment=invalid,
        ), "review-time forecast must be a finite positive number")
    for invalid in (True, False, "12", -1, 0.5, float("nan"), float("inf")):
        expect_error(lambda invalid=invalid: make_design(
            frame, seed="invalid-reserve", quotas={"en": 1, "de": 1},
            adjudication_reserve_seconds=invalid,
        ), "adjudication reserve must be a nonnegative integer")
    for forecast, reserve in ((1, 0), (12.5, 120)):
        valid = make_design(frame, seed="valid-budget", quotas={"en": 1, "de": 1},
                            forecast_seconds_per_judgment=forecast,
                            adjudication_reserve_seconds=reserve)
        validate_design(frame, valid)

    for quotas in ({"en": 2, "de": 0}, {"en": 0, "de": 2}, {"en": 0, "de": 0}):
        expect_error(
            lambda quotas=quotas: make_design(frame, seed="zero-stratum", quotas=quotas),
            "positive-mass language stratum requires draws",
        )
    one_language = copy.deepcopy(frame)
    one_language["documents"] = [
        doc for doc in one_language["documents"] if doc["language"] == "en"
    ]
    one_language["frameSHA256"] = digest({
        key: value for key, value in one_language.items() if key != "frameSHA256"
    })
    one_language_design = make_design(
        one_language, seed="empty-stratum", quotas={"en": 2, "de": 0}
    )
    validate_design(one_language, one_language_design)
    assert {row["language"] for row in one_language_design["population"]} == {"en"}

    confirmatory = copy.deepcopy(frame)
    confirmatory["role"] = "confirmatory"
    confirmatory["frameSHA256"] = digest({k: v for k, v in confirmatory.items() if k != "frameSHA256"})
    expect_error(
        lambda: make_design(confirmatory, seed="x", quotas={"en": 1, "de": 1}),
        "person-time ceiling",
    )


def test_independent_probability_enumeration() -> None:
    """Enumerate a small unequal-document frame independently of the design code."""
    frame = make_frame()
    translated = copy.deepcopy(frame["documents"][0])
    translated["documentID"] = "en-trans-second-document"
    translated["sourceSHA256"] = "e" * 64
    translated["sampledTextSHA256"] = "f" * 64
    translated["occurrences"] = translated["occurrences"][:1]
    translated["occurrenceCount"] = 1
    translated["occurrences"][0]["itemID"] = identity(translated["occurrences"][0], translated)
    frame["documents"].append(translated)
    english_only = next(doc for doc in frame["documents"] if doc["documentID"] == "en-only")
    third = copy.deepcopy(english_only["occurrences"][0])
    third["utf16Location"] = 24
    third["contextFingerprint"] = digest(["en-only", 2])
    third["itemID"] = identity(third, english_only)
    english_only["occurrences"].append(third)
    english_only["occurrenceCount"] = 3
    frame["frameSHA256"] = digest({k: v for k, v in frame.items() if k != "frameSHA256"})
    validate_frame(frame)

    n = 3
    binary_lambdas = {
        contrast: {"en": 1, "de": 1}
        for contrast in ("A-requested->B-requested", "B-requested->C-automatic")
    }
    design = make_design(
        frame, seed="enumerated-unequal-documents", quotas={"en": n, "de": n},
        lambdas=binary_lambdas,
    )
    validate_design(frame, design)
    assert design == make_design(
        frame, seed="enumerated-unequal-documents", quotas={"en": n, "de": n},
        lambdas=binary_lambdas,
    )
    assert {row["residual"] for row in design["simultaneousFamily"]} == {-2, -1, 0, 1, 2}
    assert design["cellAlpha"] == design["familywiseAlpha"] / len(design["simultaneousFamily"])

    works = {doc["workFamilyID"] for doc in frame["documents"]}
    population = {row["itemID"]: row for row in design["population"]}
    by_language = {}
    for language in ("en", "de"):
        documents = [doc for doc in frame["documents"] if doc["language"] == language]
        language_works = {doc["workFamilyID"] for doc in documents}
        oracle = {}
        for doc in documents:
            language_doc_count = sum(
                other["workFamilyID"] == doc["workFamilyID"] for other in documents
            )
            pooled_doc_count = sum(
                other["workFamilyID"] == doc["workFamilyID"] for other in frame["documents"]
            )
            for item in doc["occurrences"]:
                q = Fraction(1, len(language_works) * language_doc_count * len(doc["occurrences"]))
                w = Fraction(1, len(works) * pooled_doc_count * len(doc["occurrences"]))
                oracle[item["itemID"]] = (q, w)
                row = population[item["itemID"]]
                assert Fraction(row["q"]) == q
                assert Fraction(row["w"]) == w
                assert Fraction(row["kappa"]) == w / q
        assert sum((q for q, _ in oracle.values()), Fraction()) == 1
        by_language[language] = oracle

        # Every ordered draw sequence is included, with its exact probability.
        sequences = list(itertools.product(oracle, repeat=n))
        sequence_mass = {
            sequence: math.prod(oracle[item][0] for item in sequence)
            for sequence in sequences
        }
        assert sum(sequence_mass.values(), Fraction()) == 1
        for item, (q, _) in oracle.items():
            inclusion = sum(
                (mass for sequence, mass in sequence_mass.items() if item in sequence),
                Fraction(),
            )
            assert inclusion == 1 - (1-q) ** n
            assert math.isclose(
                float(population[item]["inclusionProbability"]), float(inclusion), abs_tol=1e-12
            )
            for other, (q_other, _) in oracle.items():
                if item == other:
                    continue
                joint = sum(
                    (mass for sequence, mass in sequence_mass.items()
                     if item in sequence and other in sequence), Fraction(),
                )
                assert joint == 1 - (1-q)**n - (1-q_other)**n + (1-q-q_other)**n
            multiple = sum(
                (mass for sequence, mass in sequence_mass.items() if sequence.count(item) >= 2),
                Fraction(),
            )
            assert multiple == 1 - (1-q)**n - n*q*(1-q)**(n-1)

        # The draw-mean expectation uses q for language and kappa for pooled.
        outcomes = {
            item: (-1 if index % 3 == 0 else 0 if index % 3 == 1 else 1)
            for index, item in enumerate(oracle)
        }
        expected_language = sum(
            (q * outcomes[item] for item, (q, _) in oracle.items()), Fraction()
        )
        expected_pooled = sum(
            (w * outcomes[item] for item, (_, w) in oracle.items()), Fraction()
        )
        assert sum(
            (mass * sum(outcomes[item] for item in sequence) / n
             for sequence, mass in sequence_mass.items()), Fraction()
        ) == expected_language
        assert sum(
            (mass * sum(Fraction(population[item]["kappa"]) * outcomes[item]
                        for item in sequence) / n
             for sequence, mass in sequence_mass.items()), Fraction()
        ) == expected_pooled

        # A fabricated λ=1 reference proxy must telescope back to the
        # fixed-frame y estimate even when m is a poor or reversed proxy.
        proxy = {item: 1 if index % 2 else -1 for index, item in enumerate(oracle)}
        residual = {item: outcomes[item] - proxy[item] for item in oracle}
        draws = [draw for draw in design["draws"] if draw["language"] == language]
        rows = [population[item] for item in oracle]
        region = joint_region(rows, draws, residual, design["cellAlpha"])
        proxy_language = sum((q * proxy[item] for item, (q, _) in oracle.items()), Fraction())
        proxy_pooled = sum((w * proxy[item] for item, (_, w) in oracle.items()), Fraction())
        assert math.isclose(proxy_language + region["censusLanguageResidual"], expected_language)
        assert math.isclose(proxy_pooled + region["censusPooledResidual"], expected_pooled)

        missing = dict(residual)
        missing[draws[0]["itemID"]] = None
        region_missing = joint_region(rows, draws, missing, design["cellAlpha"])
        assert region_missing["unknownDrawSlots"] == sum(
            draw["itemID"] == draws[0]["itemID"] for draw in draws
        )
        for possible in range(-2, 3):
            completed = {**residual, draws[0]["itemID"]: possible}
            true_language = sum(
                (q * completed[item] for item, (q, _) in oracle.items()), Fraction()
            )
            true_pooled = sum(
                (w * completed[item] for item, (_, w) in oracle.items()), Fraction()
            )
            assert region_missing["languageResidualBounds"][0] - 1e-12 <= float(true_language) <= region_missing["languageResidualBounds"][1] + 1e-12
            assert region_missing["pooledResidualBounds"][0] - 1e-12 <= float(true_pooled) <= region_missing["pooledResidualBounds"][1] + 1e-12

    assert sum((w for oracle in by_language.values() for _, w in oracle.values()), Fraction()) == 1
    assert Fraction(population[frame["documents"][0]["occurrences"][0]["itemID"]]["kappa"]) != Fraction(
        population[frame["documents"][1]["occurrences"][0]["itemID"]]["kappa"]
    )


def test_unique_to_absent_analysis_evidence() -> None:
    frame = make_frame()
    design = make_design(frame, seed="analysis-evidence-test", quotas={"en": 3, "de": 3})
    absent = {"status": "absent", "key": None}
    predictions = {
        item["itemID"]: {
            **{mode: absent.copy() for mode in MODES},
            "A-requested": {"status": "unique", "key": "synthetic"},
        }
        for doc in frame["documents"] for item in doc["occurrences"]
    }

    def analysis(confidence: str, part: str = "noun") -> dict:
        return {
            "lemma": "word", "partOfSpeech": part,
            "source": "appleNaturalLanguage", "rawScore": None,
            "confidence": confidence,
        }

    evidence = [
        [analysis("unavailable", "unknown")],
        [analysis("insufficient")],
        [analysis("usable"), analysis("insufficient", "verb")],
        [analysis("strong")],
        [analysis("unavailable", "unknown"), analysis("insufficient")],
        [analysis("usable", "unknown")],
        [],
    ]
    with tempfile.TemporaryDirectory() as temporary:
        runs = []
        exports = []
        for index, doc in enumerate(frame["documents"]):
            records = []
            for ordinal, occurrence in enumerate(doc["occurrences"]):
                evidence_index = index * 2 + ordinal
                if evidence_index >= len(evidence):
                    continue
                analyses = evidence[evidence_index]
                record = {
                    field: occurrence[field] for field in (
                        "sampledUnitIndex", "utf16Location", "utf16Length", "surface"
                    )
                }
                record.update(
                    finalLexicalKey=None,
                    resolutionState=(
                        "resolvedSingle" if evidence_index == 2 else
                        "resolvedSplit" if evidence_index == 1 else "unresolved"
                    ),
                    assessmentIdentityPolicy="directEvidenceOnly",
                    contextFingerprint=hashlib.sha256(
                        f"fixture-{index}-{ordinal}".encode("utf-8")
                    ).hexdigest()[:16],
                    anchorKey=(
                        f"anchor|{doc['language']}|"
                        f"{'surface' if evidence_index in {0, 3, 5} else 'lemma'}|word"
                    ),
                    providers=sorted({row["source"] for row in analyses}),
                    analyses=analyses,
                )
                records.append(record)
            if index == 0:
                for part in ("noun", "verb"):
                    for peer_index in range(2):
                        records.append({
                            "sampledUnitIndex": 0,
                            "utf16Location": 100 + (0 if part == "noun" else 30) + 10 * peer_index,
                            "utf16Length": 4,
                            "surface": "peer",
                            "contextFingerprint": hashlib.sha256(
                                f"split-peer-{part}-{peer_index}".encode("utf-8")
                            ).hexdigest()[:16],
                            "anchorKey": "anchor|en|lemma|word",
                            "finalLexicalKey": f"en|word|{part}|",
                            "resolutionState": "resolvedSplit",
                            "assessmentIdentityPolicy": "fullInference",
                            "providers": ["appleNaturalLanguage"],
                            "analyses": [analysis("usable", part)],
                        })
            if index == 1:
                for peer_index in range(2):
                    records.append({
                        "sampledUnitIndex": 0,
                        "utf16Location": 100 + 10 * peer_index,
                        "utf16Length": 4,
                        "surface": "peer",
                        "contextFingerprint": hashlib.sha256(
                            f"assigned-peer-{peer_index}".encode("utf-8")
                        ).hexdigest()[:16],
                        "anchorKey": "anchor|de|lemma|word",
                        "finalLexicalKey": "de|word|verb|",
                        "resolutionState": "resolvedSingle",
                        "assessmentIdentityPolicy": "fullInference",
                        "providers": ["appleNaturalLanguage"],
                        "analyses": [analysis("usable", "verb")],
                    })
            export = {
                "sourceSHA256": doc["sourceSHA256"],
                "sampledTextSHA256": doc["sampledTextSHA256"],
                "records": records,
            }
            exports.append(export)
            output = Path(temporary) / f"{index}.json"
            output.write_text(json.dumps(export), encoding="utf-8")
            runs.append({
                "mode": "B-requested", "status": "validOutput",
                "documentID": doc["documentID"], "outputPath": str(output),
                "outputSHA256": hashlib.sha256(output.read_bytes()).hexdigest(),
            })

        manifest = {"runs": runs}
        result = _unique_to_absent_diagnostics(frame, design, manifest, predictions)
        snapshot = {row["outputPath"]: Path(row["outputPath"]).read_bytes() for row in runs}
        changed_path = Path(runs[0]["outputPath"])
        changed_path.write_bytes(b"invalid replacement")
        assert _unique_to_absent_diagnostics(
            frame, design, manifest, predictions, output_bytes=snapshot,
        ) == result
        expect_error(lambda: _unique_to_absent_diagnostics(
            frame, design, manifest, predictions, output_bytes={},
        ), "missing from captured snapshot")
        changed_path.write_bytes(snapshot[str(changed_path)])
        assert result["total"]["occurrenceCount"] == 8
        confidence = result["breakdowns"]["analysisConfidence"]
        assert {name: summary["occurrenceCount"] for name, summary in confidence.items()} == {
            "unavailableOnly": 1,
            "insufficientOnly": 1,
            "usableObserved": 2,
            "strongObserved": 1,
            "mixedUnavailableInsufficient": 1,
            "noAnalyses": 1,
            "noRecord": 1,
        }
        assert result["breakdowns"]["analysisConfidenceSignature"][
            "insufficient+usable"
        ]["occurrenceCount"] == 1
        assert result["breakdowns"]["usableAnalysisPOS"]["knownPOS"][
            "occurrenceCount"
        ] == 2
        assert result["breakdowns"]["usableAnalysisPOS"]["unknownPOSOnly"][
            "occurrenceCount"
        ] == 1
        assert result["breakdowns"]["statePolicyConfidence"][
            "resolvedSingle|directEvidenceOnly|usableObserved"
        ]["occurrenceCount"] == 1
        assert {name: row["occurrenceCount"] for name, row in
                result["breakdowns"]["anchorBasis"].items()} == {
            "surface": 3, "lemma": 4, "noRecord": 1,
        }
        assert result["breakdowns"]["anchorBasisStateConfidence"][
            "lemma|resolvedSingle|usableObserved"
        ]["occurrenceCount"] == 1
        lemma = result["resolvedLemmaAnchorLosses"]
        assert lemma["total"]["occurrenceCount"] == 4
        assert lemma["breakdowns"]["groupMaximumDistinctContextsForOnePart"][
            "zero"
        ]["occurrenceCount"] == 2
        assert lemma["breakdowns"]["groupMaximumDistinctContextsForOnePart"][
            "twoOrMore"
        ]["occurrenceCount"] == 2
        assert lemma["breakdowns"]["stateAndChildCompatibility"][
            "resolvedSingle|singleUsablePOSUnsupportedByChildren"
        ]["occurrenceCount"] == 1
        assert lemma["breakdowns"]["stateAndChildCompatibility"][
            "unresolved|noAssignedChild"
        ]["occurrenceCount"] == 2
        assert lemma["breakdowns"]["stateAndChildCompatibility"][
            "resolvedSplit|noUsableKnownPOS"
        ]["occurrenceCount"] == 1
        for groups in lemma["breakdowns"].values():
            assert sum(row["occurrenceCount"] for row in groups.values()) == 4
        for dimension in ("analysisConfidence", "analysisConfidenceSignature", "usableAnalysisPOS",
                          "statePolicyConfidence", "anchorBasis", "anchorBasisStateConfidence"):
            assert sum(
                row["occurrenceCount"] for row in result["breakdowns"][dimension].values()
            ) == 8
        assert result["providerAvailabilityEstablished"] is False
        assert result["causalReasonEstablished"] is False

        first = Path(runs[0]["outputPath"])
        original_analysis = exports[0]["records"][0]["analyses"][0]
        for field, bad_value, message in (
            ("analyses", None, "analyses inventory"),
            ("analyses", [{}], "analysis evidence"),
            ("analyses", [{**original_analysis, "confidence": "invalid"}], "analysis evidence"),
            ("analyses", [{**original_analysis, "partOfSpeech": "invalid"}], "analysis evidence"),
            ("analyses", [{**original_analysis, "rawScore": "invalid"}], "analysis evidence"),
            ("analyses", [{**original_analysis, "source": []}], "analysis evidence"),
            ("anchorKey", None, "lexical anchor"),
            ("anchorKey", "anchor|fr|surface|word", "lexical anchor"),
            ("anchorKey", "anchor|en|unsupported|word", "lexical anchor"),
            ("providers", ["deterministicMorphology"], "providers disagree with analyses"),
            ("providers", ["appleNaturalLanguage", "appleNaturalLanguage"],
             "providers disagree with analyses"),
        ):
            corrupted = copy.deepcopy(exports[0])
            corrupted["records"][0][field] = bad_value
            first.write_text(json.dumps(corrupted), encoding="utf-8")
            malformed_manifest = copy.deepcopy(manifest)
            malformed_manifest["runs"][0]["outputSHA256"] = hashlib.sha256(
                first.read_bytes()
            ).hexdigest()
            expect_error(
                lambda: _unique_to_absent_diagnostics(
                    frame, design, malformed_manifest, predictions
                ),
                message,
            )

        duplicated = copy.deepcopy(exports[0])
        duplicated["records"].append(copy.deepcopy(duplicated["records"][0]))
        first.write_text(json.dumps(duplicated), encoding="utf-8")
        duplicate_manifest = copy.deepcopy(manifest)
        duplicate_manifest["runs"][0]["outputSHA256"] = hashlib.sha256(
            first.read_bytes()
        ).hexdigest()
        duplicate_result = _unique_to_absent_diagnostics(
            frame, design, duplicate_manifest, predictions
        )
        assert duplicate_result["breakdowns"]["analysisConfidence"]["multipleRecords"][
            "occurrenceCount"
        ] == 1
        assert "unavailableOnly" not in duplicate_result["breakdowns"]["analysisConfidence"]


def test_resolved_lemma_anchor_group_observation() -> None:
    def record(part: str, context: str, assigned: bool = False) -> dict:
        return {
            "contextFingerprint": hashlib.sha256(context.encode("utf-8")).hexdigest()[:16],
            "analyses": [{
                "lemma": "example", "partOfSpeech": part,
                "confidence": "usable", "source": "validationFixture",
            }],
            "finalLexicalKey": "en|example|noun|" if assigned else None,
            "assessmentIdentityPolicy": "fullInference" if assigned else "directEvidenceOnly",
        }

    first = record("noun", "first", assigned=True)
    second = record("noun", "second", assigned=True)
    conflict = record("verb", "third")
    anchor = "anchor|en|lemma|example"
    observed = _lemma_anchor_group_observation([first, second, conflict], anchor)
    assert observed == {
        "eligiblePartCount": "multiple",
        "maximumDistinctContextsForOnePart": "twoOrMore",
        "hasAssignedMember": "yes",
        "assignedParts": ["noun"],
    }
    repeated = _lemma_anchor_group_observation([first, first, conflict], anchor)
    assert repeated["maximumDistinctContextsForOnePart"] == "one"
    ambiguous = copy.deepcopy(conflict)
    ambiguous["analyses"].append({
        "lemma": "example", "partOfSpeech": "noun",
        "confidence": "usable", "source": "validationFixture",
    })
    assert _lemma_anchor_group_observation([ambiguous], anchor) == {
        "eligiblePartCount": "zero",
        "maximumDistinctContextsForOnePart": "zero",
        "hasAssignedMember": "no",
        "assignedParts": [],
    }
    verb_child = {**conflict, "finalLexicalKey": "en|example|verb|",
                  "assessmentIdentityPolicy": "fullInference"}
    assert _lemma_anchor_group_observation([first, verb_child], anchor)[
        "assignedParts"
    ] == ["noun", "verb"]
    for corrupted, message in (
        ({**first, "contextFingerprint": "not-hex"}, "context fingerprint"),
        ({**first, "analyses": [{}]}, "analysis evidence"),
        ({**first, "assessmentIdentityPolicy": "directEvidenceOnly"}, "full inference"),
        ({**first, "finalLexicalKey": "de|example|noun|"}, "child identity mismatch"),
        ({**first, "finalLexicalKey": "en|different|noun|"}, "child identity mismatch"),
        ({**first, "finalLexicalKey": "en|example|unknown|"}, "child identity mismatch"),
    ):
        expect_error(lambda: _lemma_anchor_group_observation([corrupted], anchor), message)


def test_development_feasibility_diagnostics() -> None:
    unique_a = {"status": "unique", "key": "a"}
    unique_b = {"status": "unique", "key": "b"}
    absent = {"status": "absent", "key": None}
    unavailable = {"status": "unavailable", "key": None}
    assert _possible_differences(unique_a, absent) == (-1, 0)
    assert _possible_differences(absent, unique_a) == (0, 1)
    assert _possible_differences(unique_a, unique_b) == (-1, 0, 1)
    assert _possible_differences(unique_a, unique_a) == (0,)
    assert _possible_differences(absent, unavailable) is None

    frame = make_frame()
    design = make_design(frame, seed="feasibility-test", quotas={"en": 3, "de": 3})
    reference = make_reference(frame)
    population = {row["itemID"]: row for row in design["population"]}
    ids = list(population)
    predictions = {
        item_id: {mode: absent.copy() for mode in MODES}
        for item_id in ids
    }
    predictions[ids[0]]["A-requested"] = unique_a
    predictions[ids[1]]["B-requested"] = unique_a
    predictions[ids[1]]["C-automatic"] = unique_a
    predictions[ids[2]]["A-requested"] = unique_a
    predictions[ids[2]]["B-requested"] = unique_b
    predictions[ids[2]]["C-automatic"] = unique_b
    transitions = _transition_diagnostics(frame, design, reference, predictions)
    ab = transitions["A-requested->B-requested"]
    assert ab["statusTransitions"]["unique->absent"]["occurrenceCount"] == 1
    assert ab["statusTransitions"]["absent->unique"]["occurrenceCount"] == 1
    assert ab["changeKinds"]["changedLexicalKey"]["occurrenceCount"] == 1
    assert ab["byMachineReferenceAlignment"]["noReference"]["statusChange"]["occurrenceCount"] == 2
    bounds = _weighted_bounds(ids, population, predictions, "A-requested", "B-requested")
    assert bounds["goldDependentOccurrences"] == 3
    assert bounds["unavailableOccurrences"] == 0
    assert bounds["rightMinusLeftPooledBounds"][0] < 0
    assert bounds["rightMinusLeftPooledBounds"][1] > 0
    unavailable_predictions = copy.deepcopy(predictions)
    unavailable_predictions[ids[0]]["B-requested"] = unavailable
    unavailable_bounds = _weighted_bounds(
        ids, population, unavailable_predictions, "A-requested", "B-requested"
    )
    assert unavailable_bounds["rightMinusLeftPooledBounds"] is None
    assert unavailable_bounds["unavailableOccurrences"] == 1

    with tempfile.TemporaryDirectory() as temporary:
        loss_predictions = {
            item_id: {mode: absent.copy() for mode in MODES} for item_id in ids
        }
        docs = frame["documents"][:2]
        selected = [doc["occurrences"][0] for doc in docs]
        for item in selected:
            loss_predictions[item["itemID"]]["A-requested"] = unique_a
            loss_predictions[item["itemID"]]["B-requested"] = absent
        runs = []
        for index, doc in enumerate(docs):
            occurrence = selected[index]
            record = {
                field: occurrence[field] for field in (
                    "sampledUnitIndex", "utf16Location", "utf16Length", "surface"
                )
            }
            record.update(
                finalLexicalKey=None, resolutionState="unresolved",
                assessmentIdentityPolicy="directEvidenceOnly", providers=["appleNaturalLanguage"],
                anchorKey=f"anchor|{doc['language']}|surface|word",
                analyses=[{"lemma": "word", "partOfSpeech": "unknown",
                           "source": "appleNaturalLanguage", "rawScore": None,
                           "confidence": "unavailable"}],
            )
            output = Path(temporary) / f"{doc['documentID']}.json"
            export = {
                "sourceSHA256": doc["sourceSHA256"],
                "sampledTextSHA256": doc["sampledTextSHA256"],
                "records": [record] if index == 0 else [],
            }
            output.write_text(json.dumps(export), encoding="utf-8")
            runs.append({
                "mode": "B-requested", "status": "validOutput",
                "documentID": doc["documentID"], "outputPath": str(output),
                "outputSHA256": hashlib.sha256(output.read_bytes()).hexdigest(),
            })
        loss_manifest = {"runs": runs}
        loss = _unique_to_absent_diagnostics(frame, design, loss_manifest, loss_predictions)
        assert loss["total"]["occurrenceCount"] == 2
        assert loss["breakdowns"]["resolutionState"]["unresolved"]["occurrenceCount"] == 1
        assert loss["breakdowns"]["resolutionState"]["noRecord"]["occurrenceCount"] == 1
        assert loss["breakdowns"]["providerObservation"]["appleNaturalLanguage"][
            "occurrenceCount"
        ] == 1
        assert loss["breakdowns"]["analysisConfidence"]["unavailableOnly"][
            "occurrenceCount"
        ] == 1
        assert loss["breakdowns"]["analysisConfidence"]["noRecord"][
            "occurrenceCount"
        ] == 1
        assert loss["breakdowns"]["anchorBasis"]["surface"][
            "occurrenceCount"
        ] == 1
        assert len(loss["breakdowns"]["document"]) == 2
        assert loss["causalReasonEstablished"] is False
        bad_manifest = copy.deepcopy(loss_manifest)
        bad_manifest["runs"][0]["outputSHA256"] = "0" * 64
        expect_error(
            lambda: _unique_to_absent_diagnostics(frame, design, bad_manifest, loss_predictions),
            "checksum mismatch",
        )
        bad_predictions = copy.deepcopy(loss_predictions)
        bad_predictions[frame["documents"][2]["occurrences"][1]["itemID"]][
            "A-requested"
        ] = unique_a
        expect_error(
            lambda: _unique_to_absent_diagnostics(frame, design, loss_manifest, bad_predictions),
            "loss inventory does not cover eligible outputs",
        )

    next(
        item for document in reference["documents"] for item in document["items"]
        if item["itemID"] == ids[0]
    )["alignment"] = "multipleAnalyses"
    reference["referenceOutputSHA256"] = digest({
        key: value for key, value in reference.items() if key != "referenceOutputSHA256"
    })
    validate_reference_output(reference, frame)
    transitions_with_alignment = _transition_diagnostics(frame, design, reference, predictions)
    assert transitions_with_alignment["A-requested->B-requested"][
        "byMachineReferenceAlignment"
    ]["multipleAnalyses"]["statusChange"]["occurrenceCount"] == 1

    scenarios = _synthetic_precision(design, predictions)
    bc = scenarios["B-requested->C-automatic"]
    for result in bc.values():
        assert result["pooledBounds"] == [0, 0]
        assert result["pooledWidth"] == 0
        assert all(info["basis"] == "deterministicFullFrame" for info in result["languages"].values())
    assert "syntheticJointCP" in {
        language["basis"] for language in scenarios[
            "A-requested->B-requested"
        ]["mixed20PercentUnknown"]["languages"].values()
    }

    # A separately regenerated binary-proxy design retains the actual frozen
    # sample while extending the residual family. Its fabricated outcomes never
    # become a registered lambda, review record or human-gold fixture.
    proxy_reference = make_reference(frame)
    ref_item = next(
        item for document in proxy_reference["documents"] for item in document["items"]
        if item["itemID"] == ids[0]
    )
    ref_item.update(alignment="exactUnique", mappedLemma="probe", mappedPOS="noun")
    proxy_reference["referenceOutputSHA256"] = digest({
        key: value for key, value in proxy_reference.items() if key != "referenceOutputSHA256"
    })
    validate_reference_output(proxy_reference, frame)
    proxy_predictions = copy.deepcopy(predictions)
    probe_language = population[ids[0]]["language"]
    proxy_predictions[ids[0]]["A-requested"] = {
        "status": "unique", "key": lexical_key(probe_language, "probe", "noun")
    }
    unchanged_design = copy.deepcopy(design)
    hypothetical = _lambda_one_synthetic_precision(
        frame, design, proxy_reference, proxy_predictions
    )
    assert design == unchanged_design
    assert hypothetical["registeredAuditDesignSHA256"] == design["auditDesignSHA256"]
    assert hypothetical["hypotheticalAuditDesignSHA256"] != design["auditDesignSHA256"]
    assert hypothetical["hypotheticalFamilyCellCount"] > len(design["simultaneousFamily"])
    assert hypothetical["registeredDesignSeed"] == design["seed"]
    assert hypothetical["monteCarloTrialCount"] == 0
    assert hypothetical["monteCarloUncertainty"] is None
    assert hypothetical["scenarios"]["A-requested->B-requested"]["mixed"][
        "languages"
    ][probe_language]["proxyTerm"] < 0
    for scenario in hypothetical["scenarios"]["B-requested->C-automatic"].values():
        assert scenario["pooledBounds"] == [0.0, 0.0]
        assert all(lang["basis"] == "deterministicFullFrame" for lang in scenario["languages"].values())

    english_only = copy.deepcopy(frame)
    english_only["documents"] = [
        doc for doc in frame["documents"] if doc["language"] == "en"
    ]
    english_only["frameSHA256"] = digest({
        key: value for key, value in english_only.items() if key != "frameSHA256"
    })
    english_design = make_design(
        english_only, seed="single-language-feasibility", quotas={"en": 2, "de": 0}
    )
    english_predictions = {
        row["itemID"]: {mode: absent.copy() for mode in MODES}
        for row in english_design["population"]
    }
    english_scenarios = _synthetic_precision(english_design, english_predictions)
    assert english_scenarios["A-requested->B-requested"]["mixed"]["languages"]["de"] == {
        "status": "notMeasured"
    }

    with tempfile.TemporaryDirectory() as temporary:
        output = Path(temporary) / "split.json"
        event = {
            "decisionID": "unit-test-decision",
            "anchorKey": "test-anchor",
            "providers": ["fixture-provider"],
            "memberPhysicalOccurrenceIDs": ["physical-1", "physical-2"],
            "resolutionState": "resolvedSplit",
            "children": [
                {"lexicalKey": "key-1", "assignedPhysicalOccurrenceIDs": ["physical-1"]},
                {"lexicalKey": "key-2", "assignedPhysicalOccurrenceIDs": ["physical-2"]},
            ],
            "residualPhysicalOccurrenceIDs": [],
        }
        records = [
            {"physicalOccurrenceID": f"physical-{index}", "anchorKey": "test-anchor",
             "finalLexicalKey": f"key-{index}", "resolutionState": "resolvedSplit",
             "assessmentIdentityPolicy": "fullInference", "sourceUnitNumber": index,
             "sampledUnitIndex": index - 1,
             "utf16Location": 4, "utf16Length": 2}
            for index in (1, 2)
        ]

        def manifest_for(events, inventory=None):
            output.write_text(json.dumps({"sourceUnitKind": "page", "sampledUnitNumbers": [1, 2],
                "splitEvents": events, "records": (
                records if inventory is None else inventory
            )}), encoding="utf-8")
            return {"runs": [{
                "documentID": frame["documents"][0]["documentID"],
                "mode": "B-requested", "status": "validOutput",
                "outputPath": str(output),
                "outputSHA256": hashlib.sha256(output.read_bytes()).hexdigest(),
            }]}

        original_manifest = manifest_for([event])
        split = _split_event_diagnostics(frame, original_manifest)
        snapshot = {str(output): output.read_bytes()}
        output.write_bytes(b"invalid replacement")
        assert _split_event_diagnostics(frame, original_manifest, output_bytes=snapshot) == split
        expect_error(lambda: _split_event_diagnostics(
            frame, original_manifest, output_bytes={},
        ), "missing from captured snapshot")
        output.write_bytes(snapshot[str(output)])
        assert split["A-requested"]["minimumEvaluableEventsForClaim"] is None
        assert split["B-requested"]["actualEmittedEvents"] == 1
        assert split["B-requested"]["minimumAdditionalEmittedEventsForClaim"] == 249
        assert split["B-requested"]["uniquePhysicalOccurrencesInEvents"] == 2
        assert split["B-requested"]["physicalSupportReusedAcrossEvents"] == 0
        assert split["B-requested"]["eventPrecisionEvaluated"] is False
        assert split["B-requested"]["byProviderSet"] == {"fixture-provider": 1}
        assert split["B-requested"]["bySourceUnitKind"] == {"page": 1}
        assert split["B-requested"]["bySourceFormat"] == {
            frame["documents"][0]["sourceFormat"]: 1
        }
        legacy_a = manifest_for([], records + records[:1])
        legacy_a["runs"][0]["mode"] = "A-requested"
        assert _split_event_diagnostics(frame, legacy_a)["A-requested"]["actualEmittedEvents"] == 0
        forbidden_a = manifest_for([event])
        forbidden_a["runs"][0]["mode"] = "A-requested"
        expect_error(
            lambda: _split_event_diagnostics(frame, forbidden_a),
            "checkpoint A unexpectedly emitted split events",
        )
        same_event_other_mode = manifest_for([event])
        same_event_other_mode["runs"].append({
            **same_event_other_mode["runs"][0], "mode": "C-requested"
        })
        paired = _split_event_diagnostics(frame, same_event_other_mode)
        assert paired["crossModeComparisons"]["B-requested->C-requested"] == {
            "sameCompleteEventPartition": 1, "onlyInLeft": 0, "onlyInRight": 0
        }
        assert paired["crossModeComparisons"]["B-requested->C-automatic"]["onlyInLeft"] == 1
        duplicate_support = {**event, "decisionID": "distinct-decision"}
        overlapping = _split_event_diagnostics(frame, manifest_for([event, duplicate_support]))
        assert overlapping["B-requested"]["actualEmittedEvents"] == 2
        assert overlapping["B-requested"]["uniquePhysicalOccurrencesInEvents"] == 2
        assert overlapping["B-requested"]["physicalSupportReusedAcrossEvents"] == 2
        assert overlapping["B-requested"]["eventsWithOverlappingPhysicalSupport"] == 1
        first_run = manifest_for([event])["runs"][0]
        expanded_output = Path(temporary) / "expanded-split.json"
        expanded_records = [
            {**record, "sourceUnitNumber": record["sourceUnitNumber"] + 10}
            for record in records
        ]
        expanded_output.write_text(json.dumps({
            "sourceUnitKind": "page", "sampledUnitNumbers": [11, 12],
            "splitEvents": [event], "records": expanded_records,
        }), encoding="utf-8")
        expanded_run = {
            **first_run, "outputPath": str(expanded_output),
            "outputSHA256": hashlib.sha256(expanded_output.read_bytes()).hexdigest(),
        }
        disjoint = _split_event_diagnostics(frame, {"runs": [first_run, expanded_run]})
        assert disjoint["B-requested"]["actualEmittedEvents"] == 2
        assert disjoint["B-requested"]["uniquePhysicalOccurrencesInEvents"] == 4
        assert disjoint["B-requested"]["physicalSupportReusedAcrossEvents"] == 0
        paired_disjoint = _split_event_diagnostics(frame, {
            "runs": [first_run, expanded_run,
                     {**first_run, "mode": "C-requested"},
                     {**expanded_run, "mode": "C-requested"}],
        })
        assert paired_disjoint["crossModeComparisons"]["B-requested->C-requested"] == {
            "sameCompleteEventPartition": 2, "onlyInLeft": 0, "onlyInRight": 0,
        }
        overlapping_runs = _split_event_diagnostics(frame, {
            "runs": [first_run, {**first_run}],
        })
        assert overlapping_runs["B-requested"]["physicalSupportReusedAcrossEvents"] == 2
        assert overlapping_runs["B-requested"]["uniquePhysicalOccurrencesInEvents"] == 2
        expect_error(
            lambda: _split_event_diagnostics(frame, manifest_for([event], [
                {**records[0], "utf16Location": None}, records[1],
            ])),
            "lacks stable source occurrence identity",
        )
        expect_error(
            lambda: _split_event_diagnostics(frame, manifest_for([event], [
                {**records[0], "sampledUnitIndex": 1}, records[1],
            ])),
            "contradicts sampled source-unit mapping",
        )
        expect_error(
            lambda: _split_event_diagnostics(frame, manifest_for([event], [
                {**records[0], "sampledUnitIndex": None}, records[1],
            ])),
            "contradicts sampled source-unit mapping",
        )
        expect_error(
            lambda: _split_event_diagnostics(frame, manifest_for([event], records[:1])),
            "references missing physical occurrence",
        )
        expect_error(
            lambda: _split_event_diagnostics(frame, manifest_for([event], records + records[:1])),
            "duplicate physical occurrence identity",
        )
        expect_error(
            lambda: _split_event_diagnostics(frame, manifest_for([{**event, "anchorKey": "other"}])),
            "member belongs to another anchor",
        )
        expect_error(
            lambda: _split_event_diagnostics(frame, manifest_for([{
                **event, "residualPhysicalOccurrenceIDs": ["physical-2"],
            }])),
            "partition does not cover membership exactly",
        )
        expect_error(
            lambda: _split_event_diagnostics(frame, manifest_for([{
                **event, "children": [
                    event["children"][0],
                    {"lexicalKey": "wrong-key", "assignedPhysicalOccurrenceIDs": ["physical-2"]},
                ],
            }])),
            "child disagrees with occurrence assignment",
        )
        expect_error(
            lambda: _split_event_diagnostics(frame, manifest_for([event, event])),
            "duplicate or invalid split decision identity",
        )
        expect_error(
            lambda: _split_event_diagnostics(frame, manifest_for([{
                **event, "resolutionState": None,
            }])),
            "invalid resolution state",
        )
        expect_error(
            lambda: _split_event_diagnostics(frame, manifest_for([{
                **event, "providers": ["fixture-provider", "fixture-provider"],
            }])),
            "invalid provider provenance",
        )
        incorrect_hash = manifest_for([event])
        output.write_text('{"splitEvents": []}', encoding="utf-8")
        expect_error(
            lambda: _split_event_diagnostics(frame, incorrect_hash),
            "checksum mismatch",
        )

    assert math.isclose(_wilson_lower(245, 250), 0.954, abs_tol=0.001)
    preflight = _split_claim_preflight(160)
    assert preflight["status"] == "hypotheticalNoHumanLabels"
    assert preflight["evaluableSampleSizeExamples"]["250"]["minimumCorrectAmongEvaluable"] == 245
    assert preflight["evaluabilityAssumptions"]["1/1"]["additionalEmittedAboveCurrent"] == 90
    assert preflight["evaluabilityAssumptions"]["49/50"]["minimumEmittedFor250Evaluable"] == 256
    assert preflight["evaluabilityAssumptions"]["9/10"]["additionalEmittedAboveCurrent"] == 118
    assert preflight["evaluabilityAssumptions"]["9/10"]["allEvent98PercentGateFeasibleAtRate"] is False
    assert preflight["evaluabilityAssumptions"]["49/50"]["allEvent98PercentGateFeasibleAtRate"] is True
    expect_error(lambda: _wilson_lower(3, 2), "feasible successes")
    expect_error(lambda: _split_claim_preflight(-1), "negative emitted")


def test_reference_alignment_and_cache() -> None:
    text = "A😀e\u0301 Straße"
    occurrences = [
        {"itemID": "emoji", "utf16Location": 1, "utf16Length": 2, "surface": "😀"},
        {"itemID": "combining", "utf16Location": 3, "utf16Length": 2, "surface": "e\u0301"},
        {"itemID": "partial", "utf16Location": 6, "utf16Length": 3, "surface": "Str"},
        {"itemID": "none", "utf16Location": 0, "utf16Length": 1, "surface": "A"},
    ]
    tokens = [
        {"startChar": 1, "endChar": 2, "text": "😀", "words": [{"lemma": "😀", "upos": "X"}]},
        {"startChar": 2, "endChar": 4, "text": "e\u0301", "words": [{"lemma": "é", "upos": "NOUN"}]},
        {"startChar": 5, "endChar": 11, "text": "Straße", "words": [{"lemma": "Straße", "upos": "NOUN"}]},
    ]
    aligned = {row["itemID"]: row for row in align(text, occurrences, tokens)}
    assert aligned["emoji"]["alignment"] == "exactUnique"
    assert aligned["combining"]["alignment"] == "exactUnique"
    assert aligned["partial"]["alignment"] == "boundaryMismatch"
    assert aligned["none"]["alignment"] == "noReference"
    mwt = align(
        "can't",
        [{"itemID": "mwt", "utf16Location": 0, "utf16Length": 5, "surface": "can't"}],
        [{"startChar": 0, "endChar": 5, "text": "can't", "words": [
            {"lemma": "can", "upos": "AUX"}, {"lemma": "not", "upos": "PART"},
        ]}],
    )
    assert mwt[0]["alignment"] == "multipleAnalyses"

    config = {"language": "en", "package": "x", "stanzaVersion": "x"}
    with tempfile.TemporaryDirectory() as raw:
        cache = Path(raw)
        expected = [{"startChar": 0, "endChar": 1, "text": "A", "words": []}]
        assert cached_tokens(cache, text="A", language="en", config=config, producer=lambda: expected) == expected
        path = next(cache.glob("*.json"))
        payload = json.loads(path.read_text())
        assert payload["tokensSHA256"] == digest(expected)
        assert cached_tokens(cache, text="A", language="en", config=config,
                             producer=lambda: (_ for _ in ()).throw(AssertionError("cache miss"))) == expected
        corrupted = copy.deepcopy(payload)
        corrupted["tokens"][0]["text"] = "B"
        path.write_text(json.dumps(corrupted))
        expect_error(
            lambda: cached_tokens(cache, text="A", language="en", config=config, producer=lambda: []),
            "token payload differs",
        )
        payload["language"] = "de"
        path.write_text(json.dumps(payload))
        expect_error(
            lambda: cached_tokens(cache, text="A", language="en", config=config, producer=lambda: []),
            "stale or cross-language",
        )
        path.unlink()
        with patch("build_representative_book_reference.os.replace", side_effect=OSError("replacement failed")):
            try:
                cached_tokens(cache, text="A", language="en", config=config, producer=lambda: expected)
            except OSError as error:
                assert str(error) == "replacement failed"
            else:
                raise AssertionError("cache replacement must report a failed atomic write")
        assert not path.exists()
        assert not list(cache.glob("*.tmp"))
        assert cached_tokens(cache, text="A", language="en", config=config, producer=lambda: expected) == expected
        path.write_text('{"tokens":')
        expect_error(
            lambda: cached_tokens(cache, text="A", language="en", config=config, producer=lambda: []),
            "unreadable or corrupt",
        )

        model_dir = cache / "models"
        model_dir.mkdir()
        frozen = {
            "schemaVersion": 1,
            "language": "en",
            "pipeline": ["tokenize", "mwt", "pos", "lemma"],
            "pipelineVersion": REFERENCE_PIPELINE_VERSION,
            "contextPolicy": REFERENCE_CONTEXT_POLICY,
            "normalizationPolicy": REFERENCE_NORMALIZATION_POLICY,
            "alignmentPolicy": REFERENCE_ALIGNMENT_POLICY,
            "device": "cpu",
            "downloadMethod": "none",
            "resourcesSHA256": "1" * 64,
            "modelFilesSHA256": "2" * 64,
            "mappingPolicySHA256": digest(UPOS),
            "modelDirectory": str(model_dir),
            "package": "ewt",
            "stanzaVersion": "test",
            "assetProvenance": {
                "license": "documented",
                "trainingTreebanks": ["UD_English-EWT"],
                "publicGoldOverlapStatus": "notUsedForBookClaims",
            },
        }
        assert stanza_config(frozen) == frozen
        bad = copy.deepcopy(frozen)
        bad["assetProvenance"]["publicGoldOverlapStatus"] = "unknown"
        expect_error(lambda: stanza_config(bad), "overlap status")


def test_offline_reference_rejects_model_drift_before_reusing_cache() -> None:
    text = "😀 Straße"
    document = {
        "documentID": "synthetic-en", "workFamilyID": "synthetic", "language": "en",
        "dataRole": "development", "panel": "ordinaryOccurrence",
        "sourceSHA256": "1" * 64, "sourceFormat": "epub",
        "sampledTextSHA256": hashlib.sha256(text.encode("utf-8")).hexdigest(),
        "candidateSelectionPolicyVersion": "representative-book-ordinary-occurrence-v2",
        "sourceUnitCount": 1, "sampledUnitNumbers": [1],
        "disposition": "eligible", "occurrences": [], "occurrenceCount": 1,
    }
    occurrence = {
        "sourceUnitNumber": 1, "sampledUnitIndex": 0,
        "utf16Location": 3, "utf16Length": 6,
        "surface": "Straße", "context": text,
        "contextFingerprint": hashlib.sha256(text.encode("utf-8")).hexdigest(),
    }
    occurrence["itemID"] = identity(occurrence, document)
    document["occurrences"].append(occurrence)
    frame = {
        "schemaVersion": 1, "evidenceRoute": "probabilityAudit", "artifactKind": "sourceFrame",
        "role": "development", "panel": "ordinaryOccurrence",
        "sourceManifestSHA256": "a" * 64, "documents": [document],
        "processingScope": "sampledTextAndIndex", "languageProbeScope": "sampledTextDiagnostic",
        "identityPolicy": "lowercase-lemma-coarse-pos-v1",
    }
    frame["frameSHA256"] = digest(frame)

    stanza_module = ModuleType("stanza")
    pipeline_module = ModuleType("stanza.pipeline")
    core_module = ModuleType("stanza.pipeline.core")
    core_module.DownloadMethod = SimpleNamespace(NONE="none")
    inferences = []

    def fake_pipeline(**kwargs):
        assert kwargs["download_method"] == "none"
        assert kwargs["processors"] == "tokenize,mwt,pos,lemma"

        def infer(input_text):
            inferences.append(input_text)
            return SimpleNamespace(sentences=[SimpleNamespace(tokens=[SimpleNamespace(
                start_char=2, end_char=8, text="Straße",
                words=[SimpleNamespace(lemma="Straße", upos="NOUN")],
            )])])
        return infer

    stanza_module.Pipeline = fake_pipeline
    with tempfile.TemporaryDirectory() as raw:
        campaign = Path(raw).resolve() / ".development-audit-campaign"
        campaign.mkdir(mode=0o700)
        directory = campaign / "regeneration"
        directory.mkdir(mode=0o700)
        model_dir = directory / "models"
        model_dir.mkdir()
        model = model_dir / "tokenize.pt"
        model.write_bytes(b"synthetic model")
        resources = model_dir / "resources.json"
        resources.write_bytes(b"synthetic resources")
        config = {
            "schemaVersion": 1, "language": "en",
            "pipeline": ["tokenize", "mwt", "pos", "lemma"],
            "pipelineVersion": REFERENCE_PIPELINE_VERSION,
            "contextPolicy": REFERENCE_CONTEXT_POLICY,
            "normalizationPolicy": REFERENCE_NORMALIZATION_POLICY,
            "alignmentPolicy": REFERENCE_ALIGNMENT_POLICY,
            "device": "cpu", "downloadMethod": "none",
            "resourcesSHA256": hashlib.sha256(resources.read_bytes()).hexdigest(),
            "modelFilesSHA256": digest({"tokenize.pt": hashlib.sha256(model.read_bytes()).hexdigest()}),
            "mappingPolicySHA256": digest(UPOS),
            "modelDirectory": str(model_dir), "package": "synthetic",
            "stanzaVersion": "synthetic-stanza",
            "assetProvenance": {
                "license": "synthetic", "trainingTreebanks": ["synthetic"],
                "publicGoldOverlapStatus": "notUsedForBookClaims",
            },
        }
        bundle = {
            "schemaVersion": 2, "panel": "ordinaryOccurrence",
            "sourceSHA256": document["sourceSHA256"],
            "sampledTextSHA256": document["sampledTextSHA256"],
            "languageCode": "en", "documentFormat": "epub", "dataRole": "development",
            "candidateSelectionPolicyVersion": document["candidateSelectionPolicyVersion"],
            "sourceUnitCount": 1, "sampledUnitNumbers": [1],
            "sampledTexts": [text], "containsExtractedProse": True,
        }
        bundle_path = directory / "bundle.json"
        bundle_path.write_text(json.dumps(bundle, ensure_ascii=False))
        index = {document["documentID"]: str(bundle_path)}
        cache = directory / "cache"

        with patch.dict(sys.modules, {
            "stanza": stanza_module,
            "stanza.pipeline": pipeline_module,
            "stanza.pipeline.core": core_module,
        }), patch("build_representative_book_reference.importlib.metadata.version", return_value="synthetic-stanza"):
            result = run_reference(frame, index, {"en": config}, cache)
            validate_reference_output(result, frame)
            assert result["documents"][0]["items"][0]["alignment"] == "exactUnique"
            assert inferences == [text]
            assert run_reference(frame, index, {"en": config}, cache) == result
            assert inferences == [text]  # Cached tokens are reused under the same assets.

            model.write_bytes(b"changed model")
            expect_error(lambda: run_reference(frame, index, {"en": config}, cache),
                         "Stanza model content differs")
            model.write_bytes(b"synthetic model")
            resources.write_bytes(b"changed resources")
            expect_error(lambda: run_reference(frame, index, {"en": config}, cache),
                         "Stanza resources changed")
            resources.write_bytes(b"synthetic resources")
            resources.unlink()
            expect_error(lambda: run_reference(frame, index, {"en": config}, cache),
                         "Stanza resources changed")
            resources.write_bytes(b"synthetic resources")
            with patch("build_representative_book_reference.importlib.metadata.version", return_value="drift"):
                expect_error(lambda: run_reference(frame, index, {"en": config}, cache),
                             "installed Stanza version differs")
            assert inferences == [text]  # All failures precede cache reuse or inference.

            # Exercise the actual bound producers with synthetic source and model
            # inputs. The historical reservation is a fixture, never live authority.
            directory.chmod(0o700)
            config_path = directory / "reference-configurations.json"
            config_path.write_text(json.dumps({"en": config}))
            design = make_design(frame, seed="producer-test", quotas={"en": 1, "de": 0},
                                 forecast_seconds_per_judgment=5, adjudication_reserve_seconds=10)
            design_path = directory / "audit-design.json"
            design_path.write_text(json.dumps(design))
            certificate_path = directory / "pre-output-certificate.json"
            (directory / "source-frame.json").write_text(json.dumps(frame))
            (directory / "bundle-index.json").write_text(json.dumps(index))
            reference_path = directory / "machine-reference.json"
            manifest_path = directory / "scheduled-run-manifest.json"
            export_dir = directory / "checkpoint-exports"
            historical_inputs = reservation_v19.v2.historical_source_lock(reservation_v19.SOURCE_REVISION)
            actions = ["machineReference", "checkpointExports", "humanProbabilityReview", "analysis"]
            def freeze(action_list=actions, bundle_index=index):
                return build_probability_audit_preoutput_certificate(
                    repo_root=ROOT, frame=frame, design=design,
                    reference_configuration_path=config_path,
                    rules_path=ROOT / checkpoint_exports.CONFIRMATORY_ANALYSIS_RULES,
                    reservation_inventory_path=ROOT / checkpoint_exports.CONFIRMATORY_RESERVATION_INVENTORY,
                    purpose="developmentLimitedAudit", actions=action_list,
                    bind_development_producers=True, development_bundle_index=bundle_index,
                )

            with patch.object(reservation_v19.v2, "current_source_lock", return_value=historical_inputs):
                expect_error(lambda: freeze(actions[:-1]), "all four audit actions")
                expect_error(lambda: freeze(bundle_index={}), "eligible frame documents")
                certificate = freeze()
                certificate_path.write_text(json.dumps(certificate))
                captured, binding_hash = read_development_source_bundles(frame, index)
                binding = development_producer_binding(certificate, binding_hash)
                expect_error(lambda: write_bound_development_reference(
                    frame, index, config_path, certificate_path, reference_path, ROOT),
                    "select the development regeneration")
                with patch.object(checkpoint_exports, "compile_exporter") as compile:
                    expect_error(lambda: checkpoint_exports.export_probability_audit_schedule(
                        ROOT, frame, index, export_dir, manifest_path, certificate_path),
                        "select the development regeneration")
                    compile.assert_not_called()
                assert not (directory / ".machine-reference-attempt.json").exists() and not export_dir.exists()

                def select_synthetic_run():
                    # This fixture tests producer enforcement, independently of
                    # the signed campaign transition exercised by the server tests.
                    status = directory.stat()
                    record = {
                        "schemaVersion": 1, "artifactKind": "developmentRegenerationSelection",
                        "role": "development", "operatorID": "synthetic-operator",
                        "campaignSHA256": "a" * 64, "authorizationVerificationSHA256": "b" * 64,
                        "calibrationEvidenceSHA256": "c" * 64,
                        "frozenAuditDesignSHA256": design["auditDesignSHA256"],
                        "packageRoot": str(directory.resolve()), "packageDevice": status.st_dev,
                        "packageInode": status.st_ino, "producerBinding": binding,
                        "inputFileSHA256": {name: hashlib.sha256((directory / name).read_bytes()).hexdigest()
                                            for name in DEVELOPMENT_REGENERATION_INPUTS},
                    }
                    record["selectionSHA256"] = digest(record)
                    selection = campaign / "regeneration-selection.json"
                    selection.write_text(json.dumps(record))
                    selection.chmod(0o600)
                select_synthetic_run()
                # Only the standard system temp aliases may represent this root.
                for alias in (Path("/var"), Path("/tmp")):
                    canonical = Path("/private") / alias.name
                    if alias.resolve() == canonical and directory.is_relative_to(canonical):
                        alias_root = alias / directory.relative_to(canonical)
                        assert development_package_path(alias_root, certificate_path) == alias_root / certificate_path.name
                        assert development_package_path(directory, alias_root / certificate_path.name) == certificate_path
                arbitrary_alias = campaign.parent / "alias"
                arbitrary_alias.symlink_to(campaign, target_is_directory=True)
                expect_error(lambda: development_package_path(
                    arbitrary_alias / "regeneration", certificate_path,
                ), "private development package")
                expect_error(lambda: development_package_path(
                    directory, directory / ".." / "regeneration" / certificate_path.name,
                ), "parent traversal")
                expect_error(lambda: development_package_path(
                    directory / ".." / "regeneration", certificate_path,
                ), "parent traversal")
                confirmatory = campaign / "confirmatory"
                confirmatory.mkdir(mode=0o700)
                expect_error(lambda: development_package_path(
                    confirmatory, confirmatory / "input.json",
                ), "private development package")
                hard_link = directory / "reference-configurations-copy.json"
                os.link(config_path, hard_link)
                expect_error(lambda: validate_development_regeneration_selection(
                    directory, frame, index, certificate, binding,
                ), "independent regular input")
                hard_link.unlink()
                saved_directory = campaign / "prior-regeneration"
                directory.rename(saved_directory)
                directory.mkdir(mode=0o700)
                try:
                    expect_error(lambda: validate_development_regeneration_selection(
                        directory, frame, index, certificate, binding,
                    ), "selected package or producer identity")
                finally:
                    directory.rmdir()
                    saved_directory.rename(directory)
                bundle_index_path = directory / "bundle-index.json"
                index_bytes = bundle_index_path.read_bytes()
                bundle_index_path.write_bytes(index_bytes + b" ")
                expect_error(lambda: write_bound_development_reference(
                    frame, index, config_path, certificate_path, reference_path, ROOT),
                    "inputs differ from the pre-output selection")
                bundle_index_path.write_bytes(index_bytes)
                original = bundle_path.read_bytes()
                bundle_path.write_bytes(original + b" ")
                expect_error(lambda: write_bound_development_reference(
                    frame, index, config_path, certificate_path, reference_path, ROOT),
                    "source bundle bytes differ")
                assert not (directory / ".machine-reference-attempt.json").exists()
                with patch.object(checkpoint_exports, "compile_exporter") as compile:
                    expect_error(lambda: checkpoint_exports.export_probability_audit_schedule(
                        ROOT, frame, index, export_dir, manifest_path, certificate_path),
                        "source bundle bytes differ")
                    compile.assert_not_called()
                bundle_path.write_bytes(original)
                assert captured[document["documentID"]] == original

                config_original = config_path.read_bytes()
                config_path.write_bytes(config_original + b" ")
                expect_error(lambda: write_bound_development_reference(
                    frame, index, config_path, certificate_path, reference_path, ROOT),
                    "reference configuration differs")
                config_path.write_bytes(config_original)
                design_original = design_path.read_bytes()
                design_path.write_text(json.dumps(make_design(
                    frame, seed="other", quotas={"en": 1, "de": 0},
                    forecast_seconds_per_judgment=5, adjudication_reserve_seconds=10)))
                expect_error(lambda: write_bound_development_reference(
                    frame, index, config_path, certificate_path, reference_path, ROOT),
                    "exact frozen audit design")
                design_path.write_bytes(design_original)
                alias = directory / "linked-bundle.json"
                alias.symlink_to(bundle_path)
                expect_error(lambda: write_bound_development_reference(
                    frame, {document["documentID"]: str(alias)}, config_path,
                    certificate_path, reference_path, ROOT), "symlink")
                expect_error(lambda: write_bound_development_reference(
                    frame, index, config_path, certificate_path,
                    directory / "wrong-reference.json", ROOT), "canonical")
                # A failed attempt retains its marker, even if no output exists.
                from build_representative_book_reference import run_reference as actual_reference
                def inference_with_resource_drift(*args, **kwargs):
                    result = actual_reference(*args, **kwargs)
                    resources.write_bytes(b"changed after inference")
                    return result
                with patch("build_representative_book_reference.run_reference",
                           side_effect=inference_with_resource_drift):
                    expect_error(lambda: write_bound_development_reference(
                        frame, index, config_path, certificate_path, reference_path, ROOT),
                        "Stanza resources changed")
                assert not reference_path.exists()
                resources.write_bytes(b"synthetic resources")
                attempt = directory / ".machine-reference-attempt.json"
                assert json.loads(attempt.read_bytes()) == binding
                try:
                    write_bound_development_reference(
                        frame, index, config_path, certificate_path, reference_path, ROOT)
                except FileExistsError:
                    pass
                else:
                    raise AssertionError("interrupted producer attempt was retried")
                # The synthetic fixture now starts a different producer run.
                attempt.rename(directory / "failed-attempt.json")
                certificate = freeze()
                certificate_path.write_text(json.dumps(certificate))
                binding = development_producer_binding(certificate, binding_hash)
                expect_error(lambda: write_bound_development_reference(
                    frame, index, config_path, certificate_path, reference_path, ROOT),
                    "differs from the selected package or producer identity")
                select_synthetic_run()
                reference = write_bound_development_reference(
                    frame, {document["documentID"]: "bundle.json"}, config_path,
                    certificate_path, reference_path, ROOT)
                assert inferences == [text, text, text]
                assert reference["developmentProducerBinding"] == binding
                reference_bytes = reference_path.read_bytes()
                expect_error(lambda: write_bound_development_reference(
                    frame, index, config_path, certificate_path, reference_path, ROOT),
                    "new machine reference destination")
                assert reference_path.read_bytes() == reference_bytes

                # During compilation, replace the indexed source. Export must
                # still consume the captured bytes even after the path changes.
                def compile_synthetic(*args):
                    bundle_path.write_text("temporarily replaced")
                    return Path("/synthetic/exporter")
                def run_synthetic(command, **kwargs):
                    assert json.loads(Path(command[1]).read_bytes())["sampledTexts"] == [text]
                    bundle_path.write_bytes(original)
                    Path(command[2]).write_text(json.dumps({"records": []}))
                with patch.object(checkpoint_exports, "compile_exporter", side_effect=compile_synthetic), \
                        patch.object(checkpoint_exports, "run", side_effect=run_synthetic), \
                        patch.object(checkpoint_exports, "validate_export"):
                    manifest = checkpoint_exports.export_probability_audit_schedule(
                        ROOT, frame, index, export_dir, manifest_path, certificate_path)
                assert all(row["status"] == "validOutput" for row in manifest["runs"])
                assert manifest["developmentProducerBinding"] == binding
                validate_development_producer_outputs(certificate, manifest, reference,
                                                      source_bundle_binding=binding_hash)
                expect_error(lambda: validate_development_producer_outputs(freeze(), manifest, reference),
                             "do not share")
                expect_error(lambda: validate_development_producer_outputs(certificate, {}, reference),
                             "lacks development producer binding")
                expect_error(lambda: validate_development_producer_outputs(certificate, manifest, {}),
                             "do not share")
                incomplete = dict(certificate)
                del incomplete["developmentProducerRunID"]
                incomplete.pop("certificateSHA256")
                incomplete["certificateSHA256"] = digest(incomplete)
                expect_error(lambda: validate_certificate(incomplete, phase="preOutput"),
                             "developmentProducerRunID")
                manifest_bytes = manifest_path.read_bytes()
                expect_error(lambda: checkpoint_exports.export_probability_audit_schedule(
                    ROOT, frame, index, export_dir, manifest_path, certificate_path),
                    "new scheduled manifest destination")
                assert manifest_path.read_bytes() == manifest_bytes



def test_exact_binomial_bounds() -> None:
    lower, upper = cp_bounds(0, 10, .05)
    assert lower == 0
    assert abs(upper - (1 - (.05 / 2) ** (1 / 10))) < 1e-12
    lower, upper = cp_bounds(10, 10, .05)
    assert upper == 1
    assert abs(lower - (.05 / 2) ** (1 / 10)) < 1e-12
    for probability in (.05, .2, .5, .8, .95):
        coverage = 0.0
        n = 6
        for k in range(n + 1):
            lo, hi = cp_bounds(k, n, .05)
            if lo <= probability <= hi:
                mass = math.comb(n, k) * probability ** k * (1 - probability) ** (n - k)
                coverage += mass
        assert coverage >= .95 - 1e-12


def test_weighted_region_and_deterministic_outcomes() -> None:
    population = [
        {"itemID": "a", "q": "1/2", "w": "1/4", "kappa": "1/2"},
        {"itemID": "b", "q": "1/2", "w": "3/4", "kappa": "3/2"},
    ]
    draws = [{"itemID": "a"}, {"itemID": "b"}]
    region = joint_region(population, draws, {"a": -1, "b": 1}, .01)
    assert region["censusLanguageResidual"] == 0.0
    assert region["censusPooledResidual"] == 0.5
    assert region["realizedDrawResidualVariance"] == {
        "status": "measured", "knownDrawSlots": 2,
        "languageSampleVariance": 2, "pooledContributionSampleVariance": 2,
    }
    repeated = joint_region(population, draws + [draws[0]], {"a": -1, "b": 1}, .01)
    assert math.isclose(repeated["realizedDrawResidualVariance"]["languageSampleVariance"], 4 / 3)
    same = {"status": "unique", "key": "en|x|noun|"}
    assert _deterministic_difference(same, same) == 0
    assert _deterministic_difference({"status": "absent", "key": None}, {"status": "conflict", "key": None}) == 0
    assert _deterministic_difference(same, {"status": "absent", "key": None}) is None
    assert _deterministic_difference({"status": "unavailable", "key": None}, {"status": "absent", "key": None}) is None
    assert _deterministic_difference({"status": "unavailable", "key": None}, {"status": "unavailable", "key": None}) is None

    unknown_region = joint_region(
        population,
        draws,
        {"a": None, "b": None},
        .05 / 6,
        (-1, 0, 1),
    )
    assert unknown_region["unknownDrawSlots"] == 2
    assert unknown_region["realizedDrawResidualVariance"] == {
        "status": "notMeasured", "knownDrawSlots": 0,
        "languageSampleVariance": None, "pooledContributionSampleVariance": None,
    }
    assert unknown_region["languageResidualPointSet"] == (-1.0, 1.0)

    truth = {"a": -1, "b": 1}
    target_language = 0.0
    target_pooled = 0.5
    coverage_probability = 0.0
    n = 4
    for sequence in itertools.product(("a", "b"), repeat=n):
        sequence_draws = [{"itemID": item} for item in sequence]
        observed_ids = set(sequence)
        observed = {item: (truth[item] if item in observed_ids else None) for item in truth}
        region = joint_region(population, sequence_draws, observed, .05 / 6, (-1, 0, 1))
        language_ok = region["languageResidualBounds"][0] <= target_language <= region["languageResidualBounds"][1]
        pooled_ok = region["pooledResidualBounds"][0] <= target_pooled <= region["pooledResidualBounds"][1]
        if language_ok and pooled_ok:
            coverage_probability += (0.5 ** n)
    assert coverage_probability >= .95

    lambda_one_design = make_design(
        make_frame(),
        seed="lambda-one",
        quotas={"en": 1, "de": 1},
        lambdas={
            "A-requested->B-requested": {"en": 1, "de": 1},
            "B-requested->C-automatic": {"en": 1, "de": 1},
        },
    )
    assert {row["residual"] for row in lambda_one_design["simultaneousFamily"]} == {-2, -1, 0, 1, 2}


def test_seeded_synthetic_precision_simulation() -> None:
    frame = make_frame()
    design = make_design(frame, seed="monte-carlo-fixture", quotas={"en": 5, "de": 5})
    for scenario in SCENARIOS:
        for row in design["population"]:
            a_to_b, proxy_ab, unknown_ab = _synthetic_outcome(
                "test-mc-v1", "A-requested->B-requested", row["itemID"], scenario
            )
            b_to_c, proxy_bc, unknown_bc = _synthetic_outcome(
                "test-mc-v1", "B-requested->C-automatic", row["itemID"], scenario
            )
            assert -1 <= a_to_b + b_to_c <= 1
            assert unknown_ab == unknown_bc
            if scenario == "effectiveProxy":
                assert (proxy_ab, proxy_bc) == (a_to_b, b_to_c)
            if scenario == "ineffectiveProxy":
                assert (proxy_ab, proxy_bc) == (-a_to_b, -b_to_c)
    english = [row for row in design["population"] if row["language"] == "en"]
    draws = [{"itemID": english[0]["itemID"]}] * 2 + [{"itemID": english[-1]["itemID"]}]
    observed = {english[0]["itemID"]: 1, english[-1]["itemID"]: None}
    for residuals in ((-1, 0, 1), (-2, -1, 0, 1, 2)):
        complete = joint_region(english, draws, observed, .05 / 40, residuals)
        compressed = joint_region(_compressed_population(english, draws), draws, observed, .05 / 40, residuals)
        for key in ("languageResidualBounds", "pooledResidualBounds", "languageResidualPointSet", "pooledResidualPointSet"):
            assert all(abs(a - b) < 1e-12 for a, b in zip(complete[key], compressed[key]))
        assert complete["unknownDrawSlots"] == compressed["unknownDrawSlots"] == 1

    baseline = json.dumps(design, sort_keys=True)
    report = simulate(frame, design, seed="test-mc-v1", trials=4)
    assert report == simulate(frame, design, seed="test-mc-v1", trials=4)
    assert json.dumps(design, sort_keys=True) == baseline
    assert report["registeredDesignSHA256"] == design["auditDesignSHA256"]
    assert report["hypotheticalDesignSHA256"] != report["registeredDesignSHA256"]
    assert report["quotas"] == {"en": 5, "de": 5}
    assert len(report["scenarios"]) == 6
    assert not any(row["itemID"] in json.dumps(report) for row in design["population"])
    for scenario, variants in report["scenarios"].items():
        assert variants["lambdaZero"]["simultaneousCells"] < variants["hypotheticalLambdaOne"]["simultaneousCells"]
        for variant in variants.values():
            joint = variant["jointCoverage"]
            assert 0 <= joint["trialsCovered"] <= 4
            assert joint["exactBinomial95"][0] <= joint["empiricalCoverage"] <= joint["exactBinomial95"][1]
            for contrast in design["inferenceFamily"]:
                for target in ("pooled", "en", "de"):
                    estimate = variant["contrasts"][contrast][target]
                    assert 0 <= estimate["meanWidth"] <= 2
                    assert 0 <= estimate["coverageTrials"] <= 4
                    assert estimate["meanWidthMonteCarloSE"] >= 0
        if scenario == "allUnknown":
            assert variants["lambdaZero"]["meanUnknownDrawSlotsPerTrial"] == 10
            assert variants["hypotheticalLambdaOne"]["meanUnknownDrawSlotsPerTrial"] == 10
        if scenario == "noErrors":
            assert variants["lambdaZero"]["meanUnknownDrawSlotsPerTrial"] == 0
    expect_error(lambda: simulate(frame, design, seed="", trials=4), "nonempty seed")
    expect_error(lambda: simulate(frame, design, seed="seed", trials=0), "1–10000 trials")


def test_scheduled_output_integrity() -> None:
    frame = make_frame()
    with tempfile.TemporaryDirectory() as raw:
        directory = Path(raw)
        runs = []
        for doc in frame["documents"]:
            for mode in MODES:
                path = directory / f"{doc['documentID']}-{mode}.json"
                path.write_text(json.dumps({
                    "sourceSHA256": doc["sourceSHA256"],
                    "sampledTextSHA256": doc["sampledTextSHA256"],
                    "records": [],
                }))
                runs.append({
                    "documentID": doc["documentID"],
                    "mode": mode,
                    "status": "validOutput",
                    "sourceSHA256": doc["sourceSHA256"],
                    "outputSHA256": hashlib.sha256(path.read_bytes()).hexdigest(),
                    "outputPath": str(path),
                })

        manifest = {
            "schemaVersion": 1,
            "evidenceRoute": "probabilityAudit",
            "artifactKind": "scheduledRunManifest",
            "frameSHA256": frame["frameSHA256"],
            "role": frame["role"],
            "runs": runs,
        }

        def seal(value: dict) -> dict:
            value["scheduledRunManifestSHA256"] = digest({
                key: content for key, content in value.items()
                if key != "scheduledRunManifestSHA256"
            })
            return value

        seal(manifest)
        predictions = _load_predictions(frame, manifest)
        assert len(predictions) == 8
        assert all(
            set(by_mode) == set(MODES)
            and all(prediction["status"] == "absent" for prediction in by_mode.values())
            for by_mode in predictions.values()
        )

        for mutation, message in (
            (lambda m: m["runs"].pop(), "every scheduled document/mode"),
            (lambda m: m["runs"].clear(), "every scheduled document/mode"),
            (lambda m: m["runs"].append(copy.deepcopy(m["runs"][0])),
             "every scheduled document/mode"),
            (lambda m: m.update(role="confirmatory"), "role differs"),
        ):
            changed = copy.deepcopy(manifest)
            mutation(changed)
            expect_error(lambda changed=changed: _load_predictions(frame, seal(changed)), message)

        direct = {
            doc["documentID"]: {
                row["mode"]: {"path": row["outputPath"], "sha256": row["outputSHA256"]}
                for row in runs if row["documentID"] == doc["documentID"]
            }
            for doc in frame["documents"]
        }
        assert len(_load_predictions(frame, direct)) == 8
        missing_mode = copy.deepcopy(direct)
        del missing_mode[frame["documents"][0]["documentID"]]["C-automatic"]
        expect_error(lambda: _load_predictions(frame, missing_mode), "all scheduled checkpoint modes")
        missing_doc = copy.deepcopy(direct)
        del missing_doc[frame["documents"][0]["documentID"]]
        expect_error(lambda: _load_predictions(frame, missing_doc), "eligible frame documents")

        undetermined = copy.deepcopy(manifest)
        undetermined["runs"][0]["status"] = "undetermined"
        undetermined["runs"][0]["reason"] = "unable to resolve checkpoint"
        unknown_predictions = _load_predictions(frame, seal(undetermined))
        first_item_id = frame["documents"][0]["occurrences"][0]["itemID"]
        assert unknown_predictions[first_item_id][MODES[0]]["status"] == "unavailable"
        assert unknown_predictions[first_item_id][MODES[1]]["status"] == "absent"

        model_failure = copy.deepcopy(manifest)
        model_failure["runs"][0]["status"] = "modelFailure"
        model_failure["runs"][0]["reason"] = "checkpoint model failed"
        assert _load_predictions(frame, seal(model_failure))[first_item_id][MODES[0]]["status"] == "unavailable"

        corrupt_path = Path(runs[0]["outputPath"])
        corrupt_path.write_text(json.dumps({
            "sourceSHA256": frame["documents"][0]["sourceSHA256"],
            "sampledTextSHA256": frame["documents"][0]["sampledTextSHA256"],
            "records": ["bad row"],
        }))
        malformed = copy.deepcopy(manifest)
        malformed["runs"][0]["outputSHA256"] = hashlib.sha256(corrupt_path.read_bytes()).hexdigest()
        expect_error(
            lambda: _load_predictions(frame, seal(malformed)),
            "malformed occurrence",
        )


def test_synthetic_binary_proxy_end_to_end() -> None:
    """Exercise validated export/review inputs through the frozen λ=0 and λ=1 analyzer."""
    frame = make_frame()
    diagnostic_ids = [
        next(doc["occurrences"][0]["itemID"] for doc in frame["documents"] if doc["language"] == lang)
        for lang in ("en", "de")
    ]
    reference = make_reference(frame)
    for doc in reference["documents"]:
        for ordinal, item in enumerate(doc["items"]):
            if doc["documentID"] in {"en-trans", "de-trans"}:
                item.update(alignment="exactUnique", mappedLemma="alpha", mappedPOS="noun")
    reference["referenceOutputSHA256"] = digest({
        field: value for field, value in reference.items() if field != "referenceOutputSHA256"
    })
    validate_reference_output(reference, frame)

    with tempfile.TemporaryDirectory() as raw:
        directory = Path(raw)
        exports = {}
        for doc in frame["documents"]:
            exports[doc["documentID"]] = {}
            for mode in MODES:
                records = []
                for ordinal, occurrence in enumerate(doc["occurrences"]):
                    lemma = (
                        "alpha" if mode == "A-requested" or
                        (mode == "C-automatic" and ordinal == 1) else "beta"
                    )
                    records.append({
                        "sampledUnitIndex": occurrence["sampledUnitIndex"],
                        "utf16Location": occurrence["utf16Location"],
                        "utf16Length": occurrence["utf16Length"],
                        "surface": occurrence["surface"],
                        "finalLexicalKey": lexical_key(doc["language"], lemma, "noun"),
                    })
                path = directory / f"{doc['documentID']}-{mode}.json"
                path.write_text(json.dumps({
                    "sourceSHA256": doc["sourceSHA256"],
                    "sampledTextSHA256": doc["sampledTextSHA256"],
                    "records": records,
                }), encoding="utf-8")
                exports[doc["documentID"]][mode] = {
                    "path": str(path), "sha256": file_sha256(path),
                }

        review_logs = {}

        def synthetic_review_log(design: dict, unknown_id: str | None) -> dict:
            cache_key = (design["auditDesignSHA256"], unknown_id)
            if cache_key in review_logs:
                return review_logs[cache_key]
            state = directory / f"state-{design['auditDesignSHA256']}-{unknown_id or 'complete'}"
            for reviewer in ("first", "second"):
                register_reviewer(state, reviewer, ["en", "de"], True)
                record_timer_event(state, design, reviewer, "start")
                for language, calibration_id in zip(("en", "de"), diagnostic_ids):
                    item, _ = next_item(
                        frame, design, state, reviewer, queue="diagnostic", review_pass="first"
                    )
                    assert item is not None and item["itemID"] == calibration_id
                    append_jsonl(state / "submissions.jsonl", validate_submission(
                        frame, design, state, {
                            "reviewerID": reviewer, "queue": "diagnostic", "pass": "first",
                            "itemID": calibration_id, "action": "approve", "lemma": "calibration",
                            "pos": "noun", "reason": "",
                        }
                    ))
                    record_reviewer_qualification(
                        frame, design, state, reviewer_id=reviewer, language=language,
                        calibration_item_ids=[calibration_id],
                        calibration_result="passedKnownReferenceCalibration",
                        calibration_reference_sha256=digest(["synthetic-calibration", language]),
                        limitations=[],
                    )

            for review_pass, reviewer in (("first", "first"), ("second", "second")):
                if review_pass == "second":
                    seal_first_pass(design, state)
                while True:
                    item, _ = next_item(
                        frame, design, state, reviewer,
                        queue="probability", review_pass=review_pass,
                    )
                    if item is None:
                        break
                    unknown = item["itemID"] == unknown_id
                    append_jsonl(state / "submissions.jsonl", validate_submission(
                        frame, design, state, {
                            "reviewerID": reviewer, "queue": "probability", "pass": review_pass,
                            "itemID": item["itemID"],
                            "action": "cannotJudge" if unknown else "approve",
                            "lemma": "" if unknown else "beta",
                            "pos": "" if unknown else "noun",
                            "reason": "synthetic uncertainty" if unknown else "",
                        }
                    ))
            log = export_human_label_log(frame, design, state, state / "human.json")
            assert log["reliability"]["status"] == "measured"
            review_logs[cache_key] = log
            return log

        def analyze_with_lambda(lam: int, unknown_id: str | None = None) -> tuple[dict, dict]:
            lambdas = {
                contrast: {"en": lam, "de": lam}
                for contrast in ("A-requested->B-requested", "B-requested->C-automatic")
            }
            design = make_design(
                frame, seed="synthetic-lambda-integration",
                quotas={"en": 20, "de": 20}, diagnostic_ids=diagnostic_ids,
                forecast_seconds_per_judgment=5, adjudication_reserve_seconds=10,
                lambdas=lambdas,
            )
            assert len(design["reviewOrder"]) == sum(len(doc["occurrences"]) for doc in frame["documents"])
            report = evaluate(frame, design, exports, reference, synthetic_review_log(design, unknown_id), lambdas)
            assert report["releaseDecision"] == "inconclusive"
            assert report["requiredLegacyReleaseGates"] == "notMeasured"
            assert report["sourceDispositions"] == {"eligible": 4}
            return design, report

        zero_design, zero = analyze_with_lambda(0)
        one_design, one = analyze_with_lambda(1)
        assert zero_design["draws"] == one_design["draws"]
        assert len(zero_design["simultaneousFamily"]) < len(one_design["simultaneousFamily"])
        for report in (zero, one):
            for language in ("en", "de"):
                ab = report["contrasts"]["A-requested->B-requested"]["languages"][language]
                bc = report["contrasts"]["B-requested->C-automatic"]["languages"][language]
                assert ab["status"] == bc["status"] == "measured"
                assert math.isclose(ab["languagePoint"], 1.0, abs_tol=1e-12)
                assert math.isclose(bc["languagePoint"], -0.5, abs_tol=1e-12)
                assert math.isclose(ab["unsafeBurdenDeltaPoint"], -1.0, abs_tol=1e-12)
            assert math.isclose(report["contrasts"]["A-requested->B-requested"]["pooled"]["point"], 1.0, abs_tol=1e-12)
            assert math.isclose(report["contrasts"]["B-requested->C-automatic"]["pooled"]["point"], -0.5, abs_tol=1e-12)
            assert math.isclose(report["contrasts"]["A-requested->C-automatic"]["pooled"]["point"], 0.5, abs_tol=1e-12)

        ab_en = one["contrasts"]["A-requested->B-requested"]["languages"]["en"]
        assert ab_en["languageProxyTerm"] < 0
        assert ab_en["censusLanguageResidual"] > 0
        assert math.isclose(ab_en["languageProxyTerm"] + ab_en["censusLanguageResidual"], 1.0, abs_tol=1e-12)

        unknown_item = next(row["itemID"] for row in one_design["draws"] if row["language"] == "en")
        _, incomplete = analyze_with_lambda(1, unknown_item)
        missing = incomplete["contrasts"]["A-requested->B-requested"]["languages"]["en"]
        assert missing["status"] == "inconclusive"
        assert missing["unknownDrawSlots"] == sum(
            row["itemID"] == unknown_item for row in one_design["draws"]
        )
        assert missing["languagePoint"] is None
        assert missing["languageBounds"][0] <= 1 <= missing["languageBounds"][1]
        assert incomplete["contrasts"]["A-requested->B-requested"]["pooled"]["point"] is None
        assert missing["assertedIdentityDelta"] == 0
        assert missing["unsafeBurdenDeltaBounds"] is not None
        assert missing["unsafeBurdenDeltaPoint"] is None

        ab_key = "A-requested->B-requested"
        bc_key = "B-requested->C-automatic"
        ac_key = "A-requested->C-automatic"

        def with_exports(design: dict, changed: dict) -> dict:
            runs = []
            for doc in frame["documents"]:
                for mode in MODES:
                    source = changed[doc["documentID"]][mode]
                    status = source.get("runStatus", "validOutput")
                    row = {"documentID": doc["documentID"], "mode": mode, "status": status,
                           "sourceSHA256": doc["sourceSHA256"]}
                    if status in {"validOutput", "undetermined"}:
                        row.update(outputPath=source["path"], outputSHA256=source["sha256"])
                    if status != "validOutput":
                        row["reason"] = "synthetic scheduled disposition"
                    runs.append(row)
            manifest = {"schemaVersion": 1, "evidenceRoute": "probabilityAudit",
                        "artifactKind": "scheduledRunManifest", "frameSHA256": frame["frameSHA256"],
                        "role": frame["role"], "runs": runs}
            manifest["scheduledRunManifestSHA256"] = digest(manifest)
            return evaluate(frame, design, manifest, reference,
                            synthetic_review_log(design, None), design["registeredLambdas"])["contrasts"]

        failed = copy.deepcopy(exports)
        failed["en-trans"]["B-requested"] = {"runStatus": "modelFailure"}
        for design in (zero_design, one_design):
            contrasts = with_exports(design, failed)
            for key in (ab_key, bc_key, ac_key):
                affected = contrasts[key]["languages"]["en"]
                unaffected = contrasts[key]["languages"]["de"]
                pooled = contrasts[key]["pooled"]
                assert affected["status"] == pooled["status"] == "inconclusive"
                assert affected["unavailableOutputMass"] == 0.5
                assert math.isclose(pooled["unavailableOutputMass"], 1/6, abs_tol=1e-12)
                for result in (affected, pooled):
                    assert result["assertedIdentityDelta"] is None
                    assert result["unsafeBurdenDeltaBounds"] is None
                    assert result["unsafeBurdenDeltaPoint"] is None
                assert unaffected["status"] == "measured"
                assert unaffected["unavailableOutputMass"] == 0
                assert unaffected["assertedIdentityDelta"] == 0

        # When both sides fail, their unknown assertion counts must not cancel.
        failed["en-trans"]["A-requested"] = {"runStatus": "infrastructureFailure"}
        both = with_exports(zero_design, failed)[ab_key]["languages"]["en"]
        assert both["unavailableOutputMass"] == 0.5
        assert both["assertedIdentityDelta"] is None

        # A-only failure leaves B→C known. Disjoint unavailable A and C
        # documents contribute their union to the derived A→C comparison.
        disjoint = copy.deepcopy(exports)
        undetermined_path = directory / "en-trans-undetermined.json"
        undetermined_value = json.loads(Path(exports["en-trans"]["A-requested"]["path"]).read_text())
        undetermined_value["records"] = []
        undetermined_path.write_text(json.dumps(undetermined_value), encoding="utf-8")
        disjoint["en-trans"]["A-requested"] = {
            "runStatus": "undetermined", "path": str(undetermined_path),
            "sha256": file_sha256(undetermined_path),
        }
        contrast = with_exports(zero_design, disjoint)[bc_key]["languages"]["en"]
        assert contrast["status"] == "measured"
        assert contrast["unavailableOutputMass"] == 0
        assert contrast["assertedIdentityDelta"] == 0
        disjoint["en-only"]["C-automatic"] = {"runStatus": "modelFailure"}
        derived = with_exports(zero_design, disjoint)[ac_key]
        assert derived["languages"]["en"]["unavailableOutputMass"] == 1
        assert derived["pooled"]["unavailableOutputMass"] == 0.5
        assert derived["pooled"]["assertedIdentityDelta"] is None

        # Valid empty output is an established abstention.
        empty = copy.deepcopy(exports)
        empty_path = directory / "en-trans-empty.json"
        empty_value = json.loads(Path(exports["en-trans"]["B-requested"]["path"]).read_text())
        empty_value["records"] = []
        empty_path.write_text(json.dumps(empty_value), encoding="utf-8")
        empty["en-trans"]["B-requested"] = {"path": str(empty_path), "sha256": file_sha256(empty_path)}
        absent = with_exports(zero_design, empty)[ab_key]["languages"]["en"]
        assert absent["status"] == "measured"
        assert absent["unavailableOutputMass"] == 0
        assert absent["assertedIdentityDelta"] == -0.5
        assert absent["unsafeBurdenDeltaBounds"] is not None

        # One draw per language leaves whole documents unsampled. Select a fixed
        # seed by its known draw membership, never by any human outcome.
        for seed in range(100):
            sparse = make_design(
                frame, seed=f"synthetic-sparse-{seed}", quotas={"en": 1, "de": 1},
                diagnostic_ids=diagnostic_ids, forecast_seconds_per_judgment=5,
                adjudication_reserve_seconds=10, lambdas=one_design["registeredLambdas"],
            )
            sampled = {row["itemID"] for row in sparse["draws"]}
            if any(row["itemID"] in sampled and row["documentID"] == "en-trans"
                   for row in sparse["population"]):
                break
        else:
            raise AssertionError("could not construct sparse synthetic fixture")
        sparse_complete = with_exports(sparse, exports)[ab_key]["languages"]["en"]
        assert sparse_complete["languagePoint"] == 1.5
        assert sparse_complete["languagePointSet"] == [1.5, 1.5]
        assert sparse_complete["languageBounds"][0] <= sparse_complete["languageBounds"][1] <= 1
        sparse_unknown = evaluate(
            frame, sparse, exports, reference,
            synthetic_review_log(sparse, next(row["itemID"] for row in sparse["draws"] if row["language"] == "en")),
            sparse["registeredLambdas"],
        )["contrasts"][ab_key]["languages"]["en"]
        assert sparse_unknown["languagePoint"] is None
        assert sparse_unknown["languagePointSet"] == [-2.5, 1.5]
        assert sparse_unknown["assertedIdentityDelta"] == 0
        unsampled = copy.deepcopy(exports)
        unsampled["en-only"]["B-requested"] = {"runStatus": "modelFailure"}
        sparse_missing = with_exports(sparse, unsampled)[ab_key]["languages"]["en"]
        assert sparse_missing["unknownDrawSlots"] == 0
        assert sparse_missing["status"] == "inconclusive"
        assert sparse_missing["unavailableOutputMass"] == 0.5
        assert sparse_missing["assertedIdentityDelta"] is None
        assert sparse_missing["unsafeBurdenDeltaBounds"] is None


def test_blind_review_and_seals() -> tuple[dict, dict, dict, dict]:
    frame = make_frame()
    diagnostic_ids = [
        next(
            item["itemID"]
            for doc in frame["documents"]
            if doc["language"] == language
            for item in doc["occurrences"]
        )
        for language in ("en", "de")
    ]
    item_languages = {
        item["itemID"]: doc["language"]
        for doc in frame["documents"]
        for item in doc["occurrences"]
    }
    calibration_design = make_design(
        frame, seed="review", quotas={"en": 2, "de": 2}, diagnostic_ids=diagnostic_ids
    )
    frozen_design = make_design(
        frame,
        seed="review",
        quotas={"en": 2, "de": 2},
        diagnostic_ids=diagnostic_ids,
        forecast_seconds_per_judgment=5,
        adjudication_reserve_seconds=10,
    )
    with tempfile.TemporaryDirectory() as raw:
        state = Path(raw) / "calibration-state"
        register_reviewer(state, "r1", ["en", "de"], True)
        diagnostic_item, _ = next_item(
            frame,
            calibration_design,
            state,
            "r1",
            queue="diagnostic",
            review_pass="first",
        )
        assert diagnostic_item is not None
        blocked, message = next_item(
            frame,
            calibration_design,
            state,
            "r1",
            queue="probability",
            review_pass="first",
        )
        assert blocked is None and "closed" in message

    blind = blind_item(frame, diagnostic_ids[0])
    for forbidden in ("machineLabel", "referenceLabel", "checkpoint", "confidence", "firstPassAnswer"):
        assert forbidden not in blind

    def complete_calibration(state: Path, reviewer_id: str) -> None:
        for language, diagnostic_id in zip(("en", "de"), diagnostic_ids):
            diagnostic_item, _ = next_item(
                frame,
                frozen_design,
                state,
                reviewer_id,
                queue="diagnostic",
                review_pass="first",
            )
            assert diagnostic_item is not None and diagnostic_item["itemID"] == diagnostic_id
            submission = validate_submission(frame, frozen_design, state, {
                "reviewerID": reviewer_id,
                "queue": "diagnostic",
                "pass": "first",
                "itemID": diagnostic_id,
                "action": "approve",
                "lemma": "calibration-word",
                "pos": "noun",
                "reason": "",
            })
            append_jsonl(state / "submissions.jsonl", submission)
            qualification = record_reviewer_qualification(
                frame,
                frozen_design,
                state,
                reviewer_id=reviewer_id,
                language=language,
                calibration_item_ids=[diagnostic_id],
                calibration_result="passedKnownReferenceCalibration",
                calibration_reference_sha256=digest({
                    "fixture": "known-reference-calibration",
                    "language": language,
                }),
                limitations=[],
            )
            assert qualification["status"] == "qualified"
            assert qualification["calibrationSubmissionSHA256ByItemID"] == {
                diagnostic_id: digest(submission)
            }
            assert qualification["qualificationSHA256"] == digest({
                key: value
                for key, value in qualification.items()
                if key != "qualificationSHA256"
            })

    with tempfile.TemporaryDirectory() as raw:
        failed_state = Path(raw) / "failed-calibration-state"
        register_reviewer(failed_state, "failed", ["en"], True)
        record_timer_event(failed_state, frozen_design, "failed", "start")
        diagnostic_item, _ = next_item(
            frame,
            frozen_design,
            failed_state,
            "failed",
            queue="diagnostic",
            review_pass="first",
        )
        assert diagnostic_item is not None and diagnostic_item["itemID"] == diagnostic_ids[0]
        append_jsonl(
            failed_state / "submissions.jsonl",
            validate_submission(frame, frozen_design, failed_state, {
                "reviewerID": "failed",
                "queue": "diagnostic",
                "pass": "first",
                "itemID": diagnostic_ids[0],
                "action": "cannotJudge",
                "lemma": "",
                "pos": "",
                "reason": "calibration uncertainty",
            }),
        )
        failed_qualification = record_reviewer_qualification(
            frame,
            frozen_design,
            failed_state,
            reviewer_id="failed",
            language="en",
            calibration_item_ids=[diagnostic_ids[0]],
            calibration_result="didNotPassKnownReferenceCalibration",
            calibration_reference_sha256=digest({"fixture": "failed-calibration"}),
            limitations=["exploratory only"],
        )
        assert failed_qualification["status"] == "exploratory"
        english_probability_id = next(
            item_id
            for item_id in frozen_design["reviewOrder"]
            if item_languages[item_id] == "en"
        )
        expect_error(
            lambda: validate_submission(frame, frozen_design, failed_state, {
                "reviewerID": "failed",
                "queue": "probability",
                "pass": "first",
                "itemID": english_probability_id,
                "action": "approve",
                "lemma": "word",
                "pos": "noun",
                "reason": "",
            }),
            "recorded passed calibration",
        )
        blocked, _ = next_item(
            frame,
            frozen_design,
            failed_state,
            "failed",
            queue="probability",
            review_pass="first",
        )
        assert blocked is None

    with tempfile.TemporaryDirectory() as raw:
        state = Path(raw) / "state"
        register_reviewer(state, "r1", ["en", "de"], True)
        record_timer_event(state, frozen_design, "r1", "start")
        unqualified_probability_id = frozen_design["reviewOrder"][0]
        expect_error(
            lambda: validate_submission(frame, frozen_design, state, {
                "reviewerID": "r1",
                "queue": "probability",
                "pass": "first",
                "itemID": unqualified_probability_id,
                "action": "approve",
                "lemma": "word",
                "pos": "noun",
                "reason": "",
            }),
            "recorded passed calibration",
        )
        complete_calibration(state, "r1")
        first, _ = next_item(frame, frozen_design, state, "r1", queue="probability", review_pass="first")
        assert first is not None
        submission = validate_submission(frame, frozen_design, state, {
            "reviewerID": "r1", "queue": "probability", "pass": "first",
            "itemID": first["itemID"], "action": "approve", "lemma": "word", "pos": "noun", "reason": "",
        })
        append_jsonl(state / "submissions.jsonl", submission)
        expect_error(
            lambda: validate_submission(frame, frozen_design, state, {
                "reviewerID": "r1", "queue": "probability", "pass": "first",
                "itemID": first["itemID"], "action": "approve", "lemma": "word", "pos": "noun", "reason": "",
            }),
            "already",
        )
        seal_first_pass(frozen_design, state)
        register_reviewer(state, "r2", ["en", "de"], True)
        record_timer_event(state, frozen_design, "r2", "start")
        complete_calibration(state, "r2")
        second, _ = next_item(frame, frozen_design, state, "r2", queue="probability", review_pass="second")
        assert second is not None and second["itemID"] == first["itemID"]
        second_submission = validate_submission(frame, frozen_design, state, {
            "reviewerID": "r2", "queue": "probability", "pass": "second",
            "itemID": second["itemID"], "action": "cannotJudge", "lemma": "", "pos": "", "reason": "ambiguous",
        })
        append_jsonl(state / "submissions.jsonl", second_submission)
        adjudication = validate_adjudication(frame, frozen_design, state, {
            "reviewerID": "r2",
            "itemID": second["itemID"],
            "action": "cannotJudge",
            "lemma": "",
            "pos": "",
            "reason": "independent passes disagree and the ambiguity remains unresolved",
        })
        append_jsonl(state / "adjudications.jsonl", adjudication)
        replayed_adjudication = save_adjudication(frame, frozen_design, state, {
            "reviewerID": "r2", "itemID": second["itemID"], "action": "cannotJudge",
            "reason": "independent passes disagree and the ambiguity remains unresolved",
        })
        assert replayed_adjudication == {
            "accepted": True, "adjudicationSHA256": digest(adjudication), "replayed": True,
        }
        expect_error(
            lambda: validate_adjudication(frame, frozen_design, state, {
                "reviewerID": "r2",
                "itemID": second["itemID"],
                "action": "cannotJudge",
                "reason": "duplicate",
            }),
            "stale",
        )
        log_path = Path(raw) / "human.json"
        human_log = export_human_label_log(frame, frozen_design, state, log_path)
        validate_human_label_log(human_log, frame, frozen_design)
        assert human_log["reliability"]["status"] == "measured"
        assert human_log["reliability"]["disagreementCount"] == 1
        assert human_log["reliability"]["adjudicatedDisagreementCount"] == 1
        assert len(human_log["qualifications"]) == 4
        assert all(row["status"] == "qualified" for row in human_log["qualifications"])
        assert resolved_human_labels(human_log, frozen_design)[first["itemID"]]["action"] == "cannotJudge"

        missing_roster = copy.deepcopy(human_log)
        missing_roster["firstPassRosterSeal"] = None
        missing_roster["reliability"] = human_reliability_summary(missing_roster)
        missing_roster["humanLabelLogSHA256"] = digest({
            key: value for key, value in missing_roster.items()
            if key != "humanLabelLogSHA256"
        })
        expect_error(
            lambda: validate_human_label_log(missing_roster, frame, frozen_design),
            "require a sealed randomized roster",
        )

        forged_roster = copy.deepcopy(human_log)
        forged_roster["firstPassRosterSeal"]["secondReviewItemIDs"] = []
        forged_roster["firstPassRosterSeal"]["secondReviewCount"] = 0
        forged_roster["firstPassRosterSeal"]["rosterSealSHA256"] = digest({
            key: value for key, value in forged_roster["firstPassRosterSeal"].items()
            if key != "rosterSealSHA256"
        })
        forged_roster["reliability"] = human_reliability_summary(forged_roster)
        forged_roster["humanLabelLogSHA256"] = digest({
            key: value for key, value in forged_roster.items()
            if key != "humanLabelLogSHA256"
        })
        expect_error(
            lambda: validate_human_label_log(forged_roster, frame, frozen_design),
            "differs from frozen randomized selection",
        )

        tampered_qualification = copy.deepcopy(human_log)
        tampered_qualification["qualifications"][0]["limitations"] = ["tampered"]
        tampered_qualification["humanLabelLogSHA256"] = digest({
            key: value
            for key, value in tampered_qualification.items()
            if key != "humanLabelLogSHA256"
        })
        expect_error(
            lambda: validate_human_label_log(tampered_qualification, frame, frozen_design),
            "qualification was modified",
        )
        tampered_calibration = copy.deepcopy(human_log)
        diagnostic_entry = next(
            row
            for row in tampered_calibration["entries"]
            if row["reviewerID"] == "r1"
            and row["queue"] == "diagnostic"
            and row["itemID"] == diagnostic_ids[0]
        )
        diagnostic_entry["reason"] = "post-qualification edit"
        tampered_calibration["humanLabelLogSHA256"] = digest({
            key: value
            for key, value in tampered_calibration.items()
            if key != "humanLabelLogSHA256"
        })
        expect_error(
            lambda: validate_human_label_log(tampered_calibration, frame, frozen_design),
            "calibration-submission binding changed",
        )
        missing_qualification = copy.deepcopy(human_log)
        first_language = item_languages[first["itemID"]]
        missing_qualification["qualifications"] = [
            row
            for row in missing_qualification["qualifications"]
            if not (row["reviewerID"] == "r1" and row["language"] == first_language)
        ]
        missing_qualification["humanLabelLogSHA256"] = digest({
            key: value
            for key, value in missing_qualification.items()
            if key != "humanLabelLogSHA256"
        })
        expect_error(
            lambda: validate_human_label_log(missing_qualification, frame, frozen_design),
            "lacks recorded passed calibration",
        )
        forged_timer = copy.deepcopy(human_log)
        forged_timer["timerSummary"]["capReached"] = True
        forged_timer["humanLabelLogSHA256"] = digest({
            key: value
            for key, value in forged_timer.items()
            if key != "humanLabelLogSHA256"
        })
        expect_error(
            lambda: validate_human_label_log(forged_timer, frame, frozen_design),
            "timer summary does not replay",
        )
        summary = timer_summary([
            {"reviewerID": "a", "action": "start", "epochSeconds": 0},
            {"reviewerID": "b", "action": "start", "epochSeconds": 1},
            {"reviewerID": "a", "action": "pause", "epochSeconds": 5},
            {"reviewerID": "b", "action": "pause", "epochSeconds": 6},
        ], now=6)
        assert summary["personSeconds"] == 10
        session_limited = timer_summary([
            {"reviewerID": "a", "action": "start", "epochSeconds": 0},
        ], now=700, session_limit_seconds=600, person_time_cap_seconds=5400)
        assert session_limited["personSeconds"] == 600
        assert session_limited["activeReviewers"] == []
        capped = timer_summary([
            {"reviewerID": "a", "action": "start", "epochSeconds": 0},
            {"reviewerID": "b", "action": "start", "epochSeconds": 0},
        ], now=400, session_limit_seconds=600, person_time_cap_seconds=600)
        assert capped["personSeconds"] == 600
        assert capped["activeReviewers"] == []
        assert capped["capReached"] is True
        return frame, frozen_design, human_log, make_reference(frame)


def test_concurrent_review_state_transactions() -> None:
    frame = make_frame()
    en_item = next(
        occurrence["itemID"]
        for doc in frame["documents"] if doc["language"] == "en"
        for occurrence in doc["occurrences"]
    )
    design = make_design(
        frame, seed="concurrency", quotas={"en": 2, "de": 2},
        diagnostic_ids=[en_item], forecast_seconds_per_judgment=1,
        adjudication_reserve_seconds=2,
    )

    def concurrent(count: int, operation):
        barrier = threading.Barrier(count)

        def invoke(index: int):
            barrier.wait(timeout=10)
            try:
                return operation(index)
            except ValueError as error:
                return error

        with ThreadPoolExecutor(max_workers=count) as executor:
            return list(executor.map(invoke, range(count)))

    with tempfile.TemporaryDirectory() as raw:
        state = Path(raw) / "state"
        registrations = concurrent(4, lambda _: register_reviewer(state, "r1", ["en"], True))
        assert all(row == registrations[0] for row in registrations)
        assert len(read_jsonl(state / "reviewers.jsonl")) == 1
        register_reviewer(state, "r2", ["en"], True)
        sessions = concurrent(4, lambda _: record_timer_event(state, design, "r1", "start"))
        assert all("r1" in session["activeReviewers"] for session in sessions)
        assert len(read_jsonl(state / "timer-events.jsonl")) == 1
        record_timer_event(state, design, "r2", "start")

        for reviewer in ("r1", "r2"):
            response = save_submission(frame, design, state, {
                "reviewerID": reviewer, "queue": "diagnostic", "pass": "first",
                "itemID": en_item, "action": "approve", "lemma": "word", "pos": "noun",
            })
            assert response["accepted"]

        qualification_options = {
            "reviewer_id": "r1", "language": "en", "calibration_item_ids": [en_item],
            "calibration_result": "passedKnownReferenceCalibration",
            "calibration_reference_sha256": "4" * 64, "limitations": [],
        }
        qualifications = concurrent(4, lambda _: record_reviewer_qualification(
            frame, design, state, **qualification_options
        ))
        assert all(row == qualifications[0] for row in qualifications)
        assert len(read_jsonl(state / "qualifications.jsonl")) == 1
        record_reviewer_qualification(frame, design, state, **{**qualification_options, "reviewer_id": "r2"})

        first, _ = next_item(frame, design, state, "r1", queue="probability", review_pass="first")
        assert first is not None
        response = {
            "reviewerID": "r1", "queue": "probability", "pass": "first",
            "itemID": first["itemID"], "action": "approve", "lemma": "word", "pos": "noun",
        }
        same = concurrent(4, lambda _: save_submission(frame, design, state, response))
        assert all(row["accepted"] for row in same)
        assert len({row["submissionSHA256"] for row in same}) == 1
        assert sum(not row["replayed"] for row in same) == 1
        assert len([row for row in read_jsonl(state / "submissions.jsonl")
                    if row["queue"] == "probability"]) == 1
        expect_error(lambda: save_submission(frame, design, state, {**response, "lemma": "changed"}), "immutable")

        # Two reviewers can independently receive the same next item. Exactly one may save.
        contender, _ = next_item(frame, design, state, "r1", queue="probability", review_pass="first")
        competitor, _ = next_item(frame, design, state, "r2", queue="probability", review_pass="first")
        assert contender is not None and contender["itemID"] == competitor["itemID"]
        outcome = concurrent(2, lambda index: save_submission(frame, design, state, {
            **response, "reviewerID": ("r1", "r2")[index], "itemID": contender["itemID"],
        }))
        assert sum(isinstance(result, ValueError) for result in outcome) == 1
        assert sum(isinstance(result, dict) for result in outcome) == 1
        assert len([row for row in read_jsonl(state / "submissions.jsonl")
                    if row["queue"] == "probability"]) == 2

        seals = concurrent(2, lambda _: seal_first_pass(design, state))
        assert seals[0] == seals[1]
        assert len(seals[0]["firstPassItemIDs"]) == 2
        blocked, _ = next_item(frame, design, state, "r1", queue="probability", review_pass="first")
        assert blocked is None
        assert save_submission(frame, design, state, response)["replayed"]


def test_first_pass_assignment_reserve_and_recovery() -> None:
    frame = make_frame()
    diagnostic_id = next(
        item["itemID"] for doc in frame["documents"] if doc["language"] == "en"
        for item in doc["occurrences"]
    )
    design = make_design(
        frame, seed="assignment-budget", quotas={"en": 20, "de": 20},
        diagnostic_ids=[diagnostic_id],
        forecast_seconds_per_judgment=1800, adjudication_reserve_seconds=0,
    )
    assert len(design["reviewOrder"]) >= 6

    def response(reviewer_id: str, item_id: str) -> dict:
        return {
            "reviewerID": reviewer_id, "queue": "probability", "pass": "first",
            "itemID": item_id, "action": "approve", "lemma": "word", "pos": "noun",
        }

    with tempfile.TemporaryDirectory() as raw, patch(
        "serve_representative_book_probability_audit.reviewer_is_qualified", return_value=True
    ), patch("serve_representative_book_probability_audit.time.time", return_value=1000):
        state = Path(raw)
        for reviewer_id in ("r1", "r2"):
            register_reviewer(state, reviewer_id, ["en", "de"], True)
            record_timer_event(state, design, reviewer_id, "start", epoch_seconds=1000)

        for item_id in design["reviewOrder"][:4]:
            assert save_submission(frame, design, state, response("r1", item_id))["accepted"]

        optional, _ = next_item(frame, design, state, "r1", queue="diagnostic", review_pass="first", now=1000)
        assert optional is not None and optional["itemID"] == diagnostic_id

        # Four completed first passes leave reserve for a fifth, but two
        # concurrent claims cannot jointly admit the fifth and sixth.
        barrier = threading.Barrier(2)

        def compete(reviewer_id: str) -> dict:
            barrier.wait(timeout=10)
            return claim_first_pass_item(frame, design, state, reviewer_id, epoch_seconds=1001)

        with ThreadPoolExecutor(max_workers=2) as executor:
            candidates = list(executor.map(compete, ("r1", "r2")))
        assert sum(result["item"] is not None for result in candidates) == 1
        assert len([event for event in read_jsonl(state / "first-pass-assignments.jsonl")
                    if event["action"] == "claim"]) == 1
        winner = "r1" if candidates[0]["item"] else "r2"
        assigned = candidates[0] if candidates[0]["item"] else candidates[1]
        assert assigned["item"]["itemID"] == design["reviewOrder"][4]

        # The pending fifth judgment and upcoming sixth both require reserve.
        # Diagnostic work cannot spend either reservation while this claim lives.
        diagnostic, message = next_item(
            frame, design, state, winner, queue="diagnostic", review_pass="first", now=1001,
        )
        assert diagnostic is None and "reserve" in message
        expect_error(
            lambda: save_submission(frame, design, state, {
                "reviewerID": winner, "queue": "diagnostic", "pass": "first",
                "itemID": diagnostic_id, "action": "approve", "lemma": "word", "pos": "noun",
            }), "stale",
        )
        expect_error(
            lambda: save_submission(frame, design, state, response("r1", design["reviewOrder"][5])),
            "assignment path",
        )

        # A second tab recovers exactly the same assignment without reserving
        # another item or creating another independent-review judgment.
        with ThreadPoolExecutor(max_workers=2) as executor:
            duplicates = list(executor.map(
                lambda _: claim_first_pass_item(frame, design, state, winner, epoch_seconds=1002),
                range(2),
            ))
        assert all(row["assignmentID"] == assigned["assignmentID"] for row in duplicates)
        assert len(_first_pass_assignments(state)[1]) == 1

        item_id = assigned["item"]["itemID"]
        value = response(winner, item_id)
        accepted = submit_first_pass_assignment(
            frame, design, state, value, assigned["assignmentID"], epoch_seconds=1003,
        )
        assert accepted["accepted"] and not accepted["replayed"]
        retry = submit_first_pass_assignment(
            frame, design, state, value, assigned["assignmentID"], epoch_seconds=1004,
        )
        assert retry["submissionSHA256"] == accepted["submissionSHA256"] and retry["replayed"]
        assert len(_first_pass_assignments(state)[1]) == 0

        loser = "r2" if winner == "r1" else "r1"
        record_timer_event(state, design, loser, "start", epoch_seconds=1005)
        later = claim_first_pass_item(frame, design, state, loser, epoch_seconds=1006)
        assert later["item"] is None and "reserve" in later["statusMessage"]
        assert len([row for row in read_jsonl(state / "submissions.jsonl")
                    if row["queue"] == "probability"]) == 5

    # Expired claims settle exactly at the lease boundary. Later events from
    # another reviewer must not hide an earlier reviewer's missing pause.
    short_design = make_design(
        frame, seed="assignment-expiry", quotas={"en": 8, "de": 8},
        forecast_seconds_per_judgment=1, adjudication_reserve_seconds=0,
    )
    with tempfile.TemporaryDirectory() as raw, patch(
        "serve_representative_book_probability_audit.reviewer_is_qualified", return_value=True
    ):
        state = Path(raw)
        register_reviewer(state, "r1", ["en", "de"], True)
        register_reviewer(state, "r2", ["en", "de"], True)
        record_timer_event(state, short_design, "r1", "start", epoch_seconds=1000)
        lease = claim_first_pass_item(frame, short_design, state, "r1", epoch_seconds=1000)
        assert lease["expiresEpochSeconds"] == 1060
        renewed = renew_first_pass_assignment(
            state, short_design, "r1", lease["assignmentID"], epoch_seconds=1030,
        )
        assert renewed["expiresEpochSeconds"] == 1090
        append_jsonl(state / "timer-events.jsonl", {
            "reviewerID": "r2", "action": "start", "epochSeconds": 1100,
        })
        expect_error(
            lambda: submit_first_pass_assignment(
                frame, short_design, state, response("r1", lease["item"]["itemID"]),
                lease["assignmentID"], epoch_seconds=1101,
            ), "stale or expired",
        )
        events = read_jsonl(state / "timer-events.jsonl")
        assert any(event["action"] == "pause" and event["reviewerID"] == "r1"
                   and event["epochSeconds"] == 1090 for event in events)
        summary = review_timer_summary(events, short_design, now=1101)
        assert summary["byReviewer"]["r1"] == 90
        assert summary["byReviewer"]["r2"] == 1
        assert not _first_pass_assignments(state)[1]
        record_timer_event(state, short_design, "r1", "start", epoch_seconds=1101)
        replacement = claim_first_pass_item(frame, short_design, state, "r1", epoch_seconds=1101)
        assert replacement["item"]["itemID"] == lease["item"]["itemID"]
        assert replacement["assignmentID"] != lease["assignmentID"]
        record_timer_event(state, short_design, "r1", "pause", epoch_seconds=1102)
        expect_error(
            lambda: submit_first_pass_assignment(
                frame, short_design, state, response("r1", replacement["item"]["itemID"]),
                replacement["assignmentID"], epoch_seconds=1103,
            ), "stale or expired",
        )

    # An invitation can shorten a lease, and replacement credentials cannot
    # restart the same timer or extend it beyond the session cap.
    with tempfile.TemporaryDirectory() as raw, patch(
        "serve_representative_book_probability_audit.reviewer_is_qualified", return_value=True
    ):
        state = Path(raw)
        register_reviewer(state, "r1", ["en", "de"], True)
        expect_error(lambda: claim_first_pass_item(
            frame, short_design, state, "r1", epoch_seconds=1000, resume=True, authority_deadline=1000,
        ), "authority expired")
        lease = claim_first_pass_item(frame, short_design, state, "r1", epoch_seconds=1000,
                                      resume=True, authority_deadline=1030)
        assert lease["expiresEpochSeconds"] == 1030
        assert claim_first_pass_item(frame, short_design, state, "r1", epoch_seconds=1005,
                                     resume=True, authority_deadline=1020)["expiresEpochSeconds"] == 1020
        assert renew_first_pass_assignment(state, short_design, "r1", lease["assignmentID"],
                                          epoch_seconds=1010, authority_deadline=1040)["expiresEpochSeconds"] == 1040
        assert renew_first_pass_assignment(state, short_design, "r1", lease["assignmentID"],
                                          epoch_seconds=1015, authority_deadline=1025)["expiresEpochSeconds"] == 1025
        expect_error(lambda: submit_first_pass_assignment(
            frame, short_design, state, response("r1", lease["item"]["itemID"]),
            lease["assignmentID"], epoch_seconds=1040,
        ), "stale or expired")
        timer = review_timer_summary(read_jsonl(state / "timer-events.jsonl"), short_design, now=1040)
        assert timer["personSeconds"] == 25
        assert not timer["activeReviewers"]
        assert not read_jsonl(state / "submissions.jsonl")

    # A crash after the response append but before the assignment completion
    # event must preserve the answer and unblock subsequent assignment claims.
    with tempfile.TemporaryDirectory() as raw, patch(
        "serve_representative_book_probability_audit.reviewer_is_qualified", return_value=True
    ):
        state = Path(raw)
        register_reviewer(state, "r1", ["en", "de"], True)
        record_timer_event(state, short_design, "r1", "start", epoch_seconds=1000)
        lease = claim_first_pass_item(frame, short_design, state, "r1", epoch_seconds=1000)
        response_value = response("r1", lease["item"]["itemID"])
        from serve_representative_book_probability_audit import validate_submission as validate_assigned
        stored = validate_assigned(frame, short_design, state, response_value,
                                   assigned_item_id=lease["item"]["itemID"], now=1001)
        stored["submittedAtUTC"] = "1970-01-01T00:16:41+00:00"
        append_jsonl(state / "submissions.jsonl", stored)
        expect_error(lambda: claim_first_pass_item(frame, short_design, state, "r1", epoch_seconds=1002),
                     "resume before claiming")
        recovered = claim_first_pass_item(frame, short_design, state, "r1", epoch_seconds=1002, resume=True)
        assert recovered["item"] is not None and recovered["item"]["itemID"] != lease["item"]["itemID"]
        assert not any(row["assignmentID"] == lease["assignmentID"]
                       for row in _first_pass_assignments(state)[1].values())
        assert submit_first_pass_assignment(
            frame, short_design, state, response_value, lease["assignmentID"], epoch_seconds=1003,
        )["replayed"]
        replay = submit_first_pass_assignment(
            frame, short_design, state, response_value, lease["assignmentID"], epoch_seconds=1003, advance=True,
        )
        assert replay["replayed"] and "next" not in replay

    # A durable claim with no timer start cannot consume person-time. A
    # durable successor with no predecessor completion preserves the session.
    with tempfile.TemporaryDirectory() as raw, patch(
        "serve_representative_book_probability_audit.reviewer_is_qualified", return_value=True
    ):
        state = Path(raw)
        register_reviewer(state, "r1", ["en", "de"], True)

        def fail_start(path, event):
            if path.name == "timer-events.jsonl":
                raise ValueError("simulated interrupted timer start")
            append_jsonl(path, event)

        with patch("serve_representative_book_probability_audit.append_jsonl", side_effect=fail_start):
            expect_error(lambda: claim_first_pass_item(frame, short_design, state, "r1", epoch_seconds=1000, resume=True),
                         "interrupted timer start")
        assert not read_jsonl(state / "timer-events.jsonl")
        abandoned = next(iter(_first_pass_assignments(state)[1].values()))
        replacement = claim_first_pass_item(frame, short_design, state, "r1", epoch_seconds=1005, resume=True)
        assert replacement["item"]["itemID"] == abandoned["itemID"]
        assert replacement["assignmentID"] != abandoned["assignmentID"]
        answer = response("r1", replacement["item"]["itemID"])

        def fail_completion(path, event):
            if path.name == "first-pass-assignments.jsonl" and event["action"] == "complete":
                raise ValueError("simulated interrupted completion")
            append_jsonl(path, event)

        with patch("serve_representative_book_probability_audit.append_jsonl", side_effect=fail_completion):
            expect_error(lambda: submit_first_pass_assignment(
                frame, short_design, state, answer, replacement["assignmentID"], epoch_seconds=1006, advance=True,
            ), "interrupted completion")
        active = _first_pass_assignments(state)[1]
        successor = next(row for row in active.values() if row.get("predecessorAssignmentID") == replacement["assignmentID"])
        replay = submit_first_pass_assignment(
            frame, short_design, state, answer, replacement["assignmentID"], epoch_seconds=1007, advance=True,
        )
        assert replay["replayed"] and replay["next"]["assignmentID"] == successor["assignmentID"]
        assert len(_first_pass_assignments(state)[1]) == 1
        assert len(read_jsonl(state / "submissions.jsonl")) == 1
        assert review_timer_summary(read_jsonl(state / "timer-events.jsonl"), short_design, now=1007)["personSeconds"] == 2
        expect_error(lambda: submit_first_pass_assignment(
            frame, short_design, state, answer, abandoned["assignmentID"], epoch_seconds=1008, advance=True,
        ), "stale or expired")


def test_first_pass_recovery_uses_durable_acceptance_time() -> None:
    frame = make_frame()
    diagnostic_id = next(
        item["itemID"] for doc in frame["documents"] if doc["language"] == "en"
        for item in doc["occurrences"]
    )
    design = make_design(
        frame, seed="first-pass-acceptance-recovery", quotas={"en": 20, "de": 20},
        diagnostic_ids=[diagnostic_id], forecast_seconds_per_judgment=1.0,
        adjudication_reserve_seconds=0,
    )
    with tempfile.TemporaryDirectory() as raw, patch(
        "serve_representative_book_probability_audit.reviewer_is_qualified", return_value=True
    ):
        state = Path(raw)
        register_reviewer(state, "r1", ["en", "de"], True)
        record_timer_event(state, design, "r1", "start", epoch_seconds=1000)
        lease = claim_first_pass_item(frame, design, state, "r1", epoch_seconds=1000)
        value = {
            "reviewerID": "r1", "queue": "probability", "pass": "first",
            "itemID": lease["item"]["itemID"], "action": "approve",
            "lemma": "word", "pos": "noun",
        }

        def fail_pause(path: Path, event: dict) -> None:
            if path.name == "timer-events.jsonl" and event.get("action") == "pause":
                raise ValueError("simulated interrupted timer pause")
            append_jsonl(path, event)

        with patch("serve_representative_book_probability_audit.append_jsonl", side_effect=fail_pause):
            expect_error(lambda: submit_first_pass_assignment(
                frame, design, state, value, lease["assignmentID"], epoch_seconds=1005,
            ), "interrupted timer pause")

        assert len(read_jsonl(state / "submissions.jsonl")) == 1
        assert not any(event["action"] == "pause" for event in read_jsonl(state / "timer-events.jsonl"))
        assert not _settle_first_pass_assignments(state, design, 1100)
        events = read_jsonl(state / "timer-events.jsonl")
        pauses = [event for event in events if event["action"] == "pause"]
        assert len(pauses) == 1 and pauses[0]["epochSeconds"] == 1005
        assert review_timer_summary(events, design, now=1100)["personSeconds"] == 5
        journal_after_recovery = (state / "first-pass-assignments.jsonl").read_bytes()
        timer_after_recovery = (state / "timer-events.jsonl").read_bytes()
        assert not _settle_first_pass_assignments(state, design, 1200)
        assert (state / "first-pass-assignments.jsonl").read_bytes() == journal_after_recovery
        assert (state / "timer-events.jsonl").read_bytes() == timer_after_recovery

    with tempfile.TemporaryDirectory() as raw, patch(
        "serve_representative_book_probability_audit.reviewer_is_qualified", return_value=True
    ):
        state = Path(raw)
        register_reviewer(state, "r1", ["en", "de"], True)
        record_timer_event(state, design, "r1", "start", epoch_seconds=1000)
        lease = claim_first_pass_item(frame, design, state, "r1", epoch_seconds=1000)
        value = {
            "reviewerID": "r1", "queue": "probability", "pass": "first",
            "itemID": lease["item"]["itemID"], "action": "approve",
            "lemma": "word", "pos": "noun",
        }

        def fail_pause(path: Path, event: dict) -> None:
            if path.name == "timer-events.jsonl" and event.get("action") == "pause":
                raise ValueError("simulated interrupted timer pause")
            append_jsonl(path, event)

        with patch("serve_representative_book_probability_audit.append_jsonl", side_effect=fail_pause):
            expect_error(lambda: submit_first_pass_assignment(
                frame, design, state, value, lease["assignmentID"], epoch_seconds=1005,
            ), "interrupted timer pause")
        response_path = state / "submissions.jsonl"
        response = read_jsonl(response_path)[0]
        journal_before = (state / "first-pass-assignments.jsonl").read_bytes()
        timer_before = (state / "timer-events.jsonl").read_bytes()

        missing_acceptance_time = dict(response)
        missing_acceptance_time.pop("submittedAtUTC")
        response_path.write_text(json.dumps(missing_acceptance_time) + "\n", encoding="utf-8")
        expect_error(lambda: _settle_first_pass_assignments(state, design, 1060),
                     "invalid independent-review acceptance time")
        assert (state / "first-pass-assignments.jsonl").read_bytes() == journal_before
        assert (state / "timer-events.jsonl").read_bytes() == timer_before

        response_path.write_text(json.dumps({**response, "submittedAtUTC": "1970-01-01T00:20:00+00:00"}) + "\n",
                                 encoding="utf-8")
        expect_error(lambda: _settle_first_pass_assignments(state, design, 1060),
                     "acceptance time differs from assignment interval")
        assert (state / "first-pass-assignments.jsonl").read_bytes() == journal_before
        assert (state / "timer-events.jsonl").read_bytes() == timer_before

        response_path.write_text(json.dumps({**response, "submittedAtUTC": "not-a-time"}) + "\n",
                                 encoding="utf-8")
        expect_error(lambda: _settle_first_pass_assignments(state, design, 1060),
                     "invalid independent-review acceptance time")
        assert (state / "first-pass-assignments.jsonl").read_bytes() == journal_before
        assert (state / "timer-events.jsonl").read_bytes() == timer_before

    with tempfile.TemporaryDirectory() as raw, patch(
        "serve_representative_book_probability_audit.reviewer_is_qualified", return_value=True
    ):
        state = Path(raw)
        register_reviewer(state, "r1", ["en", "de"], True)
        record_timer_event(state, design, "r1", "start", epoch_seconds=1000)
        lease = claim_first_pass_item(frame, design, state, "r1", epoch_seconds=1000)
        value = {
            "reviewerID": "r1", "queue": "probability", "pass": "first",
            "itemID": lease["item"]["itemID"], "action": "approve",
            "lemma": "word", "pos": "noun",
        }

        def fail_completion(path: Path, event: dict) -> None:
            if path.name == "first-pass-assignments.jsonl" and event.get("action") == "complete":
                raise ValueError("simulated interrupted assignment completion")
            append_jsonl(path, event)

        with patch("serve_representative_book_probability_audit.append_jsonl", side_effect=fail_completion):
            expect_error(lambda: submit_first_pass_assignment(
                frame, design, state, value, lease["assignmentID"], epoch_seconds=1005,
            ), "interrupted assignment completion")

        events_before = read_jsonl(state / "timer-events.jsonl")
        pauses_before = [event for event in events_before if event["action"] == "pause"]
        assert len(pauses_before) == 1 and pauses_before[0]["epochSeconds"] == 1005
        assert not _settle_first_pass_assignments(state, design, 1100)
        events_after = read_jsonl(state / "timer-events.jsonl")
        pauses_after = [event for event in events_after if event["action"] == "pause"]
        assert pauses_after == pauses_before
        assert review_timer_summary(events_after, design, now=1100)["personSeconds"] == 5
        assert any(row["action"] == "complete" and row["assignmentID"] == lease["assignmentID"]
                   for row in read_jsonl(state / "first-pass-assignments.jsonl"))


def test_jsonl_write_completion_and_corrupt_tail_fail_closed() -> None:
    with tempfile.TemporaryDirectory() as raw:
        directory = Path(raw)
        journal = directory / "journal.jsonl"
        real_write = os.write
        real_close = os.close
        write_calls = 0

        def short_then_complete(fd: int, payload: bytes) -> int:
            nonlocal write_calls
            write_calls += 1
            if write_calls == 1:
                length = max(1, len(payload) // 2)
                return real_write(fd, payload[:length])
            return real_write(fd, payload)

        with patch("serve_representative_book_probability_audit.os.write", side_effect=short_then_complete):
            append_jsonl(journal, {"row": 1})
        assert write_calls >= 2
        assert read_jsonl(journal) == [{"row": 1}]

        interrupted = directory / "interrupted.jsonl"
        interrupted_once = False

        def interrupt_then_complete(fd: int, payload: bytes) -> int:
            nonlocal interrupted_once
            if not interrupted_once:
                interrupted_once = True
                raise InterruptedError("simulated interrupted write")
            return real_write(fd, payload)

        with patch("serve_representative_book_probability_audit.os.write", side_effect=interrupt_then_complete):
            append_jsonl(interrupted, {"row": 2})
        assert read_jsonl(interrupted) == [{"row": 2}]

        zero_progress = directory / "zero-progress.jsonl"
        try:
            with patch("serve_representative_book_probability_audit.os.write", return_value=0):
                append_jsonl(zero_progress, {"row": 3})
        except OSError:
            pass
        else:
            raise AssertionError("zero-progress JSONL write must fail")

        write_failure = directory / "write-failure.jsonl"
        write_failure_calls = 0

        def prefix_then_fail(fd: int, payload: bytes) -> int:
            nonlocal write_failure_calls
            write_failure_calls += 1
            if write_failure_calls == 1:
                length = max(1, len(payload) // 2)
                return real_write(fd, payload[:length])
            raise OSError("simulated JSONL write failure")

        try:
            with patch("serve_representative_book_probability_audit.os.write", side_effect=prefix_then_fail):
                append_jsonl(write_failure, {"row": 4})
        except OSError as error:
            assert "simulated JSONL write failure" in str(error)
        else:
            raise AssertionError("JSONL write failure after a prefix must propagate")
        incomplete = write_failure.read_bytes()
        assert incomplete and not incomplete.endswith(b"\n")
        expect_error(lambda: read_jsonl(write_failure), "incomplete final record")
        expect_error(lambda: append_jsonl(write_failure, {"row": 5}), "incomplete final record")
        assert write_failure.read_bytes() == incomplete

        fsync_failure = directory / "fsync-failure.jsonl"
        try:
            with patch("serve_representative_book_probability_audit.os.fsync",
                       side_effect=OSError("simulated JSONL fsync failure")):
                append_jsonl(fsync_failure, {"row": 6})
        except OSError as error:
            assert "simulated JSONL fsync failure" in str(error)
        else:
            raise AssertionError("JSONL fsync failure must propagate")
        assert read_jsonl(fsync_failure) == [{"row": 6}]

        close_failure = directory / "close-failure.jsonl"

        def close_then_fail(fd: int) -> None:
            real_close(fd)
            raise OSError("simulated JSONL close failure")

        try:
            with patch("serve_representative_book_probability_audit.os.close", side_effect=close_then_fail):
                append_jsonl(close_failure, {"row": 7})
        except OSError as error:
            assert "simulated JSONL close failure" in str(error)
        else:
            raise AssertionError("JSONL close failure must propagate")
        assert read_jsonl(close_failure) == [{"row": 7}]

        damaged = directory / "damaged.jsonl"
        damaged.write_bytes(b'{"row": 8}\n{"row"')
        original = damaged.read_bytes()
        try:
            append_jsonl(damaged, {"row": 9})
        except JSONLJournalIntegrityError as error:
            recovery = error.recovery_state
            prefix = b'{"row": 8}\n'
            assert recovery == {
                "status": "operatorRecoveryRequired",
                "journalName": "damaged.jsonl",
                "reason": "incompleteFinalRecord",
                "validatedPrefix": {
                    "byteCount": len(prefix),
                    "recordCount": 1,
                    "sha256": hashlib.sha256(prefix).hexdigest(),
                },
                "originalByteCount": len(original),
                "originalSHA256": hashlib.sha256(original).hexdigest(),
            }
        else:
            raise AssertionError("damaged JSONL journal must expose operator recovery state")
        assert damaged.read_bytes() == original

        prefix = b'{"row": 10}\n'
        for name, suffix, reason in (
            ("invalid-utf8.jsonl", b"\xff\n", "invalidUTF8"),
            ("malformed.jsonl", b'{"row":}\n', "malformedJSON"),
        ):
            corrupt = directory / name
            corrupt.write_bytes(prefix + suffix)
            try:
                read_jsonl(corrupt)
            except JSONLJournalIntegrityError as error:
                recovery = error.recovery_state
                assert recovery["reason"] == reason
                assert recovery["validatedPrefix"] == {
                    "byteCount": len(prefix),
                    "recordCount": 1,
                    "sha256": hashlib.sha256(prefix).hexdigest(),
                }
                assert recovery["originalSHA256"] == hashlib.sha256(prefix + suffix).hexdigest()
            else:
                raise AssertionError(f"{name} must expose operator recovery state")


def test_diagnostic_judgment_ceiling_and_cli() -> None:
    frame = make_frame()
    diagnostic_id = next(
        item["itemID"] for doc in frame["documents"] if doc["language"] == "en"
        for item in doc["occurrences"]
    )
    design = make_design(
        frame, seed="judgment-ceiling", quotas={"en": 1, "de": 1},
        diagnostic_ids=[diagnostic_id], forecast_seconds_per_judgment=1.0,
        adjudication_reserve_seconds=0,
    )
    with tempfile.TemporaryDirectory() as raw:
        directory = Path(raw)
        frame_path = directory / "frame.json"
        ids_path = directory / "diagnostics.json"
        design_path = directory / "design.json"
        frame_path.write_text(json.dumps(frame), encoding="utf-8")
        ids_path.write_text(json.dumps([diagnostic_id]), encoding="utf-8")
        result = subprocess.run([
            sys.executable, str(ROOT / "scripts/build_representative_book_probability_audit.py"),
            "--frame", str(frame_path), "--seed", "judgment-ceiling",
            "--en", "1", "--de", "1", "--diagnostic-ids", str(ids_path),
            "--forecast-seconds-per-judgment", "1", "--adjudication-reserve-seconds", "0",
            "--output", str(design_path),
        ], cwd=ROOT, capture_output=True, text=True)
        assert result.returncode == 0, result.stderr
        assert json.loads(design_path.read_text(encoding="utf-8")) == design
        ids_path.write_text(json.dumps({"itemID": diagnostic_id}), encoding="utf-8")
        invalid = subprocess.run([
            sys.executable, str(ROOT / "scripts/build_representative_book_probability_audit.py"),
            "--frame", str(frame_path), "--seed", "judgment-ceiling",
            "--en", "1", "--de", "1", "--diagnostic-ids", str(ids_path),
            "--output", str(design_path),
        ], cwd=ROOT, capture_output=True, text=True)
        assert invalid.returncode != 0 and "diagnostic budget or uniqueness" in invalid.stderr

        state = directory / "state"
        for number in range(50):
            reviewer = f"reviewer-{number}"
            register_reviewer(state, reviewer, ["en"], True)
            record_timer_event(state, design, reviewer, "start")
            offered, _ = next_item(frame, design, state, reviewer, queue="diagnostic", review_pass="first")
            assert offered is not None and offered["itemID"] == diagnostic_id
            save_submission(frame, design, state, {
                "reviewerID": reviewer, "itemID": diagnostic_id,
                "queue": "diagnostic", "pass": "first",
                "action": "approve", "lemma": "word", "pos": "noun",
            })
            record_timer_event(state, design, reviewer, "pause")
        register_reviewer(state, "reviewer-50", ["en"], True)
        record_timer_event(state, design, "reviewer-50", "start")
        offered, message = next_item(
            frame, design, state, "reviewer-50", queue="diagnostic", review_pass="first"
        )
        assert offered is None and "ceiling" in message
        expect_error(lambda: save_submission(frame, design, state, {
            "reviewerID": "reviewer-50", "itemID": diagnostic_id,
            "queue": "diagnostic", "pass": "first",
            "action": "approve", "lemma": "word", "pos": "noun",
        }), "stale")
        log = export_human_label_log(frame, design, state, directory / "human.json")
        assert len(log["entries"]) == 50
        forged = copy.deepcopy(log)
        forged_entry = {**forged["entries"][0], "reviewerID": "reviewer-50"}
        forged["entries"].append(forged_entry)
        forged["humanLabelLogSHA256"] = digest({
            key: value for key, value in forged.items() if key != "humanLabelLogSHA256"
        })
        expect_error(
            lambda: validate_human_label_log(forged, frame, design),
            "diagnostic judgment ceiling",
        )


def test_review_progress() -> None:
    frame = make_frame()
    diagnostics = [
        next(item["itemID"] for doc in frame["documents"]
             if doc["language"] == language for item in doc["occurrences"])
        for language in ("en", "de")
    ]
    design = make_design(
        frame, seed="review-progress", quotas={"en": 2, "de": 2},
        diagnostic_ids=diagnostics, forecast_seconds_per_judgment=1,
        adjudication_reserve_seconds=0,
    )
    with tempfile.TemporaryDirectory() as raw:
        state = Path(raw)
        register_reviewer(state, "progress-reviewer", ["en"], True)
        assert review_progress(frame, design, state, "progress-reviewer",
                               queue="diagnostic", review_pass="first") == {
            "completed": 0, "total": 1, "remaining": 1,
        }
        assert review_progress(frame, design, state, "progress-reviewer",
                               queue="probability", review_pass="first") == {
            "completed": 0, "total": 0, "remaining": 0,
        }
        assert review_progress(frame, design, state, "progress-reviewer",
                               queue="probability", review_pass="second") == {
            "completed": 0, "total": 0, "remaining": 0,
        }
        record_timer_event(state, design, "progress-reviewer", "start")
        save_submission(frame, design, state, {
            "reviewerID": "progress-reviewer", "itemID": diagnostics[0],
            "queue": "diagnostic", "pass": "first", "action": "approve",
            "lemma": "word0", "pos": "noun",
        })
        assert review_progress(frame, design, state, "progress-reviewer",
                               queue="diagnostic", review_pass="first") == {
            "completed": 1, "total": 1, "remaining": 0,
        }
        record_reviewer_qualification(
            frame, design, state, reviewer_id="progress-reviewer", language="en",
            calibration_item_ids=[diagnostics[0]],
            calibration_result="passedKnownReferenceCalibration",
            calibration_reference_sha256="b" * 64, limitations=[],
        )
        assert review_progress(frame, design, state, "progress-reviewer",
                               queue="probability", review_pass="first") == {
            "completed": 0, "total": 2, "remaining": 2,
        }
        first, _ = next_item(frame, design, state, "progress-reviewer",
                             queue="probability", review_pass="first")
        save_submission(frame, design, state, {
            "reviewerID": "progress-reviewer", "itemID": first["itemID"],
            "queue": "probability", "pass": "first", "action": "cannotJudge",
            "reason": "Synthetic uncertainty",
        })
        assert review_progress(frame, design, state, "progress-reviewer",
                               queue="probability", review_pass="first") == {
            "completed": 1, "total": 2, "remaining": 1,
        }
        register_reviewer(state, "progress-second", ["en"], True)
        register_reviewer(state, "progress-adjudicator", ["en"], True)
        for reviewer_id in ("progress-second", "progress-adjudicator"):
            record_timer_event(state, design, reviewer_id, "start")
            save_submission(frame, design, state, {
                "reviewerID": reviewer_id, "itemID": diagnostics[0],
                "queue": "diagnostic", "pass": "first", "action": "approve",
                "lemma": "word0", "pos": "noun",
            })
            record_reviewer_qualification(
                frame, design, state, reviewer_id=reviewer_id, language="en",
                calibration_item_ids=[diagnostics[0]],
                calibration_result="passedKnownReferenceCalibration",
                calibration_reference_sha256="b" * 64, limitations=[],
            )
        seal_first_pass(design, state)
        assert review_progress(frame, design, state, "progress-reviewer",
                               queue="probability", review_pass="second") == {
            "completed": 0, "total": 0, "remaining": 0,
        }
        assert review_progress(frame, design, state, "progress-second",
                               queue="probability", review_pass="second") == {
            "completed": 0, "total": 1, "remaining": 1,
        }
        save_submission(frame, design, state, {
            "reviewerID": "progress-second", "itemID": first["itemID"],
            "queue": "probability", "pass": "second", "action": "approve",
            "lemma": "word0", "pos": "noun",
        })
        assert review_progress(frame, design, state, "progress-second",
                               queue="probability", review_pass="second") == {
            "completed": 1, "total": 1, "remaining": 0,
        }
        assert review_progress(frame, design, state, "progress-adjudicator",
                               queue="adjudication", review_pass="first") == {
            "completed": 0, "total": 1, "remaining": 1,
        }
        save_adjudication(frame, design, state, {
            "reviewerID": "progress-adjudicator", "itemID": first["itemID"],
            "action": "approve", "lemma": "word0", "pos": "noun",
            "reason": "Synthetic adjudication",
        })
        assert review_progress(frame, design, state, "progress-adjudicator",
                               queue="adjudication", review_pass="first") == {
            "completed": 1, "total": 1, "remaining": 0,
        }


def test_calibration_transition_and_integrity() -> None:
    frame = make_frame()
    diagnostics = [
        next(item["itemID"] for doc in frame["documents"]
             if doc["language"] == language for item in doc["occurrences"])
        for language in ("en", "de")
    ]
    parameters = {"seed": "calibration-transition", "quotas": {"en": 1, "de": 1},
                  "diagnostic_ids": diagnostics}
    pending = make_design(frame, **parameters)
    frozen = make_design(frame, **parameters, forecast_seconds_per_judgment=1,
                         adjudication_reserve_seconds=0)
    with tempfile.TemporaryDirectory() as raw:
        directory = Path(raw)
        calibration_state = directory / "calibration"
        frozen_state = directory / "frozen"
        register_reviewer(calibration_state, "expert", ["en", "de"], True)
        start = __import__("time").time() - 35
        record_timer_event(calibration_state, pending, "expert", "start", epoch_seconds=start)
        for language, item_id in zip(("en", "de"), diagnostics):
            save_submission(frame, pending, calibration_state, {
                "reviewerID": "expert", "itemID": item_id, "queue": "diagnostic",
                "pass": "first", "action": "approve", "lemma": "word", "pos": "noun",
            })
            record_reviewer_qualification(
                frame, pending, calibration_state, reviewer_id="expert", language=language,
                calibration_item_ids=[item_id],
                calibration_result="passedKnownReferenceCalibration",
                calibration_reference_sha256=digest({"reference": language}), limitations=[],
            )
        record_timer_event(calibration_state, pending, "expert", "pause",
                           epoch_seconds=start + 20)
        evidence = export_calibration_evidence(
            frame, pending, calibration_state, directory / "calibration-evidence.json"
        )
        assert evidence["sourceHumanLabelLog"]["timerSummary"]["personSeconds"] == 20
        assert import_calibration_evidence(frame, frozen, frozen_state, evidence) == evidence
        assert import_calibration_evidence(frame, frozen, frozen_state, evidence) == evidence
        assert next_item(frame, frozen, frozen_state, "expert",
                         queue="diagnostic", review_pass="first")[0] is None
        expect_error(lambda: save_submission(frame, frozen, frozen_state, {
            "reviewerID": "expert", "itemID": diagnostics[0], "queue": "diagnostic",
            "pass": "first", "action": "approve", "lemma": "word", "pos": "noun",
        }), "already recorded during calibration")
        offered, _ = next_item(frame, frozen, frozen_state, "expert",
                               queue="probability", review_pass="first")
        assert offered is not None
        expect_error(lambda: record_reviewer_qualification(
            frame, frozen, frozen_state, reviewer_id="expert", language="en",
            calibration_item_ids=[diagnostics[0]],
            calibration_result="passedKnownReferenceCalibration",
            calibration_reference_sha256=digest({"reference": "en"}), limitations=[],
        ), "already recorded")
        log = export_human_label_log(frame, frozen, frozen_state, directory / "frozen-log.json")
        assert log["calibrationEvidence"] == evidence
        assert log["timerSummary"]["personSeconds"] == 20
        assert len(log["timerEvents"]) == 2
        assert log["qualifications"] == []

        mismatched = copy.deepcopy(evidence)
        mismatched["sourceHumanLabelLog"]["qualifications"][0]["status"] = "exploratory"
        expect_error(lambda: import_calibration_evidence(
            frame, frozen, directory / "tampered", mismatched
        ), "modified")
        replacement = copy.deepcopy(evidence)
        replacement["sourceHumanLabelLog"]["qualifications"][0]["limitations"] = ["changed"]
        replacement["calibrationEvidenceSHA256"] = digest({
            key: value for key, value in replacement.items()
            if key != "calibrationEvidenceSHA256"
        })
        expect_error(lambda: import_calibration_evidence(
            frame, frozen, frozen_state, replacement
        ), "modified")

        recovered = directory / "interrupted"
        append_jsonl(recovered / "reviewers.jsonl", evidence["sourceHumanLabelLog"]["reviewers"][0])
        append_jsonl(recovered / "timer-events.jsonl", evidence["sourceHumanLabelLog"]["timerEvents"][0])
        import_calibration_evidence(frame, frozen, recovered, evidence)
        assert len(read_jsonl(recovered / "timer-events.jsonl")) == 2
        recovered_log = export_human_label_log(frame, frozen, recovered, directory / "recovered.json")
        for field in ("entries", "reviewers", "qualifications", "timerEvents", "calibrationEvidence"):
            assert recovered_log[field] == log[field], field
        assert recovered_log["timerSummary"]["personSeconds"] == log["timerSummary"]["personSeconds"]

        confirmation = copy.deepcopy(frame)
        confirmation["role"] = "confirmatory"
        for doc in confirmation["documents"]:
            doc["dataRole"] = "confirmatory"
        confirmation["frameSHA256"] = digest({
            key: value for key, value in confirmation.items() if key != "frameSHA256"
        })
        confirm_design = make_design(confirmation, seed="holdout-qualification",
                                     quotas={"en": 1, "de": 1},
                                     time_limit_person_seconds=1200,
                                     forecast_seconds_per_judgment=1,
                                     adjudication_reserve_seconds=0)
        confirm_state = directory / "confirmatory"
        import_calibration_evidence(confirmation, confirm_design, confirm_state, evidence)
        assert read_jsonl(confirm_state / "timer-events.jsonl") == []
        assert next_item(confirmation, confirm_design, confirm_state, "expert",
                         queue="probability", review_pass="first")[0] is not None
        confirm_log = export_human_label_log(
            confirmation, confirm_design, confirm_state, directory / "confirm-log.json"
        )
        assert confirm_log["timerSummary"]["personSeconds"] == 0
        assert confirm_log["calibrationEvidence"] == evidence


def test_certificates_and_release_isolation() -> None:
    frame, design, human_log, reference = test_blind_review_and_seals()
    with tempfile.TemporaryDirectory() as raw:
        directory = Path(raw)
        reference_config = directory / "reference-config.json"
        frozen_configurations = {}
        for language in ("en", "de"):
            model_dir = directory / f"models-{language}"
            model_dir.mkdir()
            frozen_configurations[language] = {
                "schemaVersion": 1,
                "language": language,
                "pipeline": ["tokenize", "mwt", "pos", "lemma"],
                "pipelineVersion": REFERENCE_PIPELINE_VERSION,
                "contextPolicy": REFERENCE_CONTEXT_POLICY,
                "normalizationPolicy": REFERENCE_NORMALIZATION_POLICY,
                "alignmentPolicy": REFERENCE_ALIGNMENT_POLICY,
                "device": "cpu",
                "downloadMethod": "none",
                "resourcesSHA256": "1" * 64,
                "modelFilesSHA256": "2" * 64,
                "mappingPolicySHA256": digest(UPOS),
                "modelDirectory": str(model_dir),
                "package": "test",
                "stanzaVersion": "test",
                "assetProvenance": {
                    "license": "documented test provenance",
                    "trainingTreebanks": [f"UD_{language}-Test"],
                    "publicGoldOverlapStatus": "notUsedForBookClaims",
                },
            }
        reference_config.write_text(json.dumps(frozen_configurations) + "\n")
        reference["configurations"] = {
            language: configuration_record(config)
            for language, config in frozen_configurations.items()
        }
        reference["referenceOutputSHA256"] = digest({
            key: value for key, value in reference.items() if key != "referenceOutputSHA256"
        })
        rules = directory / "rules.json"
        rules.write_text("{}\n")
        reservation = ROOT / "docs/plans/vocabulary-validation-evidence/development-confirmation-reservation-v19.json"
        reservation_record = json.loads(reservation.read_text(encoding="utf-8"))
        historical_inputs = reservation_v19.v2.historical_source_lock(reservation_v19.SOURCE_REVISION)
        assert reservation_v19.read_json(reservation_v19.SOURCE_LOCK)["generatorInputs"] == historical_inputs
        if reservation_v19.v2.current_source_lock() != historical_inputs:
            expect_error(
                lambda: validate_probability_audit_reservation_inventory(reservation, reservation_record),
                "current generator inputs no longer match active v19 reservation",
            )
        # Exercise certificate structure against the sealed fixture after proving the
        # production path rejects the newer Core source tree.
        with patch.object(reservation_v19.v2, "current_source_lock", return_value=historical_inputs):
            pre = build_probability_audit_preoutput_certificate(
                repo_root=ROOT,
                frame=frame,
                design=design,
                reference_configuration_path=reference_config,
                rules_path=rules,
                reservation_inventory_path=reservation,
                purpose="developmentLimitedAudit",
                actions=["machineReference", "checkpointExports", "humanProbabilityReview", "analysis"],
            )
        validate_certificate(pre, phase="preOutput")
        pre_path = directory / "pre-output.json"
        pre_path.write_text(json.dumps(pre))
        validated_execution = validate_probability_audit_execution_certificate(pre_path, frame, ROOT)
        assert validated_execution["certificateSHA256"] == pre["certificateSHA256"]
        expect_error(
            lambda: validate_probability_audit_execution_certificate(None, frame, ROOT),
            "requires a pre-output certificate",
        )
        substitute_reservation = directory / "reservation.json"
        substitute_reservation.write_text(reservation.read_text(encoding="utf-8"), encoding="utf-8")
        expect_error(
            lambda: build_probability_audit_preoutput_certificate(
                repo_root=ROOT,
                frame=frame,
                design=design,
                reference_configuration_path=reference_config,
                rules_path=rules,
                reservation_inventory_path=substitute_reservation,
                purpose="developmentLimitedAudit",
                actions=["checkpointExports"],
            ),
            "current v19 reservation inventory",
        )
        tampered = copy.deepcopy(pre)
        tampered["actionAuthorization"].append("not-real")
        expect_error(lambda: validate_certificate(tampered, phase="preOutput"), "modified")
        with patch.object(reservation_v19.v2, "current_source_lock", return_value=historical_inputs):
            expect_error(
                lambda: build_probability_audit_preoutput_certificate(
                    repo_root=ROOT,
                    frame=frame,
                    design=design,
                    reference_configuration_path=reference_config,
                    rules_path=rules,
                    reservation_inventory_path=reservation,
                    purpose="confirmatoryReleaseEvaluation",
                    actions=["checkpointExports"],
                ),
                "original release prerequisites",
            )
        weak_confirmation = copy.deepcopy(pre)
        weak_confirmation["purpose"] = "confirmatoryReleaseEvaluation"
        weak_confirmation["role"] = "confirmatory"
        weak_confirmation["legacyReleasePrerequisitesVerified"] = True
        weak_confirmation["releasePrerequisiteBindings"] = None
        weak_confirmation["certificateSHA256"] = digest({
            key: value
            for key, value in weak_confirmation.items()
            if key != "certificateSHA256"
        })
        expect_error(
            lambda: validate_certificate(weak_confirmation, phase="preOutput"),
            "release-prerequisite bindings",
        )
        forged_confirmation = copy.deepcopy(pre)
        forged_frame = copy.deepcopy(frame)
        forged_frame["role"] = "confirmatory"
        for document in forged_frame["documents"]:
            document["dataRole"] = "confirmatory"
        forged_frame["frameSHA256"] = digest({
            key: value
            for key, value in forged_frame.items()
            if key != "frameSHA256"
        })
        forged_confirmation["purpose"] = "confirmatoryReleaseEvaluation"
        forged_confirmation["role"] = "confirmatory"
        forged_confirmation["frameSHA256"] = forged_frame["frameSHA256"]
        forged_confirmation["rulesSHA256"] = file_sha256(
            ROOT
            / "docs/plans/vocabulary-validation-evidence/representative-book-analysis-rules-v1.json"
        )
        forged_confirmation["legacyReleasePrerequisitesVerified"] = True
        forged_confirmation["releasePrerequisiteBindings"] = {
            key: "0" * 64
            for key in {
                "corpusManifestSHA256",
                "holdoutManifestSHA256",
                "endpointRegistrySHA256",
                "samplingAmendmentSHA256",
                "executionPrerequisitesSHA256",
                "analysisCodeSHA256",
                "releaseAggregatorCodeSHA256",
                "scenarioSuiteRegistrySHA256",
                "assessmentEvidenceProducerSHA256",
                "assessmentResponsePolicySHA256",
                "assessmentSwiftEvaluatorWrapperSHA256",
                "assessmentSwiftEvaluatorSHA256",
                "assessmentValidationImplementationSHA256",
                "performanceEvidenceProducerSHA256",
                "performanceCaptureRunnerSHA256",
                "performanceValidatorSHA256",
                "performanceBenchmarkRunnerSHA256",
                "performanceBenchmarkSourceSHA256",
            }
        }
        forged_confirmation["releasePrerequisiteBindings"].update({
            "scenarioSuiteRegistryPath": "forged",
            "assessmentResponsePolicyVersion": "forged",
            "assessmentPrimaryInstabilityEndpointID": "forged",
        })
        forged_confirmation["certificateSHA256"] = digest({
            key: value
            for key, value in forged_confirmation.items()
            if key != "certificateSHA256"
        })
        forged_path = directory / "forged-confirmatory.json"
        forged_path.write_text(json.dumps(forged_confirmation))
        validate_certificate(forged_confirmation, phase="preOutput")
        expect_error(
            lambda: validate_probability_audit_execution_certificate(
                forged_path,
                forged_frame,
                ROOT,
            ),
            "differs from the actual frozen artifact",
        )

        corpus_path = (
            ROOT
            / checkpoint_exports.CONFIRMATORY_RELEASE_BINDING_FILES[
                "corpusManifestSHA256"
            ]
        )
        execution_path = (
            ROOT
            / checkpoint_exports.CONFIRMATORY_RELEASE_BINDING_FILES[
                "executionPrerequisitesSHA256"
            ]
        )
        corpus = json.loads(corpus_path.read_text(encoding="utf-8"))
        execution = json.loads(execution_path.read_text(encoding="utf-8"))
        scenario_reference = execution["scenarioSuiteRegistry"]
        scenario_path = ROOT / scenario_reference["path"]
        scenario_registry = json.loads(scenario_path.read_text(encoding="utf-8"))
        suites = {
            suite["evidenceKind"]: suite for suite in scenario_registry["suites"]
        }
        assessment = suites["assessmentConsequences"]
        assessment_contract = assessment["assessmentContract"]
        response_policy_path = ROOT / assessment_contract["responsePolicy"]["path"]
        response_policy = json.loads(response_policy_path.read_text(encoding="utf-8"))
        performance = suites["performance"]
        performance_contract = performance["performanceContract"]
        semantic_bindings = {
            "scenarioSuiteRegistrySHA256": file_sha256(scenario_path),
            "scenarioSuiteRegistryPath": scenario_reference["path"],
            "assessmentEvidenceProducerSHA256": file_sha256(
                ROOT / assessment["producer"]["path"]
            ),
            "assessmentResponsePolicySHA256": file_sha256(response_policy_path),
            "assessmentResponsePolicyVersion": response_policy["policyVersion"],
            "assessmentSwiftEvaluatorWrapperSHA256": file_sha256(
                ROOT / assessment_contract["swiftEvaluatorWrapper"]["path"]
            ),
            "assessmentSwiftEvaluatorSHA256": file_sha256(
                ROOT / assessment_contract["swiftEvaluator"]["path"]
            ),
            "assessmentValidationImplementationSHA256": file_sha256(
                ROOT / assessment_contract["validationImplementation"]["path"]
            ),
            "assessmentPrimaryInstabilityEndpointID": assessment_contract[
                "primaryEndpointID"
            ],
            "performanceEvidenceProducerSHA256": file_sha256(
                ROOT / performance["producer"]["path"]
            ),
            "performanceCaptureRunnerSHA256": file_sha256(
                ROOT / performance_contract["captureRunner"]["path"]
            ),
            "performanceValidatorSHA256": file_sha256(
                ROOT / performance_contract["validator"]["path"]
            ),
            "performanceBenchmarkRunnerSHA256": file_sha256(
                ROOT / performance_contract["benchmarkRunner"]["path"]
            ),
            "performanceBenchmarkSourceSHA256": file_sha256(
                ROOT / performance_contract["benchmarkSource"]["path"]
            ),
        }
        semantically_forged = copy.deepcopy(forged_confirmation)
        semantically_forged["releasePrerequisiteBindings"] = {
            binding: file_sha256(ROOT / relative)
            for binding, relative in checkpoint_exports.CONFIRMATORY_RELEASE_BINDING_FILES.items()
        }
        semantically_forged["releasePrerequisiteBindings"].update(semantic_bindings)
        invalid_rules = directory / "invalid-analysis-rules.json"
        invalid_rules_value = json.loads(rules.read_text(encoding="utf-8"))
        invalid_rules_value["analysisStatus"] = "test-invalid-unfrozen"
        invalid_rules.write_text(json.dumps(invalid_rules_value), encoding="utf-8")
        previous_rules_path = checkpoint_exports.CONFIRMATORY_ANALYSIS_RULES
        checkpoint_exports.CONFIRMATORY_ANALYSIS_RULES = str(invalid_rules)
        try:
            semantically_forged["rulesSHA256"] = file_sha256(invalid_rules)
            semantically_forged["certificateSHA256"] = digest({
                key: value
                for key, value in semantically_forged.items()
                if key != "certificateSHA256"
            })
            semantic_forged_path = directory / "semantically-forged-confirmatory.json"
            semantic_forged_path.write_text(json.dumps(semantically_forged))
            validate_certificate(semantically_forged, phase="preOutput")
            expect_error(
                lambda: validate_probability_audit_execution_certificate(
                    semantic_forged_path,
                    forged_frame,
                    ROOT,
                ),
                "analysis rules are not frozen",
            )
        finally:
            checkpoint_exports.CONFIRMATORY_ANALYSIS_RULES = previous_rules_path

        run_rows = []
        for doc in frame["documents"]:
            for mode in MODES:
                output = directory / f"{doc['documentID']}-{mode}.json"
                output.write_text(json.dumps({
                    "sourceSHA256": doc["sourceSHA256"],
                    "sampledTextSHA256": doc["sampledTextSHA256"],
                    "sampledUnitNumbers": sorted({item["sourceUnitNumber"] for item in doc["occurrences"]}),
                    "sourceUnitKind": "page" if doc["sourceFormat"] == "pdf" else "chapter",
                    "records": [],
                    "splitEvents": [],
                }))
                import hashlib
                run_rows.append({
                    "documentID": doc["documentID"],
                    "mode": mode,
                    "status": "validOutput",
                    "sourceSHA256": doc["sourceSHA256"],
                    "outputSHA256": hashlib.sha256(output.read_bytes()).hexdigest(),
                    "outputPath": str(output),
                })
        runs = {
            "schemaVersion": 1,
            "evidenceRoute": "probabilityAudit",
            "artifactKind": "scheduledRunManifest",
            "frameSHA256": frame["frameSHA256"],
            "role": "development",
            "runs": run_rows,
        }
        runs["scheduledRunManifestSHA256"] = digest(runs)
        validate_run_dispositions(runs, frame["documents"])
        costs = {
            "schemaVersion": 1,
            "scope": "development-machine-only-probability-audit",
            "measurements": {"sourceFrameGenerationWallSeconds": 1.25},
            "notes": ["Local tooling wall time only."],
        }
        automated = build_automated_report(frame, design, reference, runs, pre, costs)
        feasibility = build_feasibility_report(frame, design, reference, runs, pre, costs=costs)
        snapshot = capture_scheduled_outputs(frame, runs)
        changed_output = Path(run_rows[0]["outputPath"])
        changed_output.write_bytes(b"invalid after capture")
        try:
            assert build_automated_report(frame, design, reference, runs, pre, costs,
                                          output_bytes=snapshot) == automated
            assert build_feasibility_report(frame, design, reference, runs, pre,
                                            costs=costs, output_bytes=snapshot) == feasibility
            expect_error(lambda: build_automated_report(frame, design, reference, runs, pre, costs,
                                                        output_bytes={}),
                         "scheduled output missing from captured snapshot")
        finally:
            changed_output.write_bytes(snapshot[str(changed_output)])
        assert automated["status"] == "provisionalMachineOnly"
        assert automated["releaseEvidenceAuthorized"] is False
        assert automated["humanGoldUsed"] is False
        assert automated["resourceCostsSHA256"] == digest(costs)
        assert automated["sourceCoverage"]["eligibleOccurrenceCount"] == 8
        assert automated["predictionCoverage"]["A-requested"]["statusCounts"] == {"absent": 8}
        assert automated["changedOutcomeMass"]["A-requested->B-requested"]["occurrenceCounts"] == {"same": 8}
        assert automated["machineReferenceProxyDiagnostics"]["A-requested"][
            "exactUniqueReferenceOccurrenceCount"
        ] == 0
        bad_costs = copy.deepcopy(costs)
        bad_costs["measurements"]["sourceFrameGenerationWallSeconds"] = -1
        expect_error(
            lambda: build_automated_report(frame, design, reference, runs, pre, bad_costs),
            "invalid resource-cost measurement",
        )

        proxy_reference = copy.deepcopy(reference)
        first_reference = proxy_reference["documents"][0]["items"][0]
        first_reference.update(
            alignment="exactUnique",
            mappedLemma="word0",
            mappedPOS="noun",
        )
        proxy_reference["referenceOutputSHA256"] = digest({
            key: value for key, value in proxy_reference.items() if key != "referenceOutputSHA256"
        })
        validate_reference_output(proxy_reference, frame)
        proxy_report = build_automated_report(frame, design, proxy_reference, runs, pre)
        assert proxy_report["machineReferenceProxyDiagnostics"]["A-requested"]["proxyOutcomeCounts"] == {
            "absent": 1
        }
        archive = directory / "archive.json"
        archive.write_text("{}\n")
        seal = build_probability_audit_label_output_seal(
            parent=pre,
            frame=frame,
            design=design,
            run_manifest=runs,
            human_log=human_log,
            reference_output=reference,
            reference_configuration_path=reference_config,
            archive_manifest_path=archive,
        )
        validate_certificate(seal, phase="labelOutputSeal", parent=pre)
        validate_sealed_analysis_inputs(
            frame, design, runs, reference, human_log, pre, seal,
            reference_config, archive, ROOT,
        )
        wrong_schedule = copy.deepcopy(runs)
        wrong_schedule["role"] = "confirmatory"
        wrong_schedule["scheduledRunManifestSHA256"] = digest({
            key: value for key, value in wrong_schedule.items()
            if key != "scheduledRunManifestSHA256"
        })
        expect_error(
            lambda: build_probability_audit_label_output_seal(
                parent=pre, frame=frame, design=design, run_manifest=wrong_schedule,
                human_log=human_log, reference_output=reference,
                reference_configuration_path=reference_config, archive_manifest_path=archive,
            ),
            "frame/role differs",
        )
        wrong_frame_schedule = copy.deepcopy(runs)
        wrong_frame_schedule["frameSHA256"] = "f" * 64
        wrong_frame_schedule["scheduledRunManifestSHA256"] = digest({
            key: value for key, value in wrong_frame_schedule.items()
            if key != "scheduledRunManifestSHA256"
        })
        expect_error(
            lambda: build_probability_audit_label_output_seal(
                parent=pre, frame=frame, design=design, run_manifest=wrong_frame_schedule,
                human_log=human_log, reference_output=reference,
                reference_configuration_path=reference_config, archive_manifest_path=archive,
            ),
            "frame/role differs",
        )
        wrong_reference = copy.deepcopy(reference)
        wrong_reference["configurations"]["en"]["package"] = "substitute-model"
        wrong_reference["referenceOutputSHA256"] = digest({
            key: value for key, value in wrong_reference.items()
            if key != "referenceOutputSHA256"
        })
        expect_error(
            lambda: build_probability_audit_label_output_seal(
                parent=pre, frame=frame, design=design, run_manifest=runs,
                human_log=human_log, reference_output=wrong_reference,
                reference_configuration_path=reference_config, archive_manifest_path=archive,
            ),
            "configurations differ",
        )
        substitute_config = directory / "substitute-reference-config.json"
        substitute_config.write_text(json.dumps(frozen_configurations, sort_keys=True) + "\n")
        expect_error(
            lambda: build_probability_audit_label_output_seal(
                parent=pre, frame=frame, design=design, run_manifest=runs,
                human_log=human_log, reference_output=reference,
                reference_configuration_path=substitute_config, archive_manifest_path=archive,
            ),
            "reference configuration differs",
        )

        changed_manifest = copy.deepcopy(runs)
        changed_manifest["custodyNote"] = "another-output"
        changed_manifest["scheduledRunManifestSHA256"] = digest({
            key: value for key, value in changed_manifest.items()
            if key != "scheduledRunManifestSHA256"
        })
        expect_error(
            lambda: validate_sealed_analysis_inputs(
                frame, design, changed_manifest, reference, human_log, pre, seal,
                reference_config, archive, ROOT,
            ),
            "scheduled outputs differ",
        )
        changed_human = copy.deepcopy(human_log)
        changed_human["custodyNote"] = "different-review-log"
        changed_human["humanLabelLogSHA256"] = digest({
            key: value for key, value in changed_human.items()
            if key != "humanLabelLogSHA256"
        })
        expect_error(
            lambda: validate_sealed_analysis_inputs(
                frame, design, runs, reference, changed_human, pre, seal,
                reference_config, archive, ROOT,
            ),
            "human-label records differ",
        )
        corrupt_seal = copy.deepcopy(seal)
        corrupt_seal["certificateSHA256"] = "f" * 64
        expect_error(
            lambda: validate_sealed_analysis_inputs(
                frame, design, runs, reference, human_log, pre, corrupt_seal,
                reference_config, archive, ROOT,
            ),
            "modified after identity",
        )
        forged_confirmatory = copy.deepcopy(seal)
        forged_confirmatory["purpose"] = "confirmatoryReleaseEvaluation"
        forged_confirmatory["certificateSHA256"] = digest({
            key: value for key, value in forged_confirmatory.items()
            if key != "certificateSHA256"
        })
        expect_error(
            lambda: validate_sealed_analysis_inputs(
                frame, design, runs, reference, human_log, pre, forged_confirmatory,
                reference_config, archive, ROOT,
            ),
            "changed frozen purpose",
        )
        unauthorized_parent = copy.deepcopy(pre)
        unauthorized_parent["actionAuthorization"].remove("analysis")
        unauthorized_parent["certificateSHA256"] = digest({
            key: value for key, value in unauthorized_parent.items()
            if key != "certificateSHA256"
        })
        unauthorized_seal = copy.deepcopy(seal)
        unauthorized_seal["preOutputSHA256"] = certificate_identity(unauthorized_parent)
        unauthorized_seal["certificateSHA256"] = digest({
            key: value for key, value in unauthorized_seal.items()
            if key != "certificateSHA256"
        })
        expect_error(
            lambda: validate_sealed_analysis_inputs(
                frame, design, runs, reference, human_log, unauthorized_parent, unauthorized_seal,
                reference_config, archive, ROOT,
            ),
            "does not authorize correctness analysis",
        )
        forged_harness_parent = copy.deepcopy(pre)
        forged_harness_parent["harnessSHA256"] = "f" * 64
        forged_harness_parent["certificateSHA256"] = digest({
            key: value for key, value in forged_harness_parent.items()
            if key != "certificateSHA256"
        })
        forged_harness_seal = copy.deepcopy(seal)
        forged_harness_seal["harnessSHA256"] = "f" * 64
        forged_harness_seal["preOutputSHA256"] = certificate_identity(forged_harness_parent)
        forged_harness_seal["certificateSHA256"] = digest({
            key: value for key, value in forged_harness_seal.items()
            if key != "certificateSHA256"
        })
        expect_error(
            lambda: validate_sealed_analysis_inputs(
                frame, design, runs, reference, human_log, forged_harness_parent, forged_harness_seal,
                reference_config, archive, ROOT,
            ),
            "analysis executable differs",
        )

        inputs = {
            "frame": frame,
            "design": design,
            "exports": runs,
            "reference": reference,
            "human-log": human_log,
            "lambdas": design["registeredLambdas"],
            "pre-output-certificate": pre,
            "label-output-seal": seal,
        }
        analysis_args = [sys.executable, str(ROOT / "scripts/analyze_representative_book_probability_audit.py")]
        for name, value in inputs.items():
            input_path = directory / f"analysis-{name}.json"
            input_path.write_text(json.dumps(value))
            analysis_args.extend((f"--{name}", str(input_path)))
        analysis_output = directory / "sealed-analysis.json"
        analysis_args.extend(("--reference-configuration", str(reference_config),
                              "--archive-manifest", str(archive), "--output", str(analysis_output)))
        subprocess.run(analysis_args, cwd=ROOT, check=True, capture_output=True, text=True)
        evidence_report = json.loads(analysis_output.read_text())
        assert evidence_report["evidenceMaturity"] == "sealedDevelopment"
        assert evidence_report["labelOutputSealSHA256"] == certificate_identity(seal)

        no_parent_args = analysis_args[:]
        parent_flag = no_parent_args.index("--pre-output-certificate")
        del no_parent_args[parent_flag:parent_flag + 2]
        missing_parent = subprocess.run(no_parent_args, cwd=ROOT, capture_output=True, text=True)
        assert missing_parent.returncode != 0
        assert "sealed analysis requires --pre-output-certificate" in missing_parent.stderr

        forged_seal_path = directory / "analysis-forged-seal.json"
        forged_seal_path.write_text(json.dumps(forged_confirmatory))
        forged_args = analysis_args[:]
        seal_index = forged_args.index("--label-output-seal")
        forged_args[seal_index + 1] = str(forged_seal_path)
        forged = subprocess.run(forged_args, cwd=ROOT, capture_output=True, text=True)
        assert forged.returncode != 0
        assert "changed frozen purpose" in forged.stderr
        evidence = {
            "schemaVersion": 1,
            "evidenceRoute": "probabilityAudit",
            "estimand": "fixedFrameEqualWorkYieldDelta",
            "method": "bonferroni-joint-coefficient-residual-cp-v1",
            "status": "inconclusive",
            "frameSHA256": frame["frameSHA256"],
            "auditDesignSHA256": design["auditDesignSHA256"],
            "referenceOutputSHA256": reference["referenceOutputSHA256"],
            "labelOutputSealSHA256": certificate_identity(seal),
            "requiredLegacyReleaseGates": "notMeasured",
            "releaseDecision": "inconclusive",
        }
        report = aggregate_probability_audit(pre, seal, [evidence])
        assert report["status"] == "inconclusive"
        bad = copy.deepcopy(evidence)
        bad["method"] = "wishful-thinking"
        assert aggregate_probability_audit(pre, seal, [bad])["status"] == "invalid"


def test_conditional_human_reference_comparison() -> None:
    design = {
        "population": [{"itemID": item, "language": "en"} for item in ("a", "b", "c", "d", "e", "f")],
        "reviewOrder": ["a", "b", "c", "d", "e", "f"],
        "multiplicities": {"a": 2, "b": 1, "c": 1, "d": 1, "e": 1, "f": 1},
    }
    reference = {"documents": [{"items": [
        {"itemID": item, "alignment": "exactUnique" if item != "c" else "noReference",
         "mappedLemma": "word", "mappedPOS": "noun"} for item in design["reviewOrder"]
    ]}]}
    log = {"entries": [
        {"itemID": item, "queue": "probability", "pass": "first",
         "action": action, "lemma": lemma, "pos": pos}
        for item, action, lemma, pos in (
            ("a", "approve", "Word", "noun"), ("b", "approve", "word", "verb"),
            ("c", "approve", "word", "noun"), ("d", "invalid", None, None),
            ("e", "cannotJudge", None, None),
        )
    ] + [{"itemID": "f", "queue": "diagnostic", "pass": "first",
          "action": "approve", "lemma": "word", "pos": "noun"}]}
    comparison = human_reference_comparison(design, reference, log)["languages"]
    assert comparison["en"]["uniqueItemDispositionCounts"] == {
        "canonicalMatch": 1, "canonicalMismatch": 1, "approvedWithoutExactReference": 1,
        "acceptedInvalid": 1, "cannotJudge": 1, "unresolvedOrAbsent": 1,
    }
    assert comparison["en"]["drawSlotDispositionCounts"]["canonicalMatch"] == 2
    assert comparison["en"]["comparableApprovedUniqueItems"] == 2
    assert comparison["en"]["conditionalCanonicalAgreementRate"] == 0.5
    assert comparison["de"]["conditionalCanonicalAgreementRate"] is None


def main() -> int:
    test_identity_and_frame()
    test_physical_sample_bundle_validation()
    test_equal_work_design()
    test_independent_probability_enumeration()
    test_unique_to_absent_analysis_evidence()
    test_resolved_lemma_anchor_group_observation()
    test_development_feasibility_diagnostics()
    test_reference_alignment_and_cache()
    test_offline_reference_rejects_model_drift_before_reusing_cache()
    test_exact_binomial_bounds()
    test_weighted_region_and_deterministic_outcomes()
    test_conditional_human_reference_comparison()
    test_seeded_synthetic_precision_simulation()
    test_scheduled_output_integrity()
    test_synthetic_binary_proxy_end_to_end()
    test_concurrent_review_state_transactions()
    test_first_pass_assignment_reserve_and_recovery()
    test_first_pass_recovery_uses_durable_acceptance_time()
    test_jsonl_write_completion_and_corrupt_tail_fail_closed()
    test_diagnostic_judgment_ceiling_and_cli()
    test_review_progress()
    test_calibration_transition_and_integrity()
    test_certificates_and_release_isolation()
    print("representative-book probability-audit tests passed")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
