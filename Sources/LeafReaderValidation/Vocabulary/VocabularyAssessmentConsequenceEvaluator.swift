import Foundation
import LeafReaderCore

package struct VocabularyAssessmentConsequenceDiagnostics: Codable, Equatable, Sendable {
    package let goldCandidateCount: Int
    package let predictedCandidateCount: Int
    package let predictedDirectEvidenceCandidateCount: Int
    package let goldOccurrenceDenominator: Int
    package let predictedOccurrenceDenominator: Int
    package let firstQuestionChanged: Bool
    package let goldQuestionPath: [String]
    package let predictedQuestionPath: [String]
    package let questionPathMismatchCount: Int
    package let thetaPosteriorJensenShannonDivergence: Double
    package let expectedCurrentCoverageDelta: Double
    package let expectedCoverageAfterSelectionDelta: Double
    package let selectedDeckSymmetricDifferenceCount: Int
    package let selectedDeckUnionCount: Int
    package let selectedDeckSymmetricDifferenceNormalizedByUnion: Double
}

private struct VocabularyAssessmentConsequenceBatchFixture: Decodable {
    let schemaVersion: Int
    let comparisons: [Comparison]

    struct Comparison: Decodable {
        let comparisonID: String
        let languageCode: String
        let maximumQuestionCount: Int
        let targetCoverage: Double
        let algorithmVersion: Int
        let goldCandidates: [Candidate]
        let predictedCandidates: [Candidate]
    }

    struct Candidate: Decodable {
        let canonicalKey: String
        let displayLemma: String
        let partOfSpeech: VocabularyPartOfSpeech
        let identityPolicy: VocabularyAssessmentIdentityPolicy
        let occurrenceCount: Int
    }
}

private struct VocabularyAssessmentConsequenceBatchReport: Encodable {
    let schemaVersion: Int
    let results: [Result]

    struct Result: Encodable {
        let comparisonID: String
        let diagnostics: VocabularyAssessmentConsequenceDiagnostics
    }
}

package func evaluateVocabularyAssessmentConsequenceBatchFixture(_ fixtureData: Data) throws -> Data {
    let fixture = try JSONDecoder().decode(
        VocabularyAssessmentConsequenceBatchFixture.self,
        from: fixtureData
    )
    guard fixture.schemaVersion == 1, !fixture.comparisons.isEmpty else {
        throw CocoaError(.coderReadCorrupt)
    }
    var seenComparisonIDs = Set<String>()
    let results = try fixture.comparisons.map { comparison in
        guard !comparison.comparisonID.trimmingCharacters(in: .whitespacesAndNewlines).isEmpty,
              seenComparisonIDs.insert(comparison.comparisonID).inserted,
              !comparison.languageCode.trimmingCharacters(in: .whitespacesAndNewlines).isEmpty,
              comparison.maximumQuestionCount >= 0,
              comparison.targetCoverage.isFinite,
              (0...1).contains(comparison.targetCoverage),
              comparison.algorithmVersion > 0 else {
            throw CocoaError(.coderReadCorrupt)
        }
        let gold = try vocabularyAssessmentCandidates(comparison.goldCandidates)
        let predicted = try vocabularyAssessmentCandidates(comparison.predictedCandidates)
        return VocabularyAssessmentConsequenceBatchReport.Result(
            comparisonID: comparison.comparisonID,
            diagnostics: evaluateVocabularyAssessmentConsequence(
                goldCandidates: gold,
                predictedCandidates: predicted,
                languageCode: comparison.languageCode,
                maximumQuestionCount: comparison.maximumQuestionCount,
                targetCoverage: comparison.targetCoverage,
                algorithmVersion: comparison.algorithmVersion
            )
        )
    }
    let report = VocabularyAssessmentConsequenceBatchReport(schemaVersion: 1, results: results)
    let encoder = JSONEncoder()
    encoder.outputFormatting = [.prettyPrinted, .sortedKeys, .withoutEscapingSlashes]
    return try encoder.encode(report)
}

private func vocabularyAssessmentCandidates(
    _ values: [VocabularyAssessmentConsequenceBatchFixture.Candidate]
) throws -> [DocumentVocabularyCandidate] {
    var seenKeys = Set<String>()
    return try values.enumerated().map { index, value in
        guard !value.canonicalKey.trimmingCharacters(in: .whitespacesAndNewlines).isEmpty,
              seenKeys.insert(value.canonicalKey).inserted,
              !value.displayLemma.trimmingCharacters(in: .whitespacesAndNewlines).isEmpty,
              value.occurrenceCount > 0 else {
            throw CocoaError(.coderReadCorrupt)
        }
        return DocumentVocabularyCandidate(
            canonicalKey: value.canonicalKey,
            displayLemma: value.displayLemma,
            lexicalItemID: nil,
            partOfSpeech: value.partOfSpeech,
            identityPolicy: value.identityPolicy,
            observedForms: [
                VocabularyDocumentObservedForm(
                    surface: value.displayLemma,
                    occurrenceCount: value.occurrenceCount
                )
            ],
            occurrenceCount: value.occurrenceCount,
            representativeRange: VocabularyDocumentSourceRange(
                unitIndex: index,
                utf16Location: 0,
                utf16Length: value.displayLemma.utf16.count
            ),
            generalFrequencyRank: nil,
            difficulty: 0
        )
    }
}

package func evaluateVocabularyAssessmentConsequence(
    goldCandidates: [DocumentVocabularyCandidate],
    predictedCandidates: [DocumentVocabularyCandidate],
    languageCode: String,
    maximumQuestionCount: Int = 5,
    targetCoverage: Double = 0.98,
    algorithmVersion: Int = VocabularyPreparationSession.lexicalReconciliationAlgorithmVersion
) -> VocabularyAssessmentConsequenceDiagnostics {
    let goldTrace = vocabularyAssessmentDiagnosticTrace(
        candidates: goldCandidates,
        languageCode: languageCode,
        maximumQuestionCount: maximumQuestionCount,
        targetCoverage: targetCoverage,
        algorithmVersion: algorithmVersion
    )
    let predictedTrace = vocabularyAssessmentDiagnosticTrace(
        candidates: predictedCandidates,
        languageCode: languageCode,
        maximumQuestionCount: maximumQuestionCount,
        targetCoverage: targetCoverage,
        algorithmVersion: algorithmVersion
    )
    let symmetricDifference = goldTrace.selectedKeys.symmetricDifference(predictedTrace.selectedKeys)
    let union = goldTrace.selectedKeys.union(predictedTrace.selectedKeys)
    return VocabularyAssessmentConsequenceDiagnostics(
        goldCandidateCount: goldCandidates.count,
        predictedCandidateCount: predictedCandidates.count,
        predictedDirectEvidenceCandidateCount: predictedCandidates.filter {
            $0.identityPolicy == .directEvidenceOnly
        }.count,
        goldOccurrenceDenominator: goldCandidates.reduce(0) { $0 + $1.occurrenceCount },
        predictedOccurrenceDenominator: predictedCandidates.reduce(0) { $0 + $1.occurrenceCount },
        firstQuestionChanged: goldTrace.questionPath.first != predictedTrace.questionPath.first,
        goldQuestionPath: goldTrace.questionPath,
        predictedQuestionPath: predictedTrace.questionPath,
        questionPathMismatchCount: vocabularyAssessmentQuestionPathMismatchCount(
            goldTrace.questionPath,
            predictedTrace.questionPath
        ),
        thetaPosteriorJensenShannonDivergence: vocabularyAssessmentJensenShannon(
            goldTrace.thetaPosterior,
            predictedTrace.thetaPosterior
        ),
        expectedCurrentCoverageDelta:
            predictedTrace.expectedCurrentCoverage - goldTrace.expectedCurrentCoverage,
        expectedCoverageAfterSelectionDelta:
            predictedTrace.expectedCoverageAfterSelection - goldTrace.expectedCoverageAfterSelection,
        selectedDeckSymmetricDifferenceCount: symmetricDifference.count,
        selectedDeckUnionCount: union.count,
        selectedDeckSymmetricDifferenceNormalizedByUnion:
            union.isEmpty ? 0 : Double(symmetricDifference.count) / Double(union.count)
    )
}

private struct VocabularyAssessmentDiagnosticTrace {
    let questionPath: [String]
    let thetaPosterior: [Double]
    let expectedCurrentCoverage: Double
    let expectedCoverageAfterSelection: Double
    let selectedKeys: Set<String>
}

private func vocabularyAssessmentDiagnosticTrace(
    candidates: [DocumentVocabularyCandidate],
    languageCode: String,
    maximumQuestionCount: Int,
    targetCoverage: Double,
    algorithmVersion: Int
) -> VocabularyAssessmentDiagnosticTrace {
    var assessment = AdaptiveVocabularyAssessment(
        inventory: DocumentVocabularyInventory(
            languageCode: languageCode,
            candidates: candidates
        ),
        mode: .targetCoverage(targetCoverage),
        algorithmVersion: algorithmVersion
    )
    var path: [String] = []
    while path.count < max(0, maximumQuestionCount),
          !assessment.isFinished,
          let question = assessment.nextQuestion() {
        path.append(question.canonicalKey)
        assessment.record(.reportedUnknown, for: question.canonicalKey)
    }
    let result = assessment.result()
    return VocabularyAssessmentDiagnosticTrace(
        questionPath: path,
        thetaPosterior: assessment.thetaPosteriorSnapshot,
        expectedCurrentCoverage: result.expectedCurrentCoverage,
        expectedCoverageAfterSelection: result.expectedCoverageAfterSelection,
        selectedKeys: Set(result.items.filter(\.isSelected).map(\.id))
    )
}

private func vocabularyAssessmentJensenShannon(_ lhs: [Double], _ rhs: [Double]) -> Double {
    guard lhs.count == rhs.count, !lhs.isEmpty else { return 0 }
    var divergence = 0.0
    for index in lhs.indices {
        let p = max(0, lhs[index])
        let q = max(0, rhs[index])
        let midpoint = (p + q) / 2
        guard midpoint > 0 else { continue }
        if p > 0 { divergence += 0.5 * p * log(p / midpoint) }
        if q > 0 { divergence += 0.5 * q * log(q / midpoint) }
    }
    return divergence
}

private func vocabularyAssessmentQuestionPathMismatchCount(
    _ lhs: [String],
    _ rhs: [String]
) -> Int {
    let shared = min(lhs.count, rhs.count)
    return zip(lhs.prefix(shared), rhs.prefix(shared)).filter(!=).count
        + abs(lhs.count - rhs.count)
}
