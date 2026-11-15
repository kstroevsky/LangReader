import CryptoKit
import Foundation
import LeafReaderCore
import PDFKit

/// Connects licensed controlled source bytes to both the production complete-
/// document detector and the checkpoint exporter's sampled-text input. The
/// resulting bundle is a development fixture, without annotation or human gold.
@main
private enum ControlledLanguageFixtureCLI {
    static func main() throws {
        let args = Array(CommandLine.arguments.dropFirst())
        guard args.count == 5 else {
            throw RepresentativeBookSourceError.invalid(
                "usage: controlled-language-fixture <source> <alias> <language> <bundle.json> <probe.json>"
            )
        }
        let source = URL(fileURLWithPath: args[0])
        let alias = args[1]
        let declaredLanguage = args[2]
        let bundleURL = URL(fileURLWithPath: args[3])
        let probeURL = URL(fileURLWithPath: args[4])
        let sourceHash = hash(try Data(contentsOf: source))

        let completeText: [String]
        let sampledTexts: [String]
        let sampledNumbers: [Int]
        let sourceUnitKind: String
        let sourceUnitCount: Int
        let samplingPolicy: String

        switch source.pathExtension.lowercased() {
        case "pdf":
            guard let pdf = PDFDocument(url: source), pdf.pageCount > 0 else {
                throw RepresentativeBookSourceError.invalid("controlled PDF has no pages")
            }
            completeText = (0..<pdf.pageCount).map { pdf.page(at: $0)?.string ?? "" }
            let sample = try RepresentativeBookSourceSupport.sample(sourceURL: source, requestedCount: 2)
            sampledTexts = sample.sampledTexts
            sampledNumbers = sample.sampledUnitNumbers
            sourceUnitKind = sample.sourceUnitKind
            sourceUnitCount = sample.sourceUnitCount
            samplingPolicy = sample.unitSelectionPolicy
        case "epub":
            let web = try WebDocumentLoader.load(url: source)
            completeText = [web.plainText.isEmpty ? (web.plainTextLoader?() ?? "") : web.plainText]
            let sample = try RepresentativeBookSourceSupport.sample(sourceURL: source, requestedCount: 2)
            sampledTexts = sample.sampledTexts
            sampledNumbers = sample.sampledUnitNumbers
            sourceUnitKind = sample.sourceUnitKind
            sourceUnitCount = sample.sourceUnitCount
            samplingPolicy = sample.unitSelectionPolicy
        case "docx":
            let web = try WebDocumentLoader.load(url: source)
            completeText = [web.plainText.isEmpty ? (web.plainTextLoader?() ?? "") : web.plainText]
            // The representative-book source sampler supports PDF and EPUB.
            // DOCX is a complete-plain-text companion for routing diagnostics.
            sampledTexts = completeText
            sampledNumbers = [1]
            sourceUnitKind = "docx-complete-plain-text-companion"
            sourceUnitCount = 1
            samplingPolicy = "complete-plain-text-companion-v1"
        default:
            throw RepresentativeBookSourceError.invalid("unsupported controlled source format")
        }

        guard !completeText.isEmpty, !sampledTexts.isEmpty,
              completeText.contains(where: { !$0.isEmpty }) else {
            throw RepresentativeBookSourceError.invalid("controlled source extraction is empty")
        }
        let recognizer = AppleVocabularyLanguageRecognizer.shared
        func detect(_ texts: [String]) -> String? {
            VocabularyLanguageDetector.resolution(
                pageCount: texts.count,
                pageText: { texts.indices.contains($0) ? texts[$0] : nil },
                recognizer: recognizer
            ).languageID?.bcp47
        }
        let fullLanguage = detect(completeText)
        let sampleLanguage = detect(sampledTexts)
        let sampledHash = hash(Data(sampledTexts.joined(separator: "\n\u{001E}\n").utf8))
        let annotationMarker = hash(Data("controlled-language-companion-v1|\(alias)|\(sourceHash)".utf8))

        let bundle: [String: Any] = [
            "schemaVersion": 2,
            "panel": "representative",
            "documentAlias": alias,
            "sourceSHA256": sourceHash,
            "annotationSHA256": annotationMarker,
            "candidateSelectionPolicyVersion": "controlled-language-companion-v1",
            "sampledTextSHA256": sampledHash,
            "languageCode": declaredLanguage,
            "documentFormat": source.pathExtension.lowercased(),
            "dataRole": "development",
            "sourceUnitKind": sourceUnitKind,
            "sourceUnitCount": sourceUnitCount,
            "sampledUnitNumbers": sampledNumbers,
            "sampledTexts": sampledTexts,
            "containsExtractedProse": true,
        ]
        let probe: [String: Any] = [
            "sourceSHA256": sourceHash,
            "fullDocumentTextSHA256": hash(Data(completeText.joined(separator: "\n\u{001E}\n").utf8)),
            "sampledTextSHA256": sampledHash,
            "fullDocumentUnitCount": completeText.count,
            "sampledUnitCount": sampledTexts.count,
            "samplingPolicy": samplingPolicy,
            "fullDocumentLanguage": fullLanguage.map { $0 as Any } ?? NSNull(),
            "sampledLanguage": sampleLanguage.map { $0 as Any } ?? NSNull(),
            "languageRecognizer": "AppleVocabularyLanguageRecognizer adapter-policy-v1",
            "languageDetector": "VocabularyLanguageDetector.resolution(pageCount:pageText:recognizer:)",
            "fullDocumentProbeScope": "complete-PDF-pages-or-Web-plain-text",
            "exporterLanguageProbeScope": "sampled-text-units",
            "exporterProcessingScope": "sampled-text-index",
        ]
        try write(bundle, to: bundleURL)
        try write(probe, to: probeURL)
    }

    private static func hash(_ data: Data) -> String {
        SHA256.hash(data: data).map { String(format: "%02x", $0) }.joined()
    }

    private static func write(_ json: [String: Any], to url: URL) throws {
        let bytes = try JSONSerialization.data(withJSONObject: json, options: [.prettyPrinted, .sortedKeys])
        try bytes.write(to: url, options: .atomic)
    }
}
