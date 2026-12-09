# Representative-book low-human validation implementation plan

Date: 2026-10-08; corrected after a renewed skeptical review. This is the implementation specification for the updated experiment protocol. It incorporates the accepted low-human direction, the current harness at `33c67e4`, and the researched methods. It does not claim that the new route is implemented, statistically frozen, or ready to consume holdout predictions.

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

Preserve coarse identity `language + lemma + POS`, exact physical-range joins, fixed C/W/U/M accounting in complete-gold evaluation, actual split-event identity, equal-work macro summaries, dependency-group sensitivity, all routing/degradation/parity/performance/assessment gates, private evidence, and historical v17/v18 plus current v19 reservation isolation. Reconcile the reservation inventory before certificates; no reservation or draft artifact is authorization to consume its evidence. No automatic production promotion follows a statistical report.

## 3. What to implement from the papers

| Method | First implementation | Later work and boundary |
|---|---|---|
| Prediction-Powered Inference | Fixed machine proxy plus probability-audit residual correction for bounded additive outcomes | Use finite-frame uncertainty; do not import i.i.d. Gaussian error bars for tiny clustered audits |
| Stratified PPI | Language-stratified weighted draws preserving document/work macro weights; keep language/genre/format reporting | Development-based budget allocation may follow measured residual variance; sparse strata remain inconclusive |
| PPI++ | Support frozen reference weights of zero or one per scalar endpoint; zero is the audit-only fallback | Fractional/adaptive weights are deferred until independently validated with development-only tuning |
| Active Testing | Separate up-to-50 development diagnostic items; inferential audit uses the explicit language-specific equal-work draws below | Probability-corrected active acquisition is deferred; disagreement-only samples are never scored as representative |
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
| Audit-design manifest | Role/panel/language allocation and total budget, population per document, sampling seed/procedure, every draw and review order, probabilities/multiplicities, pooled and per-language target weights, diagnostic/calibration IDs, predeclared re-review algorithm/seed/rounding, active-person-time reserve policy, and uncertainty/endpoint policy |
| Human-label log and seal | Reviewer identity, stable item ID, label or unassessable reason, immutable first/second submissions and adjudication, active-time events, original-pass digests, realized second-review roster/hash; no generated labels disguised as a human pass |
| Scheduled-run record | All 50 documents × four configurations for each planned panel; valid output, undetermined, model failure, extraction failure or infrastructure failure with source/hash identities and retry provenance |
| Pre-output certificate | Explicit purpose/role and executed-action prerequisites; candidate/frame/reference-generation/audit-design/rule/runtime/resource/harness identities, claims and unmeasured required gates, fixed budgets and retries; full release-purpose certificates additionally require every original release prerequisite |
| Label-and-output seal | First-certificate hash; actual scheduled outputs and reference hashes; all planned human/event/scope labels, reliability disposition and archive bindings |
| Audit evidence | Estimand and evidence route; machine-only, audit-only and corrected results; scalar uncertainty; exact model coverage; human nonresponse/reliability; all endpoint statuses and both freeze hashes |

For the audit route, a bundle binds to `frameSHA256` and its source/text/policy tuple before human review. An annotation hash is a different later artifact, not a placeholder reused as a frame hash. Keep the existing annotation hash for legacy full-gold bundles. Give new exported records a version that explicitly describes the route; no empty gold manifest or fake approved annotation enables execution.

A sample frame is immutable under both routes. One occurrence is keyed by document/source/sample identity, unit and UTF-16 range. Audit IDs do not change when a reviewer edits a draft or when a new checkpoint assigns a different lexical key. Reuse exact same occurrence labels across configurations and panels only when scoring/context identity matches; store links rather than duplicate independent evidence.

Existing normalization helpers are candidates for reuse, not an unchecked authority. Agreement, adjudication, reference mapping and scoring must use one versioned Core-compatible canonical lexical identity. The current annotation `_same_label` uses `casefold`, while the checkpoint scorer lowercases: `Straße` and `Strasse` currently count as agreement but produce different lexical keys. Fix this demonstrated inconsistency during implementation with a deterministic regression, preserve artifact history, and version affected label/analysis contracts. Do not retroactively reinterpret sealed evidence or silently use casefold as Core identity.

Before a quality claim, add an exporter-fidelity fixture for each historical checkpoint/configuration: the exporter and the corresponding production preparation path must receive identical inputs and feature/provider settings, then agree on occurrences, lexical assignments/residual policies, inventory and assessment candidate identities. Record `processingScope` and `languageProbeScope` separately. The primary comparison concerns the frozen sampled-text/index scope; it is not automatically full-Document behavior. If C automatic uses sampled windows rather than production-selected document-language probe inputs, label it a sample-probe diagnostic. Document-routing certification uses the actual production probe path/input policy as companion evidence, without feeding gold language to automatic mode.

Document-language truth has separate provenance: declared metadata, independently validated edition/source metadata, or human review. Only accepted trusted/validated truth supports accuracy certification; declared-only language yields clearly labeled diagnostics, with unverified/missing truth retained in coverage counts. Any necessary manual language check uses the existing diagnostic/time budget. Forced-language Stanza is not an independent language-truth validator.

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

The external reference is imperfect. Use disagreements to find failures, while the probability audit also checks agreement cases. Check Stanza training overlap when using public gold; prefer suitable disjoint evaluation data. Do not tune the reference or its mapping to maximize agreement on the final holdout. Use the same frozen scoring text/evidence scope for all candidate configurations, plus explicitly identified production-equivalent language probe inputs where document-routing claims are made; extra human context must be identified in the annotation guidelines.

Cache reference outputs by sampled text, language, reference/model/resource hashes, pipeline/context, mapping and normalization policy. Cache raw reference analysis separately from checkpoint-dependent proxy outcomes. Fail closed on stale or cross-language cache identity. Candidate C automatic never consumes the reference language or labels.

## 7. Human workflow and bounded sampling

Preserve the accepted effort ceilings across the entire campaign, not per panel or run:

- development: at most 100 weighted probability draw slots, initially 50 EN and 50 DE, plus at most 50 diagnostic/calibration occurrence judgments total;
- independent second review: randomly selected 20% of actual human probability judgments, rounded up, plus separately recorded adjudication/referrals;
- combined development effort: 90 active person-minutes across all reviewers, including calibration, first pass, re-review and adjudication; resumable 10-minute sessions;
- confirmation: initially at most 200 weighted probability slots, initially 100 per language; fix its final person-time cap, reserve rule, reliability/claim scope on development before execution.

The first delivery gives all probability slots to the **ordinary-occurrence panel**. The repeated-surface panel receives machine diagnostics and any separately planned complete-gold evidence; it gets no automatic second 100-slot campaign. Challenge and calibration reviews share the 50 diagnostic ceiling and have no primary inferential weight. If a later design allocates probability slots to another panel, its panel-by-language quotas sum to the same campaign ceiling; populations, weights, proxies and intervals stay separate. Reusing a label does not reuse selection probabilities or certify another panel.

At current extraction coverage, the frames contain 18 readable development and 49 readable confirmatory documents. Preserve the other documents' extraction failures. Machine processing covers every scheduled document; a small human sample need not touch every readable document. Counts are ceilings, not a power or certification claim.

Within each role/panel/language frame, sample occurrences with replacement from the **language-specific equal-work target**. Let W_h be the number of eligible works in language h, D_gh the eligible documents of work g in h, and N_d the occurrences in document d. Choose a work uniformly, then one of its documents in h uniformly, then an occurrence uniformly. Thus:

```text
q_i,h = 1/(W_h * D_gh * N_d)
unique-item inclusion probability = 1-(1-q_i,h)^n_h
joint inclusion(i,j) = 1-(1-q_i,h)^n_h-(1-q_j,h)^n_h+(1-q_i,h-q_j,h)^n_h
```

Freeze all draw slots/order/seed before labels. Store draw multiplicity and deduplicated review items. One immutable label serves repeated slots and run configurations when item/context identity matches. Draws are random choices conditional on fixed outcomes; they are not independent works, independent human passes or additional distinct split events. Empty strata have no target mass or invented draws. No replacement of hard, skipped or uncertain items. Every eligible unknown outcome has positive draw probability, including agreement cases.

Do not renormalize the pooled work weights within a language and call that its equal-work estimate: with one translated work and one EN-only work, that approach gives the EN-only work twice the weight. Pooled and language targets use the same labels but distinct explicitly registered coefficients, defined below. The preliminary five/four-per-document quotas remain a superseded diagnostic option.

The local UI must produce the actual reference fields, blind to machine suggestions: an editable **lemma/base-form entry**, **coarse POS selection**, and four distinct actions: approve lemma/POS; definitive invalid lexical/source token with reason; cannot judge with reason; pause/unsubmitted. Approve requires nonempty lemma and an allowed non-unknown POS. Definitive-invalid gives fixed-frame supportable correctness zero and reports source invalidity separately; cannot-judge and unsubmitted leave outcomes unknown. Hash/range mismatch blocks the item as integrity failure and cannot be hidden under invalid-token rejection. Do not reduce this to a POS-only checkbox or a model-correctness vote.

Display highlighted token and sentence/context, keyboard actions, save/resume and remaining count. No JSON editing or separate timing sheet is needed. First-pass payloads contain no model/ref labels, checkpoint identities, confidence or split suggestions. Second-pass payloads contain neither first-pass answers nor model fields. Enlarged context is recorded and still points to the same scoring item.

Each reviewer declares the languages and ontology they can judge. Use a small known-reference calibration/tutorial drawn from the existing 50 diagnostic slots/time budget before book labeling; record proficiency, calibration results and limitations. Unqualified labeling remains exploratory. First/second reviewers must be genuinely distinct; a model or a second session by one person is not an independent reviewer.

Freeze the re-review selection algorithm, seed and rounding rule in advance. After first-pass roster sealing, derive the realized uniform random subset from actual human submissions, including cannot-judge responses; bind its IDs/hash in the final seal. Preserve original submissions and reasoned adjudication append-only. Random re-review measures agreement, not truth; no second reviewer means reliability is unverified.

Active time is the sum of reviewer person-seconds, even when sessions overlap. Calibration is charged to the same cap. Freeze a first-pass stop/reserve algorithm based on development calibration timings: forecast the required second-review workload plus adjudication allowance, reserve that remaining time, and stop first-pass/optional diagnostics when continuing would spend the reserve. Prioritize probability labels and their review over optional diagnostics. If actual costs exceed the forecast, stop at the unchanged total cap, keep uncompleted slots/reviews unknown and mark affected claims inconclusive. Do not silently extend time or drop their planned n_h. Fix this algorithm before confirmation; it may use elapsed time/counts, never interim correctness to optimize an outcome.

The timer pauses on explicit pause, inactive/hidden sessions under its documented policy. At the cap stop new human tasks and continue machine diagnostics. Sampling uncertainty is conditional on accepted fixed reference outcomes; it does not cover confidently wrong reviewer labels. Report qualification, agreement, uncertainty and measurement-error limitations separately. Never interpret exact 95% sampling coverage as 95% protection from annotation mistakes. A stronger annotation-error claim requires a validated procedure and explicit budget; it is not a default promise.

Gold-free output coverage, explicit abstention, missing/duplicate output and actual split counts are measured automatically. Scalar outcomes that are logically determined by a frozen tested output rule may fill an audit slot with `deterministicOutcome` provenance, without a fake human lemma/POS pass. Any such optimization is endpoint-specific; it cannot certify partition membership or source/label validity. Everything else needs the independent reference response or conservative unknown bounds.

## 8. Estimands, correction and confidence methods

### Fixed-frame scope

The first inferential target is the frozen eligible source frame, with document means averaged within each eligible work and works weighted equally. Preserve the original complete-gold metrics separately. Full-gold evaluation conditions on approved labels; a sparse audit cannot silently reuse that denominator or redefine its old endpoint IDs.

Define new audit-specific additive scalar endpoints for correct resolved identity yield and incorrect resolved identity burden on the fixed frame, plus paired differences. Keep source/extraction success over all scheduled documents. For subgroup estimates, use the explicitly registered subgroup target and weighting policy; language equal-work estimates use q_i,h, not renormalized pooled w_i. Report frame support. No source sampling weights are invented to extrapolate from selected windows to whole books or libraries.

Register each audit target by role, panel, source/sample hashes, eligibility/denominator policy, processing scope, run contrast and weighting policy. These fields are part of the confidence and telescoping contracts, not display labels.

For the pooled target, let W be all eligible works and D_g all eligible documents in work g; w_i=1/(W*D_g*N_d). For the language-specific target, use q_i,h=1/(W_h*D_gh*N_d), which gives each work represented in that language equal weight. The pooled target is not the pooled weights conditioned on a language. With draws from q_i,h, define the known conversion coefficient:

```text
kappa_gh = w_i/q_i,h = W_h*D_gh/(W*D_g)
```

This coefficient is constant within work/language and computed solely from the frozen frame. Store it as an exact reduced rational value. Report all source dispositions and undefined target mass. Complete-gold legacy metrics retain their approved-row denominators; audit-derived conditional-accuracy/valid-only ratios remain diagnostic until separately validated.

For correctness yield, y_i is one when a resolved unique identity is supportable and matches the independent lemma/POS judgment; it is zero for an established mismatch, definitive invalid source, non-resolution or conflict. Genuine uncertainty remains unknown. Let s_i indicate a unique or conflicting asserted identity under the existing join helper. Unsafe burden is y_W=s_i-y_C; its full-frame asserted rate is known and distinct from legacy useful coverage. Derive burden from correctness rather than asking for another human judgment. These are audit-specific supportability endpoints, not renamed legacy approved-gold accuracy.

The correctness proxy m_i applies the same predicate to an exact unique mapped reference; unavailable/multiple/boundary-mismatched reference gets declared proxy zero with its reason, not a fake human-negative label. Use frozen lambda_jh in {0,1}, selected on development per scalar endpoint/language, and r_ij=y_ij-lambda_jh*m_ij. Both pooled and language estimates use the same r values:

```text
pooled estimate_j = sum_i(w_i*lambda_jh*m_ij)
                  + sum_h(1/n_h * sum_t(kappa_g(Iht),h * r_Iht,j))

language estimate_jh = sum_{i in h}(q_i,h*lambda_jh*m_ij)
                     + 1/n_h * sum_t(r_Iht,j)
```

Each expression is unbiased conditional on fixed complete accepted outcomes, proxies, design and coefficients. Its expectation recovers its specifically registered target. Draw multiplicity is retained; unique-item inclusion probabilities are not inverse weights in these draw averages. Lambda zero is the reference-free audit estimate, not permission to select a favorable final method.

Use shared human labels for paired contrasts. Record raw corrected points even when they overshoot. Legal parameter ranges are [0,1] for single-system yield/burden and [-1,1] for paired differences. Intersect confidence sets with the appropriate range; do not clip a negative difference to zero or call a clipped raw point unbiased. Test negative-regression examples explicitly.

Record the modeled outcome independently of reviewer state. A rejected source item, uncertain POS, incomplete review, or unresolved adjudication gives an unknown outcome or explicitly registered eligibility outcome; it does not silently become model abstention or disappear from N_d. With unknown selected outcomes, report a set of possible estimates rather than calling an available-case point estimate unbiased. Preserve all planned IDs and bound every missing contribution conservatively.

### First confidence implementation: exact bounds for weighted draws

Accepted reference outcomes are assumed fixed/correct for the sampling theorem; qualification and partial re-review do not prove that assumption. The corpus and outcome function remain fixed; randomness comes from independent weighted draws within language strata. Correlation among textual occurrences does not make those random index draws dependent. The confidence target is the finite-frame weighted mean, not variation across an imaginary population of independent books. This is a declared change from the previous per-document without-replacement design, not permission to apply binomial intervals to an unchanged sampling scheme.

With binary outcomes and lambda in {0,1}, residuals have a small categorical range: {-1,0,1} for a single binary endpoint, and a subset of {-2,-1,0,1,2} for paired differences. Within each language register the joint category (kappa_gh, r_ij), using exact rational coefficient classes and every structurally possible residual value. Counts over planned independent draw slots have multinomial probabilities; each category count marginally is binomial. The number and target mass of each coefficient class are known from the frame. This same joint confidence region produces both pooled and language estimates; do not use the old conditional-language coefficient V_h. Implement exact equal-tail Clopper–Pearson category-probability intervals using stable binomial-tail inversion. Use the complete planned n_h, not just the number of unique reviewed occurrences.

Divide total error probability 0.05 across the predeclared inferential endpoint/language/category family with Bonferroni, recording its membership before output. Keep the primary inferential family small: ordinary-panel supportable-yield changes for A requested→B requested and B requested→C automatic, with their explicitly equal-work EN/DE guardrails. Register joint coefficient/residual cells once; pooled and language projections from that simultaneous region do not require duplicate independent labels or extra target-wise confidence penalties. Derive unsafe-burden changes from the known asserted-identity change minus the same yield change, reflecting its interval; do not pay a second confidence penalty or collect extra labels for that algebraic complement. Other scalar summaries are descriptive unless separately included before freeze. A→C may telescope only when the A→B and B→C components have exactly matching role/panel/frame/eligibility/denominator/processing-scope/weighting and score semantics, and use the same intermediate B run. The first ordinary-panel components meet that declared contract; legacy reconciliation-panel B³ or other differently weighted summaries do not. If any binding differs, compute a separately registered same-target A→C contrast or leave it inconclusive. Label any derived interval and do not advertise a new unadjusted test. B requested→C requested exact semantic parity uses the existing direct comparison.

Combine joint category intervals under probabilities summing to one and the exactly known mass of each coefficient class. Project their residual mean for the language target and their kappa-weighted residual mean for the pooled target, using bounded ordered allocation within each known class. Add each target’s exact proxy term. A category region already simultaneous over endpoint/language/cell supports both projections; never pretend different weighting creates another sample. This gives conservative simultaneous fixed-frame intervals without paying a separate confidence penalty for every tiny book audit. Provide marginal intervals only when clearly labeled; certification uses the registered simultaneous family. No optimizer or general-purpose statistics framework is required.

For unknown draw outcomes, count all compatible category completions and take the envelope of the exact bounds. Repeated slots for one unknown item refer to the same latent label; a conservative envelope may allow more completions but must not narrow by assuming independent unknown responses. Do not drop skipped, interrupted, unreliable or unresolved labels. When no outcomes are available, return the full compatible range and inconclusive evidence. Zero observed residual errors produce a nonzero upper uncertainty bound. A separate complete-frame census returns the exact value; a with-replacement draw that happened to touch every item may use census recovery only when every item is known and the full weight sum is recomputed explicitly.

A nondegenerate set of unbiased point estimates does not prove confidence coverage. Before any human request, run budget/precision preflight on safe synthetic populations, including a perfect-reference/no-error case at the proposed quotas and simultaneous family size. If even that case cannot support a desired claim, state the limitation in the review package or improve the tested interval design before requesting extra labels. The first small audit may be justified to assess reference/reviewer quality, but not promised as release certification. Never enlarge the human budget or margins merely to make an interval pass.

Compare audit-only and corrected methods in development. Fractional/adaptive PPI++ weights and tighter empirical-Bernstein/likelihood methods remain an upgrade slice, with design-specific coverage tests before replacing the exact first route. The first corrected route can be conservative; measured precision savings are an adoption criterion, not a paper-based assumption. Do not choose the most favorable method after seeing holdout results.

Existing work/author-group variation is a different uncertainty source. Retain dependency-group summaries and sensitivity, but do not pretend an old work bootstrap accounts for audit sampling uncertainty. Broader-than-fixed-frame claims require a separately validated nested design. No universal user-library error rate is asserted. Exact sampling bounds are conditional on accepted reference outcomes and do not include unmodeled annotator mistakes.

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

The first probability-audit implementation does not include a new partial event-certification producer. Actual split counts are automated; split precision/support gates are explicitly notMeasured. Formal event/partition certification uses the separately budgeted legacy complete-gold route. A mixed-route release bridge is deferred: do not attach its differently bound reports to an audit certificate without a validated frame/candidate/resource/certificate compatibility contract.

The default effort cap does not promise formal split or document-partition certification. Select claimed endpoints and any costly event/complete-scope audits before confirmation. If they are omitted for effort reasons, the full ADR promotion stays inconclusive; an inexpensive diagnostic report is still useful engineering evidence.

## 9. Two freezes, machine reports and release integration

Distinguish a development execution record from formal release-evaluation authorization:

- `developmentLimitedAudit` uses only development sources and executed-action prerequisites (source/candidate/producers/runtime, reference/design, statistical preflight, review/time rules and local output custody). It can generate provisional results and a bounded audit without freezing unexecuted full-release opportunity/support parameters. Every original release gate stays listed as mandatory for promotion; unmeasured ones are notMeasured/inconclusive. It cannot authorize holdout access or overall release pass.
- `confirmatoryReleaseEvaluation` preserves all original pre-output release prerequisites, including endpoint values, complete transitive scenario inventory/opportunities, support, resources, performance, owner/reviewer and archive access. A new audit route can execute only after those prerequisites and the tested two-phase mechanism are complete. Missing values are not waived by omitting a costly claim.

A release-feasibility decision precedes holdout use. If the proposed effort/producer set is already known to omit a mandatory full-gold/split/assessment gate or cannot attain support/precision, stop at development rather than opening the 50-document holdout to obtain a predictably incomplete release report. Register feasibility reasons and the additional route/evidence needed. Do not spend the holdout merely because a small scalar audit can run. Real results can still be inconclusive; no design promises promotion.

For confirmation, pre-output freeze seals ancestry/configurations, all document/frame dispositions, reference generation, panel/language draw allocation, definitions/coefficients/confidence cells, reviewer/error/reserve rules, all planned claims, budgets, producers, runtime/resources and retries. Generated output hashes cannot exist yet: freeze producers and input identities, then bind their actual outputs. Store correctness-bearing machine/reference outputs in a custodian-controlled private area; review payloads and routine operator logs omit quality labels and scores. Record custody/access roles and the quality-unlock condition.

All planned modes execute once. A failed source has a typed record for every schedule cell and no invented lexical rows. Valid empty output, undetermined/model failure, missing/malformed export and infrastructure failure are distinct. Genuine integrity failure invalidates evidence; hard/model/extraction outcomes cannot be retried for favorable scores. Existing finite infrastructure-only retries stay preregistered.

The first new route has no optional event-certification queue that can be added after scalar results. If a later separately implemented event route is pursued, its owner, frame producer, equal-probability selection, full-membership review, selection seal before answers, response producer and evidence consumer must all be defined and tested before its own certificate. Until then only legacy complete-gold certification is supported. No draw repeats inflate distinct-event support.

Seal all planned first/second labels, adjudication/unknown states, realized review roster, timer records and generated outputs before quality unblinding. A source/model/reference/normalization correction after unblinding is an amendment with retained history and the appropriate new evidence; it cannot silently repair the same confirmation. If custody cannot be enforced, use legacy complete gold before outputs.

Before the formal certificate, retain endpoint margins/positive benefits, comparable coverage/product guardrails, split support/dependency review, transitive scenario producers/checks/hashes and opportunities, model/extraction/runtime snapshots, performance repetitions/order/cold-warm policy/budgets, named release owner/reviewer and archive access/retention. Unknown owners or values block confirmation, not early development source processing.

Reconcile the actual reservation inventory from source before either certificate. The working tree currently includes `development-confirmation-reservation-v19.json`, actual reservationID `development-confirmation-v19`, status `reservedNotExecuted`, declaring supersession of v18 as active; it is untracked working work, not an approved execution instruction. Bind its path/content hash/status alongside historical v17/v18 and any subsequently active reservation. Preserve all no-consumption boundaries, do not edit or execute reservation artifacts, and reject a stale inventory at certificate validation. The existing execution-prerequisite list must be updated during implementation rather than assumed current.

Record remaining formal decisions with owners and evidence sources:

| Decision | Owner role | Evidence before confirmation |
|---|---|---|
| Acceptable harm/benefit and coverage values | Product/experiment owner plus statistical reviewer | Product consequences and bounded development findings; no margin inflation |
| Panel/language draw design and confidence cells | Statistical owner | Exact target/weight tests, budget/precision preflight |
| Review competence, error limitations and time reserve | Language-review coordinator | Calibration/observed person-time and blind reliability checks within the same cap |
| Split/full-scope support route | Validation owner | Existing legacy producer, actual development support and explicit cost/feasibility; otherwise deferred |
| Assessment opportunity definition/minimum | Assessment validation owner | Existing response-policy producer and development executed opportunities |
| Performance opportunities/repetitions/budgets | Performance owner | Existing docs/perf workload/budget evidence and controlled development captures |
| Current routing/degradation/parity inventory | Validation owner | Existing registered executable 30/8/18 opportunity definitions, provenance and tests; reuse, do not replace with a new infrastructure |
| Reservation inventory and custody/archive access | Experiment owner | Current source hashes/statuses and an explicit no-consumption/access audit |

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
| G. Bounded human development evidence | Reuse earlier all-20 automated report and failure records; bounded real audit; optional disjoint UD evidence; compare audit-only versus corrected efficiency | Residual error, label reliability, elapsed human/model time, alignment/reference coverage, interval width and feasibility report; no invented human labels or margins |
| H. Optional efficiency upgrade | Only if G identifies a concrete precision/cost gap: StratPPI allocation, fractional PPI++ weights or active acquisition | Independent design-specific inference tests and measured improvement over the simpler route; freeze selection before confirmation |
| I. Confirmation and handoff | Final candidates/thresholds, route and claims frozen; all-50 schedule; all planned labels sealed; evidence aggregation and independent decision review | Immutable report/decision with every required gate, limitations, privacy/archive provenance and pass/fail/inconclusive disposition |

Deliver an early **automated development milestone after A and B**: use the existing development exporter, all-20 dispositions, reference alignment, changed-key/abstention mass, actual event counts, model/resource costs and a clearly provisional report. It requires no human gold, new freeze route, complete review UI or release aggregation; it cannot be submitted as release evidence. This feasibility feedback precedes building expensive certification integrations.

Before human requests, complete C’s blind UI/identity/timer integrity, D’s target/interval/precision checks and a development label seal/report path with traceable inputs. Formal confirmation mechanisms E/F may follow the early development evidence, but they must pass synthetic route/tamper/gate tests before any holdout execution. No expensive integration is needed merely to discover that a reference or target is unusable.

Produce a concrete bounded review package using the early automated results before requesting a single occurrence. The requested human work is then a concrete, small review package. Complete G and decide feasibility before H/I. Do not install a second reference or a large statistical framework without a measured gap.

## 11. Verification and efficiency discipline

Use current focused test scripts while iterating, then add audit tests to normal CI. CI uses safe small reference outputs and synthetic frames; optional real Stanza smoke tests run locally with pinned resources. Do not make every CI run download language models. Keep model setup separate from inference and report its cost separately.

Statistical verification must include exhaustive enumeration of small finite populations and weighted draw sequences, distinct pooled and per-language document→work weights (translation/singleton counterexample), panel isolation, same-target telescoping, paired contrasts, wrong and useless proxies, category count sums, Bonferroni family membership, exact tails at boundaries, missingness dependent on apparent difficulty, and census recovery. Independently verify the scalar point and finite bounds, rather than only testing producer-generated expectations. Simulation at larger sizes supplements, not replaces, exact checks; record its seed, planned size and binomial uncertainty and do not rerun until green.

Reference/identity tests cover Unicode UTF-16 versus Python positions, MWT/contractions, repeated surfaces, cross-lemma contamination, wrong-language reference, empty model output, conflicting assignments, partial source failures and changed mapping/configuration. UI smoke checks require a logged-in session when using native/browser automation; record the environment. Source generation/reference inference runs away from the App's main actor because it is standalone tooling.

After implementation run `./scripts/check.sh --no-build` under Swift 6 with warnings as errors. Run `./scripts/build_app.sh` only when app assembly, resources/linkage or UI behavior actually changes; this validation-only tooling should not introduce such changes. Run existing performance checks if the production runtime surface changes. Validate GUI behavior of the review tool and its own integrity/cap tests; do not equate its timing with reader performance.

Compile each historical exporter once per immutable harness/runtime/checkpoint, cache reference inference once per distinct context/model identity, reuse gold occurrences across run comparisons, and keep sampling/statistics cheap relative to NLP inference. Start with one model process per language and bounded concurrency; measure before increasing workers. Report annotation time per completed judgment, second-review overhead, skipped/unknown rate, model processing/setup time, memory and residual interval width. Saving labels or narrowing intervals is an empirical finding, not an assumed benefit of a paper.

## 12. Deliverables, remaining decisions and paper traceability

The first delivery is the early all-20 automated comparison plus the bounded ordinary-panel development audit, one reference adapter, one review interface/scalar analyzer, safe regression fixtures and a development-only label seal/report path. Formal route-aware confirmation certificates/aggregation are a later required milestone, not a prerequisite for useful development findings. The default language reference and fixed design are chosen; exact compatible package/model hashes are selected and frozen at setup. Human reliability rules, acceptable product margins, formal claim set and confirmatory effort cap are finalized through measured development and named decision ownership before execution.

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
