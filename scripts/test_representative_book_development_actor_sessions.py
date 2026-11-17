#!/usr/bin/env python3
"""Synthetic operator-issued calibration actor invitation and role isolation tests."""
from __future__ import annotations

import io
import json
import stat
import sys
import tempfile
from concurrent.futures import ThreadPoolExecutor
from contextlib import redirect_stdout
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
from test_representative_book_development_calibration_preparation import expect_invalid, setup


def test_signed_actor_binding_and_http_isolation() -> None:
    with tempfile.TemporaryDirectory() as temporary:
        base = Path(temporary).resolve()
        root = base / "development"
        inventory, _, reference = setup(root)
        write_json(root / "independent-diagnostic-reference.json", reference)
        private_key, public_key = generate_key_pair(base)
        signed_authorization = root / "calibration-authorization.json"
        signature = root / "calibration-authorization.sig"
        def issue(actor: str, role: str, language: str | None = None) -> str:
            return server.issue_development_actor_session(root, signed_authorization,
                                                          actor, role, language,
                                                          signature=signature,
                                                          verifier_key=public_key,
                                                          trusted_key_sha256=sha(public_key))

        with patch.object(server, "build_inventory", return_value=inventory):
            expect_invalid(lambda: issue("synthetic-operator", "operator"),
                           "start the development campaign")
            server.start_development_campaign(root)
            server.prepare_development_calibration(root)
            expect_invalid(lambda: issue("synthetic-operator", "operator"),
                           "verified calibration authorization")
            signed, authorization, signature = signed_artifacts(root, private_key)
            server.verify_development_calibration_authorization(
                root, authorization, signature, public_key, sha(public_key)
            )
            operator = issue(signed["operatorID"], "operator")
            verifier = issue(signed["independentVerifierID"], "verifier")
            english = issue("synthetic-English-reviewer", "reviewer", "en")
            german = issue("synthetic-German-reviewer", "reviewer", "de")
            assert len({operator, verifier, english, german}) == 4
            for actor, role, language in (
                ("synthetic-operator", "reviewer", "en"),
                ("synthetic-verifier", "operator", None),
                ("synthetic-English-reviewer", "verifier", None),
                ("synthetic-English-reviewer", "reviewer", "de"),
                ("synthetic-German-reviewer", "reviewer", "en"),
                ("synthetic-German-reviewer", "reviewer", None),
            ):
                expect_invalid(lambda a=actor, r=role, l=language: issue(a, r, l),
                               "was not assigned")
            expect_invalid(lambda: server.issue_development_actor_session(
                root, authorization, "synthetic-operator", "operator", None,
                signature=signature, verifier_key=public_key,
                trusted_key_sha256=sha(public_key), lifetime_seconds=3601
            ), "lifetime")

            session_path = root / ".development-audit-campaign" / "actor-sessions.json"
            assert stat.S_IMODE(session_path.stat().st_mode) == 0o600
            saved = session_path.read_text(encoding="utf-8")
            assert len(json.loads(saved)) == 4
            assert all(token not in saved for token in (operator, verifier, english, german))
            assert server.development_actor_session(root, "bad-token") is None
            assert server.development_actor_session(root, english) == {
                "actorID": "synthetic-English-reviewer", "role": "reviewer",
                "language": "en", "expiresAtEpoch": json.loads(saved)[2]["expiresAtEpoch"],
            }

            handler = server.configured_review_handler(private_root=root, campaign_enabled=True)
            with running(handler) as address:
                status, _, raw = request(address, "/api/development-campaign")
                assert status == 200 and json.loads(raw)["actorSessionRequired"] is True
                status, _, _ = request(address, "/api/development-session")
                assert status == 401
                for token, actor, role, language in (
                    (operator, "synthetic-operator", "operator", None),
                    (verifier, "synthetic-verifier", "verifier", None),
                    (english, "synthetic-English-reviewer", "reviewer", "en"),
                    (german, "synthetic-German-reviewer", "reviewer", "de"),
                ):
                    status, _, raw = request(address, "/api/development-session",
                                             headers={"Authorization": f"Bearer {token}"})
                    assert status == 200 and json.loads(raw)["actorID"] == actor
                    assert json.loads(raw)["role"] == role
                    assert json.loads(raw)["language"] == language
                    assert token not in raw and "known-reference" not in raw
                for bad_headers in (
                    {"Authorization": f"Bearer {english}", "Origin": "https://untrusted.example"},
                    {"Authorization": f"Bearer {english}", "Sec-Fetch-Site": "cross-site"},
                    {"Authorization": f"Bearer {english}X"},
                ):
                    status, _, _ = request(address, "/api/development-session",
                                           headers=bad_headers)
                    assert status == 401

                setup_header = {"X-Development-Action": handler.development_action_token,
                                "Origin": address, "Sec-Fetch-Site": "same-origin"}
                for bearer in (None, verifier, english, german):
                    headers = dict(setup_header)
                    if bearer:
                        headers["Authorization"] = f"Bearer {bearer}"
                    status, _, _ = request(address, "/api/development-start",
                                           method="POST", headers=headers)
                    assert status == 403
                status, _, raw = request(address, "/api/development-start", method="POST",
                                         headers={**setup_header, "Authorization": f"Bearer {operator}"})
                assert status == 200 and json.loads(raw)["started"]
                for endpoint in ("/api/reviewer", "/api/qualification", "/api/session",
                                 "/api/submit", "/api/adjudicate"):
                    status, _, _ = request(address, endpoint, method="POST",
                                           headers={"Authorization": f"Bearer {english}"})
                    assert status == 403
                for endpoint in ("/api/next?queue=diagnostic", "/api/next?queue=probability",
                                 "/api/adjudication-next"):
                    status, _, _ = request(address, endpoint,
                                           headers={"Authorization": f"Bearer {english}"})
                    assert status == 403

            # Session credentials remain usable after a server restart while live.
            restarted = server.configured_review_handler(private_root=root, campaign_enabled=True)
            with running(restarted) as address:
                status, _, _ = request(address, "/api/development-session",
                                       headers={"Authorization": f"Bearer {english}"})
                assert status == 200

            with patch.object(server.time, "time", return_value=10**12):
                assert server.development_actor_session(root, english) is None

            with ThreadPoolExecutor(max_workers=4) as executor:
                additional = list(executor.map(
                    lambda _: issue("synthetic-English-reviewer", "reviewer", "en"), range(4)
                ))
            assert len(set(additional)) == 4
            assert len(json.loads(session_path.read_text(encoding="utf-8"))) == 8

            # CLI prints one invitation fragment. Raw bearer bytes remain absent from private state.
            cli = ["actor-session", "--development-preflight-root", str(root),
                   "--issue-development-actor-session", "--actor-authorization", str(authorization),
                   "--calibration-signature", str(signature),
                   "--calibration-verifier-key", str(public_key),
                   "--trusted-calibration-verifier-key-sha256", sha(public_key),
                   "--actor-id", "synthetic-English-reviewer", "--actor-role", "reviewer",
                   "--actor-language", "en"]
            with patch.object(sys, "argv", cli), redirect_stdout(io.StringIO()) as output:
                assert server.main() == 0
            invitation = output.getvalue().strip().split("#session=")[1]
            assert server.development_actor_session(root, invitation)["language"] == "en"
            assert invitation not in session_path.read_text(encoding="utf-8")

            # A corrupted private session record cannot silently acquire a new role.
            session_bytes = session_path.read_bytes()
            session_records = json.loads(session_bytes)
            session_records[2]["role"] = "operator"
            write_json(session_path, session_records)
            expect_invalid(lambda: server.development_actor_session(root, english),
                           "session store failed integrity validation")
            expect_invalid(lambda: issue("synthetic-operator", "operator"),
                           "session store failed integrity validation")
            session_path.write_bytes(session_bytes)

            # A changed preparation must invalidate the bound authorization receipt.
            preparation_path = root / ".development-audit-campaign" / "calibration-preparation.json"
            preparation_bytes = preparation_path.read_bytes()
            preparation = json.loads(preparation_bytes)
            preparation["rubricSHA256"] = "0" * 64
            write_json(preparation_path, preparation)
            expect_invalid(lambda: server.development_actor_session(root, english),
                           "preparation failed integrity validation")
            preparation_path.write_bytes(preparation_bytes)

            original_signature = signature.read_bytes()
            signature.write_bytes(b"invalid")
            expect_invalid(lambda: issue("synthetic-operator", "operator"),
                           "signature is invalid")
            signature.write_bytes(original_signature)

            changed = dict(signed, operatorID="different-operator")
            write_json(authorization, changed)
            expect_invalid(lambda: issue("synthetic-operator", "operator"),
                           "differs from verified approval")
            write_json(authorization, signed)
            assert server.development_actor_session(root, english) is not None

            unsafe = base / "outside-sessions.json"
            unsafe.write_text(session_path.read_text(encoding="utf-8"), encoding="utf-8")
            session_path.unlink()
            session_path.symlink_to(unsafe)
            expect_invalid(lambda: issue("synthetic-operator", "operator"),
                           "session store is unsafe")
            assert unsafe.read_text(encoding="utf-8") == saved or "actorID" in unsafe.read_text(encoding="utf-8")


if __name__ == "__main__":
    test_signed_actor_binding_and_http_isolation()
    print("representative-book development actor sessions passed")
