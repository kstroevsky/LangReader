#!/usr/bin/env bash
set -euo pipefail

ROOT_DIR="$(cd "$(dirname "$0")/.." && pwd)"
TMP_DIR="$(mktemp -d "${TMPDIR:-/tmp}/leafreader-representative-books.XXXXXX")"
trap 'rm -rf "$TMP_DIR"' EXIT

"$ROOT_DIR/scripts/build_core_module.sh" "$TMP_DIR" -O -warnings-as-errors >/dev/null

xcrun swiftc \
  -swift-version 6 \
  -parse-as-library \
  -package-name LeafReader \
  -warnings-as-errors \
  -I "$TMP_DIR" -L "$TMP_DIR" -lLeafReaderCore \
  -framework PDFKit \
  -framework NaturalLanguage \
  -framework CryptoKit \
  "$ROOT_DIR/scripts/representative_book_source_support.swift" \
  "$ROOT_DIR/scripts/build_vocabulary_representative_book_candidates.swift" \
  -o "$TMP_DIR/build-vocabulary-representative-book-candidates"

"$TMP_DIR/build-vocabulary-representative-book-candidates" --self-test

xcrun swiftc \
  -swift-version 6 \
  -parse-as-library \
  -package-name LeafReader \
  -warnings-as-errors \
  -I "$TMP_DIR" -L "$TMP_DIR" -lLeafReaderCore \
  -framework PDFKit \
  -framework CryptoKit \
  "$ROOT_DIR/scripts/representative_book_source_support.swift" \
  "$ROOT_DIR/scripts/build_vocabulary_representative_book_sample_bundle.swift" \
  -o "$TMP_DIR/build-vocabulary-representative-book-sample-bundle"

python3 "$ROOT_DIR/scripts/test_representative_book_development_expansion.py" \
  "$TMP_DIR/build-vocabulary-representative-book-candidates" \
  "$TMP_DIR/build-vocabulary-representative-book-sample-bundle"
