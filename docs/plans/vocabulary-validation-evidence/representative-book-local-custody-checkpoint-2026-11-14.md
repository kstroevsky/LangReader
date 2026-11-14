# Representative-book local evidence custody — November 14, 2026

This is a redacted engineering custody checkpoint for development-only evidence. It does not certify independent custody, approve reviewer access, or authorize opening the 50-document confirmatory holdout.

## Verified local recovery

The existing private baseline archive at `.build/representative-book-evidence-20261114-private-archive.tar.gz` was checked against the previously recorded archive size and raw SHA-256. Every regular archive entry was restored into a fresh isolated directory and checked against the original private receipt's raw file SHA-256 and byte count. The restore directory was discarded after verification.

| Check | November 14 result |
| --- | --- |
| Original archive entries and inventory | 826 regular files, exact name-set match |
| Restored file bytes | 721,116,546 |
| Archive and restored content integrity | Size and raw SHA-256 verified for all 826 files |
| Archive member safety | No symlink or non-regular members accepted, and each path was checked against the restore root |
| Reproducibility receipt | Private `.build/representative-book-evidence-20261114-local-restore-and-supplement-private-receipt.json` |
| Restricted off-device copy and independent verifier | Unverified |
| Named retention, deletion and access approvals | Unrecorded |

The original private receipt remains authoritative for its archived inventory. Three later private feasibility artifacts, `feasibility-private.json`, `feasibility-triage-v2-private.json`, and `feasibility-triage-v3-private.json`, were absent from that archive. Their individual byte counts and raw SHA-256 values were recorded in the separate private supplemental inventory. Together they represent **368,492 bytes**. On November 15, the three unchanged inputs were placed in `.build/representative-book-evidence-20261115-private-supplement.tar.gz` and restored to a clean temporary directory. All three restored byte counts and raw SHA-256 values matched that inventory. The supplemental archive is 36,163 bytes. Its private receipt is `.build/representative-book-evidence-20261115-private-supplement-receipt.json`. Neither artifact is tracked in Git. The original 826-file archive and its receipt remain unchanged.

The next custody decision requires an accountable owner, an approved restricted off-device location, a retention/deletion/access policy, and an independently verified restore covering the baseline plus supplemental evidence. Until those are recorded, the custody state is **locally recoverable, independent custody pending**. The November 15 supplement restore was executed by the same local operator and does not establish independent verification. Public documentation retains only aggregate counts and state. Books, reviewer material, source identities and per-document evidence remain outside Git.
