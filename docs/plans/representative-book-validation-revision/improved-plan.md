Proposed revised experiment specification — 2026-10-02. This retains the original three-checkpoint, two-stage purpose and strengthens its sampling, measurement, inference, and release contracts. It is not frozen and does not authorize holdout execution.

Repository recheck: HEAD is `ba469ae5b55b820427e18a706158b5745cb3a231`. The 70 manifest records remain unreviewed with null gold hashes; no representative-book gold/freeze/report artifacts are committed. Development has 20 documents/18 works; confirmation has 50 documents/26 works. A→B→C ancestry and the exact holdout subset were verified. The current working tree already contains uncommitted audit-related fixes: broader merge metrics, C-only routing reporting, sampling disclaimers, and three additional check commands. Their existence is not a committed CI pass. The current analyzer self-test passed during this review; complete macOS checks, remote PR/CI state, corpus-byte rehash, and empirical quality were not revalidated here.

Main changes: an ordinary-occurrence panel alongside repeated-surface diagnostics; actual reconciler split-event counting; explicit requested/automatic language modes; independent double annotation; useful-coverage gates; author/work dependence; a complete release-evidence aggregator. Original fixed safety thresholds, coarse identity, assessment diagnostics, private prose handling, degradation/parity requirements, failure-history rules, and reservation boundaries remain part of the specification.

# Representative-Book Validation Experiment

## 1. Purpose

This experiment determines, using real books rather than only synthetic or UD-derived fixtures, whether:

```text
A → B
```

demonstrates that ADR-0001 improves lexical identity and lexical partitioning;

```text
B → C
```

demonstrates that ADR-0002 preserves ADR-0001's linguistic quality while making language identity and provider routing fail closed;

and:

```text
A → C
```

demonstrates the net effect of the complete new linguistic architecture.

The experiment must separate:

```text
implementation correctness
development evidence
confirmatory evidence
release approval
```

These are different claims.

The large book corpus should therefore not be treated as one undifferentiated benchmark.

---
# 2. Experimental checkpoints

Retain three software checkpoints, with these verified historical candidates:

| Checkpoint | Full revision | Meaning |
|---|---|---|
| A | `d74a198551f437814b6f305342c235523ecf8df3` | Pre-ADR-0001 baseline |
| B | `ac321721cdd52d966cc859040106feb544a67735` | ADR-0001 candidate |
| C | `970b049d7aa3a0770c6b9dfa84e6b40e6e327da9` | ADR-0002 candidate containing B |

Local Git ancestry confirms A → B → C. The original instruction to rebase the old C has been satisfied for these revisions; do not repeat that operation unnecessarily. Ancestry alone does not prove attribution: review the intervening changes and identify unrelated differences, experimental feature flags, algorithm versions, and provider configurations.

Development may reveal changes needed in B or C. If so, preserve these historical results, allocate new candidate SHAs, and ensure the revised C contains the revised B. Final candidate freeze happens after development tuning, before confirmatory execution. Never overwrite the historical checkpoint identity or change a candidate after confirmation begins.

The validation path must be explicit. ADR-0001 describes experimental algorithm v7 while production remains v3. Evaluating the experimental path does not establish that it is already enabled in the shipping application. Report candidate-quality and rollout decisions separately.

---

# 3. Two different experiments are required

The corpus experiment has two stages.

## Stage D — Development corpus

Purpose:

```text
find bugs
understand failure modes
choose thresholds
improve implementation
build diagnostics
```

Results may influence code.

Anything inspected here is contaminated for confirmatory use.

The existing:

```text
martin-eden-en
martin-eden-de
```

material belongs here permanently.

The repository already correctly labels these sources as development-only.

The existing candidate-selection tool is also a development/challenge-set generator because it deliberately prioritizes suspicious anchors such as predicted multi-POS cases.

That is useful for finding failures.

It is not sufficient for estimating ordinary book-level population performance.

## Stage H — Frozen holdout corpus

Purpose:

```text
evaluate the already-frozen system
make the release decision
```

Results must not be used to tune the same candidate.

Documents in this stage must be selected and frozen before A/B/C outputs are inspected.

If a holdout reveals a problem and you change the implementation, that holdout has been consumed. It becomes development evidence and a fresh holdout is required for the next release claim.

---

# 4. Corpus partitioning

Before running linguistic predictions, create a corpus manifest and assign every source one immutable role:

```text
development
confirmatory
excluded
```

Do this at the **work/document level**, not the page level.

If pages from a book have already been used for development, do not designate other pages from the same book as fresh holdout evidence.

The current Martin Eden documents therefore cannot contribute any fresh holdout pages.

Where several books come from the same author, series, publisher template, OCR source, or translation family, record that relationship.

A translation pair such as:

```text
Martin Eden EN
Martin Eden DE
```

may be useful as a paired linguistic stress case, but must not be treated as two fully independent works in aggregate uncertainty calculations.

---

# 5. Corpus dimensions

The objective is not simply to maximize number of books.

The corpus needs breadth across the conditions LangReader will encounter.

For English and German, record at minimum:

| Dimension | Suggested strata |
|---|---|
| Language | English, German |
| Genre | literary fiction, non-fiction, biography/memoir, essays, technical/scientific, popular non-fiction |
| Period | contemporary, older/historical prose |
| Format | PDF, EPUB, DOCX |
| Extraction quality | clean digital text, noisy extraction, OCR where applicable |
| Length | short, medium, long |
| Dialogue density | low, medium, high |
| Typography | ordinary, unusual/historical where available |
| NLP state | available, deliberately unavailable/degraded |
| dictionary attestation | available, unavailable |
| lexical frequency | common, mid-frequency, rare |
| occurrence count | 2–3, 4–7, 8+ |
| gold partition | one POS, multiple POS |
| capitalization behavior | stable, mixed |
| language environment | monolingual; mixed-language stress cases separately |

ADR-0001 release evidence should primarily concern English and German because those are the currently productized preparation languages.

ADR-0002 should additionally receive a **routing corpus** containing languages such as:

```text
French
Spanish
Italian
Russian
Portuguese
Dutch
```

Full lexical annotation of those languages is not required merely to test ADR-0002.

For them, document-level language truth and provider-routing behavior are sufficient for the initial fail-closed experiment.

---

# 6. Do not use one sampling scheme for everything

Use three separately reported panels. This deliberately extends the original two-panel design; the existing repeated-surface panel remains useful but cannot answer the broad occurrence question.

| Panel | Selection | Claim |
|---|---|---|
| Ordinary-occurrence panel | Prediction-independent source windows; exhaustive annotation of eligible occurrences within each selected window | Lexical correctness, missing/extra output, and abstention on sampled ordinary text, including singletons and varied inflections |
| Reconciliation panel | Existing repeated canonical-surface selection | Behavior on repeated surfaces eligible under the documented selection and caps |
| Challenge panel | Development-only enrichment using suspicious predictions | Failure discovery, never ordinary-population accuracy |

For the ordinary-occurrence panel, define an outcome-independent window frame, eligibility/token-boundary rules, random seed, window lengths, boundary context, and per-document budget using development sources. Sample across the source rather than only early readable prose. Annotate the complete scoring windows, including every eligible singleton. Read-only context outside the scoring window may support annotation but cannot silently add scored occurrences. Freeze whether linguistic processing sees just the sampled text or fuller context; all checkpoints receive identical evidence.

Record each selection probability when making design-weighted occurrence estimates. Without valid weights, describe results as accuracy on the frozen sample, not token exposure across whole books. Surface caps, occurrence caps, readable-page filtering, and annotation rejection all affect the target population. Report the selection funnel and excluded/unreadable source units independently of lexical accuracy. Empty or unreadable documents are extraction outcomes, not silently replaced books.

The current `representative-book-representative-v2` policy requires at least two canonical-surface occurrences; it remains a reconciliation diagnostic. Retain `representative-book-challenge-v3` for development. Introduce a distinct versioned ordinary-occurrence policy when implemented; do not reuse either identifier for changed sampling semantics. Update panel validators, gold schema, freeze records, and analyzer together before confirmation. Do not generate confirmatory predictions to discover which windows contain promising splits.

The existing 50-document membership stays unchanged. A new sampling protocol requires a documented pre-output amendment and new sample/gold hashes, not relabeling old artifacts. Any document whose predictions have already influenced tuning is consumed and cannot serve as fresh confirmation.

Within the ordinary panel, actual automatic-split safety is assessed only where a complete annotated scoring scope contains all occurrences used by that split decision. Choose bounded, fully annotated processing windows for this purpose, or provide complete gold for a larger processing scope. Sparse reviewed occurrences cannot certify unseen members of a partition. Overlapping panels retain separate estimands and never contribute duplicate independent evidence.

---

# 7. Existing representative-book tooling

The committed harness at `ba469ae5b55b820427e18a706158b5745cb3a231` supports PDF and EPUB candidate generation, local sample bundles, historical checkpoint export, and analysis. Historical PDF defaults were 32 sampled pages, 80 anchors, and 12 occurrences per anchor. These remain documented historical parameters, not a justified budget for the new ordinary-occurrence panel.

Source and sample provenance must include source SHA-256, extraction policy and implementation digest, original unit count, eligible/readable unit count, selected unit numbers, sampled-text SHA-256, token/candidate counts, selection probabilities where applicable, caps, and policy version. PDF uses PDFKit; EPUB uses the production WebDocumentLoader. Their sampling units are not interchangeable exposure units.

Keep source books, extracted prose, annotation context, and raw exports containing surface text in private/local storage. Repository artifacts contain reviewed metadata, hashes, safe fixtures, redacted reports, and decisions. Raw JSON must be retained privately even when only redacted summaries can be committed; a hash alone is not a usable archival location. Confirm access and retention for reproducibility without publishing copyrighted prose.

---

# 8. Development candidate generation

First stabilize the existing uncommitted harness work without overwriting user-owned changes. Review its diff, run focused checks, and commit an identifiable harness revision through the normal workflow when implementation is authorized. This plan itself does not implement or commit those changes.

Use the repository's current build/test wrappers and current CLI help. The original single-Swift-file compile recipe predates shared source support and is superseded; do not copy it as an executable recipe.

Required harness checks include:

```bash
./scripts/test_vocabulary_representative_book_candidates.sh
./scripts/test_vocabulary_representative_book_materializer.sh
./scripts/test_vocabulary_representative_book_sample_bundle.sh
python3 scripts/analyze_representative_book_checkpoints.py --self-test
python3 scripts/run_representative_book_checkpoint_exports.py --self-test
```

Make these checks part of the normal check pipeline on an appropriate macOS runner. Verify historical Git objects exist in CI; shallow checkout must not make historical exporters unbuildable. Synthetic self-tests must not require private corpus access or consume reservations. After harness implementation run `./scripts/check.sh --no-build`, in Swift 6 with warnings as errors. Run app assembly and appropriate integration checks if app/resources/linkage/UI behavior changes.

Before annotation, verify independent hand-calculated examples: perfect predictions, swapped assignments, false single, actual split versus mere fragmentation, cross-lemma/cross-language collisions, all abstained, missing and extra output, conflicting assignments, zero denominators, repeated bootstrap draws, sparse strata, malformed exports, and tampered freeze inputs. Also test that confirmation is blocked without complete gold/rules and that forbidden state changes are rejected. Add deterministic regression tests for demonstrated bugs rather than trusting only the analyzer's own examples.

Pilot every proposed sampling/annotation/export/analysis step on development material in both languages and both natural formats. Version changes to page/window sampling, ranking, caps, token eligibility, normalization, or extraction; never silently reuse a policy identifier.

---

# 9. Gold annotation rules

Human annotation is authoritative.

Apple NaturalLanguage output is not.

For each retained occurrence, annotate:

```text
goldLemma
goldPartOfSpeech
reviewStatus
```

Gold POS must use LangReader's coarse POS ontology.

The lexical gold identity for this ADR is:

```text
language + lemma + POS
```

Do not annotate or infer `senseKey`.

Two meanings of the same lemma/POS are intentionally the same coarse lexical unit for this experiment.

## Annotation decision

For every occurrence, inspect its actual sentence/context.

Assign:

```text
approved
```

only when the annotator can establish the lemma and coarse POS reliably.

If text extraction is corrupted, the word is misaligned, insufficient context makes the POS genuinely unknowable, or the token itself is invalid, do not force a label.

Mark it rejected/unusable according to the annotation workflow.

The materializer already ignores rows that are not `approved`.

## Prevent model-induced annotation bias

For confirmatory material, annotators should not know:

```text
A prediction
B prediction
C prediction
which checkpoint caused candidate selection
```

Ideally the annotation UI should hide:

```text
observedLemma
observedPartOfSpeech
model confidence
resolution state
```

until gold annotation has been committed.

For the development challenge corpus these fields may remain useful for debugging, but they must never be copied into gold fields.

---

# 10. Double annotation

Require two independent human annotations for every confirmatory scoring occurrence in the ordinary-occurrence and reconciliation panels. This chooses the stronger option in the original plan and removes its circular instruction to identify all system-predicted splits before outputs exist.

Annotators receive source context and the ontology, not observed lemmas/POS, checkpoint identities, predictions, scores, or resolution states. Neither annotator sees the other's labels before submitting an immutable pass. Then measure lemma, POS, complete lemma+POS, and partition agreement and adjudicate disagreements, preserving both originals and the adjudication reason.

Because every scoring occurrence receives independent review, true multi-POS groups, actual system splits inside the complete scoring scope, disagreements, and ordinary single-POS material are covered without prediction-dependent selection. Do not add selective gold review after seeing model errors and call it part of the original frozen analysis.

Freeze annotation rules using development pilots: coarse POS mappings, contractions/compounds, proper names, capitalization, inflection, foreign quotations, genuine ambiguity, invalid tokens, extraction corruption, and rejection reasons. Use language-competent human reviewers; generated labels may assist development but cannot substitute for independent human gold. Record person/time estimates from pilots before scheduling the full workload.

Rejections are decided before predictions and remain visible in a source-to-sample-to-usable-gold funnel. Report rejection rate by document, language, format, and reason; correctness conditional on usable text does not establish extraction reliability. A split whose relevant membership remains unjudgeable receives an explicit unassessable status and cannot help pass the safety gate.

---

# 11. Freeze gold before model comparison

The experimental order must be:

```text
select source
→ hash source
→ select sample
→ annotate gold
→ freeze gold
→ run A/B/C
```

not:

```text
run A/B/C
→ inspect disagreements
→ decide what the gold probably is
```

For every gold artifact compute SHA-256 and record it in the experiment manifest.

After the gold freeze, any edit requires an explicit amendment with a documented reason.

Typographical corrections and genuine annotation corrections must be distinguishable from corrections triggered by model disagreement.

---

# 12. Materialize the current ADR-0001 diagnostic fixture

The repository already provides:

```text
scripts/materialize_vocabulary_representative_book_fixture.swift
```

First verify/build it:

```bash
./scripts/test_vocabulary_representative_book_materializer.sh
```

Then materialize:

```bash
.build/vocabulary-representative-book/materialize-vocabulary-representative-book-fixture \
  "/private/annotations/book.json" \
  "/corpus/book.pdf" \
  "/tmp/book-lexical-partition-fixture.json"
```

The materializer verifies:

```text
source file SHA-256
page count
sampled pages
sampled-text SHA-256
sampled-unit index
UTF-16 location
UTF-16 length
surface text
```

An occurrence that no longer matches exactly must cause failure.

Do not “repair” alignment by hand after materialization fails.

Regenerate or investigate the mismatch.

---

# 13. Understand what the current materialized fixture measures

This distinction is important.

The current materializer groups reviewed occurrences by the **human gold lemma** and then feeds real Core morphological analyses into the lexical reconciler.

Therefore it is excellent for measuring:

```text
reconciliation quality conditional on reviewed lexical anchor
```

including:

```text
single vs split
POS partitioning
residual occurrences
abstention
assessment consequences
```

It is not by itself a complete end-to-end measurement of:

```text
text
→ tokenization
→ model lemma
→ model anchor construction
→ reconciliation
→ final lexical population
```

because gold regrouping can partially hide an upstream anchor-construction error.

The materializer already records:

```text
observedAnchorMismatchCount
```

which is valuable evidence of this problem.

Therefore the complete experiment needs **both**:

```text
reconciler-conditional evaluation
```

and:

```text
end-to-end checkpoint evaluation
```

Do not collapse them into one score.

---

# 14. Run the lexical-partition evaluator

For a materialized fixture:

```bash
./scripts/evaluate_vocabulary_lexical_partitions.sh \
  /tmp/book-lexical-partition-fixture.json \
  /tmp/book-lexical-partition-report.json
```

The existing evaluator already reports the main ADR-0001 metrics.

Preserve the raw JSON report.

Do not copy only a summary table.

---

# 15. ADR-0001 primary metrics

Every metric specifies panel, scope, numerator, denominator, weighting, direction, uncertainty, and role. Use document-scoped gold identity `language + lemma + POS`; no sense keys. Preserve both reconciliation-conditional and end-to-end reports.

For a fixed set of N usable gold occurrences, let C be correctly resolved, W incorrectly resolved, U explicitly abstained/residual, and M missing model output. Keep conflicting multiple assignments separately flagged and count them as incorrect rather than crediting a convenient match. Require C + W + U + M = N under the frozen classification rule.

Report resolved coverage `(C + W)/N`, correct-resolved yield `C/N`, incorrect-resolved burden `W/N`, abstention `U/N`, missing-output `M/N`, and conditional error `W/(C + W)`. Retain resolved-anchor coverage, ambiguous rate, unresolved rate, and directEvidenceOnly burden separately. A historical checkpoint's unsupported resolution-state fields remain unavailable; its output/key coverage is still measurable.

| Metric | Definition and role |
|---|---|
| Joint lemma+POS correctness | Both all-occurrence yield and correctness conditional on resolution |
| B³ precision, recall, F1 | Within-document partition quality on resolved occurrences; primary ADR comparison additionally uses the predeclared comparable-coverage analysis |
| Within-gold-lemma false-merge pair rate | Diagnostic collisions between distinct gold lexical keys sharing gold language+lemma |
| Broad false-merge pair rate | Colliding resolved pairs / all resolved pairs with different gold lexical keys, within document |
| Predicted-merge impurity | Different-gold pairs / all pairs assigned the same predicted key |
| Collision-affected occurrence rate | Resolved occurrences in contaminated predicted clusters / resolved occurrences; also publish the count over N |
| False-split pair rate | Differently predicted resolved pairs / resolved pairs with the same gold lexical key |
| Split-decision precision | Correct actual automatic-split events / evaluable actual automatic-split events; see section 16 |
| Child-assignment accuracy within correctly split anchors | Correct child assignments / all gold-evaluable child assignments in gold-justified split events; also report assigned-member coverage over all gold-evaluable members of those events |
| Residual assignment accuracy | Correct residual assignments / gold-evaluable assigned residuals, with assignment coverage and direct-evidence burden |

A broad pair denominator can be diluted by adding unrelated words. Therefore broad false-merge rate cannot be the sole merge-safety gate; freeze impurity/affected-occurrence guardrails too. Missing or abstained endpoints do not enter resolved-only pair denominators, but remain in N and coverage gates. Zero eligible pairs or zero resolved items means undefined, never perfect performance. Report all event counts and eligible counts.

The old gold-anchor-derived split statistic is retained only as `gold-anchor fragmentation/split diagnostic`; it is not automatically the ADR automatic-split gate. The current uncommitted broad false-merge change must have a new explicit metric/report version so previously named rates cannot be compared under changed denominators.

---

# 16. Automatic-split hard gate

The current ADR-0001 evaluator defines:

```text
split precision >= 98%
AND
95% Wilson lower bound >= 95%
```

as the automatic-split product-safety target.

It also requires:

```text
automatic split with NLP unavailable = 0
```

Do not change these thresholds after examining confirmatory results.

A useful numerical sanity check:

```text
73 / 73 correct predicted splits
```

is approximately the smallest perfect sample whose two-sided Wilson 95% lower bound reaches 95%.

That does **not** make 73 an adequate corpus.

The ADR correctly expects representative evidence involving hundreds of split decisions because language, genre, book and runtime heterogeneity matter.

For the confirmatory corpus, a sensible practical target is at least:

```text
250+ predicted automatic splits overall
```

with substantial representation from both English and German.

At 245/250 correct:

```text
98.0% point estimate
Wilson lower bound ≈ 95.4%
```

so a corpus of this order actually has enough resolution to distinguish the stated gate without requiring perfection.

Do not stop adding data because an early subset happens to pass.

Freeze the sample-size/enrollment rule first.

Actual split events need their own export: stable decision ID, document/window scope, model anchor, resolution state, complete membership and child assignments, residual members, and evidence/provider version. Count one reconciler `resolvedSplit` event once; do not count the number of predicted keys inside a gold lemma group as an event. A split may have only one child represented in a sparse sample, while two erroneous model anchors can produce multiple keys without any split operation.

Freeze a gold-event matching rule before confirmation. A correct POS-split decision must correspond to one coherent gold language+lemma anchor with multiple gold POS identities. Mixed-gold-lemma contamination is incorrect, not silently discarded. Assignment correctness within children remains a separate metric; a justified split can still assign occurrences badly. Preserve an explicit legacy diagnostic for A where no analogous reconciler event exists; A must not be made to emulate B's operation.

Count B and C separately, and count each claimed language mode separately: never pool paired events across checkpoints or modes to reach 250. Treat the 250+ target as the practical overall evidence-adequacy floor of evaluable actual split events for each claimed candidate/mode, supplemented by pre-frozen per-language event and independent-cluster support requirements justified on development data. It is not an enrollment stopping trigger. If support is insufficient, the split release claim is inconclusive even if Wilson passes. No post-result supplementation of the same experiment.

Unassessable events cannot escape release accounting. Report evaluable-only decision precision and assessability (evaluable / all actual split events), then apply both unchanged precision/Wilson thresholds to a conservative safety calculation that treats every unassessable event as incorrect. The evaluable-event support floor must also pass. Failure solely because unknown gold prevents certification is inconclusive, not proof of model error; observed incorrect events remain failures under the frozen rule. This prevents success on a favorable assessable subset from certifying unknown split behavior.

The Wilson gate is retained exactly as an ADR product criterion; it does not model within-book correlation. Add cluster-level sensitivity and per-language counts. A perfect observed sample or a degenerate bootstrap is not proof that unobserved failures are impossible.

---

# 17. Risk–coverage analysis

Treat abstention as a product behavior with a cost. Do not rank resolved-only B³ or accuracy without coverage. The selective-classification framing explicitly trades risk against coverage ([El-Yaniv and Wiener](https://jmlr.org/papers/v11/el-yaniv10a.html)).

Report fixed operating-point counts C/W/U/M for A, B, and C over identical gold. Pairwise common-resolved subsets provide a useful matched-population diagnostic, but exclude rejected cases and cannot alone establish system benefit. Retain the development risk–coverage sweep of structural corroboration thresholds 2, 3, and 4; these are structural thresholds, not calibrated probabilities.

Before confirmation, choose operating policies from development and freeze a comparable-coverage comparison procedure for B³ precision/recall. Its population and algorithm must be implementable without selecting a favorable holdout threshold. If policies cannot reach the predefined coverage band, that endpoint is inconclusive. Publish each system's native operating point as well.

Freeze minimum useful coverage, maximum acceptable correct-yield loss, and direct-evidence burden by language using learner consequences and development uncertainty. Preserve the ADR requirement of materially improved B³ precision and recall at comparable coverage. Conditional accuracy gains cannot compensate for violating useful-coverage gates. Curves on additional holdout settings, if predeclared, are diagnostic; they do not select a new release configuration.

---

# 18. Downstream assessment consequences

Lexical accuracy is not the final product outcome.

For gold versus predicted lexical populations, record the existing assessment diagnostics:

| Diagnostic | Why it matters |
|---|---|
| gold candidate count | correct assessment population size |
| predicted candidate count | partition-induced population change |
| direct-evidence candidate count | burden introduced by uncertainty |
| occurrence denominator | token coverage denominator change |
| first question changed | immediate adaptive consequence |
| first five question path | short adaptive trajectory |
| question-path mismatch count | path instability |
| theta posterior JSD | latent-model divergence |
| expected-current-coverage delta | coverage inference effect |
| post-selection coverage delta | deck/learning consequence |
| selected-deck symmetric difference | direct learner-visible consequence |

The current deterministic evaluator answers the first five questions with:

```text
reportedUnknown
```

for both gold and predicted inventories.

Treat this as a controlled diagnostic.

It is **not** a real-learner validation study.

The present natural-book checkpoint analyzer does not produce these assessment consequences. Reuse the production assessment semantics through LeafReaderValidation, and add a versioned assessment-evidence artifact joined by document, panel, checkpoint, language mode, inventory hash, and response-policy hash. Do not mistake exporting `assessmentIdentityPolicy` for running an assessment.

For each checkpoint, compare its predicted inventory with gold under the same answer policy and seed. A→B improvement is reduction in divergence from gold, not merely a difference between A and B. Freeze one product-relevant primary instability endpoint (recommended: selected-deck symmetric difference normalized by union size, with both-empty defined as zero) and retain all original diagnostics, including posterior JSD and the five-question reportedUnknown trajectory. Additional realistic synthetic response policies may be predeclared as sensitivity analyses; none constitutes evidence from real learners.

---

# 19. Add an end-to-end checkpoint exporter

Before the final A/B/C experiment, add one experiment-only output boundary that every checkpoint can produce.

For every sampled occurrence it should export a version-neutral record such as:

```text
document ID
source range
surface
predicted language
predicted lemma / anchor
predicted POS
final lexical key if resolved
resolution state
assessment identity policy
context fingerprint
provider/reconciler versions
```

The export schema must be defined by the experiment, not independently reinvented by A, B and C.

If an old checkpoint cannot emit a field, write:

```text
null / unavailable
```

rather than emulating newer semantics.

This is necessary because the current gold-conditional reconciler fixture cannot by itself measure the entire pre-ADR pipeline.

The common exporter now exists, but its fidelity and measurement boundary must be validated. It calls historical indexing/reconciliation code with experiment adapters; it does not execute the complete reader, persistence, dictionary, or assessment flows. Cross-check development exports against the corresponding production entry point and feature configuration at each SHA. Do not label sampled-text indexing as full-document application validation.

Extend the schema with actual split events, language mode, complete expected scoring scope, native occurrence IDs, operation provenance, and capability state. Preserve all output records, including predictions outside gold or conflicting assignments. Exact `(document, sampled-text hash, unit, UTF-16 range)` identity is the primary join; token boundary mismatch is reported, not fuzzy-corrected. Count unmatched gold and unmatched predicted eligible occurrences, output precision, duplicate mappings, and boundary mismatches. No checkpoint-derived token filter may define the gold population.

All input/runtime/harness hashes must be verified against actual artifacts, not merely checked for looking like a hash. A valid empty model output is a scored failure outcome; malformed, truncated, or unavailable exports are integrity/infrastructure failures and cannot be disguised as empty predictions. Test both paths.

---

# 20. End-to-end A/B/C run

Use identical source bytes, extraction/sample text, scoring scope, gold, runtime, seeds, resource snapshots, and network policy. Isolate application/cache/store directories for each checkpoint and mode. No A cache feeds B and no B cache feeds C. Run order for measured performance is predeclared and balanced; compile time is not vocabulary-preparation latency.

Separate software checkpoint from language mode:

| Run | Input language policy | Purpose |
|---|---|---|
| A requested | Same fixed EN/DE language as B | Historical lexical baseline |
| B requested | Fixed EN/DE language | ADR-0001 lexical candidate |
| C requested | Same explicit language using C's supported production policy | Controlled ADR-0002 semantic preservation |
| C automatic | Production automatic resolution, without gold-language assistance | Integrated language-routing and lexical behavior |

These are three software checkpoints, not four. Freeze language mode into every artifact so outputs cannot overwrite each other. If C has no supported explicit-language path, a forced-language diagnostic must be clearly labeled an intervention and cannot masquerade as shipping behavior.

A→B attributes the lexical change subject to audited intervening differences. B→C requested isolates the new language/provider architecture under the same language input. B requested→C automatic measures the integrated effect of replacing supplied language with detection. C requested→C automatic exposes the detection contribution. A→C automatic is net pipeline effect for these defined policies.

A/B supplied-language accuracy is N/A as detection evidence. Do not restrict primary integrated metrics to documents C detected correctly. Misdetected, undetermined, unavailable, and failed documents remain in the scheduled population. Correct-detection-only results are secondary diagnostics.

---

# 21. Environment freeze

Apple NaturalLanguage behavior can depend on the OS/runtime.

For each run record at least:

```text
macOS version
build number
machine architecture
Xcode version
Swift version
checkpoint SHA
Apple NLP schemes observed
language assets available
language selection mode
dictionary-attestation state
experiment harness SHA
fixture/gold SHA
```

The main A/B/C comparison should run on the **same machine/runtime image**.

Later repeat selected evidence on other supported macOS releases as a runtime-robustness study.

Do not combine different OS versions into an unexplained aggregate.

Freeze resource/provider versions and checksums, external response fixtures, network policy, locale, executable/build configuration, extraction implementation, and observed capabilities, not merely OS strings. Record attestation as actually available/unavailable; `notEvaluatedByCheckpointExporter` is not evidence of dictionary coverage. Validate production document-language sampling separately from sampled-window language detection.

Run performance on representative development workloads and the frozen validation suite using existing docs/perf tools: preparation latency, memory, and relevant interactive paths, with predeclared cold/warm conditions and existing budgets. Include both reader families. Exporter timing alone is not application performance. Set repetitions and numerical budget tolerances from the existing performance contract before confirmation; do not invent a performance improvement without measurement.

---

# 22. NLP-degradation experiment

ADR-0001 explicitly requires graceful degradation.

Create controlled fixtures/runs for:

```text
NLP available
NLP unavailable
```

Prefer injected capability state in deterministic validation rather than trying to manipulate the operating system unpredictably.

Required invariant:

```text
less NLP evidence
→ more abstention / less resolution
```

Forbidden:

```text
less NLP evidence
→ confident invented split
```

Therefore:

```text
automatic split count when required NLP is unavailable = 0
```

is a hard invariant.

Test availability and unavailability of lemma, POS, and dictionary attestation independently where capabilities permit, including partial support. Record exercised opportunities and evidence configurations, not just a zero counter. Use deterministic injection through existing typed capability seams plus supported-runtime integration checks. An unexercised condition is not tested. Never infer these guarantees from the ordinary natural-book analyzer.

---

# 23. PDF / EPUB / DOCX experiment

Separate two questions.

## Natural-format evidence

Run real books in the format in which they were acquired.

This measures realistic extraction behavior.

## Controlled cross-format parity

Take the same canonical prose sample and package it as:

```text
PDF
EPUB
DOCX
```

Then require equivalent linguistic semantics.

Compare:

```text
occurrence population
anchor population
resolved lexical identities
direct-evidence identities
assessment candidate IDs
question path
selected deck
```

Differences caused only by renderer offsets or whitespace are failures if the semantic text is equivalent.

Do not confuse:

```text
different editions / different extracted prose
```

with:

```text
format parity failure
```

---

# 24. A → B analysis: ADR-0001

This is the primary lexical-reconciliation comparison.

The question is:

> Does evidence-aware reconciliation improve lexical identity relative to the old classifier-to-identity pipeline?

Report paired A/B deltas for:

```text
joint lemma+POS correctness
B³ precision
B³ recall
B³ F1
false-split rate
false-merge rate
candidate count
assessment-path divergence
deck difference
```

B additionally reports:

```text
resolved coverage
ambiguous rate
unresolved rate
directEvidenceOnly burden
split-precision safety gate
```

because A may not possess equivalent abstention semantics.

Do not evaluate B by asking whether it resolves more items.

The intended behavior may deliberately resolve fewer hard cases.

The correct question is:

```text
At the achieved coverage,
are resolved identities safer and downstream assessment behavior better?
```

---

# 25. B → C analysis: ADR-0002

Use the two language modes in section 20. For identical requested EN/DE language and unchanged declared provider semantics, require exact parity in lexical partition, resolution state, assessment identity policy, candidate population, and assessment path. Treat unexplained improvements as discrepancies too. Document intentional changes before freeze and test their explicitly changed contract; do not waive parity after seeing outputs.

For C automatic, test integrated lexical quality and coverage against B requested with frozen non-inferiority margins. This comparison intentionally includes detection cost; it is not a baseline comparison of detector accuracy. Evaluate detection against human document-language gold directly, at the document-decision level rather than repeating one decision per vocabulary occurrence.

ADR-0002 success also requires exercised fail-closed provider selection, missing-capability behavior, language-isolated persistence/cache/backfill state, and stale-result protection. Core index export does not demonstrate those application-level properties.

---

# 26. ADR-0002 language-routing corpus

For each routing-language document, establish document-language gold.

Then run automatic detection and provider composition.

Record:

```text
gold language
resolved BCP-47 language
resolution provenance
selected lemma provider
selected POS provider
selected dictionary provider
selected difficulty provider
preparation capability state
fallback/degradation reason
```

The crucial cases are unsupported or partially supported languages.

Example:

```text
Italian document
```

acceptable:

```text
language = it
lemma capability = disabled/unavailable
preparation = unavailable
exact-form capability = available
```

unacceptable:

```text
language/provider path → English
```

The same logic applies to French, Spanish, Russian, Portuguese, etc.

For each document decision report correct language, incorrect language, undetermined, and execution failure over all scheduled documents; also report conditional accuracy and resolution coverage. Normalize BCP-47 comparisons by a frozen supported equivalence policy. Mixed-language, very short, numeric-only, and noisy text require a prespecified gold policy; do not force an arbitrary language just to fill the table.

Use French, Spanish, Italian, Russian, Portuguese, and Dutch for routing/capability coverage, with source provenance and role separation; lexical gold beyond EN/DE is not required for these routing claims. Include resource present/absent and supported/unsupported combinations. Natural routing samples and adversarial deterministic fixtures are reported separately.

The present C exporter falls back to the bundle's requested language with empty capabilities when detection is undetermined. That may be a valid explicitly requested-language scenario, but the corpus gold language must not become an automatic-mode fallback. Verify the production policy and enforce it in the harness. Only the scorer may access gold in a pure automatic detection test. Include controlled tests changing only the manifest gold label to detect inadvertent dependence.

---

# 27. ADR-0002 hard invariants

The corpus run should count violations of the following as integer safety metrics.

Expected value for every one is:

```text
0
```

| Violation |
|---|
| unknown language silently becomes English |
| supported non-English document receives English provider without declared compatibility |
| French/Italian/etc. frequency request reaches English frequency provider |
| German definition request reaches ECDICT through generic fallback |
| English request falls through to German Wiktionary |
| known-different language records merge in the library |
| incompatible cached result reused across languages |
| incompatible backfill marker suppresses correct-language work |
| failed/missing definition creates verified-known evidence |
| stale work from old document-language revision publishes after a language change |

A single occurrence of these is an architectural bug, not something to average away as “99.9% accuracy.”

Each invariant requires a named deterministic or integration scenario, a real production call path, opportunity count, assertion evidence, and violation count. Zero violations with zero opportunities means not tested. Use isolated temporary persistence and caches and controllable delayed operations for language-change races. The evidence collector belongs in validation; production domain semantics stay in Core and native services in App. No new reader-native escape hatch or allowlist exception is justified by this experiment.

---

# 28. Statistical unit

Occurrences are nested in lexical decisions, documents, works, and potentially shared authors/source pipelines. The current 50 holdout files represent 26 work families, including 24 EN/DE pairs and two English singletons. They are not 50 independent book replicates.

The current manifests also contain two Christopher Clark works. The GDPR translation pair has inconsistent unattributed-author labels. Normalize metadata from source evidence before freeze and build dependency groups by connected work-family and genuine shared-author links. Never connect all anonymous works merely because their authors are unknown. Current relationships imply 25 groups after joining the two Clark works; verify this after metadata review. Retain source-pipeline/translator dependence metadata and predeclare sensitivity groupings where justified.

Amend the original work-only resampling rule: use dependency-group paired resampling for primary uncertainty, retaining work-family bootstrap as a sensitivity analysis. Every draw retains all translations/documents/occurrences and all checkpoint/mode predictions in that group. Duplicate draws receive independent resample scope IDs so predicted clusters do not merge across draws. Recompute the exact chosen weighted statistic for every replicate.

Report two-sided 95% intervals. For a lower-is-better non-inferiority difference `d = candidate − reference`, pass only if the upper bound is at most the frozen margin. For a higher-is-better benefit, require the lower bound to reach its frozen improvement threshold. This uses the same conservative two-sided interval endpoints rather than silently switching to one-sided 95% tests.

The Wilson split interval remains the ADR criterion; clustered intervals supplement it. Bootstrap intervals describe uncertainty under the declared work/dependency sampling model, not a probability sample of all readers' books. With few clusters or rare events, examine stability in development simulations and leave-one-group-out sensitivity. A zero-event empirical bootstrap can be degenerate; do not claim zero population risk.

Freeze replicate count and seed using synthetic/development Monte Carlo stability and computational checks, not by selecting favorable holdout bounds. Preserve the existing seed 20261002 unless a documented pre-freeze amendment is needed. Specify undefined-replicate handling: report the valid fraction; if any endpoint's prespecified reliability/support requirement is unmet, mark its gate inconclusive. Do not silently drop undefined values and report a nominal full bootstrap.

---

# 29. Do not mix micro and macro summaries

Use equal-work macro estimates as the primary corpus summary: compute within-document metrics, average documents within each work family, then average works. This prevents translated pairs from automatically receiving twice the weight of singletons. Dependency groups define uncertainty, not the estimand's work weighting. Bootstrap recomputes this same weighting, rather than attaching micro intervals to macro points.

Retain pooled micro occurrence and pair summaries, document-macro, and language/genre/format strata. A token or pair micro statistic weights exposure in the annotated sample; it is not whole-library exposure unless the selection design supports that inference. For ratios, freeze whether aggregation is mean of document ratios or ratio of pooled counts; publish both where useful and label them.

Report numbers of scheduled documents, usable documents, works, dependency groups, eligible occurrences, and events for every stratum. Zero-denominator documents remain visible even if a ratio is undefined. Freeze support requirements before outputs. EN and DE each have quality/coverage guardrails; small genre/format subgroups are descriptive unless adequately powered and predeclared for gating. Four English EPUBs cannot establish universal EPUB performance.

---

# 30. Predeclare material-worsening thresholds

Keep exact inherited gates: split precision >= 98%; two-sided Wilson 95% lower >= 95%; automatic splits without required NLP = 0; routing violations = 0; controlled semantic parity mismatches = 0 where equivalence is required.

Complete a machine-readable endpoint registry before holdout access. Each entry contains population/panel, checkpoint and mode contrast, metric version and formula, fixed aggregation, direction, absolute or relative scale, benefit/margin value, confidence method, language gates, minimum support, multiplicity role, and fail/inconclusive action.

Required families are: A→B B³ precision and recall improvement at comparable coverage; A→B assessment-instability reduction; A→B false-merge/false-split safety; useful resolution/correct-yield/direct-evidence burden; B→C requested parity; B→C automatic non-inferiority; and A→C net benefit with the same product guardrails. Broad merge rate is complemented by contamination measures. Performance, cross-format parity, degradation, and routing are independent required gates.

Numerical margins not specified by the ADR remain pending development/product justification. Express tolerances in percentage points or another explicit unit. A margin answers the largest acceptable product harm; observed development variance sizes the experiment and does not by itself justify permitting harm. If feasible sample size cannot distinguish an acceptable margin, report infeasibility or inconclusive evidence rather than enlarge the margin.

Use a conjunctive release rule: all required primary endpoints and guardrails must pass; no choosing whichever endpoint looks best. Predeclare handling of separately advertised superiority claims (for example fixed hierarchical testing); diagnostic strata/curves do not become new discoveries with unadjusted claims. Freeze EN/DE requirements so an English gain cannot hide a German failure.

Budget annotation and event support before confirmation using development event yields, rejection rates, clustering, and expected effect sizes. Preserve 250+ actual split decisions per claimed B/C candidate as an adequacy requirement, and freeze language and cluster-diversity minima. More bootstrap repetitions cannot compensate for too few independent works or split events. Do not inspect holdout model outputs to estimate its event yield.

---

# 31. Development tuning loop

Development data may be used repeatedly.

The allowed loop is:

```text
run development corpus
→ inspect failures
→ classify failure modes
→ change code/policy
→ rerun development corpus
```

Keep a failure taxonomy, for example:

```text
wrong language
wrong lemma
wrong anchor
false single
false split
false merge
over-abstention
residual assignment error
capitalization artifact
OCR/extraction artifact
provider-routing error
cache/provenance error
format-parity error
```

Do not just record “incorrect.”

This taxonomy will tell you whether the next improvement belongs to:

```text
ADR-0001 reconciliation
ADR-0002 routing
language-specific analyzer
document extraction
future sense handling
```

---

# 32. Confirmatory freeze

Before running the frozen holdout, create a signed/hashable experiment manifest containing:

```text
protocol version
A SHA
B SHA
C SHA
analysis-code SHA
corpus manifest SHA
gold manifest SHA
document IDs/hashes
included/excluded documents
sampling policy
primary metrics
secondary metrics
hard gates
non-inferiority margins
bootstrap method
number of bootstrap replicates
planned stratification
missing-data policy
stopping/sample-enrollment rule
```

The analysis code should be executable before the holdout results exist.

A useful test is:

> Could another developer run the experiment from this manifest without asking what statistical decision to make after seeing the results?

If not, the protocol is not frozen enough.

Use separate milestone records for role freeze, sampling/protocol freeze, gold freeze, candidate freeze, and executable-analysis freeze. A role-frozen corpus is not a ready-to-run experiment. The final execution certificate references every milestone and is rejected until all required fields are concrete and validated.

Include panel and mode inventory; dependency-group mapping; annotation guidelines and agreement/adjudication records; resource/capability and extraction digests; endpoint registry; opportunity minima; exact allowed retry counts/classes; runtime/performance configuration; ownership of release decisions; and private evidence locations. Verify actual content hashes transitively. A set of well-formed hash strings is insufficient.

A report aggregator consumes natural-text, split-event, assessment, routing, degradation, parity, and performance evidence from the same frozen identities. Missing, incompatible, or not-measured evidence blocks an overall pass. Demonstrate this with a complete synthetic dry run, including intentional failures, before sealing the holdout.

---

# 33. Relationship to existing reservations

Keep this corpus program separate from existing vocabulary reservations. The original referred to v17; the current repository also contains `development-confirmation-reservation-v18.json` with `executionStatus: reservedNotExecuted`. Neither is authorized for consumption by writing this plan or preparing this corpus.

Preserve each reservation's own order: independent statistical/research/privacy review → clean candidate freeze → analysis freeze → reviewed authorization → reserved-evidence consumption. Record reservation identities and no-consumption status in the run manifest. Development corpus expansion does not count as satisfying a separately reserved confirmation or release holdout.

---

# 34. Holdout execution

Once everything is frozen:

```text
do not inspect partial correctness results
do not stop early because results look good
do not add favorable books
do not remove difficult books
do not change thresholds
do not patch code
```

Run all planned documents/checkpoints.

Failures due to infrastructure may be rerun only under the predeclared retry policy.

A model failure is not an infrastructure failure.

Run every scheduled document and mode. The operator may monitor infrastructure/provenance completion without viewing correctness. Freeze finite retry limits before execution. A valid empty output or model crash is retained as a failure outcome; an absent export cannot silently remove a scheduled document. Record crash/failure status through an explicit schema and missingness rule so both scoring and completeness remain auditable.

No scored rerun after a linguistic change is the same confirmatory experiment. For an analyzer defect after unblinding, preserve the original outputs/report and publish a correction with its impact; a confirmatory promotion claim after outcome-informed analytical choices needs fresh independent confirmation. Do not erase an unfavorable run.

---

# 35. Decision table

Produce separate tables for ordinary-occurrence, reconciliation, challenge, and routing/scenario evidence. Each lexical table identifies A requested, B requested, C requested, and C automatic, with the predeclared paired contrasts and intervals. Never put A/B oracle language accuracy into detection deltas.

Retain every original metric row: joint lemma+POS accuracy, resolved occurrence/anchor coverage, ambiguous/unresolved rates, B³ precision/recall/F1, split precision and Wilson lower bound, false-split/false-merge pair rates, residual accuracy, unavailable-NLP split count, first-question change, theta JSD, deck symmetric difference, format mismatch, wrong-provider calls, and false-English fallbacks. Add all-occurrence correct/incorrect yield, missing/extra output, merge impurity/affected occurrences, actual split-event support and unassessable counts, direct-evidence burden, extraction/gold rejection, and measured performance budgets.

Every gate row includes eligible count, effect, interval, threshold, status, evidence artifact hash, and reason. Statuses distinguish pass, fail, inconclusive, not measured, and invalid run. No zero denominator becomes a pass. The overall release disposition is pass only if every required gate passes; integrity problems yield invalid evidence, observed hard violations fail, and missing precision/support produces inconclusive evidence.

Publish EN, DE, genre, format, NLP/attestation availability, gold single/multi-POS, occurrence-count bands 2–3, 4–7, 8+, and singleton strata where appropriate. Publish both micro and work-macro results and sensitivity analyses. Sparse cells are not hidden. Commit redacted reports and decisions; archive raw exports privately with retrievable hashes.

---

# 36. Interpretation

ADR-0001 is supported only if B passes its actual split-decision gate, demonstrates material B³ precision/recall improvement at comparable useful coverage, reduces the frozen gold-relative assessment-instability endpoint, and meets merge/split, yield, burden, format, degradation, and performance gates. Resolving fewer hard cases may be correct, but cannot override a failed useful-coverage requirement.

ADR-0002 is supported only if C requested preserves unchanged EN/DE semantics, C automatic meets integrated quality/coverage non-inferiority rules, document-language behavior is measured against gold, and every required fail-closed invariant is exercised without violations. Natural lexical exports alone are insufficient.

The complete architecture is supported if A→C automatic passes the frozen net-benefit and product-safety rules. Statements apply to the frozen EN/DE corpus, sampled populations, tested resources, and runtime. No universal book error rate or real-learner benefit is established.

Even a statistical pass is evidence for a separate release decision. Do not automatically enable experimental algorithm v7, migrate persisted data, consume reservations, or promote PRs. Record what is supported, what is inconclusive, and what remains unmeasured.

---

# 37. What to do if the holdout fails

Do not tune against it and rerun while continuing to call it holdout evidence.

Instead:

```text
freeze the failed report
document the failure
reclassify that holdout as consumed evidence
diagnose using development data
change the implementation
allocate a new algorithm/provider/protocol version if semantics changed
select a fresh independent holdout
repeat the confirmatory procedure
```

A failed holdout is useful evidence.

It should not disappear from the history merely because the next implementation fixes the problem.

---

# 38. Recommended artifact layout

Keep the operational evidence under `docs/plans/vocabulary-validation-evidence/`, with explicit versioned corpus/holdout manifests, annotation guidelines, sampling policy, endpoint registry, analysis rules, final freeze, redacted run metadata, reports, and separate ADR-0001/ADR-0002 decisions. Maintain a private archive for books, prose, annotations, full sample bundles, and raw exports.

This revision is delivered separately under `docs/plans/representative-book-validation-revision/` so it does not overwrite the currently edited protocol or analysis rules. `improved-plan.md` is a proposed replacement specification, not an execution authorization or a claim that its new checks already exist. `original-plan.md`, ledgers, delta manifest, snapshots, and verification record retain revision provenance.

Every generated experimental artifact carries schema and metric versions, source/sample/gold hashes, software and harness SHA, panel/mode, protocol identity, generation timestamp, relevant provider/reconciler/resource versions, and frozen environment identity. The release aggregator must reject evidence from different freezes.

---

# 39. Recommended execution order

| Step | Concrete work and exit evidence |
|---|---|
| Establish baseline | Preserve existing edits; record HEAD, diff hashes, corpus roles, checkpoint ancestry, and holdout exposure history. Confirm no reserved evidence is consumed. |
| Repair measurement contracts | Version panels/metrics/modes, actual split-event identity, range joins, coverage denominators, extra-output rules, dependency groups, and gold protocol. |
| Verify harness | Independent hand-calculated regressions, freeze tamper tests, historical exporter fidelity, CI wiring and macOS checks pass. Full synthetic aggregator dry run exercises pass/fail/inconclusive paths. |
| Pilot development | Use outcome-independent pilot selection across EN/DE and PDF/EPUB. Measure annotation time, rejection, event yield, and variance. Do not open holdout predictions. |
| Complete development evidence | Annotate the planned 20 development documents; run separate ordinary, reconciliation, and challenge analyses. Run A/B/C plus assessment, routing, degradation, parity, and performance. Iterate implementation only here. |
| Finalize candidates and rules | Preserve historical candidates; if changed, freeze new B and C with correct ancestry. Justify margins, coverage, support and cluster minima, sample budgets, bootstrap configuration, and retry rules. If infeasible, stop with a documented inadequate-design decision. |
| Freeze confirmatory sampling | Preserve the 50-document membership if still unexposed; freeze the revised sample policies before predictions, with a documented protocol amendment. Confirm source metadata/dependency groups. |
| Complete blind human gold | Independently double-annotate all scoring occurrences, adjudicate, record exclusions and agreement, and freeze gold plus complete decision scopes. |
| Issue execution certificate | Hash candidate, source, sample, gold, resources, runtime, harness, endpoint registry, and all scenario suites. No pending required field or untested evidence consumer. |
| Execute once | Run all documents/modes and prespecified companion suites with isolated state and infrastructure-only monitoring. Apply only frozen retries. |
| Analyze and decide | Publish all paired effects, coverage, language/cluster support, safety opportunities, limitations, and pass/fail/inconclusive decision. Independent review checks artifact identity and frozen rule application. |
| Respond to outcome | A pass supports a separately reviewed rollout. Failure or inconclusive evidence is retained; fixes require a new candidate and fresh confirmation when the holdout has informed them. |

The next milestone is a trustworthy development pilot and executable measurement contract, not a confirmatory run. Human annotation, margin justification, and independent release review remain real work; this plan does not fabricate their results.

---
