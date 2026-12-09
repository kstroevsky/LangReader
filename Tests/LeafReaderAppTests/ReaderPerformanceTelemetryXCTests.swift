import XCTest
@testable import LeafReaderApp

@MainActor
final class ReaderPerformanceTelemetryXCTests: XCTestCase {
    func testVocabularyMilestoneUsesStableAggregateOnlyContract() {
        XCTAssertEqual(VocabularyPreparationTelemetryStage.inventory.rawValue, "inventory")
        XCTAssertEqual(VocabularyPreparationTelemetryOutcome.completed.rawValue, "completed")

        ReaderPerformance.logVocabularyPreparation(
            .inventory,
            milliseconds: 12.5,
            itemCount: 400,
            auxiliaryCount: 8
        )
    }

    func testMainThreadWorkTimingUsesInjectedClockAndDisabledModeIsNoOp() {
        var now = 1.0
        var samples: [Double] = []
        let timing = ReaderMainThreadWorkTiming(
            isEnabled: { true },
            clock: { now },
            sink: { samples.append($0) }
        )

        let span = timing.begin()
        now = 1.007
        timing.end(span)

        XCTAssertEqual(samples.count, 1)
        XCTAssertEqual(samples[0], 7, accuracy: 0.000_001)

        let disabled = ReaderMainThreadWorkTiming(
            isEnabled: { false },
            clock: { XCTFail("disabled timing read the clock"); return 0 },
            sink: { _ in XCTFail("disabled timing emitted a sample") }
        )
        let inactiveSpan = disabled.begin()
        disabled.end(inactiveSpan)
    }
}
