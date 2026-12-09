# Step 5 synthetic browser acceptance evidence — 2 December 2026

## Decision

The Step 5 rendered synthetic campaign completed through the ordinary browser workflow and reached lifecycle state `reportPublished`.

The sealed development report has status `inconclusive`. The completion receipt records `releaseEvidenceAuthorized: false`. This receipt therefore closes the Step 5 rendered synthetic-browser acceptance slice only. It does not authorize representative-book release evidence.

No production repository source was changed to obtain this acceptance result. Synthetic harness accommodations remained in temporary files outside the repository so the admitted campaign stayed bound to the production audit-harness source identity.

## Campaign and immutable identities

The retained local campaign used selected inventory SHA-256 `796d9b91912db357c3229edfc0d39aed10541bd9776f35a8484c4eaaa1be611d`.

| Artifact | File SHA-256 | Embedded identity or status |
| --- | --- | --- |
| terminal review snapshot | `f73c16cba6bc4e33747ae2b914c5acbb51d7ad9219e0058fc92883710ce03c77` | terminal snapshot `890be8ab6c3d0b0378b37641fe08f54d3bf9f499c42a15ae68ce071274c0faef` |
| label-output seal | `276504ef5d9f0d376a6425dc7e7698bc1c8051c33b5b5c65a8b1537680f1a7a4` | `sealed`, seal identity `928e53cc17294c2cd5188b8120b043047cfb8e5e8914f78079af58c363ba1de9` |
| sealed development report | `46f242e7d58e65f3059801ee34b1d2e446181e1ea7e859a02c1b78e260ed1778` | report `39f5e380d9d3eed6b4db37f630cdf78dd54e749b18a6c34b5bb7328e765c1969`, status `inconclusive` |
| completion receipt | `8db6cefa15efa2b565e41668c875aa797ea4070aa2b97a14b715723df0f949f6` | receipt `b418c566b92419468d901dccd70132c969a04df589b60818dcc412aad215c457`, status `reportPublished` |
| private archive manifest | `de367286c328e9a80ec786884a3dd408a27d6ba1cc80ffe655a7110b43d567e4` | archive `cd01b9091a28a8840a7f26ed5d10ec15333e3e343b46ab3969781147945d6ef6` |

The shared campaign identity is `4cb0ffb72681fbd0a1ada4dcf39f34b648564febb009dc9a272bf95bb4af7af9`. The admission identity is `11ef7bbb806405e34a13ff815debfdc8991c40f88386507e329302757307efd4`.

Additional admitted identities were preserved across the rendered flow.

- Frozen review design `883f4c490dbaf4dbdd16adb475b7040cbc9e4e8317b4da331dd1d467c9609841`
- Calibration evidence `3d5eb6b40190710c545ecf946d683b32bc9dc2d95ed57ac58cded67fc06cc7b8`
- Source-bundle binding `9a7e56e13f84bed87c4799150959442cab017de260644556bec6f568efe4cd31`
- Regeneration selection `cde8eec3a5c80d685d85b78861453aa6cdeb18b8be345816f81402d78627a363`
- Fidelity review package `69f3673506e390a6cf419f01f779604f94663c1228d53c0ff1b55b60787f0493`
- Calibration authorization verification `fe86b19e0601f9e9ad194e2aad23a769084b51e7a1b929af94c377b76de05e5c`
- Verifier public key `266779c4f3ba7cc63eb7679eb0f6253b9e6a4eb3f4639984ae3b40d3bfd14194`
- First-pass closure `9f4d029750937adfb95d2317a035b808a7a962235b3a9c1ecc3e14cd5e208013`
- First-pass roster seal `af9b0f74a750e98d3ad00522c926b1fd9a801eb02903a113b537285d1682aa9e`
- Final adjudication `a7dacc501ae356a3834f73ca0b087dba330db7bfe1b6479143d602c0ab1974f1`

## Rendered lifecycle exercised

The ordinary rendered workflow exercised operator setup, EN/DE reviewer registration and calibration, verifier qualification, freeze/import, regeneration preparation and selection, synthetic producer materialization, synthetic fidelity signoff, probability admission, first-pass EN and DE review, first-pass closure, a conflicting blind second-DE review, DE adjudication, second-EN no-task waiting, terminal freeze, label-output sealing, and sealed report publication.

Publication and statistical outcome are separate facts. The lifecycle completed at `reportPublished` while the sealed report remained `inconclusive`.

## Adversarial HTTP, durability, and replay evidence

The retained post-publication HTTP receipt has SHA-256 `500347f109aff8d41f4cb942b1b03712f85462bdecd2486b5ddcbe03110175e7` and `allChecksPassed: true`.

It records successful rejection of missing or stale actor credentials, wrong-role mutation, disallowed origin, wrong action token, extra operator fields, extra submit fields, and post-seal claims. It also records successful idempotent replay of terminal freeze, sealing, and report publication. Sealed artifact hashes and review-journal hashes remained unchanged. The private archive contained no actor-session member. The checked responses contained no bearer/action token, private filesystem path, or obvious reference-answer leakage.

The restart receipt has SHA-256 `86f47de6a99d8adc9afcc254bfd86bd76ad5f88ce45ccc7a05f6121155b2227d` and `allChecksPassed: true`. After restart, operator readiness and reviewer status remained `reportPublished`. Replayed terminal freeze, sealing, and report publication returned their already-completed lifecycle states, and the terminal, seal, report, completion-receipt, and archive file hashes stayed byte-identical.

The temporary rendered server and token broker were stopped after acceptance. A fresh listener check on 2 December found no listeners on the two acceptance ports.

## Rendered visible and timing evidence

Stable retained captures bind the conflicting second-DE review and final adjudication.

| Capture | SHA-256 |
| --- | --- |
| second-DE claim network capture | `a534e6d5bf23a84077aece3cc376d3e43187745e645c731eb4abd7902387bcf5` |
| second-DE claimed screenshot | `aa705c22082fbd3955138d3d7cdc82064667d6f1e67ceb0f4e0c4df7cb86b667` |
| second-DE submit network capture | `619baec22495f094ffb1c9b37b6fcc47526d378ac4ec17bb9b02622de54992b7` |
| adjudicator claim capture | `bdded0a6a5540664eb4278c55036cbd3f410c8d9889f120d371b2aadfcb02617` |
| adjudicator claimed screenshot | `948f041014dd8927b878b512450bd1d2d11738e40f3fdfca3a1404bf40c7f8d4` |
| adjudicator submit capture | `ef4d0fa96a050ffa2cee8e5e4c90544ce298e1a5b1bff6e71b9247e9c9cb5c6a` |
| adjudicator completion screenshot | `4c51d9abe36f6510ae3bb6f5b8f7b470538b97f27fb3e81b93fd9ff0bf5aa96c` |

The no-task waiting transcription has SHA-256 `998ede8387992686c096b2f59c52f8b7580cf3ec27bd122e0767a39a35b6fc94`. For synthetic EN second review at stage `terminalFreezeRequired`, active-person time was 531 seconds before and after approximately five idle seconds plus Refresh, so `timerAdvanced` was false.

That timing JSON is a durable transcription of the rendered observation retained from the acceptance session. It is not a fresh browser replay. The corresponding historical screenshot and the terminal/report screenshots existed as chat attachments but did not have stable local filenames, so this receipt does not invent file identities for them.

## Focused repository verification

The focused Step 5 suite summary has SHA-256 `36a64b4c3387251f4ded5c94bde94e2dd79c0e304b51226e240547fc449ed026`. All seven focused suites passed.

- `scripts/test_representative_book_development_calibration_freeze.py`
- `scripts/test_representative_book_development_actor_sessions.py`
- `scripts/test_representative_book_development_probability_admission.py`
- `scripts/test_representative_book_probability_audit.py`
- `scripts/test_representative_book_development_audit_preflight.py`
- `scripts/test_representative_book_development_calibration_journey.py`
- `scripts/test_representative_book_development_audit_inventory.py`

The final fresh `./scripts/check.sh --no-build` run completed on 2 December 2026 with `All checks passed.`. The retained log at `/tmp/leafreader-step05-final-check.log` contains 1,464 lines and has SHA-256 `47cbbc8fb418113d4547b4e3b9963cdd476b51cd4f6abdb54d25d28a49d1f7d4`.

## Synthetic harness accommodations

The rendered campaign intentionally used synthetic inventory, signatures, actors, patched inventory builders, patched reference-resource evidence, patched qualified staffing, historical reservation source-lock, synthetic producer outputs, synthetic fidelity owner/verifier evidence, injected second/adjudicator staffing, virtual frozen-review registration and qualification behavior for second/adjudicator actors, synthetic `validate_human_label_log` tolerance, and synthetic `validate_configuration_output` tolerance.

The validator accommodations were implemented only in temporary harness files. The synthetic reference fallback accepted only the controlled EN/DE shape, with the configuration index containing EN only, empty synthetic configurations, and the matching frozen frame identity.

## What this evidence establishes

This campaign supplies controlled rendered evidence for the production browser UI, HTTP/session/role boundaries, assignment blindness, lifecycle state transitions, persistence, the replay/idempotence paths exercised above, terminal/seal/report publication, restart identity preservation, archive mechanics, and the retained visible/timing checks.

It does not establish independent human review, real corpus quality, real label validity, genuine qualification of the injected second/adjudicator actors, real local Stanza/reference-resource execution, ordinary CLI inventory construction, or release-quality representative-book evidence.

`releaseEvidenceAuthorized` remains `false`.
