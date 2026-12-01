import CryptoKit
import Foundation

struct Report: Decodable {
    struct Event: Decodable {
        let event: String
        let count: Int
        let minMS: Double
        let medianMS: Double
        let meanMS: Double
        let maxMS: Double
        let samplesMS: [Double]

        enum CodingKeys: String, CodingKey {
            case event, count
            case minMS = "min_ms"
            case medianMS = "median_ms"
            case meanMS = "mean_ms"
            case maxMS = "max_ms"
            case samplesMS = "samples_ms"
        }
    }
    let schemaVersion: Int
    let metadata: [String: String]
    let events: [Event]

    enum CodingKeys: String, CodingKey {
        case schemaVersion = "schema_version"
        case metadata, events
    }
}

struct ComparisonReceipt: Decodable {
    struct ReportBinding: Decodable {
        let phase: String
        let runID: String
        let reportSHA256: String
        let settingsSHA256: String
        let completionSHA256: String?

        enum CodingKeys: String, CodingKey {
            case phase
            case runID = "run_id"
            case reportSHA256 = "report_sha256"
            case settingsSHA256 = "settings_sha256"
            case completionSHA256 = "completion_sha256"
        }
    }

    let schemaVersion: Int
    let seriesID: String
    let startedAtUnixSeconds: TimeInterval
    let sourceRevision: String
    let buildSHA256: String
    let fixtureSet: String
    let configuration: String
    let settings: [String: String]
    let settingsSHA256: String
    let control: ReportBinding
    let candidate: ReportBinding

    enum CodingKeys: String, CodingKey {
        case schemaVersion = "schema_version"
        case seriesID = "series_id"
        case startedAtUnixSeconds = "started_at_unix_seconds"
        case sourceRevision = "source_revision"
        case buildSHA256 = "build_sha256"
        case fixtureSet = "fixture_set"
        case configuration, settings, control, candidate
        case settingsSHA256 = "settings_sha256"
    }
}

enum VocabularyPreparationCompletionState: String, Decodable {
    case started
    case terminal
}

enum VocabularyPreparationCompletionOutcome: String, Decodable, Equatable {
    case success
    case failure
    case cancelledOrStale = "cancelled_or_stale"
    case incomplete
}

struct VocabularyPreparationCompletionRecord: Decodable, Equatable {
    let schemaVersion: Int
    let captureRunID: String
    let fixtureSlot: Int
    let attemptIndex: Int
    let attemptID: String
    let requestID: String
    let state: VocabularyPreparationCompletionState
    let outcome: VocabularyPreparationCompletionOutcome?

    enum CodingKeys: String, CodingKey {
        case schemaVersion = "schema_version"
        case captureRunID = "capture_run_id"
        case fixtureSlot = "fixture_slot"
        case attemptIndex = "attempt_index"
        case attemptID = "attempt_id"
        case requestID = "request_id"
        case state, outcome
    }
}

struct ValidatedReport {
    let report: Report
    let counts: [String: Int]
    let rows: [String: Report.Event]
}

enum ValidationError: LocalizedError {
    case usage
    case invalid(String)

    var errorDescription: String? {
        switch self {
        case .usage:
            return "usage: validate_perf_capture.swift <synthetic|documents|docx|matrix|interactions|vocabulary-preparation|private> <report.json> [--not-before unix-seconds] [--expected-phase phase] [--control report.json] [--comparison-receipt receipt.json] [--completion completion.jsonl]"
        case .invalid(let message):
            return "Invalid performance capture: \(message)"
        }
    }
}

func require(_ counts: [String: Int], _ event: String, atLeast expected: Int) throws {
    let actual = counts[event] ?? 0
    guard actual >= expected else {
        throw ValidationError.invalid("\(event) needs \(expected) samples, found \(actual)")
    }
}

func forbid(_ counts: [String: Int], _ event: String) throws {
    guard (counts[event] ?? 0) == 0 else {
        throw ValidationError.invalid("\(event) must not be present in this capture phase")
    }
}

func approximatelyEqual(_ lhs: Double, _ rhs: Double, tolerance: Double = 0.11) -> Bool {
    abs(lhs - rhs) <= tolerance
}

func median(_ sorted: [Double]) -> Double {
    let middle = sorted.count / 2
    return sorted.count.isMultiple(of: 2)
        ? (sorted[middle - 1] + sorted[middle]) / 2
        : sorted[middle]
}

func percentile(_ sorted: [Double], _ quantile: Double) -> Double {
    guard sorted.count > 1 else { return sorted[0] }
    let position = min(max(quantile, 0), 1) * Double(sorted.count - 1)
    let lower = Int(position.rounded(.down))
    let upper = Int(position.rounded(.up))
    guard lower != upper else { return sorted[lower] }
    let fraction = position - Double(lower)
    return sorted[lower] + ((sorted[upper] - sorted[lower]) * fraction)
}

func sha256Hex(_ data: Data) -> String {
    SHA256.hash(data: data).map { String(format: "%02x", $0) }.joined()
}

func settingsIdentity(_ settings: [String: String]) -> String {
    let payload = settings.keys.sorted().map { key in
        "\(key)=\(settings[key] ?? "")\n"
    }.joined()
    return sha256Hex(Data(payload.utf8))
}

let requiredComparisonSettings = [
    "LEAFREADER_PERF_OPEN_WAIT",
    "LEAFREADER_VOCABULARY_PREPARATION_WAIT",
    "LEAFVOCAB_PERF_DISABLE_SESSION_RESTORE",
    "LEAFVOCAB_PREPARATION_AUTOMATION_SCOPE",
    "LEAFREADER_DOCX_CACHE_SCOPE",
    "capture_app_bundle",
    "capture_fixture_paths",
    "vocabulary_preparation_completion_evidence",
    "host_architecture"
]

func validateRawSamples(_ row: Report.Event) throws {
    guard row.count == row.samplesMS.count else {
        throw ValidationError.invalid("\(row.event) count \(row.count) does not match \(row.samplesMS.count) raw samples")
    }
    guard !row.samplesMS.isEmpty,
          row.samplesMS.allSatisfy({ $0.isFinite && $0 >= 0 }) else {
        throw ValidationError.invalid("\(row.event) has missing, negative, or non-finite raw samples")
    }
    let sorted = row.samplesMS.sorted()
    let expectedMean = sorted.reduce(0, +) / Double(sorted.count)
    for (name, actual, expected) in [
        ("min_ms", row.minMS, sorted.first!),
        ("median_ms", row.medianMS, median(sorted)),
        ("mean_ms", row.meanMS, expectedMean),
        ("max_ms", row.maxMS, sorted.last!)
    ] where !approximatelyEqual(actual, expected) {
        throw ValidationError.invalid("\(row.event) \(name) does not match its raw samples")
    }
}

func validateReport(
    at url: URL,
    label: String,
    expectedPhase: String? = nil,
    notBefore: TimeInterval? = nil,
    expectedMetadata: [String: String] = [:],
    expectedRunID: String? = nil,
    expectedSHA256: String? = nil
) throws -> ValidatedReport {
    let data: Data
    do {
        data = try Data(contentsOf: url)
    } catch {
        throw ValidationError.invalid("\(label) report could not be read: \(error.localizedDescription)")
    }

    if let expectedSHA256, sha256Hex(data) != expectedSHA256 {
        throw ValidationError.invalid("\(label) report bytes do not match the comparison receipt")
    }
    if let threshold = notBefore {
        let modified = try url.resourceValues(forKeys: [.contentModificationDateKey]).contentModificationDate ?? .distantPast
        guard modified.timeIntervalSince1970 >= threshold else {
            throw ValidationError.invalid("\(label) report predates this capture run")
        }
    }

    let report: Report
    do {
        report = try JSONDecoder().decode(Report.self, from: data)
    } catch {
        throw ValidationError.invalid("\(label) report could not be decoded: \(error.localizedDescription)")
    }
    guard report.schemaVersion == 2 else {
        throw ValidationError.invalid("\(label) report schema_version must be 2 so raw samples are available")
    }
    guard let phase = report.metadata["phase"], !phase.isEmpty, phase != "unclassified" else {
        throw ValidationError.invalid("\(label) report metadata.phase must classify the capture")
    }
    if let expectedPhase, phase != expectedPhase {
        throw ValidationError.invalid("\(label) report metadata.phase is \(phase), expected \(expectedPhase)")
    }
    for requiredMetadata in ["configuration", "source_revision", "build_sha256", "fixture_set", "run_id"] {
        guard let value = report.metadata[requiredMetadata], !value.isEmpty else {
            throw ValidationError.invalid("\(label) report metadata.\(requiredMetadata) is required")
        }
    }
    for (key, expectedValue) in expectedMetadata.sorted(by: { $0.key < $1.key }) {
        guard report.metadata[key] == expectedValue else {
            throw ValidationError.invalid(
                "\(label) report metadata.\(key) is \(report.metadata[key] ?? "missing"), expected \(expectedValue)"
            )
        }
    }
    if let expectedRunID, report.metadata["run_id"] != expectedRunID {
        throw ValidationError.invalid(
            "\(label) report metadata.run_id is \(report.metadata["run_id"] ?? "missing"), expected \(expectedRunID)"
        )
    }
    guard !report.events.isEmpty else {
        throw ValidationError.invalid("\(label) report has no events")
    }

    var counts: [String: Int] = [:]
    var rows: [String: Report.Event] = [:]
    for row in report.events {
        do {
            try validateRawSamples(row)
        } catch ValidationError.invalid(let message) {
            throw ValidationError.invalid("\(label) report \(message)")
        }
        guard rows[row.event] == nil else {
            throw ValidationError.invalid("\(label) report has duplicate \(row.event) row")
        }
        counts[row.event, default: 0] += row.count
        rows[row.event] = row
    }
    return ValidatedReport(report: report, counts: counts, rows: rows)
}

func loadComparisonReceipt(at url: URL) throws -> ComparisonReceipt {
    let receipt: ComparisonReceipt
    do {
        receipt = try JSONDecoder().decode(ComparisonReceipt.self, from: Data(contentsOf: url))
    } catch {
        throw ValidationError.invalid("comparison receipt could not be decoded: \(error.localizedDescription)")
    }
    guard receipt.schemaVersion == 2 else {
        throw ValidationError.invalid("comparison receipt schema_version must be 2")
    }
    for (name, value) in [
        ("series_id", receipt.seriesID),
        ("source_revision", receipt.sourceRevision),
        ("build_sha256", receipt.buildSHA256),
        ("fixture_set", receipt.fixtureSet),
        ("configuration", receipt.configuration),
        ("settings_sha256", receipt.settingsSHA256)
    ] where value.isEmpty {
        throw ValidationError.invalid("comparison receipt \(name) is required")
    }
    guard receipt.startedAtUnixSeconds >= 0 else {
        throw ValidationError.invalid("comparison receipt started_at_unix_seconds must be nonnegative")
    }
    guard receipt.configuration == "release" else {
        throw ValidationError.invalid("comparison receipt configuration must be release")
    }
    guard !receipt.settings.isEmpty,
          receipt.settings.allSatisfy({ !$0.key.isEmpty && !$0.value.isEmpty }) else {
        throw ValidationError.invalid("comparison receipt settings must be nonempty resolved values")
    }
    for key in requiredComparisonSettings where receipt.settings[key]?.isEmpty != false {
        throw ValidationError.invalid("comparison receipt settings.\(key) is required")
    }
    let computedSettingsSHA256 = settingsIdentity(receipt.settings)
    guard computedSettingsSHA256 == receipt.settingsSHA256 else {
        throw ValidationError.invalid("comparison receipt settings_sha256 does not match resolved settings")
    }
    for (name, binding) in [("control", receipt.control), ("candidate", receipt.candidate)] {
        guard !binding.phase.isEmpty, !binding.runID.isEmpty, !binding.reportSHA256.isEmpty else {
            throw ValidationError.invalid("comparison receipt \(name) binding is incomplete")
        }
        guard binding.settingsSHA256 == receipt.settingsSHA256 else {
            throw ValidationError.invalid("comparison receipt \(name) settings identity does not match the series")
        }
        let expectedRunID = "\(receipt.seriesID)-\(binding.phase)"
        guard binding.runID == expectedRunID else {
            throw ValidationError.invalid(
                "comparison receipt \(name) run_id is \(binding.runID), expected \(expectedRunID)"
            )
        }
    }
    guard receipt.control.phase == "control" else {
        throw ValidationError.invalid("comparison receipt control phase must be control")
    }
    guard receipt.candidate.phase == "preparation" else {
        throw ValidationError.invalid("comparison receipt candidate phase must be preparation")
    }
    guard receipt.control.completionSHA256 == nil else {
        throw ValidationError.invalid("comparison receipt control binding must not contain completion evidence")
    }
    guard let completionSHA256 = receipt.candidate.completionSHA256,
          !completionSHA256.isEmpty else {
        throw ValidationError.invalid("comparison receipt candidate completion_sha256 is required")
    }
    return receipt
}

func validateVocabularyPreparationCompletion(
    at url: URL,
    expectedRunID: String,
    expectedSHA256: String
) throws {
    let data: Data
    do {
        data = try Data(contentsOf: url)
    } catch {
        throw ValidationError.invalid("vocabulary preparation completion evidence could not be read")
    }
    guard sha256Hex(data) == expectedSHA256 else {
        throw ValidationError.invalid("vocabulary preparation completion evidence does not match the comparison receipt")
    }
    guard let text = String(data: data, encoding: .utf8) else {
        throw ValidationError.invalid("vocabulary preparation completion evidence is not UTF-8")
    }
    let lines = text.split(whereSeparator: \.isNewline)
    guard !lines.isEmpty else {
        throw ValidationError.invalid("vocabulary preparation completion evidence is empty")
    }

    struct AttemptIdentity: Equatable {
        let fixtureSlot: Int
        let attemptIndex: Int
        let attemptID: String
        let requestID: String
    }
    struct AttemptState {
        let identity: AttemptIdentity
        var terminalOutcome: VocabularyPreparationCompletionOutcome?
    }

    var attemptsByID: [String: AttemptState] = [:]
    var attemptIDBySlotAndIndex: [String: String] = [:]
    let decoder = JSONDecoder()
    for (offset, line) in lines.enumerated() {
        let record: VocabularyPreparationCompletionRecord
        do {
            record = try decoder.decode(
                VocabularyPreparationCompletionRecord.self,
                from: Data(line.utf8)
            )
        } catch {
            throw ValidationError.invalid(
                "vocabulary preparation completion line \(offset + 1) could not be decoded"
            )
        }
        guard record.schemaVersion == 1 else {
            throw ValidationError.invalid("vocabulary preparation completion schema_version must be 1")
        }
        guard record.captureRunID == expectedRunID else {
            throw ValidationError.invalid("vocabulary preparation completion capture_run_id does not match the candidate run")
        }
        guard (0..<6).contains(record.fixtureSlot) else {
            throw ValidationError.invalid("vocabulary preparation completion fixture_slot must be in 0...5")
        }
        guard record.attemptIndex >= 0 else {
            throw ValidationError.invalid("vocabulary preparation completion attempt_index must be nonnegative")
        }
        guard UUID(uuidString: record.attemptID) != nil,
              UUID(uuidString: record.requestID) != nil else {
            throw ValidationError.invalid("vocabulary preparation completion attempt_id and request_id must be UUIDs")
        }
        let identity = AttemptIdentity(
            fixtureSlot: record.fixtureSlot,
            attemptIndex: record.attemptIndex,
            attemptID: record.attemptID.lowercased(),
            requestID: record.requestID.lowercased()
        )
        let slotAttemptKey = "\(record.fixtureSlot):\(record.attemptIndex)"

        switch record.state {
        case .started:
            guard record.outcome == nil else {
                throw ValidationError.invalid("vocabulary preparation started record must not contain an outcome")
            }
            if let existing = attemptsByID[identity.attemptID] {
                guard existing.identity == identity else {
                    throw ValidationError.invalid("vocabulary preparation attempt_id was reused with different identity")
                }
                continue
            }
            if let existingAttemptID = attemptIDBySlotAndIndex[slotAttemptKey],
               existingAttemptID != identity.attemptID {
                throw ValidationError.invalid("vocabulary preparation retry reused a fixture attempt_index")
            }
            attemptIDBySlotAndIndex[slotAttemptKey] = identity.attemptID
            attemptsByID[identity.attemptID] = AttemptState(identity: identity, terminalOutcome: nil)
        case .terminal:
            guard let outcome = record.outcome else {
                throw ValidationError.invalid("vocabulary preparation terminal record requires an outcome")
            }
            guard var attempt = attemptsByID[identity.attemptID] else {
                throw ValidationError.invalid("vocabulary preparation terminal record has no matching started attempt")
            }
            guard attempt.identity == identity else {
                throw ValidationError.invalid("vocabulary preparation terminal record does not match its started attempt")
            }
            if let existingOutcome = attempt.terminalOutcome {
                guard existingOutcome == outcome else {
                    throw ValidationError.invalid("vocabulary preparation attempt has conflicting terminal outcomes")
                }
                continue
            }
            attempt.terminalOutcome = outcome
            attemptsByID[identity.attemptID] = attempt
        }
    }

    let expectedSlots = Set(0..<6)
    let observedSlots = Set(attemptsByID.values.map(\.identity.fixtureSlot))
    guard observedSlots == expectedSlots else {
        throw ValidationError.invalid("vocabulary preparation completion evidence must cover fixture slots 0...5 exactly")
    }
    for slot in 0..<6 {
        let attempts = attemptsByID.values
            .filter { $0.identity.fixtureSlot == slot }
            .sorted { $0.identity.attemptIndex < $1.identity.attemptIndex }
        let indices = attempts.map(\.identity.attemptIndex)
        guard indices == Array(0..<attempts.count) else {
            throw ValidationError.invalid("vocabulary preparation fixture \(slot) has non-contiguous retry indices")
        }
        guard let latest = attempts.last,
              latest.terminalOutcome == .success else {
            throw ValidationError.invalid("vocabulary preparation fixture \(slot) lacks terminal success for its latest attempt")
        }
    }
}

func requireMaximum(_ rows: [String: Report.Event], _ event: String, atMost threshold: Double) throws {
    guard let row = rows[event] else {
        throw ValidationError.invalid("\(event) is required for threshold validation")
    }
    guard row.maxMS <= threshold else {
        throw ValidationError.invalid("\(event) max \(row.maxMS)ms exceeds \(threshold)ms")
    }
}

func requireMedian(_ rows: [String: Report.Event], _ event: String, atMost threshold: Double) throws {
    guard let row = rows[event] else {
        throw ValidationError.invalid("\(event) is required for threshold validation")
    }
    guard row.medianMS <= threshold else {
        throw ValidationError.invalid("\(event) median \(row.medianMS)ms exceeds \(threshold)ms")
    }
}

func requirePercentile(
    _ rows: [String: Report.Event],
    _ event: String,
    quantile: Double,
    atMost threshold: Double
) throws {
    guard let row = rows[event] else {
        throw ValidationError.invalid("\(event) is required for threshold validation")
    }
    let actual = percentile(row.samplesMS.sorted(), quantile)
    guard actual <= threshold else {
        throw ValidationError.invalid(
            "\(event) p\(Int(quantile * 100)) \(actual)ms exceeds \(threshold)ms"
        )
    }
}

do {
    guard CommandLine.arguments.count >= 3,
          let mode = ["synthetic", "documents", "docx", "matrix", "interactions", "vocabulary-preparation", "private"].first(where: { $0 == CommandLine.arguments[1] }) else {
        throw ValidationError.usage
    }
    let url = URL(fileURLWithPath: CommandLine.arguments[2])
    var notBefore: TimeInterval?
    var expectedPhase: String?
    var controlURL: URL?
    var comparisonReceiptURL: URL?
    var completionURL: URL?
    var argumentIndex = 3
    while argumentIndex < CommandLine.arguments.count {
        guard argumentIndex + 1 < CommandLine.arguments.count else { throw ValidationError.usage }
        switch CommandLine.arguments[argumentIndex] {
        case "--not-before":
            guard let value = TimeInterval(CommandLine.arguments[argumentIndex + 1]) else { throw ValidationError.usage }
            notBefore = value
        case "--expected-phase":
            expectedPhase = CommandLine.arguments[argumentIndex + 1]
        case "--control":
            controlURL = URL(fileURLWithPath: CommandLine.arguments[argumentIndex + 1])
        case "--comparison-receipt":
            comparisonReceiptURL = URL(fileURLWithPath: CommandLine.arguments[argumentIndex + 1])
        case "--completion":
            completionURL = URL(fileURLWithPath: CommandLine.arguments[argumentIndex + 1])
        default:
            throw ValidationError.usage
        }
        argumentIndex += 2
    }
    let validatedReport: ValidatedReport
    var validatedControl: ValidatedReport?
    if mode == "vocabulary-preparation" {
        guard let controlURL else {
            throw ValidationError.invalid("vocabulary-preparation mode requires --control")
        }
        guard let comparisonReceiptURL else {
            throw ValidationError.invalid("vocabulary-preparation mode requires --comparison-receipt")
        }
        guard let completionURL else {
            throw ValidationError.invalid("vocabulary-preparation mode requires --completion")
        }
        let receipt = try loadComparisonReceipt(at: comparisonReceiptURL)
        if let expectedPhase, expectedPhase != receipt.candidate.phase {
            throw ValidationError.invalid(
                "--expected-phase \(expectedPhase) does not match comparison receipt candidate phase \(receipt.candidate.phase)"
            )
        }
        let expectedMetadata = [
            "configuration": receipt.configuration,
            "source_revision": receipt.sourceRevision,
            "build_sha256": receipt.buildSHA256,
            "fixture_set": receipt.fixtureSet
        ]
        let comparisonNotBefore = max(notBefore ?? receipt.startedAtUnixSeconds, receipt.startedAtUnixSeconds)
        validatedReport = try validateReport(
            at: url,
            label: "candidate",
            expectedPhase: receipt.candidate.phase,
            notBefore: comparisonNotBefore,
            expectedMetadata: expectedMetadata,
            expectedRunID: receipt.candidate.runID,
            expectedSHA256: receipt.candidate.reportSHA256
        )
        validatedControl = try validateReport(
            at: controlURL,
            label: "control",
            expectedPhase: receipt.control.phase,
            notBefore: comparisonNotBefore,
            expectedMetadata: expectedMetadata,
            expectedRunID: receipt.control.runID,
            expectedSHA256: receipt.control.reportSHA256
        )
        try validateVocabularyPreparationCompletion(
            at: completionURL,
            expectedRunID: receipt.candidate.runID,
            expectedSHA256: receipt.candidate.completionSHA256!
        )
    } else {
        if comparisonReceiptURL != nil {
            throw ValidationError.invalid("--comparison-receipt is only valid for vocabulary-preparation mode")
        }
        if completionURL != nil {
            throw ValidationError.invalid("--completion is only valid for vocabulary-preparation mode")
        }
        validatedReport = try validateReport(
            at: url,
            label: "candidate",
            expectedPhase: expectedPhase,
            notBefore: notBefore
        )
    }

    let report = validatedReport.report
    let counts = validatedReport.counts
    let rows = validatedReport.rows
    let phase = report.metadata["phase"]!
    try require(counts, "launch", atLeast: 1)
    try require(counts, "mainWindow", atLeast: 1)
    switch mode {
    case "synthetic":
        try require(counts, "pdfOpen", atLeast: 2)
        try require(counts, "firstPageDisplay", atLeast: 2)
        try require(counts, "documentVisibleReady", atLeast: 2)
        try require(counts, "pdfVisibleReady", atLeast: 2)
    case "documents", "docx":
        try require(counts, "pdfOpen", atLeast: 1)
        try require(counts, "webDocumentPreparation", atLeast: 2)
        try require(counts, "epubPreparation", atLeast: 1)
        try require(counts, "docxPreparation", atLeast: 1)
        try require(counts, "webOpen", atLeast: 2)
        try require(counts, "webContentReady", atLeast: 2)
        try require(counts, "epubContentReady", atLeast: 1)
        try require(counts, "docxContentReady", atLeast: 1)
        try require(counts, "documentVisibleReady", atLeast: 3)
        try require(counts, "pdfVisibleReady", atLeast: 1)
        try require(counts, "epubVisibleReady", atLeast: 1)
        try require(counts, "docxVisibleReady", atLeast: 1)
        if mode == "docx" {
            try require(counts, "docxFingerprint", atLeast: 1)
            try require(counts, "docxCacheLookup", atLeast: 1)
            if phase == "cold" {
                try require(counts, "docxArchiveExtraction", atLeast: 1)
                try require(counts, "docxRelationshipParse", atLeast: 1)
                try require(counts, "docxXMLRender", atLeast: 1)
                try require(counts, "docxCacheCommit", atLeast: 1)
                try forbid(counts, "docxCacheHitLoad")
            } else if phase == "warm" {
                try require(counts, "docxCacheHitLoad", atLeast: 1)
                try forbid(counts, "docxArchiveExtraction")
                try forbid(counts, "docxRelationshipParse")
                try forbid(counts, "docxXMLRender")
                try forbid(counts, "docxCacheCommit")
            } else {
                throw ValidationError.invalid("DOCX capture phase must be cold or warm")
            }
        }
    case "matrix":
        try require(counts, "pdfOpen", atLeast: 3)
        try require(counts, "webDocumentPreparation", atLeast: 2)
        try require(counts, "epubPreparation", atLeast: 2)
        try require(counts, "webOpen", atLeast: 2)
        try require(counts, "webContentReady", atLeast: 2)
        try require(counts, "epubContentReady", atLeast: 2)
        try require(counts, "documentVisibleReady", atLeast: 5)
        try require(counts, "pdfVisibleReady", atLeast: 3)
        try require(counts, "epubVisibleReady", atLeast: 2)
    case "interactions":
        for event in [
            "searchAcknowledgement", "searchFirstVisibleResult", "searchCancellationResponse",
            "searchResultNavigation", "vocabularySaveAcknowledgement",
            "vocabularyOccurrenceQuery", "visibleHighlightMaterialization",
            "pdfZoomHighlightUpdate", "webFontHighlightUpdate", "mainThreadUninterruptedWork",
            "idleScrollFrame", "backgroundIndexScrollFrame"
        ] {
            try require(counts, event, atLeast: 1)
        }
        try requireMaximum(rows, "searchAcknowledgement", atMost: 16)
        try requireMaximum(rows, "searchFirstVisibleResult", atMost: 50)
        try requireMaximum(rows, "searchCancellationResponse", atMost: 50)
        try requireMaximum(rows, "vocabularySaveAcknowledgement", atMost: 50)
        try requireMedian(rows, "vocabularyOccurrenceQuery", atMost: 10)
        try requireMaximum(rows, "visibleHighlightMaterialization", atMost: 100)
        try requirePercentile(rows, "mainThreadUninterruptedWork", quantile: 0.95, atMost: 16)
        let idleP95 = percentile(rows["idleScrollFrame"]!.samplesMS.sorted(), 0.95)
        let backgroundP95 = percentile(rows["backgroundIndexScrollFrame"]!.samplesMS.sorted(), 0.95)
        guard backgroundP95 <= idleP95 + 8 else {
            throw ValidationError.invalid(
                "background indexing adds \(backgroundP95 - idleP95)ms to p95 paging delay (limit 8ms)"
            )
        }
    case "vocabulary-preparation":
        try require(counts, "pdfVisibleReady", atLeast: 2)
        try require(counts, "epubVisibleReady", atLeast: 2)
        try require(counts, "docxVisibleReady", atLeast: 2)
        try require(counts, "documentVisibleReady", atLeast: 6)
        try require(counts, "vocabularyPreparationInventoryBuild", atLeast: 6)
        try require(counts, "vocabularyAssessmentAdvance", atLeast: 120)
        for event in [
            "vocabularyAnswerToLearningContentVisible",
            "vocabularyContinueToNextWordVisible",
            "vocabularyContinueToNextWordAnswerable",
            "vocabularyKnownVerificationToNextWordAnswerable"
        ] {
            try require(counts, event, atLeast: 1)
        }
        try require(counts, "vocabularyPreparationResults", atLeast: 6)
        try require(counts, "vocabularyPreparationImport", atLeast: 6)
        try require(counts, "mainThreadUninterruptedWork", atLeast: 6)
        try requirePercentile(rows, "mainThreadUninterruptedWork", quantile: 0.95, atMost: 16)
        guard let control = validatedControl else {
            throw ValidationError.invalid("vocabulary-preparation comparison context was not validated")
        }
        try require(control.counts, "launch", atLeast: 1)
        try require(control.counts, "mainWindow", atLeast: 1)
        try require(control.counts, "documentVisibleReady", atLeast: 6)
        try require(control.counts, "pdfVisibleReady", atLeast: 2)
        try require(control.counts, "epubVisibleReady", atLeast: 2)
        try require(control.counts, "docxVisibleReady", atLeast: 2)
        let controlRows = control.rows
        for event in ["documentVisibleReady", "pdfVisibleReady", "epubVisibleReady", "docxVisibleReady"] {
            guard let current = rows[event], let baseline = controlRows[event] else {
                throw ValidationError.invalid("both preparation and control reports need \(event)")
            }
            let allowance = max(baseline.medianMS * 0.10, 50)
            guard current.medianMS <= baseline.medianMS + allowance else {
                throw ValidationError.invalid(
                    "\(event) median \(current.medianMS)ms exceeds control \(baseline.medianMS)ms + \(allowance)ms"
                )
            }
        }
    case "private":
        try require(counts, "pdfOpen", atLeast: 1)
        try require(counts, "webOpen", atLeast: 2)
        try require(counts, "webContentReady", atLeast: 2)
        try require(counts, "documentVisibleReady", atLeast: 3)
        try require(counts, "pdfVisibleReady", atLeast: 1)
        try require(counts, "epubVisibleReady", atLeast: 1)
        try require(counts, "docxVisibleReady", atLeast: 1)
        for event in ["shelfOpen", "notesOpen", "vocabularyLibraryOpen", "aiPanelExpand", "selectionToolbar", "aiFirstToken", "aiStreaming", "themeSwitch"] {
            try require(counts, event, atLeast: 1)
        }
    default:
        fatalError("validated above")
    }
    print("Validated \(mode) performance capture: \(url.path)")
} catch {
    FileHandle.standardError.write(Data((error.localizedDescription + "\n").utf8))
    exit(1)
}
