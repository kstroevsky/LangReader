Historical verification of the prior plan snapshot. The current corrected revision and its checks are recorded in [recheck/verification-notes.md](recheck/verification-notes.md) and the current revision-state.json.

# Implementation-plan verification record

Date: 2026-10-08. The current experiment protocol and previous low-human draft were updated from locked snapshots. Production source, analysis rules and execution validators were not changed; existing unrelated .gitignore and v18/v19 work were preserved.

## Change control

The current protocol base SHA-256 is `a51079c79ca8be4d59a3b24f86bd2541fe0f43b703c142c7c5e593712cafe490`. The accepted low-human direction's base SHA-256 is `21de955b5c9737776266b2692b5ccce84f19d7c19ff565460150cea437dbcfb3`.

`protocol/verification.json` and `low-human/verification.json` both report PASS. The current protocol has seven authorized changed sections and four unchanged sections. The previous detailed low-human draft has five authorized changed/added sections and ten unchanged sections. Exact section payloads and numeric/version signals are retained in the base/target ledgers. These are structural preservation checks, supplemented by semantic review; they do not prove statistical validity by wording alone.

The detailed implementation file's actual content hash is bound in both updated documents. Relative links were resolved and checked. No execution certificate is created or unlocked by these document changes.

## Deliberate implementation refinements

The earlier per-document without-replacement audit quotas were explicitly superseded for the new scalar route. Fixed corpus work/document weights now define language-stratified random draws with replacement. The point estimator uses draw multiplicity, while the review tool asks for one immutable label per exact repeated item/context. This preserves the finite-frame macro target and avoids giving each tiny book audit its own confidence penalty.

The effort ceilings remain 100 development draw slots, up to 50 separate development diagnostic judgments, random 20% independent re-review, 90 active minutes and short resumable sessions; confirmation initially allows at most 200 draw slots. Lower quotas per document are now diagnostic options rather than requirements. All documents retain automated dispositions and every eligible unknown outcome has positive probability of being sampled.

Correction endpoints retain explicit fixed-frame scope and are distinct from approved-gold legacy metrics. Unsafe resolved burden is the algebraic complement of supportable correctness within the known asserted-identity rate, including conflicts. Identical validated keys can prove a zero paired difference without proving high absolute accuracy. Formal split/partition/assessment gates retain complete-reference requirements and cannot use repeated draw multiplicity as independent support.

The final fixed-time interval implementation uses exact binomial category bounds under the chosen draw design, with a predeclared simultaneous family and conservative nonresponse envelopes. The former hypergeometric per-book union bound was rejected as too inefficient at the planned quotas. A mandatory synthetic budget/precision preflight now precedes a real human request. Strict goals may still be inconclusive under the effort cap.

Pre-output freeze seals re-review algorithm/seed/rounding, not a nonexistent realized subset. The latter is derived after first-pass roster sealing and bound by the final label/output seal. All planned probability/event/scope labels precede quality unblinding. All existing non-annotation prerequisites remain required.

## Fresh verification evidence

- `git diff --check`: passed.
- `python3 scripts/test_representative_book_experiment_contracts.py`: passed.
- `python3 scripts/test_representative_book_release_evidence.py`: passed.
- `python3 scripts/build_representative_book_development_pilot_evidence.py --check-contract --pilot-contract docs/plans/vocabulary-validation-evidence/representative-book-development-pilot-v1.json`: current.
- Both deterministic plan guards: passed.
- Relative links and implementation-file hash bindings: passed.
- Independent local arithmetic checked 1,212 binomial coverage grid cases; minimum checked coverage was about 95.33% for the nominal 95% construction. Weighted draw enumeration recovered the chosen finite-frame truth exactly. These finite checks support arithmetic and are not a comprehensive coverage theorem or production test.
- The point-estimate example had four draw configurations outside 0–1; the plan therefore preserves raw corrected estimates and distinguishes any bounded presentation. Confidence sets may be intersected with the known parameter range.
- Initial independent review found a phase-timing gap and a precision/efficiency gap. Both were repaired; fresh final independent review reported PASS with no supported remaining defect.
- The fresh final reviewer separately checked 2,048 weighted paired configurations, compatible burden complements and 231 categorical populations, and confirmed the linked specification/baseline hashes. Its checks support the design, not an unimplemented analyzer.

Several initial fresh-review attempts encountered model capacity errors. A subsequent fresh review completed successfully; final disposition is based on that completed review rather than the failed attempts.

## Scope of the conclusion

This is a verified implementation specification, not a verified new software implementation or a lexical-quality result. No Stanza models were installed, no human labels were generated, no holdout predictions were run, and no shipping behavior was changed. Full repository/app builds were not rerun for this documentation-only task.

Before confirmation, implement the stated contracts and statistical/reference/UI tests, run realistic-budget precision preflight, establish reviewer/reliability rules and product margins, attest source/model/runtime artifacts, select the planned claim set and enforce both seals. Unsupported original release gates must stay inconclusive.

Final hashes and durable status are recorded in `revision-state.json`.
