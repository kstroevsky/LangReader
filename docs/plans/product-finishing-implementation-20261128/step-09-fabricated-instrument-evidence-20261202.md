# Step 9 fabricated instrument verification — 2 December 2026

The relational validator repair for `09-B` is committed at `6e67a7b`. The evidence below covers fabricated instrument mechanics and offline validation. Actual collection-time concealment, independent rater blinding, privacy enforcement and scientific acceptance remain open.

## Relational repair and verification

Swift validation and the offline Python validator now reject cross-Document sampling links, cross-assessment delayed-retest links, criterion/question items absent from the assessment predictions, and duplicate selected deck members. Python additionally checks consent and parent joins, inventory binding, duplicate record identifiers, criterion categories, unadjudicated disagreement and additional forbidden privacy aliases inherited from v1. The pre-repair negative test failed because an invalid package passed. The Python self-test now exercises 18 invalid-package mutations. Swift independently exercises five relationship/membership mutations against the committed fabricated fixture.

The strict focused Swift run (`swift test -Xswiftc -warnings-as-errors --filter VocabularyValidationStudyPackageV2XCTests`) exited 0 with four tests and zero failures. Log SHA-256: `b606d2b7d252caaf9e9555829b539d513390ecb929f6049224b49d04eacb2e7d`. The following ten focused commands also exited successfully as a batch:

```sh
python3 scripts/validate_pretest_interference_protocol.py --self-test
python3 scripts/build_pretest_interference_rehearsal.py --check --self-test
python3 scripts/validate_repeat_response_dependence_protocol.py --self-test
python3 scripts/build_repeat_response_dependence_rehearsal.py --check --self-test
python3 scripts/validate_protocol_alignment_amendments.py --self-test
python3 scripts/build_protocol_alignment_rehearsals.py --check --self-test
python3 scripts/validate_independent_review_decision_packet.py --self-test
python3 scripts/build_independent_review_rehearsal.py --check --self-test
python3 scripts/validate_vocabulary_validation_study.py --self-test
python3 scripts/run_vocabulary_validation_study_rehearsal.py --self-test
```

The regenerated package and analysis matched the committed fixture and analysis byte-for-byte. Package SHA-256 `60d4874b6b8fc8d2f64e0b2ce868c3b0c6000f274424df4c9cfbcc7418fcc493`; analysis SHA-256 `1922a525e83e2be8afc685bb34ad58b101c05ab1db968c9aa3a1b6868ab02b25`.

## Independent fabricated schedule inspection

The pretest v1/v2/v3 assignments preserve 32 unique records and lexical IDs across four participant–Document blocks, with 16 balanced strata and one item per arm per stratum. Assignment identities, language, frequency band, POS and arm are identical across versions. Future assignment disclosure and premature feedback flags remain false. The v3 first-stage knowledge category, missingness, exclusion and known-claim fields remain null. The three knowledge responses remain distinct from the separate non-word/name exclusion action.

Repeat-response v1/v2 preserve 24 record identities across four participants/Documents in EN/DE. Optional E1 meaning is sealed before reveal, E1 evidence finalized before the distractor block, then E2 begins and its optional response is sealed before its reveal. The unaided-baseline flag is false and the baseline K acquisition protocol version is null. Unapproved operational parameters remain unset.

Artifact SHA-256 values under `docs/plans/vocabulary-validation-evidence/`:

| Artifact | SHA-256 |
| --- | --- |
| pretest-interference-fabricated-assignment-v1.json | `8871de2740a407ca29e60f8a5b68668e5cf0e6429a11b3daacc5668b9dab94bb` |
| pretest-interference-fabricated-assignment-v2.json | `633c77a5d90c34a31162b0e75ca2ad4da71895eb20866708233fdb530b5f19c8` |
| pretest-interference-fabricated-assignment-v3.json | `57dfc4110a13b7936a11035de49a442357a399bfa7ebfdcc43af3e79580e8059` |
| repeat-response-dependence-fabricated-schedule-v1.json | `3c1ce29af18c799378b56e8cab8f98d45113f672c39a59f95422c7708b9c4527` |
| repeat-response-dependence-fabricated-schedule-v2.json | `8cd2644b50c9e16a026354c1c062ac9e524db13ce3498571cbd7de14c95aff6b` |

## Fabricated relational support and limitations

The package contains 2 participants, 2 Documents, 5 assessments, 16 predictions, 11 criterion records, 12 question traces, 8 deck snapshots, 2 sampling and 2 retest manifests. It preserves one abandoned assessment, two ambiguous criteria and one missing criterion. An independent exact rational calculation from the criterion/prediction joins reproduced the small-Document labeled-census Brier score of 1/24. DIF, human theta interval coverage, large-Document weighted coverage and warm noninferiority remain non-estimable.

The Python validator still does not establish complete Swift schema/canonicalization parity or a strict allowlist for every field. The recorded schedule flags do not demonstrate live concealment, scoring access restrictions, rater blindness or collection timing. The full deterministic check launched during Step 8 had already executed its study/Swift stages before the Step 9 repair, so it cannot establish final-tree full verification of this change. The focused strict result is terminal. No app assembly change was made.

No real participants, live database, production calibration activation, approved scientific method or confirmation reservation was used. The independent approval and collection gates remain outstanding, and readiness classifications are unchanged.

## Follow-up schema and sampling diagnostic verification

Commits `e3bf2d4` and `f430385` harden the fabricated-only v2 package. Eight direct pre-repair offline probes accepted an unknown participant privacy field, a Boolean question count, a negative lookup failure count, a negative question duration, coverage above one, an infinite sampling weight, a negative retest duration and an invalid classification. All of these cases now have rejection controls. The offline validator enforces exact top-level, row and nested lexical object fields, required types and version strings, enum categories, finite numeric values, integer ranges and the existing coverage, duration and sampling bounds. Optional Codable fields accept both omission and explicit null. The 18 earlier relational negatives remain, with 40 additional schema/numeric controls checking the intended error and two positive optional-field variants.

The offline dataset self-test, rehearsal self-test, explicit committed fixture validation and regenerated package/analysis byte comparisons passed. Regenerated artifacts retain the earlier package and analysis SHA-256 values and the report SHA-256 `6972791778d66b3517cda3292f374a6d500b653718eb21a9288a69195128d1cf`.

The Swift regression decoded positive infinity into each of the four unbounded sampling diagnostics through an explicitly configured decoder. Before the guard repair, all four validation assertions failed (exit 1). After the repair, the strict focused suite passed five tests with zero failures (exit 0). The red and green log SHA-256 values are respectively `ade6df2271ffc9bef4c5e04f77f97bed422412350604ee40727ceb9528b83805` and `2f218690f9a98865322cc058ac3e9cf02592fdaafe650b64b63786e74b5caf44`.

This follow-up establishes an offline parsed-object allowlist and finite diagnostic checks. Complete Swift decoder/offline parity, language and lexical canonicalization parity, privacy of allowed string values and live collection-time privacy enforcement remain unestablished. Swift's ordinary Codable decoder still ignores unknown fields. The earlier full deterministic check was still running when these repairs were verified and had already executed the affected stages. Final-tree full verification and the owner/independent study gates remain outstanding.

## Swift decoder field-boundary verification

Commit `53535d9` closes the previously recorded unknown-field gap at the ordinary v2 package decoding boundary. A Validation-owned closed-field preflight visits the package, every relational row and each nested lexical identity before the existing typed Codable decoding. It preserves memberwise construction, encoding, and the Core/v1 decoding contracts. Unknown keys are rejected even when their value is null, with the offending key and coding path in the decoding error.

The focused regression failed on all 14 independent object-boundary mutations before the repair (exit 1, SHA-256 `8e40327518d6cfd12a91eb3e9c4bf5631f809ea4e9f27ded075a7cf505978ecd`). The strict Swift 6 focused suite then passed seven tests with zero failures (exit 0, SHA-256 `b49fd335466a0881f18af9327e2b7ad398ef6fcc004d37b8af2e9698c7f16d3a`). This includes the committed fixture, ordinary round trip, all 14 unknown-field controls and ten omitted-versus-null optional-field comparisons. Offline dataset and rehearsal self-tests and explicit fixture validation passed again; regenerated package and analysis matched the committed artifacts byte-for-byte, with the same report hash as above.

The closed-field check establishes parsed-object field privacy for the fabricated-only Swift package. Complete lexical and language canonicalization parity, allowed-string privacy, live collection controls and independent approvals remain open.

## Swift required version and inventory bound verification

Commit `7f2a69d` validates the three required assessment version strings and criterion rubric version with the existing nonempty-string policy. Inventory occurrence mass is reconciled through bounded subtraction from the declared positive denominator, rejecting an excess without overflowing Swift Int.

The version regression produced four expected failed assertions before repair (exit 1, SHA-256 `8a48269130cb8682a5d5867ae06343a142baf8cf752457cd242d7035122bea3d`). A separate isolated regression with positive counts totaling Int.max + 1 and a declared mass of Int.max terminated the pre-repair Swift test process with signal code 5 (exit 1, SHA-256 `231b9de3786ae80dda7a9dac17c8cdd4a317c60a5b363279c14ceddea48388f3`). The strict focused suite after repair passed nine tests, including both new regressions (exit 0, SHA-256 `28437478d8d3387c4a60c950bb3c0c9d40e4d6c31a60fe52accfef261c5925ed`). The schema, existing positive fixture and research gates are unchanged.

## Offline resolved lexical language verification

Commit `9d02ebc` aligns offline lexical language decoding and assessment-scoped joins with Core's resolved `VocabularyLanguageID` grammar. Before repair, a criterion language alias ` EN ` failed the Python join while an entirely `und` package passed. The validator now canonicalizes resolved aliases, including script, region, extlang and variant subtags, and rejects unresolved or structurally invalid tags. The strict Swift focused suite passed ten tests with zero failures (exit 0, log SHA-256 `855dc2d58b0b366ec8bf6f3e27eadbac39c3413e0533223bf74e9f60d146b4f7`). Offline dataset and rehearsal self-tests and explicit fixture validation passed. Regeneration retained the exact package, analysis and report hashes above. Core production decoding and historical evidence were preserved.

This establishes the exercised language grammar and alias joins. Other lexical identity components, raw JSON handling, and final-tree full verification remain open. No real collection or claim approval was exercised.

## Fabricated rehearsal criterion-join verification

Commit `071c5b7` replaces the lemma-only prediction map and hard-coded criterion labels with assessment-scoped lexical identities and the recorded pre-reading criterion statuses for the small-Document cold census. A validated pre-repair mutation that gave the ambiguous verb the same lemma as the labeled noun terminated analysis with an assertion. A separate validated change to the criterion label left the reported score at 1/24. The repaired rehearsal preserves the original score and responds to the changed criterion with 5/24. It also rejects non-census criteria and an entirely unlabeled census rather than reporting a score. All four regression controls, the rehearsal and dataset self-tests, and regenerated package, analysis and report byte comparisons passed. Historical artifact hashes are unchanged. This descriptive fabricated calculation is still scoped to the named census assessment; no scientific estimator, weighted sample inference or learner claim has been approved.

## Lexical text and nonempty identity verification

Commit `e586dda` closes three observed gaps in the fabricated v2 package. Before repair the offline validator rejected a composed/decomposed Unicode lexical join, accepted a U+200B-only protocol version and rejected a U+001C-only version, unlike Foundation's nonempty-string policy. The Swift focused regression also accepted three all-blank lemma mutations across predictions and their references (exit 1, SHA-256 `8d6a6bb2c23a9034310f2d62e3ef43644cbaeb299c6ba057f970d242ab317015`). Its composed/decomposed lemma join already passed.

The offline key now preserves decoded lemma and sense semantics while using NFC for comparison; all required-string emptiness checks use the measured Foundation whitespace set. The Swift Validation owner rejects blank inventory lexical lemmas. The offline self-test covers canonical-equivalent lemma and sense joins, an equivalent duplicate prediction, and the empty/whitespace boundary; the Swift 6 focused suite passed eleven tests with zero failures (exit 0, SHA-256 `322053d7adee8435f7c4cbfc99065a1cdf92a3678ffff7bc1e43b08b84be873c`). Rehearsal and dataset self-tests and all three historical artifact byte comparisons passed. Production Core identity construction and decoding are unchanged. This establishes the exercised comparison and nonempty checks; raw JSON handling, full opaque-identifier Unicode equivalence and allowed-string privacy remain open.

## Earlier full deterministic check terminal result

The Step 8-B `./scripts/check.sh --no-build` run settled successfully (exit 0, 1,464 lines ending `All checks passed.`, SHA-256 `6e26197145980cc310869712c11d5d2e98030d87643b894640e5e5744a6fa922`). Its strict Swift suite executed 302 tests with one skip and zero failures. The run started before the Step 9 repairs and its affected stages had already executed, so it remains historical working-tree evidence. A new complete run is required for the repaired source tree.

## Opaque study identifier equivalence

Commit `64c25be` aligns opaque relational identifier comparisons in the offline v2 validator and census-stage lookup in the rehearsal with Swift String equality. Before repair, a composed/decomposed participant join failed, an equivalent duplicate participant passed, and an equivalent census-stage reference failed the rehearsal. An independent Swift probe confirmed equal strings, set cardinality one and successful dictionary lookup across the two spellings.

The validator projects only the eight identity fields into NFC comparison keys after field/type validation; the input package is unchanged. The self-tests exercise equivalent owner/reference spellings across all identifier domains, duplicate rejection across all six unique opaque IDs, near-duplicate split leakage and the census-stage join. Dataset and rehearsal self-tests passed. Regenerated package, analysis and report in `/tmp/leafreader-step09-opaque.QtarUI/` matched the historical artifacts byte-for-byte, retaining their recorded hashes and Brier result. Raw JSON parser parity and the permitted-string privacy policy remain unresolved.

The prior final-tree check at `577d7f5` failed on stale generated wiki pages (exit 1, log SHA-256 `24d8d710ed41a45b4da9207f76514f8bf9a67a1e127352939076175d690fb23c`). Only the two stale generated outputs were refreshed, retaining existing App-generated changes. `./scripts/check_wiki.sh` passed (exit 0). A new full check started at `577d7f5` with manifest SHA-256 `7659fec02a6ca6fe21da382b038b7b1bdc092f6f9225464dffbc0316ddde8e7b` and log `/tmp/leafreader-step09-final.FIak7f`. It was still executing when the Python changes were made, so its original manifest identifies the starting tree, and its terminal result cannot by itself attest to the later committed tree.
