# Step 7 time-admission evidence — 2 December 2026

## Decision

The bounded engineering part of `07-E` is machine-verified for the current review server and synthetic fixtures. The existing implementation preserves frozen reserve arithmetic under the serialized state mutation path, records a server acceptance instant on guided responses, and recovers a durable first-pass response at that acceptance cutoff when no successor assignment was durably published.

This receipt does not authorize a live human audit. The genuine authorization, vetted reference, staffing, calibration, producer selection, custody and human-review evidence required by `07-A` through `07-D` and `07-F` through `07-H` remain separate prerequisites. The `readiness.json` register remains unchanged and continues to describe `07-E` as a bounded engineering specification rather than live-study approval.

## Contract mapping

| 07-E contract | Current implementation / verification |
| --- | --- |
| Reserve another first pass plus `ceil((completedUnique + 1)/5)` second passes and adjudication reserve | `_reserve_allows_next` computes the prospective first-pass cost, rounded-up second-pass count and frozen adjudication reserve. `next_item` evaluates it while claims are mutated through the serialized state-change path. `test_first_pass_stop_boundaries` exercises reserve and person-time stop boundaries. |
| Serialize live first-pass assignments | `claim_first_pass_item`, `renew_first_pass_assignment` and `submit_first_pass_assignment` are serialized mutations. The development mutation path additionally holds the campaign and frozen-review-state transactions while deriving the signed actor grant. |
| Pause/settle work rather than charge idle time | Assignment settlement closes expired leases at their lease cutoff. Explicit browser pause, visibility/page-hide pause, no-eligible-assignment pause and session-stop handling all route through the durable timer/assignment journals. |
| Persist a comparable server acceptance instant for every guided phase | `_submit_review_assignment_locked` overwrites `submittedAtUTC` with the server `now` instant before appending the response. First pass, second pass and adjudication share that implementation. `_review_acceptance_epoch` rejects missing, naïve or invalid timestamps. |
| Recover a durable response without charging recovery delay | `_settle_review_assignments` uses the recorded acceptance instant when the response exists but no successor is durable. If a successor claim is durable, the prior lease is completed without pausing the continuing session. |
| Preserve timing evidence and fail closed when no valid cutoff exists | Recovery appends timer and assignment-journal events instead of rewriting history. The new first-pass regression rejects an acceptance instant outside the assignment interval. Existing later-pass custody tests also require accepted responses to bind to valid assignment timers and durable stops. |

## Added regression

`scripts/test_representative_book_development_calibration_freeze.py` now includes `test_first_pass_acceptance_cutoff_recovery`.

The regression covers three first-pass recovery states:

1. A response is durable but neither a successor nor completion/pause is durable. Recovery pauses at the 10-second acceptance instant even when settlement occurs at 100 seconds.
2. The response and successor claim are durable but predecessor completion is absent. Recovery keeps the session active through the successor, then charges only through the successor lease expiry.
3. The response claims an acceptance instant after the assignment expiry. Settlement rejects the record instead of manufacturing a cutoff.

This fills the first-pass crash-window coverage that was missing while retaining the already-tested second-pass and adjudication custody behavior.

## Verification receipts

All commands below ran from `/Users/a.stroevskaya/Desktop/dev/LangReader` on 2 December 2026.

| Check | Result | Log SHA-256 |
| --- | --- | --- |
| isolated `test_first_pass_acceptance_cutoff_recovery` | exit 0; `first-pass cutoff regression passed` | `7751b55d36b58e6b8297b67a6fb6a03fcb60e1bc8e8f5415bc986ef64a5bcbc5` |
| `python3 scripts/test_representative_book_development_calibration_freeze.py` | exit 0; zero-line log | `e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855` |
| `python3 scripts/test_representative_book_development_actor_sessions.py` | exit 0; passed | `1876e988f488afe10462f18ef236fc800487f38bd19165de105540ef8807a33c` |
| `python3 scripts/test_representative_book_development_probability_admission.py` | exit 0; passed | `52cdd65068ecb5df20380a57d3ccfbab1a1564d3c47e2a2d334ea831925cbf94` |
| `./scripts/check.sh --no-build` | exit 0; 1,464 log lines; `All checks passed.` | `f49ef0c125b9d27c00ddf8de9b769a8b1e8a4bc50ec8e914942768de557edb2f` |

The first attempted calibration-freeze wrapper used the reserved zsh variable `status` and therefore returned a shell error after the test command. It is not counted as evidence. The listed calibration-freeze receipt is the clean rerun using `rc`.

## Remaining boundary

`07-E` now has deterministic machine evidence for the accepted-response cutoff that `readiness.json` called out for repair/reverification. No live reviewer, human judgment, signed campaign authorization or release conclusion was created by this work.
