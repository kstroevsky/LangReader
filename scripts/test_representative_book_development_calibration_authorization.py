#!/usr/bin/env python3
"""Synthetic signed-authorization, frozen receipt, and HTTP boundary regression."""
from __future__ import annotations

import copy
import io
import json
import stat
import subprocess
import sys
import tempfile
from concurrent.futures import ThreadPoolExecutor
from contextlib import redirect_stdout
from pathlib import Path
from unittest.mock import patch

import serve_representative_book_probability_audit as server
import verify_representative_book_development_calibration_authorization as authorization_verifier
from representative_book_probability_audit_contract import sha
from test_representative_book_development_audit_inventory import write_json
from test_representative_book_development_audit_preflight import request, running
from test_representative_book_development_calibration_preparation import expect_invalid, setup


def generate_key_pair(directory: Path) -> tuple[Path, Path]:
    private_key = directory / "synthetic-signing-key.pem"
    public_key = directory / "synthetic-verifier-key.pem"
    subprocess.run(["openssl", "genpkey", "-algorithm", "ED25519", "-out", str(private_key)],
                   check=True, capture_output=True)
    subprocess.run(["openssl", "pkey", "-in", str(private_key), "-pubout", "-out", str(public_key)],
                   check=True, capture_output=True)
    return private_key, public_key


def signed_artifacts(root: Path, private_key: Path) -> tuple[dict, Path, Path]:
    directory = root / ".development-audit-campaign"
    campaign = json.loads((directory / "campaign.json").read_text(encoding="utf-8"))
    preparation = json.loads((directory / "calibration-preparation.json").read_text(encoding="utf-8"))
    operator_evidence = root / "independent" / "operator-approval.txt"
    verifier_evidence = root / "independent" / "verifier-approval.txt"
    operator_evidence.parent.mkdir(exist_ok=True)
    operator_evidence.write_text("synthetic operator approved independent calibration", encoding="utf-8")
    verifier_evidence.write_text("synthetic independent verifier approved key and rubric", encoding="utf-8")
    signed = {
        "schemaVersion": 1,
        "artifactKind": "developmentCalibrationAuthorization",
        "role": "development", "action": "humanCalibrationOnly", "decision": "approved",
        "campaignSHA256": campaign["campaignSHA256"],
        "frameSHA256": preparation["frameSHA256"],
        "originalAuditDesignSHA256": preparation["originalAuditDesignSHA256"],
        "calibrationAuditDesignSHA256": preparation["calibrationAuditDesignSHA256"],
        "preparationSHA256": preparation["preparationSHA256"],
        "independentReferenceFileSHA256": preparation["independentReferenceFileSHA256"],
        "rubricSHA256": preparation["rubricSHA256"],
        "operatorID": "synthetic-operator", "independentVerifierID": "synthetic-verifier",
        "operatorEvidencePath": str(operator_evidence), "operatorEvidenceSHA256": sha(operator_evidence),
        "independentVerifierEvidencePath": str(verifier_evidence),
        "independentVerifierEvidenceSHA256": sha(verifier_evidence),
        "timingEstimatorProcedure": "Use observed person-time and the preapproved median estimator.",
        "adjudicationReserveProcedure": "Reserve observed adjudication effort before opening probability tasks.",
        "calibrationReviewers": [
            {"actorID": "synthetic-English-reviewer", "languages": ["en"]},
            {"actorID": "synthetic-German-reviewer", "languages": ["de"]},
        ],
    }
    authorization = root / "calibration-authorization.json"
    signature = root / "calibration-authorization.sig"
    sign(signed, authorization, signature, private_key)
    return signed, authorization, signature


def sign(signed: dict, authorization: Path, signature: Path, private_key: Path) -> None:
    write_json(authorization, signed)
    subprocess.run(["openssl", "pkeyutl", "-sign", "-inkey", str(private_key),
                    "-rawin", "-in", str(authorization), "-out", str(signature)],
                   check=True, capture_output=True)


def test_immutable_authorization_and_cli() -> None:
    with tempfile.TemporaryDirectory() as temporary:
        base = Path(temporary).resolve()
        root = base / "development"
        selected, _, reference = setup(root)
        write_json(root / "independent-diagnostic-reference.json", reference)
        private_key, public_key = generate_key_pair(base)
        with patch.object(server, "build_inventory", return_value=selected):
            expect_invalid(lambda: server.verify_development_calibration_authorization(
                root, root / "missing.json", root / "missing.sig", public_key, sha(public_key)
            ), "start the development campaign")
            server.start_development_campaign(root)
            expect_invalid(lambda: server.verify_development_calibration_authorization(
                root, root / "missing.json", root / "missing.sig", public_key, sha(public_key)
            ), "frozen calibration preparation")
            server.prepare_development_calibration(root)
            signed, authorization, signature = signed_artifacts(root, private_key)
            options = (root, authorization, signature, public_key, sha(public_key))
            result = server.verify_development_calibration_authorization(*options)
            assert result["authorization"] == "independentlyVerifiedCalibrationOnly"
            assert server.verify_development_calibration_authorization(*options) == result
            receipt_path = root / ".development-audit-campaign" / "calibration-authorization-verification.json"
            assert stat.S_IMODE(receipt_path.stat().st_mode) == 0o600
            receipt = json.loads(receipt_path.read_text(encoding="utf-8"))
            assert receipt["verificationSHA256"] == result["verificationSHA256"]
            assert receipt["assignedLanguages"] == ["de", "en"]
            assert "synthetic-operator" not in json.dumps(receipt)
            assert "timingEstimatorProcedure" not in json.dumps(receipt)
            original = receipt_path.read_bytes()

            cli_args = ["server.py", "--development-preflight-root", str(root),
                        "--verify-development-calibration-authorization",
                        "--calibration-authorization", str(authorization),
                        "--calibration-signature", str(signature),
                        "--calibration-verifier-key", str(public_key),
                        "--trusted-calibration-verifier-key-sha256", sha(public_key)]
            with patch.object(sys, "argv", cli_args), redirect_stdout(io.StringIO()) as output:
                assert server.main() == 0
            assert result["verificationSHA256"] in output.getvalue()
            with patch.object(sys, "argv", cli_args[:-2]):
                try:
                    server.main()
                except SystemExit as error:
                    assert error.code == 2
                else:
                    raise AssertionError("CLI accepted verification without a trusted pin")

            handler = server.configured_review_handler(private_root=root, campaign_enabled=True)
            with running(handler) as base_url:
                for endpoint in ("/api/next?queue=diagnostic", "/api/next?queue=probability",
                                 "/api/adjudication-next"):
                    status, _, _ = request(base_url, endpoint)
                    assert status == 403
                for endpoint in ("/api/reviewer", "/api/qualification", "/api/session",
                                 "/api/submit", "/api/adjudicate"):
                    status, _, _ = request(base_url, endpoint, method="POST")
                    assert status == 403

            with ThreadPoolExecutor(max_workers=3) as executor:
                assert list(executor.map(lambda _: server.verify_development_calibration_authorization(*options),
                                         range(3))) == [result] * 3
            assert receipt_path.read_bytes() == original

            expect_invalid(lambda: server.verify_development_calibration_authorization(
                root, authorization, signature, public_key, "f" * 64
            ), "externally pinned")
            # Reseal a valid but changed approval. Frozen authorization cannot be replaced.
            changed = copy.deepcopy(signed)
            changed["timingEstimatorProcedure"] += " Additional signed detail."
            sign(changed, authorization, signature, private_key)
            expect_invalid(lambda: server.verify_development_calibration_authorization(*options),
                           "frozen calibration authorization changed")
            sign(signed, authorization, signature, private_key)
            assert server.verify_development_calibration_authorization(*options) == result

            edited_reference = copy.deepcopy(reference)
            edited_reference["rubric"]["en"] += " changed"
            write_json(root / "independent-diagnostic-reference.json", edited_reference)
            expect_invalid(lambda: server.verify_development_calibration_authorization(*options),
                           "frozen calibration preparation")
            write_json(root / "independent-diagnostic-reference.json", reference)
            assert receipt_path.read_bytes() == original

            # A symlink must not replace an already frozen receipt.
            external_receipt = base / "external-receipt.json"
            external_receipt.write_bytes(original)
            receipt_path.unlink()
            receipt_path.symlink_to(external_receipt)
            expect_invalid(lambda: server.verify_development_calibration_authorization(*options),
                           "frozen calibration authorization changed")
            assert external_receipt.read_bytes() == original


def test_authorization_locator_and_signed_procedure_reverification() -> None:
    with tempfile.TemporaryDirectory() as temporary:
        base = Path(temporary).resolve()
        root = base / "development"
        inventory, _, reference = setup(root)
        write_json(root / "independent-diagnostic-reference.json", reference)
        private_key, public_key = generate_key_pair(base)
        with patch.object(server, "build_inventory", return_value=inventory):
            server.start_development_campaign(root)
            server.prepare_development_calibration(root)
            signed, authorization, signature = signed_artifacts(root, private_key)
            options = (root, authorization, signature, public_key, sha(public_key))
            receipt = server.verify_development_calibration_authorization(*options)
            locator_path = root / ".development-audit-campaign" / "calibration-authorization-locator.json"
            assert stat.S_IMODE(locator_path.stat().st_mode) == 0o600
            original_locator = locator_path.read_bytes()
            procedures = server.verified_development_calibration_procedures(root)
            assert procedures == {
                "timingEstimatorProcedure": signed["timingEstimatorProcedure"],
                "adjudicationReserveProcedure": signed["adjudicationReserveProcedure"],
                "authorizationVerificationSHA256": receipt["verificationSHA256"],
            }

            signature_bytes = signature.read_bytes()
            signature.write_bytes(b"invalid")
            expect_invalid(lambda: server.verified_development_calibration_procedures(root),
                           "signature is invalid")
            signature.write_bytes(signature_bytes)

            key_bytes = public_key.read_bytes()
            public_key.write_bytes(key_bytes + b"tampered")
            expect_invalid(lambda: server.verified_development_calibration_procedures(root),
                           "externally pinned")
            public_key.write_bytes(key_bytes)

            altered = dict(signed)
            altered["timingEstimatorProcedure"] += " Changed after verification."
            sign(altered, authorization, signature, private_key)
            expect_invalid(lambda: server.verified_development_calibration_procedures(root),
                           "differs from verified approval")
            sign(signed, authorization, signature, private_key)

            locator = json.loads(original_locator)
            locator["verifierKeyPath"] = str(private_key)
            write_json(locator_path, locator)
            expect_invalid(lambda: server.verified_development_calibration_procedures(root),
                           "locator failed integrity validation")
            locator_path.write_bytes(original_locator)
            locator_path.chmod(0o644)
            expect_invalid(lambda: server.verified_development_calibration_procedures(root),
                           "missing or unsafe")
            locator_path.chmod(0o600)
            assert server.verified_development_calibration_procedures(root) == procedures
            locator_path.unlink()
            expect_invalid(lambda: server.verified_development_calibration_procedures(root),
                           "missing or unsafe")


def test_signature_actor_and_evidence_boundaries() -> None:
    with tempfile.TemporaryDirectory() as temporary:
        base = Path(temporary).resolve()
        root = base / "development"
        selected, _, reference = setup(root)
        write_json(root / "independent-diagnostic-reference.json", reference)
        private_key, public_key = generate_key_pair(base)
        with patch.object(server, "build_inventory", return_value=selected):
            server.start_development_campaign(root)
            server.prepare_development_calibration(root)
            signed, authorization, signature = signed_artifacts(root, private_key)
            options = (root, authorization, signature, public_key, sha(public_key))

            def rejected(changes: dict, message: str) -> None:
                invalid = copy.deepcopy(signed)
                invalid.update(changes)
                sign(invalid, authorization, signature, private_key)
                expect_invalid(lambda: server.verify_development_calibration_authorization(*options), message)

            rejected({"action": "humanProbabilityReview"}, "identity mismatch: action")
            rejected({"campaignSHA256": "a" * 64}, "identity mismatch: campaignSHA256")
            rejected({"calibrationAuditDesignSHA256": "b" * 64},
                     "identity mismatch: calibrationAuditDesignSHA256")
            rejected({"rubricSHA256": "c" * 64}, "identity mismatch: rubricSHA256")
            rejected({"operatorID": signed["independentVerifierID"]}, "distinct named")
            rejected({"calibrationReviewers": [{"actorID": signed["operatorID"],
                                                  "languages": ["en", "de"]}]},
                     "invalid reviewer")
            rejected({"calibrationReviewers": [{"actorID": "synthetic-EN", "languages": ["en"]}]},
                     "cover English and German")
            rejected({"calibrationReviewers": [{"actorID": "synthetic", "languages": [["en"]]}]},
                     "invalid reviewer")
            rejected({"operatorEvidenceSHA256": "e" * 64}, "evidence changed")
            rejected({"adjudicationReserveProcedure": "unclear"}, "documented")
            sign(signed, authorization, signature, private_key)
            signature.write_bytes(b"invalid")
            expect_invalid(lambda: server.verify_development_calibration_authorization(*options),
                           "signature is invalid")
            sign(signed, authorization, signature, private_key)

            link = root / "linked.sig"
            link.symlink_to(signature)
            expect_invalid(lambda: server.verify_development_calibration_authorization(
                root, authorization, link, public_key, sha(public_key)
            ), "symlink")
            key_link = base / "linked-verifier-key.pem"
            key_link.symlink_to(public_key)
            expect_invalid(lambda: server.verify_development_calibration_authorization(
                root, authorization, signature, key_link, sha(public_key)
            ), "externally pinned")
            outside = base / "outside-auth.json"
            write_json(outside, signed)
            expect_invalid(lambda: server.verify_development_calibration_authorization(
                root, outside, signature, public_key, sha(public_key)
            ), "private development root")

            real_run = subprocess.run
            operator_evidence = Path(signed["operatorEvidencePath"])
            original_operator_evidence = operator_evidence.read_bytes()

            def mutate_operator_evidence(*args, **kwargs):
                completed = real_run(*args, **kwargs)
                operator_evidence.write_text("changed during OpenSSL verification", encoding="utf-8")
                return completed

            with patch.object(authorization_verifier.subprocess, "run",
                              side_effect=mutate_operator_evidence):
                expect_invalid(lambda: server.verify_development_calibration_authorization(*options),
                               "evidence changed during verification")
            operator_evidence.write_bytes(original_operator_evidence)

            reference_evidence = Path(reference["items"][0]["verificationEvidencePath"])
            original_reference_evidence = reference_evidence.read_bytes()

            def mutate_reference_evidence(*args, **kwargs):
                completed = real_run(*args, **kwargs)
                reference_evidence.write_text("changed during OpenSSL verification", encoding="utf-8")
                return completed

            with patch.object(authorization_verifier.subprocess, "run",
                              side_effect=mutate_reference_evidence):
                expect_invalid(lambda: server.verify_development_calibration_authorization(*options),
                               "independent reference verification evidence changed")
            reference_evidence.write_bytes(original_reference_evidence)

            source_frame = root / "source-frame.json"
            original_frame_bytes = source_frame.read_bytes()

            def mutate_frame(*args, **kwargs):
                completed = real_run(*args, **kwargs)
                source_frame.write_bytes(original_frame_bytes + b" \n")
                return completed

            with patch.object(authorization_verifier.subprocess, "run",
                              side_effect=mutate_frame):
                expect_invalid(lambda: server.verify_development_calibration_authorization(*options),
                               "development calibration inputs changed during authorization")
            source_frame.write_bytes(original_frame_bytes)

            verifier_evidence = Path(signed["independentVerifierEvidencePath"])
            verifier_evidence.write_text("tampered", encoding="utf-8")
            expect_invalid(lambda: server.verify_development_calibration_authorization(*options),
                           "evidence changed")
            assert not (root / ".development-audit-campaign" /
                        "calibration-authorization-verification.json").exists()


def main() -> None:
    test_immutable_authorization_and_cli()
    test_authorization_locator_and_signed_procedure_reverification()
    test_signature_actor_and_evidence_boundaries()
    print("development signed calibration authorization synthetic/HTTP checks passed")


if __name__ == "__main__":
    main()
