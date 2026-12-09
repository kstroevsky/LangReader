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

Provider observation identifies an analysis source. Usable analysis confidence describes emitted linguistic evidence, while the final assignment reflects reconciliation and identity-policy decisions. The checked-in counts show that many lost assignments had usable B POS evidence, but the available output does not establish the causal reason for direct-only membership or actual runtime provider capability. The private report leaves those claims unestablished. The controlled provider and final-member probe below exercises the production seams on authored fixtures. The existing 1,469 A and 47,599 B/C absent assignments and the two adverse source dispositions remain in their denominators.

The emitted `anchorKey` distinguishes 39,864 exact-surface anchors from 6,266 resolved-lemma anchors among these losses. Of the 39,864 surface-anchor losses, 35,711 carry usable analysis. The Core reconciler's exact-surface branch deliberately leaves such anchors unresolved even when POS evidence exists, because the anchor has no trustworthy resolved lemma. This identifies an explicit resolution boundary affecting those emitted surface members. The emitted record alone does not reveal the upstream resolver route or explain the 6,266 lost resolved-lemma members. The ignored private `feasibility-anchor-trace-private.json` reproduces the prior confidence-trace metrics exactly while adding anchor-basis and joint resolution/confidence breakdowns. Controlled lemma/POS evidence paths and a separate historical B source replay are documented below.

### Controlled exact-surface-anchor provenance paths

The production index first asks `resolutionProvider` to resolve a token's contextual tagged lemma. A contextual resolution returns immediately, even when the isolated analyzer would produce a different valid lemma. Otherwise a worker-local exact-surface memo is consulted, followed by a validated isolated-lemma attempt. The default `VocabularyLemmaResolver` treats missing, identity, and invalid/non-single-word tagged lemmas as unresolved unless the German deterministic adjective fallback applies. `buildPage` creates a resolved-lemma anchor only after an actual resolved result. POS analysis runs independently and can remain usable for exact-surface anchors.

The deterministic `VocabularyDocumentLemmaIndexXCTests.testExactSurfaceAnchorsDistinguishContextualAndIsolatedLemmaEvidence` exercises nine independently controlled contextual/isolated combinations through the production index and default resolution provider. Contextual nonidentity, isolated nonidentity, and an isolated nonidentity after a contextual identity or invalid result all produce `anchor|en|lemma|walk`. Missing/identity/invalid evidence without successful isolated resolution produces `anchor|en|surface|walking`, even with usable verb evidence. The separate German resolver regression checks attested `-haft` inflection, unattested-base rejection, and the `-schaft` exclusion. The suite is authored fixture evidence, independent of host Apple model availability and without lexical gold.

Inspection of `scripts/export_representative_book_checkpoint_bc.swift` confirms that the historical B records expose the chosen anchor, surface, analysis-lemma/POS/source/confidence, and final assignment. They omit the contextual tagged lemma, isolated tagged lemma, resolver attempt order, memo hit, and raw provider capability at occurrence time. A separate development-only probe now instruments a temporary source archive of historical B revision `ac321721cdd52d966cc859040106feb544a67735` at the index's contextual, memo, isolated and line-wrap resolution paths. It builds with Swift 6 warnings as errors and uses the original B single-worker schedule and `lexicalSummaries` anchor promotion. The Python verifier binds the frozen October development frame `47e36ff9da76fbcb0269b2d3fefe6d9c16ae0b3b816904921cb12118cb1938d9`, November schedule `724a100feb3a52ce69a290f656232aeadb976a3602d6d63d9d79b6fdeeadc88d`, all 20 development source SHA-256 identities, the 18 eligible sampled bundles, and hashed A/B outputs. It requires one matching trace for every physical B occurrence, exact surface and anchor-key replay, UTF-16 span fidelity, and consistent branch observations. Historical line-wrap normalization and the frame's 13 existing context-derivation differences are checked explicitly.

On **macOS 15.7.9, arm64**, the instrumented probe exactly reproduced **73,131** emitted B physical occurrences and their anchor keys across **18 eligible documents**, matched the **70,104** selected frame occurrences, and retained both original extraction failures. The original A→B unique-to-absent count remains **46,130**, comprising **39,864** B exact-surface anchors and **6,266** B resolved-lemma anchors. The exact-surface losses have the following mutually exclusive recorded upstream routes.

| Historical B route for a lost exact-surface anchor | Occurrences | Observed state |
| --- | ---: | --- |
| `isolatedFallback` | 15,299 | Contextual resolution unresolved, isolated resolution attempted and unresolved |
| `memoHit` | 24,565 | Contextual resolution unresolved, previously cached surface resolution returned unresolved |
| `contextualResolved` or `lineWrap` | 0 | No losses in these branches |

Among the isolated attempts, **13,655** had an isolated tagged lemma and **1,644** had none. Among memo hits, **23,653** had a contextual tagged lemma and **912** had none. The route totals partition into English **9,083 isolated / 17,477 memo** and German **6,216 isolated / 7,088 memo**. By format they partition into EPUB **9,007 isolated / 14,310 memo** and PDF **6,292 isolated / 10,255 memo**.

An additional complete-trace check reconstructs historical B's single-worker, cross-unit surface memo, requiring every memo hit to have an earlier isolated-fallback seed with the same surface and exact cached resolution. All **24,565** selected memo hits passed that origin check with an **unresolved** seed. The tagged-lemma observations for the lost exact-surface anchors fall into these recorded-text categories.

| Historical B route | Tag matches surface | Tag missing | Tag is not a single word | Total |
| --- | ---: | ---: | ---: | ---: |
| `isolatedFallback`, isolated tag | 13,654 | 1,644 | 1 | 15,299 |
| `memoHit`, contextual tag | 23,652 | 912 | 1 | 24,565 |
| **Total** | **37,306** | **2,556** | **2** | **39,864** |

For every selected memo hit, the earlier isolated seed's tag category agrees with the current contextual tag category, including the **23,652** matching-surface tags, **912** missing tags and **one** non-single-word tag. The categories compare recorded text after NFC and Unicode lowercasing and apply the archived word-token shape. They are observations of output form, without independent linguistic truth or proof of why the Apple provider supplied the tag. The complete-trace check validates recorded cache reuse and the selected-loss account. It does not establish the correctness of alternative lemmas, the historical model revision or whether a different provider runtime would resolve these anchors.

All detailed per-document routes and source identities remain in ignored `.build` files. The private report binds the instrumented executable, instrumentation source, Swift runner and Python verifier by SHA-256, along with the frozen frame and schedule digests. Fourteen source-free synthetic regressions exercise physical membership and anchor fidelity, source drift, surrogate-pair boundaries, historical dash/whitespace line wraps, branch consistency, memo-origin integrity, tag-form classification and redacted aggregation. Historical checkpoint source, outputs, and certificates remain unchanged. This replay measures development inputs on the current host, and supplies no human correctness labels or historical machine model revision.

An additional ignored private `feasibility-lemma-group-trace-private.json` joins each of the **6,266** resolved-lemma losses to all emitted B members sharing its Document-local lexical anchor. It counts each member's unambiguous usable known POS and distinct context fingerprints using the same eligibility criterion as the Core reconciler. The observed groups have the following support and assignment characteristics.

| Emitted B group observation for lost resolved-lemma members | Occurrences |
| --- | ---: |
| `unresolved`, no eligible known-POS context | 1,229 |
| `unresolved`, one distinct eligible context at most | 4,042 |
| `ambiguous`, one distinct eligible context at most | 377 |
| `resolvedSingle`, two or more eligible contexts and an assigned peer | 219 |
| `resolvedSplit`, two or more eligible contexts and an assigned peer | 399 |

Across these 6,266 losses, **4,237** members have one usable known POS and **2,029** have none. The same-anchor group has no assigned peer for 5,648 lost members and an assigned peer for 618. In the 5,648 unresolved or ambiguous cases, observed context support remains below two for any one POS. Context support alone is descriptive because independent attestation, strong-context evidence, and resolution conflicts also affect Core decisions. The added group dimensions leave every prior private-report field unchanged except its recomputed digest. No causal provider-availability claim follows from these observations.

The ignored private `feasibility-residual-child-trace-private.json` further joins each of the **618** lost members in resolved groups to the POS identities of assigned same-anchor peers, checking each emitted lexical key's language and lemma against the anchor. The classifications reconcile exactly to the 219 resolved-single and 399 resolved-split residual observations.

| B resolved-group loss and emitted member evidence | Residual occurrences |
| --- | ---: |
| `resolvedSingle`, one usable known POS outside the selected child | 219 |
| `resolvedSplit`, no usable known POS | 391 |
| `resolvedSplit`, one usable known POS outside the selected children | 8 |
| **Total resolved-group residuals** | **618** |

No lost member in these resolved groups had conflicting multiple usable known POS, and none had a single usable known POS matching an assigned child. Core's reconciler allows a resolved-single member without a usable POS to inherit the sole child, but leaves an incompatible known-POS member residual. Its resolved-split branch leaves members without a uniquely usable POS or with POS outside the selected children residual. The remaining 5,648 lemma losses have no assigned child (5,271 `unresolved` and 377 `ambiguous`). The new dimension is observational, checks the exact recorded B identities, and preserves every preexisting private-report dimension and total apart from the report digest. Why the historical provider produced the missing or incompatible member evidence still requires source-bound investigation.

The extended instrumented historical B replay separately captured the original `NLTagger` lexical-class hypotheses and the complete Core morphological analysis list for every frozen B physical occurrence. It retained the same **18/18 eligible documents**, **73,131 B physical occurrences**, **70,104 frame occurrences**, **39,864 lost surface anchors**, **6,266 lost resolved-lemma anchors**, and both adverse extraction failures. Each captured analysis exactly matched the frozen exported analysis projection, and the independently checked historical POS policy reproduced the emitted confidence and POS classifications from the raw hypotheses. That policy orders hypotheses by descending score then tag, retains at most two, and requires a leading score of at least **0.65** and a margin of at least **0.20** for usable confidence. The private schema-v2 POS report preserves every previous schema-v1 aggregate field and count.

| Source-bound B POS observation for lost resolved-lemma anchors | Occurrences |
| --- | ---: |
| Leading provider score below 0.65 | 2,027 |
| Leading score passes both thresholds, known POS | 4,237 |
| Leading score passes both thresholds, unknown POS | 2 |
| Missing provider hypotheses or insufficient top-two margin alone | 0 |
| **Total lost resolved-lemma members** | **6,266** |

The score observations also reconcile with emitted group assignments. All **391** `resolvedSplit` losses without a usable known POS have leading scores below 0.65. All **227** lost members with POS incompatible with a resolved group's assigned child or children have usable known POS (219 `resolvedSingle` and eight `resolvedSplit`). The **5,648** `unresolved` or `ambiguous` losses without an assigned child comprise **4,010** members with usable known POS, **1,636** with below-threshold leading scores, and **two** with usable unknown POS. These observations identify the actual archived B analysis inputs and confidence decisions at each loss. They do not establish why the Apple provider selected its tags or scores, whether an alternate tag would be linguistically correct, or whether independently judged evidence would support different group membership. Detailed scores and per-document records remain in ignored private `.build` evidence.

## Controlled E03 provider and final-member probe

`VocabularyE03ProviderProbeXCTests` runs the production `AppleVocabularyLinguisticCapabilities.probe`, the injected-capability language catalog, the Apple analyzer, `VocabularyDocumentLemmaIndex`, and its default lexical reconciler on authored English and German text. It exercises no linguistic tag schemes and host-reported schemes, plus lemma-only and lexical-class-only configurations when the corresponding schemes are available on the host. The test checks token source ranges, occurrence conservation, direct-only degradation when a required scheme is missing, and full-inference projection when a resolved-lemma group has at least two compatible usable POS observations in distinct contexts. The sparse fixture includes a non-BMP character to cover UTF-16 source mapping. This test emits only authored-fixture counts, scheme names, and a runtime signature.

The tested **macOS 15.7.9** host reported `Language`, `Lemma`, `LexicalClass`, `NameType`, `NameTypeOrLexicalClass`, `Script`, and `TokenType` for both languages. The adapter signature was `apple-natural-language-adapter-v2`, with model revision unknown. The following counts are final projected members in the **host-reported** configuration, rather than a language-quality assessment.

| Authored fixture | Tokens / indexed occurrences | Resolved-lemma members | Usable-POS members | `fullInference` members (groups) | `directEvidenceOnly` members | Residual members |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| English, sparse | 10 | 3 | 10 | 0 (0) | 10 | 0 |
| German, sparse | 10 | 3 | 6 | 0 (0) | 10 | 0 |
| English, repeated independent contexts | 16 | 4 | 16 | 3 (1) | 13 | 0 |
| German, repeated independent contexts | 17 | 7 | 15 | 5 (2) | 12 | 0 |

In both sparse fixtures, the provider emitted lemma and POS evidence but none of the resolved-lemma anchors had sufficient corroborated same-POS context support for a full-inference group. In the repeated-context fixtures, one English and two German anchors met the default two-occurrence/two-context single-resolution rule and produced the indicated resolved members. With **no schemes**, all members remained direct-only (9/9 sparse and 16/17 repeated English/German). With **lemma-only** or **lexical-only**, every member remained direct-only in both languages and fixtures. Token counts differ between configurations because the selected analyzer/tokenizer path differs. The probe asserts conservation against each configuration's own token inventory.

The measured Apple provider, lemma, POS and final-member evidence paths are distinct observations. Scheme availability on one host cannot establish availability or output quality for the historical corpus's runtime. The authored fixtures contain no independent linguistic gold or conflicting POS residual members. Existing deterministic Core `VocabularyDocumentLemmaIndexXCTests` cover resolved-single and resolved-split residual projections. The **618** historical resolved-group residual losses have an emitted-evidence classification above. The **39,864** surface-anchor losses now have historical B resolution-route provenance under the source-replay fidelity constraints. The cause and linguistic correctness of those unresolved outcomes remain open before proposing any production policy change.

The sampled-text B requested, C requested, and C automatic outputs agree on status/key for all 70,104 eligible occurrences. A separate controlled production complete-Document language fixture passed for known-truth English and German PDF, EPUB, and DOCX sources, including an undetermined short-text control. Source-bound historical-exporter parity passed 24 single-unit mode rows and 16 multi-unit English/German PDF/EPUB mode rows. The multi-unit German PDF emitted two B/C split partitions with matching identities. These controlled tests establish their specific detection and exporter paths. Natural-document C automatic routing, actual provider availability, and independent split correctness remain unverified. The 50-document confirmatory holdout is unopened.

### Natural development-source language-routing diagnosis

The development-only `scripts/probe_representative_book_natural_language_routing.py` validates the 20-document frozen development frame against source, generation, schedule and bundle metadata before extraction. It SHA-256-checks every source, each eligible sampled bundle and its sampled-text payload, and the matching historical C automatic output. Its Swift companion uses PDFKit page text or `WebDocumentLoader` EPUB plain text and calls the production `VocabularyLanguageDetector.resolution` with `AppleVocabularyLanguageRecognizer` on both the complete-document input and the unchanged frozen sampled-text input. Detailed per-document observations and source identities remain under ignored private `.build`.

On **macOS 15.7.9, arm64**, the 18 eligible inputs completed. The two original English PDF extraction failures stayed in the 20-document denominator without a substitute text extractor. Among eligible documents, **16/18** complete-document and sampled-text detections agreed, and **2/18** differed. The four eligible English PDFs, four German PDFs, four German EPUBs and four of six English EPUBs agreed. Both disagreements were English-declared EPUBs whose frozen samples and historical C automatic outputs resolved English, while complete-document input resolved Italian for one and Danish for the other. There were no abstentions, new extraction failures, or current-host historical-C-versus-frozen-sample decision differences.

The two discordant extracted EPUB texts each contained more than 300,000 characters. Auxiliary middle- and end-region probes, each using a bounded 8,000-character window from that same extracted text, resolved English for **both** documents. The current Web preparation path supplies one complete plain-text unit to the detector, whose sample is capped at 8,000 characters. The observed pattern is consistent with front-matter influence on that bounded prefix. It does not establish the actual document languages independently, explain the provider's internal classification, or measure a live UI preparation result. No extraction, routing, sample policy, frozen output or production behavior was changed. A production route change would need an independently reviewed source-bound correctness and regression assessment.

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

The next no-label investigations are independently grounded explanations of the archived provider's tags and scores for the unresolved surface-anchor outcomes and the 6,266 resolved-lemma residuals, plus prediction-independent split-opportunity expansion. The source-bound replay now records B's lexical-class hypotheses and exact confidence decisions for all lost resolved-lemma members. Controlled complete-Document language fixtures and scoped source-bound parity matrices are recorded in [the engineering decision](representative-book-engineering-decision-2026-11-15.md). Natural-corpus full-Document automatic C export remains to be exercised. The current sampled frame and certificates should stay frozen. Retain extraction failures and absent status in all comparisons. Release-grade claims still require exact-output producer integrity review, independent ownership and custody, human evaluation, and the registered margins and gates.
