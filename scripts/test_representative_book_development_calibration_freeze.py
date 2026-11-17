#!/usr/bin/env python3
"""Synthetic signed EN/DE qualification, operator budget freeze and recovery tests."""
from __future__ import annotations

import json
import stat
import tempfile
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


def test_operator_freeze_and_recover_interrupted_import() -> None:
    with tempfile.TemporaryDirectory() as temporary:
        root = Path(temporary).resolve() / "development"
        inventory, _, reference = setup(root)
        write_json(root / "independent-diagnostic-reference.json", reference)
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

        directory = root / ".development-audit-campaign"
        handler = server.configured_review_handler(private_root=root, campaign_enabled=True)
        with running(handler) as base:
            def call(method: str, endpoint: str, token: str | None,
                     body: dict | None = None, *, action: bool = False,
                     cross_origin: bool = False) -> tuple[int, dict]:
                headers = {"Content-Type": "application/json"}
                if token is not None:
                    headers["Authorization"] = f"Bearer {token}"
                if action:
                    headers["X-Development-Action"] = handler.development_action_token
                if cross_origin:
                    headers["Origin"] = "https://cross-site.example"
                status, _, response = request(
                    base, "/api/development-calibration/" + endpoint,
                    method=method, headers=headers,
                    body=json.dumps(body).encode() if body is not None else None,
                )
                return status, json.loads(response)

            def get(endpoint: str, token: str | None) -> tuple[int, dict]:
                return call("GET", endpoint, token)

            def post(endpoint: str, token: str | None, body: dict,
                     *, action: bool = False) -> tuple[int, dict]:
                return call("POST", endpoint, token, body, action=action)

            assert get("freeze", None)[0] == 401
            assert get("freeze", verifier)[0] == 403
            assert get("freeze", english)[0] == 403
            assert get("freeze", operator)[0] == 422
            assert post("freeze", None, {}, action=True)[0] == 401
            assert post("freeze", verifier, {}, action=True)[0] == 403
            assert post("freeze", operator, {})[0] == 403
            assert call("POST", "freeze", operator, {}, action=True, cross_origin=True)[0] == 401
            assert post("freeze", operator, {}, action=True)[0] == 422
            status, _, html = request(base, "/")
            assert status == 200 and 'id="freeze-submit"' in html
            assert "X-Development-Action" in html and "correctnessIndependentAttested" in html

            registration = {"ontologyAcknowledged": True, "privacyAcknowledged": True,
                            "languageProficiencyDeclared": True}
            for token, language in ((english, "en"), (german, "de")):
                assert post("register", token, {
                    **registration, "proficiencyLanguage": language,
                })[0] == 200
                assert post("timer", token, {"action": "start"})[0] == 200
                for _ in range(3):
                    state = get("next", token)[1]
                    assert state["stage"] == "exercise"
                    assert post("submit", token, {
                        "itemID": state["item"]["itemID"],
                        "action": "approve", "lemma": "word", "pos": "noun", "reason": "",
                    })[0] == 200
                assert get("next", token)[1]["stage"] == "awaitingQualification"

            task = get("verify-next", verifier)[1]
            assert task["stage"] == "verify"

            def attest(task: dict) -> dict:
                return {
                    "reviewerID": task["reviewerID"], "language": task["language"],
                    "rubricSHA256": task["rubricSHA256"],
                    "referenceFileSHA256": task["referenceFileSHA256"],
                    "decisions": [
                        {"itemID": item["itemID"],
                         "submissionSHA256": item["submissionSHA256"],
                         "referenceItemSHA256": item["referenceItemSHA256"],
                         "assessment": "acceptable", "reason": ""}
                        for item in task["items"] if item["step"] == "scoredCalibration"
                    ],
                    "attested": True,
                }

            assert post("qualify", verifier, attest(task))[1]["status"] == "qualified"
            assert get("freeze", operator)[0] == 422
            first_language = task["language"]
            task = get("verify-next", verifier)[1]
            assert task["stage"] == "verify" and task["language"] in {"en", "de"} - {first_language}
            assert post("qualify", verifier, attest(task))[1]["status"] == "qualified"
            status, proposal = get("freeze", operator)
            assert status == 200 and proposal["stage"] == "calibrationReadyToFreeze"
            assert proposal["qualifiedLanguages"] == ["de", "en"]
            assert proposal["reviewerCount"] == 2 and proposal["diagnosticJudgments"] == 6
            assert proposal["observedPersonSeconds"] >= 0
            assert proposal["timingEstimatorProcedure"] == signed["timingEstimatorProcedure"]
            assert proposal["adjudicationReserveProcedure"] == signed["adjudicationReserveProcedure"]
            assert len(proposal["proposalSHA256"]) == 64

            # Completed guided exercises automatically pause timers. Simulate an
            # interrupted interval to verify the sealed snapshot rejects it.
            timer_path = directory / "timer-events.jsonl"
            timer_bytes = timer_path.read_bytes()
            starts = [row for row in server.read_jsonl(timer_path) if row["action"] == "start"]
            server.append_jsonl(timer_path, starts[0])
            assert get("freeze", operator)[0] == 422
            timer_path.write_bytes(timer_bytes)
            assert get("freeze", operator)[1]["proposalSHA256"] == proposal["proposalSHA256"]

            body = {
                "proposalSHA256": proposal["proposalSHA256"],
                "forecastSecondsPerJudgment": 20,
                "adjudicationReserveSeconds": 200,
                "procedureAuthorityAttested": True,
                "correctnessIndependentAttested": True,
                "rationale": "Synthetic test of preapproved time and reserve procedures",
            }
            for invalid in (
                {**body, "proposalSHA256": "0" * 64},
                {**body, "forecastSecondsPerJudgment": 0},
                {**body, "forecastSecondsPerJudgment": float("inf")},
                {**body, "forecastSecondsPerJudgment": 10 ** 400},
                {**body, "forecastSecondsPerJudgment": True},
                {**body, "adjudicationReserveSeconds": -1},
                {**body, "adjudicationReserveSeconds": 1.5},
                {**body, "adjudicationReserveSeconds": True},
                {**body, "adjudicationReserveSeconds": 6000},
                {**body, "procedureAuthorityAttested": False},
                {**body, "correctnessIndependentAttested": False},
                {**body, "rationale": "  "},
                {**body, "extra": "unapproved"},
            ):
                assert post("freeze", operator, invalid, action=True)[0] == 422
            assert not (directory / "calibration-evidence-source.json").exists()

            source_path = directory / "calibration-evidence-source.json"
            receipt_path = directory / "calibration-freeze.json"
            review_state = directory / "frozen-review-state"
            original_immutable = server.immutable_private_json

            def interrupt_after_source(path: Path, value: dict) -> None:
                if path.name == "audit-design.json":
                    raise OSError("simulated interruption before review design")
                original_immutable(path, value)

            with patch.object(server, "immutable_private_json", side_effect=interrupt_after_source):
                assert post("freeze", operator, body, action=True)[0] == 422
            assert source_path.is_file() and not receipt_path.exists()
            assert server.development_calibration_freeze_proposal(root)["stage"] == "freezeRecoveryRequired"
            assert get("freeze", operator)[1]["stage"] == "freezeRecoveryRequired"
            intact_source = source_path.read_bytes()
            source_path.write_bytes(intact_source.replace(
                b"humanCalibrationEvidence", b"alteredCalibrationEvidence",
            ))
            assert get("freeze", operator)[0] == 422
            source_path.write_bytes(intact_source)

            with patch.object(server, "import_calibration_evidence", side_effect=OSError("simulated interrupted import")):
                assert post("freeze", operator, body, action=True)[0] == 422
            assert source_path.is_file() and receipt_path.is_file()
            for artifact in (source_path, receipt_path, review_state / "audit-design.json"):
                assert stat.S_IMODE(artifact.stat().st_mode) == 0o600
            source_bytes, receipt_bytes = source_path.read_bytes(), receipt_path.read_bytes()
            assert get("freeze", operator)[1]["stage"] == "freezeRecoveryRequired"
            assert get("next", english)[1]["stage"] == "calibrationFrozen"
            assert get("verify-next", verifier)[1]["stage"] == "calibrationFrozen"
            assert post("timer", english, {"action": "start"})[0] == 422
            assert post("register", german, {
                **registration, "proficiencyLanguage": "de",
            })[0] == 422
            assert post("qualify", verifier, attest(task))[0] == 422

            with ThreadPoolExecutor(max_workers=4) as workers:
                outcomes = list(workers.map(
                    lambda _: post("freeze", operator, body, action=True), range(4)
                ))
            assert all(status == 200 and result["frozen"] for status, result in outcomes)
            assert source_path.read_bytes() == source_bytes
            assert receipt_path.read_bytes() == receipt_bytes
            assert get("freeze", operator)[1]["stage"] == "frozenReviewPrepared"
            assert get("freeze", operator)[1]["frozen"] is True
            assert post("freeze", operator, {**body, "adjudicationReserveSeconds": 201},
                        action=True)[0] == 422

            source = json.loads(source_bytes)
            receipt = json.loads(receipt_bytes)
            frozen = json.loads((review_state / "audit-design.json").read_text())
            assert source["calibrationEvidenceSHA256"] == receipt["calibrationEvidenceSHA256"]
            assert frozen["auditDesignSHA256"] == receipt["frozenAuditDesignSHA256"]
            assert frozen["reviewBudget"]["status"] == "frozen"
            assert frozen["reviewBudget"]["forecastSecondsPerJudgment"] == 20
            assert server.read_jsonl(review_state / "reviewers.jsonl") == source["sourceHumanLabelLog"]["reviewers"]
            assert server.read_jsonl(review_state / "timer-events.jsonl") == source["sourceHumanLabelLog"]["timerEvents"]

            reviewer_id = source["sourceHumanLabelLog"]["reviewers"][0]["reviewerID"]
            last_event = max(row["epochSeconds"] for row in source["sourceHumanLabelLog"]["timerEvents"])
            server.record_timer_event(review_state, frozen, reviewer_id, "start", epoch_seconds=last_event + 1)
            server.record_timer_event(review_state, frozen, reviewer_id, "pause", epoch_seconds=last_event + 2)
            assert get("freeze", operator)[1]["stage"] == "frozenReviewPrepared"
            assert post("freeze", operator, body, action=True)[1]["frozen"] is True
            assert len(server.read_jsonl(review_state / "timer-events.jsonl")) == len(
                source["sourceHumanLabelLog"]["timerEvents"]
            ) + 2

        with running(server.configured_review_handler(private_root=root, campaign_enabled=True)) as base:
            status, _, payload = request(base, "/api/development-calibration/freeze",
                                         headers={"Authorization": f"Bearer {operator}"})
            assert status == 200 and json.loads(payload)["stage"] == "frozenReviewPrepared"

        source_path.write_bytes(source_bytes.replace(b"humanCalibrationEvidence", b"alteredCalibrationEvidence"))
        try:
            server.development_calibration_freeze_proposal(root)
        except ValueError:
            pass
        else:
            raise AssertionError("tampered sealed source must fail validation")


if __name__ == "__main__":
    test_operator_freeze_and_recover_interrupted_import()
