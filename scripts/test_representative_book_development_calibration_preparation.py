#!/usr/bin/env python3
"""Synthetic calibration preparation and guarded development HTTP checks."""
from __future__ import annotations

import copy
import hashlib
import json
import stat
import tempfile
from pathlib import Path
from unittest.mock import patch

import serve_representative_book_probability_audit as server
from build_representative_book_probability_audit import make_design, validate_design
from prepare_representative_book_development_calibration import prepare_package
from representative_book_probability_audit_contract import digest, identity, sha, validate_frame_source_bundles
from test_representative_book_development_audit_inventory import build, fixture, write_json
from test_representative_book_development_audit_preflight import request, running
from test_representative_book_probability_audit import make_frame


def setup(root: Path) -> tuple[dict, dict, dict]:
    data = fixture(root)
    selected = build(root, data)
    frame = make_frame()
    bundles = {}
    for doc in frame["documents"]:
        text = "😀  word0\tword0 e\u0301"
        context = "😀 word0 word0 e\u0301"
        doc["sampledTextSHA256"] = hashlib.sha256(text.encode("utf-8")).hexdigest()
        for ordinal, occurrence in enumerate(doc["occurrences"]):
            position = text.index("word0") if ordinal == 0 else text.rindex("word0")
            occurrence.update({
                "surface": "word0", "utf16Location": len(text[:position].encode("utf-16-le")) // 2,
                "utf16Length": 5, "context": context,
                "contextFingerprint": hashlib.sha256(context.encode("utf-8")).hexdigest(),
            })
            occurrence["itemID"] = identity(occurrence, doc)
        bundle = {
            "schemaVersion": 2, "containsExtractedProse": True,
            "sampledTexts": [text],
            "languageCode": doc["language"], "documentFormat": doc["sourceFormat"],
        }
        bundle.update({key: doc[key] for key in (
            "sourceSHA256", "sampledTextSHA256", "dataRole", "panel",
            "candidateSelectionPolicyVersion", "sourceUnitCount", "sampledUnitNumbers",
        )})
        bundles[doc["documentID"]] = str(write_json(root / f"{doc['documentID']}-bundle.json", bundle))
    write_json(root / "bundle-index.json", bundles)
    frame["frameSHA256"] = digest({key: value for key, value in frame.items() if key != "frameSHA256"})
    validate_frame_source_bundles(frame, bundles)
    original = make_design(frame, seed="synthetic-calibration", quotas={"en": 1, "de": 1})
    write_json(root / "source-frame.json", frame)
    write_json(root / "audit-design.json", original)
    selected["frameSHA256"] = frame["frameSHA256"]
    selected["auditDesignSHA256"] = original["auditDesignSHA256"]

    evidence = root / "independent" / "verification.txt"
    evidence.parent.mkdir()
    evidence.write_text("synthetic independent verification evidence", encoding="utf-8")
    entries = [
        {"itemID": occ["itemID"], "language": doc["language"],
         "lemma": "word", "pos": "noun", "assessorID": "synthetic-assessor",
         "verifierID": "synthetic-verifier", "verificationEvidencePath": str(evidence),
         "verificationEvidenceSHA256": sha(evidence)}
        for doc in frame["documents"] for occ in doc["occurrences"]
    ]
    reference = {
        "schemaVersion": 1, "artifactKind": "independentDiagnosticReference",
        "role": "development", "sourceMethod": "independentHumanAnnotation",
        "frameSHA256": frame["frameSHA256"],
        "rubric": {lang: f"{lang} independent contextual lemma/POS decision procedure, synthetic version one"
                   for lang in ("en", "de")},
        "items": entries,
    }
    return selected, original, reference


def expect_invalid(operation, message: str) -> None:
    try:
        operation()
    except (ValueError, TypeError) as error:
        assert message in str(error), str(error)
    else:
        raise AssertionError(f"expected rejection containing {message}")


def test_preparation_rejects_bad_provenance_and_preserves_draws() -> None:
    with tempfile.TemporaryDirectory() as temporary:
        root = Path(temporary).resolve() / "development"
        _, original, reference = setup(root)
        frame = json.loads((root / "source-frame.json").read_text(encoding="utf-8"))
        path = write_json(root / "independent-diagnostic-reference.json", reference)
        prepared, receipt = prepare_package(frame, original, reference, root, sha(path))
        validate_design(frame, prepared)
        assert len(prepared["diagnosticIDs"]) == 6
        assert set(prepared["diagnosticIDs"]).isdisjoint(original["reviewOrder"])
        assert prepared["draws"] == original["draws"]
        assert prepared["population"] == original["population"]
        assert prepared["multiplicities"] == original["multiplicities"]
        assert prepared["registeredLambdas"] == original["registeredLambdas"]
        assert prepared["reviewBudget"] == original["reviewBudget"]
        assert receipt["authorization"] == "pendingIndependentOperatorApproval"
        assert "lemma" not in json.dumps(receipt)
        assert prepare_package(frame, original, reference, root, sha(path)) == (prepared, receipt)

        altered = copy.deepcopy(reference)
        altered["items"][0]["language"] = "de"
        expect_invalid(lambda: prepare_package(frame, original, altered, root, sha(path)), "frozen language")
        altered = copy.deepcopy(reference)
        altered["items"][0]["verifierID"] = altered["items"][0]["assessorID"]
        expect_invalid(lambda: prepare_package(frame, original, altered, root, sha(path)), "distinct named")
        altered = copy.deepcopy(reference)
        altered["items"][0]["verificationEvidenceSHA256"] = "f" * 64
        expect_invalid(lambda: prepare_package(frame, original, altered, root, sha(path)), "evidence changed")
        altered = copy.deepcopy(reference)
        altered["sourceMethod"] = "modelOutput"
        expect_invalid(lambda: prepare_package(frame, original, altered, root, sha(path)), "independent diagnostic")
        altered = copy.deepcopy(reference)
        altered["items"] = [item for item in altered["items"] if item["language"] == "en"]
        expect_invalid(lambda: prepare_package(frame, original, altered, root, sha(path)), "off-roster reference")
        altered = copy.deepcopy(reference)
        altered["items"][0]["verificationEvidencePath"] = str(root.parent / "outside.json")
        expect_invalid(lambda: prepare_package(frame, original, altered, root, sha(path)), "within the selected")
        original_with_diagnostics = make_design(
            frame, seed=original["seed"], quotas=original["quotas"], diagnostic_ids=[reference["items"][0]["itemID"]]
        )
        expect_invalid(lambda: prepare_package(frame, original_with_diagnostics, reference, root, sha(path)),
                       "unmodified development draw")


def test_browser_preparation_resume_and_immutable_private_files() -> None:
    with tempfile.TemporaryDirectory() as temporary:
        root = Path(temporary).resolve() / "development"
        selected, _, reference = setup(root)
        handler = server.configured_review_handler(private_root=root, campaign_enabled=True)
        token = handler.development_action_token
        with patch.object(server, "build_inventory", return_value=selected), running(handler) as base:
            headers = {"X-Development-Action": token, "Origin": base, "Sec-Fetch-Site": "same-origin"}
            status, _, html = request(base, "/")
            assert status == 200 and "Prepare Calibration Package" in html
            status, _, raw = request(base, "/api/development-prepare-calibration",
                                     method="POST", headers=headers)
            assert status == 422 and str(root) not in raw
            status, _, raw = request(base, "/api/development-start", method="POST", headers=headers)
            assert status == 200 and json.loads(raw)["started"]
            status, _, raw = request(base, "/api/development-prepare-calibration", method="POST")
            assert status == 403 and "same-origin" in raw
            status, _, raw = request(base, "/api/development-prepare-calibration",
                                     method="POST", headers=headers)
            assert status == 409 and "Independent EN/DE" in raw

            write_json(root / "independent-diagnostic-reference.json", reference)
            directory = root / ".development-audit-campaign"
            files = [directory / "calibration-design.json", directory / "calibration-preparation.json"]

            def change_reference_during_preparation(*args):
                result = prepare_package(*args)
                changed = copy.deepcopy(reference)
                changed["rubric"]["de"] += " changed during preparation"
                write_json(root / "independent-diagnostic-reference.json", changed)
                return result

            with patch.object(server, "prepare_package", side_effect=change_reference_during_preparation):
                status, _, raw = request(base, "/api/development-prepare-calibration",
                                         method="POST", headers=headers)
            assert status == 422 and all(not path.exists() for path in files)
            write_json(root / "independent-diagnostic-reference.json", reference)

            status, _, raw = request(base, "/api/development-prepare-calibration",
                                     method="POST", headers=headers)
            receipt = json.loads(raw)
            assert status == 200 and receipt == {
                "prepared": True, "diagnosticCount": 6,
                "stage": "setupPreflight", "authorization": "pendingIndependentOperatorApproval",
            }
            assert "word" not in raw and "assessor" not in raw and str(root) not in raw
            first = [path.read_bytes() for path in files]
            assert all(stat.S_IMODE(path.stat().st_mode) == 0o600 for path in files)
            status, _, raw = request(base, "/api/next?queue=diagnostic")
            assert status == 403 and "authorization" in raw
            status, _, raw = request(base, "/api/development-prepare-calibration",
                                     method="POST", headers=headers)
            assert status == 200 and [path.read_bytes() for path in files] == first

            changed = copy.deepcopy(reference)
            changed["rubric"]["de"] += " changed"
            write_json(root / "independent-diagnostic-reference.json", changed)
            status, _, raw = request(base, "/api/development-prepare-calibration",
                                     method="POST", headers=headers)
            assert status == 422 and "rubric" not in raw
            assert [path.read_bytes() for path in files] == first
            write_json(root / "independent-diagnostic-reference.json", reference)
            files[1].unlink()
            files[1].symlink_to(files[0])
            status, _, raw = request(base, "/api/development-prepare-calibration",
                                     method="POST", headers=headers)
            assert status == 422
            assert files[0].read_bytes() == first[0]

            # A mismatch in the second frozen artifact must prevent an
            # otherwise missing first artifact from being written.
            files[1].unlink()
            files[1].write_text('{"tampered":true}', encoding="utf-8")
            files[0].unlink()
            status, _, raw = request(base, "/api/development-prepare-calibration",
                                     method="POST", headers=headers)
            assert status == 422 and not files[0].exists()
            files[1].write_bytes(first[1])
            status, _, raw = request(base, "/api/development-prepare-calibration",
                                     method="POST", headers=headers)
            assert status == 200 and [path.read_bytes() for path in files] == first


def main() -> None:
    test_preparation_rejects_bad_provenance_and_preserves_draws()
    test_browser_preparation_resume_and_immutable_private_files()
    print("development calibration preparation synthetic/HTTP checks passed")


if __name__ == "__main__":
    main()
