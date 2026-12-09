#!/usr/bin/env python3
"""Synthetic, private-data-free regression checks for the natural routing preflight."""
from __future__ import annotations

import json
from pathlib import Path
import tempfile
import unittest
from unittest import mock

from probe_representative_book_natural_language_routing import (
    EvidenceError, REPO, aggregate, compare, development_inputs, sampled_digest, sha256,
)


class NaturalLanguageRoutingEvidenceTests(unittest.TestCase):
    def setUp(self) -> None:
        (REPO / ".build").mkdir(exist_ok=True)
        self.directory = tempfile.TemporaryDirectory(
            prefix="representative-book-routing-synthetic-", dir=REPO / ".build"
        )
        self.addCleanup(self.directory.cleanup)
        self.root = Path(self.directory.name)
        self.sources = self.root / "sources"
        self.development = self.root / "development"
        (self.development / "bundles").mkdir(parents=True)
        self.sources.mkdir()
        self.rows = []
        frame_rows = []
        generated_rows = []
        scheduled_rows = []
        bundle_index = {}
        for index in range(20):
            document_id = f"synthetic-{index:02d}"
            eligible = index < 18
            fmt = "epub" if eligible else "pdf"
            source = self.sources / f"{document_id}.{fmt}"
            source.write_bytes(f"synthetic fixture {index}".encode())
            text = ["A deliberately synthetic English or German reading sample."]
            digest = sampled_digest(text)
            frame_row = {
                "documentID": document_id,
                "sourceSHA256": sha256(source),
                "sourceFormat": fmt,
                "language": "en" if index % 2 == 0 else "de",
                "disposition": "eligible" if eligible else "extractionFailure",
                "sampledTextSHA256": digest if eligible else None,
                "sampledUnitNumbers": [1] if eligible else [],
                "sourceUnitCount": 1 if eligible else 0,
            }
            generated_row = {
                "documentID": document_id,
                "relativePath": source.name,
                "sourceSHA256": frame_row["sourceSHA256"],
                "sampledTextSHA256": digest if eligible else None,
            }
            scheduled_row = {
                "documentID": document_id,
                "sourceSHA256": frame_row["sourceSHA256"],
                "mode": "C-automatic",
                "status": "validOutput" if eligible else "extractionFailure",
            }
            if eligible:
                bundle = {
                    "documentAlias": document_id,
                    "sourceSHA256": frame_row["sourceSHA256"],
                    "sampledTextSHA256": digest,
                    "sampledTexts": text,
                    "sampledUnitNumbers": [1],
                    "sourceUnitCount": 1,
                    "languageCode": frame_row["language"],
                    "documentFormat": fmt,
                    "dataRole": "development",
                }
                bundle_path = self.development / "bundles" / f"{document_id}.ordinary.bundle.json"
                bundle_path.write_text(json.dumps(bundle))
                bundle_index[document_id] = str(bundle_path.resolve())
                generated_row["bundleSHA256"] = sha256(bundle_path)
                output = self.root / f"{document_id}.c.json"
                output.write_text(json.dumps({
                    "sourceSHA256": frame_row["sourceSHA256"],
                    "sampledTextSHA256": digest,
                    "languageDecision": {"status": "resolved", "routedLanguage": "en"},
                }))
                scheduled_row["outputPath"] = str(output.resolve())
                scheduled_row["outputSHA256"] = sha256(output)
            frame_rows.append(frame_row)
            generated_rows.append(generated_row)
            scheduled_rows.append(scheduled_row)
            self.rows.append((source, frame_row, generated_row, scheduled_row))
        for name, value in (
            ("source-frame.json", {"role": "development", "frameSHA256": "test-frame", "documents": frame_rows}),
            ("source-generation-report.json", {"documents": generated_rows}),
            ("scheduled-run-manifest.json", {
                "frameSHA256": "test-frame", "runs": scheduled_rows
            }),
            ("bundle-index.json", bundle_index),
        ):
            (self.development / name).write_text(json.dumps(value))

    def test_verifies_all_records_with_failures_retained(self) -> None:
        _, rows = development_inputs(self.development, self.sources.resolve())
        self.assertEqual(len(rows), 20)
        self.assertEqual(sum(r["disposition"] == "extractionFailure" for r in rows), 2)

    def test_fails_closed_for_changed_source(self) -> None:
        source = self.rows[0][0]
        source.write_bytes(b"tampered synthetic source")
        with self.assertRaisesRegex(EvidenceError, "source SHA-256 mismatch"):
            development_inputs(self.development, self.sources.resolve())

    def test_fails_closed_for_duplicate_automatic_schedule_record(self) -> None:
        manifest = self.development / "scheduled-run-manifest.json"
        schedule = json.loads(manifest.read_text())
        schedule["runs"].append(dict(schedule["runs"][0]))
        manifest.write_text(json.dumps(schedule))
        with self.assertRaisesRegex(EvidenceError, "development record count differs"):
            development_inputs(self.development, self.sources.resolve())

    def test_fails_closed_for_changed_sample(self) -> None:
        bundle_path = self.development / "bundles/synthetic-00.ordinary.bundle.json"
        bundle = json.loads(bundle_path.read_text())
        bundle["sampledTexts"] = ["tampered synthetic sample"]
        bundle_path.write_text(json.dumps(bundle))
        report = json.loads((self.development / "source-generation-report.json").read_text())
        report["documents"][0]["bundleSHA256"] = sha256(bundle_path)
        (self.development / "source-generation-report.json").write_text(json.dumps(report))
        with self.assertRaisesRegex(EvidenceError, "sample content digest mismatch"):
            development_inputs(self.development, self.sources.resolve())

    def test_rejects_source_path_outside_development_root(self) -> None:
        generation = self.development / "source-generation-report.json"
        report = json.loads(generation.read_text())
        report["documents"][0]["relativePath"] = "../other-source.epub"
        generation.write_text(json.dumps(report))
        with self.assertRaisesRegex(EvidenceError, "source outside named development root"):
            development_inputs(self.development, self.sources.resolve())

    def test_fails_closed_for_changed_historical_output(self) -> None:
        scheduled = self.rows[0][3]
        Path(scheduled["outputPath"]).write_text("{}")
        with self.assertRaisesRegex(EvidenceError, "frozen C output digest mismatch"):
            development_inputs(self.development, self.sources.resolve())

    def test_redacted_aggregate_preserves_abstentions(self) -> None:
        rows = [
            {"declaredLanguage": "de", "format": "pdf", "probeStatus": "retainedExtractionFailure"},
            {"declaredLanguage": "en", "format": "epub", "probeStatus": "completed",
             "completeDocument": {"status": "resolved", "language": "en"},
             "frozenSample": {"status": "undetermined", "reason": "insufficientText"}},
        ]
        result = aggregate(rows)
        self.assertEqual(result["overall"]["sampledAbstained"], 1)
        self.assertEqual(result["overall"]["retainedExtractionFailure"], 1)
        self.assertEqual(result["overall"]["documents"], 2)
        self.assertNotIn("sampledResolvedDifferentFromDeclared", result["overall"])
        self.assertNotIn("documentID", json.dumps(result))

    def test_redacted_aggregate_counts_host_drift_and_full_route_difference(self) -> None:
        result = aggregate([{
            "documentID": "private-document-id",
            "declaredLanguage": "en",
            "format": "epub",
            "probeStatus": "completed",
            "completeDocument": {"status": "resolved", "language": "it"},
            "frozenSample": {"status": "resolved", "language": "en"},
            "historicalCMatchesCurrentSample": False,
        }])
        self.assertEqual(result["overall"]["differentLanguage"], 1)
        self.assertEqual(result["overall"]["fullResolvedDifferentFromDeclared"], 1)
        self.assertEqual(result["overall"]["historicalCDriftOnCurrentHost"], 1)
        self.assertNotIn("private-document-id", json.dumps(result))

    def test_pdfkit_failure_diagnosis_preserves_adverse_denominator(self) -> None:
        rows = [
            {"documentID": "private-source", "declaredLanguage": "en", "format": "pdf",
             "probeStatus": "retainedExtractionFailure",
             "pdfkitFailureDiagnosis": {
                 "sourceSHA256": "private-hash", "pageCount": 1200,
                 "readablePageCount": 0,
             }},
            {"declaredLanguage": "de", "format": "pdf",
             "probeStatus": "retainedExtractionFailure"},
        ]
        summary = aggregate(rows)
        self.assertEqual(summary["overall"]["documents"], 2)
        self.assertEqual(summary["overall"]["retainedExtractionFailure"], 2)
        self.assertEqual(summary["overall"]["pdfkitFailureDiagnosed"], 1)
        self.assertEqual(summary["overall"]["pdfkitFailureZeroReadablePages"], 1)
        self.assertNotIn("private-source", json.dumps(summary))
        self.assertNotIn("private-hash", json.dumps(summary))
        self.assertNotIn("1200", json.dumps(summary))

    def test_non_pdf_extraction_failure_skips_pdfkit_diagnosis(self) -> None:
        source = {
            "documentID": "synthetic-failure", "declaredLanguage": "de",
            "format": "epub", "disposition": "extractionFailure",
            "sourceSHA256": "synthetic-hash", "source": self.root / "missing.epub",
        }
        with mock.patch("probe_representative_book_natural_language_routing.subprocess.run") as run:
            details = compare([source], self.root / "unused-probe", self.root)
        run.assert_not_called()
        self.assertEqual(aggregate(details)["overall"], {
            "documents": 1, "retainedExtractionFailure": 1,
        })


if __name__ == "__main__":
    unittest.main()
