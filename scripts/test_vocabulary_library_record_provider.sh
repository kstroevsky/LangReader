#!/usr/bin/env bash
set -euo pipefail

ROOT_DIR="$(cd "$(dirname "$0")/.." && pwd)"
cd "$ROOT_DIR"

export CLANG_MODULE_CACHE_PATH="${CLANG_MODULE_CACHE_PATH:-/private/tmp/leafreader-clang-cache}"

BUILD_DIR="$(mktemp -d "${TMPDIR:-/tmp}/leafreader-library-record-provider.XXXXXX")"
trap 'rm -rf "$BUILD_DIR"' EXIT

./scripts/build_core_module.sh "$BUILD_DIR" >/dev/null

swiftc \
  -package-name LeafReader \
  -I "$BUILD_DIR" \
  -L "$BUILD_DIR" \
  -lLeafReaderCore \
  Tests/LeafReaderTests/VocabularyReview/VocabularyLibraryRecordProviderTests.swift \
  -parse-as-library \
  -framework Cocoa \
  -framework NaturalLanguage \
  -o "$BUILD_DIR/vocabulary-library-record-provider-tests"

"$BUILD_DIR/vocabulary-library-record-provider-tests"
