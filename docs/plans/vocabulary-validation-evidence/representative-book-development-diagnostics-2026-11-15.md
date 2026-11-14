# Representative-book development diagnostics — November 15, 2026

This is an **outcome-free, development-only** diagnosis of the November fixed sampled frame. Its underlying per-document detail and source paths remain in ignored private `.build` evidence. It supplies no human gold, confirmatory holdout result, or assertion of linguistic improvement. The historical A/B/C checkpoint commits and the November frozen output certificates remain separately identified in the development machine checkpoint and private scheduled-run manifest. These counts describe those existing outputs, generated with the preceding export harness, rather than a newly rerun corpus after the synthetic parity repair.

## Changed assignments

The private `feasibility-triage-v3-private.json` records 70,104 eligible ordinary-frame occurrences. A requested → B requested changes 49,215 assignments, comprising **46,130 unique → absent** and 3,085 changes of unique lexical key. The fixed-frame outcome-free supportable-yield envelope is **[−0.697986, +0.044840]**. The 46,130 unique → absent observations have the following directly emitted characteristics.

| Characteristic | Recorded count |
| --- | ---: |
| English | 29,302 |
| German | 16,828 |
| EPUB | 26,965 |
| PDF | 19,165 |
| `unresolved` | 45,135 |
| `ambiguous` | 377 |
| `resolvedSingle` | 219 |
| `resolvedSplit` | 399 |
| `directEvidenceOnly` | 46,130 |

All 46,130 observations report `appleNaturalLanguage` as the provider observation. This field identifies the observed provider, **not** successful availability, actual returned analyses, or the causal reason for any absence. The state and policy fields describe emitted output. The private report expressly leaves causal reason and provider availability unestablished. Accordingly, the large unresolved count merits an isolated controlled provider/projection probe before choosing an algorithmic remedy. The existing 1,469 A and 47,599 B/C absent assignments and the two adverse source dispositions remain in their denominators.

The sampled-text B requested, C requested, and C automatic outputs agree on status/key for all 70,104 eligible occurrences. Their routing and semantic-identity claims require separate production Document-language and provider probes. The 50-document confirmatory holdout is unopened.

## Two adverse development PDFs

All 20 development sources remain in the extraction denominator for each of four modes. The scheduled manifest records 18 `validOutput` and two `extractionFailure` sources per mode. All eight failure cells say `no verified frame template supplied`, which is a preparation disposition without an identified low-level extraction error.

On November 15, an independent read-only PDFKit probe opened **only these two development source PDFs**. Both source file sizes and raw SHA-256 values matched their corpus-manifest metadata before inspection. The probe used `PDFDocument(url:)`, iterated every `PDFPage`, and counted UTF-16 characters in `PDFPage.string` without recording any extracted text or paths.

| Development input | PDFKit pages | Pages with nonempty extracted text | Extracted UTF-16 units |
| --- | ---: | ---: | ---: |
| First failed PDF | 1,208 | 0 | 0 |
| Second failed PDF | 319 | 0 | 0 |

This corroborates a concrete PDFKit text-availability gap for the retained source files. Image-only content is a plausible explanation but was not independently established. No OCR was run. The missing verified frame-template disposition remains unchanged. Introducing a different extraction method would require its own reviewed frame and downstream identity versioning. These two sources were not silently omitted or reclassified.

## Split opportunities

The development split-event report has zero A requested events and 160 events in each B requested, C requested and C automatic run, comprising 86 English and 74 German events across 18 documents and 16 work families. No within-run overlap in physical support was reported. All 160 complete event partitions match between B requested, C requested and C automatic. The minimum actual-event requirement is 250 per candidate/mode, so at least **90 additional emitted events** are required per mode even if all existing events become evaluable. Event correctness and conservatively counted precision remain unmeasured without independent gold. These development counts do not certify the sample, the event precision gate, or promotion.

## Engineering decision boundary

The immediate next no-label investigations are a controlled provider-availability and final-member projection trace on small owned fixtures, a true full-Document language probe with independently known truth, and a prediction-independent split-opportunity expansion plan. The current sampled frame and certificates should stay frozen. Retain extraction failures and absent status in all comparisons. Release-grade claims still require exact-output producer integrity review, independent ownership and custody, human evaluation, and the registered margins and gates.
