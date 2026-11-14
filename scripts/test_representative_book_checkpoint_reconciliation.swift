// Compiled with the checkpoint B/C exporter helpers and its historical Core.
// Injected providers make the exact-surface anchor case independent of Apple NLP.
@main
private enum CheckpointReconciliationFidelityTest {
    static func main() {
        testInflectedAnchorPromotion()
        testSplitMembershipAndResiduals()
        testGermanCaseAndUnavailableEvidence()
        print("checkpoint reconciliation occurrence-level fidelity fixtures passed")
    }

    private static func testInflectedAnchorPromotion() {
        let expectedKey = "en|walk|verb|"
        for baseResolved in [false, true] {
            guard let index = VocabularyDocumentLemmaIndex(
                texts: ["They walk daily.", "She walks at dawn.", "We are walking home."],
                language: .english,
                maximumWorkerCount: 1,
                resolutionProvider: { surface, _, _ in
                    if ["walks", "walking"].contains(surface) || (baseResolved && surface == "walk") {
                        return .resolved(lemma: "walk", source: .naturalLanguage)
                    }
                    return .unresolved(surface: surface)
                },
                analysisProvider: { request in
                    guard ["walk", "walks", "walking"].contains(request.surface) else { return [] }
                    return [VocabularyMorphologicalAnalysis(
                        lemma: "walk", partOfSpeech: .verb, source: .validationFixture,
                        rawScore: 1, confidence: .usable
                    )]
                }
            ) else {
                fatalError("cannot construct injected-provider index")
            }

            let unprepared = index.lexicalOccurrenceAnalyses()
            var prepared: [VocabularyOccurrenceAnalysis] = []
            var production: [VocabularyOccurrenceAnalysisID: ProductionSummaryMember] = [:]
            let summaries = index.lexicalSummaries(onPreparedOccurrences: {
                prepared = $0
            }, onSummaryMember: { id, key, state, policy in
                precondition(production[id] == nil, "duplicate production member")
                production[id] = ProductionSummaryMember(
                    canonicalKey: key, resolutionState: state, assessmentPolicy: policy
                )
            })
            let exported = reconciliationExport(occurrences: prepared, scopeID: "fidelity-fixture")
            do {
                try verifyReconciliationMembership(
                    occurrences: prepared, production: production, exported: exported.assignments
                )
            } catch {
                fatalError("inflection fixture membership disagrees: \(error)")
            }
            let rawExport = reconciliationExport(occurrences: unprepared, scopeID: "fidelity-fixture")
            let members = prepared.filter { ["walk", "walks", "walking"].contains($0.surface) }
            let matchingSummaries = summaries.filter { $0.canonicalKey == expectedKey }
            guard members.count == 3,
                  matchingSummaries.count == 1,
                  matchingSummaries[0].occurrenceCount == 3,
                  matchingSummaries[0].assessmentPolicy == .fullInference,
                  members.allSatisfy({
                      let assignment = exported.assignments[$0.occurrenceID]
                      return assignment?.finalLexicalKey == expectedKey
                          && assignment?.assessmentIdentityPolicy == "fullInference"
                  }),
                  let rawBase = unprepared.first(where: { $0.surface == "walk" }) else {
                fatalError("exported assignments disagree with production lexicalSummaries")
            }
            let rawBaseKey = rawExport.assignments[rawBase.occurrenceID]?.finalLexicalKey
            if baseResolved {
                precondition(rawBaseKey == expectedKey, "positive-control base lemma disagrees")
            } else {
                precondition(rawBaseKey == nil, "unpromoted negative control unexpectedly resolved")
            }
        }
    }

    private static func testSplitMembershipAndResiduals() {
        guard let index = VocabularyDocumentLemmaIndex(
            texts: [
                "noun-one record remains",
                "noun-two record survives",
                "verb-one record this",
                "verb-two record that",
                "bare record here",
                "Record appears"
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
                if request.context.contains("noun-") {
                    part = .noun
                } else if request.context.contains("verb-") {
                    part = .verb
                } else {
                    return []
                }
                return [VocabularyMorphologicalAnalysis(
                    lemma: "record", partOfSpeech: part,
                    source: .validationFixture, rawScore: 1, confidence: .usable
                )]
            }
        ) else {
            fatalError("cannot build production split fixture")
        }
        var prepared: [VocabularyOccurrenceAnalysis] = []
        var production: [VocabularyOccurrenceAnalysisID: ProductionSummaryMember] = [:]
        let summaries = index.lexicalSummaries(onPreparedOccurrences: {
            prepared = $0
        }, onSummaryMember: { id, key, state, policy in
            precondition(production[id] == nil, "duplicate production split member")
            production[id] = ProductionSummaryMember(
                canonicalKey: key, resolutionState: state, assessmentPolicy: policy
            )
        })
        let anchor = VocabularyLexicalAnchorID(language: "en", basis: .resolvedLemma("record"))
        let surfaceAnchor = VocabularyLexicalAnchorID(
            language: "en", basis: .exactSurface("Record")
        )
        let records = prepared.filter { $0.surface == "record" || $0.surface == "Record" }
            .sorted { $0.sourceRange.unitIndex < $1.sourceRange.unitIndex }
        precondition(records.count == 6)
        precondition(records.prefix(5).allSatisfy { $0.anchor == anchor })
        precondition(records[5].anchor == surfaceAnchor)
        let result = reconciliationExport(occurrences: prepared, scopeID: "split-fixture")
        let nounKey = "en|record|noun|"
        let verbKey = "en|record|verb|"
        precondition(summaries.contains {
            $0.canonicalKey == nounKey && $0.occurrenceCount == 2
                && $0.resolutionState == .resolvedSplit
        })
        precondition(summaries.contains {
            $0.canonicalKey == verbKey && $0.occurrenceCount == 2
                && $0.resolutionState == .resolvedSplit
        })
        for (unit, expectedKey) in [(0, nounKey), (1, nounKey), (2, verbKey), (3, verbKey)] {
            let id = records[unit].occurrenceID
            precondition(result.assignments[id]?.finalLexicalKey == expectedKey)
            precondition(result.assignments[id]?.resolutionState == "resolvedSplit")
            precondition(result.assignments[id]?.assessmentIdentityPolicy == "fullInference")
        }
        let residual = records[4].occurrenceID
        precondition(result.assignments[residual]?.finalLexicalKey == nil)
        precondition(result.assignments[residual]?.resolutionState == "resolvedSplit")
        precondition(result.assignments[residual]?.assessmentIdentityPolicy == "directEvidenceOnly")
        let capitalized = records[5].occurrenceID
        precondition(result.assignments[capitalized]?.finalLexicalKey == nil)
        precondition(result.assignments[capitalized]?.resolutionState == "unresolved")

        let matchingSplits = result.splitEvents.filter { $0.anchorKey == anchor.canonicalKey }
        precondition(matchingSplits.count == 1)
        let split = matchingSplits[0]
        let physical = records.map {
            representativeBookPhysicalOccurrenceID(
                unitIndex: $0.sourceRange.unitIndex,
                location: $0.sourceRange.utf16Location,
                length: $0.sourceRange.utf16Length
            )
        }
        precondition(split.memberPhysicalOccurrenceIDs == Array(physical.prefix(5)).sorted())
        precondition(split.residualPhysicalOccurrenceIDs == [physical[4]])
        let children: [String: [String]] = Dictionary(uniqueKeysWithValues: split.children.map {
            ($0.lexicalKey, $0.assignedPhysicalOccurrenceIDs)
        })
        precondition(children == [
            nounKey: [physical[0], physical[1]].sorted(),
            verbKey: [physical[2], physical[3]].sorted()
        ])

        precondition(production[records[4].occurrenceID]?.canonicalKey ==
            anchor.canonicalKey + "|residual|direct|4")
        precondition(production[records[5].occurrenceID]?.canonicalKey ==
            surfaceAnchor.canonicalKey + "|direct|0")
        do {
            try verifyReconciliationMembership(
                occurrences: prepared, production: production, exported: result.assignments
            )
        } catch {
            fatalError("split fixture membership disagrees: \(error)")
        }
        var swapped = result.assignments
        swapped[records[0].occurrenceID] = result.assignments[records[2].occurrenceID]
        swapped[records[2].occurrenceID] = result.assignments[records[0].occurrenceID]
        precondition((try? verifyReconciliationMembership(
            occurrences: prepared, production: production, exported: swapped
        )) == nil, "same-count swapped lexical identities must fail fidelity")
    }

    private static func testGermanCaseAndUnavailableEvidence() {
        guard let index = VocabularyDocumentLemmaIndex(
            texts: ["Wir gehen nach Hause.", "Sie gehen heute.", "Gehen wir auch?"],
            language: .german,
            maximumWorkerCount: 1,
            resolutionProvider: { surface, _, _ in
                surface == "gehen"
                    ? .resolved(lemma: "gehen", source: .naturalLanguage)
                    : .unresolved(surface: surface)
            },
            analysisProvider: { request in
                guard request.surface == "gehen" else { return [] }
                return [VocabularyMorphologicalAnalysis(
                    lemma: "gehen", partOfSpeech: .verb,
                    source: .validationFixture, confidence: .usable
                )]
            }
        ) else {
            fatalError("cannot build German capitalization fixture")
        }
        var prepared: [VocabularyOccurrenceAnalysis] = []
        var production: [VocabularyOccurrenceAnalysisID: ProductionSummaryMember] = [:]
        let summaries = index.lexicalSummaries(onPreparedOccurrences: {
            prepared = $0
        }, onSummaryMember: { id, key, state, policy in
            precondition(production[id] == nil)
            production[id] = ProductionSummaryMember(
                canonicalKey: key, resolutionState: state, assessmentPolicy: policy
            )
        })
        let exported = reconciliationExport(occurrences: prepared, scopeID: "german-fixture")
        do {
            try verifyReconciliationMembership(
                occurrences: prepared, production: production, exported: exported.assignments
            )
        } catch {
            fatalError("German fixture membership disagrees: \(error)")
        }
        precondition(summaries.contains {
            $0.canonicalKey == "de|gehen|verb|" && $0.occurrenceCount == 2
        })
        let lower = prepared.filter { $0.surface == "gehen" }
        let upper = prepared.filter { $0.surface == "Gehen" }
        precondition(lower.count == 2 && upper.count == 1)
        precondition(lower.allSatisfy {
            exported.assignments[$0.occurrenceID]?.finalLexicalKey == "de|gehen|verb|"
        })
        precondition(upper.allSatisfy {
            exported.assignments[$0.occurrenceID]?.finalLexicalKey == nil
                && exported.assignments[$0.occurrenceID]?.assessmentIdentityPolicy == "directEvidenceOnly"
        })

        guard let emptyIndex = VocabularyDocumentLemmaIndex(
            texts: ["unseen unseen unseen."], language: .english,
            maximumWorkerCount: 1,
            resolutionProvider: { surface, _, _ in .unresolved(surface: surface) },
            analysisProvider: { _ in [] }
        ) else {
            fatalError("cannot build unavailable-analysis fixture")
        }
        var emptyPrepared: [VocabularyOccurrenceAnalysis] = []
        var emptyProduction: [VocabularyOccurrenceAnalysisID: ProductionSummaryMember] = [:]
        let emptySummaries = emptyIndex.lexicalSummaries(onPreparedOccurrences: {
            emptyPrepared = $0
        }, onSummaryMember: { id, key, state, policy in
            precondition(emptyProduction[id] == nil)
            emptyProduction[id] = ProductionSummaryMember(
                canonicalKey: key, resolutionState: state, assessmentPolicy: policy
            )
        })
        let emptyExport = reconciliationExport(occurrences: emptyPrepared, scopeID: "empty-fixture")
        precondition(!emptyPrepared.isEmpty)
        do {
            try verifyReconciliationMembership(
                occurrences: emptyPrepared, production: emptyProduction,
                exported: emptyExport.assignments
            )
        } catch {
            fatalError("unavailable-analysis fixture membership disagrees: \(error)")
        }
        precondition(emptySummaries.allSatisfy { $0.assessmentPolicy == .directEvidenceOnly })
        precondition(emptyPrepared.allSatisfy {
            emptyExport.assignments[$0.occurrenceID]?.finalLexicalKey == nil
                && emptyExport.assignments[$0.occurrenceID]?.resolutionState == "unresolved"
        })
        let repeated = emptyPrepared.filter { $0.surface == "unseen" }
        precondition(repeated.count == 3)
        var swappedDirect = emptyProduction
        swappedDirect[repeated[0].occurrenceID] = emptyProduction[repeated[1].occurrenceID]
        swappedDirect[repeated[1].occurrenceID] = emptyProduction[repeated[0].occurrenceID]
        precondition((try? verifyReconciliationMembership(
            occurrences: emptyPrepared, production: swappedDirect,
            exported: emptyExport.assignments
        )) == nil, "same-count swapped direct candidate identities must fail fidelity")
    }
}
