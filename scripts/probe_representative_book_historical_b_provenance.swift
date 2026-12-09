import Foundation
import LeafReaderCore
import NaturalLanguage

// This runner compiles against a separately instrumented archive of historical B.
// Raw observations are written only to the caller's private .build directory.
private final class ObservationBuffer: @unchecked Sendable {
    private let lock = NSLock()
    private var entries: [VocabularyHistoricalBProvenance] = []

    func append(_ entry: VocabularyHistoricalBProvenance) {
        lock.lock()
        entries.append(entry)
        lock.unlock()
    }

    func snapshot() -> [VocabularyHistoricalBProvenance] {
        lock.lock()
        defer { lock.unlock() }
        return entries.sorted {
            if $0.unitIndex != $1.unitIndex { return $0.unitIndex < $1.unitIndex }
            if $0.utf16Location != $1.utf16Location {
                return $0.utf16Location < $1.utf16Location
            }
            return $0.utf16Length < $1.utf16Length
        }
    }
}

private final class POSObservationBuffer: @unchecked Sendable {
    private let lock = NSLock()
    private var entries: [VocabularyHistoricalBPOSObservation] = []

    func append(_ entry: VocabularyHistoricalBPOSObservation) {
        lock.lock()
        entries.append(entry)
        lock.unlock()
    }

    func snapshot() -> [VocabularyHistoricalBPOSObservation] {
        lock.lock()
        defer { lock.unlock() }
        return entries.sorted {
            if $0.unitIndex != $1.unitIndex { return $0.unitIndex < $1.unitIndex }
            if $0.utf16Location != $1.utf16Location {
                return $0.utf16Location < $1.utf16Location
            }
            return $0.utf16Length < $1.utf16Length
        }
    }
}

private struct ObservedOccurrence: Encodable {
    let sampledUnitIndex: Int
    let utf16Location: Int
    let utf16Length: Int
    let surface: String
    let anchorKey: String
}

private struct ProvenanceOutput: Encodable {
    let schemaVersion: Int
    let checkpointRevision: String
    let sourceSHA256: String
    let sampledTextSHA256: String
    let records: [ObservedOccurrence]
    let observations: [VocabularyHistoricalBProvenance]
    let posObservations: [VocabularyHistoricalBPOSObservation]
}

@main
private enum HistoricalBProvenanceCLI {
    static func main() throws {
        guard CommandLine.arguments.count == 3 else {
            throw RepresentativeBookCheckpointExportError.invalid(
                "usage: historical-b-probe <bundle.json> <private-output.json>"
            )
        }
        let bundle = try representativeBookReadBundle(CommandLine.arguments[1])
        guard bundle.dataRole == "development" else {
            throw RepresentativeBookCheckpointExportError.invalid(
                "historical B provenance probe requires development evidence"
            )
        }
        let buffer = ObservationBuffer()
        let posBuffer = POSObservationBuffer()
        guard let index = VocabularyDocumentLemmaIndex(
            texts: bundle.sampledTexts,
            language: NLLanguage(rawValue: bundle.languageCode),
            maximumWorkerCount: 1,
            onHistoricalBProvenance: { buffer.append($0) },
            onHistoricalBPOS: { posBuffer.append($0) }
        ) else {
            throw RepresentativeBookCheckpointExportError.invalid(
                "historical B provenance index could not build"
            )
        }
        // Historical B exports the occurrence projection after lexicalSummaries
        // promotes compatible exact-surface base forms to resolved lemma anchors.
        // Reading lexicalOccurrenceAnalyses directly skips that promotion.
        var preparedOccurrences: [VocabularyOccurrenceAnalysis] = []
        _ = index.lexicalSummaries(onPreparedOccurrences: { preparedOccurrences = $0 })
        let records = preparedOccurrences.map { occurrence in
            ObservedOccurrence(
                sampledUnitIndex: occurrence.sourceRange.unitIndex,
                utf16Location: occurrence.sourceRange.utf16Location,
                utf16Length: occurrence.sourceRange.utf16Length,
                surface: occurrence.surface,
                anchorKey: occurrence.anchor.canonicalKey
            )
        }
        let output = ProvenanceOutput(
            schemaVersion: 2,
            checkpointRevision: "ac321721cdd52d966cc859040106feb544a67735",
            sourceSHA256: bundle.sourceSHA256,
            sampledTextSHA256: bundle.sampledTextSHA256,
            records: records,
            observations: buffer.snapshot(),
            posObservations: posBuffer.snapshot()
        )
        let encoder = JSONEncoder()
        encoder.outputFormatting = [.prettyPrinted, .sortedKeys, .withoutEscapingSlashes]
        var data = try encoder.encode(output)
        data.append(0x0A)
        try data.write(
            to: URL(fileURLWithPath: CommandLine.arguments[2]),
            options: .atomic
        )
    }
}
