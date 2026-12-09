# Representative-book E06 and E07 development checkpoint — November 16, 2026

This redacted checkpoint supplements the [November 15 engineering decision](representative-book-engineering-decision-2026-11-15.md) and the [local custody record](representative-book-local-custody-checkpoint-2026-11-14.md). The validation branch is `test/corpus-vs-adrs-analysis`, with the cumulative disjoint-development implementation at `0589d90`. All new inputs and exports concern development sources. The historical A/B/C revisions, repaired November checkpoint, source inputs, and 50-document confirmatory holdout remain unchanged.

## E06 — disjoint development opportunity

The cumulative design uses the **historical October exporter run manifest** and two subsequent development-only disjoint source-unit expansions. Each B/C mode has the same event counts and complete structural partitions in this chain.

| Source scope in this cumulative design | A requested | B requested | C requested | C automatic |
| --- | ---: | ---: | ---: | ---: |
| Historical October manifest | 0 | 49 | 49 | 49 |
| First disjoint expansion | 0 | 134 | 134 | 134 |
| Second disjoint expansion | 0 | 97 | 97 | 97 |
| Combined disjoint-development opportunity | **0** | **280** | **280** | **280** |

The cumulative chain covers 18 development Documents with events and 16 work families. Each B/C mode has 124 English and 156 German events, split equally between PDF and EPUB at 140 each. An independent raw-artifact audit verified 415 newly selected second-expansion source units disjoint from prior selections, all 60 second-expansion output hashes, unique event identities, complete member/child/residual partitions, source-unit and UTF-16 occurrence mappings, **12,907 distinct physical supporting occurrences per B/C mode**, no within-mode physical support overlap, and identical complete event partitions across B requested, C requested, and C automatic. Its independently checked source and output hashes agree with the development diagnostic.

The [November 14 repaired development checkpoint](representative-book-development-machine-checkpoint-2026-11-14.md) separately reports **160** B/C events per mode. That figure belongs to the repaired November exporter and remains its historical result. The **49** October events above are from the older exporter, whose defects were repaired before the November run. The 280-event chain therefore establishes additional **structural opportunity on the October-based development design**. It does not replace the November count, demonstrate repaired-exporter event support, or establish cross-revision comparability. In particular, a numerical opportunity exceeding 250 does not establish the protocol's **250 evaluable** event requirement.

The current chain's bounded event review is still unperformed. Each claimed candidate/mode needs independent membership and linguistic correctness judgments, ≥98% evaluated event precision, a two-sided 95% Wilson lower bound ≥95%, conservative unassessable-event accounting, frozen event selection, language/group support, dependency-cluster sensitivity, producer fidelity, and approved execution. No human gold or assessment outcomes are represented by the counts. A separate repaired-November bridge is recorded below. The original October-based 280-event count remains independently identified and unchanged.

Private evidence bindings for the October-based development chain are held in `.build/representative-book-probability-audit-20261009/e06-cumulative-20261116/`.

| Private artifact | Raw SHA-256 |
| --- | --- |
| `cumulative-design.json` | `4b36e0262cd0cfb0de7070d9680eb5d56fc5a1de5ed12a46fbad108ec423d9ac` |
| `cumulative-execution-manifest.json` | `29752758d433c697457fd7fe8cd32eb4e25a341032a779ec96b144dbba8099a1` |
| `split-event-diagnostics.json` | `b4901a983caf642470654f179d73246edffd8f061e07703c2e37bfe2c329da80` |

The ignored `independent_e06_audit.py` independently verified the raw source-bound artifacts and mode partitions. This is a machine structural check, with no human evaluability or correctness claim.

## E06 — repaired-November bridge and current-exporter replay

The frozen November 14 manifest binds the same 20 development sources and sampled-text frame as the October baseline. Its 18 valid Documents per mode were re-exported from their November-bound bundles using the historical A/B/C checkpoint source revisions with the current exporter harness. The 72 fresh exports were placed under ignored `.build/`, alongside a private independent replay comparison. The eight scheduled extraction-failure rows remain in the denominator and were not re-exported.

The comparison verified original manifest/output hashes, source hashes, sampled-text identities, checkpoint revisions, language modes, and complete output projections. All **292,524 records** across 72 valid outputs and all **480 split-event projections** agree exactly with the frozen November outputs, including ordered occurrence records, language decisions, complete event memberships, children, and residuals. There were **zero output-projection mismatches**. Only `environment.experimentHarnessSHA256` changed in each output, reflecting the current wrapper/harness source fingerprint. The frozen November B/C fingerprint is `38ae2d50a5f41e56e5f96255dae03f2c0c2c3c1ecc03f7d79adeaa588f945a2f`; the current B/C fingerprint is `8b201c647d4425654d2617a636ae0fea3b5e6ab26b944cbb1d8c15ab37c8f61d`.

An independent raw-artifact audit mapped the repaired-November baseline and both prediction-independent, disjoint development expansions against source-unit numbers, UTF-16 spans, physical occurrence identities, and complete split partitions. All 99 B/C expansion outputs across both expansion stages carry the verified current B/C exporter harness fingerprint. The audit found no repeated physical support within a mode across the three scopes and matched B requested, C requested, and C automatic event partitions. This gives the following **current-exporter-compatible structural opportunity** on the repaired-November development schedule.

| Disjoint scope | A requested | B requested | C requested | C automatic |
| --- | ---: | ---: | ---: | ---: |
| Replayed repaired-November baseline | 0 | 160 | 160 | 160 |
| First disjoint expansion | 0 | 134 | 134 | 134 |
| Second disjoint expansion | 0 | 97 | 97 | 97 |
| Combined structural opportunity | **0** | **391** | **391** | **391** |

For each B/C mode the 391 events comprise 196 English and 195 German events, with 188 from PDF and 203 from EPUB. Their union has **15,961 distinct physical supporting occurrences**. The November-to-current replay establishes reproducibility of the frozen *sampled-text export projections on this host*. Human evaluability, linguistic correctness, independently certified production fidelity, exact reviewer-campaign selection, and full-Document automatic language routing remain separate gates. The number 391 is an emitted-event count, not a count of independently judged evaluable events.

| Private bridge artifact | Raw SHA-256 |
| --- | --- |
| Frozen November scheduled manifest | `2f693f4beb53f326a3a57c728dccda0836b69baaaa9f369a2c67c9a7e1c40d67` |
| `bridge-reexport-20261116/november-reexport-parity-report.json` | `88613762364f3c022319449781cb1044553ce6754027e56045188627c75e2db5` |
| `audit_november_current_reexport.py` | `0be20ece2b5f95492efa1728d193384eee53d599f5ac20ffab2c6a4f3a44c617` |
| `independent_november_bridge_audit.py` | `40e65b67779dede5ee92b8201e5873ade74fafb8e7bd2d53c66db3d19ef4ba69` |

All bridge artifacts, compiled exporters, and raw re-exports reside under the same ignored `e06-cumulative-20261116/` directory as the October-based independent audit. The historical source revisions and original checkpoint outputs remain untouched.

## E07 — local supplement recovery

The pre-existing 826-file baseline archive and three-file November feasibility supplement were left intact. The two November 16 E06 expansion directories were inventoried as a **separate private supplement**. Every regular file was placed in an archive, extracted into a fresh temporary directory with safe member-path and type checks, and checked against the original file's byte count and raw SHA-256. The temporary restore was removed after verification.

| Local custody check | Verified outcome |
| --- | --- |
| First E06 expansion files | 137 |
| Second E06 expansion files | 118 |
| Total new archived files | **255** |
| Total restored source bytes | **550,082,977** |
| Compressed supplement bytes | **75,867,040** |
| Original/restore file name set, raw SHA-256, and sizes | Exact match |
| Member path/type checks | Passed, with no symlinks or unsafe paths accepted |
| Responsible local operator | Same-operator local restoration |
| Restricted off-device custody and independent restore | **Unverified** |
| Accountable custodian, approved access/retention/deletion policy | **Pending** |

The archive and per-file private receipt are retained under ignored `.build/` as `representative-book-evidence-20261116-e06-private-supplement.tar.gz` and `representative-book-evidence-20261116-e06-private-supplement-receipt.json`. The local verifier is `representative-book-e06-20261116-private-custody.py` under the same ignored directory. It stores raw file hashes and names privately. This verified recovery remains on the same operator's machine and requires an approved restricted off-device copy, accountable custody, a named independent verifier and their clean restore, plus a retention/access/deletion decision.

## Next evidence gates

The validation owner must approve the exact producer revision and selected sampled schedule for any later event review and obtain independent production-fidelity and integrity sign-off on those bindings. The repaired-November/current-exporter bridge and physical event mapping are now machine-verified at the stated sampled-text scope. The evidence custodian must complete independently witnessed restricted off-device custody. The one-click audit owner may continue synthetic launcher and seal checks while producer sign-off, authorization, and reviewer-facing gates remain unresolved. No actual review or confirmatory execution is authorized by this checkpoint.
