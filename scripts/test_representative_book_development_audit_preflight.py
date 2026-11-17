#!/usr/bin/env python3
"""Synthetic HTTP and CLI boundary tests for development audit preflight."""
from __future__ import annotations

import json
import io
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


def request(base: str, path: str, *, method: str = "GET", body: bytes | None = None):
    req = Request(base + path, data=body, method=method)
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
            assert "Check Readiness Again" in html and "Resume Development Audit" not in html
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
            for path in ("/api/reviewer", "/api/qualification", "/api/session", "/api/submit", "/api/adjudicate"):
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
        expect_cli_error("--frame", str(path / "anything"))


def main() -> None:
    test_preflight_read_only_and_integrity_errors()
    test_two_servers_and_legacy_isolation()
    test_cli_rejects_unsafe_and_mixed_modes()
    print("development audit preflight synthetic HTTP/CLI checks passed")


if __name__ == "__main__":
    main()
