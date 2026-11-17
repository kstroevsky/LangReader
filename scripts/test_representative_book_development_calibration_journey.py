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

            status, html = request(base, "/")[0::2]
            assert status == 200 and "calibration-register" in html
            assert "calibration-proficiency" in html and "contextUtf16Location" in html
            assert "calibration-retry" in html and "Option/Alt+Enter to approve" in html
            assert "independent-diagnostic-reference" not in html
            assert get(None)[0] == 401
            assert get(english, origin="https://cross-site.example")[0] == 401
            assert post(None, "register", register_en)[0] == 401
            assert post(english, "register", register_en, origin="https://cross-site.example")[0] == 401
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
            assert post(german, "timer", {"action": "pause"})[0] == 422
            write_json(reference_path, reference)
            assert get(english)[1]["stage"] == "awaitingQualification"

            write_json(bundle_path, changed_bundle)
            assert get(german)[0] == 422
            bundle_path.write_bytes(original_bundle)
            assert get(german)[1]["stage"] == "exercise"

        with running(server.configured_review_handler(private_root=root, campaign_enabled=True)) as base:
            status, _, raw = request(base, f"{path}/next",
                                     headers={"Authorization": f"Bearer {english}"})
            assert status == 200 and json.loads(raw)["stage"] == "awaitingQualification"
        assert not (state_dir / "qualifications.jsonl").exists()


if __name__ == "__main__":
    test_browser_guided_calibration_and_role_isolation()
