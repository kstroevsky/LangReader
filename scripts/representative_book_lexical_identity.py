#!/usr/bin/env python3
"""Core-compatible lexical identity helpers for representative-book tooling."""
from __future__ import annotations

import unicodedata


def canonical_lemma(value: str) -> str:
    """Match VocabularyTextPolicy.canonicalVocabularyKey for EN/DE audit labels.

    Representative-book labels are single lexical tokens/base forms, so the
    whitespace joining path in Core is not applicable here. NFC plus lowercase
    preserves the material distinction between German `Straße` and `Strasse`
    that Python's casefold() would erase.
    """
    if not isinstance(value, str):
        raise TypeError("lexical lemma must be a string")
    return unicodedata.normalize("NFC", value.strip()).lower()


def lexical_key(language: str, lemma: str, part_of_speech: str) -> str:
    def escape(value: str) -> str:
        return value.replace("%", "%25").replace("|", "%7C")

    return "|".join(
        escape(value)
        for value in (language.lower(), canonical_lemma(lemma), part_of_speech, "")
    )
