# Low-human validation: research, corpus audit and revision evidence

Date: 2026-10-07. This record accompanies `low-human-plan.md`. It is a proposed protocol amendment; existing execution gates remain enforced.

## Why only four books were sampled before this revision

The referenced chat “Resume representative validation 2” was read directly. Its completed work used a feasibility sample of one document in each EN/DE × PDF/EPUB cell. All four were literary fiction: No Country for Old Men, Toward Eternity, Corpus Delicti, and Tyll. It produced 2,198 ordinary and 187 reconciliation occurrences and stopped before human annotation or checkpoint predictions. All 70 source files had been cataloged and partitioned into 20 development and 50 confirmatory documents.

This was not a decision to reject the other books. The protocol made the next work depend on pilot annotation time, rejection rates and evaluable split yield. The exhaustive human prerequisite was more restrictive than needed for extraction, token/frame coverage, actual split counts, provisional labels, and development failure discovery. The amendment removes that unnecessary dependency while preserving the holdout boundary.

## New all-70 structural audit

Executed the existing local candidate-generator binary with its passing self-test, using ordinary-occurrence selection, four source units and an 800-UTF-16 bounded window per unit. Generated templates are private under `.build/representative-book-breadth-audit-20261007/`; every annotation remains unreviewed. These are exploratory source samples, not a replacement freeze.

- All 70 source hashes match the corpus manifest.
- 67 documents generated samples: 18 development and 49 confirmatory.
- PDFKit extracted no readable text from three English PDFs: The Innovator's Dilemma, The Chicago Manual of Style (18th Edition), and SPQR.
- The report retains all three failures; no document role or membership changed.
- The generated ordinary frame contains 30,897 unreviewed occurrences, not 30,897 requested human judgments.
- No A/B/C checkpoint output or observed lemma/POS prediction was generated. Source tokenization/extraction was used; this is not a claim that no computation touched the holdout.
- The existing development binary is identified by SHA-256 and passed its self-test. A fresh source-build attestation was not created, so the audit cannot serve as frozen implementation evidence.
- Elapsed generation time: about 174 seconds with two independent readers. This is tooling execution time, not application vocabulary-preparation performance.

The safe report is `corpus-breadth-report-20261007.json`. Diagnosing whether the failures require OCR, handling protected files, or another extraction repair remains separate work. No assertion that the PDFs are image-only was made.

## Research recommendations

| Source | Useful idea | Application and limitation |
|---|---|---|
| [Prediction-Powered Inference, 2023](https://arxiv.org/html/2301.09633) | Correct machine-assisted estimates with scarce reference measurements; includes finite-population inference | Prioritize additive lexical error/yield and paired differences. Requires a real probability audit and appropriate confidence construction; do not replace gold with machine agreement. |
| [Stratified PPI, revised 2024](https://arxiv.org/html/2406.04291v2) | Account for heterogeneous reference quality through strata and label allocation | Relevant to EN/DE, genre, extraction quality and agreement classes. Its asymptotic/i.i.d. formulation needs adaptation to clustered finite documents. |
| [PPI++, revised 2024](https://arxiv.org/abs/2311.01453) | Adapt machine-reference weighting to predictive usefulness | Optional development benchmark; do not assert a realized precision gain without evidence or fit uncontrolled weights on the final audit. |
| [Active Testing, ICML 2021](https://proceedings.mlr.press/v139/kossen21a.html) | Select informative examples with stochastic acquisition and bias correction | Start with simple probability/stratified audits. Disagreement-only evaluation is biased unless its selection and uncertainty are handled. |
| [Stanza, ACL 2020](https://aclanthology.org/2020.acl-demos.14/) and [current model documentation](https://stanfordnlp.github.io/stanza/available_models.html) | Reusable multilingual tokenization, lemma and POS reference | Candidate external implementation; pin EN/DE models and mappings. Different implementation is not proof of statistically independent errors. No models were installed in this task. |
| [English GUM](https://universaldependencies.org/treebanks/en_gum/index.html) and [German HDT](https://universaldependencies.org/treebanks/de_hdt/index.html) | Reuse existing annotated linguistic data | Supplemental benchmarks reduce new labeling. Validate coarse-POS/lemma mapping, reference training overlap, token alignment and domain limits; treebank success cannot establish book accuracy. |
| [Snorkel, 2017](https://arxiv.org/abs/1711.10160) | Combine noisy labeling functions into weak supervision | Optional provisional-label tooling, not required infrastructure. Correlated rules/models and identifiability assumptions preclude treating the label model as ground truth. |
| [Confidence sequences for sampling without replacement, NeurIPS 2020](https://proceedings.neurips.cc/paper_files/paper/2020/file/e96c7de8f6390b1e6c71556e4e0a4959-Paper.pdf) | Valid inference when sampling is inspected sequentially | Deferred: the first amendment uses fixed audit budgets and keeps no outcome-based early stopping. A later sequential route requires its own justified design. |

Recommended first implementation: one external EN/DE reference plus simple probability human auditing and finite-frame residual correction. Avoid installing every researched framework or treating all of them as necessary work.

## Human effort and evidence scope

The proposed first development audit uses up to 100 probability-selected occurrences, up to 50 diagnostic occurrences, and limited independent re-review. At current extraction coverage, the five-per-eligible-development-document baseline yields 90 rather than 100. Probability and diagnostic reviews are not pooled as an unweighted accuracy score.

A proposed 90-minute total initial human-time cap is an effort ceiling, not a claim that the tasks fit it. Progress persists across short sessions, and unfinished items remain incomplete. The first audit is exploratory and cannot itself certify every release requirement. A later small holdout audit has an independently frozen budget and keeps formal split certification distinct.

Preserved: three software checkpoints, four language modes, source roles, panel separation, exact identities, macro work weighting, work/author dependence, numerical split gates and the 250-evaluable-event support floor per claimed run, quality/assessment/routing/degradation/parity/performance gates, reservation isolation, no tuning on opened holdout, and explicit inconclusive outcomes.

Amended: exhaustive double annotation of every sampled occurrence, full human gold before any candidate output under the new isolated audit route, full-frame zero-unreviewed status as an audit prerequisite, mandatory completion of the four-book manual pilot before broad automated development, and inference for specifically additive audit-assisted endpoints. These amendments require versioned implementation; they do not authorize bypassing existing checks.

## Fresh verification

- Candidate-builder binary self-test: passed.
- All-70 source hash comparison: passed.
- All successful ordinary templates contain no observed lemma/POS labels: checked.
- Exact finite-population toy calculation enumerated all size-two audits from a four-unit population. Weighted residual correction averaged to 0.375, exactly equal to the chosen weighted true mean. This checks estimator arithmetic only, not the future confidence algorithm.
- Wilson arithmetic checks: perfect 50/50 yields lower bound about 0.928652; perfect 73/73 yields about 0.950008. These demonstrate why tiny audits cannot certify the inherited lower-bound rule and do not account for clustering.
- Plan mechanical guard: PASS; exact base/candidate hashes and authorized changes are recorded in `verification.json`.
- Base is the checked-in development plan at HEAD 33c67e4, SHA-256 `a51079c79ca8be4d59a3b24f86bd2541fe0f43b703c142c7c5e593712cafe490`. Ten structural sections are changed/added and four remain byte-identical.
- Ledgers preserve exact section payloads and numeric/version signals; they are structural aids rather than a proof of every statistical assumption.
- Independent semantic verification: PASS after restoring non-annotation prerequisites and placing all planned split/partition audits before correctness unblinding; detailed state is recorded in `revision-state.json`.

No production source, committed protocol, analysis rules, or validator was edited. New protocol implementation, inference tests, reference installation, audit collection and certificate freeze remain future execution work.
