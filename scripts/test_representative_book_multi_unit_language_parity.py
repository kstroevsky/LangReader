#!/usr/bin/env python3
"""Exercise source-bound language parity with unsampled PDF/EPUB source units.

All sources are generated in a temporary directory from the existing CC0
VocabularyPreparation inputs. The original fixtures and frozen evidence stay
unchanged. The complete-document and sampled-text detectors are distinct probes.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import platform
import tempfile
from pathlib import Path

from generate_vocabulary_preparation_fixtures import (
    SOURCE_ROOT,
    build_epub,
    build_pdf,
    source_blocks,
)
from run_representative_book_checkpoint_exports import export_bundles
from test_representative_book_full_document_scope_gap import (
    make_gap_sources,
    scope_gap_report,
    verify_modes,
)
from test_representative_book_source_bound_language_parity import (
    REPO,
    check_projection_comparison_guard,
    compile_probe,
    inspect_export_runs,
    run,
    split_partitions,
    verify_current_core_projections,
)


BODY_REPETITIONS = 8


def hash_bytes(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def make_sources(directory: Path) -> list[dict]:
    fixtures = []
    for language in ("en", "de"):
        blocks = source_blocks(language)
        repeated = [blocks[0], *(blocks[1:] * BODY_REPETITIONS)]
        for fmt, data in (
            ("pdf", build_pdf(repeated)),
            ("epub", build_epub(language, repeated)),
        ):
            alias = f"multi-unit-{language}-{fmt}"
            path = directory / f"{alias}.{fmt}"
            path.write_bytes(data)
            fixtures.append({
                "alias": alias,
                "format": fmt,
                "language": language,
                "path": path,
                "byte_count": len(data),
                "sha256": hash_bytes(data),
                "originalSourceTextSHA256": hash_bytes((SOURCE_ROOT / f"{language}.txt").read_bytes()),
            })
    return fixtures


def check_multi_unit_scope(fixture: dict, bundle: dict, probe: dict) -> None:
    alias = fixture["alias"]
    unit_count = bundle["sourceUnitCount"]
    assert unit_count >= 3, (alias, "requires at least one unsampled source unit", unit_count)
    assert bundle["sampledUnitNumbers"] == [1, unit_count], (alias, "even-spaced source sampling")
    assert probe["sampledUnitCount"] == len(bundle["sampledTexts"]) == 2, alias
    assert probe["fullDocumentTextSHA256"] != probe["sampledTextSHA256"], (
        alias, "complete and sampled content must differ"
    )
    assert probe["samplingPolicy"] == "deterministic-even-spacing-v1", alias
    core = verify_current_core_projections(probe, fixture["language"])
    assert core["completeRequested"]["recordCount"] > core["sampledRequested"]["recordCount"], (
        alias, "complete document must include additional occurrences"
    )
    if fixture["format"] == "pdf":
        assert bundle["sourceUnitKind"] == "pdf-page", alias
        assert probe["fullDocumentUnitCount"] == unit_count, alias
    else:
        assert bundle["sourceUnitKind"] == "epub-paragraph-pack-v1", alias
        # The complete-document EPUB detector receives one Web plain-text blob.
        # The source sampler separately packs it into 8,000-character units.
        assert probe["fullDocumentUnitCount"] == 1, alias


def main() -> None:
    check_projection_comparison_guard()
    parser = argparse.ArgumentParser()
    parser.add_argument("--report-json", type=Path, help="save multi-unit four-mode results")
    parser.add_argument("--scope-gap-report-json", type=Path,
                        help="save controlled complete-document versus sampled-text divergence")
    args = parser.parse_args()

    with tempfile.TemporaryDirectory(prefix="leafreader-multi-unit-language-") as raw:
        directory = Path(raw)
        fixtures = make_sources(directory)
        scope_gap_fixtures = make_gap_sources(directory)
        build = directory / "build"
        build.mkdir()
        executable = compile_probe(build)
        bundles = []
        probes = {}
        for index, fixture in enumerate(fixtures + scope_gap_fixtures):
            source = fixture["path"]
            assert source.stat().st_size == fixture["byte_count"], fixture["alias"]
            assert hash_bytes(source.read_bytes()) == fixture["sha256"], fixture["alias"]
            alias = fixture["alias"]
            bundle_path = directory / f"{alias}.json"
            probe_path = directory / f"{alias}-probe.json"
            run([str(executable), str(source), alias, fixture["language"], str(bundle_path), str(probe_path)])
            bundle = json.loads(bundle_path.read_text())
            probes[alias] = json.loads(probe_path.read_text())
            if index < len(fixtures):
                check_multi_unit_scope(fixture, bundle, probes[alias])
            bundles.append(bundle_path)

        outputs = directory / "exports"
        export_bundles(REPO, bundles, outputs, ["A", "B", "C"], fidelity_test=True)
        rows = []
        for fixture, path in zip(fixtures, bundles):
            bundle = json.loads(path.read_text())
            selected = inspect_export_runs(fixture, bundle, probes[fixture["alias"]], outputs)
            for row in selected:
                row["sourceUnitCount"] = bundle["sourceUnitCount"]
                row["sampledUnitNumbers"] = bundle["sampledUnitNumbers"]
                row["unsampledSourceUnitCount"] = (
                    bundle["sourceUnitCount"] - len(bundle["sampledUnitNumbers"])
                )
            rows.extend(selected)
            print(
                f"{fixture['alias']}: complete={probes[fixture['alias']]['fullDocumentLanguage']}, "
                f"sampled={probes[fixture['alias']]['sampledLanguage']}, "
                f"source units={bundle['sourceUnitCount']}, "
                + ", ".join(f"{row['mode']}={row['recordCount']}" for row in selected)
            )

        scope_gap_rows = []
        for fixture, path in zip(scope_gap_fixtures, bundles[len(fixtures):]):
            bundle = json.loads(path.read_text())
            assert bundle["sourceSHA256"] == fixture["sha256"]
            scope_gap_rows.extend(
                verify_modes(fixture["language"], bundle, probes[fixture["alias"]], outputs)
            )
        assert len(scope_gap_rows) == 8

        # This controlled German PDF emits actual split partitions in the
        # measured Apple NLP runtime, so compare their membership across B/C.
        positive_alias = "multi-unit-de-pdf"
        def exported(mode: str) -> dict:
            checkpoint, language_mode = mode.split("-")
            return json.loads(
                (outputs / positive_alias / f"checkpoint-{checkpoint.lower()}-{language_mode}.json")
                .read_text()
            )

        assert not exported("A-requested")["splitEvents"]
        positive_splits = split_partitions(exported("B-requested"))
        assert positive_splits, "multi-unit fixture must exercise an actual split"
        assert positive_splits == split_partitions(exported("C-requested"))
        assert positive_splits == split_partitions(exported("C-automatic"))

        assert len(fixtures) == 4 and len(rows) == 16
        if args.scope_gap_report_json:
            args.scope_gap_report_json.parent.mkdir(parents=True, exist_ok=True)
            args.scope_gap_report_json.write_text(
                json.dumps(scope_gap_report(scope_gap_fixtures, scope_gap_rows), indent=2, sort_keys=True)
                + "\n"
            )
        if args.report_json:
            args.report_json.parent.mkdir(parents=True, exist_ok=True)
            args.report_json.write_text(json.dumps({
                "kind": "controlled-source-bound-multi-unit-language-parity-v1",
                "sourceFixtureSet": "VocabularyPreparation CC0 repeated-body development probes",
                "generation": {
                    "bodyRepetitions": BODY_REPETITIONS,
                    "sourceGeneratorSHA256": hash_bytes(
                        (REPO / "scripts/generate_vocabulary_preparation_fixtures.py").read_bytes()
                    ),
                    "sourceTextsSHA256": {
                        fixture["language"]: fixture["originalSourceTextSHA256"] for fixture in fixtures
                    },
                    "sourceByteCounts": {fixture["alias"]: fixture["byte_count"] for fixture in fixtures},
                },
                "host": platform.platform(),
                "currentCoreProjections": {
                    fixture["alias"]: verify_current_core_projections(
                        probes[fixture["alias"]], fixture["language"]
                    ) for fixture in fixtures
                },
                "rows": rows,
            }, indent=2, sort_keys=True) + "\n")
    print("controlled multi-unit parity passed (16 matching + 8 scope-gap mode rows)")


if __name__ == "__main__":
    main()
