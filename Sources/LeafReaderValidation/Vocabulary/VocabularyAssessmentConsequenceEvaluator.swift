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
