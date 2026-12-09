#!/usr/bin/env python3
"""Synthetic HTTP and CLI boundary tests for development audit preflight."""
from __future__ import annotations

import copy
import hashlib
import json
import io
import select
import stat
import subprocess
import sys
import tempfile
import threading
from contextlib import contextmanager, redirect_stderr
from http.server import ThreadingHTTPServer
from pathlib import Path
from unittest.mock import patch
from urllib.error import HTTPError
from urllib.request import Request, urlopen

import serve_representative_book_probability_audit as server
from test_representative_book_development_audit_inventory import build, fixture, write_json
from test_representative_book_probability_audit import make_frame, make_design


@contextmanager
def running(handler: type[server.ReviewHandler]):
    httpd = ThreadingHTTPServer(("127.0.0.1", 0), handler)
    thread = threading.Thread(target=httpd.serve_forever, daemon=True)
    thread.start()
    try:
        yield f"http://127.0.0.1:{httpd.server_port}"
    finally:
        httpd.shutdown()
        httpd.server_close()
        thread.join(timeout=5)
        assert not thread.is_alive()


def request(base: str, path: str, *, method: str = "GET", body: bytes | None = None,
            headers: dict | None = None):
    req = Request(base + path, data=body, method=method, headers=headers or {})
    try:
        response = urlopen(req, timeout=5)
    except HTTPError as error:
        response = error
    with response:
        return response.status, dict(response.headers), response.read().decode("utf-8")


def expect_cli_error(*options: str) -> None:
    with patch.object(sys, "argv", ["preflight", *options]), redirect_stderr(io.StringIO()):
        try:
            server.main()
        except SystemExit as error:
            assert error.code == 2, error.code
        else:
            raise AssertionError("expected CLI rejection")


def test_preflight_read_only_and_integrity_errors() -> None:
    with tempfile.TemporaryDirectory() as temporary:
        root = Path(temporary).resolve() / "development"
        data = fixture(root)
        def inventory(selected: Path, _repo: Path) -> dict:
            assert selected == root
            return build(root, data)

        handler = server.configured_review_handler(private_root=root)
        with patch.object(server, "build_inventory", side_effect=inventory), running(handler) as base:
            initial_files = {p.relative_to(root) for p in root.rglob("*")}
            status, headers, html = request(base, "/")
            assert status == 200 and "Start Development Audit" in html
            assert "Check Readiness Again" in html and "const campaignEnabled=false" in html
            assert headers["Cache-Control"] == "no-store"

            for _ in range(2):
                status, headers, raw = request(base, "/api/development-preflight")
                result = json.loads(raw)
                assert status == 200 and headers["Cache-Control"] == "no-store"
                assert result["status"] == "machineDiagnosticsAndSyntheticRehearsalOnly"
                assert result["gaps"] and all(set(gap) == {"code", "action"} for gap in result["gaps"])
                assert "humanProbabilityReviewNotAuthorized" in [g["code"] for g in result["gaps"]]
                assert str(root) not in raw and "doc-one" not in raw
                assert "sourceSHA256" not in raw and "selectedOutputs" not in raw

            for path in ("/api/next?queue=probability", "/api/adjudication-next", "/private", "/api/qualification"):
                status, _, raw = request(base, path)
                assert status == 403 and "awaiting guided authorization" in raw
            for path in ("/api/reviewer", "/api/qualification", "/api/session", "/api/submit", "/api/adjudicate",
                         "/api/first-pass/claim", "/api/first-pass/renew"):
                status, _, raw = request(base, path, method="POST", body=b'{"reviewerID":"someone"}')
                assert status == 403 and "awaiting guided authorization" in raw

            assert {p.relative_to(root) for p in root.rglob("*")} == initial_files

            changed = dict(data["frame"], role="confirmatory")
            write_json(root / "source-frame.json", changed)
            status, _, raw = request(base, "/api/development-preflight")
            assert status == 422 and "source-frame" not in raw and str(root) not in raw
            assert "confirmatory" not in raw

        with patch.object(server, "build_inventory", side_effect=ValueError(f"private content: {root}/secret.json")):
            with running(handler) as base:
                status, _, raw = request(base, "/api/development-preflight")
                assert status == 422 and "secret" not in raw and str(root) not in raw


def test_two_servers_and_legacy_isolation() -> None:
    with tempfile.TemporaryDirectory() as temporary:
        path = Path(temporary).resolve()
        a, b = path / "development-a", path / "development-b"
        a.mkdir()
        b.mkdir()
        seen = []

        def inventory(root: Path, _repo: Path) -> dict:
            seen.append(root)
            return {"status": root.name, "gaps": ["humanReviewBudgetNotFrozen"]}

        one = server.configured_review_handler(private_root=a)
        two = server.configured_review_handler(private_root=b)
        legacy = server.configured_review_handler(frame={}, design={}, state_dir=path / "review")
        with patch.object(server, "build_inventory", side_effect=inventory):
            with running(one) as first, running(two) as second, running(legacy) as old:
                for base, expected in ((first, a.name), (second, b.name), (first, a.name)):
                    status, _, raw = request(base, "/api/development-preflight")
                    assert status == 200 and json.loads(raw)["status"] == expected
                assert seen == [a, b, a]
                status, _, html = request(old, "/")
                assert status == 200 and "Representative-book blind review" in html
                status, _, raw = request(old, "/api/development-preflight")
                assert status == 404 and "not found" in raw
                assert server.ReviewHandler.development_private_root is None


def test_first_pass_assignment_http() -> None:
    frame = make_frame()
    design = make_design(frame, seed="http-assignment", quotas={"en": 8, "de": 8},
                         forecast_seconds_per_judgment=1, adjudication_reserve_seconds=0)
    with tempfile.TemporaryDirectory() as temporary, patch.object(
        server, "reviewer_is_qualified", return_value=True
    ), patch.object(server.time, "time", return_value=1000) as clock:
        state = Path(temporary)
        handler = server.configured_review_handler(frame=frame, design=design, state_dir=state)
        with running(handler) as base:
            def post(path: str, **value):
                status, _, raw = request(base, path, method="POST", body=json.dumps(value).encode())
                return status, json.loads(raw)

            for reviewer in ("r1", "r2"):
                assert post("/api/reviewer", reviewerID=reviewer, languages=["en", "de"],
                            ontologyAcknowledged=True)[0] == 200

            status, _, raw = request(base, "/api/next?reviewer=r1&queue=probability&pass=first")
            assert status == 405 and "item" not in json.loads(raw)
            assert post("/api/first-pass/claim", reviewerID="r1")[0] == 400
            status, first = post("/api/first-pass/claim", reviewerID="r1", resume=True)
            assert status == 200 and first["assignmentID"] and first["expiresEpochSeconds"] == 1060
            assert first["progress"] and first["allowedPOS"]
            status, duplicate = post("/api/first-pass/claim", reviewerID="r1", resume=True)
            assert status == 200 and duplicate["assignmentID"] == first["assignmentID"]
            status, second = post("/api/first-pass/claim", reviewerID="r2", resume=True)
            assert status == 200 and second["item"]["itemID"] != first["item"]["itemID"]

            answer = dict(reviewerID="r1", queue="probability", **{"pass": "first"},
                          itemID=first["item"]["itemID"], action="approve", lemma="word", pos="noun")
            assert post("/api/submit", **answer)[0] == 400
            assert post("/api/submit", **answer, assignmentID=second["assignmentID"])[0] == 400
            clock.return_value = 1030
            status, renewal = post("/api/first-pass/renew", reviewerID="r1", assignmentID=first["assignmentID"])
            assert status == 200 and renewal["expiresEpochSeconds"] == 1090
            assert post("/api/first-pass/renew", reviewerID="r2", assignmentID=first["assignmentID"])[0] == 400
            status, accepted = post("/api/submit", **answer, assignmentID=first["assignmentID"])
            assert status == 200 and accepted["accepted"] and not accepted["replayed"]
            successor = accepted["next"]
            assert successor["assignmentID"] != first["assignmentID"]
            assert successor["item"]["itemID"] not in (first["item"]["itemID"], second["item"]["itemID"])
            assert successor["allowedPOS"] and successor["progress"]["completed"] == 1
            status, replay = post("/api/submit", **answer, assignmentID=first["assignmentID"])
            assert status == 200 and replay["replayed"] and replay["submissionSHA256"] == accepted["submissionSHA256"]
            assert replay["next"]["assignmentID"] == successor["assignmentID"]
            assert post("/api/session", reviewerID="r1", action="pause", assignmentID=first["assignmentID"])[0] == 400
            assert post("/api/first-pass/renew", reviewerID="r1", assignmentID=successor["assignmentID"])[0] == 200

            clock.return_value = 1061
            other_answer = dict(answer, reviewerID="r2", itemID=second["item"]["itemID"])
            assert post("/api/submit", **other_answer, assignmentID=second["assignmentID"])[0] == 400
            status, recovered = post("/api/first-pass/claim", reviewerID="r2", resume=True)
            assert status == 200 and recovered["item"]["itemID"] == second["item"]["itemID"]
            assert recovered["assignmentID"] != second["assignmentID"]
            assert post("/api/session", reviewerID="r2", action="pause", assignmentID=recovered["assignmentID"])[0] == 200
            assert post("/api/submit", **other_answer, assignmentID=recovered["assignmentID"])[0] == 400
            assert len(server.read_jsonl(state / "submissions.jsonl")) == 1


def test_first_pass_http_journal_failure_blocks_acknowledgment() -> None:
    frame = make_frame()
    design = make_design(frame, seed="http-journal-failure", quotas={"en": 8, "de": 8},
                         forecast_seconds_per_judgment=1, adjudication_reserve_seconds=0)
    with tempfile.TemporaryDirectory() as temporary, patch.object(
        server, "reviewer_is_qualified", return_value=True
    ), patch.object(server.time, "time", return_value=1000):
        state = Path(temporary)
        handler = server.configured_review_handler(frame=frame, design=design, state_dir=state)
        with running(handler) as base:
            def post(path: str, **value):
                status, _, raw = request(base, path, method="POST", body=json.dumps(value).encode())
                return status, json.loads(raw)

            assert post("/api/reviewer", reviewerID="r1", languages=["en", "de"],
                        ontologyAcknowledged=True)[0] == 200
            status, claim = post("/api/first-pass/claim", reviewerID="r1", resume=True)
            assert status == 200
            answer = dict(
                reviewerID="r1", queue="probability", **{"pass": "first"},
                itemID=claim["item"]["itemID"], action="approve", lemma="word", pos="noun",
            )
            with patch.object(server.os, "fsync", side_effect=OSError("simulated response fsync failure")):
                status, failed = post("/api/submit", **answer, assignmentID=claim["assignmentID"])
            assert status == 400 and not failed.get("accepted", False)
            submissions = server.read_jsonl(state / "submissions.jsonl")
            assert len(submissions) == 1
            assert not any(
                event["action"] == "complete" and event["assignmentID"] == claim["assignmentID"]
                for event in server.read_jsonl(state / "first-pass-assignments.jsonl")
            )

        restarted = server.configured_review_handler(frame=frame, design=design, state_dir=state)
        with running(restarted) as base:
            status, _, raw = request(
                base, "/api/submit", method="POST",
                body=json.dumps({**answer, "assignmentID": claim["assignmentID"]}).encode(),
            )
            replay = json.loads(raw)
            assert status == 200 and replay["accepted"] and replay["replayed"]
            assert len(server.read_jsonl(state / "submissions.jsonl")) == 1
            assert any(
                event["action"] == "complete" and event["assignmentID"] == claim["assignmentID"]
                for event in server.read_jsonl(state / "first-pass-assignments.jsonl")
            )
            submissions_path = state / "submissions.jsonl"
            prefix = submissions_path.read_bytes()
            damaged = prefix + b'{"partial"'
            submissions_path.write_bytes(damaged)
            status, _, raw = request(
                base, "/api/submit", method="POST",
                body=json.dumps({**answer, "assignmentID": claim["assignmentID"]}).encode(),
            )
            blocked = json.loads(raw)
            assert status == 400 and blocked["journalRecovery"] == {
                "status": "operatorRecoveryRequired",
                "journalName": "submissions.jsonl",
                "reason": "incompleteFinalRecord",
                "validatedPrefix": {
                    "byteCount": len(prefix),
                    "recordCount": 1,
                    "sha256": hashlib.sha256(prefix).hexdigest(),
                },
                "originalByteCount": len(damaged),
                "originalSHA256": hashlib.sha256(damaged).hexdigest(),
            }
            assert submissions_path.read_bytes() == damaged


def test_campaign_start_resume_and_identity_integrity() -> None:
    with tempfile.TemporaryDirectory() as temporary:
        root = Path(temporary).resolve() / "development"
        data = fixture(root)
        selected = build(root, data)
        handler = server.configured_review_handler(private_root=root, campaign_enabled=True)
        token = handler.development_action_token
        assert len(token) >= 32

        with patch.object(server, "build_inventory", return_value=selected), running(handler) as base:
            status, _, html = request(base, "/")
            assert status == 200 and token in html and "__CAMPAIGN_ENABLED__" not in html
            assert "Resume Development Audit" in html
            status, _, raw = request(base, "/api/development-campaign")
            assert status == 200 and json.loads(raw) == {
                "started": False, "stage": "setupPreflight", "actorSessionRequired": False,
            }

            for headers in ({}, {"X-Development-Action": "wrong"},
                            {"X-Development-Action": token, "Origin": "https://elsewhere.example"},
                            {"X-Development-Action": token, "Sec-Fetch-Site": "cross-site"}):
                status, _, raw = request(base, "/api/development-start", method="POST", headers=headers)
                assert status == 403 and "same-origin" in raw
            assert not (root / ".development-audit-campaign").exists()

            headers = {"X-Development-Action": token, "Origin": base, "Sec-Fetch-Site": "same-origin"}
            status, _, raw = request(base, "/api/development-start", method="POST", headers=headers)
            result = json.loads(raw)
            assert status == 200 and result["started"] and result["stage"] == "setupPreflight"
            assert result["status"] == "machineDiagnosticsAndSyntheticRehearsalOnly"
            assert "selectedRoot" not in raw and "identity" not in raw

            directory = root / ".development-audit-campaign"
            saved = directory / "campaign.json"
            original = saved.read_bytes()
            assert stat.S_IMODE(directory.stat().st_mode) == 0o700
            assert stat.S_IMODE(saved.stat().st_mode) == 0o600
            assert json.loads(original)["role"] == "development"

            status, _, raw = request(base, "/api/development-start", method="POST", headers=headers)
            assert status == 200 and json.loads(raw)["started"]
            assert saved.read_bytes() == original
            status, _, raw = request(base, "/api/development-campaign")
            assert status == 200 and json.loads(raw) == {
                "started": True, "stage": "setupPreflight", "actorSessionRequired": False,
            }
            status, _, raw = request(base, "/api/submit", method="POST", headers=headers)
            assert status == 403 and "authorization" in raw

            changed = copy.deepcopy(selected)
            changed["currentEnvironment"]["rulesSHA256"] = "0" * 64
            with patch.object(server, "build_inventory", return_value=changed):
                status, _, raw = request(base, "/api/development-start", method="POST", headers=headers)
                assert status == 422 and "selectedRoot" not in raw and str(root) not in raw
            assert saved.read_bytes() == original

        restarted = server.configured_review_handler(private_root=root, campaign_enabled=True)
        with running(restarted) as base:
            status, _, raw = request(base, "/api/development-campaign")
            assert status == 200 and json.loads(raw)["started"]
            altered = json.loads(original)
            altered["stage"] = "review"
            saved.write_text(json.dumps(altered), encoding="utf-8")
            status, _, raw = request(base, "/api/development-campaign")
            assert status == 422 and '"stage"' not in raw and str(root) not in raw
        saved.write_bytes(original)


def test_campaign_lease_and_symlink_boundaries() -> None:
    with tempfile.TemporaryDirectory() as temporary:
        root = Path(temporary).resolve() / "development"
        root.mkdir()
        with server.development_server_lease(root):
            try:
                with server.development_server_lease(root):
                    raise AssertionError("duplicate launcher acquired the campaign lease")
            except ValueError as error:
                assert "already active" in str(error)
        with server.development_server_lease(root):
            pass
        (root / ".development-audit-server.lock").unlink()
        (root / ".development-audit-server.lock").symlink_to(root.parent / "external")
        try:
            with server.development_server_lease(root):
                raise AssertionError("symlinked launcher lock was accepted")
        except ValueError as error:
            assert "unsafe" in str(error)
        (root / ".development-audit-campaign").symlink_to(root.parent, target_is_directory=True)
        try:
            server.development_campaign_status(root)
        except ValueError as error:
            assert "unsafe" in str(error)
        else:
            raise AssertionError("symlinked private campaign directory was accepted")


def test_campaign_cli_single_active_server() -> None:
    with tempfile.TemporaryDirectory() as temporary:
        root = Path(temporary).resolve() / "development"
        root.mkdir()
        command = [sys.executable, str(Path(server.__file__)), "--development-preflight-root", str(root),
                   "--development-campaign", "--port", "0", "--no-browser"]
        process = subprocess.Popen(command, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True)
        try:
            readable, _, _ = select.select([process.stdout], [], [], 10)
            assert readable, "development campaign server did not report its URL"
            address = process.stdout.readline().strip().split()[-1]
            assert address.startswith("http://127.0.0.1:")
            status, _, html = request(address, "/")
            assert status == 200 and "const campaignEnabled=true" in html
            status, _, raw = request(address, "/api/development-campaign")
            assert status == 200 and not json.loads(raw)["started"]
            duplicate = subprocess.run(command, text=True, capture_output=True, timeout=10)
            assert duplicate.returncode != 0 and "already active" in duplicate.stderr
            assert not (root / ".development-audit-campaign").exists()
        finally:
            process.terminate()
            process.wait(timeout=10)


def test_cli_rejects_unsafe_and_mixed_modes() -> None:
    with tempfile.TemporaryDirectory() as temporary:
        path = Path(temporary).resolve()
        development = path / "development"
        development.mkdir()
        confirmatory = path / "confirmatory"
        confirmatory.mkdir()
        alias = path / "alias"
        alias.symlink_to(development, target_is_directory=True)
        parent_alias = path / "parent-alias"
        parent_alias.symlink_to(path, target_is_directory=True)

        for root in (confirmatory, alias, parent_alias / "development", path / "missing"):
            expect_cli_error("--development-preflight-root", str(root), "--no-browser")
        for extra in (("--state-dir", str(path / "state")), ("--calibration-item", "x"),
                      ("--qualify-reviewer", "name"), ("--register-reviewer", "name")):
            expect_cli_error("--development-preflight-root", str(development), *extra)
        expect_cli_error("--host", "0.0.0.0", "--development-preflight-root", str(development))
        expect_cli_error("--development-campaign")
        expect_cli_error("--development-campaign", "--frame", str(path / "input"))
        expect_cli_error("--frame", str(path / "anything"))


def main() -> None:
    test_preflight_read_only_and_integrity_errors()
    test_two_servers_and_legacy_isolation()
    test_first_pass_assignment_http()
    test_first_pass_http_journal_failure_blocks_acknowledgment()
    test_campaign_start_resume_and_identity_integrity()
    test_campaign_lease_and_symlink_boundaries()
    test_campaign_cli_single_active_server()
    test_cli_rejects_unsafe_and_mixed_modes()
    print("development audit preflight synthetic HTTP/CLI checks passed")


if __name__ == "__main__":
    main()
