#!/usr/bin/env python3
"""Exercise checkpoint C sampled-text routing without changing its frozen harness.

These synthetic bundles contain controlled prose, not source documents. The
full-Document production language probe is tested separately in App XCTest.
"""
from __future__ import annotations

import hashlib
import json
import tempfile
from pathlib import Path

from run_representative_book_checkpoint_exports import export_bundles, write_self_test_bundle


REPO = Path(__file__).resolve().parents[1]
ENGLISH = [
    "They record the record every day. The record can record another event.",
    "A bright light can light the room while the light remains visible.",
]
GERMAN = [
    "Die Leser lesen jeden Morgen eine Geschichte. Die Geschichte beschreibt "
    "einen Garten, in dem verschiedene Blumen wachsen und Vögel singen.",
    "Am Nachmittag besuchen die Menschen den Garten und sprechen über "
    "ihre Bücher. Einige Kinder spielen, während andere ruhig lesen.",
]


def write_control(path: Path, alias: str, declared_language: str, texts: list[str]) -> None:
    write_self_test_bundle(path)
    bundle = json.loads(path.read_text(encoding="utf-8"))
    bundle.update({
        "documentAlias": alias,
        "languageCode": declared_language,
        "sampledTexts": texts,
        "sampledTextSHA256": hashlib.sha256("\n\x1e\n".join(texts).encode()).hexdigest(),
        "sourceUnitCount": len(texts),
        "sampledUnitNumbers": list(range(1, len(texts) + 1)),
    })
    path.write_text(json.dumps(bundle, ensure_ascii=False, indent=2, sort_keys=True) + "\n")


def identities(export: dict) -> list[tuple[str, str]]:
    return sorted(
        (record["physicalOccurrenceID"], record["assignmentID"])
        for record in export["records"]
    )


def main() -> None:
    # The deliberately wrong declaration verifies that automatic detection
    # chooses from sampled text rather than the bundle's requested language.
    controls = (
        ("english", "en", ENGLISH, "en"),
        ("german", "de", GERMAN, "de"),
        ("undetermined", "de", ["Short"], None),
        ("english-declared-german", "de", ENGLISH, "en"),
    )
    with tempfile.TemporaryDirectory(prefix="leafreader-checkpoint-language-routing-") as raw:
        root = Path(raw)
        bundles = []
        for alias, declared, texts, _ in controls:
            bundle = root / f"{alias}.json"
            write_control(bundle, alias, declared, texts)
            bundles.append(bundle)

        export_bundles(REPO, bundles, root / "outputs", ["C"], fidelity_test=True)
        for alias, declared, _, detected in controls:
            folder = root / "outputs" / alias
            requested = json.loads((folder / "checkpoint-c-requested.json").read_text())
            automatic = json.loads((folder / "checkpoint-c-automatic.json").read_text())
            requested_decision = requested["languageDecision"]
            automatic_decision = automatic["languageDecision"]
            assert requested_decision["status"] == "resolved", alias
            assert requested_decision["routedLanguage"] == declared, alias
            assert automatic_decision["requestedLanguage"] == declared, alias
            assert automatic_decision.get("detectedLanguage") == detected, alias
            assert automatic_decision.get("routedLanguage") == detected, alias

            if detected is None:
                assert automatic_decision["status"] == "undetermined", alias
                assert automatic["executionStatus"] == "completedWithUndeterminedLanguage", alias
                assert not automatic["records"] and not automatic["splitEvents"], alias
                assert requested["records"], "control must allow a requested-language prediction"
            else:
                assert automatic_decision["status"] == "resolved", alias
                assert automatic["executionStatus"] == "completed", alias
                assert automatic["records"], alias
                if declared == detected:
                    assert identities(requested) == identities(automatic), alias
            print(
                f"{alias}: declared={declared}, detected={detected or 'undetermined'}, "
                f"requested={len(requested['records'])}, automatic={len(automatic['records'])}"
            )

    print("checkpoint C sampled-text language-routing controls passed")


if __name__ == "__main__":
    main()
