# Representative-book low-human validation implementation plan

Date: 2026-10-08. This is the implementation specification for the updated experiment protocol. It incorporates the accepted low-human direction, the current harness at `33c67e4`, and the researched methods. It does not claim that the new route is implemented, statistically frozen, or ready to consume holdout predictions.

## 1. Outcome, scope and acceptance

Deliver a local validation workflow that processes the corpus broadly, uses machine reference labels as auxiliary information, and requests a small, bounded amount of human work. It must preserve the existing ADR safety and release requirements and report inconclusive results when the requested effort cannot support them.

The default first delivery is an automated development comparison plus a probability audit, not an attempt to annotate every sampled token. Keep the shipping linguistic implementation and algorithm selection unchanged. New reference inference, sampling, annotation and statistical logic belongs to experiment tooling under `scripts/`; existing domain/assessment semantics remain in Core and LeafReaderValidation. Do not introduce a Core dependency on Python/Stanza or a new App/native-reader seam.

Acceptance requires: all scheduled documents have explicit dispositions; references and human labels cannot be confused; all four run configurations remain comparable under their defined language policies; audit selection is reproducible and probabilistic; first-pass annotations are blind; point estimators and confidence bounds pass independent finite-population checks; both freeze stages bind actual artifacts; and no report obtains a release pass from machine agreement, missing evidence or a weakened gate.

Source books, text windows, context, reference outputs and human records remain private. Reviewed metadata, hashes, configurations, safe synthetic fixtures and redacted reports may enter Git. The local reference processes prose offline; no external LLM service is needed for the default implementation.

## 2. Verified starting point and preserved contracts

| Item | Current evidence | Consequence |
|---|---|---|
| Corpus membership | 70 source files; 20 development and 50 confirmatory | Preserve every role and work/author relationship |
| Source audit on 2026-10-07 | All 70 hashes matched; 67 bounded samples; 30,897 candidate occurrences | Reuse source investigation, not the old binary as a confirmatory build attestation |
| Extraction failures | Two development EN PDFs and one confirmatory EN PDF have no readable PDFKit text | Keep failures visible and give them no invented token/gold frame |
| Earlier pilot | Four fiction documents; 2,198 ordinary plus 187 reconciliation occurrences; no human gold | Archive its workload evidence; completion is not a prerequisite for broader automation |
| Harness | Historical exports, four language modes, actual split events, analysis, assessment/invariant/performance producers and release aggregation exist | Extend their contracts; avoid parallel production algorithms |
| Execution boundary | Current exporters/freezer require complete frozen gold in both panels | Implement a separate typed audit route; do not bypass the old validation |
| Endpoint values | Margins, useful coverage, split-diversity minima and bootstrap count remain draft | Derive/freeze through development and product justification, not fabricated constants |

The historical checkpoints remain A `d74a198551f437814b6f305342c235523ecf8df3`, B `ac321721cdd52d966cc859040106feb544a67735`, and C `970b049d7aa3a0770c6b9dfa84e6b40e6e327da9`. C contains B. Development fixes may produce newly named immutable candidates; freeze the final ancestry and changed feature/provider configuration before confirmation.

Keep A requested, B requested, C requested and C automatic. Requested-language runs are not detector baselines. C automatic must not acquire requested/gold language when detection is undetermined. Keep ordinary, repeated-surface reconciliation and development challenge panels separate; no shared accuracy total.

Preserve coarse identity `language + lemma + POS`, exact physical-range joins, fixed C/W/U/M accounting in complete-gold evaluation, actual split-event identity, equal-work macro summaries, dependency-group sensitivity, all routing/degradation/parity/performance/assessment gates, private evidence, and v17/v18 reservation isolation. No automatic production promotion follows a statistical report.

## 3. What to implement from the papers

| Method | First implementation | Later work and boundary |
|---|---|---|
| Prediction-Powered Inference | Fixed machine proxy plus probability-audit residual correction for bounded additive outcomes | Use finite-frame uncertainty; do not import i.i.d. Gaussian error bars for tiny clustered audits |
| Stratified PPI | Language-stratified weighted draws preserving document/work macro weights; keep language/genre/format reporting | Development-based budget allocation may follow measured residual variance; sparse strata remain inconclusive |
| PPI++ | Support frozen reference weights of zero or one per scalar endpoint; zero is the audit-only fallback | Fractional/adaptive weights are deferred until independently validated with development-only tuning |
| Active Testing | Separate up-to-50 development diagnostic items; inferential audit uses uniform draws within documents | Probability-corrected active acquisition is deferred; disagreement-only samples are never scored as representative |
| Stanza | One local EN/DE lemma/POS reference with frozen package/model/configuration provenance | No ensemble, dependency parser, NER, sense labeling or reference retraining in the first delivery |
| Annotated UD data | Reuse current fixtures and eligible disjoint external gold to validate normalization/mapping/reference behavior | Check licenses, training overlap and domain; do not replace real-book claims with treebank scores |
| Sequential confidence methods | Fixed sample/time budgets and a fixed final analysis | Outcome-based early stopping remains forbidden; any future confidence-sequence route needs a separate amendment |

These are adaptations, not a claim that a paper proves this implementation. PPI supplies a bias-correction principle; StratPPI/PPI++ supply efficiency ideas with asymptotic conditions; Active Testing explains acquisition bias; Stanza supplies linguistic reference machinery. The statistical design below controls which ideas are used in the first implementation.

## 4. Existing files, planned changes and ownership

| Owner/file | Planned responsibility |
|---|---|
| `scripts/build_vocabulary_representative_book_candidates.swift`, `scripts/representative_book_source_support.swift`, sample-bundle builder | Reuse extraction and prediction-independent frames; separate stable frame provenance from human annotation hashes |
| New `scripts/representative_book_probability_audit_contract.py` | Shared typed schema validation, artifact identities, route/phase transitions, audit design and label provenance; one authoritative contract |
| New `scripts/build_representative_book_reference.py` | Local frozen Stanza adapter, alignment/mapping, deterministic reference cache and reference manifest |
| New `scripts/build_representative_book_probability_audit.py` | Weighted with-replacement language-pool selection, work/document weights, inclusion probabilities, second-review selection and diagnostic queue |
| New `scripts/serve_representative_book_probability_audit.py` | Small loopback-only review interface, immutable submissions, progress and active-time records; embed simple HTML, avoid a web-framework project |
| New `scripts/analyze_representative_book_probability_audit.py` | Additive endpoints, paired correction, exact finite-frame bounds, nonresponse bounds, reliability and evidence report |
| `scripts/run_representative_book_checkpoint_exports.py`, shared Swift export schema | Explicit route-aware pre-output authorization, frame provenance and all scheduled run dispositions; reuse historical compilation and run configurations |
| `scripts/freeze_representative_book_experiment.py` | Add two audit freeze phases while retaining exhaustive-gold behavior and all non-annotation prerequisites |
| `scripts/aggregate_representative_book_release_evidence.py` | Verify route, phase, estimand, method and hash bindings; distinguish audited evidence from provisional comparisons; preserve mandatory gates |
| Existing analyzer, gold/materializer and annotation contract | Keep full-gold semantics and regression behavior; share existing pure key/join helpers through a narrow common module only when needed |
| Analysis rules, endpoint registry, sampling amendment and execution-prerequisite records | Version route-specific methods, audit scopes, limits and evidence requirements; retain original thresholds |
| `scripts/check.sh` and existing experiment test scripts | Add audit/reference/route tests using small synthetic data; normal CI must not download Stanza models or require private books |

Names of new files are implementation targets; they do not exist yet. Allocate explicit schema/policy versions when the slices land. A missing route field is the legacy exhaustive-gold route, never implicit permission for audit execution. Unknown schema/route/phase values fail validation.

Avoid duplicating the ~2,800-line checkpoint analyzer. Extract only the pure helpers needed by both routes, preserve old behavior with regression evidence, and keep audit estimation in its focused producer. Do not refactor the reader or production persistence as part of this task.

## 5. Artifact and provenance contracts

Each audit artifact carries schema/policy version, data role, panel, physical source/sample identity, generation configuration, software/harness version and its parent artifact hashes. Private artifacts retain usable archive locations; hashes alone are insufficient for recovery.

| Artifact | Required payload and role |
|---|---|
| Source-frame manifest | Every scheduled document; source SHA, extraction implementation, sampled-text/window hashes, original and eligible unit counts, exact occurrence IDs, source/token eligibility policy and explicit extraction/no-token failure |
| Reference manifest/output | Frame hash, Stanza/package/resource/model hashes, language, pipeline/context configuration, mapping/normalization policy, exact alignment status and raw/mapped labels; never human reviewer fields |
| Audit-design manifest | Population per document, budget, sampling seed/procedure, selected IDs and review order, inclusion/pair-inclusion probabilities, work/document weights, diagnostic IDs, second-review selection algorithm/seed/rounding rule, human-time cap, uncertainty/endpoint policy |
| Human-label log and seal | Reviewer identity, stable item ID, label or unassessable reason, immutable first/second submissions and adjudication, active-time events, original-pass digests, realized second-review roster/hash; no generated labels disguised as a human pass |
| Scheduled-run record | All 50 documents × four configurations for each planned panel; valid output, undetermined, model failure, extraction failure or infrastructure failure with source/hash identities and retry provenance |
| Pre-output certificate | Candidate/frame/reference-generation/audit-design/rule/runtime/resource/harness identities, planned claims, complete scenario and performance prerequisites, fixed budgets and retry policy |
| Label-and-output seal | First-certificate hash; actual scheduled outputs and reference hashes; all planned human/event/scope labels, reliability disposition and archive bindings |
| Audit evidence | Estimand and evidence route; machine-only, audit-only and corrected results; scalar uncertainty; exact model coverage; human nonresponse/reliability; all endpoint statuses and both freeze hashes |

For the audit route, a bundle binds to `frameSHA256` and its source/text/policy tuple before human review. An annotation hash is a different later artifact, not a placeholder reused as a frame hash. Keep the existing annotation hash for legacy full-gold bundles. Give new exported records a version that explicitly describes the route; no empty gold manifest or fake approved annotation enables execution.

A sample frame is immutable under both routes. One occurrence is keyed by document/source/sample identity, unit and UTF-16 range. Audit IDs do not change when a reviewer edits a draft or when a new checkpoint assigns a different lexical key. Reuse exact same occurrence labels across configurations and panels only when scoring/context identity matches; store links rather than duplicate independent evidence.

The last source audit used an existing local binary, so regenerate or attest production-of-frame inputs from a clean known source build before confirmation. Keep the old audit as exploratory evidence. Do not rehash it into a stronger claim.

## 6. Local reference adapter and linguistic mappings

Create an isolated validation environment and select one pinned compatible Stanza release and EN/DE model set. Record hashes and training-treebank provenance before processing book text. Download packages/resources during setup, then disable implicit download/fallback during inference. Use CPU initially, load each language model once, and retain a bounded queue. No GPU or new service is required to start.

Run only tokenize/MWT/POS/lemma processors needed by the selected models. Preserve exact source text: no Unicode normalization, whitespace repair, lowercase conversion or dehyphenation before recording reference offsets. Apply production-compatible lexical normalization to label values only, through the existing verified key policy.

Build a prefix map from Python character positions to UTF-16 code-unit offsets; emoji and other non-BMP characters occupy two UTF-16 code units. Validate both boundaries and the exact source substring. Record:

- exact unique analysis: a reference word's physical span equals the scoring occurrence;
- multiple analyses/MWT expansion: the source span has several linguistic words;
- boundary mismatch: overlapping but nonidentical spans;
- no reference: no corresponding span or usable label.

Only exact unique analyses supply a mapped proxy label by default. Multiple/overlapping/no-reference cases retain their reason and stay in the audit frame. They get a neutral proxy score, not a fabricated lemma or an automatic truth judgment. Pretokenized Stanza input is a separately evaluated development alternative; do not switch between pipelines based on which agrees more with a candidate.

| UPOS | LeafReader coarse POS |
|---|---|
| NOUN, PROPN | noun |
| VERB, AUX | verb |
| ADJ | adjective |
| ADV | adverb |
| PRON | pronoun |
| DET | determiner |
| ADP | preposition |
| CCONJ, SCONJ | conjunction |
| INTJ | interjection |
| PART | particle |
| NUM, SYM, PUNCT, X | other, subject to unchanged source eligibility |

Production `unknown` is not an approved human gold POS. Missing/unsupported tags have an unavailable mapping; no convenient POS is guessed. Freeze this mapping after testing it against Core's enum, annotation ontology and existing UD fixtures. Test German nominalized verbs, compounds and capitalization, EN contractions/auxiliaries, historical spelling, proper names, mixed-language quotations and corrupted extraction.

The external reference is imperfect. Use disagreements to find failures, while the probability audit also checks agreement cases. Check Stanza training overlap when using public gold; prefer suitable disjoint evaluation data. Do not tune the reference or its mapping to maximize agreement on the final holdout. Use the same frozen scoring text/evidence scope for all candidate configurations; extra human context must be identified in the annotation guidelines.

Cache reference outputs by sampled text, language, reference/model/resource hashes, pipeline/context, mapping and normalization policy. Cache raw reference analysis separately from checkpoint-dependent proxy outcomes. Fail closed on stale or cross-language cache identity. Candidate C automatic never consumes the reference language or labels.

## 7. Human workflow and bounded sampling

Preserve the accepted effort limits:

- development: at most 100 weighted probability draw slots, initially 50 per language, plus at most 50 separate diagnostic occurrence judgments;
- independent second review: a randomly selected 20% of actual human probability judgments, rounded up, plus separately identified disagreement referrals;
- initial combined human effort: 90 active minutes including first pass, re-review and adjudication, split into resumable 10-minute sessions;
- confirmation: initial maximum 200 weighted probability draw slots, initially 100 per language, with the same random re-review fraction; freeze its final effort cap, supported claims and reliability rule from development before exports.

At current source coverage, the drawing frames contain 18 readable development documents and 49 readable confirmatory documents. The 100/200 draw ceilings are not mandatory distinct human-label counts, and the new design does not assign four/five manual tasks to every book. This does not reclassify the three extraction failures or guarantee that those slots can validate all gates. Sample-size minima, margins, and certification effort are determined by evidence/power, not by advertising a convenient number of labels.

The final implementation intentionally amends the preliminary five/four-per-document probability quota: use language-stratified sampling with replacement, drawing occurrences according to their existing work/document macro weight. Keep the same total effort ceilings and all-document automated coverage. A mandatory independent human quota in every document and a separate confidence interval for each tiny quota were too inefficient. Record this amendment and its policy version; do not silently mix the designs.

Start with 50 probability draw slots per language in development (at most 100 total), and initially 100 per language in confirmation (at most 200 total). Final confirmation allocation may change through development-only residual/cost measurements before freeze. Draw with replacement from the fixed eligible frame using a recorded random seed; select every draw before labels are requested. For language stratum h with weight mass V_h, and occurrence i with normalized target weight w_i:

```text
q_i = w_i / V_h                              within stratum h
unique-item inclusion probability = 1-(1-q_i)^n_h
joint inclusion probability(i,j) = 1-(1-q_i)^n_h-(1-q_j)^n_h+(1-q_i-q_j)^n_h
```

Store both every draw slot and the deduplicated review items with multiplicities. One immutable human label for an exact occurrence/context identity serves all repeated slots and run configurations. Draws are independent random choices conditional on the fixed corpus; they are not independent works or extra independent human annotations. Never use scalar draw multiplicity to satisfy split-event support or double-review requirements. All eligible items have positive selection probability, including machine-agreement and disagreement cases. Some documents may receive no human slot in a small draw; they remain in machine processing and the target weights.

Handle empty strata, one-item frames, repeated IDs and zero eligible documents explicitly. Empty strata contribute no target mass and no invented draw. No hand-picked replacements for slow/difficult/unknown items. The 50 development diagnostic items can ensure visibility of rare/unrepresented documents or failure conditions, but they remain outside the primary weighted inference. The earlier per-document quotas are retained only as a separately named diagnostic option; they do not feed the final language-pool estimator.

The review interface displays a highlighted occurrence, sentence/context and only the coarse label controls. Support keyboard actions, save-and-next, pause/resume, a visible remaining count and one `cannot judge` action with reason. Do not require editing JSON or manually logging eight timing sessions. First-pass model labels, predictions, provider identities, confidences and split decisions are absent from the payload, not merely hidden by CSS. Second-pass payloads omit first-pass answers. Freeze the re-review selection algorithm, seed and rounding rule before outputs; after the first-pass roster is sealed, draw the realized random subset of actual human submissions (including cannot-judge responses), record it in a derived artifact, and bind that artifact in the later label/output seal. Do not mutate the pre-output audit-design manifest to insert a subset that could not exist yet. An enlarged-context view remains tied to the original item and records its source identity.

Store submissions append-only. Later corrections create new records with provenance; sealing selects a reproducible latest valid revision while retaining the history. One reviewer cannot be counted as two independent people. If an independent reviewer is unavailable, label reliability remains unverified and release claims that require it stay inconclusive. A model cannot fill the missing reviewer role.

The task timer pauses on explicit pause, background/hidden state and inactive sessions under the chosen documented timing rule. Its definition, labels and total consumed seconds are hashed. At the cap stop new human tasks, retain all selected slots, and continue automatic diagnostics. No extra request is silently created to finish a statistical gate.

Gold-free output coverage, explicit abstention, missing/duplicate output and actual split counts are measured automatically. Scalar outcomes that are logically determined by a frozen tested output rule may fill an audit slot with `deterministicOutcome` provenance, without a fake human lemma/POS pass. Any such optimization is endpoint-specific; it cannot certify partition membership or source/label validity. Everything else needs the independent reference response or conservative unknown bounds.

## 8. Estimands, correction and confidence methods

### Fixed-frame scope

The first inferential target is the frozen eligible source frame, with document means averaged within each eligible work and works weighted equally. Preserve the original complete-gold metrics separately. Full-gold evaluation conditions on approved labels; a sparse audit cannot silently reuse that denominator or redefine its old endpoint IDs.

Define new audit-specific additive scalar endpoints for correct resolved identity yield and incorrect resolved identity burden on the fixed frame, plus paired differences. Keep source/extraction success over all scheduled documents. For language or other subgroup estimates, renormalize weights within its explicitly listed eligible frame and report frame support. No source sampling weights are invented to extrapolate from selected windows to whole books or libraries.

For an eligible work g with D_g eligible documents and W eligible works, set a_d=1/(W*D_g), and within-document occurrence weight w_i=a_d/N_d. Report omitted/undefined frame mass and every document's disposition; do not give unavailable source text perfect scores. In complete-gold mode preserve the existing approved-occurrence definition and macro behavior. Audit-derived ratios such as conditional accuracy or a human-valid-only denominator are diagnostic until a separate valid ratio procedure is tested and registered.

For correctness yield, y_ij is binary: one when a resolved candidate identity is supportable and matches the independent lemma/POS judgment, zero for an established mismatch or a frozen logically known non-resolution. A definitive invalid-source/token judgment contributes zero to supportable correctness and is separately reported as source invalidity; genuine uncertainty remains unknown. Let s_ij indicate an asserted identity: an exact-range unique resolved key OR conflicting resolved assignments under the existing join helper. Unsafe resolved burden is y_W=s_ij-y_C. A conflict has s=1 and y_C=0; non-resolution has s=0 and y_C=0. The full-frame asserted-identity rate is known automatically and is distinct from legacy useful coverage, which excludes conflicts. Derive burden and its interval by subtracting corrected correctness yield from this known rate, rather than requesting or testing a second independent human outcome. These are fixed-frame supportability endpoints with their own IDs, not the old accuracy conditional on approved gold. The corresponding correctness proxy m_ij is the same binary predicate evaluated against an exact unique mapped machine reference; absent/multiple/boundary-mismatched references use the declared proxy value zero. In particular, probabilistic model confidence is not m_ij in this first implementation.

For each scalar endpoint j, let y_ij be this reference outcome, m_ij this frozen binary proxy, and lambda_j a frozen weight in {0,1}. Choose lambda on development before confirmation; do not select whichever final interval passes. Set r_ij=y_ij-lambda_j*m_ij. For the final language-pool design, draw I_ht independently from q_i=w_i/V_h within each language h. Use:

```text
estimate_j = sum_i(w_i*lambda_j*m_ij)
           + sum_h(V_h/n_h * sum_{t=1..n_h}(r_{I_ht,j}))
```

Its expectation is the same fixed-frame weighted truth because each draw's mean residual is sum_i(w_i*r_ij)/V_h within its stratum. Lambda zero is the audit-only estimator. The full-frame proxy term is exactly known. Reference unavailability uses proxy zero with unavailable provenance; it does not remove that row or label it incorrect. Correct paired y differences on shared labels, rather than obtaining separate manual campaigns for each configuration. Keep per-draw records and deduplicated response IDs so the estimator uses multiplicity correctly. A corrected point can fall outside its physical 0–1 range on a small audit: retain the raw point and label any bounded display separately. Intersect confidence sets with the known outcome range, which preserves their coverage; do not silently clip the raw point and continue claiming it is unbiased.

Record the modeled outcome independently of reviewer state. A rejected source item, uncertain POS, incomplete review, or unresolved adjudication gives an unknown outcome or explicitly registered eligibility outcome; it does not silently become model abstention or disappear from N_d. With unknown selected outcomes, report a set of possible estimates rather than calling an available-case point estimate unbiased. Preserve all planned IDs and bound every missing contribution conservatively.

### First confidence implementation: exact bounds for weighted draws

The corpus and outcome function remain fixed; randomness comes from independent weighted draws within language strata. Correlation among textual occurrences does not make those random index draws dependent. The confidence target is the finite-frame weighted mean, not variation across an imaginary population of independent books. This is a declared change from the previous per-document without-replacement design, not permission to apply binomial intervals to an unchanged sampling scheme.

With binary outcomes and lambda in {0,1}, residuals have a small categorical range: {-1,0,1} for a single binary endpoint, and a subset of {-2,-1,0,1,2} for paired differences. Within each language, category counts over the planned draw slots have multinomial probabilities; each category count marginally is binomial. Implement exact equal-tail Clopper–Pearson category-probability intervals using stable binomial-tail inversion. Use the complete planned n_h, not just the number of unique reviewed occurrences.

Divide total error probability 0.05 across the predeclared inferential endpoint/language/category family with Bonferroni, recording its membership before output. Keep the primary inferential family small: paired supportable-yield changes for A requested→B requested and B requested→C automatic, with their stated EN/DE guardrails. Derive unsafe-burden changes from the known asserted-identity change minus the same yield change, reflecting its interval; do not pay a second confidence penalty or collect extra labels for that algebraic complement. Other scalar summaries are descriptive unless separately included before freeze. A→C mean change may be bounded by the sum of its two registered paired components; label that derived interval and do not advertise a new unadjusted test. B requested→C requested exact semantic parity uses the existing direct comparison.

Combine category intervals under probabilities summing to one, and find minimum/maximum mean residual by ordered allocation over these small bounded categories. Add the exact proxy mean and positive language masses V_h. This gives conservative simultaneous fixed-frame intervals without paying a separate confidence penalty for every tiny book audit. Provide marginal intervals only when clearly labeled; certification uses the registered simultaneous family. No optimizer or general-purpose statistics framework is required.

For unknown draw outcomes, count all compatible category completions and take the envelope of the exact bounds. Repeated slots for one unknown item refer to the same latent label; a conservative envelope may allow more completions but must not narrow by assuming independent unknown responses. Do not drop skipped, interrupted, unreliable or unresolved labels. When no outcomes are available, return the full compatible range and inconclusive evidence. Zero observed residual errors produce a nonzero upper uncertainty bound. A separate complete-frame census returns the exact value; a with-replacement draw that happened to touch every item may use census recovery only when every item is known and the full weight sum is recomputed explicitly.

A nondegenerate set of unbiased point estimates does not prove confidence coverage. Before any human request, run budget/precision preflight on safe synthetic populations, including a perfect-reference/no-error case at the proposed quotas and simultaneous family size. If even that case cannot support a desired claim, state the limitation in the review package or improve the tested interval design before requesting extra labels. The first small audit may be justified to assess reference/reviewer quality, but not promised as release certification. Never enlarge the human budget or margins merely to make an interval pass.

Compare audit-only and corrected methods in development. Fractional/adaptive PPI++ weights and tighter empirical-Bernstein/likelihood methods remain an upgrade slice, with design-specific coverage tests before replacing the exact first route. The first corrected route can be conservative; measured precision savings are an adoption criterion, not a paper-based assumption. Do not choose the most favorable method after seeing holdout results.

Existing work/author-group variation is a different uncertainty source. Retain dependency-group summaries and sensitivity, but do not pretend an old work bootstrap accounts for audit sampling uncertainty. Broader-than-fixed-frame claims require a separately validated nested design. No universal user-library error rate is asserted.

### Non-additive and safety boundaries

| Outcome | Human/reference requirement | First-route status |
|---|---|---|
| Output coverage, detection against frozen document-language truth, absence/abstention, duplicates, actual split count | Existing deterministic identities and trusted language metadata | Automated measurement |
| Fixed-frame correct/incorrect identity yield and paired differences | Probability audit and bounded correction | Audited finite-frame estimate |
| Document-level B³, gold pair errors/cluster contamination and adaptive gold-relative assessment | Complete reference membership of the actual scoring scope, or a separately proven estimator | Existing complete-gold route; otherwise inconclusive |
| Complete annotated window processed independently | Complete window reference | Window diagnostic with its own scope; never substituted for document-level gate |
| Actual automatic-split precision | Full membership of audited actual events plus independent reference, fixed equal-probability event sample/census | Formal support/precision gate remains unchanged |
| Routing, degradation, cross-format and performance invariants | Existing scenario producers, opportunity minima and measurements | Retain exact/count/budget gates |

Preserve split precision >=98%, two-sided Wilson 95% lower >=95%, and zero splits when required NLP is unavailable. Preserve at least 250 evaluable actual events per claimed candidate/mode, per-language/group minima, conservative unassessable-event accounting and clustered sensitivity. Never feed weighted disagreement enrichment into the unweighted Wilson calculation. Reuse shared occurrence labels across matching events; counts remain separate per run.

For a paired correctness contrast, identical validated unique lexical keys give an exactly zero difference regardless of whether that shared identity is linguistically correct; two non-resolutions likewise give zero. Conflicts have a deterministically incorrect identity outcome under the frozen rule. Use these facts to fill scalar draw slots automatically and to derive a whole-frame worst-case bound from the remaining changed/unknown mass. Keep such provenance distinct from human gold and test the algebra independently. Do not infer high absolute accuracy from equality or use it for split/assessment membership. Optional absolute accuracy requires its own representative audit target; it is not estimated from only changed rows.

The default effort cap does not promise formal split or document-partition certification. Select claimed endpoints and any costly event/complete-scope audits before confirmation. If they are omitted for effort reasons, the full ADR promotion stays inconclusive; an inexpensive diagnostic report is still useful engineering evidence.

## 9. Two freezes, machine reports and release integration

Pre-output freeze: seal the candidate ancestry/configurations, every scheduled document disposition/frame, reference models and generation policy, audit seeds/quotas/review order, endpoint definitions/weights/interval family, response and reliability rules, all planned event/scope claims, label/time budgets, runtime/resources and retries. Actual reference/checkpoint output hashes cannot exist before generation; freeze their producers and input identities, then bind generated outputs to that certificate.

Execute all planned modes once. A source with no extractable text gets a typed execution record for every scheduled mode/panel and remains in document-level coverage. It has no invented lexical rows. Model-undetermined, valid empty output, model failure, missing export and infrastructure failure remain distinct. Integrity failure invalidates evidence; extraction/model outcomes cannot be retried merely to obtain favorable scores. Existing finite infrastructure-only retries remain predeclared.

An isolated pipeline can construct an actual-event audit frame using frozen acquisition rules. Frame construction does not reveal correctness to implementation authors or reviewers. Freeze all planned event/scope selections before reference answers are viewed. First-pass labels and reference predictions are not mixed in annotation payloads. Do not add a split audit after a favorable small-audit result.

Label/output seal: bind all generated reference/checkpoint/scheduled-run artifacts, probability and planned event/scope responses, independent re-review/adjudication, unresolved states, active-time records and first-certificate identity. Only after this seal may correctness reports be unblinded. If the isolation cannot be enforced, revert to preselected complete gold before output under the legacy route. No post-unblinding candidate, label-budget or threshold tuning is the same confirmation.

Retain every non-annotation prerequisite: frozen endpoint margins/positive benefit values, comparable coverage, all product guardrails, split support, dependency metadata, transitive scenario registry/producers/checks/hashes and opportunities, resource/extraction/runtime snapshots, performance repetitions/order/cold-warm policy/budgets, named release owner/reviewer, archive access/retention and explicit no-consumption reservation boundaries. The route-specific certificate binds them and the analyzer/aggregator/exporter hashes.

The aggregator must match endpoint ID, population/denominator, panel/mode contrast, uncertainty method, route, required status and both certificate hashes. Audit-specific scalar evidence does not satisfy an old document-partition endpoint by reusing its name. Missing mandatory evidence or insufficient support returns inconclusive/notMeasured; malformed evidence is invalid; observed hard violations fail. Overall release pass still requires every original required gate to pass. Do not delete a gate to make the inexpensive route appear complete.

Machine-only reports use explicit provisional status and cannot be submitted as certification. Development execution may guide implementation and reference selection; confirmatory comparisons stay sealed under the two-freeze route. Legacy full-gold reports and reserved study programs remain valid through their existing boundaries.

## 10. Dependency-ordered implementation slices

| Slice | Concrete changes | Required exit evidence |
|---|---|---|
| A. Contract and baseline | Record clean source/harness identity; add route/phase, frame, reference, audit and outcome schemas; version draft configs; preserve old fixtures | Round-trip validation, unknown-version rejection, no machine-as-human provenance, current full-gold regression tests pass |
| B. Frame and local reference | Fresh source build; all-70 dispositions; local EN/DE reference; UTF-16 mapping and proxy output/cache | EN/DE PDF/EPUB fixtures, multiword/emoji/combining-character/boundary tests, stale model/context/language cache rejection, all failures retained |
| C. Audit selection and interface | Weighted draws/probabilities/multiplicities, separate diagnostics, blind UI, immutable labels, timers/resume/re-review | Exact selection enumerations, no hidden model fields in served payloads, no duplicated review-item IDs while draw multiplicities remain explicit, cap/pause/resume tests, manual smoke on synthetic items |
| D. Scalar estimation and bounds | Shared C/W/U/M/key helpers; additive endpoint mapping; paired correction; exact binomial-tail inversion and category-probability envelopes | Exact tiny weighted-population/draw-sequence checks unbiasedness/coverage, independent arithmetic, multiplicity/census/no-label/zero-error/unknown-label and family tests; budget/precision preflight before human requests |
| E. Execution and seals | Route-aware exporter authorization, pre-output and label seals, all scheduled dispositions, output custody | Tampered producer/input/output/reviewer/config hashes fail; labels cannot unlock an unrelated frame; unsealed quality output blocked; legacy freeze unchanged |
| F. Gate and evidence integration | New scalar evidence contracts, remaining full-gold gates, scenario/performance producers and release aggregator | Complete synthetic pass/fail/inconclusive/invalid runs; weak scopes/proxies cannot satisfy stronger gate; missing/outdated required evidence cannot pass |
| G. Development delivery | All-20 automation including failure records; bounded real audit; optional disjoint UD evidence; compare audit-only versus corrected efficiency | Residual error, label reliability, elapsed human/model time, alignment/reference coverage, interval width and feasibility report; no invented human labels or margins |
| H. Optional efficiency upgrade | Only if G identifies a concrete precision/cost gap: StratPPI allocation, fractional PPI++ weights or active acquisition | Independent design-specific inference tests and measured improvement over the simpler route; freeze selection before confirmation |
| I. Confirmation and handoff | Final candidates/thresholds, route and claims frozen; all-50 schedule; all planned labels sealed; evidence aggregation and independent decision review | Immutable report/decision with every required gate, limitations, privacy/archive provenance and pass/fail/inconclusive disposition |

Implement A through F with synthetic data before requesting real labels. Produce G's automated portion before asking the user to review a single occurrence. The requested human work is then a concrete, small review package. Complete G and decide feasibility before H/I. Do not install a second reference or a large statistical framework without a measured gap.

## 11. Verification and efficiency discipline

Use current focused test scripts while iterating, then add audit tests to normal CI. CI uses safe small reference outputs and synthetic frames; optional real Stanza smoke tests run locally with pinned resources. Do not make every CI run download language models. Keep model setup separate from inference and report its cost separately.

Statistical verification must include exhaustive enumeration of small finite populations and weighted draw sequences, correct document→work weights, paired contrasts, wrong and useless proxies, category count sums, Bonferroni family membership, exact tails at boundaries, missingness dependent on apparent difficulty, and census recovery. Independently verify the scalar point and finite bounds, rather than only testing producer-generated expectations. Simulation at larger sizes supplements, not replaces, exact checks; record its seed, planned size and binomial uncertainty and do not rerun until green.

Reference/identity tests cover Unicode UTF-16 versus Python positions, MWT/contractions, repeated surfaces, cross-lemma contamination, wrong-language reference, empty model output, conflicting assignments, partial source failures and changed mapping/configuration. UI smoke checks require a logged-in session when using native/browser automation; record the environment. Source generation/reference inference runs away from the App's main actor because it is standalone tooling.

After implementation run `./scripts/check.sh --no-build` under Swift 6 with warnings as errors. Run `./scripts/build_app.sh` only when app assembly, resources/linkage or UI behavior actually changes; this validation-only tooling should not introduce such changes. Run existing performance checks if the production runtime surface changes. Validate GUI behavior of the review tool and its own integrity/cap tests; do not equate its timing with reader performance.

Compile each historical exporter once per immutable harness/runtime/checkpoint, cache reference inference once per distinct context/model identity, reuse gold occurrences across run comparisons, and keep sampling/statistics cheap relative to NLP inference. Start with one model process per language and bounded concurrency; measure before increasing workers. Report annotation time per completed judgment, second-review overhead, skipped/unknown rate, model processing/setup time, memory and residual interval width. Saving labels or narrowing intervals is an empirical finding, not an assumed benefit of a paper.

## 12. Deliverables, remaining decisions and paper traceability

The first delivery includes versioned contract code, one reference adapter, one audit builder/interface, one focused scalar analyzer, route-aware certificates/aggregation, safe regression fixtures, all-20 automated comparison and a bounded human audit package. The default language reference and fixed design are chosen; exact compatible package/model hashes are selected and frozen at setup. Human reliability rules, acceptable product margins, formal claim set and confirmatory effort cap are finalized through measured development and named decision ownership before execution.

Deferred by default: Stanza retraining, external LLM labeling, ensembles/Snorkel, dependency parsing/NER, sense distinctions, OCR implementation, fractional weight tuning, probability-corrected active acquisition, outcome-based sequential stopping, and a new superpopulation estimator. The three failed PDFs need diagnosis, but they do not block progress on the readable sources. Any repair changing extracted text changes frame/hash/version and is handled before candidate freeze.

This plan is complete as an implementation specification with explicit freeze procedures; it is not a completed experiment. Retain all failed or inconclusive evidence. Fixes informed by unblinded confirmation require the appropriate fresh evidence and new candidate/protocol identity.

Primary references:

- [Prediction-Powered Inference, Appendix B and E](https://arxiv.org/html/2301.09633): finite population and prediction-error correction; adopted for additive endpoints with the explicit local audit design.
- [Stratified Prediction-Powered Inference](https://arxiv.org/html/2406.04291v2): heterogeneous reference quality and label allocation; motivates strata, with later asymptotic methods deferred until tested here.
- [PPI++](https://arxiv.org/html/2311.01453v2): prediction weighting and its efficiency; motivates the frozen audit-only fallback and a later development-only tuning slice.
- [Active Testing](https://proceedings.mlr.press/v139/kossen21a.html): informed acquisition requires bias correction; keeps diagnostics separate and defers active inference.
- [Stanza POS](https://stanfordnlp.github.io/stanza/pos.html), [lemma](https://stanfordnlp.github.io/stanza/lemma.html), [tokenization](https://stanfordnlp.github.io/stanza/tokenize.html) and [data objects](https://stanfordnlp.github.io/stanza/data_objects.html): processors, token/word distinction and reference implementation contract.
- [Clopper–Pearson binomial limits](https://doi.org/10.1093/biomet/26.4.404): exact fixed-size binomial category-probability bounds for the chosen weighted random draws.
- [Sampling without replacement](https://proceedings.neurips.cc/paper_files/paper/2020/file/e96c7de8f6390b1e6c71556e4e0a4959-Paper.pdf): finite-population reasoning and uncertainty; sequential stopping is deferred. The chosen weighted with-replacement audit uses exact binomial category bounds, not the paper’s without-replacement theorem.
