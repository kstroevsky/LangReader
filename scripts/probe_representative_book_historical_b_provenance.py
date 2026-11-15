#!/usr/bin/env python3
"""Reproduce frozen historical B anchors with private, development-only traces.

This probe never modifies historical checkpoints or experiment outputs. Upstream
resolution-route counts are emitted only after full physical-occurrence replay
fidelity is established for all eligible development documents.
"""

from __future__ import annotations

import argparse
from collections import Counter, defaultdict
import hashlib
import json
import math
from pathlib import Path
import platform
import re
import subprocess
import tempfile
import unicodedata

import regex

from prepare_representative_book_checkpoint_source import prepare_checkpoint_source
from prepare_representative_book_historical_b_provenance import B_REVISION, instrument_historical_b
from build_representative_book_development_feasibility import _lemma_anchor_group_observation
from probe_representative_book_natural_language_routing import sha256, sampled_digest
from representative_book_probability_audit_contract import (
    validate_frame,
    validate_run_dispositions,
)
from run_representative_book_checkpoint_exports import archive_checkpoint


REPO = Path(__file__).resolve().parents[1]
BUILD_ROOT = (REPO / ".build").resolve()
DEFAULT_DEVELOPMENT = BUILD_ROOT / "representative-book-probability-audit-20261009/development"
DEFAULT_SCHEDULE = BUILD_ROOT / "representative-book-probability-audit-20261114/development"
DEFAULT_REPORT = BUILD_ROOT / "representative-book-historical-b-provenance/private-report.json"
EXPECTED_SOURCES = 20
EXPECTED_ELIGIBLE = 18
EXPECTED_OCCURRENCES = 70104
EXPECTED_EMITTED_B = 73131
EXPECTED_UNIQUE_TO_ABSENT = 46130
EXPECTED_EXACT_SURFACE_LOSSES = 39864
EXPECTED_LEMMA_LOSSES = 6266
EXPECTED_HISTORICAL_CONTEXT_DIFFERENCES = 13
HISTORICAL_LINE_WRAP_PATTERN = re.compile(r"[‐-‒–—-]\s+")
# Tag-shape categories use the archived word-token syntax. NFC and Unicode
# lowercasing are an observational text comparison independent of the Swift
# resolver's locale-specific decision.
SINGLE_WORD_PATTERN = regex.compile(
    r"\p{L}[\p{L}\p{M}]*(?:['’–—-](?=\p{L})\p{L}[\p{L}\p{M}]*)*"
)
FROZEN_FRAME_SHA256 = "47e36ff9da76fbcb0269b2d3fefe6d9c16ae0b3b816904921cb12118cb1938d9"
NOVEMBER_SCHEDULE_SHA256 = "724a100feb3a52ce69a290f656232aeadb976a3602d6d63d9d79b6fdeeadc88d"


class EvidenceError(Exception):
    """Private evidence or replay violated a public, source-safe invariant."""


def require(condition: bool, message: str) -> None:
    if not condition:
        raise EvidenceError(message)


def read_json(path: Path) -> dict:
    value = json.loads(path.read_text(encoding="utf-8"))
    require(isinstance(value, dict), "malformed evidence object")
    return value


def index_unique(rows: list[dict], field: str) -> dict[str, dict]:
    require(isinstance(rows, list), "malformed evidence inventory")
    result = {}
    for row in rows:
        require(isinstance(row, dict) and isinstance(row.get(field), str)
                and row[field] not in result, "duplicate or malformed evidence identity")
        result[row[field]] = row
    return result


def frozen_output(path: Path, digest: str, document: dict, bundle: dict,
                  checkpoint: str) -> dict:
    require(path.is_relative_to(BUILD_ROOT) and path.is_file(),
            "frozen checkpoint output unavailable")
    require(sha256(path) == digest, "frozen checkpoint output SHA-256 mismatch")
    output = read_json(path)
    require(output.get("schemaVersion") == 2
            and output.get("checkpoint") == {
                "id": checkpoint,
                "revision": {"A": "d74a198551f437814b6f305342c235523ecf8df3",
                             "B": B_REVISION}[checkpoint],
            }
            and output.get("languageMode") == "requested"
            and output.get("languageDecision", {}).get("requestedLanguage") == document["language"]
            and output.get("languageDecision", {}).get("routedLanguage") == document["language"]
            and output.get("languageDecision", {}).get("status") == "resolved"
            and output.get("executionStatus") == "completed"
            and output.get("documentAlias") == document["documentID"]
            and output.get("sourceSHA256") == document["sourceSHA256"]
            and output.get("sampledTextSHA256") == document["sampledTextSHA256"]
            and output.get("annotationSHA256") == bundle["annotationSHA256"]
            and output.get("candidateSelectionPolicyVersion") == document["candidateSelectionPolicyVersion"]
            and output.get("sampledUnitNumbers") == document["sampledUnitNumbers"]
            and output.get("sourceUnitCount") == document["sourceUnitCount"]
            and output.get("documentFormat") == document["sourceFormat"]
            and output.get("dataRole") == "development", "frozen export provenance mismatch")
    require(isinstance(output.get("records"), list), "frozen occurrence inventory malformed")
    return output


def validate_frozen_bundle_spans(frame: dict, bundles: dict) -> int:
    """Check raw occurrence spans and recorded contexts against hashed bundle bytes.

    The frozen frame has 13 historical 90-grapheme context derivation
    differences on this host. Retain that adverse baseline without changing
    frozen bytes, and require the exact known count for this development frame.
    """
    import regex

    different_contexts = 0
    for doc in frame["documents"]:
        if doc["disposition"] != "eligible":
            continue
        bundle = read_json(Path(bundles[doc["documentID"]]))
        require(all(bundle.get(bundle_key) == doc.get(doc_key) for bundle_key, doc_key in (
            ("sourceSHA256", "sourceSHA256"),
            ("sampledTextSHA256", "sampledTextSHA256"),
            ("languageCode", "language"),
            ("documentFormat", "sourceFormat"),
            ("dataRole", "dataRole"),
            ("panel", "panel"),
            ("candidateSelectionPolicyVersion", "candidateSelectionPolicyVersion"),
            ("sourceUnitCount", "sourceUnitCount"),
            ("sampledUnitNumbers", "sampledUnitNumbers"),
        )) and bundle.get("schemaVersion") == 2
                and bundle.get("containsExtractedProse") is True,
                "frozen bundle/frame metadata mismatch")
        texts = bundle.get("sampledTexts")
        require(isinstance(texts, list) and len(texts) == len(doc["sampledUnitNumbers"])
                and all(isinstance(value, str) for value in texts)
                and sampled_digest(texts) == doc["sampledTextSHA256"],
                "frozen sampled-text mismatch")
        by_unit: dict[int, list[dict]] = defaultdict(list)
        for row in doc["occurrences"]:
            by_unit[row["sampledUnitIndex"]].append(row)
        for unit, rows in by_unit.items():
            text = texts[unit]
            offsets = [0]
            for char in text:
                offsets.append(offsets[-1] + (2 if ord(char) > 0xFFFF else 1))
            by_utf16 = {position: index for index, position in enumerate(offsets)}
            graphemes = [m.start() for m in regex.finditer(r"\X", text)] + [len(text)]
            by_grapheme = {position: index for index, position in enumerate(graphemes)}
            for row in rows:
                start = by_utf16.get(row["utf16Location"])
                end = by_utf16.get(row["utf16Location"] + row["utf16Length"])
                require(start is not None and end is not None and start < end
                        and text[start:end] == row["surface"]
                        and start in by_grapheme and end in by_grapheme,
                        "frozen frame physical span mismatch")
                context = row.get("context")
                require(isinstance(context, str)
                        and hashlib.sha256(context.encode("utf-8")).hexdigest()
                        == row["contextFingerprint"],
                        "frozen frame context fingerprint mismatch")
                left = graphemes[max(0, by_grapheme[start] - 90)]
                right = graphemes[min(len(graphemes) - 1, by_grapheme[end] + 90)]
                if " ".join(text[left:right].split()) != context:
                    different_contexts += 1
    require(different_contexts == EXPECTED_HISTORICAL_CONTEXT_DIFFERENCES,
            "historical frame context-derivation difference count changed")
    return different_contexts


def development_inputs(development: Path, schedule_root: Path,
                       source_root: Path) -> tuple[dict, list[dict]]:
    """Validate all source and frozen B/A evidence before executing any probe."""
    require(development.is_relative_to(BUILD_ROOT)
            and schedule_root.is_relative_to(BUILD_ROOT),
            "development inputs must remain private")
    frame = read_json(development / "source-frame.json")
    generation = read_json(development / "source-generation-report.json")
    schedule = read_json(schedule_root / "scheduled-run-manifest.json")
    bundles = read_json(development / "bundle-index.json")
    validate_frame(frame)
    validate_run_dispositions(schedule, frame["documents"])
    require(frame["frameSHA256"] == FROZEN_FRAME_SHA256
            and schedule["scheduledRunManifestSHA256"] == NOVEMBER_SCHEDULE_SHA256
            and schedule["artifactKind"] == "scheduledRunManifest"
            and schedule["evidenceRoute"] == "probabilityAudit"
            and frame["role"] == "development" and frame["panel"] == "ordinaryOccurrence"
            and schedule["role"] == "development"
            and schedule["frameSHA256"] == frame["frameSHA256"]
            and generation["role"] == "development" and generation["panel"] == frame["panel"],
            "development frame provenance mismatch")
    docs = index_unique(frame["documents"], "documentID")
    generated = index_unique(generation["documents"], "documentID")
    runs = {(r["documentID"], r["mode"]): r for r in schedule["runs"]}
    require(len(docs) == len(generated) == EXPECTED_SOURCES
            and docs.keys() == generated.keys(), "development source inventory mismatch")
    require(sum(d["disposition"] == "eligible" for d in docs.values()) == EXPECTED_ELIGIBLE
            and sum(len(d["occurrences"]) for d in docs.values()) == EXPECTED_OCCURRENCES,
            "development occurrence frame mismatch")
    require(set(bundles) == {i for i, d in docs.items() if d["disposition"] == "eligible"},
            "development bundle inventory mismatch")
    # This frame predates the canonical validator's current context derivation.
    # Verify every raw span and context digest, retaining its 13 known differences.
    validate_frozen_bundle_spans(frame, bundles)

    eligible = []
    for identifier, doc in sorted(docs.items()):
        report = generated[identifier]
        require(report["sourceSHA256"] == doc["sourceSHA256"]
                and (doc["disposition"] == "extractionFailure"
                     or report["sampledTextSHA256"] == doc["sampledTextSHA256"]),
                "source generation provenance mismatch")
        relative = Path(report["relativePath"])
        source = (source_root / relative).resolve()
        require(not relative.is_absolute() and source.is_relative_to(source_root)
                and source.is_file() and source.suffix.lower() == f".{doc['sourceFormat']}",
                "development source unavailable or outside source root")
        require(sha256(source) == doc["sourceSHA256"], "development source SHA-256 mismatch")
        requested = [runs[(identifier, f"{checkpoint}-requested")] for checkpoint in ("A", "B")]
        for row in requested:
            require(row["sourceSHA256"] == doc["sourceSHA256"],
                    "scheduled source identity mismatch")
        if doc["disposition"] == "extractionFailure":
            require(not doc["occurrences"] and all(r["status"] == "extractionFailure"
                    for r in requested), "original extraction failure disposition changed")
            continue
        require(doc["disposition"] == "eligible" and all(r["status"] == "validOutput"
                for r in requested), "eligible scheduled disposition changed")
        bundle_path = Path(bundles[identifier]).resolve()
        require(bundle_path == (development / "bundles" /
                f"{identifier}.ordinary.bundle.json").resolve()
                and bundle_path.is_file() and sha256(bundle_path) == report["bundleSHA256"],
                "bundle path or SHA-256 mismatch")
        bundle = read_json(bundle_path)
        require(bundle["documentAlias"] == identifier
                and bundle["annotationSHA256"] == report["annotationSHA256"]
                and sampled_digest(bundle["sampledTexts"]) == doc["sampledTextSHA256"],
                "bundle identity or sampled-text mismatch")
        exports = {
            checkpoint: frozen_output(Path(r["outputPath"]).resolve(), r["outputSHA256"],
                                      doc, bundle, checkpoint)
            for checkpoint, r in zip(("A", "B"), requested)
        }
        eligible.append({"document": doc, "bundle": bundle_path,
                         "texts": bundle["sampledTexts"], "exports": exports})
    require(len(eligible) == EXPECTED_ELIGIBLE, "eligible development inventory mismatch")
    return schedule, eligible


def compile_probe(build_directory: Path) -> Path:
    """Build the archived B source with version-bound observation hooks."""
    build_directory.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(prefix="historical-b-source-", dir=build_directory) as temporary:
        root = Path(temporary)
        archive = root / "source"
        archive.mkdir()
        archive_checkpoint(REPO, B_REVISION, archive, include_c_app=False)
        prepare_checkpoint_source(archive, "B")
        instrument_historical_b(archive)
        built = root / "build"
        built.mkdir()
        commands = [
            (["bash", "scripts/build_core_module.sh", str(built), "-O", "-warnings-as-errors"], archive),
            (["xcrun", "swiftc", "-swift-version", "6", "-parse-as-library",
              "-package-name", "LeafReader", "-warnings-as-errors", "-O",
              "-I", str(built), "-L", str(built), "-lLeafReaderCore",
              "-framework", "NaturalLanguage", "-framework", "CryptoKit",
              str(REPO / "scripts/representative_book_checkpoint_export_common.swift"),
              str(REPO / "scripts/probe_representative_book_historical_b_provenance.swift"),
              "-o", str(build_directory / "historical-b-probe")], REPO),
        ]
        for stage, (command, cwd) in enumerate(commands, start=1):
            result = subprocess.run(command, cwd=cwd, capture_output=True, text=True)
            if result.returncode != 0:
                diagnostic = build_directory / f"historical-b-compile-stage-{stage}.private.log"
                diagnostic.write_text(result.stdout + result.stderr, encoding="utf-8")
                raise EvidenceError(f"archived B probe compilation failed at stage {stage}; "
                                    "see private compile diagnostic under .build")
    return build_directory / "historical-b-probe"


def occurrence_key(row: dict, observation: bool = False) -> tuple[int, int, int]:
    return (row["unitIndex" if observation else "sampledUnitIndex"],
            row["utf16Location"], row["utf16Length"])


def by_occurrence(records: list[dict], observation: bool = False) -> dict[tuple, dict]:
    require(isinstance(records, list), "occurrence array malformed")
    keyed = {}
    for record in records:
        require(isinstance(record, dict), "occurrence record malformed")
        key = occurrence_key(record, observation)
        require(all(type(part) is int for part in key) and key[0] >= 0
                and key[1] >= 0 and key[2] > 0 and key not in keyed,
                "duplicate or invalid physical occurrence")
        keyed[key] = record
    return keyed


def replay_fidelity(case: dict, output: dict) -> tuple[dict, dict]:
    """Verify the archived B projection, resolution and provider evidence."""
    doc = case["document"]
    expected = by_occurrence(case["exports"]["B"]["records"])
    observed = by_occurrence(output["records"])
    traces = by_occurrence(output["observations"], observation=True)
    pos_traces = by_occurrence(output["posObservations"], observation=True)
    require(output.get("schemaVersion") == 2
            and output.get("checkpointRevision") == B_REVISION
            and output.get("sourceSHA256") == doc["sourceSHA256"]
            and output.get("sampledTextSHA256") == doc["sampledTextSHA256"],
            "probe source provenance mismatch")
    require(expected.keys() == observed.keys() == traces.keys() == pos_traces.keys(),
            "historical B physical occurrence membership drift")
    for key, frozen in expected.items():
        actual = observed[key]
        trace = traces[key]
        pos = pos_traces[key]
        require(frozen.get("physicalOccurrenceID") == f"u{key[0]}:{key[1]}:{key[2]}"
                and frozen["surface"] == actual["surface"] == trace["surface"]
                == pos["surface"]
                and frozen.get("anchorKey") == actual["anchorKey"],
                "historical B surface or anchor fidelity mismatch")
        # The frozen exporter writes a projection of the Core analysis objects.
        # Compare all occurrence-level analysis fields, retaining raw scores.
        actual_analyses = pos.get("analyses")
        require(isinstance(actual_analyses, list)
                and isinstance(frozen.get("analyses"), list),
                "historical B analysis inventory malformed")
        projected = []
        for item in actual_analyses:
            require(isinstance(item, dict)
                    and set(item).issuperset({"lemma", "partOfSpeech", "source", "confidence"}),
                    "historical B POS analysis malformed")
            projected.append({k: item[k] for k in (
                "lemma", "partOfSpeech", "source", "confidence", "rawScore"
            ) if k in item})
        require(projected == frozen["analyses"],
                "historical B occurrence POS/analysis fidelity mismatch")
        require(pos.get("appleHypotheses") is None if trace["branch"] == "lineWrap"
                else isinstance(pos.get("appleHypotheses"), dict),
                "historical B POS observation branch mismatch")
        if trace["branch"] != "lineWrap":
            validate_provider_hypotheses(pos)
        require(0 <= key[0] < len(case["texts"]), "probe sampled-unit range invalid")
        utf16 = case["texts"][key[0]].encode("utf-16-le")
        require(2 * (key[1] + key[2]) <= len(utf16), "probe UTF-16 range invalid")
        try:
            raw_span = utf16[key[1] * 2:(key[1] + key[2]) * 2].decode("utf-16-le")
        except UnicodeDecodeError as error:
            raise EvidenceError("probe splits UTF-16 surrogate pair") from error
        if trace["branch"] == "lineWrap":
            # Archived B's VocabularyTextPolicy.normalizedOccurrenceText(raw,
            # matching: "layout") removes any supported dash + whitespace,
            # then collapses remaining whitespace. This also covers PDF
            # extraction's em-dash + space line-wrap representation.
            joined_span = HISTORICAL_LINE_WRAP_PATTERN.sub("", raw_span)
            joined_span = " ".join(joined_span.split())
            require(joined_span == frozen["surface"],
                    "historical B line-wrap/source span mismatch")
        else:
            require(raw_span == frozen["surface"],
                    "historical B token/source span mismatch")
        require(trace["branch"] in {"contextualResolved", "isolatedFallback", "memoHit", "lineWrap"}
                and trace["finalResolution"]["state"] in {"resolved", "unresolved"},
                "invalid upstream resolution observation")
        if trace["branch"] == "contextualResolved":
            require(trace["contextualResolution"]["state"] == "resolved"
                    and not trace["memoHit"] and trace.get("isolatedResolution") is None,
                    "contextual resolution trace inconsistent")
        elif trace["branch"] == "isolatedFallback":
            require(trace["contextualResolution"]["state"] == "unresolved"
                    and not trace["memoHit"] and trace.get("isolatedResolution") is not None,
                    "isolated fallback trace inconsistent")
        elif trace["branch"] == "memoHit":
            require(trace["contextualResolution"]["state"] == "unresolved"
                    and trace["memoHit"] and trace.get("isolatedResolution") is None,
                    "memo trace inconsistent")
        else:
            require(trace.get("contextualResolution") is None
                    and not trace["memoHit"]
                    and trace.get("isolatedResolution") is not None
                    and trace.get("hyphenatedResolution") is not None,
                    "line-wrap trace inconsistent")
    verified_memo_sources(traces)
    return expected, traces


def validate_provider_hypotheses(pos: dict) -> None:
    """Verify B's version-bound 0.65 / 0.20 confidence policy from raw scores."""
    hypotheses = pos["appleHypotheses"]
    require(all(isinstance(key, str) and key and type(value) in (int, float)
                and math.isfinite(value) and value >= 0
                for key, value in hypotheses.items()),
            "historical B provider hypotheses malformed")
    ordered = sorted(hypotheses.items(), key=lambda row: (-row[1], row[0]))
    analyses = pos["analyses"]
    if not ordered:
        require(len(analyses) == 1
                and analyses[0]["confidence"] == "unavailable"
                and analyses[0]["partOfSpeech"] == "unknown"
                and analyses[0]["source"] == "appleNaturalLanguage"
                and analyses[0].get("rawScore") is None,
                "historical B empty hypothesis classification mismatch")
        return
    leading = ordered[0][1]
    runner_up = ordered[1][1] if len(ordered) > 1 else 0
    usable = leading >= 0.65 and leading - runner_up >= 0.20
    require(len(analyses) == min(len(ordered), 2),
            "historical B hypothesis analysis count mismatch")
    historical_tags = {
        "Noun": "noun", "Verb": "verb", "Adjective": "adjective",
        "Adverb": "adverb", "Pronoun": "pronoun", "Determiner": "determiner",
        "Preposition": "preposition", "Conjunction": "conjunction",
        "Interjection": "interjection", "Particle": "particle",
        "OtherWord": "unknown",
    }
    for index, (analysis, (tag, score)) in enumerate(zip(analyses, ordered)):
        require(analysis["source"] == "appleNaturalLanguage"
                and analysis.get("rawScore") == score
                and analysis["partOfSpeech"] == historical_tags.get(tag, "other")
                and analysis["confidence"] == ("usable" if index == 0 and usable else "insufficient"),
                "historical B hypothesis score/classification mismatch")


def verified_memo_sources(traces: dict[tuple, dict]) -> dict[tuple, dict]:
    """Rebuild archived B's single-worker, cross-unit surface memo from full traces."""
    cached = {}
    origins = {}
    for key, trace in sorted(traces.items()):
        branch = trace["branch"]
        surface = trace["surface"]
        if branch == "isolatedFallback":
            cached[surface] = trace
        elif branch == "memoHit":
            origin = cached.get(surface)
            require(origin is not None, "historical B memo hit has no isolated seed")
            require(origin["isolatedResolution"] == trace["finalResolution"],
                    "historical B memo hit differs from its isolated seed")
            origins[key] = origin
    return origins


def tag_form(surface: str, tagged_lemma: str | None) -> str:
    """Classify recorded tag text without inferring provider correctness."""
    if tagged_lemma is None:
        return "missing"
    require(isinstance(tagged_lemma, str), "invalid tagged-lemma observation")
    if (len(regex.findall(r"\X", tagged_lemma)) > 40
            or SINGLE_WORD_PATTERN.fullmatch(tagged_lemma) is None):
        return "notSingleWord"
    normalized_tag = unicodedata.normalize("NFC", tagged_lemma).lower()
    normalized_surface = unicodedata.normalize("NFC", surface).lower()
    return "matchingSurface" if normalized_tag == normalized_surface else "differentWord"


def unique_to_absent_anchor_losses(case: dict, frozen_b: dict) -> tuple[dict, dict]:
    """Match the existing feasibility report's physical-identity projection."""
    frozen_a = by_occurrence(case["exports"]["A"]["records"])
    frame = by_occurrence(case["document"]["occurrences"])
    losses = {"surface": set(), "lemma": set()}
    categories = Counter()
    for key, item in frame.items():
        a_rows = [frozen_a[key]] if key in frozen_a else []
        b_rows = [frozen_b[key]] if key in frozen_b else []
        require(all(row["surface"] == item["surface"] for row in a_rows + b_rows),
                "frozen frame/export span or surface mismatch")
        a_keys = {row["finalLexicalKey"] for row in a_rows if row.get("finalLexicalKey")}
        b_keys = {row["finalLexicalKey"] for row in b_rows if row.get("finalLexicalKey")}
        if len(a_keys) == 1 and not b_keys:
            categories["uniqueToAbsent"] += 1
            if len(b_rows) == 1:
                anchor_fields = b_rows[0].get("anchorKey", "").split("|", 3)
                require(len(anchor_fields) == 4 and anchor_fields[:2] ==
                        ["anchor", case["document"]["language"]]
                        and anchor_fields[2] in {"surface", "lemma"},
                        "invalid loss anchor")
                categories[anchor_fields[2]] += 1
                losses[anchor_fields[2]].add(key)
            else:
                require(not b_rows, "multiple B rows for one physical occurrence")
                categories["notEmitted"] += 1
    return losses, dict(categories)


def unique_to_absent_surface_losses(case: dict, frozen_b: dict) -> tuple[set[tuple], dict]:
    losses, categories = unique_to_absent_anchor_losses(case, frozen_b)
    return losses["surface"], categories


def provider_state(pos: dict) -> str:
    """Summarize observed provider scores under historical B's threshold rule."""
    hypotheses = pos["appleHypotheses"]
    if hypotheses is None:
        return "lineWrapNoProvider"
    if not hypotheses:
        return "noHypotheses"
    scores = sorted(hypotheses.values(), reverse=True)
    if scores[0] < 0.65:
        return "leadingBelowThreshold"
    if scores[0] - (scores[1] if len(scores) > 1 else 0) < 0.20:
        return "insufficientMargin"
    leading_part = pos["analyses"][0]["partOfSpeech"]
    return "usableUnknownPOS" if leading_part == "unknown" else "usableKnownPOS"


def classify_lemma_residuals(frozen_b: dict, pos_traces: dict,
                             losses: set[tuple]) -> dict:
    """Describe the source-traced POS path for lost resolved-lemma anchors."""
    groups = defaultdict(list)
    for record in frozen_b.values():
        groups[record["anchorKey"]].append(record)
    states = Counter()
    child_compatibility = Counter()
    provider = Counter()
    state_provider = Counter()
    for key in losses:
        record = frozen_b[key]
        state = record.get("resolutionState") or "missing"
        pos = pos_traces[key]
        group = _lemma_anchor_group_observation(groups[record["anchorKey"]],
                                                 record["anchorKey"])
        children = set(group["assignedParts"])
        known = {row["partOfSpeech"] for row in pos["analyses"]
                 if row["confidence"] in {"usable", "strong"}
                 and row["partOfSpeech"] != "unknown"}
        if not children:
            compatibility = "noAssignedChild"
        elif not known:
            compatibility = "noUsableKnownPOS"
        elif len(known) > 1:
            compatibility = "conflictingUsableKnownPOS"
        elif known.isdisjoint(children):
            compatibility = "singleUsablePOSUnsupportedByChildren"
        else:
            compatibility = "singleUsablePOSMatchesChild"
        if state == "resolvedSingle":
            require(len(children) == 1, "resolved-single B child count mismatch")
        elif state == "resolvedSplit":
            require(len(children) >= 2, "resolved-split B child count mismatch")
        states[state] += 1
        child_compatibility[(state, compatibility)] += 1
        observation = provider_state(pos)
        provider[observation] += 1
        state_provider[(state, observation)] += 1
    return {
        "states": dict(states),
        "childCompatibility": {"|".join(k): count for k, count in child_compatibility.items()},
        "providerScoreStates": dict(provider),
        "stateProviderScoreStates": {"|".join(k): count for k, count in state_provider.items()},
    }


def classify(case: dict, traces: dict, losses: set[tuple]) -> dict:
    branches = Counter()
    states = Counter()
    tagged = Counter()
    tag_forms = Counter()
    memo_seed_forms = Counter()
    memo_sources = verified_memo_sources(traces)
    for key in losses:
        trace = traces[key]
        branches[trace["branch"]] += 1
        resolution = trace["finalResolution"]
        states[(trace["branch"], resolution["state"], resolution.get("source") or "none")] += 1
        label = (trace.get("isolatedTaggedLemma") if trace["branch"] in {"isolatedFallback", "lineWrap"}
                 else trace.get("contextualTaggedLemma"))
        tagged[(trace["branch"], "missing" if label is None else "present")] += 1
        form = tag_form(trace["surface"], label)
        tag_forms[(trace["branch"], form)] += 1
        if trace["branch"] == "memoHit":
            origin = memo_sources[key]
            seed_form = tag_form(origin["surface"], origin.get("isolatedTaggedLemma"))
            memo_seed_forms[(form, seed_form, origin["isolatedResolution"]["state"])] += 1
    return {"documentID": case["document"]["documentID"],
            "sourceFormat": case["document"]["sourceFormat"],
            "language": case["document"]["language"],
            "emittedBOccurrences": len(traces),
            "frameOccurrences": len(case["document"]["occurrences"]),
            "surfaceAnchorLosses": len(losses),
            "branches": dict(branches),
            "resolutionRoutes": {"|".join(k): n for k, n in states.items()},
            "tagPresence": {"|".join(k): n for k, n in tagged.items()},
            "tagForms": {"|".join(k): n for k, n in tag_forms.items()},
            "memoSeedForms": {"|".join(k): n for k, n in memo_seed_forms.items()}}


def run_probe(cases: list[dict], executable: Path, report_dir: Path) -> list[dict]:
    results = []
    for case in cases:
        document_id = case["document"]["documentID"]
        private_output = report_dir / f"{document_id}.private-trace.json"
        result = subprocess.run([str(executable), str(case["bundle"]), str(private_output)],
                                cwd=REPO, capture_output=True, text=True)
        require(result.returncode == 0 and private_output.is_file(),
                "historical B provenance runner failed")
        output = read_json(private_output)
        frozen, traces = replay_fidelity(case, output)
        pos_traces = by_occurrence(output["posObservations"], observation=True)
        losses, categories = unique_to_absent_anchor_losses(case, frozen)
        detail = classify(case, traces, losses["surface"])
        detail["lemmaResidualPOS"] = classify_lemma_residuals(
            frozen, pos_traces, losses["lemma"]
        )
        detail["uniqueToAbsent"] = categories
        results.append(detail)
    return results


def aggregate(details: list[dict]) -> dict:
    routes = Counter()
    states = Counter()
    tag_presence = Counter()
    tag_forms = Counter()
    memo_seed_forms = Counter()
    lemma_states = Counter()
    lemma_child_compatibility = Counter()
    lemma_provider = Counter()
    lemma_state_provider = Counter()
    by_language = defaultdict(Counter)
    by_format = defaultdict(Counter)
    for detail in details:
        routes.update(detail["branches"])
        states.update(detail["resolutionRoutes"])
        tag_presence.update(detail["tagPresence"])
        tag_forms.update(detail["tagForms"])
        memo_seed_forms.update(detail["memoSeedForms"])
        lemma = detail["lemmaResidualPOS"]
        lemma_states.update(lemma["states"])
        lemma_child_compatibility.update(lemma["childCompatibility"])
        lemma_provider.update(lemma["providerScoreStates"])
        lemma_state_provider.update(lemma["stateProviderScoreStates"])
        by_language[detail["language"]].update(detail["branches"])
        by_format[detail["sourceFormat"]].update(detail["branches"])
    categories = Counter()
    for detail in details:
        categories.update(detail["uniqueToAbsent"])
    return {"eligibleDocuments": len(details), "retainedExtractionFailures": 2,
            "verifiedFrameOccurrences": sum(d["frameOccurrences"] for d in details),
            "verifiedEmittedBOccurrences": sum(d["emittedBOccurrences"] for d in details),
            "uniqueToAbsent": dict(sorted(categories.items())),
            "exactSurfaceUniqueToAbsentLosses": sum(d["surfaceAnchorLosses"] for d in details),
            "branches": dict(sorted(routes.items())),
            "resolutionRoutes": dict(sorted(states.items())),
            "tagPresence": dict(sorted(tag_presence.items())),
            "tagForms": dict(sorted(tag_forms.items())),
            "memoSeedForms": dict(sorted(memo_seed_forms.items())),
            "lemmaResidualPOS": {
                "states": dict(sorted(lemma_states.items())),
                "childCompatibility": dict(sorted(lemma_child_compatibility.items())),
                "providerScoreStates": dict(sorted(lemma_provider.items())),
                "stateProviderScoreStates": dict(sorted(lemma_state_provider.items())),
            },
            "branchesByLanguage": {k: dict(sorted(v.items())) for k, v in sorted(by_language.items())},
            "branchesByFormat": {k: dict(sorted(v.items())) for k, v in sorted(by_format.items())}}


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--source-root", required=True, type=Path)
    parser.add_argument("--development-root", type=Path, default=DEFAULT_DEVELOPMENT)
    parser.add_argument("--schedule-root", type=Path, default=DEFAULT_SCHEDULE)
    parser.add_argument("--private-report", type=Path, default=DEFAULT_REPORT)
    parser.add_argument("--probe-executable", type=Path)
    args = parser.parse_args()
    source_root = args.source_root.resolve()
    development = args.development_root.resolve()
    report = args.private_report.resolve()
    require(report.is_relative_to(BUILD_ROOT), "private report must remain under ignored .build")
    schedule, cases = development_inputs(development, args.schedule_root.resolve(), source_root)
    executable = args.probe_executable.resolve() if args.probe_executable else compile_probe(
        report.parent / "build")
    require(executable.is_file(), "historical B probe executable unavailable")
    report.parent.mkdir(parents=True, exist_ok=True)
    details = run_probe(cases, executable, report.parent)
    summary = aggregate(details)
    require(summary["verifiedFrameOccurrences"] == EXPECTED_OCCURRENCES
            and summary["verifiedEmittedBOccurrences"] == EXPECTED_EMITTED_B
            and summary["uniqueToAbsent"].get("uniqueToAbsent") == EXPECTED_UNIQUE_TO_ABSENT
            and summary["uniqueToAbsent"].get("lemma") == EXPECTED_LEMMA_LOSSES
            and summary["uniqueToAbsent"].get("notEmitted", 0) == 0
            and summary["exactSurfaceUniqueToAbsentLosses"] == EXPECTED_EXACT_SURFACE_LOSSES,
            "reproduced development loss population mismatch")
    require(sum(summary["tagForms"].values()) == EXPECTED_EXACT_SURFACE_LOSSES
            and sum(summary["memoSeedForms"].values()) == summary["branches"].get("memoHit", 0),
            "historical B tag or memo-seed accounting mismatch")
    require(sum(summary["lemmaResidualPOS"]["states"].values()) == EXPECTED_LEMMA_LOSSES
            and sum(summary["lemmaResidualPOS"]["childCompatibility"].values()) == EXPECTED_LEMMA_LOSSES
            and sum(summary["lemmaResidualPOS"]["providerScoreStates"].values()) == EXPECTED_LEMMA_LOSSES,
            "historical B source-traced POS accounting mismatch")
    private = {"schemaVersion": 2, "kind": "historical-b-upstream-development-only",
               "checkpointRevision": B_REVISION,
               "probeExecutableSHA256": sha256(executable),
               "instrumentationSHA256": sha256(REPO / "scripts/prepare_representative_book_historical_b_provenance.py"),
               "runnerSourceSHA256": sha256(REPO / "scripts/probe_representative_book_historical_b_provenance.swift"),
               "verifierSourceSHA256": sha256(Path(__file__).resolve()),
               "frameSHA256": schedule["frameSHA256"],
               "scheduledRunManifestSHA256": schedule["scheduledRunManifestSHA256"],
               "runtime": platform.platform(), "fidelity": "exactForAllEligible",
               "summary": summary, "documents": details}
    report.write_text(json.dumps(private, sort_keys=True, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(summary, sort_keys=True, indent=2))


if __name__ == "__main__":
    try:
        main()
    except (EvidenceError, ValueError, KeyError, TypeError, OSError, json.JSONDecodeError) as error:
        # Never expose private source paths or source text in a terminal error.
        if isinstance(error, EvidenceError):
            raise SystemExit(f"historical B probe stopped: {error}") from None
        raise SystemExit("historical B probe stopped: malformed or inconsistent private evidence") from None
