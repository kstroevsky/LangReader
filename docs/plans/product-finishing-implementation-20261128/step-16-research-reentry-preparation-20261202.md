# Step 16 research re-entry gates — preparation, 2 December 2026

This crosswalk elaborates `16-D` in [Step 16](steps/16-next-investment.md). The twelve deferred records were enumerated directly from the [accepted roadmap ledger](../vocabulary-measurement-coherence-authorized/target-ledger.json) (SHA-256 `90851e78d7f588310c45ed1fd3d9b0c9d9cebe8ac0b74c90e0bdf93e4655f6c1`). The [accepted roadmap](../vocabulary-measurement-coherence-authorized/candidate-roadmap.md) (SHA-256 `b218edcb4deff49af2e899553e196d562aa2de0e1a004e49b81bee134ba67512`) remains the normative source for exact conditions. This index neither supersedes that source nor changes the deferrals.

## Deferred measurement and lexical records

| Record | Preserved prerequisite and decision boundary |
| --- | --- |
| MWU-001 | High-value phrases, idioms, phrasal verbs and compounds require a separately approved design and validation plan before production. This precedes same-POS senses. |
| SENSE-001 | Book-local incompatible contextual clusters after MWUs, with EN/DE labeled macro-F1 ≥0.85 and the roadmap's oversplitting <2% gate. No global sense-inventory mapping. |
| DOMAIN-003 | Developer-gated normalized cross-entropy detection, fallback to general below a 0.05 best/second margin. Production blending stays disabled. |
| DOMAIN-GATE-001 | Real-response held-out Brier improvement ≥0.005, ECE worsening ≤0.005 and coverage-hit reduction ≤2 percentage points in either EN or DE. |
| DOMAIN-004 | Test residual difficulty conditional on general frequency and frozen lexical features with participant-and-Document holdout. Integrate over P(domain \| Document) only after domain gates. |
| ASSUMP-005 | Keep real calibration, domains, same-POS senses and 2PL inactive until their individual evidence and approval gates pass. CAL-002 retains the reviewed-pack rule of ≥100 independent pseudonymous learners per included item and SE ≤0.35, with material DIF flagged/excluded. 2PL needs participant-held-out log-loss gain ≥0.01 and stable discrimination. |
| PRIOR-004 | Retain 180-day eligibility until an empirical drift parameter is frozen. Diffuse the 121-point posterior before the existing 90%/10% mixture. Participant-and-Document held-out warm coverage must meet the 2 percentage-point non-inferiority gate and question burden must improve ≥25%. |
| DIFF-002 | Sufficient real responses before partial pooling of item difficulty and frozen lexical predictors, fit on training participants/Documents, tune on validation participants/Documents and evaluate on an untouched participant-and-Document holdout. |
| L1DIFF-001 | Proper DIF assessment and sufficient group support precede an explicit versioned L1-conditioned residual. Require held-out predictive loss and coverage gains without subgroup calibration regressions. |
| COVUX-002 | Only after real participant-and-Document validation, assess 95%/98%/99% projected lexical goals with target-specific empirical risk and burden by language, genre and proficiency. No comprehension percentages. |
| COLD-001 | Coherent observation model before evaluating roughly 25–35/40–60/up to 80 question modes against expected decision-loss reduction divided by cost. Retain the current 20/80 cold bounds until a replacement passes real and synthetic gates. |
| RISK-001 | Untouched real validation, frozen calibration split, exchangeability assumptions, monotone loss, desired miss rate and held-out coverage guarantee before empirical risk-control activation. |

Every row also requires its appropriate prospective protocol, representative evidence and separate approval. Step 9's study and holdout gates apply where required. A software capability or fabricated result alone cannot satisfy them. No numeric condition above has been newly selected.

## Adjacent engineering and product deferrals

- **Language/provider expansion and routing:** [ADR-0002](../adr/0002.md) requires language identity independent of provider availability, explicit capability validation, fail-closed routing, language/provider/semantic-version cache and backfill namespaces, and preparation/prior compatibility. Require per-provider quality, latency, degradation and end-to-end persistence/library evidence for each proposed language. The EN/DE gates remain. Missing capability cannot justify fallback to English.
- **Identity normalization and segments:** ADR-0002 sections 98–99 retain document-level language and manual override for the first release. Existing stable normalization requires a separately versioned identity migration, with preservation of persisted user records, SRS and answers; a segment-routing proposal needs representative code-switching evidence and compatible identity/persistence behavior. [ADR-0001](../adr/0001.md) preserves resolved lemma+POS semantics, abstention and the separate lexical-promotion gates.
- **Anki and review history:** the [product finishing plan](../product-finishing-20261126/plan.md) permits separate evaluation of a narrow reviewed export under Step 12. Full sync, global collection migration and a replacement SRS require an independently reviewed history-preserving design with explicit source identity, card/note mapping, schedules, deduplication, conflict/recovery and reversible migration evidence. The actual demand and supported destination must be established first.
- **Other deferred investment:** retain Stanza retraining, external LLM labels/ensembles, dependency parsing/NER, OCR implementation, broad indexing/architecture replacement, new estimators, active acquisition, sequential stopping and a mixed-route release bridge as separate evidence-based decisions. No native second platform or shared UI is authorized by this crosswalk.

## Re-entry decision record for a candidate

Before selecting a deferred investment, record the observed audience/job and constraint, plausible competing explanation, named roadmap IDs and source revisions, cheapest discriminating experiment, expected outcomes under competing hypotheses, actual device/provider or study dependency, privacy/data authority, effort and ongoing support estimates with assumptions, predeclared acceptance/stop rules, reversible output and named decision owner. If evidence is insufficient, continue the current supported scope or choose a bounded investigation. No real results, owner decision, cost or authorization are available from this preparation. The readiness register and the accepted ledger remain unchanged.
