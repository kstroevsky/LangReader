import CryptoKit
import Foundation
import LeafReaderCore
import PDFKit

enum RepresentativeBookSourceError: Error, CustomStringConvertible {
    case invalid(String)

    var description: String {
        switch self {
        case .invalid(let message): message
        }
    }
}

struct RepresentativeBookSampledSource {
    let documentFormat: String
    let sourceUnitKind: String
    let sourceUnitCount: Int
    let eligibleSourceUnitCount: Int
    let selectionEligibleSourceUnitCount: Int
    let sampledUnitNumbers: [Int]
    let sampledTexts: [String]
    let unitSelectionPolicy: String
}

struct RepresentativeBookSourceWindow: Codable, Equatable {
    let sourceUnitNumber: Int
    let utf16Location: Int
    let utf16Length: Int
    let sourceUnitUTF16Length: Int
    let sampledSpanFraction: Double
}

enum RepresentativeBookSourceSupport {
    static let epubChunkCharacterLimit = 8_000

    static func sampledUnitIndexes(
        unitCount: Int,
        requestedCount: Int,
        selectionSeed: String? = nil
    ) -> [Int] {
        guard unitCount > 0, requestedCount > 0 else { return [] }
        let count = min(unitCount, requestedCount)
        if let selectionSeed {
            return (0..<unitCount)
                .sorted { lhs, rhs in
                    let lhsKey = unitSelectionKey(seed: selectionSeed, index: lhs)
                    let rhsKey = unitSelectionKey(seed: selectionSeed, index: rhs)
                    if lhsKey != rhsKey { return lhsKey < rhsKey }
                    return lhs < rhs
                }
                .prefix(count)
                .sorted()
        }
        let start = unitCount >= 20 ? Int((Double(unitCount - 1) * 0.05).rounded()) : 0
        let end = unitCount >= 20 ? Int((Double(unitCount - 1) * 0.95).rounded()) : unitCount - 1
        guard count > 1, end > start else { return [(start + end) / 2] }

        let span = Double(end - start)
        var result: [Int] = []
        var seen = Set<Int>()
        for ordinal in 0..<count {
            let fraction = Double(ordinal) / Double(count - 1)
            let index = start + Int((span * fraction).rounded())
            if seen.insert(index).inserted {
                result.append(index)
            }
        }
        return result
    }

    static func sample(
        sourceURL: URL,
        requestedCount: Int,
        selectionSeed: String? = nil,
        excludedUnitNumbers: Set<Int> = []
    ) throws -> RepresentativeBookSampledSource {
        guard excludedUnitNumbers.isEmpty || selectionSeed != nil else {
            throw RepresentativeBookSourceError.invalid("source-unit exclusions require a selection seed")
        }
        switch sourceURL.pathExtension.lowercased() {
        case "pdf":
            return try samplePDF(
                sourceURL,
                requestedCount: requestedCount,
                selectionSeed: selectionSeed,
                excludedUnitNumbers: excludedUnitNumbers
            )
        case "epub":
            return try sampleEPUB(
                sourceURL,
                requestedCount: requestedCount,
                selectionSeed: selectionSeed,
                excludedUnitNumbers: excludedUnitNumbers
            )
        default:
            throw RepresentativeBookSourceError.invalid(
                "representative-book source must be PDF or EPUB: \(sourceURL.lastPathComponent)"
            )
        }
    }

    static func texts(
        sourceURL: URL,
        sourceUnitKind: String,
        sourceUnitCount: Int,
        unitNumbers: [Int],
        windows: [RepresentativeBookSourceWindow]? = nil
    ) throws -> [String] {
        let fullTexts: [String]
        switch sourceURL.pathExtension.lowercased() {
        case "pdf":
            guard sourceUnitKind == "pdf-page",
                  let document = PDFDocument(url: sourceURL),
                  document.pageCount == sourceUnitCount else {
                throw RepresentativeBookSourceError.invalid("PDF source units do not match annotation provenance")
            }
            fullTexts = try unitNumbers.map { number in
                guard number >= 1,
                      number <= document.pageCount,
                      let text = document.page(at: number - 1)?.string,
                      !text.trimmingCharacters(in: .whitespacesAndNewlines).isEmpty else {
                    throw RepresentativeBookSourceError.invalid(
                        "sampled PDF page \(number) is unavailable or has no text"
                    )
                }
                return text
            }
        case "epub":
            guard sourceUnitKind == "epub-paragraph-pack-v1" else {
                throw RepresentativeBookSourceError.invalid("EPUB source-unit policy changed")
            }
            let document = try WebDocumentLoader.load(url: sourceURL)
            let plainText = document.plainTextLoader?() ?? document.plainText
            let units = epubTextUnits(plainText)
            guard units.count == sourceUnitCount else {
                throw RepresentativeBookSourceError.invalid("EPUB source units do not match annotation provenance")
            }
            fullTexts = try unitNumbers.map { number in
                guard number >= 1, number <= units.count else {
                    throw RepresentativeBookSourceError.invalid("sampled EPUB unit \(number) is unavailable")
                }
                return units[number - 1]
            }
        default:
            throw RepresentativeBookSourceError.invalid(
                "representative-book source must be PDF or EPUB: \(sourceURL.lastPathComponent)"
            )
        }
        guard let windows else { return fullTexts }
        guard windows.count == fullTexts.count else {
            throw RepresentativeBookSourceError.invalid(
                "sampled source-window count does not match sampled source units"
            )
        }
        return try zip(zip(unitNumbers, fullTexts), windows).map { pair, window in
            let (unitNumber, text) = pair
            guard window.sourceUnitNumber == unitNumber else {
                throw RepresentativeBookSourceError.invalid(
                    "sampled source-window unit does not match sampled-unit provenance"
                )
            }
            return try windowText(in: text, window: window)
        }
    }

    static func deterministicWindow(
        text: String,
        sourceUnitNumber: Int,
        maximumUTF16Length: Int,
        selectionSeed: String
    ) throws -> (window: RepresentativeBookSourceWindow, text: String) {
        guard maximumUTF16Length > 0 else {
            throw RepresentativeBookSourceError.invalid(
                "ordinary-occurrence window length must be positive"
            )
        }
        let nsText = text as NSString
        let sourceLength = nsText.length
        guard sourceLength > 0 else {
            throw RepresentativeBookSourceError.invalid(
                "ordinary-occurrence source unit is empty"
            )
        }
        let targetLength = min(sourceLength, maximumUTF16Length)
        let maximumStart = sourceLength - targetLength
        let digest = SHA256.hash(
            data: Data("\(selectionSeed)|window|\(sourceUnitNumber)".utf8)
        )
        let randomValue = digest.prefix(8).reduce(UInt64(0)) { value, byte in
            (value << 8) | UInt64(byte)
        }
        let rawStart = maximumStart == 0
            ? 0
            : Int(randomValue % UInt64(maximumStart + 1))
        let rawEnd = min(sourceLength, rawStart + targetLength)
        let start = adjustedWindowStart(nsText, rawStart: rawStart, rawEnd: rawEnd)
        let end = adjustedWindowEnd(nsText, start: start, rawEnd: rawEnd)
        guard (rawStart == 0 || start > rawStart),
              (rawEnd == sourceLength || end < rawEnd),
              end > start else {
            throw RepresentativeBookSourceError.invalid(
                "ordinary-occurrence window has no complete token-bounded span"
            )
        }
        let range = NSRange(location: start, length: end - start)
        let window = RepresentativeBookSourceWindow(
            sourceUnitNumber: sourceUnitNumber,
            utf16Location: range.location,
            utf16Length: range.length,
            sourceUnitUTF16Length: sourceLength,
            sampledSpanFraction: Double(range.length) / Double(sourceLength)
        )
        return (window, nsText.substring(with: range))
    }

    static func epubTextUnits(_ text: String, characterLimit: Int = epubChunkCharacterLimit) -> [String] {
        guard characterLimit > 0 else { return [] }
        let normalized = text
            .replacingOccurrences(of: "\r\n", with: "\n")
            .replacingOccurrences(of: "\r", with: "\n")
        let paragraphs = normalized
            .components(separatedBy: "\n")
            .map { $0.trimmingCharacters(in: .whitespacesAndNewlines) }
            .filter { !$0.isEmpty }

        var units: [String] = []
        var current = ""

        func flush() {
            guard !current.isEmpty else { return }
            units.append(current)
            current = ""
        }

        for paragraph in paragraphs {
            var remainder = paragraph
            while remainder.count > characterLimit {
                flush()
                let split = remainder.index(remainder.startIndex, offsetBy: characterLimit)
                units.append(String(remainder[..<split]))
                remainder = String(remainder[split...])
            }
            guard !remainder.isEmpty else { continue }
            let separatorCount = current.isEmpty ? 0 : 1
            if current.count + separatorCount + remainder.count > characterLimit {
                flush()
            }
            current += current.isEmpty ? remainder : "\n\(remainder)"
        }
        flush()
        return units
    }

    static func sampledReadablePDFPages(
        _ pageTexts: [String?],
        requestedCount: Int,
        selectionSeed: String? = nil,
        excludedUnitNumbers: Set<Int> = []
    ) -> [(number: Int, text: String)] {
        let readable = pageTexts.enumerated().compactMap { index, text -> (number: Int, text: String)? in
            guard let text,
                  !text.trimmingCharacters(in: .whitespacesAndNewlines).isEmpty else {
                return nil
            }
            return (index + 1, text)
        }.filter { !excludedUnitNumbers.contains($0.number) }
        let indexes = sampledUnitIndexes(
            unitCount: readable.count,
            requestedCount: requestedCount,
            selectionSeed: selectionSeed
        )
        return indexes.map { readable[$0] }
    }

    private static func samplePDF(
        _ sourceURL: URL,
        requestedCount: Int,
        selectionSeed: String?,
        excludedUnitNumbers: Set<Int>
    ) throws -> RepresentativeBookSampledSource {
        guard let document = PDFDocument(url: sourceURL), document.pageCount > 0 else {
            throw RepresentativeBookSourceError.invalid("PDFKit could not open the document")
        }
        let pageTexts = (0..<document.pageCount).map { document.page(at: $0)?.string }
        let readableCount = pageTexts.reduce(into: 0) { count, text in
            if let text, !text.trimmingCharacters(in: .whitespacesAndNewlines).isEmpty {
                count += 1
            }
        }
        let readableNumbers = Set(pageTexts.enumerated().compactMap { index, text -> Int? in
            guard let text, !text.trimmingCharacters(in: .whitespacesAndNewlines).isEmpty else {
                return nil
            }
            return index + 1
        })
        guard excludedUnitNumbers.isSubset(of: readableNumbers) else {
            throw RepresentativeBookSourceError.invalid("excluded PDF unit is not an eligible source page")
        }
        let sampledPages = sampledReadablePDFPages(
            pageTexts,
            requestedCount: requestedCount,
            selectionSeed: selectionSeed,
            excludedUnitNumbers: excludedUnitNumbers
        )
        guard !sampledPages.isEmpty else {
            throw RepresentativeBookSourceError.invalid("PDFKit extracted no readable text from the document")
        }
        return RepresentativeBookSampledSource(
            documentFormat: "pdf",
            sourceUnitKind: "pdf-page",
            sourceUnitCount: document.pageCount,
            eligibleSourceUnitCount: readableCount,
            selectionEligibleSourceUnitCount: readableCount - excludedUnitNumbers.count,
            sampledUnitNumbers: sampledPages.map(\.number),
            sampledTexts: sampledPages.map(\.text),
            unitSelectionPolicy: excludedUnitNumbers.isEmpty
                ? (selectionSeed == nil ? "deterministic-even-spacing-v1" : "seeded-sha256-eligible-unit-v1")
                : "seeded-sha256-eligible-unit-exclusions-v1"
        )
    }

    private static func sampleEPUB(
        _ sourceURL: URL,
        requestedCount: Int,
        selectionSeed: String?,
        excludedUnitNumbers: Set<Int>
    ) throws -> RepresentativeBookSampledSource {
        let document = try WebDocumentLoader.load(url: sourceURL)
        let plainText = document.plainTextLoader?() ?? document.plainText
        let units = epubTextUnits(plainText)
        guard !units.isEmpty else {
            throw RepresentativeBookSourceError.invalid("LeafReader extracted no readable EPUB text")
        }
        guard excludedUnitNumbers.allSatisfy({ $0 >= 1 && $0 <= units.count }) else {
            throw RepresentativeBookSourceError.invalid("excluded EPUB unit is outside the source")
        }
        let eligibleIndexes = units.indices.filter { !excludedUnitNumbers.contains($0 + 1) }
        let indexes = sampledUnitIndexes(
            unitCount: eligibleIndexes.count,
            requestedCount: requestedCount,
            selectionSeed: selectionSeed
        )
        let sampledIndexes = indexes.map { eligibleIndexes[$0] }
        return RepresentativeBookSampledSource(
            documentFormat: "epub",
            sourceUnitKind: "epub-paragraph-pack-v1",
            sourceUnitCount: units.count,
            eligibleSourceUnitCount: units.count,
            selectionEligibleSourceUnitCount: eligibleIndexes.count,
            sampledUnitNumbers: sampledIndexes.map { $0 + 1 },
            sampledTexts: sampledIndexes.map { units[$0] },
            unitSelectionPolicy: excludedUnitNumbers.isEmpty
                ? (selectionSeed == nil ? "deterministic-even-spacing-v1" : "seeded-sha256-eligible-unit-v1")
                : "seeded-sha256-eligible-unit-exclusions-v1"
        )
    }

    private static func unitSelectionKey(seed: String, index: Int) -> String {
        SHA256.hash(data: Data("\(seed)|\(index)".utf8))
            .map { String(format: "%02x", $0) }
            .joined()
    }

    static func windowText(
        in source: String,
        window: RepresentativeBookSourceWindow
    ) throws -> String {
        let nsText = source as NSString
        guard window.sourceUnitUTF16Length == nsText.length,
              window.utf16Location >= 0,
              window.utf16Length > 0,
              window.utf16Location + window.utf16Length <= nsText.length else {
            throw RepresentativeBookSourceError.invalid(
                "sampled source-window range does not match source-unit provenance"
            )
        }
        return nsText.substring(
            with: NSRange(location: window.utf16Location, length: window.utf16Length)
        )
    }

    private static func adjustedWindowStart(
        _ text: NSString,
        rawStart: Int,
        rawEnd: Int
    ) -> Int {
        guard rawStart > 0, rawStart < rawEnd else { return rawStart }
        for index in rawStart..<rawEnd where isWhitespace(text.character(at: index)) {
            return index + 1
        }
        return rawStart
    }

    private static func adjustedWindowEnd(
        _ text: NSString,
        start: Int,
        rawEnd: Int
    ) -> Int {
        guard rawEnd < text.length, rawEnd > start else { return rawEnd }
        for index in stride(from: rawEnd - 1, through: start, by: -1)
        where isWhitespace(text.character(at: index)) {
            return index
        }
        return rawEnd
    }

    private static func isWhitespace(_ codeUnit: unichar) -> Bool {
        guard let scalar = UnicodeScalar(codeUnit) else { return false }
        return CharacterSet.whitespacesAndNewlines.contains(scalar)
    }
}
