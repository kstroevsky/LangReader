# T-PERSIST evidence — 1 December 2026

## Decision

`VocabularyPreparationSessionStore` remains the owner of vocabulary-preparation session persistence.

- Result-save preparation encodes the session and current envelope in a detached task.
- The commit point is the existing `UserDefaults.set` that replaces the document-scoped envelope.
- `VocabularyPreparationCancellationToken.performUnlessCancelled` now protects only that commit point for final result publication.
- UI publication still requires the current request ID, document identity and uncancelled token after persistence completes.

This keeps the existing cancellation ordering while removing envelope loading and JSON encoding from the cancellation-token critical section. A serialized generation-aware persistence subsystem was not added because the same ordering can be preserved at the narrower existing store boundary.

## Measured wait attribution

The coordinator-level probe suspended prepared result persistence before commit and used a 500 ms cancellation deadline.

Before the split, `testCancellationDoesNotWaitForSuspendedResultPersistence` failed because main-actor `cancel()` did not return before the probe had to release the suspended save. The failure was deterministic and attributed the wait to the cancellation-token lock spanning result persistence.

After the split, `testCancellationAndReopenDoNotWaitForSuspendedResultPreparation` passes while preparation remains suspended. `cancel()` returns before the 500 ms deadline, `resetForCurrentDocument()` also returns while the preparation barrier is still held, and the prepared result is prevented from committing after cancellation.

## Ordering cases

- Cancellation before commit admission skips the prepared stale commit. A newer same-document replacement remains the value loaded by a reopened store.
- Cancellation after commit admission remains ordered behind the commit. The replacement write begins only after cancellation can acquire the same token lock, so the replacement remains final.
- Publication after either path still rejects cancelled, stale-request and stale-document work.

## Fresh focused evidence

- Pre-fix targeted reproduction had 1 test and 1 expected failure.
- Post-fix targeted reproduction had 1 test and 0 failures.
- `VocabularyPreparationCoordinatorXCTests` had 32 tests and 0 failures after the final commit-boundary probe alignment.
- `VocabularyPreparationPersistenceXCTests` had 8 tests and 0 failures.
- `git diff --check` passed before the final broad verification run.
- `./scripts/check.sh --no-build` completed with 302 Swift tests, 1 skipped test, 0 failures, 282 logic tests passed, and the final `All checks passed` result.

The E08 six-fixture real-app acceptance gate remains separate and open.
