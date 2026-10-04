#!/usr/bin/env python3
from __future__ import annotations

import argparse
import os
import re
import subprocess
import sys
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
PASSED_TEST_CASE = re.compile(r"^Test Case '-\[[^ ]+ ([^]]+)\]' passed ", re.MULTILINE)


def passed_test_count(output: str) -> int:
    return len(PASSED_TEST_CASE.findall(output))


def run_filter(test_filter: str, expected_tests: int) -> int:
    completed = subprocess.run(
        [
            "swift",
            "test",
            "-Xswiftc",
            "-warnings-as-errors",
            "--filter",
            test_filter,
        ],
        cwd=ROOT,
        check=False,
        capture_output=True,
        text=True,
        env={
            **os.environ,
            "CLANG_MODULE_CACHE_PATH": os.environ.get(
                "CLANG_MODULE_CACHE_PATH",
                "/private/tmp/leafreader-clang-cache",
            ),
        },
    )
    sys.stdout.write(completed.stdout)
    sys.stderr.write(completed.stderr)
    if completed.returncode != 0:
        return completed.returncode
    observed = passed_test_count(completed.stdout + completed.stderr)
    if observed != expected_tests:
        print(
            f"filtered XCTest execution matched {observed} passed tests; expected {expected_tests}",
            file=sys.stderr,
        )
        return 2
    return 0


def self_test() -> None:
    sample = """
Test Case '-[LeafReaderCoreTests.SampleTests testOne]' passed (0.001 seconds).
Test Case '-[LeafReaderCoreTests.SampleTests testTwo]' passed (0.001 seconds).
"""
    assert passed_test_count(sample) == 2
    assert passed_test_count("Test Suite 'Selected tests' passed") == 0


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--filter")
    parser.add_argument("--expected-tests", type=int, default=1)
    parser.add_argument("--self-test", action="store_true")
    args = parser.parse_args()
    if args.self_test:
        self_test()
        print("swift XCTest filter runner self-test passed")
        return 0
    if not isinstance(args.filter, str) or not args.filter:
        parser.error("--filter is required")
    if args.expected_tests <= 0:
        parser.error("--expected-tests must be positive")
    return run_filter(args.filter, args.expected_tests)


if __name__ == "__main__":
    raise SystemExit(main())
