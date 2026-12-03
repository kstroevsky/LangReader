# Step 10 — Accepted Prepare response durability (3 December 2026)

## Scope and journey evidence

This slice addresses 10-B, 10-C and the engineering portion of 10-G in the Read and optional Prepare plan. It preserves the existing assessment protocol and vocabulary preparation session schema.

| Journey transition | Before | After and exercised evidence |
| --- | --- | --- |
| Answer unknown or unsure, then reveal | Learning content became visible before the detached scoring update had saved the answer. | The accepted response and question metadata are saved before reveal. Immediate reveal after successful save is retained. |
| Close immediately after accepting unknown or unsure | Closing invalidated the pending request before its response was persisted. | Coordinator regressions exercise PDF unknown and EPUB unsure, followed by immediate close and reopen. Exactly one response is restored and the next question differs. |
| Claim known, then close without verifying | The claim was provisional. | Closing still saves no score. Reopening offers the unverified word again. |
| Verify known after revising typed meaning, then close | Persistence depended on the deferred scoring result; a mismatched in-flight precomputation could also be awaited. | The final self-verification and revised typed meaning are saved before advancing. PDF correct and EPUB partial/incorrect verification survive immediate close; precomputation is reused only for the matching score. |
| Definition failure, retry or skip | Learning and pending verification use different transitions. | Existing definition-failure, immediate-reveal and skip regressions pass. The accepted learning response is retained; an unverified claim does not become an independently verified response. |
| Explicit assessment reset | Reset clears saved progress. | The new close/reopen regression also exercises clearing persisted responses by explicit reset. |

The coordinator retains responsibility for active Document identity, request lifetime and persistence through the existing session store. Core constructs the same `VocabularyAssessmentAnswer` for the acceptance write and posterior update. The coordinator installs the new session only after a successful store save; scoring and coverage work remain deferred. A store failure surfaces an error before learning content or advancement. The computed answered count can briefly lag persisted progress during calculation. No new store, schema, assessment thresholds or study collection path was introduced.

This is coordinator-level evidence for the affected journey transitions. Fresh-install entry, results presentation, explicit import, keyboard/focus, VoiceOver and operator walkthroughs remain separate acceptance work.

## Deterministic evidence

Implementation `e6e7bf74bd660a07cd562ee515dd2218ef22c2e7`, Git tree `5936b84aae01b6c02a332e75323314b6bf44ff73`.

| Check | Result | Local log SHA-256 |
| --- | --- | --- |
| Regression before repair (combined working tree) | One failed test, 16 failed assertions | `d0a9a503cf9101b3b8465c772bbe2936f22bc131fe8c9d30e06733dc51965e3c` |
| Focused strict Swift coordinator tests (combined working tree) | 34 tests, zero failures | `f6858824b24c8a5e7afc4f2ad051db4751d4e2e1696dc5f3c3b1b8ab555524c6` |
| Focused strict Swift coordinator tests (isolated implementation tree) | 30 tests, zero failures, including both new regressions | `14ce65cc441bb678e357fab4d1e5da1948ca30d6d6ef58c2762e8b74da8a44ed` |

The isolated implementation also passed its development scenario registry and wiki checks. Its restarted full check passed the strict Swift build and all 300 XCTest cases with one expected skip and zero failures. The regression and combined-tree logs are `/tmp/leafreader-step10-answer-red.log` and `/tmp/leafreader-step10-answer-final.log`. The isolated focused log is `/tmp/leafreader-step10-staged.K2zMJf/focused.log`. The broader deterministic suite has a separate log at `/tmp/leafreader-step10-staged.K2zMJf/check-no-build-retry.log`.

The first full-check attempt exposed inherited Git repository environment variables redirecting release-publication fixture commands into the caller repository. It failed while initializing its bare test remote. The caller branch tip, index and changed Git configuration were restored before continuing, with the original user-owned working-tree changes retained. The corrected verification uses a separate repository. Commit `dd4491fccdb29c5bec203222aed0580e11547424` additionally isolates every release-test subprocess from inherited Git variables and global/system Git configuration. The release-publication suite passed with deliberately poisoned repository, index and config variables pointing to a disposable caller sentinel. The sentinel's commit, config digest and clean worktree were unchanged. This test exercises the release fixture only; no real release was published.

## Release assembly and isolated diagnostic GUI

The ARM64 Release assembly of implementation `e6e7bf74bd660a07cd562ee515dd2218ef22c2e7` completed with exit zero and passed `codesign --verify --deep --strict`. The build log at `/tmp/leafreader-step10-release-build-e6e7bf7.log` has SHA-256 `c06254987dbf2844c85f38c6bc8f6e1de87507330572c55746f139014f776cc8`. Optional bundled speech runtimes and voices were missing; distribution signing, notarization and speech acceptance remain separate.

The diagnostic clone was assigned a unique bundle identifier and re-signed, then launched with a process-local `CFFIXED_USER_HOME`. The original executable SHA-256 is `a3fd1488709c10f39e05202f7df6b0450345685466adbbd7ec9625d40fa57431`; the clone executable SHA-256 is `c6a9173b671c8689d0c7c5313317ecbf3d8f3834af8dac9a1491bc1fa1c78a81`. Open-file inspection confirmed that the clone's word records, personal vocabulary (including prior and research storage), reading notes and PDF embedding cache reside under the disposable home. Its actual session preferences were observed in the unique bundle domain in the ordinary account's Preferences directory, separate from the ordinary application's domain. No credentials were copied and no import was exercised.

| Diagnostic journey | Before closing Prepare | After reopening, analyzing and starting assessment | Persisted evidence |
| --- | --- | --- | --- |
| English PDF, 3,758 assessable lemmas | Question 0 / 80; `accept` (verb); selected I don’t know | Question 1 / 80; `accord` (verb) | Exactly one answer, `en\|accept\|verb\|`, reportedUnknown, ordinal 1, initialCalibration, predicted probability 0.867451688363324 |
| English EPUB, 3,868 assessable lemmas | Question 0 / 80; `ability` (noun); selected Not sure | Question 1 / 80; `accept` (verb) | Exactly one answer, `en\|ability\|noun\|`, unsure, ordinal 1, initialCalibration, predicted probability 0.8674505688127262 |

Both close/reopen sequences were performed through accessibility controls in the exact diagnostic process. PDF Prepare was accessed from the Words window; EPUB Prepare was accessed from the first-open invitation. Reopening required explicit analysis and Start 20–80 Assessment. The EPUB preference file initially still contained zero answers immediately after the close; a subsequent read showed the accepted answer before starting the restored assessment. This is diagnostic evidence of close/reopen durability, not a crash-durability or latency measurement. The clone's altered executable identity and lack of a controlled measurement window exclude these observations from formal E08 capture acceptance.

The EPUB diagnostic also exercised the known-response distinction. At Question 1 / 80, the word `accept` (verb) was claimed known and the bundled dictionary definition was revealed. Before self-verification, the isolated preference envelope still contained exactly the original unsure response. Closing and reopening, analyzing and starting assessment again returned Question 1 / 80 with the same word. Selecting My meaning was correct and immediately closing saved exactly two answers: `ability` (unsure, ordinal 1) and `accept` (verifiedKnown, ordinal 2). The subsequent reopen restored Question 2 / 80 with `ahead` (adverb) and the same two stored answers. The separate PDF session retained its single reportedUnknown answer. This is diagnostic evidence for the provisional and accepted known paths without typed recall; typed recall and partial verification remain covered by coordinator regressions.

## EPUB results, selection and explicit import diagnostic

The same isolated release clone completed the English EPUB assessment with fabricated accessibility-driven responses: 80 accepted answers (40 verifiedKnown, 39 reportedUnknown, one unsure). The terminal UI reported the 80-question limit, residual uncertainty 703.9, estimated current coverage 81.8%, projected coverage after mastering selected words 84.9%, and conservative projected lower bound 78.2%. It explicitly stated that creating a card does not demonstrate mastery and lexical coverage is not comprehension. This sequence is synthetic functional evidence only.

The database had zero PDF and Web word records before explicit import. Deselecting `The` (determiner) reduced the persisted selection from 163 to 162 and the displayed projected coverage from 84.9% to 84.2%. Create & Review closed Prepare, opened Review, and reported 162 records created with 132 definitions still being backfilled and not reviewable. The disposable SQLite database contained 162 Web records, zero PDF records, 162 initialized SRS states, 132 empty answers, zero nonzero review/repetition counts and zero rows for the deselected `The` candidate. The separate PDF session retained its one answer.

**Identity anomaly:** the 162 Web rows had 162 distinct record IDs but only 161 distinct nonnull lexical keys. The persisted selection included `exact|en|an|determiner` and `exact|en|An|determiner`; each produced a separate row with the same `en|an|determiner|` lexical key. This establishes a materialization/identity issue requiring investigation. The observation does not justify merging assessment candidates or changing historical assessment identities. Definition backfill completion, repeat import and PDF terminal results/import remain unverified. The first diagnostic driver repeated provisional-known/Skip transitions at the same ordinal; a replacement driver tracked skipped ordinals and reached results. No application deadlock was established.

## Open acceptance

The complete deterministic suite has not yet reported a terminal result. Additional real-app typed/partial known-verification, PDF terminal results/import, EPUB repeat import, definition recovery, keyboard/focus and accessibility journeys and controlled performance capture require further evidence. The committed capture script copies fixture Documents and the app bundle, but it does not isolate the ordinary application's preferences and application-support data. A real-app capture requires independently verified state isolation before exercising preparation import. The accepted-response write uses the existing synchronous session serialization, so its effect on main-thread latency remains unmeasured. No real learner data, production calibration, confirmation reservation or new scientific claim is part of this slice.
