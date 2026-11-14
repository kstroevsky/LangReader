# Representative-book development feasibility follow-up — 2026-11-14

This follow-up extends the [repaired development machine checkpoint](representative-book-development-machine-checkpoint-2026-11-14.md) under the [experiment protocol](representative-book-experiment-plan-v1.md). It uses only the frozen **development** ordinary-occurrence frame, its registered probability design, its validated machine reference, and its repaired scheduled checkpoint exports. The 50-document confirmatory holdout remains unopened. No human gold, reviewer answer, adjudication, or split-event correctness assessment was produced.

The private, reproducible detail is stored under `.build/representative-book-probability-audit-20261114/development/feasibility-private.json`. That report includes document/work-family groupings, so it remains ignored and local. This checked-in note contains aggregates only. Its producer is `scripts/build_representative_book_development_feasibility.py`. The report's canonical `developmentMachineFeasibilitySHA256` is `d662c3a78412290442ea77e63113bf19c76be02fabd36aa94f89984e42f91a85`, and its raw-file SHA-256 is `8353bd58a94045238aeff2c4d0ae72738d7733c53635288e00cda893a3782021`. The previously verified private archive predates this follow-up and has no claim of off-device custody.

## Frozen inputs and accounting

| Input | Canonical identity |
| --- | --- |
| October development source frame | `47e36ff9da76fbcb0269b2d3fefe6d9c16ae0b3b816904921cb12118cb1938d9` |
| October development audit design | `c0114f1dddcbe959dc082e37f34d915561a2396d6c173a34b1728c4fa26835ec` |
| October machine reference | `a73005ba8a8d33d30901042ebf778bd84d0da0458543712e4998ef3780be5ca5` |
| November scheduled-run manifest | `724a100feb3a52ce69a290f656232aeadb976a3602d6d63d9d79b6fdeeadc88d` |
| November pre-output certificate | `eddc7384b4f4c21c58af99466f6c4dc73f5f726f26a66a6f46e300ed6d9d3629` |

The scheduled frame has 20 development sources, 18 with eligible extraction and two with extraction failure. The ordinary-occurrence population contains **70,104 occurrences**. All four run modes have valid accounting. Machine-reference alignment dispositions cover **68,293 exact-unique**, **1,393 multiple analyses**, and **418 boundary mismatches**. These are machine alignment categories with no human correctness interpretation.

## Output transitions and outcome-free limits

The measured status/key changes for the A requested → B requested comparison are as follows.

| Transition | Occurrences |
| --- | ---: |
| Unique → absent | 46,130 |
| Unique → unique | 22,505 |
| Absent → absent | 1,469 |
| Unique key changed, within unique → unique | 3,085 |

The disjoint change categories have pooled equal-work masses of **0.653146 for status changes**, **0.044840 for changed unique lexical keys**, and **0.302014 for identical predictions**. By machine-reference alignment, the 46,130 status changes comprise 45,867 exact-unique alignments, 189 boundary mismatches, and 74 multiple analyses. Machine-reference agreement is a diagnostic proxy and has no gold-label authority.

The registered supportable-yield direction is **right minus left**. When every linguistically feasible gold label is allowed, A requested → B requested has fixed-frame pooled bounds of **[−0.697986, +0.044840]**. This range includes zero and represents a logical feasibility envelope under missing gold, without sampling or reviewer uncertainty. It cannot establish improvement or non-inferiority.

All **70,104** B requested → C automatic occurrence predictions have the same status and lexical key. Their development fixed-frame supportable-yield difference is therefore **exactly zero**, conditional on the validated scheduled outputs. That identity is specific to this sampled-text development comparison and does not measure automatic-routing safety on other documents or operating paths.

## Split-event opportunity

| Scheduled mode | Emitted events | EN / DE | Work families | Documents with events |
| --- | ---: | ---: | ---: | ---: |
| A requested (baseline) | 0 | 0 / 0 | 0 | 0 |
| B requested | 160 | 86 / 74 | 16 | 18 |
| C requested | 160 | 86 / 74 | 16 | 18 |
| C automatic | 160 | 86 / 74 | 16 | 18 |

Each candidate/mode requires at least **250 evaluable actual events**, individually, alongside frozen group/language support, independent event checking and unchanged precision/Wilson thresholds. Even granting that all 160 emitted events in a B/C run become evaluable, each such run lacks **at least 90 additional emitted events**. The 160 events have yet to be checked for valid event membership or adjudicated for precision. Counts cannot be combined across run modes to satisfy an individual run's threshold. A requested is the baseline for this requirement.

## Registered probability design and synthetic sensitivity

The design has 100 draws with replacement, currently 100 distinct first-pass items, 50 per language, with at least 20 independent second-review slots. The frozen simultaneous family contains 24 coefficient/residual cells with Bonferroni per-cell alpha **0.00208333** and zero machine-reference weighting in both registered contrasts. The existing all-zero-residual preflight yields a generic pooled **[−0.2076, +0.2076]** interval. That preflight assumes only planned draw values and does not exploit the known B→C structural equality.

The additional simulation uses invented feasible numerical differences for A→B and the existing exact Clopper–Pearson joint-region implementation. The pooled projections vary with hypothetical correctness assignments.

| Invented scenario | A→B pooled interval | Interval width |
| --- | ---: | ---: |
| Every uncertain occurrence favors A | [−0.8939, −0.1578] | 0.7361 |
| Every uncertain occurrence favors B | [−0.2071, +0.2638] | 0.4709 |
| Deterministically mixed assignments | [−0.6637, +0.0638] | 0.7274 |
| Mixed assignments, some unresolved sampled judgments | [−0.6983, +0.3107] | 1.0089 |

The final simulation leaves 13 draw slots unresolved, comprising 8 German and 5 English slots. These are synthetic missing responses for sensitivity testing only. The corresponding B→C difference is fixed at **[0, 0]** across all scenarios because its outcomes are entirely determined from the validated predictions. None of these hypothetical regions is a realized confidence claim, and reviewer error remains unquantified.

## Human audit and remaining feasibility gates

The registered combined review ceiling is **5,400 active person-seconds**. At least **120 probability judgments** are planned before adjudication or optional diagnostic review, leaving a theoretical average of **45 seconds per judgment** if all other time is ignored. Review-time calibration, adjudication reserve, qualification, independent second-review reliability, and blind-label correctness have not been established. The current pre-output certificate authorizes automated development analysis only.

The next authorized work is to verify the machine-only implementation and retain the private artifact under appropriate local evidence controls. A later genuine human development audit must use qualified independent reviewers, calibrate the bounded time budget, follow the blind first-pass/re-review/adjudication workflow, and seal the label record. Real event evaluability, occurrence outcomes, variance, margins, and support would then determine which claims are feasible. Independent custody and reproducible recovery remain prerequisites for later release evidence. Confirmatory execution stays gated by the protocol's pre-output requirements.

The script reuses the existing development frame, design, reference, run-manifest, and certificate validators. It checks referenced scheduled output hashes and split-event structure. Focused regression tests exercise output-direction semantics, machine-reference groupings, deterministic B→C equality, synthetic intervals, event counts, malformed events, and tampered output files. No production Core or app code was changed.

To reproduce the private feasibility report from the locally retained development inputs, run the following command in the repository root.

```sh
python3 scripts/build_representative_book_development_feasibility.py \
  --frame .build/representative-book-probability-audit-20261009/development/source-frame.json \
  --design .build/representative-book-probability-audit-20261009/development/audit-design.json \
  --reference .build/representative-book-probability-audit-20261009/development/machine-reference.json \
  --scheduled-run-manifest .build/representative-book-probability-audit-20261114/development/scheduled-run-manifest.json \
  --pre-output-certificate .build/representative-book-probability-audit-20261114/development/pre-output-certificate.json \
  --output .build/representative-book-probability-audit-20261114/development/feasibility-private.json
```
