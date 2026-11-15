#!/usr/bin/env python3
"""Source-bound controlled PDF/EPUB/DOCX language and four-mode export parity.

The sample bundle contains CC0 fixture text and is kept in a temporary
directory. DOCX uses a complete-text routing companion because the historical
representative-book source sampler accepts PDF and EPUB only.
"""
from __future__ import annotations

import argparse
from collections import Counter
import hashlib
import json
import platform
import subprocess
import tempfile
from pathlib import Path

from run_representative_book_checkpoint_exports import CHECKPOINTS, export_bundles


REPO = Path(__file__).resolve().parents[1]
FIXTURES = REPO / "Tests/Fixtures/VocabularyPreparation"
RUNS = ("A-requested", "B-requested", "C-requested", "C-automatic")


def run(command: list[str], *, cwd: Path = REPO) -> None:
    subprocess.run(command, cwd=cwd, check=True)


def sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def compile_probe(build: Path) -> Path:
    run(["bash", "scripts/build_core_module.sh", str(build), "-O", "-warnings-as-errors"])
    executable = build / "source-bound-language-probe"
    run([
        "xcrun", "swiftc", "-swift-version", "6", "-parse-as-library",
        "-package-name", "LeafReader", "-warnings-as-errors", "-O",
        "-I", str(build), "-L", str(build), "-lLeafReaderCore",
        "-framework", "PDFKit", "-framework", "CryptoKit", "-framework", "NaturalLanguage",
        str(REPO / "scripts/representative_book_source_support.swift"),
        str(REPO / "Sources/LeafReaderApp/VocabularyReview/AppleVocabularyLanguageRecognizer.swift"),
        str(REPO / "scripts/produce_representative_book_controlled_language_fixture.swift"),
        "-o", str(executable),
    ])
    return executable


def record_identities(export: dict) -> Counter:
    return Counter(
        (
            record["physicalOccurrenceID"], record["assignmentID"],
            record["surface"], record.get("finalLexicalKey"),
            record.get("resolutionState"), record.get("assessmentIdentityPolicy"),
            record["contextFingerprint"],
        )
        for record in export["records"]
    )


def split_partitions(export: dict) -> list[str]:
    """Compare C split content independently of its mode-specific decision ID."""
    return sorted(json.dumps(
        {key: value for key, value in event.items() if key != "decisionID"},
        sort_keys=True,
    ) for event in export["splitEvents"])


def inspect_export_runs(fixture: dict, bundle: dict, probe: dict, outputs: Path) -> list[dict]:
    alias = fixture["alias"]
    language = fixture["language"]
    expected_source_hash = fixture["sha256"]
    assert probe["sourceSHA256"] == expected_source_hash, alias
    assert bundle["sourceSHA256"] == expected_source_hash, alias
    assert probe["sampledTextSHA256"] == bundle["sampledTextSHA256"], alias
    assert probe["fullDocumentLanguage"] == language, (alias, "full-document detection")
    assert probe["sampledLanguage"] == language, (alias, "sampled-text detection")

    exports = {}
    for run_id in RUNS:
        checkpoint, mode = run_id.split("-")
        exports[run_id] = json.loads(
            (outputs / alias / f"checkpoint-{checkpoint.lower()}-{mode}.json").read_text()
        )
    requested = record_identities(exports["C-requested"])
    automatic = record_identities(exports["C-automatic"])
    c_identity_mismatches = sum((requested - automatic).values()) + sum((automatic - requested).values())
    assert c_identity_mismatches == 0, (alias, "C requested/automatic occurrence mismatch")
    assert requested, (alias, "source-bound route must emit occurrences")
    requested_splits = Counter(split_partitions(exports["C-requested"]))
    automatic_splits = Counter(split_partitions(exports["C-automatic"]))
    c_split_mismatches = (sum((requested_splits - automatic_splits).values())
                          + sum((automatic_splits - requested_splits).values()))
    assert c_split_mismatches == 0, (alias, "C requested/automatic split mismatch")

    rows = []
    for run_id in RUNS:
        export = exports[run_id]
        checkpoint, mode = run_id.split("-")
        decision = export["languageDecision"]
        expected_route = language if mode == "requested" else probe["sampledLanguage"]
        source_mismatches = sum([
            export["sourceSHA256"] != expected_source_hash,
            export["sampledTextSHA256"] != probe["sampledTextSHA256"],
            export["sampledUnitNumbers"] != bundle["sampledUnitNumbers"],
            export["sourceUnitKind"] != bundle["sourceUnitKind"],
            export["sourceUnitCount"] != bundle["sourceUnitCount"],
            export["documentFormat"] != fixture["format"],
        ])
        routing_mismatches = sum([
            decision["status"] != "resolved",
            decision["routedLanguage"] != expected_route,
            decision.get("detectedLanguage") != (probe["sampledLanguage"] if mode == "automatic" else None),
            export["executionStatus"] != "completed",
        ])
        assert source_mismatches == 0, (alias, run_id, "source mismatch")
        assert routing_mismatches == 0, (alias, run_id, "routing mismatch")
        assert export["records"], (alias, run_id, "no occurrence records")
        assert export["checkpoint"]["revision"] == CHECKPOINTS[checkpoint], alias
        rows.append({
            "fixture": alias,
            "format": fixture["format"],
            "declaredLanguage": language,
            "sourceSHA256": expected_source_hash,
            "fullDocumentTextSHA256": probe["fullDocumentTextSHA256"],
            "sampledTextSHA256": probe["sampledTextSHA256"],
            "completeDocumentUnits": probe["fullDocumentUnitCount"],
            "sampledUnits": probe["sampledUnitCount"],
            "samplingPolicy": probe["samplingPolicy"],
            "fullDocumentProbeScope": probe["fullDocumentProbeScope"],
            "languageProbeScope": probe["exporterLanguageProbeScope"],
            "processingScope": probe["exporterProcessingScope"],
            "languageRecognizer": probe["languageRecognizer"],
            "languageDetector": probe["languageDetector"],
            "exportProjection": "VocabularyDocumentLemmaIndex.lexicalSummaries and reconciler splitEvents",
            "fullDocumentDetectedLanguage": probe["fullDocumentLanguage"],
            "sampledDetectedLanguage": probe["sampledLanguage"],
            "mode": run_id,
            "checkpointRevision": CHECKPOINTS[checkpoint],
            "routedLanguage": decision["routedLanguage"],
            "executionStatus": export["executionStatus"],
            "recordCount": len(export["records"]),
            "splitEventCount": len(export["splitEvents"]),
            "sourceMismatchCount": source_mismatches,
            "routingMismatchCount": routing_mismatches,
            "cRequestedAutomaticIdentityMismatchCount": c_identity_mismatches if checkpoint == "C" else None,
            "cRequestedAutomaticSplitMismatchCount": c_split_mismatches if checkpoint == "C" else None,
            "environment": export["environment"],
        })
    return rows


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--report-json", type=Path, help="write detailed controlled-fixture parity matrix")
    args = parser.parse_args()
    manifest = json.loads((FIXTURES / "manifest.json").read_text())
    fixtures = manifest["fixtures"]
    assert len(fixtures) == 6
    assert {(f["language"], f["format"]) for f in fixtures} == {
        (language, fmt) for language in ("en", "de") for fmt in ("pdf", "epub", "docx")
    }

    with tempfile.TemporaryDirectory(prefix="leafreader-source-bound-language-") as raw:
        tmp = Path(raw)
        build = tmp / "build"
        build.mkdir()
        executable = compile_probe(build)
        bundles = []
        probes = {}
        for fixture in fixtures:
            source = FIXTURES / fixture["path"]
            assert source.stat().st_size == fixture["byte_count"], fixture["alias"]
            assert sha256(source) == fixture["sha256"], fixture["alias"]
            alias = fixture["alias"]
            bundle_path = tmp / f"{alias}.json"
            probe_path = tmp / f"{alias}-probe.json"
            run([str(executable), str(source), alias, fixture["language"], str(bundle_path), str(probe_path)])
            probes[alias] = json.loads(probe_path.read_text())
            bundles.append(bundle_path)

        outputs = tmp / "exports"
        export_bundles(REPO, bundles, outputs, ["A", "B", "C"], fidelity_test=True)
        rows = []
        for fixture, path in zip(fixtures, bundles):
            bundle = json.loads(path.read_text())
            selected = inspect_export_runs(fixture, bundle, probes[fixture["alias"]], outputs)
            rows.extend(selected)
            print(
                f"{fixture['alias']}: complete={probes[fixture['alias']]['fullDocumentLanguage']}, "
                f"sampled={probes[fixture['alias']]['sampledLanguage']}, "
                + ", ".join(f"{r['mode']}={r['recordCount']}" for r in selected)
            )

        assert len(rows) == 24
        if args.report_json:
            args.report_json.parent.mkdir(parents=True, exist_ok=True)
            args.report_json.write_text(json.dumps({
                "kind": "controlled-source-bound-language-parity-v1",
                "sourceFixtureSet": manifest["fixture_set"],
                "host": platform.platform(),
                "rows": rows,
            }, indent=2, sort_keys=True) + "\n")
    print("controlled source-bound four-mode language and occurrence parity passed (24 mode rows)")


if __name__ == "__main__":
    main()
