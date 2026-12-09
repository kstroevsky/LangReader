#!/usr/bin/env python3
"""Synthetic signed-session, blind guided calibration and isolation regression checks."""
from __future__ import annotations

import json
import tempfile
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from unittest.mock import patch

import serve_representative_book_probability_audit as server
from representative_book_probability_audit_contract import sha
from test_representative_book_development_audit_inventory import write_json
from test_representative_book_development_audit_preflight import request, running
from test_representative_book_development_calibration_authorization import (
    generate_key_pair,
    signed_artifacts,
)
from test_representative_book_development_calibration_preparation import setup


def test_browser_guided_calibration_and_role_isolation() -> None:
    with tempfile.TemporaryDirectory() as temporary:
        root = Path(temporary).resolve() / "development"
        inventory, _, reference = setup(root)
        reference_path = write_json(root / "independent-diagnostic-reference.json", reference)
        private_key, public_key = generate_key_pair(Path(temporary).resolve())
        with patch.object(server, "build_inventory", return_value=inventory):
            server.start_development_campaign(root)
            server.prepare_development_calibration(root)
            signed, authorization, signature = signed_artifacts(root, private_key)
            server.verify_development_calibration_authorization(
                root, authorization, signature, public_key, sha(public_key)
            )

            def invite(actor_id: str, role: str, language: str | None = None) -> str:
                return server.issue_development_actor_session(
                    root, authorization, actor_id, role, language,
                    signature=signature, verifier_key=public_key,
                    trusted_key_sha256=sha(public_key),
                )

            english = invite("synthetic-English-reviewer", "reviewer", "en")
            german = invite("synthetic-German-reviewer", "reviewer", "de")
            verifier = invite(signed["independentVerifierID"], "verifier")
            operator = invite(signed["operatorID"], "operator")

        path = "/api/development-calibration"
        state_dir = root / ".development-audit-campaign"
        registration = {"ontologyAcknowledged": True, "privacyAcknowledged": True,
                        "languageProficiencyDeclared": True}
        register_en = {**registration, "proficiencyLanguage": "en"}
        register_de = {**registration, "proficiencyLanguage": "de"}

        with running(server.configured_review_handler(private_root=root, campaign_enabled=True)) as base:
            def get(token: str | None, *, origin: str | None = None):
                headers = {"Authorization": f"Bearer {token}"} if token else {}
                if origin:
                    headers["Origin"] = origin
                status, _, payload = request(base, f"{path}/next", headers=headers)
                return status, json.loads(payload)

            def post(token: str | None, operation: str, body: dict | bytes | None = None,
                     *, origin: str | None = None):
                headers = {"Authorization": f"Bearer {token}",
                           "Content-Type": "application/json"} if token else {}
                if origin:
                    headers["Origin"] = origin
                payload = body if isinstance(body, bytes) else json.dumps(body or {}).encode()
                status, _, response = request(base, f"{path}/{operation}",
                                              method="POST", headers=headers, body=payload)
                return status, json.loads(response)

            def verify_next(token: str | None, *, origin: str | None = None):
                headers = {"Authorization": f"Bearer {token}"} if token else {}
                if origin:
                    headers["Origin"] = origin
                status, _, payload = request(base, f"{path}/verify-next", headers=headers)
                return status, json.loads(payload)

            def qualify(token: str | None, body: dict, *, origin: str | None = None):
                return post(token, "qualify", body, origin=origin)

            def attestation(task: dict, assessment: str, reason: str) -> dict:
                return {"reviewerID": task["reviewerID"], "language": task["language"],
                        "rubricSHA256": task["rubricSHA256"],
                        "referenceFileSHA256": task["referenceFileSHA256"],
                        "decisions": [
                            {"itemID": item["itemID"],
                             "submissionSHA256": item["submissionSHA256"],
                             "referenceItemSHA256": item["referenceItemSHA256"],
                             "assessment": assessment, "reason": reason}
                            for item in task["items"] if item["step"] == "scoredCalibration"
                        ], "attested": True}

            status, html = request(base, "/")[0::2]
            assert status == 200 and "calibration-register" in html
            assert "calibration-proficiency" in html and "contextUtf16Location" in html
            assert "calibration-retry" in html and "Option/Alt+Enter to approve" in html
            assert "independent-diagnostic-reference" not in html
            assert "verification-submit" in html and "verification-attested" in html
            assert "synthetic-assessor" not in html and "synthetic-verifier" not in html
            assert get(None)[0] == 401
            assert verify_next(None)[0] == 401
            assert qualify(None, {})[0] == 401
            assert get(english, origin="https://cross-site.example")[0] == 401
            assert verify_next(verifier, origin="https://cross-site.example")[0] == 401
            assert qualify(verifier, {}, origin="https://cross-site.example")[0] == 401
            assert post(None, "register", register_en)[0] == 401
            assert post(english, "register", register_en, origin="https://cross-site.example")[0] == 401
            for token in (english, german, operator):
                assert verify_next(token)[0] == 403
                assert qualify(token, {})[0] == 403
            assert verify_next(verifier)[1]["stage"] == "waitingForDiagnosticResponses"
            for token in (operator, verifier):
                assert get(token) == (200, {"stage": "calibrationInProgress" if token == operator
                                                else "independentVerificationPending", "item": None})
                for operation in ("register", "timer", "submit"):
                    assert post(token, operation)[0] == 403
            assert get(english)[1]["stage"] == "registration"
            assert post(english, "timer", {"action": "start"})[0] == 422
            assert post(english, "register", {"ontologyAcknowledged": True})[0] == 422
            for invalid in (
                {key: value for key, value in register_en.items()
                 if key != "languageProficiencyDeclared"},
                {**register_en, "languageProficiencyDeclared": False},
                {**register_en, "proficiencyLanguage": "de"},
                {**register_en, "privacyAcknowledged": False},
                {**register_en, "ontologyAcknowledged": False},
            ):
                assert post(english, "register", invalid)[0] == 422
            assert not (state_dir / "reviewers.jsonl").exists()
            assert post(english, "register", register_en)[0] == 200
            assert post(english, "register", register_en)[0] == 200
            assert post(english, "register", register_de)[0] == 422
            assert post(german, "register", register_de)[0] == 200
            registrations = server.read_jsonl(state_dir / "reviewers.jsonl")
            assert len(registrations) == 2
            assert all(row["privacyAcknowledged"] is True
                       and row["languageProficiencyDeclared"] is True
                       and row["proficiencyLanguage"] in row["languages"]
                       for row in registrations)

            registration_path = state_dir / "reviewers.jsonl"
            correct_registrations = registration_path.read_bytes()
            altered = [dict(row) for row in registrations]
            for alteration in (
                lambda rows: rows[0].update(languageProficiencyDeclared=False),
                lambda rows: rows[0].pop("privacyAcknowledged"),
                lambda rows: rows[0].update(languages=["de"]),
                lambda rows: rows.append(dict(rows[0])),
            ):
                altered = [dict(row) for row in registrations]
                alteration(altered)
                registration_path.write_text("".join(json.dumps(row) + "\n" for row in altered),
                                             encoding="utf-8")
                assert get(english)[0] == 422
                assert post(english, "register", register_en)[0] == 422
                assert post(english, "timer", {"action": "start"})[0] == 422
                assert post(english, "submit", {"itemID": "other", "action": "approve"})[0] == 422
                assert not (state_dir / "timer-events.jsonl").exists()
                assert not (state_dir / "submissions.jsonl").exists()
            registration_path.write_bytes(correct_registrations)
            assert get(english)[1]["stage"] == "paused"
            assert post(english, "submit", {"itemID": "other", "action": "approve"})[0] == 422

            bundle_path = root / "en-trans-bundle.json"
            original_bundle = bundle_path.read_bytes()
            changed_bundle = json.loads(original_bundle)
            changed_bundle["sampledTexts"][0] += "altered"
            write_json(bundle_path, changed_bundle)
            assert post(english, "timer", {"action": "start"})[0] == 422
            assert not (state_dir / "timer-events.jsonl").exists()
            bundle_path.write_bytes(original_bundle)

            index_path = root / "bundle-index.json"
            original_index_bytes = index_path.read_bytes()
            original_index = json.loads(original_index_bytes)
            write_json(index_path, [])
            assert post(english, "timer", {"action": "start"})[0] == 422
            outside_index = dict(original_index)
            outside_index["en-trans"] = str(Path(temporary) / "outside-bundle.json")
            write_json(index_path, outside_index)
            assert post(english, "timer", {"action": "start"})[0] == 422
            index_path.write_bytes(original_index_bytes)
            index_path.unlink()
            index_path.symlink_to(root / "source-frame.json")
            assert post(english, "timer", {"action": "start"})[0] == 422
            index_path.unlink()
            index_path.write_bytes(original_index_bytes)
            alias_path = root / "linked-bundle.json"
            alias_path.symlink_to(bundle_path)
            write_json(index_path, {**original_index, "en-trans": str(alias_path)})
            assert post(english, "timer", {"action": "start"})[0] == 422
            alias_path.unlink()
            index_path.write_bytes(original_index_bytes)
            assert not (state_dir / "timer-events.jsonl").exists()

            assert post(english, "timer", {"action": "start"})[1]["active"] is True
            assert post(german, "timer", {"action": "start"})[0] == 200
            tutorial = get(english)[1]
            german_item = get(german)[1]
            assert tutorial["stage"] == "exercise" and tutorial["step"] == "tutorial"
            assert tutorial["item"]["language"] == "en"
            assert german_item["item"]["language"] == "de"
            assert german_item["item"]["itemID"] != tutorial["item"]["itemID"]
            for state in (tutorial, german_item):
                item = state["item"]
                assert item["context"].count(item["surface"]) == 2
                location = item["contextUtf16Location"]
                length = item["contextUtf16Length"]
                encoded = item["context"].encode("utf-16-le")
                assert encoded[2 * location:2 * (location + length)].decode("utf-16-le") == item["surface"]
                expected = (item["context"].index("word0") if item["utf16Location"] == 4
                            else item["context"].rindex("word0"))
                assert location == len(item["context"][:expected].encode("utf-16-le")) // 2
            assert "assessorID" not in json.dumps(tutorial)
            assert "verificationEvidencePath" not in json.dumps(tutorial)
            assert "lemma" not in tutorial["item"] and "pos" not in tutorial["item"]

            first = {"itemID": tutorial["item"]["itemID"], "action": "approve",
                     "lemma": "human-word", "pos": "noun", "reason": ""}
            for invalid in (
                {**first, "reviewerID": "synthetic-German-reviewer"},
                {**first, "queue": "probability"},
                {**first, "itemID": german_item["item"]["itemID"]},
            ):
                assert post(english, "submit", invalid)[0] == 422
            assert post(verifier, "submit", first)[0] == 403
            write_json(bundle_path, changed_bundle)
            assert post(english, "submit", first)[0] == 422
            assert not (state_dir / "submissions.jsonl").exists()
            bundle_path.write_bytes(original_bundle)
            with ThreadPoolExecutor(max_workers=4) as workers:
                results = list(workers.map(lambda _: post(english, "submit", first), range(4)))
            assert all(status == 200 and result["accepted"] for status, result in results)
            assert sorted(result["replayed"] for _, result in results) == [False, True, True, True]
            assert len(server.read_jsonl(state_dir / "submissions.jsonl")) == 1
            assert post(english, "submit", {**first, "lemma": "changed"})[0] == 422
            assert get(english)[1]["step"] == "scoredCalibration"

            assert post(english, "timer", {"action": "pause"})[1]["active"] is False
            assert get(english)[1]["stage"] == "paused"
            second = get(english)[1]
            assert second["item"] is None
            assert post(english, "submit", first)[1]["replayed"] is True
            assert post(english, "timer", {"action": "start"})[0] == 200
            for expected in (1, 2):
                current = get(english)[1]
                assert current["completed"] == expected
                assert current["step"] == "scoredCalibration"
                response = {"itemID": current["item"]["itemID"], "action": "cannotJudge",
                            "reason": "synthetic uncertain context"}
                assert post(english, "submit", response)[0] == 200
            assert get(english)[1]["stage"] == "awaitingQualification"
            assert get(english)[1]["completed"] == 3
            verified = verify_next(verifier)[1]
            assert verified["stage"] == "verify" and verified["reviewerID"] == "synthetic-English-reviewer"
            assert len(verified["items"]) == 3 and len(verified["rubric"]) > 0
            assert verified["items"][0]["step"] == "tutorial"
            assert all(item["reference"] == {"lemma": "word", "pos": "noun"}
                       for item in verified["items"])
            assert all(item["source"]["contextUtf16Length"] == 5
                       for item in verified["items"])
            assert "reference" not in json.dumps(get(english)[1])
            rejected = attestation(verified, "notAcceptable", "Cannot judge cannot pass the key")
            assert qualify(verifier, {**rejected, "attested": False})[0] == 422
            assert qualify(verifier, {**rejected, "decisions": rejected["decisions"][:1]})[0] == 422
            assert qualify(verifier, {**rejected, "rubricSHA256": "0" * 64})[0] == 422
            assert qualify(verifier, {**rejected, "decisions": [
                {**rejected["decisions"][0], "submissionSHA256": "0" * 64},
                rejected["decisions"][1]]})[0] == 422
            assert qualify(verifier, {**rejected, "decisions": [
                {**rejected["decisions"][0], "referenceItemSHA256": "0" * 64},
                rejected["decisions"][1]]})[0] == 422
            assert qualify(verifier, {**rejected, "decisions": [
                {**row, "assessment": "acceptable", "reason": ""}
                for row in rejected["decisions"]]})[0] == 422
            assert qualify(verifier, {**rejected, "decisions": [
                {**row, "reason": ""} for row in rejected["decisions"]]})[0] == 422
            assert not (state_dir / "qualifications.jsonl").exists()
            submissions_path = state_dir / "submissions.jsonl"
            original_submissions = submissions_path.read_bytes()
            tampered_submissions = server.read_jsonl(submissions_path)
            tampered_submissions[1]["lemma"] = "modified-after-verifier-read"
            submissions_path.write_text("".join(json.dumps(row) + "\n" for row in tampered_submissions),
                                        encoding="utf-8")
            assert qualify(verifier, rejected)[0] == 422
            submissions_path.write_bytes(original_submissions)
            timer_events = server.read_jsonl(state_dir / "timer-events.jsonl")
            assert timer_events[-1]["reviewerID"] == "synthetic-English-reviewer"
            assert timer_events[-1]["action"] == "pause"
            timer_now = time.time() + 120
            timer_later = server.review_timer_summary(timer_events, server.development_calibration_snapshot(root)[1],
                                                      now=timer_now)
            assert "synthetic-English-reviewer" not in timer_later["activeReviewers"]
            later = server.review_timer_summary(
                timer_events, server.development_calibration_snapshot(root)[1], now=timer_now + 120,
            )
            assert (later["byReviewer"]["synthetic-English-reviewer"]
                    == timer_later["byReviewer"]["synthetic-English-reviewer"])
            assert post(english, "timer", {"action": "start"})[0] == 422
            assert post(english, "timer", {"action": "pause"})[0] == 200
            assert post(english, "submit", response)[1]["replayed"] is True
            assert server.read_jsonl(state_dir / "timer-events.jsonl") == timer_events
            assert get(german)[1]["step"] == "tutorial"
            assert all(row["reviewerID"] == "synthetic-English-reviewer"
                       for row in server.read_jsonl(state_dir / "submissions.jsonl"))

            altered = json.loads(reference_path.read_text(encoding="utf-8"))
            altered["rubric"]["en"] += " changed"
            write_json(reference_path, altered)
            assert get(english)[0] == 422
            assert verify_next(verifier)[0] == 422
            assert qualify(verifier, rejected)[0] == 422
            assert post(german, "timer", {"action": "pause"})[0] == 422
            write_json(reference_path, reference)
            assert get(english)[1]["stage"] == "awaitingQualification"

            write_json(bundle_path, changed_bundle)
            assert get(german)[0] == 422
            bundle_path.write_bytes(original_bundle)
            assert get(german)[1]["stage"] == "exercise"

            with ThreadPoolExecutor(max_workers=4) as workers:
                outcomes = list(workers.map(lambda _: qualify(verifier, rejected), range(4)))
            assert all(status == 200 and result["status"] == "exploratory"
                       for status, result in outcomes)
            assert get(english)[1]["stage"] == "notQualified"
            assert qualify(verifier, {**rejected, "decisions": [
                {**row, "reason": "Changed later"} for row in rejected["decisions"]]})[0] == 422
            assert len(server.read_jsonl(state_dir / "qualifications.jsonl")) == 1
            assert verify_next(verifier)[1]["stage"] == "waitingForDiagnosticResponses"

            for _ in range(3):
                state = get(german)[1]
                assert state["stage"] == "exercise"
                assert post(german, "submit", {"itemID": state["item"]["itemID"],
                       "action": "approve", "lemma": "word", "pos": "noun", "reason": ""})[0] == 200
            assert get(german)[1]["stage"] == "awaitingQualification"
            pass_task = verify_next(verifier)[1]
            assert pass_task["stage"] == "verify" and pass_task["language"] == "de"
            assert all(item["submitted"]["lemma"] == item["reference"]["lemma"]
                       for item in pass_task["items"])
            passing = attestation(pass_task, "acceptable", "")
            assert qualify(verifier, passing)[1]["status"] == "qualified"
            assert get(german)[1]["stage"] == "qualified"
            assert verify_next(verifier)[1]["stage"] == "waitingForDiagnosticResponses"
            qualifications = server.read_jsonl(state_dir / "qualifications.jsonl")
            assert len(qualifications) == 2
            assert all(row["independentVerification"]["verifierID"] == signed["independentVerifierID"]
                       and row["independentVerification"]["authorizationVerificationSHA256"]
                       for row in qualifications)
            assert all("lemma" not in json.dumps(row["independentVerification"])
                       for row in qualifications)
            qualifications_path = state_dir / "qualifications.jsonl"
            original_qualifications = qualifications_path.read_bytes()
            for forged_field in ("verdict", "decisionBinding"):
                forged = server.read_jsonl(qualifications_path)
                if forged_field == "verdict":
                    forged[0]["status"] = "qualified"
                    forged[0]["calibrationResult"] = "passedKnownReferenceCalibration"
                else:
                    forged[0]["independentVerification"]["scoredDecisions"][0][
                        "submissionSHA256"] = "0" * 64
                forged[0]["qualificationSHA256"] = server.digest({
                    key: value for key, value in forged[0].items() if key != "qualificationSHA256"
                })
                qualifications_path.write_text(
                    "".join(json.dumps(row) + "\n" for row in forged), encoding="utf-8"
                )
                assert get(english)[0] == 422
                assert verify_next(verifier)[0] == 422
                qualifications_path.write_bytes(original_qualifications)
            assert get(english)[1]["stage"] == "notQualified"
            assert verify_next(verifier)[1]["remainingReviewers"] == 0
            server.export_human_label_log_unlocked(*server.development_calibration_snapshot(root)[:2], state_dir)

        with running(server.configured_review_handler(private_root=root, campaign_enabled=True)) as base:
            status, _, raw = request(base, f"{path}/next",
                                     headers={"Authorization": f"Bearer {english}"})
            assert status == 200 and json.loads(raw)["stage"] == "notQualified"
            status, _, raw = request(base, f"{path}/next",
                                     headers={"Authorization": f"Bearer {german}"})
            assert status == 200 and json.loads(raw)["stage"] == "qualified"


if __name__ == "__main__":
    test_browser_guided_calibration_and_role_isolation()
