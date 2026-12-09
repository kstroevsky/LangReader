import Foundation
import XCTest
@testable import LeafReaderApp

final class VocabularyPreparationPerformanceCaptureXCTests: XCTestCase {
    @MainActor
    func testCompletedImportPreservesCaptureRequestIdentityUntilAcknowledgement() {
        let controller = ReaderWindowController(window: nil)
        controller.pdfView = ReaderPDFView()
        let requestID = controller.vocabularyPreparationCoordinator.performanceCaptureRequestID
        var acknowledgedRequestID: UUID?

        controller.finishVocabularyPreparationImportForPerformanceCapture(.pdf([])) { _ in
            acknowledgedRequestID = controller.vocabularyPreparationCoordinator.performanceCaptureRequestID
        }

        XCTAssertEqual(acknowledgedRequestID, requestID)
    }

    func testAttemptRequiresMatchingRequestBeforeDeadline() {
        let requestID = UUID()
        let attempt = VocabularyPreparationCaptureAttempt(
            captureRunID: "capture-run",
            fixtureSlot: 2,
            attemptIndex: 1,
            attemptID: UUID(),
            requestID: requestID,
            documentID: "private-document-id",
            deadlineUptime: 100
        )

        XCTAssertEqual(
            attempt.terminalOutcome(
                for: VocabularyPreparationPerformanceCaptureCompletion(
                    requestID: requestID,
                    outcome: .success
                ),
                at: 99
            ),
            .success
        )
        XCTAssertEqual(
            attempt.terminalOutcome(
                for: VocabularyPreparationPerformanceCaptureCompletion(
                    requestID: UUID(),
                    outcome: .success
                ),
                at: 99
            ),
            .cancelledOrStale
        )
        XCTAssertEqual(
            attempt.terminalOutcome(
                for: VocabularyPreparationPerformanceCaptureCompletion(
                    requestID: requestID,
                    outcome: .success
                ),
                at: 100
            ),
            .incomplete
        )
    }

    func testWriterKeepsOneTerminalOutcomeAndOmitsDocumentIdentity() async throws {
        let outputURL = FileManager.default.temporaryDirectory
            .appendingPathComponent("leafreader-h3-\(UUID().uuidString).jsonl")
        defer { try? FileManager.default.removeItem(at: outputURL) }
        let writer = VocabularyPreparationCaptureLogWriter(outputURL: outputURL)
        let attempt = VocabularyPreparationCaptureAttempt(
            captureRunID: "capture-run",
            fixtureSlot: 0,
            attemptIndex: 0,
            attemptID: UUID(),
            requestID: UUID(),
            documentID: "must-not-be-recorded",
            deadlineUptime: 100
        )

        let started = await writer.appendStarted(attempt)
        let firstSuccess = await writer.appendTerminal(attempt, outcome: .success)
        let duplicateSuccess = await writer.appendTerminal(attempt, outcome: .success)
        let conflictingFailure = await writer.appendTerminal(attempt, outcome: .failure)

        XCTAssertTrue(started)
        XCTAssertTrue(firstSuccess)
        XCTAssertTrue(duplicateSuccess)
        XCTAssertFalse(conflictingFailure)

        let data = try Data(contentsOf: outputURL)
        let text = try XCTUnwrap(String(data: data, encoding: .utf8))
        XCTAssertFalse(text.contains("must-not-be-recorded"))
        let lines = text.split(separator: "\n")
        XCTAssertEqual(lines.count, 2)
        let decoder = JSONDecoder()
        let records = try lines.map { line in
            try decoder.decode(VocabularyPreparationCaptureRecord.self, from: Data(line.utf8))
        }
        XCTAssertEqual(records.map(\.state), [.started, .terminal])
        XCTAssertEqual(records.last?.outcome, .success)
        XCTAssertEqual(records.last?.fixtureSlot, 0)
    }

    func testWriterRejectsTerminalRecordWithoutStartedAttempt() async {
        let outputURL = FileManager.default.temporaryDirectory
            .appendingPathComponent("leafreader-h3-\(UUID().uuidString).jsonl")
        defer { try? FileManager.default.removeItem(at: outputURL) }
        let writer = VocabularyPreparationCaptureLogWriter(outputURL: outputURL)
        let attempt = VocabularyPreparationCaptureAttempt(
            captureRunID: "capture-run",
            fixtureSlot: 4,
            attemptIndex: 0,
            attemptID: UUID(),
            requestID: UUID(),
            documentID: "private-document-id",
            deadlineUptime: 100
        )

        let accepted = await writer.appendTerminal(attempt, outcome: .success)

        XCTAssertFalse(accepted)
        XCTAssertFalse(FileManager.default.fileExists(atPath: outputURL.path))
    }
}
