import Foundation
import XCTest
@testable import LeafReaderCore
@testable import LeafReaderValidation

final class VocabularyLexicalPartitionEvaluatorXCTests: XCTestCase {
    private func candidate(
        _ key: String,
        policy: VocabularyAssessmentIdentityPolicy = .fullInference,
        occurrenceCount: Int = 1
    ) -> DocumentVocabularyCandidate {
        DocumentVocabularyCandidate(
            canonicalKey: key,
            displayLemma: key,
            lexicalItemID: nil,
            partOfSpeech: .unknown,
            identityPolicy: policy,
            observedForms: [
                VocabularyDocumentObservedForm(surface: key, occurrenceCount: occurrenceCount)
            ],
            occurrenceCount: occurrenceCount,
            representativeRange: VocabularyDocumentSourceRange(
                unitIndex: 0,
                utf16Location: 0,
                utf16Length: key.utf16.count
            ),
            generalFrequencyRank: nil,
            difficulty: 0
        )
    }

    func testAssessmentConsequenceNormalizationIsDeterministicAndDefinesEmptyUnionAsZero() {
        let candidates = [candidate("alpha", occurrenceCount: 3), candidate("beta")]
        let first = evaluateVocabularyAssessmentConsequence(
            goldCandidates: candidates,
            predictedCandidates: candidates,
            languageCode: "en"
        )
        let second = evaluateVocabularyAssessmentConsequence(
            goldCandidates: candidates,
            predictedCandidates: candidates,
            languageCode: "en"
        )
        XCTAssertEqual(first, second)
        XCTAssertEqual(first.selectedDeckSymmetricDifferenceCount, 0)
        XCTAssertEqual(first.selectedDeckSymmetricDifferenceNormalizedByUnion, 0)
        XCTAssertEqual(first.thetaPosteriorJensenShannonDivergence, 0)

        let empty = evaluateVocabularyAssessmentConsequence(
            goldCandidates: [],
            predictedCandidates: [],
            languageCode: "en"
        )
        XCTAssertEqual(empty.selectedDeckUnionCount, 0)
        XCTAssertEqual(empty.selectedDeckSymmetricDifferenceNormalizedByUnion, 0)
    }

    func testAssessmentConsequenceCountsDirectEvidenceAndFixedOccurrenceDenominators() {
        let gold = [candidate("alpha", occurrenceCount: 3)]
        let predicted = [
            candidate("alpha", occurrenceCount: 2),
            candidate("anchor|en|surface|alpha|direct|0", policy: .directEvidenceOnly),
        ]
        let diagnostics = evaluateVocabularyAssessmentConsequence(
            goldCandidates: gold,
            predictedCandidates: predicted,
            languageCode: "en"
        )
        XCTAssertEqual(diagnostics.goldCandidateCount, 1)
        XCTAssertEqual(diagnostics.predictedCandidateCount, 2)
        XCTAssertEqual(diagnostics.predictedDirectEvidenceCandidateCount, 1)
        XCTAssertEqual(diagnostics.goldOccurrenceDenominator, 3)
        XCTAssertEqual(diagnostics.predictedOccurrenceDenominator, 3)
        XCTAssertGreaterThanOrEqual(
            diagnostics.selectedDeckSymmetricDifferenceNormalizedByUnion,
            0
        )
        XCTAssertLessThanOrEqual(
            diagnostics.selectedDeckSymmetricDifferenceNormalizedByUnion,
            1
        )
    }

    func testAssessmentConsequenceBatchFixtureRejectsDuplicateCandidateIdentity() throws {
        let fixture: [String: Any] = [
            "schemaVersion": 1,
            "comparisons": [[
                "comparisonID": "book-a-requested",
                "languageCode": "en",
                "maximumQuestionCount": 5,
                "targetCoverage": 0.98,
                "algorithmVersion": 7,
                "goldCandidates": [[
                    "canonicalKey": "en|record|noun|",
                    "displayLemma": "record",
                    "partOfSpeech": "noun",
                    "identityPolicy": "fullInference",
                    "occurrenceCount": 2,
                ]],
                "predictedCandidates": [
                    [
                        "canonicalKey": "en|record|noun|",
                        "displayLemma": "record",
                        "partOfSpeech": "noun",
                        "identityPolicy": "fullInference",
                        "occurrenceCount": 1,
                    ],
                    [
                        "canonicalKey": "en|record|noun|",
                        "displayLemma": "record",
                        "partOfSpeech": "noun",
                        "identityPolicy": "fullInference",
                        "occurrenceCount": 1,
                    ],
                ],
            ]],
        ]
        let data = try JSONSerialization.data(withJSONObject: fixture)
        XCTAssertThrowsError(try evaluateVocabularyAssessmentConsequenceBatchFixture(data))
    }

    func testAssessmentConsequenceBatchFixtureEmitsNormalizedEndpoint() throws {
        let fixture: [String: Any] = [
            "schemaVersion": 1,
            "comparisons": [[
                "comparisonID": "book-b-requested",
                "languageCode": "en",
                "maximumQuestionCount": 5,
                "targetCoverage": 0.98,
                "algorithmVersion": 7,
                "goldCandidates": [[
                    "canonicalKey": "en|record|noun|",
                    "displayLemma": "record",
                    "partOfSpeech": "noun",
                    "identityPolicy": "fullInference",
                    "occurrenceCount": 2,
                ]],
                "predictedCandidates": [[
                    "canonicalKey": "en|record|noun|",
                    "displayLemma": "record",
                    "partOfSpeech": "noun",
                    "identityPolicy": "fullInference",
                    "occurrenceCount": 2,
                ]],
            ]],
        ]
        let data = try JSONSerialization.data(withJSONObject: fixture)
        let reportData = try evaluateVocabularyAssessmentConsequenceBatchFixture(data)
        let report = try JSONSerialization.jsonObject(with: reportData) as? [String: Any]
        let results = try XCTUnwrap(report?["results"] as? [[String: Any]])
        let diagnostics = try XCTUnwrap(results.first?["diagnostics"] as? [String: Any])
        XCTAssertEqual(diagnostics["selectedDeckSymmetricDifferenceNormalizedByUnion"] as? Double, 0)
        XCTAssertEqual(diagnostics["goldOccurrenceDenominator"] as? Int, 2)
        XCTAssertEqual(diagnostics["predictedOccurrenceDenominator"] as? Int, 2)
    }

    func testPolicyFixtureProducesDeterministicRiskCoverageAndSafetyGate() throws {
        let fixtureURL = URL(fileURLWithPath: #filePath)
            .deletingLastPathComponent()
            .deletingLastPathComponent()
            .appendingPathComponent("Fixtures/VocabularyLexicalPartition/policy-v1.json")
        let fixtureData = try Data(contentsOf: fixtureURL)

        let first = try evaluateVocabularyLexicalPartitionFixture(fixtureData)
        let second = try evaluateVocabularyLexicalPartitionFixture(fixtureData)
        XCTAssertEqual(first, second)

        let report = try JSONDecoder().decode(
            VocabularyLexicalPartitionEvaluationReport.self,
            from: first
        )
        XCTAssertEqual(report.fixtureID, "lexical-partition-policy-v1")
        XCTAssertEqual(report.metrics.anchorCount, 7)
        XCTAssertEqual(report.metrics.occurrenceCount, 22)
        XCTAssertEqual(report.metrics.resolvedOccurrenceCount, 13)
        XCTAssertEqual(report.metrics.resolvedAnchorCount, 4)
        XCTAssertEqual(report.metrics.predictedSplitCount, 2)
        XCTAssertEqual(report.metrics.correctPredictedSplitCount, 2)
        XCTAssertEqual(report.metrics.splitPrecision, 1)
        XCTAssertEqual(report.metrics.jointLemmaPartOfSpeechAccuracy, 1)
        XCTAssertEqual(report.metrics.b3?.f1, 1)
        XCTAssertEqual(report.metrics.falseSplitPairRate, 0)
        XCTAssertEqual(report.metrics.falseMergePairRate, 0)
        XCTAssertEqual(report.metrics.residualAssignmentAccuracy, 1)
        XCTAssertEqual(report.unavailableNLPSplitCount, 0)

        let wilson = try XCTUnwrap(report.metrics.splitPrecisionWilson95)
        XCTAssertLessThan(wilson.lowerBound, 0.95)
        XCTAssertFalse(report.splitPrecisionGate.passed)
        XCTAssertFalse(report.automaticSplitSafetyGatePassed)

        XCTAssertEqual(
            report.riskCoverageCurve.map(\.minimumSplitOccurrenceSupport),
            [2, 3, 4]
        )
        XCTAssertGreaterThan(
            report.riskCoverageCurve[0].resolvedOccurrenceCoverage,
            report.riskCoverageCurve[1].resolvedOccurrenceCoverage
        )
        XCTAssertGreaterThan(
            report.riskCoverageCurve[1].resolvedOccurrenceCoverage,
            report.riskCoverageCurve[2].resolvedOccurrenceCoverage
        )
        XCTAssertTrue(report.stratifiedMetrics.contains {
            $0.dimension == "nlpAvailability" && $0.value == "unavailable"
        })
        XCTAssertTrue(report.assessmentConsequences.allSatisfy {
            $0.goldOccurrenceDenominator == $0.predictedOccurrenceDenominator
        })
        let englishAssessment = try XCTUnwrap(report.assessmentConsequences.first {
            $0.scope == "language:en"
        })
        XCTAssertEqual(englishAssessment.predictedDirectEvidenceCandidateCount, 8)
        XCTAssertEqual(englishAssessment.predictedCandidateCount, 14)
        let germanAssessment = try XCTUnwrap(report.assessmentConsequences.first {
            $0.scope == "language:de"
        })
        XCTAssertEqual(germanAssessment.predictedDirectEvidenceCandidateCount, 1)
        XCTAssertEqual(germanAssessment.predictedCandidateCount, 1)
    }
}
