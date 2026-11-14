# Representative-book development machine checkpoint — 2026-11-14

This is **provisional, machine-only development evidence** for the frozen 20-document development role and the probability-audit route. The 50-document confirmatory holdout was not executed. The outputs do not establish human lemma/POS correctness, ADR-0001 improvement, ADR-0002 preservation, or release readiness.

The governing contracts are [Representative-Book Validation Experiment v1](representative-book-experiment-plan-v1.md) and the [implementation plan](../representative-book-validation-revision/implementation-20261008/implementation-plan.md). The October evidence is retained as a historical observation. The November result was regenerated with the repaired, current checkpoint-export harness using the same frozen October development frame, audit design, sample bundles, and validated machine reference. Historical checkpoint revisions A, B, and C remained immutable.

## Executed scope and source identity

| Property | Verified development observation |
| --- | --- |
| Scheduled sources | 20 development documents |
| Disposition for each of four checkpoint modes | 18 valid outputs, 2 extraction failures, 0 model/infrastructure failures |
| Eligible fixed-frame occurrences | 70,104 |
| Emitted checkpoint records | 73,131 per mode in the repaired run |
| Modes | A requested, B requested, C requested, C automatic |
| Frame canonical SHA-256 | `47e36ff9da76fbcb0269b2d3fefe6d9c16ae0b3b816904921cb12118cb1938d9` |
| Audit-design canonical SHA-256 | `c0114f1dddcbe959dc082e37f34d915561a2396d6c173a34b1728c4fa26835ec` |
| Machine-reference output canonical SHA-256 | `a73005ba8a8a33d30901042ebf778bd84d0da0458543712e4998ef3780be5ca5` |
| November development-limited pre-output certificate canonical SHA-256 | `eddc7384b4f4c21c58af99466f6c4dc73f5f726f26a66a6f46e300ed6d9d3629` |
| November scheduled-run manifest canonical SHA-256 | `724a100feb3a52ce69a290f656232aeadb976a3602d6d63d9d79b6fdeeadc88d` |
| November automated milestone canonical SHA-256 | `a59e52ce513bdcf33172880efc726ab9de88428d3b003e07ae21d34330b9c0f0` |

The certificate authorizes machine-reference reuse, checkpoint exports, and development analysis. It does not authorize human probability review or confirmatory execution. The reused machine reference was checked against the exact frame and reference configuration before the repaired exports. Its 70,104 occurrence mappings consist of 68,293 exact-unique alignments, 1,393 multiple analyses, and 418 boundary mismatches. The exact-unique alignment rate is 97.42%, a **machine alignment diagnostic**.

## Historical versus repaired exports

| Machine-only observation | Historical October export | Repaired November export |
| --- | ---: | ---: |
| A requested, unique occurrence outcomes | 47,367 | 68,635 |
| A requested, conflicting occurrence outcomes | 21,260 | 0 |
| A requested, absent occurrence outcomes | 1,477 | 1,469 |
| B requested, unique occurrence outcomes | 13,200 | 22,505 |
| B requested, absent occurrence outcomes | 56,904 | 47,599 |
| C requested and C automatic, unique occurrence outcomes (each) | 13,200 | 22,505 |
| Actual split events in each B/C mode | 49 | 160 |
| A requested → B requested, changed occurrence count | 63,419 | 49,215 |
| A requested → B requested, changed pooled equal-work mass | 0.903842 | 0.697986 |
| B requested → C automatic, same occurrence count | 70,104 | 70,104 |

Both reports account for all 20 scheduled sources per mode. The October checkpoint exporter had defects subsequently repaired. The before/after differences above compare *export harness results*, so they cannot be attributed to an ADR algorithm change. Within the repaired run, A requested has 97.90% uniquely resolved occurrences and B/C have 32.10%, with 67.90% absent for B/C. These are assertion/abstention counts, **not** linguistic correctness, automatic-split precision, or false-merge/error-rate estimates. C automatic in this development report is a sampled-text diagnostic with the same occurrence outcomes as B requested.

The repaired machine-reference proxy counts among exactly aligned occurrences were 21,103 A unique matches and 46,845 mismatches, and 19,583 B/C unique matches, 2,498 mismatches, and 46,212 absences. These are comparisons to an imperfect machine reference without gold adjudication. Their differences must not be interpreted as measured accuracy or an ADR benefit.

The repaired B and C modes produced 160 actual split events each, below the protocol's eventual 250-evaluable-event minimum for each claimed candidate/mode. Event opportunity is only a count of emitted events. No human evaluation of those events, safety precision bound, or non-inferiority result has occurred. Source extraction coverage remains 18/20. The November report deliberately leaves resource costs unmeasured because the October timing record describes a different run.

## Private preservation and local recovery

All evidence in the October and November `development/` directories, including extracted/private frames, human-review templates, machine-reference caches, source bundles, and checkpoint outputs, is retained in the ignored local archive at `.build/representative-book-evidence-20261114-private-archive.tar.gz`. Its private file-inventory and restoration receipt is `.build/representative-book-evidence-20261114-private-receipt.json`. Neither file belongs in Git.

| Preservation check | Result |
| --- | --- |
| Archive SHA-256 (raw bytes) | `63323486b6a358a707e05beeb10269d33e00be41f4a857b08e4328924f5dd8f7` |
| Receipt SHA-256 (raw bytes) | `3d1cab84682a6d6c6a25164e7786861635f8c64f2ee74df944205814ed31afd2` |
| Archive compressed size | 80,294,254 bytes |
| Inventoried files and original size | 826 files, 721,116,546 bytes |
| Recovery rehearsal | Full local temporary extraction, every file's SHA-256 and byte length verified |
| Archive input safety | No symlinks or special files; archive paths and entry types checked |
| Local custody | Workspace user, private ignored `.build` path, archive and receipt mode `0600` |
| Independent custody | Off-device copy and independent backup **unverified** |
| Retention and access control | Formal retention policy and independent access audit **unrecorded** |

The October and November pre-output certificates, scheduled-run manifests, and automated milestones remain available as separate source artifacts within this archive. The November report's *raw file* SHA-256 is `56ec5f38965187d5bcd13b20a3a87001e75c13ee0526158c250a2aa6e245e3a8`. Canonical in-document SHA-256 values above are schema-defined content identities; they must not be substituted for raw-file digests when validating custody. The private receipt provides the raw per-file digests.

This verified **local** recovery only. A durable independent archive location, responsible release/archive owner, retention/access policy, and a separately checked restore remain prerequisites for formal evidence custody.

## Next gates

1. Assign qualified human reviewers and a realistic, explicitly reserved active-time budget. Complete and seal the bounded development probability review and diagnostic review, including independent re-review and adjudication, using genuine labels. Measure the actual time and reference/reviewer quality.
2. Use real development evidence to assess event support, residual variance, uncertainty, per-language/dependency-group coverage, and the feasibility of the 250-evaluable-event requirement. Record inconclusive outcomes when support is insufficient. Freeze justified margins and claim scope only through the documented protocol.
3. Establish independent raw-evidence custody, an accountable owner, retention/access controls, and independently verified recovery before any release evidence claim. Keep confirmatory execution disabled until every pre-output prerequisite is satisfied.

The November automated milestone records `provisionalMachineOnly`, `humanGoldUsed=false`, `releaseEvidenceAuthorized=false`, and `releaseDecision=notAuthorized`.
