#!/usr/bin/env python3
"""Exercise development-only disjoint source sampling on synthetic PDF/EPUB files."""

import hashlib
import json
from pathlib import Path
import subprocess
import sys
import tempfile

from generate_vocabulary_preparation_fixtures import build_epub, build_pdf, source_blocks


def digest(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def run(*args: object, success: bool = True) -> None:
    result = subprocess.run([str(arg) for arg in args], capture_output=True, text=True)
    if success and result.returncode != 0:
        raise AssertionError(f"command failed: {result.stderr}")
    if not success and result.returncode == 0:
        raise AssertionError("invalid development expansion unexpectedly succeeded")


def exercise(builder: Path, bundler: Path, root: Path, language: str, fmt: str) -> None:
    blocks = source_blocks(language)
    repeated = [blocks[0], *(blocks[1:] * 20)]
    alias = f"synthetic-{language}-{fmt}"
    source = root / f"{alias}.{fmt}"
    source.write_bytes(build_pdf(repeated) if fmt == "pdf" else build_epub(language, repeated))

    baseline_annotation = root / f"{alias}-baseline-annotation.json"
    baseline_metadata = root / f"{alias}-baseline-metadata.json"
    baseline_bundle = root / f"{alias}-baseline-bundle.json"
    base_command = [
        builder, "--source", source, "--language", language,
        "--genre", "synthetic", "--panel", "ordinaryOccurrence",
        "--sample-units", "1", "--ordinary-window-utf16-length", "160",
    ]
    run(*base_command, "--alias", f"{alias}-baseline", "--template", baseline_annotation,
        "--metadata", baseline_metadata)
    run(bundler, baseline_annotation, source, baseline_bundle)
    baseline = json.loads(baseline_bundle.read_text())
    assert baseline["sourceUnitCount"] >= 3, (alias, "synthetic source too small")
    assert "developmentExpansion" not in baseline

    expansion_options = [
        "--expansion-baseline-bundle", baseline_bundle,
        "--expansion-baseline-sha256", digest(baseline_bundle),
        "--expansion-seed", "synthetic-predeclared-seed-v1",
    ]
    annotations = []
    for iteration in range(2):
        annotation = root / f"{alias}-expansion-{iteration}-annotation.json"
        metadata = root / f"{alias}-expansion-{iteration}-metadata.json"
        run(*base_command, "--alias", f"{alias}-expansion", "--template", annotation,
            "--metadata", metadata, *expansion_options)
        annotations.append(annotation)
    assert annotations[0].read_bytes() == annotations[1].read_bytes(), alias

    expansion_annotation = json.loads(annotations[0].read_text())
    expansion_source = expansion_annotation["source"]
    assert set(expansion_source["sampledUnitNumbers"]).isdisjoint(baseline["sampledUnitNumbers"])
    assert expansion_source["selectionEligibleSourceUnitCount"] >= 1
    assert expansion_source["sampledUnitSelectionProbability"] == (
        1 / expansion_source["selectionEligibleSourceUnitCount"]
    )
    assert expansion_source["unitSelectionPolicy"] == "seeded-sha256-eligible-unit-exclusions-v1"
    provenance = expansion_source["developmentExpansion"]
    assert provenance["baselineBundleSHA256"] == digest(baseline_bundle)
    assert provenance["excludedUnitNumbers"] == baseline["sampledUnitNumbers"]
    assert provenance["baselineSourceUnitCount"] == baseline["sourceUnitCount"]

    expanded_bundle_path = root / f"{alias}-expansion-bundle.json"
    run(bundler, annotations[0], source, expanded_bundle_path)
    expanded_bundle = json.loads(expanded_bundle_path.read_text())
    assert expanded_bundle["developmentExpansion"] == provenance
    assert expanded_bundle["sampledUnitNumbers"] == expansion_source["sampledUnitNumbers"]

    cumulative_options = [
        *expansion_options,
        "--expansion-prior-bundle", expanded_bundle_path,
        "--expansion-prior-sha256", digest(expanded_bundle_path),
    ]
    cumulative_annotations = []
    for iteration in range(2):
        annotation = root / f"{alias}-cumulative-{iteration}.json"
        run(*base_command, "--alias", f"{alias}-cumulative", "--template", annotation,
            "--metadata", root / f"{alias}-cumulative-{iteration}-metadata.json",
            *cumulative_options)
        cumulative_annotations.append(annotation)
    assert cumulative_annotations[0].read_bytes() == cumulative_annotations[1].read_bytes()

    cumulative = json.loads(cumulative_annotations[0].read_text())
    cumulative_source = cumulative["source"]
    used_units = set(baseline["sampledUnitNumbers"] + expanded_bundle["sampledUnitNumbers"])
    assert set(cumulative_source["sampledUnitNumbers"]).isdisjoint(used_units)
    assert cumulative["candidateSelectionPolicyVersion"] == (
        "representative-book-ordinary-occurrence-development-expansion-v2"
    )
    cumulative_provenance = cumulative_source["developmentExpansion"]
    assert cumulative_provenance["excludedUnitNumbers"] == sorted(used_units)
    assert cumulative_provenance["priorBundleSHA256"] == digest(expanded_bundle_path)
    assert cumulative_provenance["priorDocumentAlias"] == expanded_bundle["documentAlias"]
    assert cumulative_provenance["priorSampledTextSHA256"] == expanded_bundle["sampledTextSHA256"]
    assert cumulative_provenance["priorSampledUnitNumbers"] == expanded_bundle["sampledUnitNumbers"]
    cumulative_bundle_path = root / f"{alias}-cumulative-bundle.json"
    run(bundler, cumulative_annotations[0], source, cumulative_bundle_path)
    cumulative_bundle = json.loads(cumulative_bundle_path.read_text())
    assert cumulative_bundle["developmentExpansion"] == cumulative_provenance
    assert cumulative_bundle["sampledUnitNumbers"] == cumulative_source["sampledUnitNumbers"]

    # The expansion options are all required, and the confirmatory panel cannot use them.
    invalid_cases = [
        ["--expansion-baseline-bundle", baseline_bundle, "--expansion-seed", "seed"],
        ["--expansion-baseline-bundle", baseline_bundle,
         "--expansion-baseline-sha256", "0" * 64, "--expansion-seed", "seed"],
        [*expansion_options, "--data-role", "confirmatory"],
        [*expansion_options, "--panel", "representative"],
        [*expansion_options, "--sample-units", str(baseline["sourceUnitCount"])],
        [*expansion_options, "--expansion-prior-bundle", expanded_bundle_path],
        [*expansion_options, "--expansion-prior-sha256", digest(expanded_bundle_path)],
        [*expansion_options, "--expansion-prior-bundle", expanded_bundle_path,
         "--expansion-prior-sha256", "0" * 64],
        [*cumulative_options, "--sample-units", str(baseline["sourceUnitCount"])],
    ]

    tampered = json.loads(baseline_bundle.read_text())
    tampered["sampledTexts"][0] = "A sentence not present in the source."
    tampered["sampledTextSHA256"] = hashlib.sha256(
        "\n\u001e\n".join(tampered["sampledTexts"]).encode()
    ).hexdigest()
    tampered_path = root / f"{alias}-tampered-baseline.json"
    tampered_path.write_text(json.dumps(tampered))
    invalid_cases.append([
        "--expansion-baseline-bundle", tampered_path,
        "--expansion-baseline-sha256", digest(tampered_path),
        "--expansion-seed", "synthetic-predeclared-seed-v1",
    ])

    tampered_prior = json.loads(expanded_bundle_path.read_text())
    tampered_prior["sampledUnitNumbers"] = baseline["sampledUnitNumbers"]
    tampered_prior_path = root / f"{alias}-tampered-prior.json"
    tampered_prior_path.write_text(json.dumps(tampered_prior))
    invalid_cases.append([
        *expansion_options,
        "--expansion-prior-bundle", tampered_prior_path,
        "--expansion-prior-sha256", digest(tampered_prior_path),
    ])
    invalid_cases.append([
        *expansion_options,
        "--expansion-prior-bundle", baseline_bundle,
        "--expansion-prior-sha256", digest(baseline_bundle),
    ])

    for index, extra in enumerate(invalid_cases):
        annotation = root / f"{alias}-invalid-{index}.json"
        run(*base_command, "--alias", f"{alias}-invalid", "--template", annotation,
            "--metadata", root / f"{alias}-invalid-{index}-metadata.json", *extra,
            success=False)
        assert not annotation.exists(), (alias, index)


def main() -> None:
    builder, bundler = (Path(value) for value in sys.argv[1:])
    with tempfile.TemporaryDirectory(prefix="leafreader-development-expansion-") as temp:
        root = Path(temp)
        for language in ("en", "de"):
            for fmt in ("pdf", "epub"):
                exercise(builder, bundler, root, language, fmt)
    print("representative book development expansion end-to-end tests passed")


if __name__ == "__main__":
    main()
