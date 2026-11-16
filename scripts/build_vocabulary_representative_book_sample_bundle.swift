import CryptoKit
import Foundation

private struct DevelopmentExpansion: Codable {
    let baselineBundleSHA256: String
    let baselineDocumentAlias: String
    let baselineSampledTextSHA256: String
    let baselineSourceUnitCount: Int
    let excludedUnitNumbers: [Int]
    let seed: String
    let priorBundleSHA256: String?
    let priorDocumentAlias: String?
    let priorSampledTextSHA256: String?
    let priorSampledUnitNumbers: [Int]?
}

private struct AnnotationTemplate: Decodable {
    struct Source: Decodable {
        let alias: String
        let sourceSHA256: String
        let languageCode: String
        let documentFormat: String
        let dataRole: String
        let sourceUnitKind: String
        let sourceUnitCount: Int
        let sampledUnitNumbers: [Int]
        let sampledWindows: [RepresentativeBookSourceWindow]?
        let developmentExpansion: DevelopmentExpansion?
    }

    let schemaVersion: Int
    let panel: String
    let candidateSelectionPolicyVersion: String
    let sampledTextSHA256: String
    let source: Source
}

private struct SampleBundle: Encodable {
    let schemaVersion: Int
    let panel: String
    let documentAlias: String
    let sourceSHA256: String
    let annotationSHA256: String
    let candidateSelectionPolicyVersion: String
    let sampledTextSHA256: String
    let languageCode: String
    let documentFormat: String
    let dataRole: String
    let sourceUnitKind: String
    let sourceUnitCount: Int
    let sampledUnitNumbers: [Int]
    let sampledTexts: [String]
    let containsExtractedProse: Bool
    let developmentExpansion: DevelopmentExpansion?
}

private enum BundleError: Error, CustomStringConvertible {
    case usage
    case invalid(String)

    var description: String {
        switch self {
        case .usage:
            "usage: build_vocabulary_representative_book_sample_bundle <annotation-v2-or-v3.json> <source.pdf|source.epub> <bundle.json>"
        case .invalid(let message):
            message
        }
    }
}

private func sha256(_ data: Data) -> String {
    SHA256.hash(data: data).map { String(format: "%02x", $0) }.joined()
}

@main
private enum RepresentativeBookSampleBundleCLI {
    static func main() {
        do {
            let arguments = Array(CommandLine.arguments.dropFirst())
            guard arguments.count == 3 else { throw BundleError.usage }
            let annotationURL = URL(fileURLWithPath: arguments[0])
            let sourceURL = URL(fileURLWithPath: arguments[1])
            let outputURL = URL(fileURLWithPath: arguments[2])

            let annotationData = try Data(contentsOf: annotationURL)
            let annotation = try JSONDecoder().decode(
                AnnotationTemplate.self,
                from: annotationData
            )
            guard annotation.schemaVersion == 2 || annotation.schemaVersion == 3 else {
                throw BundleError.invalid("sample bundles require schema-v2 or schema-v3 annotation provenance")
            }
            guard annotation.source.documentFormat == sourceURL.pathExtension.lowercased() else {
                throw BundleError.invalid("source format does not match annotation provenance")
            }
            let sourceData = try Data(contentsOf: sourceURL)
            guard sha256(sourceData) == annotation.source.sourceSHA256 else {
                throw BundleError.invalid("source SHA-256 does not match annotation provenance")
            }
            let texts = try RepresentativeBookSourceSupport.texts(
                sourceURL: sourceURL,
                sourceUnitKind: annotation.source.sourceUnitKind,
                sourceUnitCount: annotation.source.sourceUnitCount,
                unitNumbers: annotation.source.sampledUnitNumbers,
                windows: annotation.source.sampledWindows
            )
            let joined = texts.joined(separator: "\n\u{001E}\n")
            guard sha256(Data(joined.utf8)) == annotation.sampledTextSHA256 else {
                throw BundleError.invalid("sampled source text changed since annotation generation")
            }
            if let expansion = annotation.source.developmentExpansion {
                let isCumulative = expansion.priorBundleSHA256 != nil
                let expectedPolicy = isCumulative
                    ? "representative-book-ordinary-occurrence-development-expansion-v2"
                    : "representative-book-ordinary-occurrence-development-expansion-v1"
                let priorUnits = expansion.priorSampledUnitNumbers ?? []
                guard annotation.panel == "ordinaryOccurrence",
                      annotation.source.dataRole == "development",
                      annotation.candidateSelectionPolicyVersion
                        == expectedPolicy,
                      annotation.source.sourceUnitCount == expansion.baselineSourceUnitCount,
                      expansion.baselineDocumentAlias != annotation.source.alias,
                      !expansion.excludedUnitNumbers.isEmpty,
                      Set(expansion.excludedUnitNumbers).count == expansion.excludedUnitNumbers.count,
                      expansion.excludedUnitNumbers.allSatisfy({ $0 > 0 && $0 <= expansion.baselineSourceUnitCount }),
                      Set(expansion.excludedUnitNumbers).isDisjoint(with: annotation.source.sampledUnitNumbers),
                      (isCumulative
                        ? expansion.priorDocumentAlias != nil
                          && expansion.priorSampledTextSHA256 != nil
                          && !priorUnits.isEmpty
                          && Set(priorUnits).count == priorUnits.count
                          && Set(priorUnits).isSubset(of: Set(expansion.excludedUnitNumbers))
                        : expansion.priorDocumentAlias == nil
                          && expansion.priorSampledTextSHA256 == nil
                          && expansion.priorSampledUnitNumbers == nil) else {
                    throw BundleError.invalid("development expansion provenance is inconsistent")
                }
            }

            let bundle = SampleBundle(
                schemaVersion: 2,
                panel: annotation.panel,
                documentAlias: annotation.source.alias,
                sourceSHA256: annotation.source.sourceSHA256,
                annotationSHA256: sha256(annotationData),
                candidateSelectionPolicyVersion: annotation.candidateSelectionPolicyVersion,
                sampledTextSHA256: annotation.sampledTextSHA256,
                languageCode: annotation.source.languageCode,
                documentFormat: annotation.source.documentFormat,
                dataRole: annotation.source.dataRole,
                sourceUnitKind: annotation.source.sourceUnitKind,
                sourceUnitCount: annotation.source.sourceUnitCount,
                sampledUnitNumbers: annotation.source.sampledUnitNumbers,
                sampledTexts: texts,
                containsExtractedProse: true,
                developmentExpansion: annotation.source.developmentExpansion
            )
            let encoder = JSONEncoder()
            encoder.outputFormatting = [.prettyPrinted, .sortedKeys, .withoutEscapingSlashes]
            var data = try encoder.encode(bundle)
            data.append(0x0A)
            try FileManager.default.createDirectory(
                at: outputURL.deletingLastPathComponent(),
                withIntermediateDirectories: true
            )
            try data.write(to: outputURL, options: .atomic)
            print("wrote frozen sample bundle to \(outputURL.path)")
        } catch {
            FileHandle.standardError.write(Data("\(error)\n".utf8))
            exit(2)
        }
    }
}
