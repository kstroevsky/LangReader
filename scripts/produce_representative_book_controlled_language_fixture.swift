import CryptoKit
import Foundation
import LeafReaderCore
import PDFKit

/// Connects licensed controlled source bytes to both the production complete-
/// document detector and the checkpoint exporter's sampled-text input. The
/// resulting bundle is a development fixture, without annotation or human gold.
@main
private enum ControlledLanguageFixtureCLI {
    private struct ProjectionMember {
        let canonicalKey: String
        let resolutionState: VocabularyLexicalResolutionState
        let assessmentPolicy: VocabularyAssessmentIdentityPolicy
    }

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
            "currentCoreProjections": [
                "completeRequested": try projection(texts: completeText, language: declaredLanguage),
                "completeAutomatic": try projection(texts: completeText, language: fullLanguage),
                "sampledRequested": try projection(texts: sampledTexts, language: declaredLanguage),
                "sampledAutomatic": try projection(texts: sampledTexts, language: sampleLanguage),
            ],
        ]
        try write(bundle, to: bundleURL)
        try write(probe, to: probeURL)
    }

    /// Observe the exact current-Core lexicalSummaries path used by the App's
    /// experimental preparation projection. Source units are supplied by the
    /// caller so complete-document and checkpoint-sampled scopes stay distinct.
    private static func projection(texts: [String], language: String?) throws -> [String: Any] {
        guard let language else {
            return [
                "status": "undetermined",
                "routedLanguage": NSNull(),
                "records": [],
                "summaryCount": 0,
                "runtime": "automatic language undetermined",
            ]
        }
        guard let languageID = VocabularyLanguageID(language) else {
            throw RepresentativeBookSourceError.invalid("invalid controlled projection language")
        }
        let capabilities = AppleVocabularyLinguisticCapabilities.probe(language: languageID)
        guard let index = VocabularyDocumentLemmaIndex(
            texts: texts,
            language: languageID,
            maximumWorkerCount: 1,
            analyzerFactory: capabilities.analyzerFactory
        ) else {
            throw RepresentativeBookSourceError.invalid("current Core could not build controlled index")
        }

        var members: [VocabularyOccurrenceAnalysisID: ProjectionMember] = [:]
        var duplicateMember = false
        var occurrences: [VocabularyOccurrenceAnalysis] = []
        let summaries = index.lexicalSummaries(onPreparedOccurrences: {
            occurrences = $0
        }, onSummaryMember: { id, key, state, policy in
            if members.updateValue(ProjectionMember(
                canonicalKey: key,
                resolutionState: state,
                assessmentPolicy: policy
            ), forKey: id) != nil {
                duplicateMember = true
            }
        })
        guard !duplicateMember, members.count == occurrences.count else {
            throw RepresentativeBookSourceError.invalid("current Core projection membership coverage failed")
        }
        func signature(_ key: String, _ state: String, _ policy: String) -> String {
            [key, state, policy].joined(separator: "\u{001E}")
        }
        var actualCounts: [String: Int] = [:]
        for member in members.values {
            let key = signature(
                member.canonicalKey, member.resolutionState.rawValue, member.assessmentPolicy.rawValue
            )
            actualCounts[key, default: 0] += 1
        }
        var summaryCounts: [String: Int] = [:]
        for summary in summaries {
            let key = signature(
                summary.canonicalKey, summary.resolutionState.rawValue, summary.assessmentPolicy.rawValue
            )
            summaryCounts[key, default: 0] += summary.occurrenceCount
        }
        guard summaryCounts == actualCounts else {
            throw RepresentativeBookSourceError.invalid("current Core summary and member counts differ")
        }

        let records: [[String: Any]] = try occurrences.map { occurrence in
            guard let member = members[occurrence.occurrenceID] else {
                throw RepresentativeBookSourceError.invalid("current Core occurrence has no summary member")
            }
            let range = occurrence.sourceRange
            let bestPart = occurrence.analyses.first {
                $0.confidence == .strong || $0.confidence == .usable
            }?.partOfSpeech.rawValue ?? occurrence.analyses.first?.partOfSpeech.rawValue
            return [
                "unitIndex": range.unitIndex,
                "utf16Location": range.utf16Location,
                "utf16Length": range.utf16Length,
                "surface": occurrence.surface,
                "anchorKey": occurrence.anchor.canonicalKey,
                "predictedPartOfSpeech": bestPart.map { $0 as Any } ?? NSNull(),
                "finalLexicalKey": member.assessmentPolicy == .fullInference
                    ? member.canonicalKey as Any : NSNull(),
                "resolutionState": member.resolutionState.rawValue,
                "assessmentIdentityPolicy": member.assessmentPolicy.rawValue,
                "contextFingerprint": occurrence.contextFingerprint,
                "analyses": occurrence.analyses.map { analysis -> [String: Any] in
                    [
                        "lemma": analysis.lemma,
                        "partOfSpeech": analysis.partOfSpeech.rawValue,
                        "source": analysis.source.rawValue,
                        "rawScore": analysis.rawScore.map { $0 as Any } ?? NSNull(),
                        "confidence": analysis.confidence.rawValue,
                    ]
                },
            ]
        }
        return [
            "status": "completed",
            "routedLanguage": language,
            "runtime": capabilities.runtimeSignature,
            "analyzerWorkerCount": 1,
            "projection": "VocabularyDocumentLemmaIndex.lexicalSummaries(onPreparedOccurrences:onSummaryMember:)",
            "summaryCount": summaries.count,
            "fullInferenceMemberCount": summaries.filter { $0.assessmentPolicy == .fullInference }
                .reduce(0) { $0 + $1.occurrenceCount },
            "directEvidenceMemberCount": summaries.filter { $0.assessmentPolicy == .directEvidenceOnly }
                .reduce(0) { $0 + $1.occurrenceCount },
            "records": records,
        ]
    }

    private static func hash(_ data: Data) -> String {
        SHA256.hash(data: data).map { String(format: "%02x", $0) }.joined()
    }

    private static func write(_ json: [String: Any], to url: URL) throws {
        let bytes = try JSONSerialization.data(withJSONObject: json, options: [.prettyPrinted, .sortedKeys])
        try bytes.write(to: url, options: .atomic)
    }
}
