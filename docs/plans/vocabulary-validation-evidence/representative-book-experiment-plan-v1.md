# Representative-Book Validation Experiment v1

Status: **development / pre-confirmatory**. The corpus roles and source hashes are frozen. Human gold and non-inferiority margins are not yet frozen, so confirmatory four-mode checkpoint execution remains blocked.

Candidate generation has now been piloted on one English and one German source in each of PDF and EPUB. `representative-book-development-pilot-v1.json` records the safe, prose-free outcome. No pilot occurrence has human gold and no checkpoint prediction was run.

## Checkpoints

The experiment compares three immutable software revisions under one runtime and one frozen sample bundle per document:

| Checkpoint | Revision | Meaning |
| --- | --- | --- |
| A | `d74a198551f437814b6f305342c235523ecf8df3` | pre-ADR-0001 baseline |
| B | `ac321721cdd52d966cc859040106feb544a67735` | final ADR-0001 / PR #12 head |
| C | `970b049d7aa3a0770c6b9dfa84e6b40e6e327da9` | ADR-0002 / PR #13 head rebased on B |

`B` is an ancestor of `C`. The A/B/C exporter compiles each historical Core revision from a `git archive`; it does not mutate the working tree or back-port newer semantics into A.

## Corpus and role freeze

The canonical source list is `representative-book-corpus-manifest-v1.json`. It currently freezes 70 PDF/EPUB files by SHA-256 from `~/Desktop/books`: 20 development and 50 confirmatory. Both roles contain English, German, PDF, and EPUB strata.

Role assignment is source-structure based and was performed before checkpoint predictions:

- standalone `en/` and `de/` cohorts are development;
- the paired `en+de/` cohort is confirmatory;
- Patrick Radden Keefe and Saša Stanišić stay development because the same work families already appear in the standalone development cohort;
- translations in one work family may not cross roles;
- confirmatory documents use the prediction-independent ordinary-occurrence and repeated-surface reconciliation panels; the challenge panel remains development-only.

The generated `representative-book-holdout-manifest-v1.json` is the confirmatory subset. It contains metadata and hashes only, never extracted prose.

## Sampling and local artifacts

`build_vocabulary_representative_book_candidates.swift` supports PDF and EPUB with three explicitly different policies:

- `representative-book-challenge-v3` is development-only and may use NaturalLanguage lemma/POS output to prioritize likely failure cases;
- `representative-book-ordinary-occurrence-v2` selects source units by a recorded seeded SHA-256 order, selects a bounded deterministic window inside each unit, and retains every eligible lexical token in each scoring window, including singletons and varied inflections;
- `representative-book-representative-v2` groups and orders candidates only from source position, canonical surface, and deterministic hashes. It retains only canonical surface groups observed at least twice, so its estimand is explicitly **repeated lexical-surface candidates eligible for reconciliation**.

Ordinary-occurrence, repeated-surface reconciliation, and challenge results are separate estimands. They must never be pooled into one “book accuracy” number. The initial unbounded ordinary-window v1 development pilot was rejected before annotation after four EPUB units produced more than 4,000 scoring occurrences. Policy v2 adds explicit bounded-window provenance. The pre-output amendment is recorded in `representative-book-sampling-amendment-v1.json`; it preserves the existing 50-document membership and does not authorize confirmatory execution.

Both policies sample PDFs across readable PDFKit pages rather than sampling all page indexes and silently dropping empty pages. Original PDF page numbers and total page count remain frozen in provenance. EPUB continues to use `epub-paragraph-pack-v1` units from the production `WebDocumentLoader`.

EPUB text comes from the production `WebDocumentLoader`; PDF text comes from PDFKit. Schema-v3 provenance additionally records eligible-unit count, sampling probability, selection policy, and the ordinary-panel seed. Annotation templates and sample bundles contain copyrighted prose and therefore remain local. Safe metadata and corpus manifests may be checked in.

`materialize_vocabulary_representative_book_fixture.swift` still accepts the existing schema-v1 Martin Eden development annotations and also accepts schema-v2 PDF/EPUB annotations. Approved rows are aligned to exact Core occurrence ranges. Human gold lemma/POS remains authoritative.

## Human annotation protocol

Development annotations may be iterated. Confirmatory gold must be created before any checkpoint predictions are shown to annotators. Every confirmatory scoring occurrence in both scoring panels requires two immutable passes from distinct annotators. Neither annotator sees the other's pass or model fields before submission. Disagreements require a reasoned adjudication that preserves both original pass digests.

Rows with extraction/alignment errors must be rejected rather than forced into a lexical label. The materializer accepts only `approved` rows. A failed hash/range/surface check is a provenance failure and must be fixed by regenerating the source artifact, not by manually moving an occurrence.

## Common checkpoint export

`run_representative_book_checkpoint_exports.py` consumes one or more frozen local sample bundles and emits the same version-neutral schema from A, B, and C. In batch mode it compiles each historical checkpoint once and reuses that immutable exporter across documents; it does not rebuild Core for every book. Common fields include source range, surface, requested/detected/routed language where available, lemma/anchor, predicted POS, final resolved lexical key, resolution state, assessment identity policy, context fingerprint, evidence providers, reconciler version, and source/runtime provenance.

Every raw checkpoint export records the macOS version/build, machine architecture, Xcode version, Swift version, NaturalLanguage runtime signature, language-selection mode, dictionary-attestation state, and SHA-256 of the experiment harness. The analyzer refuses to aggregate books/checkpoints whose OS/build/architecture/Xcode/Swift signature differs and refuses a checkpoint whose harness hash changes between books.

Fields that did not exist in A are emitted as null. A is not made to emulate ADR-0001. The four scheduled runs are A requested-language, B requested-language, C requested-language, and C automatic. The first three isolate lexical adapter/reconciliation changes; C requested-to-automatic isolates language-detection effects. An undetermined C automatic decision emits no lexical prediction and cannot fall back to corpus requested/gold language.

Sample bundles also carry the exact annotation SHA-256 and candidate-selection policy. Confirmatory execution is mechanically blocked unless a separate confirmatory freeze record says `status: frozen`, contains the exact A/B/C revisions, hashes the corpus manifest, gold manifest, and analysis rules, and lists the exact source/annotation/sampled-text tuple for the bundle being executed. This prevents a post-freeze document or re-annotated sample from being slipped into a confirmatory run.

## Gold, analysis, and freeze boundaries

`build_representative_book_gold_manifest.py` creates a prose-free panel manifest from local annotations. Draft manifests may expose annotation work in progress. A confirmatory freeze requires schema-v3 provenance, two independent passes for every retained occurrence, adjudication of every disagreement, zero unreviewed occurrences, complete ordinary-window token membership, and complete 50-document coverage. Both scoring panels must be frozen separately.

`analyze_representative_book_checkpoints.py` is the pre-holdout executable analysis boundary. It matches approved gold to all four runs by exact UTF-16 range. Every occurrence is exactly correct, incorrect/conflicting, abstained, or missing. The report includes useful coverage, correct-output yield, direct-evidence burden, B³, broad pair collisions, predicted-cluster impurity, collision-affected occurrence rate, and exact-join extra/duplicate/boundary diagnostics. Actual `VocabularyLexicalReconciler.resolvedSplit` events drive split precision; gold-anchor fragmentation is diagnostic only. Split-decision correctness, assessability, child assignment accuracy, and assignment yield remain separate.

Requested-language runs are marked inapplicable for detection scoring. C automatic reports document-level detection/routing coverage and accuracy directly against frozen document language. Separate fail-closed routing invariants remain required confirmatory checks.

`freeze_representative_book_experiment.py` refuses to create a confirmatory freeze until both scoring-panel gold manifests, the sampling amendment, endpoint registry, bootstrap count, non-inferiority margins, comparable-coverage procedure, useful-coverage/yield/burden gates, merge guardrails, A→B false-merge/false-split safety margins, B→C automatic quality components, A→C automatic net-benefit components, per-language and dependency-group split support minima, retry rules, and execution prerequisites are frozen. Net-benefit components must name executable metrics with a direction and positive minimum benefit; their values remain development prerequisites rather than inferred from holdout results. The execution prerequisite record must freeze the complete A/B/C requested/automatic mode inventory, reviewed dependency-group mapping, runtime identity, resource and extraction implementation hashes, a transitive scenario-suite registry with real producers/checks and opportunity minima, performance repetitions/order/budgets, release-decision ownership, private raw-evidence retention/access, and explicit no-consumption reservation boundaries. The freeze hashes the analysis and release-aggregation code, corpus, holdout, both gold manifests, rules, endpoint registry, amendment, execution prerequisites, transitive scenario registry, and exact checkpoint exporters. Confirmatory execution and analysis bind each bundle to its panel and reject mismatches.

## Analysis plan before holdout opening

Fixed hard gates from ADR-0001 are:

- automatic split precision >= 98%;
- two-sided Wilson 95% lower bound >= 95%;
- automatic splits when NLP is unavailable = 0.

ADR-0001 also requires A requested→B requested false-merge and false-split non-inferiority on the reconciliation panel. ADR-0002 routing invariant counters are expected to remain zero. C automatic must satisfy the frozen B requested→C automatic integrated-quality non-inferiority components, and the complete architecture requires the frozen A requested→C automatic net-benefit components in addition to the same product guardrails. The primary descriptive estimand computes document metrics first, averages documents within each work family, then averages work families equally. Primary uncertainty resamples connected dependency groups formed from work families and verified non-generic shared authors; work-family resampling is retained as sensitivity analysis.

Numerical non-inferiority margins for requirements such as “false merges must not materially worsen” are intentionally not invented here. They must be justified from development evidence and product consequences, then frozen before confirmatory results are opened. The final freeze also records bootstrap replicate count, planned stratification, missing-data policy, stopping/enrollment rule, analysis-code SHA, corpus-manifest SHA, and human-gold-manifest SHA.

The representative-book corpus is a deliberately heterogeneous English/German PDF/EPUB validation corpus, not a probability sample from the eventual user library distribution. Confirmatory claims apply only to the frozen 50-document holdout and the separately defined ordinary-occurrence and repeated-surface populations.

The confirmatory enrollment rule is outcome-independent: execute all 50 sources in both scoring panels and all four run modes, with no early stopping or post-output document changes. The `250+` target applies separately to evaluable actual split events for each claimed candidate/mode and is supplemented by frozen per-language and dependency-group minima. Insufficient support is inconclusive; observed safety violations fail. Only predeclared infrastructure failures may be retried.

## Format and degradation checks

Natural-book evidence reports PDF and EPUB separately as well as pooled. Synthetic cross-format fixtures remain the controlled parity test; natural books are not assumed text-identical across editions/translations. NLP-degradation testing must explicitly remove linguistic evidence and verify that unresolved/direct-evidence behavior does not create automatic splits.

## Relationship to existing reservations

The existing v17/v18 vocabulary reservations are separate evidence programs. This corpus does not consume v18 merely because the representative-book tooling is ready. `development-confirmation-reservation-v18.json` remains sealed/unexecuted until its own release conditions are satisfied.

## Next scientific steps

1. Generate development challenge, ordinary-occurrence, and repeated-surface templates across the 20 development sources.
2. Human-review development gold and materialize approved fixtures.
3. Use development results to choose and justify non-inferiority margins and the bootstrap replicate count.
4. Freeze the panel budgets, endpoint thresholds, dependency groups, sampling amendment, candidates, and analysis after development evidence is complete.
5. Generate both confirmatory scoring panels for the 50 holdout sources and independently double-annotate/adjudicate every scoring occurrence.
6. Issue the complete execution certificate, then run all four modes and required assessment, routing, degradation, parity, and performance suites once.
7. Aggregate release evidence; missing or unexercised required evidence cannot produce an overall pass.
