#!/usr/bin/env python3
"""Test C automatic abstention when sampled units omit readable document prose.

The temporary PDFs use licensed CC0 EN/DE fixture paragraphs on interior pages.
The production language companion sees those pages, while the unchanged
historical checkpoint exporter receives only the first and last PDF pages.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import platform
import tempfile
import textwrap
from pathlib import Path

from generate_vocabulary_preparation_fixtures import SOURCE_ROOT, pdf_hex, source_blocks
from run_representative_book_checkpoint_exports import export_bundles
from test_representative_book_source_bound_language_parity import (
    REPO, check_projection_comparison_guard, compare_projection_records, compile_probe,
    run, verify_current_core_projections,
)


def digest(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def build_sparse_pdf(interior_text: str) -> bytes:
    """Emit seven readable PDF pages with prose only in the five inner pages."""
    pages = ["Cover", *([interior_text] * 5), "End"]
    objects: dict[int, bytes] = {
        1: b"<< /Type /Catalog /Pages 2 0 R >>",
        3: b"<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica /Encoding /WinAnsiEncoding >>",
    }
    page_ids = []
    for index, page_text in enumerate(pages):
        page_id = 4 + index * 2
        content_id = page_id + 1
        page_ids.append(page_id)
        lines = textwrap.wrap(page_text, width=80, break_long_words=False)
        assert 0 < len(lines) < 40
        content = [b"BT"]
        for line_index, line in enumerate(lines):
            content.append(
                f"/F1 10 Tf 1 0 0 1 72 {742 - line_index * 15} Tm <{pdf_hex(line)}> Tj".encode("ascii")
            )
        content.append(b"ET")
        stream = b"\n".join(content) + b"\n"
        objects[page_id] = (
            f"<< /Type /Page /Parent 2 0 R /MediaBox [0 0 612 792] "
            f"/Resources << /Font << /F1 3 0 R >> >> /Contents {content_id} 0 R >>"
        ).encode("ascii")
        objects[content_id] = (
            f"<< /Length {len(stream)} >>\nstream\n".encode("ascii") + stream + b"endstream"
        )
    kids = " ".join(f"{value} 0 R" for value in page_ids)
    objects[2] = f"<< /Type /Pages /Kids [{kids}] /Count {len(page_ids)} >>".encode("ascii")

    data = bytearray(b"%PDF-1.4\n%\xE2\xE3\xCF\xD3\n")
    offsets = [0] * (max(objects) + 1)
    for number in sorted(objects):
        offsets[number] = len(data)
        data.extend(f"{number} 0 obj\n".encode("ascii"))
        data.extend(objects[number])
        data.extend(b"\nendobj\n")
    xref = len(data)
    data.extend(f"xref\n0 {len(offsets)}\n".encode("ascii"))
    data.extend(b"0000000000 65535 f\n")
    for offset in offsets[1:]:
        data.extend(f"{offset:010d} 00000 n\n".encode("ascii"))
    data.extend(
        f"trailer\n<< /Size {len(offsets)} /Root 1 0 R >>\n"
        f"startxref\n{xref}\n%%EOF\n".encode("ascii")
    )
    return bytes(data)


def make_gap_sources(directory: Path) -> list[dict]:
    fixtures = []
    for language in ("en", "de"):
        alias = f"interior-prose-{language}-pdf"
        content = build_sparse_pdf(" ".join(source_blocks(language)[1:3]))
        source_path = directory / f"{alias}.pdf"
        source_path.write_bytes(content)
        fixtures.append({
            "alias": alias,
            "language": language,
            "format": "pdf",
            "path": source_path,
            "byte_count": len(content),
            "sha256": digest(content),
            "originalSourceTextSHA256": digest((SOURCE_ROOT / f"{language}.txt").read_bytes()),
        })
    return fixtures


def verify_modes(language: str, bundle: dict, probe: dict, outputs: Path) -> list[dict]:
    alias = bundle["documentAlias"]
    assert probe["sourceSHA256"] == bundle["sourceSHA256"]
    assert probe["sampledTextSHA256"] == bundle["sampledTextSHA256"]
    assert bundle["sampledUnitNumbers"] == [1, 7]
    assert bundle["sourceUnitCount"] == probe["fullDocumentUnitCount"] == 7
    assert probe["fullDocumentTextSHA256"] != probe["sampledTextSHA256"]
    assert probe["fullDocumentLanguage"] == language, (alias, "complete-document detector")
    assert probe["sampledLanguage"] is None, (alias, "sampled-text detector must abstain")
    assert len(" ".join(bundle["sampledTexts"]).strip()) < 40
    current_core = verify_current_core_projections(probe, language)
    assert current_core["completeRequested"]["recordCount"] > 2
    assert current_core["completeAutomatic"]["recordCount"] > 2
    assert current_core["sampledRequested"]["recordCount"] == 2
    assert current_core["sampledAutomatic"]["recordCount"] == 0

    rows = []
    for mode in ("A-requested", "B-requested", "C-requested", "C-automatic"):
        checkpoint, selection = mode.split("-")
        export = json.loads((outputs / alias / f"checkpoint-{checkpoint.lower()}-{selection}.json").read_text())
        decision = export["languageDecision"]
        assert export["sourceSHA256"] == bundle["sourceSHA256"]
        assert export["sampledTextSHA256"] == bundle["sampledTextSHA256"]
        assert export["sampledUnitNumbers"] == [1, 7]
        assert export["sourceUnitCount"] == 7
        assert decision["requestedLanguage"] == language
        if selection == "automatic":
            assert decision["status"] == "undetermined", (alias, mode, decision)
            assert decision.get("routedLanguage") is None
            assert decision.get("detectedLanguage") is None
            assert decision["provenance"] == "automaticDetection"
            assert decision["undeterminedReason"] == "insufficientText"
            assert export["executionStatus"] == "completedWithUndeterminedLanguage"
            assert not export["records"] and not export["splitEvents"]
            assert probe["currentCoreProjections"]["sampledAutomatic"]["status"] == "undetermined"
        else:
            assert decision["status"] == "resolved"
            assert decision["routedLanguage"] == language
            assert export["executionStatus"] == "completed"
            assert len(export["records"]) == 2, (alias, mode, "requested positive control")
            assert not export["splitEvents"], (alias, mode, "cover/end control should not split")
        same_scope = None
        if checkpoint == "C":
            current = probe["currentCoreProjections"][f"sampled{selection.capitalize()}"]
            if selection == "requested":
                assert current["runtime"] == export["environment"]["naturalLanguageRuntime"]
            same_scope = compare_projection_records(current["records"], export["records"])
            assert same_scope["differenceCount"] == 0, (alias, mode, same_scope)
        rows.append({
            "fixture": alias,
            "mode": mode,
            "sourceSHA256": bundle["sourceSHA256"],
            "sourceUnitCount": bundle["sourceUnitCount"],
            "sampledUnitNumbers": bundle["sampledUnitNumbers"],
            "fullDocumentTextSHA256": probe["fullDocumentTextSHA256"],
            "sampledTextSHA256": probe["sampledTextSHA256"],
            "fullDocumentProbeScope": probe["fullDocumentProbeScope"],
            "exporterLanguageProbeScope": probe["exporterLanguageProbeScope"],
            "exporterProcessingScope": probe["exporterProcessingScope"],
            "fullDocumentDetectedLanguage": probe["fullDocumentLanguage"],
            "sampledDetectedLanguage": probe["sampledLanguage"],
            "languageDecisionStatus": decision["status"],
            "languageDecisionProvenance": decision["provenance"],
            "undeterminedReason": decision.get("undeterminedReason"),
            "routedLanguage": decision.get("routedLanguage"),
            "executionStatus": export["executionStatus"],
            "recordCount": len(export["records"]),
            "splitEventCount": len(export["splitEvents"]),
            "currentCoreCompleteDocument": {
                key: current_core[key] for key in ("completeRequested", "completeAutomatic")
            },
            "currentCoreSameSampledScope": same_scope,
            "environment": export["environment"],
        })
    return rows


def scope_gap_report(fixtures: list[dict], rows: list[dict]) -> dict:
    return {
        "kind": "controlled-full-document-versus-sampled-scope-gap-v1",
        "sourceFixtureSet": "VocabularyPreparation CC0 synthetic interior-prose PDFs",
        "sourceGeneratorSHA256": digest(Path(__file__).read_bytes()),
        "sourceTextsSHA256": {
            fixture["language"]: fixture["originalSourceTextSHA256"] for fixture in fixtures
        },
        "host": platform.platform(),
        "rows": rows,
    }


def main() -> None:
    check_projection_comparison_guard()
    parser = argparse.ArgumentParser()
    parser.add_argument("--report-json", type=Path)
    args = parser.parse_args()

    with tempfile.TemporaryDirectory(prefix="leafreader-full-document-scope-gap-") as raw:
        directory = Path(raw)
        build = directory / "build"
        build.mkdir()
        executable = compile_probe(build)
        bundles = []
        probes = {}
        fixtures = make_gap_sources(directory)
        for fixture in fixtures:
            alias = fixture["alias"]
            bundle_path = directory / f"{alias}.json"
            probe_path = directory / f"{alias}-probe.json"
            run([str(executable), str(fixture["path"]), alias, fixture["language"],
                 str(bundle_path), str(probe_path)])
            bundle = json.loads(bundle_path.read_text())
            assert bundle["sourceSHA256"] == fixture["sha256"]
            bundles.append(bundle_path)
            probes[alias] = json.loads(probe_path.read_text())

        output_dir = directory / "exports"
        export_bundles(REPO, bundles, output_dir, ["A", "B", "C"], fidelity_test=True)
        rows = []
        for bundle_path in bundles:
            bundle = json.loads(bundle_path.read_text())
            alias = bundle["documentAlias"]
            selected = verify_modes(bundle["languageCode"], bundle, probes[alias], output_dir)
            rows.extend(selected)
            print(f"{alias}: complete={probes[alias]['fullDocumentLanguage']}, "
                  f"sampled=undetermined, C automatic=undetermined")

        assert len(rows) == 8
        if args.report_json:
            args.report_json.parent.mkdir(parents=True, exist_ok=True)
            args.report_json.write_text(
                json.dumps(scope_gap_report(fixtures, rows), indent=2, sort_keys=True) + "\n"
            )
    print("controlled full-document/sampled-scope divergence passed (8 mode rows)")


if __name__ == "__main__":
    main()
