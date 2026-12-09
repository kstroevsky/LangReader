#!/usr/bin/env python3
"""Synthetic signed probability admission and durable evidence regressions."""
from __future__ import annotations

import copy
import io
import json
import os
import sys
import tempfile
from concurrent.futures import ThreadPoolExecutor
from contextlib import redirect_stderr, redirect_stdout
from pathlib import Path
from unittest.mock import patch

import serve_representative_book_probability_audit as server
from representative_book_probability_audit_contract import digest, sha
from test_representative_book_development_calibration_authorization import generate_key_pair, sign
from test_representative_book_development_calibration_preparation import expect_invalid
from verify_representative_book_development_probability_authorization import (
    qualified_staff, verify_probability_authorization,
)


def test_signed_admission() -> None:
    with tempfile.TemporaryDirectory() as temporary:
        base = Path(temporary).resolve()
        root = base / "development"
        regeneration = server.development_campaign_dir(root) / "regeneration"
        regeneration.mkdir(parents=True)
        private_key, key = generate_key_pair(base)
        assignments = [
            {"actorID": f"{language}-{role}", "language": language, "role": role}
            for language in ("en", "de") for role in ("first", "second", "adjudicator")
        ]
        calibration = {"independentVerifierID": "verifier", "calibrationReviewers": [
            {"actorID": row["actorID"], "languages": [row["language"]]} for row in assignments
        ]}
        source = {
            "reviewers": [{"reviewerID": row["actorID"], "proficiencyLanguage": row["language"]}
                          for row in assignments],
            "qualifications": [{"reviewerID": row["actorID"], "language": row["language"],
                                "status": "qualified", "qualificationSHA256": digest(row),
                                "independentVerification": {"verifierID": "verifier"}}
                               for row in assignments],
        }
        staff = qualified_staff(calibration, source)
        assert len(staff) == 6
        changed = copy.deepcopy(source)
        changed["qualifications"][0]["independentVerification"]["verifierID"] = "other"
        expect_invalid(lambda: qualified_staff(calibration, changed), "qualification differs")
        changed = copy.deepcopy(source)
        changed["qualifications"].pop()
        expect_invalid(lambda: qualified_staff(calibration, changed), "incomplete qualification")
        changed = copy.deepcopy(source)
        changed["qualifications"][0]["status"] = "exploratory"
        assert len(qualified_staff(calibration, changed)) == 5

        proposal = {"schemaVersion": 1, "artifactKind": "developmentProbabilityAdmissionProposal",
                    "role": "development", "action": "humanProbabilityReview",
                    "operatorID": "operator", "independentVerifierID": "verifier",
                    "validationOwnerID": "owner", "qualifiedStaff": staff,
                    "trustedVerifierKeySHA256": sha(key), "campaignSHA256": digest("campaign")}
        proposal["proposalSHA256"] = digest(proposal)
        evidence = root / "staffing.txt"
        evidence.write_text("synthetic distinct participants and availability", encoding="utf-8")
        authorization, signature = root / "approval.json", root / "approval.sig"
        signed = {"schemaVersion": 1, "artifactKind": "developmentProbabilityAuthorization",
                  "role": "development", "action": "humanProbabilityReview", "decision": "approved",
                  "proposalSHA256": proposal["proposalSHA256"], "operatorID": "operator",
                  "independentVerifierID": "verifier", "validationOwnerID": "owner",
                  "distinctPeopleAndAvailabilityAttested": True, "assignments": assignments,
                  "staffingEvidencePath": str(evidence), "staffingEvidenceSHA256": sha(evidence)}

        def verify(candidate: dict = proposal) -> dict:
            return verify_probability_authorization(root, candidate, authorization, signature, key)

        sign(signed, authorization, signature, private_key)
        receipt = verify()
        assert receipt["assignments"] == assignments
        assert receipt["verificationSHA256"] == digest({
            field: value for field, value in receipt.items() if field != "verificationSHA256"
        })
        assert verify() == receipt
        for field, value, error in (
            ("action", "humanCalibrationOnly", "action"),
            ("role", "confirmatory", "role"),
            ("operatorID", "other", "operatorID"),
            ("independentVerifierID", "other", "independentVerifierID"),
            ("validationOwnerID", "other", "validationOwnerID"),
            ("proposalSHA256", digest("other campaign"), "proposalSHA256"),
            ("distinctPeopleAndAvailabilityAttested", 1, "distinctPeopleAndAvailabilityAttested"),
            ("assignments", assignments[:-1], "coverage"),
            ("assignments", assignments + [assignments[0]], "distinct qualified"),
            ("assignments", [{**assignments[0], "language": "de"}, *assignments[1:]], "distinct qualified"),
            ("assignments", [{**assignments[0], "actorID": "unqualified"}, *assignments[1:]], "distinct qualified"),
            ("staffingEvidencePath", str(base / "outside"), "selected private development root"),
        ):
            sign({**signed, field: value}, authorization, signature, private_key)
            expect_invalid(verify, error)
        sign(signed, authorization, signature, private_key)
        corrupted = copy.deepcopy(proposal)
        corrupted["campaignSHA256"] = digest("other campaign")
        expect_invalid(lambda: verify(corrupted), "integrity")
        # An actor exposed to machine diagnostics cannot take a blind review role.
        changed_proposal = {**proposal, "validationOwnerID": assignments[0]["actorID"]}
        changed_proposal.pop("proposalSHA256")
        changed_proposal["proposalSHA256"] = digest(changed_proposal)
        sign({**signed, "proposalSHA256": changed_proposal["proposalSHA256"],
              "validationOwnerID": changed_proposal["validationOwnerID"]}, authorization, signature, private_key)
        expect_invalid(lambda: verify(changed_proposal), "distinct qualified")
        sign(signed, authorization, signature, private_key)
        valid_signature = signature.read_bytes()
        signature.write_bytes(b"invalid")
        expect_invalid(verify, "signature is invalid")
        signature.write_bytes(valid_signature)
        evidence_bytes = evidence.read_bytes()
        evidence.write_bytes(b"changed")
        expect_invalid(verify, "staffing evidence changed")
        evidence.write_bytes(evidence_bytes)
        duplicate = root / "hardlink.txt"
        os.link(evidence, duplicate)
        expect_invalid(verify, "staffing evidence changed")
        duplicate.unlink()

        # Isolate persistence from scientific package validation; signatures remain real.
        signoff, signoff_signature = regeneration / "fidelity.json", regeneration / "fidelity.sig"
        signoff.write_text("synthetic fixture", encoding="utf-8")
        signoff_signature.write_bytes(b"synthetic fixture")
        options = (root, signoff, signoff_signature, authorization, signature)
        with patch.object(server, "_development_probability_proposal_locked", return_value=(proposal, key)):
            expect_invalid(lambda: server.current_development_probability_admission(root), "missing or unsafe")
            expect_invalid(lambda: server.issue_development_probability_actor_session(root, "en-first", "first", "en"),
                           "missing or unsafe")
            admission = server.admit_development_probability(*options)
            exercise_probability_sessions(root, admission)
            assert server.admit_development_probability(*options) == admission
            assert server.current_development_probability_admission(root) == admission
            path = server.development_campaign_dir(root) / "probability-admission.json"
            assert path.stat().st_mode & 0o777 == 0o600
            original = path.read_bytes()
            alias = root / "admission-alias.json"
            os.link(path, alias)
            expect_invalid(lambda: server.admit_development_probability(*options), "unsafe")
            expect_invalid(lambda: server.current_development_probability_admission(root), "unsafe")
            alias.unlink()
            sign({**signed, "assignments": list(reversed(assignments))}, authorization, signature, private_key)
            expect_invalid(lambda: server.admit_development_probability(*options), "conflicts")
            expect_invalid(lambda: server.current_development_probability_admission(root), "differs")
            assert path.read_bytes() == original
            sign(signed, authorization, signature, private_key)
            assert server.current_development_probability_admission(root) == admission
            malformed = json.loads(original)
            malformed["evidencePaths"] = {}
            path.write_text(json.dumps(malformed), encoding="utf-8")
            expect_invalid(lambda: server.current_development_probability_admission(root), "invalid evidence locators")


def exercise_probability_sessions(root: Path, admission: dict) -> None:
    def issue(actor="en-first", role="first", language="en", lifetime=900):
        return server.issue_development_probability_actor_session(
            root, actor, role, language, lifetime_seconds=lifetime,
        )

    def lookup(token):
        return server.development_probability_actor_session(root, token)

    path = server.development_campaign_dir(root) / "probability-actor-sessions.json"
    for actor, role, language in (("en-first", "second", "en"), ("en-first", "first", "de"),
                                  ("operator", "first", "en"), ("verifier", "first", "en"),
                                  ("owner", "adjudicator", "en"), ("unknown", "first", "en")):
        expect_invalid(lambda: issue(actor, role, language), "was not assigned")
    for lifetime in (0, 3601, True):
        expect_invalid(lambda: issue(lifetime=lifetime), "lifetime")
    assert not path.exists()
    with ThreadPoolExecutor(max_workers=3) as workers:
        tokens = list(workers.map(lambda row: issue(row["actorID"], row["role"], row["language"]),
                                 admission["verification"]["assignments"]))
    assert len(set(tokens)) == 6
    en_first_token = next(token for token, row in zip(tokens, admission["verification"]["assignments"])
                          if row["actorID"] == "en-first")
    saved = path.read_bytes()
    records = json.loads(saved)
    assert path.stat().st_mode & 0o777 == 0o600 and len(records) == 6
    assert all(token.encode() not in saved for token in tokens)
    for token, row in zip(tokens, admission["verification"]["assignments"]):
        actor = lookup(token)
        assert actor == {**row, "expiresAtEpoch": actor["expiresAtEpoch"]}
        with patch.object(server.time, "time", return_value=actor["expiresAtEpoch"]):
            assert lookup(token) is None
    actor = lookup(en_first_token)
    expires = actor["expiresAtEpoch"]
    with patch.object(server.time, "time", side_effect=[expires - 1, expires]):
        with patch.object(server, "_current_development_probability_admission_locked", return_value=admission):
            assert lookup(en_first_token) is None
    assert lookup("not-a-credential") is None
    assert lookup("x" * 43) is None
    # Scope tampering must fail even when a local writer recomputes the record digest.
    for field, value in (("role", "second"), ("language", "de"),
                         ("admissionSHA256", digest("another admission")),
                         ("campaignSHA256", digest("another campaign"))):
        changed = copy.deepcopy(records)
        row = next(row for row in changed if row["actorID"] == "en-first")
        row[field] = value
        row.pop("sessionRecordSHA256")
        row["sessionRecordSHA256"] = digest(row)
        path.write_text(json.dumps(changed), encoding="utf-8")
        assert lookup(en_first_token) is None
    path.write_bytes(saved)
    changed = copy.deepcopy(records)
    next(row for row in changed if row["actorID"] == "en-first")["role"] = "operator"
    path.write_text(json.dumps(changed), encoding="utf-8")
    expect_invalid(lambda: lookup(en_first_token), "failed integrity validation")
    expect_invalid(issue, "failed integrity validation")
    path.write_bytes(saved)
    alias = root / "session-alias.json"
    os.link(path, alias)
    expect_invalid(issue, "unsafe")
    expect_invalid(lambda: lookup(en_first_token), "unsafe")
    alias.unlink()
    path.chmod(0o644)
    expect_invalid(issue, "unsafe")
    expect_invalid(lambda: lookup(en_first_token), "unsafe")
    path.chmod(0o600)
    path.rename(alias)
    path.symlink_to(alias)
    expect_invalid(issue, "unsafe")
    expect_invalid(lambda: lookup(en_first_token), "unsafe")
    path.unlink()
    alias.rename(path)
    assert lookup(en_first_token)["actorID"] == "en-first"
    # A copied session journal cannot authenticate in a different campaign.
    other = root / "another-campaign"
    other_directory = server.development_campaign_dir(other)
    other_directory.mkdir(parents=True)
    other_path = other_directory / path.name
    other_path.write_bytes(saved)
    other_path.chmod(0o600)
    expect_invalid(lambda: server.development_probability_actor_session(other, en_first_token), "missing or unsafe")


def test_probability_cli_rejects_incompatible_arguments() -> None:
    with tempfile.TemporaryDirectory() as temporary:
        base = Path(temporary).resolve()
        root = base / "development"
        root.mkdir()
        confirmatory = base / "confirmatory"
        confirmatory.mkdir()
        alias = base / "alias"
        alias.symlink_to(root, target_is_directory=True)
        selected = ["--development-preflight-root", str(root)]
        fidelity = ["--development-fidelity-signoff", "signoff.json",
                    "--development-fidelity-signature", "signoff.sig"]
        approval = ["--probability-authorization", "approval.json",
                    "--probability-signature", "approval.sig"]
        export = ["--export-development-probability-proposal"]
        admit = ["--admit-development-probability"]
        session = ["--issue-development-probability-actor-session"]
        actor = ["--actor-id", "en-first", "--actor-role", "first", "--actor-language", "en"]
        for options, error in (
            (session + actor, "require --development-preflight-root"),
            (selected + session + actor[:-2], "probability actor session requires"),
            (selected + session + ["--actor-id", "operator", "--actor-role", "operator", "--actor-language", "en"], "probability actor session requires"),
            (selected + session + actor + ["--actor-authorization", "unused"], "probability actor session requires"),
            (selected + session + actor + ["--development-campaign"], "probability actor session requires"),
            (selected + session + actor + ["--issue-development-actor-session"], "probability actor session requires"),
            (selected + session + actor + fidelity, "require a development probability operation"),
            (selected + session + actor + export + fidelity, "required signed evidence"),
            (export + fidelity, "required signed evidence"),
            (selected + export + admit + fidelity + approval, "required signed evidence"),
            (selected + export + fidelity[:2], "required signed evidence"),
            (selected + admit + fidelity + approval[:2], "required signed evidence"),
            (selected + export + fidelity + approval, "required signed evidence"),
            (selected + fidelity, "require a development probability operation"),
            (selected + export + fidelity + ["--development-campaign"], "required signed evidence"),
            (selected + export + fidelity + ["--issue-development-actor-session"], "required signed evidence"),
            (selected + export + fidelity + ["--verify-development-calibration-authorization"], "required signed evidence"),
            (selected + export + fidelity + ["--state-dir", "legacy"], "cannot be combined"),
            (selected + export + fidelity + ["--actor-id", "legacy"], "actor session inputs"),
            (selected + export + fidelity + ["--calibration-authority", "unused"], "unrecognized arguments"),
            (selected + export + fidelity + ["--calibration-authorization", "unused"], "signed calibration inputs"),
            (["--development-preflight-root", str(confirmatory)] + export + fidelity, "existing private development root"),
            (["--development-preflight-root", str(alias)] + export + fidelity, "existing private development root"),
            (["--development-preflight-root", str(base / "missing")] + export + fidelity, "existing private development root"),
        ):
            stderr = io.StringIO()
            stdout = io.StringIO()
            with patch.object(sys, "argv", ["audit", *options]), redirect_stderr(stderr), redirect_stdout(stdout):
                try:
                    server.main()
                except SystemExit as exc:
                    assert exc.code == 2
                else:
                    raise AssertionError(f"unexpected accepted CLI options: {options}")
            assert error in stderr.getvalue(), (options, stderr.getvalue())
            assert not stdout.getvalue()
        assert not (root / ".development-audit-campaign").exists()


if __name__ == "__main__":
    test_signed_admission()
    test_probability_cli_rejects_incompatible_arguments()
    print("development probability admission synthetic checks passed")
