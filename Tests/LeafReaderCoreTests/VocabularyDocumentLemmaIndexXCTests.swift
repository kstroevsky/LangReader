import Foundation
import XCTest
import LeafReaderCore

final class VocabularyDocumentLemmaIndexXCTests: XCTestCase {
    private static let englishLemmaFixture = VocabularyLinguisticAnalyzerFactory {
        VocabularyDocumentLemmaFixtureAnalyzer(lemmas: [
            "develop": "develop",
            "developed": "develop",
            "developing": "develop",
            "development": "development",
            "tools": "tool",
            "tool": "tool",
            "vocabulary": "vocabulary"
        ])
    }

    func testPartOfSpeechConfidencePolicyPreservesProductionThresholds() {
        XCTAssertEqual(
            VocabularyPartOfSpeechConfidencePolicy.classify(hypotheses: ["Noun": 0.80, "Verb": 0.20]),
            .noun
        )
        XCTAssertEqual(
            VocabularyPartOfSpeechConfidencePolicy.classify(hypotheses: ["Noun": 0.64, "Verb": 0.10]),
            .unknown
        )
        XCTAssertEqual(
            VocabularyPartOfSpeechConfidencePolicy.classify(hypotheses: ["Noun": 0.70, "Verb": 0.51]),
            .unknown
        )
        XCTAssertEqual(
            VocabularyPartOfSpeechConfidencePolicy.classify(hypotheses: ["OtherWord": 1.0]),
            .unknown,
            "Apple OtherWord means the lexical model supplied no supported POS evidence"
        )
        XCTAssertEqual(
            VocabularyPartOfSpeechConfidencePolicy.classify(hypotheses: ["Classifier": 1.0]),
            .other,
            "other explicitly unsupported lexical classes remain the .other bucket"
        )
    }

    func testUnknownPOSReconciliationRequiresExactlyOneConfidentClass() {
        let noun = VocabularyLexicalItemID(language: "en", lemma: "record", partOfSpeech: .noun)
        let verb = VocabularyLexicalItemID(language: "en", lemma: "record", partOfSpeech: .verb)
        let unknown = VocabularyLexicalItemID(language: "en", lemma: "record", partOfSpeech: .unknown)

        XCTAssertEqual(
            VocabularyPartOfSpeechReconciliationPolicy.soleConfidentPartByLemma([noun, unknown])["record"],
            .noun
        )
        XCTAssertEqual(
            VocabularyPartOfSpeechReconciliationPolicy.soleConfidentPartByLemma([verb, unknown])["record"],
            .verb
        )
        XCTAssertNil(
            VocabularyPartOfSpeechReconciliationPolicy.soleConfidentPartByLemma([noun, verb, unknown])["record"]
        )
        XCTAssertNil(
            VocabularyPartOfSpeechReconciliationPolicy.soleConfidentPartByLemma([unknown])["record"]
        )
    }
    func testPrioritySliceSeedsCompleteIndexWithoutChangingMatches() throws {
        let pages = [
            "Er ist gestern nach Hause gegangen. Wir gehen heute wieder.",
            "Sie ging langsam; ein gegan-\ngener Weg war lang.",
            "Für den Er-\nfolg folgen wir dem Plan. Das Gehen fällt leicht.",
            "Die E-Mail und die E-\nMail kamen an.",
            ""
        ]
        let priorityPageIndexes = VocabularyIndexPriorityPlanner.pageIndexes(
            pageCount: pages.count,
            currentPageIndex: 2,
            visiblePageIndexes: [2, 3, 3, -1, pages.count],
            neighborRadius: 1
        )
        XCTAssertEqual(priorityPageIndexes, [2, 3, 1, 4])

        let baseline = try XCTUnwrap(VocabularyDocumentLemmaIndex(texts: pages, language: .german))
        let priority = try XCTUnwrap(VocabularyDocumentLemmaIndex(
            texts: priorityPageIndexes.map { pages[$0] },
            language: .german
        ))
        let seeded = try XCTUnwrap(VocabularyDocumentLemmaIndex(
            texts: pages,
            language: .german,
            seed: VocabularyDocumentLemmaIndexSeed(
                pageIndexes: priorityPageIndexes,
                index: priority
            )
        ))

        XCTAssertEqual(seeded.reusedPageCount, priorityPageIndexes.count)
        for (lemma, selectedForm) in [
            ("gehen", "gegangen"),
            ("gehen", "ging"),
            ("E-Mail", "E-Mail")
        ] {
            XCTAssertEqual(
                seeded.matches(lemma: lemma, selectedForm: selectedForm),
                baseline.matches(lemma: lemma, selectedForm: selectedForm)
            )
        }

        let lexicalFingerprint: ([VocabularyDocumentLemmaSummary]) -> [String] = { summaries in
            summaries.map {
                [
                    $0.canonicalKey,
                    $0.resolutionState.rawValue,
                    $0.assessmentPolicy.rawValue,
                    String($0.occurrenceCount)
                ].joined(separator: "|")
            }
        }
        let baselineLexical = lexicalFingerprint(baseline.lexicalSummaries())
        XCTAssertEqual(lexicalFingerprint(seeded.lexicalSummaries()), baselineLexical)
        XCTAssertEqual(lexicalFingerprint(baseline.lexicalSummaries()), baselineLexical)
    }

    func testPrioritySeedIsRejectedWhenLinguisticSemanticsChange() throws {
        let pages = ["Wir gehen heute.", "Sie ging gestern."]
        let priorityIdentity = VocabularyLinguisticCacheIdentity(
            language: .german,
            languageProfileVersion: "de-profile-v1",
            linguisticRuntimeSignature: "runtime-a"
        )
        let fullIdentity = VocabularyLinguisticCacheIdentity(
            language: .german,
            languageProfileVersion: "de-profile-v2",
            linguisticRuntimeSignature: "runtime-b"
        )
        let priority = try XCTUnwrap(VocabularyDocumentLemmaIndex(
            texts: [pages[0]],
            language: .german,
            semanticIdentity: priorityIdentity
        ))
        let full = try XCTUnwrap(VocabularyDocumentLemmaIndex(
            texts: pages,
            language: .german,
            seed: VocabularyDocumentLemmaIndexSeed(pageIndexes: [0], index: priority),
            semanticIdentity: fullIdentity
        ))

        XCTAssertEqual(full.reusedPageCount, 0)
    }

    func testCancelledPriorityIndexDoesNotReturnPartialState() {
        XCTAssertNil(VocabularyDocumentLemmaIndex(
            texts: ["gehen", "ging"],
            language: .german,
            isCancelled: { true }
        ))
    }

    func testGroupedLookupIgnoresLargeIrrelevantVocabularyWithoutLosingAliases() throws {
        let index = try XCTUnwrap(VocabularyDocumentLemmaIndex(
            texts: ["Wir gehen heute. Sie gehen morgen."],
            language: .german
        ))
        var groups = Dictionary(uniqueKeysWithValues: (0..<2_000).map {
            ("missing-\($0)", "missing-\($0)")
        })
        groups["gehen"] = "gehen"
        groups["alias"] = "gehen"

        let result = try XCTUnwrap(index.matches(lemmasByKey: groups).first)
        XCTAssertEqual(result["gehen"]?.count, 2)
        XCTAssertEqual(result["alias"]?.count, 2)
        XCTAssertEqual(result.keys.sorted(), ["alias", "gehen"])
    }

    func testSingleTokenPostingsPreserveLegacyScannerResults() throws {
        let pages = [
            "Er ist gegangen. Wir gehen heute. Das Gehen fällt leicht.",
            "Sie ging langsam; ein gegan-\ngener Weg war lang.",
            "Die E-Mail und die E-\nMail kamen an."
        ]
        let index = try XCTUnwrap(VocabularyDocumentLemmaIndex(texts: pages, language: .german))

        for (lemma, selectedForm) in [
            ("gehen", "gegangen"),
            ("gehen", "ging"),
            ("E-Mail", "E-Mail")
        ] {
            XCTAssertEqual(
                index.matches(lemma: lemma, selectedForm: selectedForm),
                VocabularyLemmaOccurrenceMatcher.matches(
                    lemma: lemma,
                    selectedForm: selectedForm,
                    inTexts: pages,
                    language: .german
                )
            )
        }
    }

    func testGroupedLookupReturnsNoPartialResultAfterCancellation() throws {
        let index = try XCTUnwrap(VocabularyDocumentLemmaIndex(
            texts: Array(repeating: "Wir gehen heute.", count: 20),
            language: .german
        ))
        var checks = 0
        let result = index.matches(lemmasByKey: ["gehen": "gehen"]) {
            checks += 1
            return checks > 3
        }

        XCTAssertNil(result)
        XCTAssertLessThanOrEqual(checks, 4)
    }

    func testInventorySummariesCollapseInflectionsButKeepDerivationsSeparate() throws {
        let index = try XCTUnwrap(VocabularyDocumentLemmaIndex(
            texts: ["They develop tools. She developed one while developing another. Development continues."],
            language: .english,
            analyzerFactory: Self.englishLemmaFixture
        ))

        let summaries = index.lemmaSummaries()
        let develop = try XCTUnwrap(summaries.first { $0.lemmaKey == "develop" })
        XCTAssertEqual(develop.occurrenceCount, 3)
        XCTAssertEqual(Dictionary(uniqueKeysWithValues: develop.observedForms.map { ($0.surface.lowercased(), $0.occurrenceCount) }), [
            "develop": 1,
            "developed": 1,
            "developing": 1
        ])
        XCTAssertEqual(summaries.first { $0.lemmaKey == "development" }?.occurrenceCount, 1)
    }

    func testReconciledSummariesCreateSplitOnlyFromCorroboratedContexts() throws {
        let index = try XCTUnwrap(VocabularyDocumentLemmaIndex(
            texts: [
                "noun-one record remains",
                "noun-two record survives",
                "verb-one record this",
                "verb-two record that"
            ],
            language: .english,
            maximumWorkerCount: 1,
            resolutionProvider: { surface, _, _ in
                surface == "record"
                    ? .resolved(lemma: "record", source: .naturalLanguage)
                    : .unresolved(surface: surface)
            },
            analysisProvider: { request in
                guard request.surface == "record" else { return [] }
                let part: VocabularyPartOfSpeech = request.context.contains("noun-") ? .noun : .verb
                return [VocabularyMorphologicalAnalysis(
                    lemma: "record",
                    partOfSpeech: part,
                    source: .validationFixture,
                    rawScore: 1,
                    confidence: .usable
                )]
            }
        ))

        let record = index.lexicalSummaries().filter { $0.lemmaKey == "record" }
        XCTAssertEqual(record.count, 2)
        XCTAssertEqual(Set(record.map(\.partOfSpeech)), [.noun, .verb])
        XCTAssertTrue(record.allSatisfy { $0.resolutionState == .resolvedSplit })
        XCTAssertTrue(record.allSatisfy { $0.assessmentPolicy == .fullInference })
        XCTAssertEqual(record.map(\.occurrenceCount).sorted(), [2, 2])
    }

    func testLexicalOccurrenceAnalysesExposeTheSameImmutableEvidenceUsedByReconciliation() throws {
        let texts = [
            "noun-one record remains",
            "noun-two record survives",
            "verb-one record this",
            "verb-two record that"
        ]
        let index = try XCTUnwrap(VocabularyDocumentLemmaIndex(
            texts: texts,
            language: .english,
            maximumWorkerCount: 1,
            resolutionProvider: { surface, _, _ in
                surface == "record"
                    ? .resolved(lemma: "record", source: .naturalLanguage)
                    : .unresolved(surface: surface)
            },
            analysisProvider: { request in
                guard request.surface == "record" else { return [] }
                let part: VocabularyPartOfSpeech = request.context.contains("noun-") ? .noun : .verb
                return [VocabularyMorphologicalAnalysis(
                    lemma: "record",
                    partOfSpeech: part,
                    source: .validationFixture,
                    rawScore: 1,
                    confidence: .usable
                )]
            }
        ))

        let observations = index.lexicalOccurrenceAnalyses()
            .filter { $0.anchor.resolvedLemma == "record" }
            .sorted { $0.sourceRange.unitIndex < $1.sourceRange.unitIndex }
        XCTAssertEqual(observations.count, 4)
        XCTAssertEqual(observations.map(\.surface), ["record", "record", "record", "record"])
        XCTAssertEqual(observations.map { $0.sourceRange.unitIndex }, [0, 1, 2, 3])
        XCTAssertEqual(
            observations.map { $0.sourceRange.utf16Location },
            texts.map { ($0 as NSString).range(of: "record").location }
        )
        XCTAssertEqual(
            observations.map { $0.analyses.first?.partOfSpeech },
            [.noun, .noun, .verb, .verb]
        )

        let summaries = index.lexicalSummaries().filter { $0.lemmaKey == "record" }
        XCTAssertEqual(Set(summaries.map(\.partOfSpeech)), [.noun, .verb])
        XCTAssertEqual(summaries.reduce(0) { $0 + $1.occurrenceCount }, observations.count)
        XCTAssertEqual(index.lexicalOccurrenceAnalyses(), index.lexicalOccurrenceAnalyses())
    }

    func testExactSurfaceAnchorsDistinguishContextualAndIsolatedLemmaEvidence() throws {
        let cases: [(name: String, contextual: String?, isolated: String?, anchor: String)] = [
            ("contextual inflection", "walk", nil, "anchor|en|lemma|walk"),
            ("contextual priority over isolated result", "walk", "waltz", "anchor|en|lemma|walk"),
            ("isolated inflection", nil, "walk", "anchor|en|lemma|walk"),
            ("contextual identity with isolated inflection", "walking", "walk", "anchor|en|lemma|walk"),
            ("contextual identity", "walking", nil, "anchor|en|surface|walking"),
            ("isolated identity", nil, "walking", "anchor|en|surface|walking"),
            ("both unavailable", nil, nil, "anchor|en|surface|walking"),
            ("invalid contextual lemma", "walk away", nil, "anchor|en|surface|walking"),
            ("invalid contextual with isolated inflection", "walk away", "walk", "anchor|en|lemma|walk"),
        ]

        for testCase in cases {
            let contextual = testCase.contextual.map { ["walking": $0] } ?? [:]
            let isolated = testCase.isolated.map { ["walking": $0] } ?? [:]
            let index = try XCTUnwrap(VocabularyDocumentLemmaIndex(
                texts: ["walking"],
                language: .english,
                maximumWorkerCount: 1,
                analyzerFactory: VocabularyLinguisticAnalyzerFactory {
                    VocabularyDocumentLemmaFixtureAnalyzer(
                        lemmas: contextual,
                        isolatedLemmas: isolated
                    )
                },
                analysisProvider: { request in
                    [VocabularyMorphologicalAnalysis(
                        lemma: request.lemma,
                        partOfSpeech: .verb,
                        source: .validationFixture,
                        confidence: .usable
                    )]
                }
            ), testCase.name)
            let occurrence = try XCTUnwrap(index.lexicalOccurrenceAnalyses().first, testCase.name)
            XCTAssertEqual(index.lexicalOccurrenceAnalyses().count, 1, testCase.name)
            XCTAssertEqual(occurrence.anchor.canonicalKey, testCase.anchor, testCase.name)
            XCTAssertEqual(occurrence.analyses.first?.partOfSpeech, .verb, testCase.name)
            XCTAssertEqual(occurrence.analyses.first?.confidence, .usable, testCase.name)
            XCTAssertEqual(
                occurrence.analyses.first?.lemma,
                testCase.anchor.contains("|lemma|") ? "walk" : "walking",
                testCase.name
            )
        }
    }

    func testGermanAdjectiveFallbackRequiresAttestedBaseAndExcludesSchaft() {
        func resolution(_ surface: String, known: String) -> VocabularyLemmaResolution {
            VocabularyLemmaResolver.resolution(
                for: surface,
                taggedLemma: nil,
                language: .german,
                isKnownGermanWord: { $0 == known }
            )
        }

        XCTAssertEqual(
            resolution("märchenhaften", known: "märchenhaft"),
            .resolved(lemma: "märchenhaft", source: .deterministicGermanAdjectiveMorphology)
        )
        XCTAssertEqual(
            resolution("märchenhaften", known: "other"),
            .unresolved(surface: "märchenhaften")
        )
        XCTAssertEqual(
            resolution("wissenschaften", known: "wissenschaft"),
            .unresolved(surface: "wissenschaften")
        )
    }

    func testReconciledSummariesKeepOneOffConflictAsDirectEvidenceResidual() throws {
        let index = try XCTUnwrap(VocabularyDocumentLemmaIndex(
            texts: [
                "noun-one record remains",
                "noun-two record survives",
                "noun-three record persists",
                "verb-one record this"
            ],
            language: .english,
            maximumWorkerCount: 1,
            resolutionProvider: { surface, _, _ in
                surface == "record"
                    ? .resolved(lemma: "record", source: .naturalLanguage)
                    : .unresolved(surface: surface)
            },
            analysisProvider: { request in
                guard request.surface == "record" else { return [] }
                let part: VocabularyPartOfSpeech = request.context.contains("verb-") ? .verb : .noun
                return [VocabularyMorphologicalAnalysis(
                    lemma: "record",
                    partOfSpeech: part,
                    source: .validationFixture,
                    rawScore: 1,
                    confidence: .usable
                )]
            }
        ))

        let record = index.lexicalSummaries().filter { $0.lemmaKey == "record" }
        let noun = try XCTUnwrap(record.first { $0.partOfSpeech == .noun })
        let residual = try XCTUnwrap(record.first { $0.assessmentPolicy == .directEvidenceOnly })
        XCTAssertEqual(noun.occurrenceCount, 3)
        XCTAssertEqual(noun.resolutionState, .resolvedSingle)
        XCTAssertEqual(residual.occurrenceCount, 1)
        XCTAssertEqual(residual.partOfSpeech, .unknown)
        XCTAssertTrue(residual.canonicalKey.contains("|residual|direct|"))
    }

    func testResolvedSingleProjectionInheritsMissingAndInsufficientEvidenceButRetainsKnownConflict() throws {
        let index = try XCTUnwrap(VocabularyDocumentLemmaIndex(
            texts: [
                "noun-first record remains",
                "noun-second record survives",
                "bare record here",
                "weak record appears",
                "conflict record persists",
                "mixed record continues"
            ],
            language: .english,
            maximumWorkerCount: 1,
            resolutionProvider: { surface, _, _ in
                surface == "record"
                    ? .resolved(lemma: "record", source: .naturalLanguage)
                    : .unresolved(surface: surface)
            },
            analysisProvider: { request in
                guard request.surface == "record" else { return [] }
                let noun = VocabularyMorphologicalAnalysis(
                    lemma: "record", partOfSpeech: .noun,
                    source: .validationFixture, confidence: .usable
                )
                let verb = VocabularyMorphologicalAnalysis(
                    lemma: "record", partOfSpeech: .verb,
                    source: .validationFixture, confidence: .usable
                )
                if request.context.contains("noun-") { return [noun] }
                if request.context.contains("weak") {
                    return [VocabularyMorphologicalAnalysis(
                        lemma: "record", partOfSpeech: .noun,
                        source: .validationFixture, confidence: .insufficient
                    )]
                }
                if request.context.contains("conflict") { return [verb] }
                if request.context.contains("mixed") { return [noun, verb] }
                return []
            }
        ))

        let records = index.lexicalSummaries().filter { $0.lemmaKey == "record" }
        let noun = try XCTUnwrap(records.first { $0.assessmentPolicy == .fullInference })
        let residual = try XCTUnwrap(records.first { $0.assessmentPolicy == .directEvidenceOnly })
        let anchor = VocabularyLexicalAnchorID(language: "en", basis: .resolvedLemma("record"))
        XCTAssertEqual(records.count, 2)
        XCTAssertEqual(noun.canonicalKey, "en|record|noun|")
        XCTAssertEqual(noun.resolutionState, .resolvedSingle)
        XCTAssertEqual(noun.occurrenceCount, 5)
        XCTAssertEqual(residual.resolutionState, .resolvedSingle)
        XCTAssertEqual(residual.occurrenceCount, 1)
        XCTAssertEqual(residual.canonicalKey, anchor.canonicalKey + "|residual|direct|4")
        XCTAssertEqual(residual.representativeRange.unitIndex, 4)
        XCTAssertEqual(noun.reconciliationDiagnostics?.residualOccurrenceCount, 1)
    }

    func testResolvedSplitProjectionKeepsUnsupportedAndAmbiguousPOSAsSeparateResiduals() throws {
        let index = try XCTUnwrap(VocabularyDocumentLemmaIndex(
            texts: [
                "noun-one record remains",
                "noun-two record survives",
                "verb-one record this",
                "verb-two record that",
                "bare record here",
                "adjective-only record now",
                "mixed record again"
            ],
            language: .english,
            maximumWorkerCount: 1,
            resolutionProvider: { surface, _, _ in
                surface == "record"
                    ? .resolved(lemma: "record", source: .naturalLanguage)
                    : .unresolved(surface: surface)
            },
            analysisProvider: { request in
                guard request.surface == "record" else { return [] }
                let part: VocabularyPartOfSpeech
                if request.context.contains("mixed") {
                    return [.init(lemma: "record", partOfSpeech: .noun,
                                  source: .validationFixture, confidence: .usable),
                            .init(lemma: "record", partOfSpeech: .verb,
                                  source: .validationFixture, confidence: .usable)]
                }
                if request.context.contains("noun-") { part = .noun }
                else if request.context.contains("verb-") { part = .verb }
                else if request.context.contains("adjective-") { part = .adjective }
                else { return [] }
                return [VocabularyMorphologicalAnalysis(
                    lemma: "record", partOfSpeech: part,
                    source: .validationFixture, confidence: .usable
                )]
            }
        ))

        let records = index.lexicalSummaries().filter { $0.lemmaKey == "record" }
        let children = records.filter { $0.assessmentPolicy == .fullInference }
        let residuals = records.filter { $0.assessmentPolicy == .directEvidenceOnly }
        let anchor = VocabularyLexicalAnchorID(language: "en", basis: .resolvedLemma("record"))
        XCTAssertEqual(children.count, 2)
        XCTAssertEqual(Set(children.map(\.canonicalKey)), ["en|record|noun|", "en|record|verb|"])
        XCTAssertTrue(children.allSatisfy {
            $0.resolutionState == .resolvedSplit && $0.occurrenceCount == 2
        })
        XCTAssertEqual(residuals.count, 3)
        XCTAssertEqual(Set(residuals.map(\.canonicalKey)), Set((4...6).map {
            anchor.canonicalKey + "|residual|direct|\($0)"
        }))
        XCTAssertEqual(Set(residuals.map(\.representativeRange.unitIndex)), [4, 5, 6])
        XCTAssertTrue(residuals.allSatisfy {
            $0.resolutionState == .resolvedSplit && $0.occurrenceCount == 1
        })
        XCTAssertTrue(records.allSatisfy { $0.reconciliationDiagnostics?.residualOccurrenceCount == 3 })
    }

    func testAmbiguousAnchorCreatesOccurrenceScopedDirectEvidenceUnits() throws {
        let index = try XCTUnwrap(VocabularyDocumentLemmaIndex(
            texts: [
                "noun-one record remains",
                "verb-one record this"
            ],
            language: .english,
            maximumWorkerCount: 1,
            resolutionProvider: { surface, _, _ in
                surface == "record"
                    ? .resolved(lemma: "record", source: .naturalLanguage)
                    : .unresolved(surface: surface)
            },
            analysisProvider: { request in
                guard request.surface == "record" else { return [] }
                let part: VocabularyPartOfSpeech = request.context.contains("noun-") ? .noun : .verb
                return [VocabularyMorphologicalAnalysis(
                    lemma: "record",
                    partOfSpeech: part,
                    source: .validationFixture,
                    rawScore: 1,
                    confidence: .usable
                )]
            }
        ))

        let record = index.lexicalSummaries().filter { $0.lemmaKey == "record" }
        XCTAssertEqual(record.count, 2)
        XCTAssertTrue(record.allSatisfy { $0.resolutionState == .ambiguous })
        XCTAssertTrue(record.allSatisfy { $0.assessmentPolicy == .directEvidenceOnly })
        XCTAssertTrue(record.allSatisfy { $0.occurrenceCount == 1 })
        XCTAssertEqual(Set(record.map(\.canonicalKey)).count, 2)
        XCTAssertTrue(record.allSatisfy { $0.canonicalKey.contains("|direct|") })
    }

    func testOrdinaryEnglishWordsAreNotClassifiedAsConfidentNames() throws {
        let index = try XCTUnwrap(VocabularyDocumentLemmaIndex(
            texts: ["They develop tools while readers learn vocabulary."],
            language: .english,
            analyzerFactory: Self.englishLemmaFixture
        ))

        let summaries = index.lemmaSummaries()
        XCTAssertFalse(try XCTUnwrap(summaries.first { $0.lemmaKey == "develop" }).isConfidentName)
        XCTAssertFalse(try XCTUnwrap(summaries.first { $0.lemmaKey == "tool" }).isConfidentName)
        XCTAssertFalse(try XCTUnwrap(summaries.first { $0.lemmaKey == "vocabulary" }).isConfidentName)
    }

    func testInventorySummariesAggregateAcrossUnitsAndRepairPDFLineWraps() throws {
        let index = try XCTUnwrap(VocabularyDocumentLemmaIndex(
            texts: ["A remark was develop-\ned here.", "Later they developed it again."],
            language: .english,
            analyzerFactory: Self.englishLemmaFixture
        ))

        let develop = try XCTUnwrap(index.lemmaSummaries().first { $0.lemmaKey == "develop" })
        XCTAssertEqual(develop.occurrenceCount, 2)
        XCTAssertEqual(develop.representativeRange.unitIndex, 0)
        XCTAssertTrue(develop.observedForms.contains { $0.surface == "developed" && $0.occurrenceCount == 2 })
    }

    func testRendererWhitespaceDoesNotChangeLemmasPOSOrSourceRanges() throws {
        let inline = "The careful curator opened the archive and recorded each record."
        let wrapped = "The careful\ncurator opened\t the archive and recorded each record."
        let inlineIndex = try XCTUnwrap(VocabularyDocumentLemmaIndex(texts: [inline], language: .english))
        let wrappedIndex = try XCTUnwrap(VocabularyDocumentLemmaIndex(texts: [wrapped], language: .english))

        let projection: (VocabularyDocumentLemmaSummary) -> String = {
            "\($0.canonicalKey)#\($0.occurrenceCount)"
        }
        XCTAssertEqual(wrappedIndex.lemmaSummaries().map(projection), inlineIndex.lemmaSummaries().map(projection))

        let match = try XCTUnwrap(wrappedIndex.matches(lemma: "curator", selectedForm: "curator").first?.first)
        XCTAssertEqual(match.range, (wrapped as NSString).range(of: "curator"))
        XCTAssertEqual(match.matchedText, "curator")
    }

    func testRendererWhitespaceDoesNotChangeOccurrenceScopedDirectEvidenceIdentity() throws {
        func makeIndex(_ text: String) throws -> VocabularyDocumentLemmaIndex {
            try XCTUnwrap(VocabularyDocumentLemmaIndex(
                texts: [text],
                language: .english,
                maximumWorkerCount: 1,
                resolutionProvider: { surface, _, _ in
                    surface.lowercased() == "record"
                        ? .resolved(lemma: "record", source: .naturalLanguage)
                        : .unresolved(surface: surface)
                },
                analysisProvider: { request in
                    guard request.surface.lowercased() == "record" else { return [] }
                    return [VocabularyMorphologicalAnalysis(
                        lemma: "record",
                        partOfSpeech: .unknown,
                        source: .validationFixture,
                        confidence: .insufficient
                    )]
                }
            ))
        }

        let inline = try makeIndex("record and record")
        let wrapped = try makeIndex("record\n\tand   record")
        let inlineRecord = inline.lexicalSummaries().filter { $0.lemmaKey == "record" }
        let wrappedRecord = wrapped.lexicalSummaries().filter { $0.lemmaKey == "record" }

        XCTAssertEqual(inlineRecord.count, 2)
        XCTAssertEqual(wrappedRecord.count, 2)
        XCTAssertTrue(inlineRecord.allSatisfy { $0.assessmentPolicy == .directEvidenceOnly })
        XCTAssertEqual(
            inlineRecord.map(\.canonicalKey),
            wrappedRecord.map(\.canonicalKey)
        )
        XCTAssertNotEqual(
            inlineRecord.map(\.representativeRange),
            wrappedRecord.map(\.representativeRange)
        )
    }

    func testGermanCompoundsRemainSeparateLemmas() throws {
        let index = try XCTUnwrap(VocabularyDocumentLemmaIndex(
            texts: ["Das Haus steht neben dem Krankenhaus. Die Häuser sind alt."],
            language: .german
        ))
        let keys = Set(index.lemmaSummaries().map(\.lemmaKey))

        XCTAssertTrue(keys.contains("haus"))
        XCTAssertTrue(keys.contains("krankenhaus"))
        XCTAssertNotEqual("haus", "krankenhaus")
    }

    func testInventoryExcludesConfidentNamesAndNoiseButKeepsFunctionWords() {
        let summaries = [
            VocabularyDocumentLemmaSummary(
                canonicalKey: "anna",
                displayLemma: "Anna",
                observedForms: [VocabularyDocumentObservedForm(surface: "Anna", occurrenceCount: 2)],
                occurrenceCount: 2,
                representativeRange: VocabularyDocumentSourceRange(unitIndex: 0, utf16Location: 0, utf16Length: 4),
                isConfidentName: true
            ),
            VocabularyDocumentLemmaSummary(
                canonicalKey: "the",
                displayLemma: "the",
                observedForms: [VocabularyDocumentObservedForm(surface: "the", occurrenceCount: 5)],
                occurrenceCount: 5,
                representativeRange: VocabularyDocumentSourceRange(unitIndex: 0, utf16Location: 5, utf16Length: 3)
            ),
            VocabularyDocumentLemmaSummary(
                canonicalKey: "12345",
                displayLemma: "12345",
                observedForms: [VocabularyDocumentObservedForm(surface: "12345", occurrenceCount: 1)],
                occurrenceCount: 1,
                representativeRange: VocabularyDocumentSourceRange(unitIndex: 0, utf16Location: 9, utf16Length: 5)
            )
        ]
        let inventory = DocumentVocabularyInventory(
            summaries: summaries,
            languageCode: "en",
            maximumFrequencyRank: 10_000,
            rank: { _ in nil }
        )

        XCTAssertEqual(inventory.candidates.map(\.canonicalKey), ["the"])
        XCTAssertEqual(inventory.excludedCount, 2)
    }

    func testInventoryExcludesLinkEmailMarkupAndObviousOCRArtifacts() throws {
        let text = """
        Read the book at https://example.com/ReaderPath or www.example.org.
        Mail reader@example.com. <span>Visible prose</span> &nbsp; aaaaaa foo--bar.
        """
        let index = try XCTUnwrap(VocabularyDocumentLemmaIndex(texts: [text], language: .english))
        let keys = Set(index.lemmaSummaries().map(\.lemmaKey))

        for excluded in ["https", "example", "com", "readerpath", "www", "org", "reader", "span", "nbsp", "aaaaaa", "foo", "bar"] {
            XCTAssertFalse(keys.contains(excluded), "unexpected noise lemma: \(excluded)")
        }
        XCTAssertTrue(keys.contains("read"))
        XCTAssertTrue(keys.contains("the"))
        XCTAssertTrue(keys.contains("book"))
        XCTAssertTrue(keys.contains("visible"))
        XCTAssertTrue(keys.contains("prose"))
    }

    func testLexicalIdentitySeparatesPartOfSpeechAndReservesSenseKey() {
        let noun = VocabularyLexicalItemID(language: "en", lemma: "book", partOfSpeech: .noun)
        let verb = VocabularyLexicalItemID(language: "en", lemma: "book", partOfSpeech: .verb)
        let futureSense = VocabularyLexicalItemID(
            language: "en",
            lemma: "bank",
            partOfSpeech: .noun,
            senseKey: "river"
        )

        XCTAssertNotEqual(noun, verb)
        XCTAssertNotEqual(noun.canonicalKey, verb.canonicalKey)
        XCTAssertNil(noun.senseKey)
        XCTAssertTrue(futureSense.canonicalKey.hasSuffix("|river"))
    }
}

private struct VocabularyDocumentLemmaFixtureAnalyzer: VocabularyLinguisticAnalyzing {
    let lemmas: [String: String]
    let isolatedLemmas: [String: String]

    init(lemmas: [String: String], isolatedLemmas: [String: String]? = nil) {
        self.lemmas = lemmas
        self.isolatedLemmas = isolatedLemmas ?? lemmas
    }

    func tokenEvidence(
        in text: String,
        language: VocabularyLanguageID
    ) -> [VocabularyLinguisticTokenEvidence] {
        guard let regex = try? NSRegularExpression(pattern: #"\p{L}[\p{L}\p{M}]*"#) else {
            return []
        }
        let nsText = text as NSString
        return regex.matches(
            in: text,
            range: NSRange(location: 0, length: nsText.length)
        ).map { match in
            let surface = nsText.substring(with: match.range)
            return VocabularyLinguisticTokenEvidence(
                range: match.range,
                taggedLemma: lemmas[surface.lowercased()]
            )
        }
    }

    func isolatedLemma(
        for surfaceForm: String,
        language: VocabularyLanguageID
    ) -> String? {
        isolatedLemmas[VocabularyTextPolicy.normalizedVocabularyText(surfaceForm).lowercased()]
    }
}
