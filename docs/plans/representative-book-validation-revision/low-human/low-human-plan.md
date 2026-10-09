# Representative-Book Validation Experiment v1

Accepted low-human direction, detailed implementation update — 2026-10-08. This document supersedes the exhaustive annotation requirements in the earlier proposed workflow. It is a revised specification, not an implemented execution certificate. Current code and the checked-in analysis rules still enforce the old route; confirmation remains blocked until the new route is implemented and frozen.

All 70 files were cataloged. The completed pilot sampled four fiction documents (one EN/DE document per PDF/EPUB format), yielding 2,198 ordinary and 187 reconciliation occurrences without human labels or checkpoint output. Its purpose was feasibility, not a decision that the other books lacked value. The audit replaces that manual pilot completion dependency with automation across the existing 20 development and 50 confirmatory roles.

The old blanket double-annotation decision was conservative and excessive for the user's effort constraint. The revised design retains all numerical release gates, coarse lexical identity, checkpoint/mode comparisons, and independent holdout boundaries. It seeks cheaper evidence and accepts an inconclusive outcome when available effort cannot establish the original claim.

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

The three selection panels remain unchanged. The amendment changes which items acquire human reference labels: ordinary-frame rows can be machine-only, audited, or unreviewed; only audited labels are human gold. A small probability audit is a sampling layer on the fixed panel, not a renamed challenge panel. Development-only uncertainty enrichment remains separately reported.

`build_vocabulary_representative_book_candidates.swift` supports PDF and EPUB with three explicitly different policies:

- `representative-book-challenge-v3` is development-only and may use NaturalLanguage lemma/POS output to prioritize likely failure cases;
- `representative-book-ordinary-occurrence-v2` selects source units by a recorded seeded SHA-256 order, selects a bounded deterministic window inside each unit, and retains every eligible lexical token in each scoring window, including singletons and varied inflections;
- `representative-book-representative-v2` groups and orders candidates only from source position, canonical surface, and deterministic hashes. It retains only canonical surface groups observed at least twice, so its estimand is explicitly **repeated lexical-surface candidates eligible for reconciliation**.

Ordinary-occurrence, repeated-surface reconciliation, and challenge results are separate estimands. They must never be pooled into one “book accuracy” number. The initial unbounded ordinary-window v1 development pilot was rejected before annotation after four EPUB units produced more than 4,000 scoring occurrences. Policy v2 adds explicit bounded-window provenance. The pre-output amendment is recorded in `representative-book-sampling-amendment-v1.json`; it preserves the existing 50-document membership and does not authorize confirmatory execution.

Both policies sample PDFs across readable PDFKit pages rather than sampling all page indexes and silently dropping empty pages. Original PDF page numbers and total page count remain frozen in provenance. EPUB continues to use `epub-paragraph-pack-v1` units from the production `WebDocumentLoader`.

EPUB text comes from the production `WebDocumentLoader`; PDF text comes from PDFKit. Schema-v3 provenance additionally records eligible-unit count, sampling probability, selection policy, and the ordinary-panel seed. Annotation templates and sample bundles contain copyrighted prose and therefore remain local. Safe metadata and corpus manifests may be checked in.

`materialize_vocabulary_representative_book_fixture.swift` still accepts the existing schema-v1 Martin Eden development annotations and also accepts schema-v2 PDF/EPUB annotations. Approved rows are aligned to exact Core occurrence ranges. Human gold lemma/POS remains authoritative.

## Human annotation protocol

Replace exhaustive manual annotation with broad automation and a bounded human audit. This supersedes the requirement for two independent passes on every confirmatory sampled occurrence; it does not weaken any numerical split, quality, routing, or performance gate.

Initial development budget: at most 100 weighted probability draw slots total, ordinary-occurrence panel only (initially 50 per language; deduplicated human occurrence judgments), plus up to 50 development-only diagnostic occurrences selected from disagreements, rare forms, mixed capitalization, and extraction concerns. Use one language-competent reviewer. Freeze the seeded random 20% re-review rule before outputs, derive its realized roster after the first-pass seal, and bind it in the later seal; disagreement referrals are separate. The 50 targeted diagnostics do not enter an unweighted population accuracy estimate. These are proposed effort limits, not statistical sample-size claims.

Use short sessions with a 10-minute timer and persistent progress. The initial campaign has a 90-minute active human-time cap including re-review and adjudication. If the cap is reached, retain incomplete status and continue automated work; do not secretly enlarge the request. Freeze the probability audit subset in advance; missing human responses retain their inclusion identities and conservative uncertainty, rather than replacing slow/difficult cases. Actual timing is measured by the task interface, so separate spreadsheet-style timing sessions are unnecessary.

For a later frozen confirmatory audit, start with at most 200 ordinary-panel probability draw slots total (initially 100 per language across its frozen eligible corpus) and a random 20% independent re-review. This budget is a default feasibility choice, not a promise that small improvements or 98% split precision can be established. Confirmatory label budgets, time caps and completeness thresholds must be fixed from development before holdout output. Increase support only in a separately predeclared design; otherwise report inconclusive.

Source extraction failures remain document-level outcomes with no invented token frame. If a document has no eligible text, report its zero eligible count and failure; do not compensate by adding favorable documents. The token estimand is conditional on the explicitly frozen eligible frame, while source/extraction success uses all scheduled documents.

Audit frames must include machine-agreement cases as well as disagreements, and keep EN/DE, formats, and genres visible. Each draw has a recorded selection probability and multiplicity; each unique review item has a derived inclusion probability. The detailed implementation explicitly supersedes the earlier without-replacement per-document design with language-stratified weighted draws that preserve the work/document target. A reviewer supplies context-based lemma, coarse POS, and approved/rejected/uncertain status. During the first independent pass, hide all machine reference labels, A/B/C outputs, confidence, and split suggestions. Second reviewers see neither first-pass nor machine labels. Suggestions may assist development-only diagnosis but must not contaminate the probability audit used as a reference.

The random second review estimates human-label reliability; it is not a guarantee of gold quality. Preserve both labels and adjudication reasons. Freeze an acceptable disagreement/unknown-rate rule on development. If reliability is inadequate, escalate independent review only within the declared budget or mark the affected endpoints inconclusive. A single reviewer without independent checking may provide exploratory labels, but cannot silently be presented as independently verified gold.

For formal split certification, independently verify the complete membership of every audited split event, including all children and residuals relevant to decision correctness. Budget in occurrence judgments and active minutes, not merely event cards. The unchanged support requirement is at least 250 evaluable actual split events per claimed candidate/mode, plus the previously required language/group support. The initial small audit does not discharge it. Reuse exact same occurrence labels across matching checkpoint/mode memberships; do not double-count shared events as independent evidence. If formal certification exceeds the allowed human budget, keep the split claim inconclusive and experimental promotion blocked.

Human labels, machine reference labels, and unaudited status use distinct provenance and storage. Never fill `goldLemma`, `goldPartOfSpeech`, or reviewer fields with generated predictions. Genuine ambiguity and extraction corruption remain observable; missing human audit labels are not application abstentions. A hash/range/surface mismatch remains an integrity failure.

## Common checkpoint export

Compatibility note: the last paragraph below describes the currently implemented exhaustive-gold export gate. The proposed two-freeze audit route supersedes that timing requirement once separately implemented; it does not disable it today. Requested/automatic language behavior and immutable sample provenance remain identical.

`run_representative_book_checkpoint_exports.py` consumes one or more frozen local sample bundles and emits the same version-neutral schema from A, B, and C. In batch mode it compiles each historical checkpoint once and reuses that immutable exporter across documents; it does not rebuild Core for every book. Common fields include source range, surface, requested/detected/routed language where available, lemma/anchor, predicted POS, final resolved lexical key, resolution state, assessment identity policy, context fingerprint, evidence providers, reconciler version, and source/runtime provenance.

Every raw checkpoint export records the macOS version/build, machine architecture, Xcode version, Swift version, NaturalLanguage runtime signature, language-selection mode, dictionary-attestation state, and SHA-256 of the experiment harness. The analyzer refuses to aggregate books/checkpoints whose OS/build/architecture/Xcode/Swift signature differs and refuses a checkpoint whose harness hash changes between books.

Fields that did not exist in A are emitted as null. A is not made to emulate ADR-0001. The four scheduled runs are A requested-language, B requested-language, C requested-language, and C automatic. The first three isolate lexical adapter/reconciliation changes; C requested-to-automatic isolates language-detection effects. An undetermined C automatic decision emits no lexical prediction and cannot fall back to corpus requested/gold language.

Sample bundles also carry the exact annotation SHA-256 and candidate-selection policy. Confirmatory execution is mechanically blocked unless a separate confirmatory freeze record says `status: frozen`, contains the exact A/B/C revisions, hashes the corpus manifest, gold manifest, and analysis rules, and lists the exact source/annotation/sampled-text tuple for the bundle being executed. This prevents a post-freeze document or re-annotated sample from being slipped into a confirmatory run.

## Gold, analysis, and freeze boundaries

There are two freezes in the proposed audit route:

1. Before confirmatory output, freeze candidates, source panels, reference generation, audit-selection rules/seeds, endpoint definitions, estimation/interval algorithms, label/time budgets, release rules and runtime/resource provenance.
2. Freeze human audit labels, rejection/uncertainty records and independent re-review before correctness results are unblinded.

For a separately implemented certification route, any output-dependent event selection is mechanical under its first freeze and has an explicit producer/seal/consumer. The first partial-audit delivery has no event-certification producer; actual event counts alone are diagnostics. An isolated custodian may build the frames; reviewers and implementation authors must not use partial quality to alter candidates or select favorable cases. All predictions are produced once from immutable inputs. No post-output tuning, changed margins, discretionary enrichment or outcome-driven enrollment. If this separation cannot be maintained, use preselected complete processing scopes with gold frozen before predictions instead.

This intentionally supersedes the old complete-human-gold-before-export requirement for this new route, and the old zero-unreviewed requirement over the entire machine scoring frame. It preserves complete disposition of every selected audit item and complete gold membership for every event or partition scope used as directly scored reference evidence. All scheduled documents remain accounted for, including extraction/model failure.

The existing `build_representative_book_gold_manifest.py`, freeze/export/analyzer contracts still enforce the exhaustive route. They must not be bypassed by relabeling audit-only data as approved complete gold. Implement separately versioned audit artifacts and an explicit execution-certificate route, preserving validation of the old route.

For ordinary-panel fixed-frame scalar endpoints, use separately registered pooled and language-specific equal-work targets. Let W and D_g describe all eligible works/documents, W_h and D_gh their language-specific counterparts, and N_d the frame occurrences per document. Draw within language h with q_i,h=1/(W_h*D_gh*N_d), not the pooled weights conditioned on h. For pooled weights w_i=1/(W*D_g*N_d), use the known rational conversion kappa_gh=w_i/q_i,h. With a frozen binary proxy and lambda_jh in {0,1}, set r=y-lambda*m:

```text
pooled estimate = sum_i(w_i*lambda_jh*m_i)
                + sum_h(1/n_h * sum_t(kappa_g(Iht),h * r_Iht))

language estimate_h = sum_{i in h}(q_i,h*lambda_jh*m_i)
                    + 1/n_h * sum_t(r_Iht)
```

Store repeated draw multiplicities but collect one immutable reference response per exact item/context. Repeats are not independent works, extra human passes or distinct split events. Use joint coefficient/residual categories and known coefficient-class masses to obtain exact simultaneous binomial probability bounds for both projections. Unknown responses get conservative envelopes; raw points are not silently clipped. Single-system outcome range is [0,1], paired difference range [-1,1]. Sampling validity is conditional on accepted reference outcomes and does not cover reviewer mistakes.

The campaign budget is shared across panels/configurations; initial inferential slots belong only to ordinary occurrences. Other panels retain their separate populations and machine/full-gold diagnostics. Telescoping A->C is allowed only for exact same-target components and the same B run. Neither legacy approved-gold ratios nor reconciliation-panel B3 are substituted by these scalar estimates.

The implementation supersedes earlier pooled-conditioned-language sampling. Preserve positive sampling probability, the effort ceilings and the original release gates. Run precision preflight before human effort, keep calibration/re-review inside the same cap with a frozen reserve rule, and stop at development when mandatory release support is predictably infeasible. Reference/proxy unavailability is not human truth or a reason to omit a row.

Coverage, C/W/U/M accounting, exact joins, extra/duplicate/boundary diagnostics, and document-language routing denominators retain their definitions. Human labels determine C/W; machine-only C/W values are explicitly provisional. Automated resolution coverage does not require pretending every token has gold.

B³, gold-anchor recall, collision partitions and adaptive-assessment consequences are not corrected by blindly applying a per-token mean formula. Direct human scoring requires complete membership of the metric's actual document/index scope, including possible cross-window/cross-lemma contamination. A separately processed complete annotated window is a valid window-level diagnostic; it is not the original document-level release endpoint. If budgets cannot support that endpoint or a separately validated estimator, keep the original gate inconclusive.

The new route needs audit hashes, reference model/resource versions, probability and pair-inclusion design, reviewer/provenance records, the two freezes, and a release aggregator that distinguishes machine-only, audited, certified and inconclusive evidence. Existing exact software/source/runtime hashes, split-event identity, opportunity minima, resource/extraction checks, macro weighting, and separate scoring panels remain mandatory.

A formal confirmatory release-evaluation certificate preserves every non-annotation execution prerequisite explicitly: bootstrap configuration; planned stratification and dependency metadata review; all non-inferiority margins; comparable-coverage procedure; useful-coverage, correct-yield and burden thresholds; merge guardrails; per-language and dependency-group support; finite retry policy; complete panel/mode inventory; runtime/locale/network/build identity; resource and extraction implementation snapshots/hashes; transitive scenario-suite registry with actual producers/checks, hashes and opportunity minima; performance repetitions, run order, cold/warm policy and budgets; named release owner and independent reviewer; private raw-evidence retention and access; and explicit no-consumption reservation boundaries. Integrated non-inferiority and net-benefit components must name executable metrics, direction, and their frozen margin or positive minimum benefit. The certificate binds the corpus, holdout, scoring frames, both freeze records, audit/reference provenance, analysis and release-aggregation code, rules, endpoint registry, sampling amendment, execution prerequisites, transitive scenario registry and exact exporters. Missing formal prerequisites block confirmation/release. Development-limited processing uses only its executed-action requirements and cannot authorize holdout access or promotion.

## Analysis plan before holdout opening

Compatibility note: human-assisted estimates require the new interval contract in this amendment. Existing release thresholds, metrics and default exhaustive-route aggregation below remain the baseline contracts. The machine reference alone cannot satisfy a hard gate. Budget-limited audit results do not silently replace document-level B³ or the formal split support requirement.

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

The historical v17/v18 and working v19 vocabulary reservations are separate evidence programs. This corpus does not consume v18 merely because the representative-book tooling is ready. `development-confirmation-reservation-v18.json` remains sealed/unexecuted until its own release conditions are satisfied.

## Next scientific steps

1. Retain all-70 source/extraction dispositions and roles; no human gold is needed for structural coverage.
2. Deliver the provisional all-20 development report once minimal frame/reference contracts and the existing exporter work. Report alignment, changed-key mass, coverage, split counts and costs before certification integration.
3. Before asking for labels, test the ordinary-only campaign allocation, repaired pooled/language targets, canonical label agreement, blind lemma/POS UI, reserve/timer rules, precision/nonresponse bounds and development label seal. No formal performance/assessment opportunity freeze is needed for unexecuted development-only actions.
4. Collect the bounded ordinary-panel audit with limited independent review and calibration inside the same cap. Keep diagnostic items separate and confidence conditional on accepted references. Measure feasibility, reviewer/time limits and useful statistical precision.
5. Preserve full-gold/event/partition certification through the legacy route. The new partial event producer and mixed-route bridge are deferred. Before confirmation, complete the original required producers/values, realistic support/precision and reservation inventory; do not waive them because a cheap scalar report exists.
6. If a mandatory gate is knowingly unavailable or infeasible under the allowed evidence/effort route, stop at development and preserve the holdout. Only once a feasible formal evaluation route and all prerequisites are frozen may the 50-document schedule execute.
7. Seal all planned labels and outputs before unblinding, then apply every required gate. Unexpected insufficient evidence remains inconclusive; no selective post-result extension, tuning, or omitted gate becomes a pass.

## Automation and linguistic reference

Use source diagnostics across all 70 documents now; predictions and machine references across the 20 development documents now; the 50 holdout predictions only under the frozen new route. A failed extraction remains a corpus outcome, rather than a silently replaced source. Actual split-count yield can be measured automatically; evaluable/correct split yield requires reference evidence.

Use a separately frozen Stanza EN/DE lemma/POS pipeline as the first external reference candidate. Do not select whichever tool agrees most with A/B/C. Preserve its model hashes, training-treebank provenance, license, version, context window, coarse-POS mapping and exact-offset alignment. Apple output is the subject of the comparison, not an independent gold reference. Stanza is a differently implemented reference, but shared training/domain biases are still possible.

Rule/dictionary evidence may flag implausible forms, German capitalization/compounds, inflection patterns, or extraction corruption; such constraints are diagnostics unless independently validated as sufficient correctness conditions. English/German translations are dependence clusters, not word-by-word POS gold. Existing UD fixtures can reduce newly collected labels, but mapping differences and training/test overlap must be checked. Public benchmarks complement real-book evidence rather than replacing its claim.

LLM judgments, if later useful, remain local/private or use an explicitly authorized data-transfer policy. Never send book prose to an external service merely because the annotation design suggests AI assistance. An ensemble or weak-supervision label model is optional development tooling; agreement is not an automatic certificate of truth.

## Research basis and deliberately deferred methods

- Prediction-Powered Inference combines plentiful machine predictions with scarce gold measurements and includes a finite-population formulation. The mean correction motivates our model-assisted audit estimator; confidence methods must match the actual book/audit design. [Paper](https://arxiv.org/html/2301.09633).
- Stratified Prediction-Powered Inference allocates labels and reference weights across heterogeneous strata. Its asymptotic assumptions need adaptation for this clustered finite corpus, so it is a development comparison against the simpler design-based correction, not an automatic drop-in certification. [Paper](https://arxiv.org/html/2406.04291v2).
- Active Testing uses informed stochastic acquisition with bias correction. Start with fixed random/stratified audits; deploy active acquisition only if its probability accounting and intervals outperform the simpler design on development. [Paper](https://proceedings.mlr.press/v139/kossen21a.html).
- Stanza supplies a reusable multilingual lemma/POS/morphology reference candidate. Existing English/German UD test data provides prior human annotation. These support linguistic breadth; neither establishes accuracy on this corpus without an audit. [Stanza paper](https://aclanthology.org/2020.acl-demos.14/), [English GUM](https://universaldependencies.org/treebanks/en_gum/index.html), [German HDT](https://universaldependencies.org/treebanks/de_hdt/index.html).
- Confidence sequences permit statistically valid repeated examination in appropriate sampling designs. They are deferred here: fixed audit budgets retain the original no-early-stopping rule. A future anytime-valid sequential route would require a separate amendment and does not remove the inherited split-support floor. [Sampling-without-replacement paper](https://proceedings.neurips.cc/paper_files/paper/2020/file/e96c7de8f6390b1e6c71556e4e0a4959-Paper.pdf).

## Effort and release interpretation

The initial request shrinks from 2,385 first-pass pilot labels to at most 150 first-pass development judgments plus the limited independent check; these figures describe different diagnostic scopes and do not promise equal statistical precision. Do not convert this into a guarantee that a short audit validates 98% accuracy. An ordinary independent sample of 150 has about an 8-percentage-point worst-case normal-approximation 95% half-width before clustering; a useful reference may reduce residual variance, but this must be measured.

Preserve the hard split gates: precision >= 98%, two-sided Wilson 95% lower bound >= 95%, required-NLP-unavailable splits = 0. The inherited 250 evaluable-event target applies separately per claimed run. For its unweighted Wilson calculation use a frozen equal-probability event sample or census, not a pool of disagreement-enriched events. Complete event membership and independent review are required; conservatively account for unassessable sampled events. A 50/50 perfect sample has Wilson lower bound approximately 92.87%, illustrating why a handful of checked examples cannot certify the target. Wilson does not correct within-book dependence.

Machine diagnostics can support implementation readiness. Audit-corrected mean effects can support narrower statistical claims. Formal lexical promotion still requires every existing quality, split, assessment, coverage, format, degradation and performance gate. Missing certified evidence produces inconclusive status and preserves the current production algorithm choice. Statistical efficiency changes the cost of obtaining evidence; it does not turn absent evidence into a pass.

## Implementation specification and current protocol

The detailed implementation handoff is [Representative-book low-human validation implementation plan](../implementation-20261008/implementation-plan.md), SHA-256 `4171ad7f1f0568121b41803a3d99164f8b210867102de46a6e43630d2726621d`, dated 2026-10-08. Its explicit code/artifact ownership, local Stanza mapping/alignment, weighted-draw design, binary proxy rules, exact binomial category-probability intervals, nonresponse envelopes, phased migration and verification criteria operationalize this earlier methodological draft. The [current experiment protocol](../../vocabulary-validation-evidence/representative-book-experiment-plan-v1.md) has been updated to the low-human direction. The old exhaustive-gold route remains enforced in code until the new route is implemented and verified. Fractional PPI++ weighting, probability-corrected active acquisition and sequential stopping remain deferred; the effort caps, corpus roles and strict release gates are preserved.

## Post-review implementation corrections

The linked implementation specification is authoritative for the repaired operational details: the initial probability budget belongs to the ordinary panel only and is a campaign-wide total; sampling uses language-specific equal-work draws with a separate pooled conversion; same-target binding is required for any telescoped A→C result. The UI collects independent lemma and POS and distinguishes definitive-invalid from unknown. The time cap sums reviewer person-time and reserves time for re-review/adjudication. Sampling confidence is conditional on accepted references, not proof of annotation correctness.

Early development automation is delivered before formal confirmation integration. A development-limited record cannot open the holdout or waive release requirements. The new partial route does not implement event certification; use the legacy full-gold route, with any bridge deferred. Reconcile the working v19 and historical reservation inventory before certificates. Existing canonical-label disagreement must be fixed/verified before helper reuse; historical sealed results are not silently changed. Use separately recorded processing/language-probe scope and validated language truth for product-level routing claims.
