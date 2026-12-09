# Review evidence and revision record

This is a proposed experiment plan, not a frozen analysis or an empirical result. Review date: 2026-10-02.

## Sources and boundaries

- Original user attachment is preserved byte-for-byte in `original-plan.md`.
- The referenced chat “Plan representative-book validation” was read with the Codex chat tool.
- Local HEAD: `ba469ae5b55b820427e18a706158b5745cb3a231`.
- Read canonical CONTEXT and architecture documentation, relevant ADR release gates, manifests, current protocol/rules, historical exporter code, analyzer definitions, and local diff. CodeGraph was used before locating implementation.
- Existing modified files were preserved. Only this new documentation directory was created by this task.
- No holdout model execution, production-code change, release promotion, or reservation consumption occurred.
- No fresh remote GitHub PR/CI check or full corpus-byte rehash was performed. The review does not independently confirm the audit's remote-status claim or rule out untracked/private empirical outputs.

## Confirmed local facts

- A is an ancestor of B; B is an ancestor of C, at the full SHAs in the plan.
- Manifest membership: 70 documents; development 20 documents/18 work families; confirmation 50 documents/26 work families.
- Development: EN PDF 6, EN EPUB 6, DE PDF 4, DE EPUB 4.
- Confirmation: EN PDF 22, EN EPUB 4, DE PDF 15, DE EPUB 9.
- Confirmation comprises 24 two-document work families and two singletons.
- No repeated document IDs or source-hash values in the manifest; no work-family or author-cluster label overlaps across roles. These are metadata checks, not proof of absence of all near-duplicate content or historical exposure.
- Holdout manifest records exactly equal the confirmatory subset.
- All 70 annotation records are unreviewed and all gold-freeze hashes are null.
- No representative-book gold/freeze/report artifacts were found in the committed tree.
- Bootstrap replicate count and both existing non-inferiority margins remain null.
- Uncommitted edits already broaden false-merge measurement, isolate C-only language reporting, document repeated-surface scope, and add three harness checks. Those edits must not be described as committed/CI-verified results.
- Two Christopher Clark works share author identity within the holdout. GDPR translations use different unattributed-author labels. Work-only uncertainty therefore needs a dependence review.

## Fresh checks

- `python3 scripts/analyze_representative_book_checkpoints.py --self-test`: passed for the current working-tree analyzer.
- Independent arithmetic using the analyzer's Wilson function: 73/73 lower bound = 0.9500079920; 245/250 lower bound = 0.9540443569, matching the original numerical examples.
- Synthetic counterexample: two records marked `resolvedSingle`, under one gold anchor but with different predicted keys, produce `predictedSplitCount = 1`. Thus the current inferred statistic is not necessarily the count of actual automatic-split events.
- Source inspection: C's undetermined-language exporter branch uses requested bundle language with empty linguistic capabilities. Automatic-mode evaluation must establish that supplied corpus gold does not become hidden language assistance.
- Full app/check suite was not run: the deliverable changes documentation only. Future harness implementation must pass the repository verification contract.

## Audit-to-plan traceability

| Audit/design issue | Plan treatment |
|---|---|
| Repeated-surface selection cannot estimate arbitrary occurrences | Separate ordinary-occurrence, reconciliation, and challenge panels; explicit eligibility, weights, rejection/extraction funnel |
| Oracle language versus detection | C requested and C automatic modes; A/B detection N/A; document-level routing denominators |
| Narrow false-merge metric | Retain narrow diagnostic, broad collision rate, merge impurity and affected-occurrence guardrails |
| Abstention can inflate conditional scores | C/W/U/M accounting, useful coverage and correct-yield gates, comparable-coverage B³ |
| Split existence does not establish assignment correctness | Actual split event export, decision gold mapping, child assignment and residual metrics |
| Convenient corpus is not all books | Restricted claims, fixed membership, macro/micro distinction, dependency-group inference |
| Harness not fully checked | MacOS CI wiring, historical-object availability, independent examples, negative freeze tests |
| New: inferred split counts differ from operations | Actual `resolvedSplit` event identity and complete gold decision scope |
| New: incomplete double-annotation ordering | Independent double annotation of every confirmatory scoring occurrence before outputs |
| New: release rules not executable | Endpoint registry, explicit superiority/non-inferiority/support rules and evidence aggregator |
| New: author dependence | Connected work/author primary resampling; work-only sensitivity |
| New: missing assessment/performance/integration evidence | Separate required assessment, routing, degradation, cross-format, and performance artifacts |

## Revision verification

Base SHA-256: `5fa590a38704175d49388a95d5d17bebe6a7903b647bb4185bb36f75ae1664d3`.

The original was patched at named sections. Exact unmodified section text was retained. The machine-readable ledgers store whole-section normative payloads plus numerical/version signals; they are structural preservation aids, not a claim of independently proving every semantic requirement.

- 35 structural delta entries, including moved/merged subsection headings.
- 20 sections remain byte-identical.
- 47 active target section-contract entries; deferred/superseded research ideas remain explicit in their section prose, rather than separately atomized ledger entries.
- Mechanical verification: PASS after correcting verification-manifest anchor bookkeeping.
- Semantic checks: all seven audit issues addressed; original coarse identity/no-sense boundary, fixed safety thresholds, risk–coverage sweep, assessment diagnostics, parity/degradation, runtime freeze, private-prose boundary, reservations and consumed-holdout policy retained.
- First independent candidate review found two defects: assessability could hide unknown split outcomes, and the dedicated child-assignment metric had been narrowed to residual assignments. Rebuilt from the original base with explicit repairs; see section 15 and section 16. Independent repair review is recorded in `revision-state.json`.
- Exact candidate hash and mechanical details: `verification.json`.

New numeric/configuration decisions intentionally proposed here include the three panels, requested/automatic mode distinction, per-mode evaluable-event interpretation of the inherited 250 support target, and conservative treatment of unassessable events. New margins, sample budgets, language support minima, and bootstrap count are deliberately deferred to the development-and-freeze procedure; they are not fabricated results.

## Methodological references

The selective-classification risk–coverage interpretation follows [El-Yaniv and Wiener](https://jmlr.org/papers/v11/el-yaniv10a.html). Cluster resampling retains observations together at the dependence unit; see the methods paper [Bootstrapping Clustered Data in R using lmeresampler](https://journal.r-project.org/articles/RJ-2023-015/). These references support general methodology, not validity of this particular unexecuted experiment or universal corpus representativeness.
