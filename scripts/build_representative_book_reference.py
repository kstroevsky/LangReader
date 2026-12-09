#!/usr/bin/env python3
"""Offline, explicitly pinned Stanza reference; no machine label is human gold."""
from __future__ import annotations

import argparse
import hashlib
import importlib.metadata
import json
import os
import tempfile
from pathlib import Path

from representative_book_lexical_identity import canonical_lemma
from representative_book_probability_audit_contract import (
    SCHEMA, development_package_bundles, development_package_path,
    development_producer_binding, development_source_bundle_binding,
    digest, read_development_source_bundles, require_hash, validate_development_regeneration_selection,
    validate_frame_source_bundles, validate_reference_output,
)

UPOS = {"NOUN": "noun", "PROPN": "noun", "VERB": "verb", "AUX": "verb", "ADJ": "adjective",
        "ADV": "adverb", "PRON": "pronoun", "DET": "determiner", "ADP": "preposition",
        "CCONJ": "conjunction", "SCONJ": "conjunction", "INTJ": "interjection", "PART": "particle",
        "NUM": "other", "SYM": "other", "PUNCT": "other", "X": "other"}
REFERENCE_PIPELINE_VERSION = "stanza-exact-utf16-v1"
REFERENCE_CONTEXT_POLICY = "sampled-unit-text-v1"
REFERENCE_NORMALIZATION_POLICY = "core-compatible-nfc-lowercase-v1"
REFERENCE_ALIGNMENT_POLICY = "exact-utf16-span-v1"


def utf16_offsets(text: str) -> list[int]:
    result = [0]
    for char in text:
        result.append(result[-1] + (2 if ord(char) > 0xFFFF else 1))
    return result


def align(text: str, occurrences: list[dict], reference_tokens: list[dict]) -> list[dict]:
    """Reference tokens use character (not UTF-16) indices; MWT uses multiple words."""
    prefix = utf16_offsets(text)
    analyses = []
    for token in reference_tokens:
        start, end = token["startChar"], token["endChar"]
        if not (0 <= start < end <= len(text)) or text[start:end] != token["text"]:
            raise ValueError("reference token offset or source substring mismatch")
        analyses.append((prefix[start], prefix[end], token))
    output = []
    for item in occurrences:
        start, end = item["utf16Location"], item["utf16Location"] + item["utf16Length"]
        if start < 0 or end > prefix[-1] or start not in prefix or end not in prefix:
            raise ValueError("occurrence UTF-16 boundary invalid")
        if text[prefix.index(start):prefix.index(end)] != item["surface"]:
            raise ValueError("occurrence source span mismatch")
        overlap = [(a,b,t) for a,b,t in analyses if a < end and b > start]
        matches = [t for a,b,t in overlap if a == start and b == end]
        reason = "noReference"
        lemma = pos = None
        if matches and len(overlap) == 1 and len(matches) == 1:
            words = matches[0]["words"]
            if len(words) != 1:
                reason = "multipleAnalyses"
            else:
                raw = words[0]
                if raw.get("lemma") and raw.get("upos") in UPOS:
                    lemma, pos, reason = canonical_lemma(raw["lemma"]), UPOS[raw["upos"]], "exactUnique"
                else:
                    reason = "unavailableMapping"
        elif overlap:
            reason = "boundaryMismatch"
        output.append({"itemID": item["itemID"], "alignment": reason,
                       "mappedLemma": lemma, "mappedPOS": pos,
                       "rawReference": overlap[0][2]["words"] if len(overlap) == 1 else None,
                       "referenceIsHumanGold": False})
    return output


def stanza_config(config: dict) -> dict:
    if config.get("schemaVersion") != SCHEMA or config.get("pipeline") != ["tokenize", "mwt", "pos", "lemma"]:
        raise ValueError("unsupported local reference pipeline")
    if config.get("language") not in ("en", "de"):
        raise ValueError("unsupported Stanza language")
    if config.get("device") != "cpu" or config.get("downloadMethod") != "none":
        raise ValueError("reference must be pinned, offline, CPU")
    for field in ("resourcesSHA256", "modelFilesSHA256", "mappingPolicySHA256"):
        require_hash(config.get(field), field)
    if config.get("pipelineVersion") != REFERENCE_PIPELINE_VERSION \
            or config.get("contextPolicy") != REFERENCE_CONTEXT_POLICY \
            or config.get("normalizationPolicy") != REFERENCE_NORMALIZATION_POLICY \
            or config.get("alignmentPolicy") != REFERENCE_ALIGNMENT_POLICY:
        raise ValueError("reference pipeline/context/normalization/alignment policy is not frozen")
    if not isinstance(config.get("modelDirectory"), str) or not config.get("package"):
        raise ValueError("model directory and package are required")
    if not Path(config["modelDirectory"]).is_dir():
        raise ValueError("pinned Stanza model directory missing")
    provenance = config.get("assetProvenance")
    if not isinstance(provenance, dict):
        raise ValueError("reference configuration requires model asset provenance")
    if not isinstance(provenance.get("license"), str) or not provenance["license"].strip():
        raise ValueError("reference configuration requires a recorded model/license provenance")
    treebanks = provenance.get("trainingTreebanks")
    if not isinstance(treebanks, list) or not treebanks \
            or any(not isinstance(value, str) or not value.strip() for value in treebanks):
        raise ValueError("reference configuration requires training-treebank provenance")
    if provenance.get("publicGoldOverlapStatus") not in {
        "notUsedForBookClaims",
        "checkedDisjoint",
        "overlapDocumented",
    }:
        raise ValueError("reference configuration requires an explicit public-gold overlap status")
    return config


def configuration_record(config: dict) -> dict:
    """Metadata embedded in an output for its pinned per-language configuration."""
    config = stanza_config(config)
    return {
        "configurationSHA256": digest(config),
        "pipelineVersion": REFERENCE_PIPELINE_VERSION,
        "stanzaVersion": config["stanzaVersion"],
        "package": config["package"],
        "resourcesSHA256": config["resourcesSHA256"],
        "modelFilesSHA256": config["modelFilesSHA256"],
        "mappingPolicySHA256": config["mappingPolicySHA256"],
        "contextPolicy": config["contextPolicy"],
        "normalizationPolicy": config["normalizationPolicy"],
        "alignmentPolicy": config["alignmentPolicy"],
        "assetProvenance": config["assetProvenance"],
    }


def validate_configuration_output(frame: dict, configuration_index: dict, reference_output: dict) -> None:
    eligible_languages = {
        doc["language"] for doc in frame["documents"] if doc["disposition"] == "eligible"
    }
    expected = {}
    for language in eligible_languages:
        config = configuration_index[language]
        if config.get("language") != language:
            raise ValueError("reference configuration language differs from frame")
        expected[language] = configuration_record(config)
    if reference_output.get("configurations") != expected:
        raise ValueError("machine-reference configurations differ from frozen reference configuration")


def reference_cache_key(text: str, language: str, config: dict) -> str:
    return digest({
        "schemaVersion": SCHEMA,
        "pipelineVersion": REFERENCE_PIPELINE_VERSION,
        "language": language,
        "sampledTextSHA256": hashlib.sha256(text.encode("utf-8")).hexdigest(),
        "configurationSHA256": digest(config),
        "mappingPolicySHA256": digest(UPOS),
        "normalizationPolicy": REFERENCE_NORMALIZATION_POLICY,
    })


def cached_tokens(cache_dir: Path | None, *, text: str, language: str, config: dict,
                  producer) -> list[dict]:
    key = reference_cache_key(text, language, config)
    path = cache_dir / f"{key}.json" if cache_dir is not None else None
    if path is not None and path.is_file():
        try:
            value = json.loads(path.read_text(encoding="utf-8"))
        except (OSError, UnicodeError, json.JSONDecodeError) as exc:
            raise ValueError("machine-reference cache entry is unreadable or corrupt") from exc
        if not isinstance(value, dict):
            raise ValueError("machine-reference cache entry must be a JSON object")
        expected = {
            "schemaVersion": SCHEMA,
            "artifactKind": "rawMachineReferenceCache",
            "cacheKey": key,
            "language": language,
            "sampledTextSHA256": hashlib.sha256(text.encode("utf-8")).hexdigest(),
            "configurationSHA256": digest(config),
            "pipelineVersion": REFERENCE_PIPELINE_VERSION,
        }
        if any(value.get(field) != expected_value for field, expected_value in expected.items()):
            raise ValueError("stale or cross-language machine-reference cache entry")
        tokens = value.get("tokens")
        if not isinstance(tokens, list):
            raise ValueError("machine-reference cache entry has no raw token list")
        if value.get("tokensSHA256") != digest(tokens):
            raise ValueError("machine-reference cache token payload differs from its checksum")
        return tokens
    tokens = producer()
    if not isinstance(tokens, list):
        raise ValueError("machine-reference producer returned an invalid token list")
    if path is not None:
        cache_dir.mkdir(parents=True, exist_ok=True)
        payload = {
            "schemaVersion": SCHEMA,
            "artifactKind": "rawMachineReferenceCache",
            "cacheKey": key,
            "language": language,
            "sampledTextSHA256": hashlib.sha256(text.encode("utf-8")).hexdigest(),
            "configurationSHA256": digest(config),
            "pipelineVersion": REFERENCE_PIPELINE_VERSION,
            "tokens": tokens,
            "tokensSHA256": digest(tokens),
        }
        temporary_path = None
        try:
            with tempfile.NamedTemporaryFile(
                mode="w", encoding="utf-8", dir=cache_dir,
                prefix=f".{key}.", suffix=".tmp", delete=False,
            ) as temporary:
                temporary_path = Path(temporary.name)
                temporary.write(json.dumps(payload, ensure_ascii=False, sort_keys=True) + "\n")
                temporary.flush()
                os.fsync(temporary.fileno())
            os.replace(temporary_path, path)
        finally:
            if temporary_path is not None:
                temporary_path.unlink(missing_ok=True)
    return tokens


def validate_stanza_resources(config: dict) -> Path:
    if importlib.metadata.version("stanza") != config.get("stanzaVersion"):
        raise ValueError("installed Stanza version differs from frozen configuration")
    model_dir = Path(config["modelDirectory"])
    files = sorted(path for path in model_dir.rglob("*.pt") if path.is_file())
    checksums = {str(path.relative_to(model_dir)): hashlib.sha256(path.read_bytes()).hexdigest() for path in files}
    if digest(checksums) != config["modelFilesSHA256"]:
        raise ValueError("Stanza model content differs from configuration")
    resources = model_dir / "resources.json"
    if not resources.exists() or hashlib.sha256(resources.read_bytes()).hexdigest() != config["resourcesSHA256"]:
        raise ValueError("Stanza resources changed since freeze")
    if digest(UPOS) != config["mappingPolicySHA256"]:
        raise ValueError("reference POS mapping policy mismatch")
    return model_dir


def run_reference(frame: dict, bundle_index: dict[str, str], configuration_index: dict[str, dict],
                  cache_dir: Path | None = None, *, bundle_bytes: dict[str, bytes] | None = None) -> dict:
    verified_texts = validate_frame_source_bundles(frame, bundle_index, bundle_bytes=bundle_bytes)
    try:
        import stanza
        from stanza.pipeline.core import DownloadMethod
    except ImportError as exc:
        raise RuntimeError("Stanza is not installed; install a pinned version in a separate local validation environment") from exc
    result = {"schemaVersion": SCHEMA, "evidenceRoute": "probabilityAudit", "artifactKind": "machineReference",
              "frameSHA256": frame["frameSHA256"], "referenceIsHumanGold": False,
              "configurations": {}, "documents": []}
    pipelines = {}
    for lang in {d["language"] for d in frame["documents"] if d["disposition"] == "eligible"}:
        config = stanza_config(configuration_index[lang])
        if config["language"] != lang:
            raise ValueError("reference configuration language differs from frame")
        model_dir = validate_stanza_resources(config)
        pipelines[lang] = stanza.Pipeline(lang=lang, dir=str(model_dir), package=config["package"],
                                          processors="tokenize,mwt,pos,lemma", use_gpu=False,
                                          download_method=DownloadMethod.NONE, verbose=False)
        result["configurations"][lang] = configuration_record(config)
    for doc in frame["documents"]:
        entry = {"documentID": doc["documentID"], "sourceSHA256": doc["sourceSHA256"],
                 "disposition": doc["disposition"], "items": []}
        if doc["disposition"] != "eligible":
            result["documents"].append(entry)
            continue
        texts = verified_texts[doc["documentID"]]
        for index, text in enumerate(texts):
            config = configuration_index[doc["language"]]
            def produce_tokens() -> list[dict]:
                raw = pipelines[doc["language"]](text)
                return [{"startChar": t.start_char, "endChar": t.end_char, "text": t.text,
                         "words": [{"lemma": w.lemma, "upos": w.upos} for w in t.words]}
                        for sentence in raw.sentences for t in sentence.tokens]
            tokens = cached_tokens(
                cache_dir,
                text=text,
                language=doc["language"],
                config=config,
                producer=produce_tokens,
            )
            entry["items"].extend(align(text, [i for i in doc["occurrences"] if i["sampledUnitIndex"] == index], tokens))
        if len(entry["items"]) != doc["occurrenceCount"]:
            raise ValueError("reference did not cover the complete fixed frame")
        result["documents"].append(entry)
    result["referenceOutputSHA256"] = digest(result)
    return result


def write_bound_development_reference(frame: dict, bundle_index: dict[str, str],
                                      configuration_path: Path, certificate_path: Path,
                                      output: Path, repo: Path) -> dict:
    """Perform fresh offline inference for a producer-bound development freeze."""
    from run_representative_book_checkpoint_exports import validate_probability_audit_execution_certificate

    if frame.get("role") != "development":
        raise ValueError("producer-bound reference regeneration is development-only")
    root = certificate_path.absolute().parent
    certificate_path = development_package_path(root, certificate_path)
    configuration_path = development_package_path(root, configuration_path)
    output = development_package_path(root, output)
    if certificate_path.name != "pre-output-certificate.json" or output != root / "machine-reference.json" \
            or configuration_path != root / "reference-configurations.json":
        raise ValueError("regeneration requires canonical producer certificate and machine reference filenames")
    bundle_index = development_package_bundles(root, bundle_index)
    certificate = validate_probability_audit_execution_certificate(certificate_path, frame, repo)
    captured_bundles, source_binding = read_development_source_bundles(frame, bundle_index)
    binding = development_producer_binding(certificate, source_binding)
    configuration_bytes = configuration_path.read_bytes()
    if hashlib.sha256(configuration_bytes).hexdigest() != certificate["referenceConfigurationSHA256"]:
        raise ValueError("reference configuration differs from producer certificate")
    configurations = json.loads(configuration_bytes)
    selection = validate_development_regeneration_selection(root, frame, bundle_index, certificate, binding)
    if output.exists() or output.is_symlink():
        raise ValueError("regeneration requires a new machine reference destination")
    # An interrupted inference retains its attempt identity. A new run needs a
    # separate frozen package, preventing a retry from silently replacing it.
    attempt = development_package_path(root, root / ".machine-reference-attempt.json")
    with os.fdopen(os.open(attempt, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600), "w", encoding="utf-8") as handle:
        handle.write(json.dumps(binding, sort_keys=True) + "\n")
        handle.flush()
        os.fsync(handle.fileno())
    result = run_reference(frame, bundle_index, configurations, cache_dir=None, bundle_bytes=captured_bundles)
    if development_source_bundle_binding(frame, bundle_index) != binding["sourceBundleBindingSHA256"]:
        raise ValueError("source bundles changed during reference regeneration")
    if configuration_path.read_bytes() != configuration_bytes or \
            validate_probability_audit_execution_certificate(certificate_path, frame, repo) != certificate:
        raise ValueError("frozen reference inputs changed during regeneration")
    if validate_development_regeneration_selection(root, frame, bundle_index, certificate, binding) != selection:
        raise ValueError("regeneration selection changed during reference inference")
    for language in result["configurations"]:
        validate_stanza_resources(stanza_config(configurations[language]))
    validate_configuration_output(frame, configurations, result)
    result.pop("referenceOutputSHA256")
    result["developmentProducerBinding"] = binding
    result["referenceOutputSHA256"] = digest(result)
    validate_reference_output(result, frame)
    output.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
    with os.fdopen(os.open(output, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600), "w", encoding="utf-8") as handle:
        handle.write(json.dumps(result, ensure_ascii=False, indent=2) + "\n")
        handle.flush()
        os.fsync(handle.fileno())
    return result


def main() -> None:
    p = argparse.ArgumentParser()
    p.add_argument("--frame", type=Path, required=True)
    p.add_argument("--bundle-index", type=Path, required=True, help="private documentID to bundle path JSON")
    p.add_argument("--configurations", type=Path, required=True, help="pinned language to configuration JSON")
    p.add_argument("--cache-dir", type=Path, help="private raw-reference cache directory")
    p.add_argument("--execution-certificate", type=Path, help="producer-bound development pre-output certificate")
    p.add_argument("--output", type=Path, required=True)
    args = p.parse_args()
    if args.execution_certificate is not None:
        if args.cache_dir is not None:
            p.error("producer-bound regeneration requires fresh inference without a reference cache")
        root = args.execution_certificate.absolute().parent
        for path, filename in (
            (args.execution_certificate, "pre-output-certificate.json"),
            (args.frame, "source-frame.json"),
            (args.bundle_index, "bundle-index.json"),
            (args.configurations, "reference-configurations.json"),
            (args.output, "machine-reference.json"),
        ):
            if development_package_path(root, path) != root / filename:
                raise ValueError("regeneration requires canonical private package paths")
        write_bound_development_reference(
            json.loads(args.frame.read_text()), json.loads(args.bundle_index.read_text()),
            args.configurations, args.execution_certificate, args.output, Path(__file__).resolve().parents[1],
        )
        print("wrote private producer-bound development machine reference")
        return
    result = run_reference(
        json.loads(args.frame.read_text()),
        json.loads(args.bundle_index.read_text()),
        json.loads(args.configurations.read_text()),
        args.cache_dir,
    )
    args.output.write_text(json.dumps(result, ensure_ascii=False, indent=2) + "\n")
    print("wrote private machine-only reference; no human gold generated")


if __name__ == "__main__":
    main()
