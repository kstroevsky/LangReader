import CryptoKit
import Foundation
import LeafReaderCore
import PDFKit

/// Development-only companion for checking full-document detection against a
/// hash-bound historical sampled bundle. Results must remain in private storage.
private struct FrozenLanguageBundle: Decodable {
    let sourceSHA256: String
    let sampledTextSHA256: String
    let sampledTexts: [String]
}

@main
private enum NaturalLanguageRoutingProbe {
    static func main() throws {
        let arguments = Array(CommandLine.arguments.dropFirst())
        if arguments.first == "--pdfkit-failure" {
            guard arguments.count == 4 else {
                throw ProbeError.invalid("expected PDF source, expected SHA-256 and private output")
            }
            try diagnosePDFKitFailure(
                sourceURL: URL(fileURLWithPath: arguments[1]),
                expectedSHA256: arguments[2],
                outputURL: URL(fileURLWithPath: arguments[3])
            )
            return
        }
        guard arguments.count == 3 else {
            throw ProbeError.invalid("expected source, frozen bundle and private output")
        }
        let sourceURL = URL(fileURLWithPath: arguments[0])
        let bundleURL = URL(fileURLWithPath: arguments[1])
        let outputURL = URL(fileURLWithPath: arguments[2])
        let bundle = try JSONDecoder().decode(
            FrozenLanguageBundle.self,
            from: Data(contentsOf: bundleURL)
        )
        guard sha256(try Data(contentsOf: sourceURL)) == bundle.sourceSHA256 else {
            throw ProbeError.invalid("source digest differs from frozen bundle")
        }
        let sampledBytes = Data(bundle.sampledTexts.joined(separator: "\n\u{001E}\n").utf8)
        guard sha256(sampledBytes) == bundle.sampledTextSHA256 else {
            throw ProbeError.invalid("sampled text digest differs from frozen bundle")
        }

        let completeTexts: [String]
        switch sourceURL.pathExtension.lowercased() {
        case "pdf":
            guard let pdf = PDFDocument(url: sourceURL), pdf.pageCount > 0 else {
                throw ProbeError.invalid("PDF extraction unavailable")
            }
            completeTexts = (0..<pdf.pageCount).map { pdf.page(at: $0)?.string ?? "" }
        case "epub":
            let web = try WebDocumentLoader.load(url: sourceURL)
            completeTexts = [web.plainText.isEmpty ? (web.plainTextLoader?() ?? "") : web.plainText]
        default:
            throw ProbeError.invalid("unsupported source format")
        }

        let recognizer = AppleVocabularyLanguageRecognizer.shared
        func detect(_ texts: [String]) -> VocabularyLanguageResolution {
            VocabularyLanguageDetector.resolution(
                pageCount: texts.count,
                pageText: { texts.indices.contains($0) ? texts[$0] : nil },
                recognizer: recognizer
            )
        }
        var output: [String: Any] = [
            "sourceSHA256": bundle.sourceSHA256,
            "sampledTextSHA256": bundle.sampledTextSHA256,
            "completeDocumentTextSHA256": sha256(Data(completeTexts.joined(separator: "\n\u{001E}\n").utf8)),
            "completeDocumentUnitCount": completeTexts.count,
            "sampledUnitCount": bundle.sampledTexts.count,
            "completeDocument": decision(detect(completeTexts)),
            "frozenSample": decision(detect(bundle.sampledTexts)),
            "languageRecognizer": "AppleVocabularyLanguageRecognizer adapter-policy-v1",
            "languageDetector": "VocabularyLanguageDetector.resolution(pageCount:pageText:recognizer:)",
            "sourceExtraction": "PDFKit pages or WebDocumentLoader EPUB plain text",
        ]
        if sourceURL.pathExtension.lowercased() == "epub", let plainText = completeTexts.first {
            // Auxiliary region diagnostics help distinguish front-matter bias
            // from disagreement throughout the same extracted EPUB text.
            let length = plainText.count
            let windowSize = VocabularyLanguageDetector.maxSampleCharacters
            let offsets = [
                "middle": max(0, (length - windowSize) / 2),
                "end": max(0, length - windowSize),
            ]
            var windows: [String: Any] = [:]
            for (name, offset) in offsets {
                let start = plainText.index(plainText.startIndex, offsetBy: offset)
                let excerpt = String(plainText[start...].prefix(windowSize))
                windows[name] = decision(VocabularyLanguageDetector.resolution(
                    forSample: excerpt,
                    recognizer: recognizer
                ))
            }
            output["completeDocumentCharacterCount"] = length
            output["epubAuxiliaryRegionDetection"] = windows
        }
        let bytes = try JSONSerialization.data(withJSONObject: output, options: [.prettyPrinted, .sortedKeys])
        try bytes.write(to: outputURL, options: .atomic)
    }

    private static func diagnosePDFKitFailure(
        sourceURL: URL,
        expectedSHA256: String,
        outputURL: URL
    ) throws {
        guard sourceURL.pathExtension.lowercased() == "pdf",
              sha256(try Data(contentsOf: sourceURL)) == expectedSHA256 else {
            throw ProbeError.invalid("PDF source format or frozen digest differs")
        }
        guard let document = PDFDocument(url: sourceURL), document.pageCount > 0 else {
            throw ProbeError.invalid("PDFKit cannot open the frozen development PDF")
        }
        var readablePages = 0
        var presentPages = 0
        var totalUTF16 = 0
        var longestPageUTF16 = 0
        var firstPageUTF16 = 0
        var lastPageUTF16 = 0
        for index in 0..<document.pageCount {
            let page = document.page(at: index)
            if page != nil { presentPages += 1 }
            let text = (page?.string ?? "").trimmingCharacters(in: .whitespacesAndNewlines)
            let length = text.utf16.count
            if length > 0 { readablePages += 1 }
            totalUTF16 += length
            longestPageUTF16 = max(longestPageUTF16, length)
            if index == 0 { firstPageUTF16 = length }
            if index == document.pageCount - 1 { lastPageUTF16 = length }
        }
        let output: [String: Any] = [
            "sourceSHA256": expectedSHA256,
            "sourceExtraction": "PDFKit PDFPage.string trimmed of whitespace",
            "opened": true,
            "pageCount": document.pageCount,
            "presentPageCount": presentPages,
            "readablePageCount": readablePages,
            "totalExtractedUTF16": totalUTF16,
            "longestPageUTF16": longestPageUTF16,
            "firstPageUTF16": firstPageUTF16,
            "lastPageUTF16": lastPageUTF16,
            "isEncrypted": document.isEncrypted,
            "isLocked": document.isLocked,
            "metadataFieldCount": document.documentAttributes?.count ?? 0,
        ]
        let bytes = try JSONSerialization.data(withJSONObject: output, options: [.prettyPrinted, .sortedKeys])
        try bytes.write(to: outputURL, options: .atomic)
    }

    private static func decision(_ resolution: VocabularyLanguageResolution) -> [String: Any] {
        switch resolution {
        case .resolved(let resolved):
            return ["status": "resolved", "language": resolved.id.bcp47]
        case .undetermined(let evidence):
            return [
                "status": "undetermined",
                "reason": evidence.undeterminedReason?.rawValue ?? "unknown",
            ]
        }
    }

    private static func sha256(_ data: Data) -> String {
        SHA256.hash(data: data).map { String(format: "%02x", $0) }.joined()
    }

    private enum ProbeError: Error {
        case invalid(String)
    }
}
