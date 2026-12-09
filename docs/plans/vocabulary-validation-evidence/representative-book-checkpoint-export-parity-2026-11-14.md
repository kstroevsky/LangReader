# Representative-book historical exporter parity — November 14, 2026

This checkpoint records **synthetic, development-only** producer/projection checks. The immutable historical sources remain A `d74a198551f437814b6f305342c235523ecf8df3`, B `ac321721cdd52d966cc859040106feb544a67735`, and C `970b049d7aa3a0770c6b9dfa84e6b40e6e327da9`. The export harness temporarily instruments their archived source during compilation. It does not change the three checkpoint commits or the current production Core.

## Equal-input synthetic matrix

The shared fixture supplies two English synthetic PDF units, requested language `en`, one worker, the same Apple NaturalLanguage installation and identical source/context bytes. `sampledTextSHA256` is `b070b8a37dc107ca95b26ecb8dee3325570bdac9df34d321910ba95c64d01529`. `sourceSHA256` and `annotationSHA256` are synthetic placeholders (`0` × 64 and `1` × 64). The fixture is not a PDFKit extraction and contains no human labels.

| Mode | Observed historical production API | Exported projection and verification | Language and scope | Observed mismatch count | Open parity cells |
| --- | --- | --- | --- | ---: | --- |
| A requested | `lemmaSummaries(onMember:)` observing original summary members and POS-key membership | Per-summary member count, source UTF-16 position/surface and physical occurrence identity are checked against emitted records | `en`, requested, synthetic sampled units | 0 in covered fixture | Dedicated POS-specific homograph membership and full-Document projection |
| B requested | `lexicalSummaries(onPreparedOccurrences:onSummaryMember:)` in the archived B Core | Per-occurrence final production canonical key, state and assessment policy checked against reconstructed assignments, plus direct ordinal identity | `en`, requested, synthetic sampled units | 0 in covered fixture | Production Document-language scope and broader provider variability |
| C requested | The same instrumented production projection in archived C Core | Same checks, including full-inference group keys and direct-only residuals | `en`, requested, synthetic sampled units | 0 in covered fixture | Full-Document language/availability integration |
| C automatic | The archived C projection following its production language detector over sampled texts | Same membership, assignment, direct identity and split-event checks after successful sampled-text detection | Automatic language from synthetic sampled units | 0 in covered fixture | Full-Document language detector with independently trusted language truth and undetermined live-provider coverage |

Each mode emitted 24 assignments on the covered two-unit self-test. The B/C probe also executes actual `VocabularyDocumentLemmaIndex` production summary construction on deterministic fixture analyses. English `walk`/`walks`/`walking` exercises exact-surface anchor promotion. A six-unit English `record` case exercises two noun and two verb split members, a direct-only residual and a capitalized exact-surface anchor. The split-event member list, residual IDs and child physical IDs are compared to those production occurrences. German `gehen`/`Gehen` tests case-sensitive promotion. An unavailable-analysis case checks direct-only outcomes. Negative controls swap same-count noun/verb lexical assignments and distinct direct-evidence candidate identities and require verification to fail. A separate raw, unpromoted input tests the pre-repair behavior.

The production instrumentation reports the final selected members, including direct-only suffixes. The exporter rejects missing or duplicate production members, mismatched resolution state or policy, wrong lexical key, and wrong direct-evidence ordinal identity. Aggregate full-inference and direct counts are checked separately. These checks increase confidence in the **covered** reconstructed B/C projection without treating synthetic NLP fixtures as gold or proving equivalence for every live input.

## Harness, environment and boundaries

| Binding | Value |
| --- | --- |
| A export harness SHA-256 | `13a9772f8aebe5b21ae69cec4d558504b11e7174b2ffdcd199e1fffb46f5dfb3` |
| B and C export harness SHA-256, each | `8b201c647d4425654d2617a636ae0fea3b5e6ab26b944cbb1d8c15ab37c8f61d` |
| Host | macOS 15.7.9, Apple Silicon arm64 |
| Swift | Swift 6.0.3, `-O -warnings-as-errors`, Swift 6 language mode |
| Producer operation | Historical archived Core + temporary instrumented hooks, built per revision and exported through the shared versioned harness |
| Run command | `python3 scripts/run_representative_book_checkpoint_exports.py --self-test` |

Historical A summary aggregation was checked through its own member hook. The B/C tests compare observed production membership to the exporter independently of mere aggregate counts, which previously permitted assignment swaps with identical totals. An explicit separate real-Document language route is still needed for a full-Document C automatic claim. `languageProbeScope` and `processingScope` must remain declared for any new run. Undetermined detection must remain an undetermined output, without a requested-language fallback. Extraction failure, model failure and valid empty output remain separate dispositions in the scheduled-run contract.

## Complete-document automatic-language companion — November 15

`VocabularyCompleteDocumentLanguageFixtureXCTests.testAutomaticLanguageResolutionAcrossCompletePDFEPUBAndDOCXFixtures` exercised the production `VocabularyLanguageDetector` with `AppleVocabularyLanguageRecognizer` against six committed, hash-verified EN/DE × PDF/EPUB/DOCX controlled fixtures. PDFKit extracted every PDF page as a separate text unit. The Web-backed EPUB and DOCX fixtures supplied the complete document plain text as one unit, mirroring the reader's preparation inputs. All six resolutions matched the fixture's independently known language and reported `automaticDetection` provenance. A short-text control remained undetermined. The focused Swift 6 warnings-as-errors test passed with zero assertion mismatches.

The production detector, Apple recognizer and reader preparation source bytes in this checkout match archived checkpoint C. This companion covers controlled complete-document language input, while the historical C automatic exporter applies detection to sampled bundle units. It does not establish complete producer-to-reader source-bound routing parity, live-provider coverage or ground-truth language on the natural development documents. Those parity cells stay open.

The November development study has 18 valid outputs and two extraction failures per mode across 20 sources. Those outputs were generated with an earlier version of this export harness. Their frozen certificates and raw hashes continue to identify that earlier run. Any new human queue or source-bound quantitative claim must bind to an exact revised producer/harness, its actual manifest, and an independently checked fidelity/integrity decision. This synthetic matrix alone authorizes neither a human audit nor the 50-document confirmatory holdout.
