# Representative-Book Validation Experiment v1

Status: **development / pre-confirmatory; bounded human development audit pending**. The 20 development / 50 confirmatory source roles remain fixed. Current code preserves the exhaustive-gold route and implements the probability-audit frame/design, pinned machine-reference adapter, blind qualified-review workflow, exact fixed-frame scalar analysis, two-phase seals, route-aware checkpoint execution and release aggregation. This implementation does not itself authorize confirmation: the real development human audit is still unrun, final margins/claim scope/confirmatory effort values remain unfrozen, and the 50-document holdout remains unopened.

The current implementation specification is [Representative-book low-human validation implementation plan](../representative-book-validation-revision/implementation-20261008/implementation-plan.md), dated 2026-10-08, SHA-256 `4171ad7f1f0568121b41803a3d99164f8b210867102de46a6e43630d2726621d`. It defines code ownership, schemas, paper-derived methods, source/reference identity, audit selection, review workflow, exact finite-frame confidence bounds, two freeze phases, dependency-ordered slices and verification criteria. Its post-review corrections bind panel budgets, pooled/language weighting, label production, reviewer/time limitations, source normalization/fidelity and staged execution authority. Its technical contracts supplement this protocol; it is an implementation plan rather than an empirical result.

The earlier four-document feasibility pilot generated 2,198 ordinary and 187 reconciliation occurrences without human gold or checkpoint output. Its complete manual labeling is no longer a prerequisite for broad automated development. On 2026-10-07 all 70 sources were hash-checked and processed by the prediction-independent bounded-window generator: 67 produced samples containing 30,897 occurrences; three English PDFs produced no readable PDFKit text. The failures remain in their original roles (two development, one confirmatory). No holdout checkpoint or observed lemma/POS prediction was generated. The existing local binary was used for this exploratory audit; source-build attestation and final frame freeze remain implementation work.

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

The three panels remain fixed; the probability audit is a new labeling/estimation layer on their frozen frames. Unaudited rows retain machine-only/unknown provenance, not human gold. Extraction failures have explicit document dispositions and no invented token frame; source success uses all scheduled documents, while token endpoints identify their eligible fixed frame.

`build_vocabulary_representative_book_candidates.swift` supports PDF and EPUB with three explicitly different policies:

- `representative-book-challenge-v3` is development-only and may use NaturalLanguage lemma/POS output to prioritize likely failure cases;
- `representative-book-ordinary-occurrence-v2` selects source units by a recorded seeded SHA-256 order, selects a bounded deterministic window inside each unit, and retains every eligible lexical token in each scoring window, including singletons and varied inflections;
- `representative-book-representative-v2` groups and orders candidates only from source position, canonical surface, and deterministic hashes. It retains only canonical surface groups observed at least twice, so its estimand is explicitly **repeated lexical-surface candidates eligible for reconciliation**.

Ordinary-occurrence, repeated-surface reconciliation, and challenge results are separate estimands. They must never be pooled into one “book accuracy” number. The initial unbounded ordinary-window v1 development pilot was rejected before annotation after four EPUB units produced more than 4,000 scoring occurrences. Policy v2 adds explicit bounded-window provenance. The pre-output amendment is recorded in `representative-book-sampling-amendment-v1.json`; it preserves the existing 50-document membership and does not authorize confirmatory execution.

Both policies sample PDFs across readable PDFKit pages rather than sampling all page indexes and silently dropping empty pages. Original PDF page numbers and total page count remain frozen in provenance. EPUB continues to use `epub-paragraph-pack-v1` units from the production `WebDocumentLoader`.

EPUB text comes from the production `WebDocumentLoader`; PDF text comes from PDFKit. Schema-v3 provenance additionally records eligible-unit count, sampling probability, selection policy, and the ordinary-panel seed. Annotation templates and sample bundles contain copyrighted prose and therefore remain local. Safe metadata and corpus manifests may be checked in.

`materialize_vocabulary_representative_book_fixture.swift` still accepts the existing schema-v1 Martin Eden development annotations and also accepts schema-v2 PDF/EPUB annotations. Approved rows are aligned to exact Core occurrence ranges. Human gold lemma/POS remains authoritative.

## Human annotation protocol

Use the accepted bounded audit instead of exhaustive double annotation of every sampled occurrence. Development starts with at most 100 probability slots total, ordinary-occurrence panel only (initially 50 per language) plus at most 50 separately reported diagnostic judgments. Freeze the algorithm/seed/rounding rule for a random 20% independent re-review of actual human probability judgments; record its realized roster after the first-pass seal and bind it to the later label seal; preserve disagreement referrals separately. The initial combined human-time cap is 90 active minutes, across resumable 10-minute sessions, including re-review/adjudication. The task interface captures timing; the old eight manually logged pilot sessions are not a new-route prerequisite.

At current extraction coverage, the drawing frame contains 18 readable development documents. Confirmation starts with at most 200 slots (initially 100 per language) across 49 readable documents, with limited independent re-review. All scheduled documents retain automated dispositions; a small human sample need not assign a task to every document. Final confirmation caps, reliability rules and supported claims are fixed from development before output. The first-pass stopping rule reserves person-time for second review/adjudication, with all reviewers’ active time summed. Blind approval requires lemma/base form plus coarse POS; invalid-source and cannot-judge are distinct. The confidence claim is conditional on accepted reference labels and does not cover reviewer error. These are effort ceilings, not guarantees of sufficient statistical power or release readiness.

Use recorded language-stratified random draws with replacement, selecting work, then document, then occurrence uniformly within that language-specific eligible frame. Separate pooled conversion coefficients preserve the pooled macro target; conditioning pooled weights on a language is not its equal-work target. This explicitly amends the preliminary per-document without-replacement quotas; maintain the designs as distinct policy versions and use only the new draw estimator in the new route. Never replace difficult, skipped or uncertain items with easier ones. Freeze quotas/order/seeds and retain all selected identities. Machine-agreement cases are eligible alongside disagreements; uncertainty enrichment is development diagnosis and has no unweighted primary accuracy claim. Reviewers see context and the coarse ontology; first-pass payloads exclude machine/reference/A/B/C labels, scores and split decisions, and second-pass payloads exclude the first answer. Human submissions and adjudication retain immutable provenance. A model or one reviewer cannot simulate an independent second reviewer.

Human labels, machine reference labels, deterministic output outcomes and unknown responses are separate types. Do not populate human gold/reviewer fields with predictions. Source-invalid, genuinely uncertain, absent human and model-abstention states remain distinguishable; unknown human contributions get conservative bounds. Hash/range/surface mismatches are integrity failures. Full-gold materialization remains unchanged for complete reviewed scopes.

Formal split certification still requires complete event-membership reference, independent checking, unchanged precision/Wilson thresholds and at least 250 evaluable actual events per claimed run plus frozen language/group support. Share exact occurrence labels across matching configurations, but do not pool event counts across runs. If certification cannot fit the effort/support budget, its gate remains inconclusive and promotion remains blocked. No small-audit result silently authorizes an extra costly audit after quality is opened.

## Common checkpoint export

`run_representative_book_checkpoint_exports.py` consumes one or more frozen local sample bundles and emits the same version-neutral schema from A, B, and C. In batch mode it compiles each historical checkpoint once and reuses that immutable exporter across documents; it does not rebuild Core for every book. Common fields include source range, surface, requested/detected/routed language where available, lemma/anchor, predicted POS, final resolved lexical key, resolution state, assessment identity policy, context fingerprint, evidence providers, reconciler version, and source/runtime provenance.

Every raw checkpoint export records the macOS version/build, machine architecture, Xcode version, Swift version, NaturalLanguage runtime signature, language-selection mode, dictionary-attestation state, and SHA-256 of the experiment harness. The analyzer refuses to aggregate books/checkpoints whose OS/build/architecture/Xcode/Swift signature differs and refuses a checkpoint whose harness hash changes between books.

Fields that did not exist in A are emitted as null. A is not made to emulate ADR-0001. The four scheduled runs are A requested-language, B requested-language, C requested-language, and C automatic. The first three isolate lexical adapter/reconciliation changes; C requested-to-automatic isolates language-detection effects. An undetermined C automatic decision emits no lexical prediction and cannot fall back to corpus requested/gold language.

Current exhaustive-gold bundles bind annotation SHA-256 and policy, and confirmation is blocked unless their complete freeze record matches checkpoint/source/annotation/sample identities. Keep that behavior. The new probability-audit bundle separately binds a frozen frame; its pre-output certificate authorizes execution and its later label/output seal authorizes correctness analysis. A source/extraction failure still gets a typed record for every scheduled configuration/panel. No fake empty gold manifest, implicit route or reused annotation hash bypasses either gate.

## Gold, analysis, and freeze boundaries

Retain the current exhaustive-gold route and add an explicitly versioned `probabilityAudit` route. Its first delivery is development-limited ordinary-panel inference; it does not implement a new event-certification path. Complete membership and formal event/partition claims use the legacy full-gold route until a separately validated bridge exists. Missing route information means legacy exhaustive-gold behavior. New-route frame identity is independent of annotation identity; a frame hash cannot masquerade as a gold hash. Unknown route/schema/phase values fail validation.

For the audit route, freeze candidates, frames/document dispositions, reference generation, audit quotas/seeds/order, scalar endpoints/weights/uncertainty family, label/time budgets, planned event/partition claims, runtime/resources, retries and all non-annotation execution prerequisites before confirmatory predictions. Development-limited processing/auditing needs only executed-action prerequisites; it cannot authorize the holdout or release. If the proposed method/budget is already missing a mandatory release gate, stop at development instead of consuming the holdout for a predictably incomplete release report. Generate each scheduled output/reference once under that certificate. Actual output hashes are then bound to it. Mechanically construct any planned event audit under frozen rules while keeping outputs isolated from reviewers and implementation-quality decisions.

Seal every planned probability, split and complete-scope audit response and independent review/adjudication, unresolved states and actual output/reference hashes before quality unblinding. A smaller audit cannot be opened first and used to decide whether to add a favorable certification study. If isolation cannot be enforced, use complete gold before output through the legacy route. Outcome-informed tuning consumes the relevant holdout claim.

The audit route supersedes exhaustive manual labels before any output and zero-unreviewed status over the entire machine frame. It does not permit missing disposition of a selected audit slot or incomplete gold membership of a directly scored partition/event scope. Existing full-gold validators remain strict; introduce separate audit artifacts and explicit route-aware certificate validation rather than relabeling incomplete data as complete gold.

First inference supports additive fixed-frame identity-yield/burden endpoints and shared-label paired differences. Use a fixed full-frame machine proxy plus weighted language-pool draw correction, with exact binomial category-probability bounds under that explicit sampling design and unknown-response envelopes as specified in the implementation plan. New endpoint IDs state the frame denominator; they do not reuse the old approved-gold accuracy denominator. Freeze scalar method/weights/error-family membership before output. Audit uncertainty is distinct from work/author variation; the existing bootstrap alone cannot cover both.

Derive A→C only from components with identical registered panel/frame/denominator/weighting/score semantics and the same B run. Keep complete-gold C/W/U/M semantics, exact joins, extra/duplicate/boundary reporting, B³, cluster contamination, actual split scoring, coverage and language decisions. Sparse per-token correction does not establish document-level partition or gold-relative assessment quality. Those gates need complete reference membership of their actual scope or a separately validated estimator. Independently processed annotated windows are narrower diagnostics, not substitute document-level release evidence.

For confirmatory release evaluation, certificates bind actual corpus/holdout/frame/reference/audit/candidate/analysis/aggregator/exporter identities, endpoint registry and rules, sampling amendment, all execution prerequisites, transitive scenario producers/checks/hashes and opportunity minima, resource/extraction/runtime snapshots, performance repetitions/order/cold-warm policy/budgets, named release owner/reviewer, raw archive access/retention and reservation boundaries. Integrated quality/net-benefit components retain explicit metrics, direction and frozen margins or positive minimum benefit. Missing formal prerequisites block confirmation/release, while a development-limited audit requires only its executed-action contracts and cannot open the holdout.

The aggregator must match evidence route, phase, panel/mode contrast, population/denominator, endpoint and confidence method. Machine-only results are provisional; malformed evidence is invalid; observed hard violations fail; unsupported/missing required evidence stays inconclusive/notMeasured. Overall release pass still requires every original required gate.

## Analysis plan before holdout opening

The audit route adds specifically named fixed-frame scalar endpoints and exact audit-design uncertainty. Original complete-gold endpoints and gate thresholds below retain their populations and requirements; weaker proxy/window evidence cannot satisfy them by changing names. Freeze exact method/weight/error-budget contracts and all product margins before confirmation. The initial small audit can be inconclusive even when every checked item appears correct.

Fixed hard gates from ADR-0001 are:

- automatic split precision >= 98%;
- two-sided Wilson 95% lower bound >= 95%;
- automatic splits when NLP is unavailable = 0.

ADR-0001 also requires A requested→B requested false-merge and false-split non-inferiority on the reconciliation panel. ADR-0002 routing invariant counters are expected to remain zero. C automatic must satisfy the frozen B requested→C automatic integrated-quality non-inferiority components, and the complete architecture requires the frozen A requested→C automatic net-benefit components in addition to the same product guardrails. The primary descriptive estimand computes document metrics first, averages documents within each work family, then averages work families equally. Primary uncertainty resamples connected dependency groups formed from work families and verified non-generic shared authors; work-family resampling is retained as sensitivity analysis.

Numerical non-inferiority margins for requirements such as “false merges must not materially worsen” are intentionally not invented here. They must be justified from development evidence and product consequences, then frozen before confirmatory results are opened. The final freeze also records bootstrap replicate count, planned stratification, missing-data policy, stopping/enrollment rule, analysis-code SHA, corpus-manifest SHA, and human-gold-manifest SHA.

The representative-book corpus is a deliberately heterogeneous English/German PDF/EPUB validation corpus, not a probability sample from the eventual user library distribution. Confirmatory claims apply only to the frozen 50-document holdout and the separately defined ordinary-occurrence and repeated-surface populations.

The confirmatory enrollment rule is outcome-independent: account for all 50 sources in both scoring panels and all four run modes with valid outputs or explicit source/model/infrastructure dispositions, with no early stopping or post-output document changes. A failed source cannot silently vanish or gain fabricated lexical observations. The `250+` target applies separately to evaluable actual split events for each claimed candidate/mode and is supplemented by frozen per-language and dependency-group minima. Insufficient support is inconclusive; observed safety violations fail. Only predeclared infrastructure failures may be retried.

## Format and degradation checks

Natural-book evidence reports PDF and EPUB separately as well as pooled. Synthetic cross-format fixtures remain the controlled parity test; natural books are not assumed text-identical across editions/translations. NLP-degradation testing must explicitly remove linguistic evidence and verify that unresolved/direct-evidence behavior does not create automatic splits.

## Relationship to existing reservations

The existing reservation programs remain separate. Reconcile the actual active/historical inventory before certificates: the working v19 JSON declares actual reservationID `development-confirmation-v19`, unexecuted status and active supersession of v18. It is draft working evidence, not execution authority; bind its hash/no-consumption boundary together with historical v17/v18 and subsequent active records. This corpus does not consume v18 merely because the representative-book tooling is ready. `development-confirmation-reservation-v18.json` remains sealed/unexecuted until its own release conditions are satisfied.

## Next scientific steps

1. Implement the shared audit contracts and preserve the old route; regenerate/attest frames and retain all-70 extraction dispositions. Keep the three failed PDFs visible, with diagnosis/OCR as separate work.
2. Deliver the early all-20 provisional automated report once minimal frame/reference contracts and the existing development exporter work; do not wait for complete certification integration. Implement one local pinned Stanza EN/DE reference and exact UTF-16 alignment/mapping. Compile historical exporters once per immutable identity; run automated comparisons across all 20 development documents before requiring full pilot labels.
3. Build the fixed probability/diagnostic queues and a small blind local review interface with persistent progress, active-time capture, capped workload and independent re-review. Produce a concrete review package before requesting human work.
4. Implement paired scalar correction, exact finite-frame bounds/nonresponse handling, route-aware execution/seals and release integration. Prove behavior with small enumerated populations, safe reference fixtures and tampered-certificate tests before real confirmation.
5. Complete the bounded development audit; measure residual/reference/reviewer quality, human time, interval precision and endpoint feasibility. Justify product margins from consequences; mark infeasible strict claims inconclusive. Only adopt PPI++/StratPPI allocation or active acquisition if development demonstrates a useful gap and its inference is independently verified.
6. Freeze final candidates, frame/reference/design/analysis identity, effort budgets, all required values and the planned claim set. Execute all 50 scheduled holdout documents/configurations and required scenario suites under the selected explicit route.
7. Complete all prespecified probability/event/partition labels and independent review before the label/output seal; then unblind, aggregate every required gate and archive the decision. No favorable partial results, discretionary added books/audits, candidate tuning or hidden annotation-budget extension.

Implementation slices A–I and their independent exit tests are defined in the linked implementation specification. Implement the synthetic-data slices before requesting the bounded real audit. Keep shipping algorithm selection, Core/App boundaries and reservation programs unchanged.
