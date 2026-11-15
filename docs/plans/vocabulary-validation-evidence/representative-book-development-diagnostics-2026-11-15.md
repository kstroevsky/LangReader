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
| B analysis with usable confidence | 39,950 |
| B analysis with insufficient confidence only | 6,180 |
| Usable B analysis with known POS | 39,935 |
| Usable B analysis with unknown POS only | 15 |
| B exact-surface anchor | 39,864 |
| B exact-surface anchor with usable analysis | 35,711 |
| B resolved-lemma anchor | 6,266 |
| B resolved-lemma anchor with usable analysis | 4,239 |

All 46,130 observations report `appleNaturalLanguage` as the provider observation. The new analysis inventory check on those exact matched B records finds 39,950 with `usable` confidence, 6,180 with `insufficient` confidence only, and zero with `unavailable`, empty analyses, missing records, or duplicate records. Among the usable-confidence losses, 39,379 are `unresolved`, 344 `ambiguous`, 219 `resolvedSingle`, and eight `resolvedSplit`, all with `directEvidenceOnly` identity policy. The private `feasibility-confidence-trace-private.json` is a new ignored output derived from the unchanged historical exports. Its existing diagnostics and totals match `feasibility-triage-v3-private.json` exactly after excluding the newly added confidence/POS dimensions and report digest.

Provider observation identifies an analysis source. Usable analysis confidence describes emitted linguistic evidence, while the final assignment reflects reconciliation and identity-policy decisions. The checked-in counts show that many lost assignments had usable B POS evidence, but the available output does not establish the causal reason for direct-only membership or actual runtime provider capability. The private report leaves those claims unestablished. A controlled final-member projection trace remains the next investigation before choosing an algorithmic remedy. The existing 1,469 A and 47,599 B/C absent assignments and the two adverse source dispositions remain in their denominators.

The emitted `anchorKey` distinguishes 39,864 exact-surface anchors from 6,266 resolved-lemma anchors among these losses. Of the 39,864 surface-anchor losses, 35,711 carry usable analysis. The Core reconciler's exact-surface branch deliberately leaves such anchors unresolved even when POS evidence exists, because the anchor has no trustworthy resolved lemma. This identifies an explicit resolution boundary affecting those emitted surface members. It does not identify why each original occurrence remained on a surface anchor, nor explain the 6,266 lost resolved-lemma members. The new ignored private `feasibility-anchor-trace-private.json` reproduces the prior confidence-trace metrics exactly while adding anchor-basis and joint resolution/confidence breakdowns. The next controlled probes should trace lemma-anchor selection/promotion and group support, plus final-member residual assignment under independently known synthetic fixtures.

An additional ignored private `feasibility-lemma-group-trace-private.json` joins each of the **6,266** resolved-lemma losses to all emitted B members sharing its Document-local lexical anchor. It counts each member's unambiguous usable known POS and distinct context fingerprints using the same eligibility criterion as the Core reconciler. The observed groups have the following support and assignment characteristics.

| Emitted B group observation for lost resolved-lemma members | Occurrences |
| --- | ---: |
| `unresolved`, no eligible known-POS context | 1,229 |
| `unresolved`, one distinct eligible context at most | 4,042 |
| `ambiguous`, one distinct eligible context at most | 377 |
| `resolvedSingle`, two or more eligible contexts and an assigned peer | 219 |
| `resolvedSplit`, two or more eligible contexts and an assigned peer | 399 |

Across these 6,266 losses, **4,237** members have one usable known POS and **2,029** have none. The same-anchor group has no assigned peer for 5,648 lost members and an assigned peer for 618. The 618 latter losses are residual members of a resolved group, where member-level eligibility and compatibility with the selected POS require a separate controlled trace. In the 5,648 unresolved or ambiguous cases, observed context support remains below two for any one POS. Context support alone is descriptive because independent attestation, strong-context evidence, and resolution conflicts also affect Core decisions. The added group dimensions leave every prior private-report field unchanged except its recomputed digest. No causal provider-availability claim follows from these observations.

The sampled-text B requested, C requested, and C automatic outputs agree on status/key for all 70,104 eligible occurrences. A separate controlled production complete-Document language fixture passed for known-truth English and German PDF, EPUB, and DOCX sources, including an undetermined short-text control. Source-bound historical-exporter parity passed 24 single-unit mode rows and 16 multi-unit English/German PDF/EPUB mode rows. The multi-unit German PDF emitted two B/C split partitions with matching identities. These controlled tests establish their specific detection and exporter paths. Natural-document C automatic routing, actual provider availability, and independent split correctness remain unverified. The 50-document confirmatory holdout is unopened.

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

The immediate next no-label investigations are a controlled provider-availability probe, residual-member classification using independently known fixture behavior, and a prediction-independent split-opportunity expansion plan. Controlled complete-Document language fixtures and the scoped source-bound parity matrices are already recorded in [the engineering decision](representative-book-engineering-decision-2026-11-15.md). Natural-corpus full-Document automatic C export remains to be exercised. The current sampled frame and certificates should stay frozen. Retain extraction failures and absent status in all comparisons. Release-grade claims still require exact-output producer integrity review, independent ownership and custody, human evaluation, and the registered margins and gates.
