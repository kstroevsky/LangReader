#!/usr/bin/env python3
"""Read-only E03 natural-source routing comparison on the frozen development frame.

The inputs are private, source-hash-checked development records. Detailed results
stay under ignored .build, and stdout contains aggregate counts only.
"""
from __future__ import annotations

import argparse
from collections import Counter
import hashlib
import json
from pathlib import Path
import platform
import subprocess


REPO = Path(__file__).resolve().parents[1]
DEFAULT_DEVELOPMENT = REPO / ".build/representative-book-probability-audit-20261009/development"
DEFAULT_REPORT = REPO / ".build/representative-book-natural-language-routing/private-report.json"


class EvidenceError(Exception):
    """A source or provenance constraint failed without disclosing private paths."""


def require(condition: bool, message: str) -> None:
    if not condition:
        raise EvidenceError(message)


def sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as source:
        for chunk in iter(lambda: source.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def read_json(path: Path) -> dict:
    return json.loads(path.read_text())


def sampled_digest(texts: list[str]) -> str:
    return hashlib.sha256("\n\x1e\n".join(texts).encode("utf-8")).hexdigest()


def development_inputs(development: Path, source_root: Path) -> tuple[dict, list[dict]]:
    """Verify all 20 frozen identities before any document is extracted."""
    frame = read_json(development / "source-frame.json")
    generated = read_json(development / "source-generation-report.json")
    schedule = read_json(development / "scheduled-run-manifest.json")
    bundle_index = read_json(development / "bundle-index.json")
    frame_rows = {r["documentID"]: r for r in frame["documents"]}
    generated_rows = {r["documentID"]: r for r in generated["documents"]}
    automatic_runs = [r for r in schedule["runs"] if r["mode"] == "C-automatic"]
    automatic_rows = {r["documentID"]: r for r in automatic_runs}
    require(frame["role"] == "development", "unexpected frame role")
    require(schedule["frameSHA256"] == frame["frameSHA256"], "frame and schedule differ")
    require(len(frame["documents"]) == len(frame_rows) ==
            len(generated["documents"]) == len(generated_rows) ==
            len(automatic_runs) == len(automatic_rows) == 20,
            "development record count differs")
    require(frame_rows.keys() == generated_rows.keys() == automatic_rows.keys(),
            "development document sets differ")

    records = []
    for document_id, row in sorted(frame_rows.items()):
        report = generated_rows[document_id]
        scheduled = automatic_rows[document_id]
        require(row["sourceSHA256"] == report["sourceSHA256"] == scheduled["sourceSHA256"],
                "source identity disagreement")
        require(row["sourceFormat"] in ("pdf", "epub"), "unexpected source format")
        relative = Path(report["relativePath"])
        source = (source_root / relative).resolve()
        require(not relative.is_absolute() and source.is_relative_to(source_root),
                "source outside named development root")
        require(source.is_file(), "development source missing")
        require(source.suffix.lower() == "." + row["sourceFormat"],
                "source format disagreement")
        require(sha256(source) == row["sourceSHA256"], "development source SHA-256 mismatch")

        record = {
            "documentID": document_id,
            "declaredLanguage": row["language"],
            "format": row["sourceFormat"],
            "disposition": row["disposition"],
            "sourceSHA256": row["sourceSHA256"],
            "source": source,
        }
        if row["disposition"] == "extractionFailure":
            require(scheduled["status"] == "extractionFailure", "failure disposition changed")
            require(document_id not in bundle_index, "failed source unexpectedly has bundle")
        else:
            require(row["disposition"] == "eligible", "unexpected source disposition")
            require(scheduled["status"] == "validOutput", "eligible output status changed")
            bundle_path = (development / "bundles" / f"{document_id}.ordinary.bundle.json")
            require(bundle_path.is_file(), "frozen bundle missing")
            require(str(bundle_path.resolve()) == bundle_index.get(document_id),
                    "bundle index path disagreement")
            require(sha256(bundle_path) == report["bundleSHA256"], "bundle digest mismatch")
            bundle = read_json(bundle_path)
            require(bundle["documentAlias"] == document_id, "bundle identity disagreement")
            require(bundle["sourceSHA256"] == row["sourceSHA256"], "bundle source disagreement")
            require(bundle["sampledTextSHA256"] == row["sampledTextSHA256"]
                    == report["sampledTextSHA256"], "sample hash disagreement")
            require(sampled_digest(bundle["sampledTexts"]) == row["sampledTextSHA256"],
                    "sample content digest mismatch")
            require(bundle["sampledUnitNumbers"] == row["sampledUnitNumbers"] and
                    bundle["sourceUnitCount"] == row["sourceUnitCount"],
                    "sample provenance disagreement")
            require(bundle["documentFormat"] == row["sourceFormat"] and
                    bundle["languageCode"] == row["language"] and
                    bundle["dataRole"] == "development", "bundle metadata disagreement")

            historical_path = Path(scheduled["outputPath"]).resolve()
            require(historical_path.is_relative_to(REPO / ".build") and historical_path.is_file(),
                    "frozen C output unavailable")
            require(sha256(historical_path) == scheduled["outputSHA256"],
                    "frozen C output digest mismatch")
            historical = read_json(historical_path)
            require(historical["sourceSHA256"] == row["sourceSHA256"] and
                    historical["sampledTextSHA256"] == row["sampledTextSHA256"],
                    "frozen C output source identity mismatch")
            record["bundle"] = bundle_path
            record["historicalDecision"] = historical["languageDecision"]
        records.append(record)
    return schedule, records


def compile_probe(build: Path) -> Path:
    build.mkdir(parents=True, exist_ok=True)
    commands = [
        ["bash", "scripts/build_core_module.sh", str(build), "-O", "-warnings-as-errors"],
        [
            "xcrun", "swiftc", "-swift-version", "6", "-parse-as-library",
            "-package-name", "LeafReader", "-warnings-as-errors", "-O",
            "-I", str(build), "-L", str(build), "-lLeafReaderCore",
            "-framework", "PDFKit", "-framework", "CryptoKit", "-framework", "NaturalLanguage",
            str(REPO / "Sources/LeafReaderApp/VocabularyReview/AppleVocabularyLanguageRecognizer.swift"),
            str(REPO / "scripts/probe_representative_book_natural_language_routing.swift"),
            "-o", str(build / "natural-language-probe"),
        ],
    ]
    for command in commands:
        result = subprocess.run(command, cwd=REPO, capture_output=True, text=True)
        if result.returncode:
            # Compiler diagnostics mention repository source, never private book paths.
            raise EvidenceError("Swift probe compilation failed\n" + result.stderr[-4000:])
    return build / "natural-language-probe"


def compare(records: list[dict], executable: Path, report_dir: Path) -> list[dict]:
    details = []
    for record in records:
        detail = {k: record[k] for k in (
            "documentID", "declaredLanguage", "format", "disposition", "sourceSHA256"
        )}
        if record["disposition"] == "eligible":
            private_output = report_dir / f"{record['documentID']}.probe.json"
            result = subprocess.run(
                [str(executable), str(record["source"]), str(record["bundle"]), str(private_output)],
                cwd=REPO, capture_output=True, text=True,
            )
            if result.returncode:
                detail["probeStatus"] = "extractionOrDetectorFailure"
            else:
                observed = read_json(private_output)
                detail["probeStatus"] = "completed"
                detail["completeDocument"] = observed["completeDocument"]
                detail["frozenSample"] = observed["frozenSample"]
                detail["completeDocumentUnitCount"] = observed["completeDocumentUnitCount"]
                detail["completeDocumentTextSHA256"] = observed["completeDocumentTextSHA256"]
                if "epubAuxiliaryRegionDetection" in observed:
                    detail["epubAuxiliaryRegionDetection"] = observed["epubAuxiliaryRegionDetection"]
                    detail["completeDocumentCharacterCount"] = observed["completeDocumentCharacterCount"]
                detail["historicalC"] = record["historicalDecision"]
                require(observed["sourceSHA256"] == detail["sourceSHA256"],
                        "probe source identity disagreement")
                require(observed["sampledTextSHA256"] ==
                        read_json(record["bundle"])["sampledTextSHA256"],
                        "probe sample identity disagreement")
                expected = observed["frozenSample"]
                historical = record["historicalDecision"]
                detail["historicalCMatchesCurrentSample"] = (
                    historical["status"] == expected["status"] and
                    historical.get("routedLanguage") == expected.get("language") and
                    historical.get("undeterminedReason") == expected.get("reason")
                )
        else:
            detail["probeStatus"] = "retainedExtractionFailure"
            if record["format"] != "pdf":
                details.append(detail)
                continue
            private_output = report_dir / f"{record['documentID']}.pdfkit.json"
            result = subprocess.run(
                [str(executable), "--pdfkit-failure", str(record["source"]),
                 record["sourceSHA256"], str(private_output)],
                cwd=REPO, capture_output=True, text=True,
            )
            require(result.returncode == 0 and private_output.is_file(),
                    "frozen PDFKit failure diagnosis could not complete")
            observed = read_json(private_output)
            require(observed["sourceSHA256"] == detail["sourceSHA256"],
                    "PDFKit failure diagnosis source identity differs")
            require(observed["opened"] and observed["pageCount"] > 0 and
                    observed["presentPageCount"] == observed["pageCount"] and
                    0 <= observed["readablePageCount"] <= observed["presentPageCount"],
                    "PDFKit failure diagnosis has invalid page accounting")
            detail["pdfkitFailureDiagnosis"] = observed
        details.append(detail)
    return details


def aggregate(details: list[dict]) -> dict:
    """Aggregate without paths, document IDs, private text or source digests."""
    counts: Counter = Counter()
    groups: dict[str, Counter] = {}
    for row in details:
        group = f"{row['declaredLanguage']}-{row['format']}"
        tally = groups.setdefault(group, Counter())
        if row["probeStatus"] != "completed":
            outcome = row["probeStatus"]
            diagnosis = row.get("pdfkitFailureDiagnosis")
            if diagnosis is not None:
                tally["pdfkitFailureDiagnosed"] += 1
                counts["pdfkitFailureDiagnosed"] += 1
                if diagnosis["readablePageCount"] == 0:
                    tally["pdfkitFailureZeroReadablePages"] += 1
                    counts["pdfkitFailureZeroReadablePages"] += 1
        else:
            full = row["completeDocument"]
            sample = row["frozenSample"]
            full_language = full.get("language")
            sampled_language = sample.get("language")
            if full_language is None or sampled_language is None:
                outcome = "fullAbstained" if full_language is None else "sampledAbstained"
                if full_language is None and sampled_language is None:
                    outcome = "bothAbstained"
            else:
                outcome = "sameLanguage" if full_language == sampled_language else "differentLanguage"
            if full_language is not None and full_language != row["declaredLanguage"]:
                tally["fullResolvedDifferentFromDeclared"] += 1
                counts["fullResolvedDifferentFromDeclared"] += 1
            if sampled_language is not None and sampled_language != row["declaredLanguage"]:
                tally["sampledResolvedDifferentFromDeclared"] += 1
                counts["sampledResolvedDifferentFromDeclared"] += 1
            if row.get("historicalCMatchesCurrentSample") is False:
                tally["historicalCDriftOnCurrentHost"] += 1
                counts["historicalCDriftOnCurrentHost"] += 1
        counts[outcome] += 1
        tally[outcome] += 1
        tally["documents"] += 1
        counts["documents"] += 1
    return {"overall": dict(sorted(counts.items())),
            "byLanguageFormat": {g: dict(sorted(c.items())) for g, c in sorted(groups.items())}}


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--source-root", required=True, type=Path)
    parser.add_argument("--development-root", type=Path, default=DEFAULT_DEVELOPMENT)
    parser.add_argument("--private-report", type=Path, default=DEFAULT_REPORT)
    parser.add_argument("--probe-executable", type=Path,
                        help="optional already-built Swift probe for a local rerun")
    args = parser.parse_args()
    development = args.development_root.resolve()
    source_root = args.source_root.resolve()
    report_path = args.private_report.resolve()
    require(report_path.is_relative_to(REPO / ".build"), "private report must remain in ignored .build")
    require(development.is_relative_to(REPO / ".build"), "development evidence must be private")
    schedule, records = development_inputs(development, source_root)
    executable = args.probe_executable or compile_probe(report_path.parent / "build")
    require(executable.is_file(), "language probe executable unavailable")
    report_path.parent.mkdir(parents=True, exist_ok=True)
    details = compare(records, executable, report_path.parent)
    summary = aggregate(details)
    private = {
        "kind": "frozen-development-full-document-versus-sample-v1",
        "frameSHA256": schedule["frameSHA256"],
        "scheduledRunManifestSHA256": schedule["scheduledRunManifestSHA256"],
        "runtime": platform.platform(),
        "detector": "VocabularyLanguageDetector.resolution",
        "recognizer": "AppleVocabularyLanguageRecognizer adapter-policy-v1",
        "summary": summary,
        "documents": details,
    }
    report_path.write_text(json.dumps(private, indent=2, sort_keys=True) + "\n")
    print(json.dumps(summary, indent=2, sort_keys=True))
    require(summary["overall"].get("extractionOrDetectorFailure", 0) == 0,
            "one or more source probes could not complete")


if __name__ == "__main__":
    try:
        main()
    except EvidenceError as error:
        raise SystemExit(f"E03 natural-source probe stopped: {error}") from None
    except (OSError, json.JSONDecodeError, KeyError, TypeError):
        # Raw exceptions may include private document paths or evidence content.
        raise SystemExit("E03 natural-source probe stopped: unreadable or malformed private evidence") from None
