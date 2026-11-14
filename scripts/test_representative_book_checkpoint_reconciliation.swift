// Compiled with the checkpoint B/C exporter helpers and its historical Core.
// Injected providers make the exact-surface anchor case independent of Apple NLP.
@main
private enum CheckpointReconciliationFidelityTest {
    static func main() {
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
            let summaries = index.lexicalSummaries(onPreparedOccurrences: { prepared = $0 })
            let exported = reconciliationExport(occurrences: prepared, scopeID: "fidelity-fixture")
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
        print("checkpoint reconciliation fidelity fixture passed")
    }
}
