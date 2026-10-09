I’d structure it as a **three-checkpoint, two-stage experiment**: broad development evidence first, then a genuinely frozen confirmatory corpus. One repository-specific detail matters before you start: PR #12 has moved forward to `ac321721…` and now contains the representative-book scaffold, while PR #13 is still stacked on the older #12 revision `cffa869…`. So **do not freeze checkpoint C until #13 has been rebased onto the final #12 head**.

Here is the protocol I would use as the experiment specification.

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

Use exactly three frozen software checkpoints.

| Checkpoint | Meaning | Revision |
|---|---|---|
| A | Pre-ADR-0001 baseline | PR #12 base revision `d74a198551f437814b6f305342c235523ecf8df3` |
| B | ADR-0001 only | Final frozen head of PR #12 |
| C | ADR-0001 + ADR-0002 | Final PR #13 revision after rebasing it onto the frozen B revision |

Do not use the current PR #13 revision as final checkpoint C until it contains the final PR #12.

The relationship must be:

```text
A
│
└── B
    │
    └── C
```

not:

```text
A
├── B
└── C based on an older B
```

Record the full 40-character commit SHA for every checkpoint in the experiment manifest.

No checkpoint may change after confirmatory analysis begins.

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

Create two corpus panels.

## Representative panel

This estimates behavior on ordinary book material.

Sampling must not depend on whether A, B, or C thinks an anchor is difficult.

A safe procedure is:

```text
book
→ predetermined page sample
→ token/anchor sampling independent of A/B/C outcomes
→ human gold annotation
→ run A/B/C
```

Do not select only anchors where Apple reports multiple POS values.

Otherwise the resulting corpus is a challenge set, not representative evidence.

## Challenge panel

This deliberately over-samples dangerous cases.

The existing:

```text
representative-book-candidate-v1
```

generator is appropriate here.

It prioritizes anchors with properties such as:

```text
multiple observed POS classes
OtherWord involvement
capitalization changes
many occurrences
multiple pages
```

Challenge-panel metrics must be reported separately from representative-panel metrics.

Never average the two panels together and call the result “book accuracy” unless a predeclared sampling-weight scheme justifies it.

---

# 7. Existing representative-book tooling

PR #12 already contains the beginning of the correct pipeline.

The candidate generator:

```text
scripts/build_vocabulary_representative_book_candidates.swift
```

currently supports PDF development material.

Its default parameters are:

```text
sample pages:       32
maximum anchors:    80
max occurrences:    12
```

The tool records:

```text
source SHA-256
sampled page numbers
sampled-text SHA-256
page count
token count
candidate count
selection-policy version
```

while keeping extracted book prose outside the repository.

Preserve this principle for the complete corpus.

Repository:

```text
metadata
hashes
gold-compatible fixtures
reports
```

Local/private corpus storage:

```text
books
extracted prose
annotation context
```

Do not commit full copyrighted book text simply because it is useful for validation.

---

# 8. Development candidate generation

For a PDF development document, compile the existing generator once:

```bash
mkdir -p .build/representative-books

xcrun swiftc \
  -O \
  -warnings-as-errors \
  -framework PDFKit \
  -framework NaturalLanguage \
  -framework CryptoKit \
  scripts/build_vocabulary_representative_book_candidates.swift \
  -o .build/representative-books/build-candidates
```

Then run:

```bash
.build/representative-books/build-candidates \
  --pdf "/path/to/book.pdf" \
  --language en \
  --alias book-alias-en \
  --genre literary-fiction \
  --template "/private/annotations/book-alias-en.json" \
  --metadata "docs/plans/vocabulary-validation-evidence/book-alias-en-metadata.json"
```

For German:

```bash
.build/representative-books/build-candidates \
  --pdf "/path/to/book.pdf" \
  --language de \
  --alias book-alias-de \
  --genre literary-fiction \
  --template "/private/annotations/book-alias-de.json" \
  --metadata "docs/plans/vocabulary-validation-evidence/book-alias-de-metadata.json"
```

Run:

```bash
./scripts/test_vocabulary_representative_book_candidates.sh
```

before processing corpus sources.

If you change:

```text
page sampling
candidate ranking
maximum anchors
maximum occurrences
token policy
```

record the parameters and allocate a new candidate-selection policy version if the semantics change.

Do not silently reuse `representative-book-candidate-v1`.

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

The confirmatory corpus should use two independent annotators for at least the high-consequence population:

```text
all true multi-POS anchors
all system-predicted splits
all annotator-disagreement cases
a random sample of ordinary single-POS anchors
```

A stronger protocol double-annotates every confirmatory occurrence.

Annotator 1 and Annotator 2 work independently.

Then record:

```text
lemma agreement
POS agreement
complete lemma+POS agreement
partition agreement
```

Disagreements are adjudicated before model outputs are opened.

Preserve:

```text
annotation 1
annotation 2
adjudicated gold
reason for adjudication
```

rather than overwriting the original labels.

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

For every checkpoint/report, retain:

| Metric | Interpretation |
|---|---|
| resolved occurrence coverage | fraction of annotated occurrences receiving resolved identity |
| resolved anchor coverage | fraction of anchors resolved single/split |
| ambiguous rate | deliberate abstention due to conflict |
| unresolved rate | insufficient evidence |
| joint lemma+POS accuracy | correctness among resolved occurrences |
| B³ precision | resistance to false merging |
| B³ recall | resistance to false splitting / fragmentation |
| B³ F1 | combined partition quality |
| predicted split count | number of automatically created multi-POS partitions |
| correct predicted split count | predicted splits corresponding to true multi-POS anchors |
| split precision | safety of automatic splitting |
| split precision Wilson 95% CI | uncertainty in split precision |
| false-split pair rate | same true item incorrectly separated |
| false-merge pair rate | distinct true items incorrectly merged |
| residual assignment accuracy | assignment accuracy within correctly split anchors |

B³ is appropriate here because ADR-0001 is fundamentally a clustering/partition problem rather than simply a token-labeling problem.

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

---

# 17. Risk–coverage analysis

ADR-0001 is deliberately a selective classifier:

```text
resolve
or
abstain
```

Therefore accuracy alone is not enough.

For every system plot/report:

```text
error/risk
versus
resolved coverage
```

The existing evaluator varies structural corroboration thresholds:

```text
2
3
4
```

and produces a risk–coverage series.

Interpret the curve as an engineering trade-off:

```text
higher threshold
→ generally more abstention
→ potentially safer resolved identities
```

Do not describe the threshold as a calibrated probability.

Do not accept a system solely because its precision becomes excellent after abstaining from almost everything.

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

---

# 20. End-to-end A/B/C run

For each document:

```text
same source bytes
same sampled pages/text
same gold
same machine/runtime where possible
same requested language setting
same network policy
same random/deterministic seeds
```

Run:

```text
A
B
C
```

independently.

Never allow:

```text
A cache → B
B cache → C
```

Use isolated application/cache/store directories.

Every checkpoint starts clean.

The resulting comparison becomes:

```text
gold
│
├── A prediction
├── B prediction
└── C prediction
```

for the same occurrence population.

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

This comparison has a different interpretation.

ADR-0002 is not supposed to invent a better POS reconciliation algorithm.

Therefore for correctly resolved English/German documents, the first expectation is **semantic preservation**.

Compare B and C occurrence by occurrence.

For behavior whose provider semantics have not intentionally changed, aim for exact parity in:

```text
lexical partition
resolution state
assessment identity policy
candidate population
assessment path
```

Any B→C difference must be investigated.

Do not automatically accept it because C happens to score better.

Unexpected improvement can indicate the same hidden routing change as unexpected regression.

For ADR-0002-specific behavior, C should improve the system in another dimension:

```text
correct language identity
correct provider selection
fail-closed missing capabilities
cross-language persistence isolation
cross-language cache isolation
```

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

---

# 28. Statistical unit

Do not treat every token as statistically independent.

Occurrences are nested:

```text
occurrence
→ anchor
→ book
→ author/work/domain
```

Two hundred occurrences of one repeated word in one novel are not equivalent to two hundred independent lexical decisions from different books.

The existing Wilson gate should still be reported exactly as defined by ADR-0001 for predicted split decisions.

In addition, report robustness uncertainty using resampling where the primary resampling unit is the **book/work**, not the individual token.

For aggregate A/B/C deltas, use a paired book-level bootstrap:

```text
resample books/work clusters with replacement
→ retain all sampled anchors/occurrences within each book
→ recompute A/B/C difference
→ repeat many times
→ report 95% interval
```

If several translations/editions belong to the same underlying work, use the work family as the cluster where appropriate.

This prevents one huge book from creating artificially tiny uncertainty estimates.

---

# 29. Do not mix micro and macro summaries

Report both.

## Micro view

Each occurrence contributes according to its count.

Useful for:

```text
user exposure
token consequences
overall partition behavior
```

## Macro view

Average first within:

```text
book
language
genre
```

so large books cannot dominate everything.

A result is much more convincing when the conclusion survives both views.

---

# 30. Predeclare material-worsening thresholds

Some ADR gates are already numeric:

```text
split precision >= 98%
Wilson lower >= 95%
unavailable-NLP automatic splits = 0
```

Other ADR requirements say things such as:

```text
false merges must not materially worsen
assessment instability should decrease
```

Before opening the confirmatory results, convert these phrases into explicit decision rules.

Do not derive the margin after seeing C.

For example, the statistical analysis plan should state:

```text
metric
direction of improvement
maximum acceptable regression
aggregation level
confidence method
whether it is hard-gating or diagnostic
```

The actual numerical non-inferiority margins should be justified using development evidence and product consequences, then frozen.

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

---

# 33. Relationship to the existing v17 reservation

Do not automatically consume the currently sealed v17 development-confirmation reservation merely because the large corpus is ready.

The repository currently requires:

```text
independent statistical/research/privacy review
→ clean candidate freeze
→ analysis freeze
→ reviewed authorization
→ only then consume reserved evidence
```

Preserve that boundary.

The representative development corpus can be expanded and used without pretending that doing so constitutes the reserved confirmatory run.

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

---

# 35. Decision table

At the end, produce one table like:

| Metric | A | B | C | A→B | B→C | A→C | Gate |
|---|---:|---:|---:|---:|---:|---:|---|
| joint lemma+POS accuracy | | | | | | | |
| resolved occurrence coverage | n/a | | | | | | |
| resolved anchor coverage | n/a | | | | | | |
| ambiguous rate | n/a | | | | | | |
| unresolved rate | n/a | | | | | | |
| B³ precision | | | | | | | |
| B³ recall | | | | | | | |
| B³ F1 | | | | | | | |
| split precision | | | | | | | ≥98% |
| split Wilson lower | | | | | | | ≥95% |
| false-split pair rate | | | | | | | frozen rule |
| false-merge pair rate | | | | | | | frozen rule |
| residual accuracy | n/a | | | | | | |
| automatic splits without NLP | | | | | | | 0 |
| first-question change vs gold | | | | | | | diagnostic |
| theta JSD vs gold | | | | | | | diagnostic |
| deck symmetric difference | | | | | | | frozen rule |
| cross-format semantic mismatches | | | | | | | 0 where required |
| wrong-language provider calls | | | | | | | 0 |
| false-English fallbacks | | | | | | | 0 |

Follow this with stratified tables for:

```text
English
German
genre
format
NLP availability
gold single/multi-POS
occurrence-count band
```

Do not let a strong English aggregate hide a German regression.

---

# 36. Interpretation

## ADR-0001 succeeds if

B demonstrates that the new reconciliation architecture produces safer lexical partitions at useful coverage and satisfies the automatic-split safety gate, while false merges, false splits, assessment consequences, format parity, degradation and performance satisfy the frozen acceptance rules.

The expected result is not necessarily:

```text
B resolves more than A
```

It may correctly be:

```text
B resolves fewer difficult cases
but makes substantially fewer consequential identity errors.
```

## ADR-0002 succeeds if

C retains B's ADR-0001 quality for English/German while eliminating unsafe language substitution and cross-language provider/identity leakage.

For unchanged EN/DE provider semantics, unexplained B→C lexical differences are suspicious and require investigation.

## Complete architecture succeeds if

A→C shows a net improvement in lexical correctness/safety without unacceptable product burden, while language identity is now fail-closed and extensible.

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

A practical evidence structure is:

```text
docs/plans/vocabulary-validation-evidence/
    representative-book-development-corpus-v1.md
    representative-book-holdout-manifest-v1.json
    representative-book-experiment-plan-v1.md
    representative-book-analysis-freeze-v1.json

    runs/
        checkpoint-a/
        checkpoint-b/
        checkpoint-c/

    reports/
        development/
        confirmatory/
        comparisons/

    decision/
        adr0001-book-validation-decision-v1.md
        adr0002-book-validation-decision-v1.md
```

Keep extracted prose and source books outside Git.

Each generated artifact should carry:

```text
schema version
source hashes
software SHA
experiment-plan version
generation timestamp
relevant provider/reconciler versions
```

---

# 39. Recommended execution order

1. **Finish PR #12 first.** Freeze the exact ADR-0001 candidate revision B.

2. **Rebase PR #13 onto B.** Resolve all integration changes, rerun CI, then freeze C.

3. **Inventory the large corpus before producing additional predictions.** Assign each document `development`, `confirmatory`, or `excluded`.

4. **Expand the development corpus first.** Use the existing candidate generator as a challenge-set tool across many books and genres rather than relying primarily on Martin Eden.

5. **Annotate development gold.** Use the materializer and existing lexical-partition evaluator to expose failure modes.

6. **Add the end-to-end checkpoint exporter.** This is necessary to compare the old pipeline A with the full B/C pipelines without conditioning everything on gold anchor construction.

7. **Use development evidence to finalize thresholds and the statistical analysis plan.**

8. **Create the independent holdout.** Prefer different documents, authors, genres and source pipelines from development material.

9. **Double-annotate/adjudicate confirmatory gold.**

10. **Freeze all SHAs, manifests, gold, gates and analysis code.**

11. **Run A, B and C on identical source material under an identical runtime.**

12. **Run ADR-0001 partition/reconciliation analysis.**

13. **Run ADR-0002 language-routing/capability analysis, including unsupported-language sources.**

14. **Run cross-format and graceful-degradation strata.**

15. **Compute paired A→B, B→C and A→C reports with book/work-level uncertainty.**

16. **Make the release decision from the frozen rules.**

This order preserves causal interpretability:

```text
A → B = ADR-0001 contribution
B → C = ADR-0002 contribution
A → C = complete architecture
```

while keeping the final confirmation scientifically independent from the development process.

Two aspects are especially important scientifically. First, ADR-0001's abstention design should be evaluated as a **risk–coverage trade-off**, rather than rewarding forced classification; that is the standard framing for selective classification. [Journal of Machine Learning Research](https://jmlr.org/papers/v11/el-yaniv10a.html) Second, the book/work—not each occurrence—should be treated as the important clustering unit for uncertainty because observations within one book are correlated; cluster-level resampling preserves that dependence instead of pretending every token is independent. [PubMed Central (PMC)](https://pmc.ncbi.nlm.nih.gov/articles/PMC9682968/)

The biggest thing I would add to the repository before running the final experiment is the **common end-to-end A/B/C exporter**. The representative-book tooling you already added is very good for validating the reconciler, but because its fixture is reconstructed around human-reviewed gold lemmas, it cannot by itself prove that the whole `text → lemma/anchor → reconciliation → assessment` pipeline improved.