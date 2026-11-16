import CryptoKit
import Foundation
import LeafReaderCore
import NaturalLanguage

private let challengePolicyVersion = "representative-book-challenge-v3"
private let representativePolicyVersion = "representative-book-representative-v2"
private let ordinaryOccurrencePolicyVersion = "representative-book-ordinary-occurrence-v2"
private let developmentExpansionPolicyVersion = "representative-book-ordinary-occurrence-development-expansion-v1"
private let cumulativeExpansionPolicyVersion = "representative-book-ordinary-occurrence-development-expansion-v2"
private let defaultOrdinaryWindowUTF16Length = 800

private enum CandidatePanel: String, Codable {
    case challenge
    case ordinaryOccurrence
    case representative
}

private struct SourceDescriptor: Codable {
    let alias: String
    let fileName: String
    let sourceSHA256: String
    let languageCode: String
    let genre: String
    let documentFormat: String
    let dataRole: String
    let sourceUnitKind: String
    let sourceUnitCount: Int
    let eligibleSourceUnitCount: Int
    let selectionEligibleSourceUnitCount: Int?
    let sampledUnitNumbers: [Int]
    let sampledUnitSelectionProbability: Double
    let unitSelectionPolicy: String
    let unitSelectionSeed: String?
    let sampledWindows: [RepresentativeBookSourceWindow]?
    let ordinaryWindowMaximumUTF16Length: Int?
    let developmentExpansion: DevelopmentExpansion?
    let sampledCharacterCount: Int
    let sampledTokenCount: Int
}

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

private struct BaselineBundle: Decodable {
    let schemaVersion: Int
    let panel: String
    let documentAlias: String
    let sourceSHA256: String
    let candidateSelectionPolicyVersion: String
    let sampledTextSHA256: String
    let languageCode: String
    let documentFormat: String
    let sourceUnitKind: String
    let sourceUnitCount: Int
    let sampledUnitNumbers: [Int]
    let sampledTexts: [String]
    let dataRole: String
    let containsExtractedProse: Bool
    let developmentExpansion: DevelopmentExpansion?
}

private struct HumanAnnotationPass: Codable {
    let annotatorID: String?
    let submittedAtUTC: String?
    let reviewStatus: String?
    let goldLemma: String?
    let goldPartOfSpeech: String?
    let rejectionReason: String?
}

private struct HumanAdjudication: Codable {
    let adjudicatorID: String?
    let adjudicatedAtUTC: String?
    let reviewStatus: String?
    let goldLemma: String?
    let goldPartOfSpeech: String?
    let reason: String?
}

private struct CandidateOccurrence: Codable {
    let occurrenceID: String
    let sourceUnitNumber: Int
    let sampledUnitIndex: Int
    let utf16Location: Int
    let utf16Length: Int
    let surface: String
    let observedLemma: String?
    let observedPartOfSpeech: String?
    let context: String
    let contextFingerprint: String
    let goldLemma: String
    let goldPartOfSpeech: String
    let reviewStatus: String
    let annotationPasses: [HumanAnnotationPass]
    let adjudication: HumanAdjudication?
}

private struct CandidateAnchor: Codable {
    let anchorID: String
    let anchorBasis: String
    let anchorValue: String
    let occurrenceCountInSample: Int
    let distinctUnitCount: Int
    let observedPartsOfSpeech: [String]
    let capitalizationPatterns: [String]
    let priorityScore: Int?
    let occurrences: [CandidateOccurrence]
}

private struct AnnotationTemplate: Codable {
    let schemaVersion: Int
    let panel: CandidatePanel
    let candidateSelectionPolicyVersion: String
    let sampledTextSHA256: String
    let source: SourceDescriptor
    let instructions: [String]
    let anchors: [CandidateAnchor]
}

private struct SafeMetadata: Codable {
    let schemaVersion: Int
    let panel: CandidatePanel
    let candidateSelectionPolicyVersion: String
    let source: SourceDescriptor
    let candidateAnchorCount: Int
    let candidateOccurrenceCount: Int
    let predictedMultiPOSAnchorCount: Int?
    let otherWordAnchorCount: Int?
    let sampledTextSHA256: String
    let containsExtractedProse: Bool
}

private struct RawOccurrence {
    let sourceUnitNumber: Int
    let sampledUnitIndex: Int
    let ordinal: Int
    let utf16Location: Int
    let utf16Length: Int
    let surface: String
    let lemma: String?
    let partOfSpeech: String?
    let context: String
}

private enum ToolError: Error, CustomStringConvertible {
    case usage
    case invalid(String)

    var description: String {
        switch self {
        case .usage:
            return "usage: build_vocabulary_representative_book_candidates.swift --source <book.pdf|book.epub> --language <bcp47> --alias <id> --genre <genre> --template <local.json> --metadata <safe.json> [--panel challenge|ordinaryOccurrence|representative] [--data-role development|confirmatory] [--sample-units <n>] [--ordinary-window-utf16-length <n>] [--max-anchors <n>] [--max-occurrences <n>] [--expansion-baseline-bundle <development-bundle.json> --expansion-baseline-sha256 <pinned-raw-sha256> --expansion-seed <predeclared-seed> [--expansion-prior-bundle <development-expansion-bundle.json> --expansion-prior-sha256 <pinned-raw-sha256>]] | --self-test"
        case .invalid(let message):
            return message
        }
    }
}

private struct Options {
    let source: URL
    let languageCode: String
    let alias: String
    let genre: String
    let template: URL
    let metadata: URL
    let panel: CandidatePanel
    let dataRole: String
    let sampleUnits: Int
    let ordinaryWindowUTF16Length: Int
    let maxAnchors: Int
    let maxOccurrences: Int
    let expansionBaselineBundle: URL?
    let expansionBaselineSHA256: String?
    let expansionSeed: String?
    let expansionPriorBundle: URL?
    let expansionPriorSHA256: String?
}

private func sha256(_ data: Data) -> String {
    SHA256.hash(data: data).map { String(format: "%02x", $0) }.joined()
}

private func canonicalToken(_ value: String) -> String? {
    let normalized = value.precomposedStringWithCanonicalMapping
        .trimmingCharacters(in: .whitespacesAndNewlines)
        .lowercased()
    guard normalized.count >= 2,
          normalized.range(
            of: #"^[\p{L}\p{M}]+(?:['’\-][\p{L}\p{M}]+)*$"#,
            options: .regularExpression
          ) != nil else {
        return nil
    }
    return normalized
}

private func compactContext(_ text: String, around range: Range<String.Index>) -> String {
    let lower = text.index(range.lowerBound, offsetBy: -90, limitedBy: text.startIndex) ?? text.startIndex
    let upper = text.index(range.upperBound, offsetBy: 90, limitedBy: text.endIndex) ?? text.endIndex
    return text[lower..<upper]
        .split(whereSeparator: { $0.isWhitespace })
        .joined(separator: " ")
}

private func capitalizationPattern(_ surface: String) -> String {
    let letters = surface.filter(\.isLetter)
    guard !letters.isEmpty else { return "none" }
    if letters == letters.uppercased() { return "uppercase" }
    if letters == letters.lowercased() { return "lowercase" }
    if letters.first?.isUppercase == true && letters.dropFirst().allSatisfy(\.isLowercase) {
        return "initial-uppercase"
    }
    return "mixed"
}

private func lexicalClassName(_ tag: NLTag?) -> String? {
    switch tag {
    case .noun: return "noun"
    case .verb: return "verb"
    case .adjective: return "adjective"
    case .adverb: return "adverb"
    case .otherWord: return "otherWord"
    default: return nil
    }
}

private func rawOccurrences(
    sourceUnitNumber: Int,
    sampledUnitIndex: Int,
    text: String,
    language: NLLanguage,
    observeLinguistics: Bool
) -> [RawOccurrence] {
    let tagger: NLTagger? = observeLinguistics ? NLTagger(tagSchemes: [.lemma, .lexicalClass]) : nil
    tagger?.string = text
    tagger?.setLanguage(language, range: text.startIndex..<text.endIndex)

    let tokenizer = NLTokenizer(unit: .word)
    tokenizer.string = text
    tokenizer.setLanguage(language)

    var result: [RawOccurrence] = []
    var ordinal = 0
    tokenizer.enumerateTokens(in: text.startIndex..<text.endIndex) { range, _ in
        defer { ordinal += 1 }
        let surface = String(text[range])
        guard canonicalToken(surface) != nil else { return true }

        let lemma: String?
        let lexicalClass: String?
        if let tagger {
            let rawLemma = tagger.tag(
                at: range.lowerBound,
                unit: .word,
                scheme: .lemma
            ).0?.rawValue
            lemma = rawLemma.flatMap(canonicalToken)
            lexicalClass = lexicalClassName(
                tagger.tag(at: range.lowerBound, unit: .word, scheme: .lexicalClass).0
            )
        } else {
            lemma = nil
            lexicalClass = nil
        }

        let utf16Range = NSRange(range, in: text)
        result.append(RawOccurrence(
            sourceUnitNumber: sourceUnitNumber,
            sampledUnitIndex: sampledUnitIndex,
            ordinal: ordinal,
            utf16Location: utf16Range.location,
            utf16Length: utf16Range.length,
            surface: surface,
            lemma: lemma,
            partOfSpeech: lexicalClass,
            context: compactContext(text, around: range)
        ))
        return true
    }
    return result
}

private func representativeOrderKey(alias: String, anchor: String, row: RawOccurrence? = nil) -> String {
    var value = "\(alias)|\(anchor)"
    if let row {
        value += "|\(row.sourceUnitNumber)|\(row.ordinal)"
    }
    return sha256(Data(value.utf8))
}

private func candidateAnchors(
    occurrences: [RawOccurrence],
    alias: String,
    panel: CandidatePanel,
    maxAnchors: Int,
    maxOccurrences: Int
) -> [CandidateAnchor] {
    if panel == .ordinaryOccurrence {
        let byWindow = Dictionary(grouping: occurrences, by: \.sampledUnitIndex)
        return byWindow
            .sorted { lhs, rhs in lhs.key < rhs.key }
            .map { _, rows in
                let orderedRows = rows.sorted { lhs, rhs in
                    if lhs.sourceUnitNumber != rhs.sourceUnitNumber {
                        return lhs.sourceUnitNumber < rhs.sourceUnitNumber
                    }
                    return lhs.ordinal < rhs.ordinal
                }
                let sourceUnitNumber = orderedRows[0].sourceUnitNumber
                let selected = orderedRows.map { row in
                    CandidateOccurrence(
                        occurrenceID: "\(alias)-u\(row.sourceUnitNumber)-t\(row.ordinal)",
                        sourceUnitNumber: row.sourceUnitNumber,
                        sampledUnitIndex: row.sampledUnitIndex,
                        utf16Location: row.utf16Location,
                        utf16Length: row.utf16Length,
                        surface: row.surface,
                        observedLemma: nil,
                        observedPartOfSpeech: nil,
                        context: row.context,
                        contextFingerprint: sha256(Data(row.context.utf8)),
                        goldLemma: "",
                        goldPartOfSpeech: "",
                        reviewStatus: "unreviewed",
                        annotationPasses: [],
                        adjudication: nil
                    )
                }
                return CandidateAnchor(
                    anchorID: "\(alias)-window-u\(sourceUnitNumber)",
                    anchorBasis: "sampledSourceUnit",
                    anchorValue: String(sourceUnitNumber),
                    occurrenceCountInSample: orderedRows.count,
                    distinctUnitCount: 1,
                    observedPartsOfSpeech: [],
                    capitalizationPatterns: [],
                    priorityScore: nil,
                    occurrences: selected
                )
            }
    }

    let grouped = Dictionary(grouping: occurrences) { occurrence in
        switch panel {
        case .challenge:
            occurrence.lemma ?? canonicalToken(occurrence.surface) ?? ""
        case .ordinaryOccurrence:
            preconditionFailure("ordinary-occurrence panel is handled before lexical grouping")
        case .representative:
            canonicalToken(occurrence.surface) ?? ""
        }
    }

    let candidates = grouped.compactMap { key, rows -> CandidateAnchor? in
        guard !key.isEmpty, rows.count >= 2 else { return nil }
        let parts = Set(rows.compactMap(\.partOfSpeech))
        if panel == .challenge, parts.isEmpty { return nil }
        let units = Set(rows.map(\.sourceUnitNumber))
        let capitalization = Set(rows.map { capitalizationPattern($0.surface) })
        let contentParts = parts.intersection(["noun", "verb", "adjective", "adverb"])
        let hasOtherWord = parts.contains("otherWord")
        let priority: Int? = panel == .challenge
            ? (contentParts.count >= 2 ? 10_000 : 0)
                + (hasOtherWord ? 2_000 : 0)
                + (capitalization.count >= 2 ? 1_000 : 0)
                + min(rows.count, 99) * 10
                + min(units.count, 9)
            : nil

        let orderedRows = rows.sorted {
            if panel == .representative {
                let lhs = representativeOrderKey(alias: alias, anchor: key, row: $0)
                let rhs = representativeOrderKey(alias: alias, anchor: key, row: $1)
                if lhs != rhs { return lhs < rhs }
            }
            if $0.sourceUnitNumber != $1.sourceUnitNumber {
                return $0.sourceUnitNumber < $1.sourceUnitNumber
            }
            return $0.ordinal < $1.ordinal
        }
        let selected = orderedRows.prefix(maxOccurrences).map { row in
            CandidateOccurrence(
                occurrenceID: "\(alias)-u\(row.sourceUnitNumber)-t\(row.ordinal)",
                sourceUnitNumber: row.sourceUnitNumber,
                sampledUnitIndex: row.sampledUnitIndex,
                utf16Location: row.utf16Location,
                utf16Length: row.utf16Length,
                surface: row.surface,
                observedLemma: row.lemma,
                observedPartOfSpeech: row.partOfSpeech,
                context: row.context,
                contextFingerprint: sha256(Data(row.context.utf8)),
                goldLemma: "",
                goldPartOfSpeech: "",
                reviewStatus: "unreviewed",
                annotationPasses: [],
                adjudication: nil
            )
        }

        return CandidateAnchor(
            anchorID: "\(alias)-\(key)",
            anchorBasis: panel == .challenge ? "observedLemma" : "canonicalSurface",
            anchorValue: key,
            occurrenceCountInSample: rows.count,
            distinctUnitCount: units.count,
            observedPartsOfSpeech: parts.sorted(),
            capitalizationPatterns: capitalization.sorted(),
            priorityScore: priority,
            occurrences: Array(selected)
        )
    }

    let ordered = candidates.sorted {
        if panel == .representative {
            let lhs = representativeOrderKey(alias: alias, anchor: $0.anchorValue)
            let rhs = representativeOrderKey(alias: alias, anchor: $1.anchorValue)
            if lhs != rhs { return lhs < rhs }
            return $0.anchorValue < $1.anchorValue
        }
        let lhsPriority = $0.priorityScore ?? 0
        let rhsPriority = $1.priorityScore ?? 0
        if lhsPriority != rhsPriority { return lhsPriority > rhsPriority }
        if $0.occurrenceCountInSample != $1.occurrenceCountInSample {
            return $0.occurrenceCountInSample > $1.occurrenceCountInSample
        }
        return $0.anchorValue < $1.anchorValue
    }
    return Array(ordered.prefix(maxAnchors))
}

private func writeJSON<T: Encodable>(_ value: T, to url: URL) throws {
    let encoder = JSONEncoder()
    encoder.outputFormatting = [.prettyPrinted, .sortedKeys, .withoutEscapingSlashes]
    var data = try encoder.encode(value)
    data.append(0x0A)
    try FileManager.default.createDirectory(
        at: url.deletingLastPathComponent(),
        withIntermediateDirectories: true
    )
    try data.write(to: url, options: .atomic)
}

private func parseOptions(_ arguments: [String]) throws -> Options {
    var values: [String: String] = [:]
    var index = 0
    while index < arguments.count {
        let key = arguments[index]
        guard key.hasPrefix("--"), index + 1 < arguments.count else { throw ToolError.usage }
        values[key] = arguments[index + 1]
        index += 2
    }

    guard let source = values["--source"] ?? values["--pdf"],
          let language = values["--language"],
          let alias = values["--alias"],
          let genre = values["--genre"],
          let template = values["--template"],
          let metadata = values["--metadata"] else {
        throw ToolError.usage
    }
    guard let panel = CandidatePanel(rawValue: values["--panel"] ?? "challenge") else {
        throw ToolError.invalid("panel must be challenge, ordinaryOccurrence, or representative")
    }
    let dataRole = values["--data-role"] ?? "development"
    guard dataRole == "development" || dataRole == "confirmatory" else {
        throw ToolError.invalid("data-role must be development or confirmatory")
    }
    guard panel != .challenge || dataRole == "development" else {
        throw ToolError.invalid("prediction-guided challenge selection is development-only")
    }
    let expansionBaselineBundle = values["--expansion-baseline-bundle"]
    let expansionBaselineSHA256 = values["--expansion-baseline-sha256"]
    let expansionSeed = values["--expansion-seed"]
    let expansionPriorBundle = values["--expansion-prior-bundle"]
    let expansionPriorSHA256 = values["--expansion-prior-sha256"]
    guard (expansionBaselineBundle == nil) == (expansionSeed == nil),
          (expansionBaselineBundle == nil) == (expansionBaselineSHA256 == nil) else {
        throw ToolError.invalid("development expansion requires a baseline bundle, its pinned SHA-256 and a seed")
    }
    guard (expansionPriorBundle == nil) == (expansionPriorSHA256 == nil),
          expansionPriorBundle == nil || expansionBaselineBundle != nil else {
        throw ToolError.invalid("cumulative expansion requires a prior bundle, pinned SHA-256 and historical baseline")
    }
    if let expansionSeed {
        guard panel == .ordinaryOccurrence, dataRole == "development",
              !expansionSeed.trimmingCharacters(in: .whitespacesAndNewlines).isEmpty,
              expansionSeed.utf8.count <= 256 else {
            throw ToolError.invalid("development expansion requires an ordinary-occurrence development panel and a nonempty seed of at most 256 bytes")
        }
        guard let expansionBaselineSHA256,
              expansionBaselineSHA256.count == 64,
              expansionBaselineSHA256.utf8.allSatisfy({ (48...57).contains($0) || (97...102).contains($0) }) else {
            throw ToolError.invalid("development expansion requires a pinned lowercase hexadecimal SHA-256")
        }
        if let expansionPriorSHA256 {
            guard expansionPriorSHA256.count == 64,
                  expansionPriorSHA256.utf8.allSatisfy({ (48...57).contains($0) || (97...102).contains($0) }) else {
                throw ToolError.invalid("cumulative expansion requires a pinned lowercase hexadecimal SHA-256")
            }
        }
    }

    let sampleUnits = Int(values["--sample-units"] ?? values["--sample-pages"] ?? "32") ?? 0
    let ordinaryWindowUTF16Length = Int(
        values["--ordinary-window-utf16-length"]
            ?? String(defaultOrdinaryWindowUTF16Length)
    ) ?? 0
    let maxAnchors = Int(values["--max-anchors"] ?? "80") ?? 0
    let maxOccurrences = Int(values["--max-occurrences"] ?? "12") ?? 0
    guard sampleUnits > 0,
          ordinaryWindowUTF16Length > 0,
          maxAnchors > 0,
          maxOccurrences > 0 else {
        throw ToolError.invalid(
            "sample-units, ordinary-window-utf16-length, max-anchors, and max-occurrences must be positive"
        )
    }
    guard !alias.isEmpty,
          alias.allSatisfy({ $0.isLowercase || $0.isNumber || $0 == "-" }) else {
        throw ToolError.invalid("alias must use lowercase letters, numbers, and hyphens")
    }
    guard VocabularyLanguageID(language) != nil else {
        throw ToolError.invalid("language must be a resolved BCP-47 identity")
    }

    return Options(
        source: URL(fileURLWithPath: source),
        languageCode: language,
        alias: alias,
        genre: genre,
        template: URL(fileURLWithPath: template),
        metadata: URL(fileURLWithPath: metadata),
        panel: panel,
        dataRole: dataRole,
        sampleUnits: sampleUnits,
        ordinaryWindowUTF16Length: ordinaryWindowUTF16Length,
        maxAnchors: maxAnchors,
        maxOccurrences: maxOccurrences,
        expansionBaselineBundle: expansionBaselineBundle.map { URL(fileURLWithPath: $0) },
        expansionBaselineSHA256: expansionBaselineSHA256,
        expansionSeed: expansionSeed,
        expansionPriorBundle: expansionPriorBundle.map { URL(fileURLWithPath: $0) },
        expansionPriorSHA256: expansionPriorSHA256
    )
}

private func loadDevelopmentExpansion(
    options: Options,
    sourceSHA256: String
) throws -> DevelopmentExpansion? {
    guard let path = options.expansionBaselineBundle,
          let expectedSHA256 = options.expansionBaselineSHA256,
          let seed = options.expansionSeed else {
        return nil
    }
    let data = try Data(contentsOf: path)
    guard sha256(data) == expectedSHA256 else {
        throw ToolError.invalid("development expansion baseline bundle differs from its pinned SHA-256")
    }
    let baseline = try JSONDecoder().decode(BaselineBundle.self, from: data)
    guard baseline.schemaVersion == 2,
          baseline.panel == "ordinaryOccurrence",
          baseline.candidateSelectionPolicyVersion == ordinaryOccurrencePolicyVersion,
          baseline.dataRole == "development",
          baseline.containsExtractedProse,
          baseline.sourceSHA256 == sourceSHA256,
          baseline.languageCode == options.languageCode,
          baseline.documentFormat == options.source.pathExtension.lowercased(),
          baseline.documentAlias != options.alias,
          baseline.sourceUnitCount > 0,
          !baseline.sampledUnitNumbers.isEmpty,
          Set(baseline.sampledUnitNumbers).count == baseline.sampledUnitNumbers.count,
          baseline.sampledUnitNumbers.allSatisfy({ $0 > 0 && $0 <= baseline.sourceUnitCount }),
          baseline.sampledTexts.count == baseline.sampledUnitNumbers.count,
          baseline.sampledTexts.allSatisfy({ !$0.isEmpty }),
          sha256(Data(baseline.sampledTexts.joined(separator: "\n\u{001E}\n").utf8))
            == baseline.sampledTextSHA256 else {
        throw ToolError.invalid("development expansion baseline has inconsistent source, sample or role provenance")
    }
    let expectedUnitKind = options.source.pathExtension.lowercased() == "pdf"
        ? "pdf-page" : "epub-paragraph-pack-v1"
    guard baseline.sourceUnitKind == expectedUnitKind else {
        throw ToolError.invalid("development expansion source-unit kind differs from the baseline")
    }
    // Reconstruct source-unit selection under the historical ordinary-occurrence
    // policy. This catches a baseline with an altered exclusion inventory.
    let historicalSample = try RepresentativeBookSourceSupport.sample(
        sourceURL: options.source,
        requestedCount: baseline.sampledUnitNumbers.count,
        selectionSeed: "\(ordinaryOccurrencePolicyVersion)|\(baseline.documentAlias)"
    )
    guard historicalSample.sourceUnitCount == baseline.sourceUnitCount,
          historicalSample.sourceUnitKind == baseline.sourceUnitKind,
          historicalSample.sampledUnitNumbers == baseline.sampledUnitNumbers,
          zip(historicalSample.sampledTexts, baseline.sampledTexts).allSatisfy({ sourceUnit, sampledText in
              sourceUnit.contains(sampledText)
          }) else {
        throw ToolError.invalid("development expansion baseline does not match historical source-unit selection")
    }
    var excludedUnits = Set(baseline.sampledUnitNumbers)
    var priorBundle: BaselineBundle?
    if let priorPath = options.expansionPriorBundle,
       let priorSHA256 = options.expansionPriorSHA256 {
        let priorData = try Data(contentsOf: priorPath)
        guard sha256(priorData) == priorSHA256 else {
            throw ToolError.invalid("cumulative expansion prior bundle differs from its pinned SHA-256")
        }
        let prior = try JSONDecoder().decode(BaselineBundle.self, from: priorData)
        guard prior.schemaVersion == 2,
              prior.panel == "ordinaryOccurrence",
              prior.candidateSelectionPolicyVersion == developmentExpansionPolicyVersion,
              prior.dataRole == "development",
              prior.containsExtractedProse,
              prior.sourceSHA256 == sourceSHA256,
              prior.languageCode == baseline.languageCode,
              prior.documentFormat == baseline.documentFormat,
              prior.sourceUnitKind == baseline.sourceUnitKind,
              prior.sourceUnitCount == baseline.sourceUnitCount,
              prior.documentAlias != options.alias,
              prior.documentAlias != baseline.documentAlias,
              !prior.sampledUnitNumbers.isEmpty,
              Set(prior.sampledUnitNumbers).count == prior.sampledUnitNumbers.count,
              prior.sampledUnitNumbers.allSatisfy({ $0 > 0 && $0 <= baseline.sourceUnitCount }),
              Set(prior.sampledUnitNumbers).isDisjoint(with: excludedUnits),
              prior.sampledTexts.count == prior.sampledUnitNumbers.count,
              prior.sampledTexts.allSatisfy({ !$0.isEmpty }),
              sha256(Data(prior.sampledTexts.joined(separator: "\n\u{001E}\n").utf8))
                == prior.sampledTextSHA256,
              let provenance = prior.developmentExpansion,
              provenance.priorBundleSHA256 == nil,
              provenance.priorDocumentAlias == nil,
              provenance.priorSampledTextSHA256 == nil,
              provenance.priorSampledUnitNumbers == nil,
              !provenance.seed.isEmpty,
              provenance.baselineBundleSHA256 == expectedSHA256,
              provenance.baselineDocumentAlias == baseline.documentAlias,
              provenance.baselineSampledTextSHA256 == baseline.sampledTextSHA256,
              provenance.baselineSourceUnitCount == baseline.sourceUnitCount,
              provenance.excludedUnitNumbers == baseline.sampledUnitNumbers.sorted() else {
            throw ToolError.invalid("cumulative expansion prior bundle has inconsistent baseline, source or exclusions")
        }
        let priorSelectionSeed = "\(developmentExpansionPolicyVersion)|\(provenance.seed)|\(expectedSHA256)"
        let verifiedPrior = try RepresentativeBookSourceSupport.sample(
            sourceURL: options.source,
            requestedCount: prior.sampledUnitNumbers.count,
            selectionSeed: priorSelectionSeed,
            excludedUnitNumbers: excludedUnits
        )
        guard verifiedPrior.sourceUnitCount == baseline.sourceUnitCount,
              verifiedPrior.sampledUnitNumbers == prior.sampledUnitNumbers else {
            throw ToolError.invalid("cumulative expansion prior unit selection cannot be reproduced")
        }
        guard zip(verifiedPrior.sampledTexts, prior.sampledTexts).allSatisfy({ fullText, sampledText in
            fullText.contains(sampledText)
        }) else {
            throw ToolError.invalid("cumulative expansion prior sampled text differs from source")
        }
        excludedUnits.formUnion(prior.sampledUnitNumbers)
        priorBundle = prior
    }
    return DevelopmentExpansion(
        baselineBundleSHA256: expectedSHA256,
        baselineDocumentAlias: baseline.documentAlias,
        baselineSampledTextSHA256: baseline.sampledTextSHA256,
        baselineSourceUnitCount: baseline.sourceUnitCount,
        excludedUnitNumbers: excludedUnits.sorted(),
        seed: seed,
        priorBundleSHA256: priorBundle == nil ? nil : options.expansionPriorSHA256,
        priorDocumentAlias: priorBundle?.documentAlias,
        priorSampledTextSHA256: priorBundle?.sampledTextSHA256,
        priorSampledUnitNumbers: priorBundle?.sampledUnitNumbers
    )
}

private func panelInstruction(_ panel: CandidatePanel) -> String {
    switch panel {
    case .challenge:
        return "Observed NaturalLanguage values exist only to prioritize development failures; never copy them into gold."
    case .ordinaryOccurrence:
        return "Selection is prediction-independent. Every eligible lexical token in every selected scoring source unit is retained, including singletons and varied inflections. Read-only context may support annotation, but only tokens inside these complete scoring units are scored."
    case .representative:
        return "Selection is prediction-independent and contains only canonical surface forms observed at least twice in sampled text. This is the repeated-surface reconciliation panel, not arbitrary vocabulary occurrence accuracy."
    }
}

private func build(_ options: Options) throws {
    guard FileManager.default.fileExists(atPath: options.source.path) else {
        throw ToolError.invalid("source does not exist: \(options.source.path)")
    }

    let sourceData = try Data(contentsOf: options.source)
    let sourceSHA256 = sha256(sourceData)
    let expansion = try loadDevelopmentExpansion(options: options, sourceSHA256: sourceSHA256)
    let ordinarySelectionSeed: String?
    if let expansion {
        if let priorSHA256 = expansion.priorBundleSHA256 {
            ordinarySelectionSeed = "\(cumulativeExpansionPolicyVersion)|\(expansion.seed)|\(expansion.baselineBundleSHA256)|\(priorSHA256)"
        } else {
            ordinarySelectionSeed = "\(developmentExpansionPolicyVersion)|\(expansion.seed)|\(expansion.baselineBundleSHA256)"
        }
    } else {
        ordinarySelectionSeed = options.panel == .ordinaryOccurrence
            ? "\(ordinaryOccurrencePolicyVersion)|\(options.alias)"
            : nil
    }
    let sourceSample = try RepresentativeBookSourceSupport.sample(
        sourceURL: options.source,
        requestedCount: options.sampleUnits,
        selectionSeed: ordinarySelectionSeed,
        excludedUnitNumbers: Set(expansion?.excludedUnitNumbers ?? [])
    )
    if let expansion {
        guard sourceSample.sourceUnitCount == expansion.baselineSourceUnitCount,
              sourceSample.sampledUnitNumbers.count == options.sampleUnits,
              sourceSample.selectionEligibleSourceUnitCount >= options.sampleUnits else {
            throw ToolError.invalid("development expansion has insufficient disjoint eligible source units")
        }
    }
    let sampledWindows: [RepresentativeBookSourceWindow]?
    let sampledTexts: [String]
    if let ordinarySelectionSeed {
        let values = try zip(
            sourceSample.sampledUnitNumbers,
            sourceSample.sampledTexts
        ).map { unitNumber, text in
            try RepresentativeBookSourceSupport.deterministicWindow(
                text: text,
                sourceUnitNumber: unitNumber,
                maximumUTF16Length: options.ordinaryWindowUTF16Length,
                selectionSeed: ordinarySelectionSeed
            )
        }
        sampledWindows = values.map(\.window)
        sampledTexts = values.map(\.text)
    } else {
        sampledWindows = nil
        sampledTexts = sourceSample.sampledTexts
    }
    let language = NLLanguage(rawValue: options.languageCode)
    var occurrences: [RawOccurrence] = []
    for (sampledUnitIndex, text) in sampledTexts.enumerated() {
        occurrences.append(contentsOf: rawOccurrences(
            sourceUnitNumber: sourceSample.sampledUnitNumbers[sampledUnitIndex],
            sampledUnitIndex: sampledUnitIndex,
            text: text,
            language: language,
            observeLinguistics: options.panel == .challenge
        ))
    }
    let anchors = candidateAnchors(
        occurrences: occurrences,
        alias: options.alias,
        panel: options.panel,
        maxAnchors: options.maxAnchors,
        maxOccurrences: options.maxOccurrences
    )
    guard !anchors.isEmpty else {
        throw ToolError.invalid("no eligible lexical candidates were found")
    }

    let sampledText = sampledTexts.joined(separator: "\n\u{001E}\n")
    let sampledTextSHA256 = sha256(Data(sampledText.utf8))
    let policyVersion: String
    switch options.panel {
    case .challenge:
        policyVersion = challengePolicyVersion
    case .ordinaryOccurrence:
        if let expansion {
            policyVersion = expansion.priorBundleSHA256 == nil
                ? developmentExpansionPolicyVersion : cumulativeExpansionPolicyVersion
        } else {
            policyVersion = ordinaryOccurrencePolicyVersion
        }
    case .representative:
        policyVersion = representativePolicyVersion
    }
    let source = SourceDescriptor(
        alias: options.alias,
        fileName: options.source.lastPathComponent,
        sourceSHA256: sourceSHA256,
        languageCode: options.languageCode,
        genre: options.genre,
        documentFormat: sourceSample.documentFormat,
        dataRole: options.dataRole,
        sourceUnitKind: sourceSample.sourceUnitKind,
        sourceUnitCount: sourceSample.sourceUnitCount,
        eligibleSourceUnitCount: sourceSample.eligibleSourceUnitCount,
        selectionEligibleSourceUnitCount: expansion == nil
            ? nil : sourceSample.selectionEligibleSourceUnitCount,
        sampledUnitNumbers: sourceSample.sampledUnitNumbers,
        // Conditioned on the baseline units being excluded from this expansion.
        sampledUnitSelectionProbability: Double(sourceSample.sampledUnitNumbers.count)
            / Double(sourceSample.selectionEligibleSourceUnitCount),
        unitSelectionPolicy: sourceSample.unitSelectionPolicy,
        unitSelectionSeed: ordinarySelectionSeed,
        sampledWindows: sampledWindows,
        ordinaryWindowMaximumUTF16Length: options.panel == .ordinaryOccurrence
            ? options.ordinaryWindowUTF16Length
            : nil,
        developmentExpansion: expansion,
        sampledCharacterCount: sampledTexts.reduce(0) { $0 + $1.count },
        sampledTokenCount: occurrences.count
    )
    let template = AnnotationTemplate(
        schemaVersion: 3,
        panel: options.panel,
        candidateSelectionPolicyVersion: policyVersion,
        sampledTextSHA256: sampledTextSHA256,
        source: source,
        instructions: [
            options.dataRole == "development"
                ? "Development material only. Do not convert this source into fresh holdout evidence after inspecting predictions."
                : "Confirmatory source. Freeze human gold before running or revealing any checkpoint or language-mode predictions.",
            panelInstruction(options.panel),
            "For confirmatory scoring, every retained occurrence requires two independent annotation passes from distinct annotators before either pass is revealed to the other. Adjudicate disagreements with a recorded reason while preserving both original passes.",
            "Before confirmatory freeze, copy the agreed or adjudicated final review status, lemma, and coarse POS into the canonical reviewStatus/gold fields; freeze validation rejects any mismatch.",
            "Review every retained occurrence in context and reject extraction/alignment errors instead of forcing a lexical label.",
            "Only occurrences marked approved may be materialized into the lexical-partition evaluator schema."
        ],
        anchors: anchors
    )
    let metadata = SafeMetadata(
        schemaVersion: 3,
        panel: options.panel,
        candidateSelectionPolicyVersion: policyVersion,
        source: source,
        candidateAnchorCount: anchors.count,
        candidateOccurrenceCount: anchors.reduce(0) { $0 + $1.occurrences.count },
        predictedMultiPOSAnchorCount: options.panel == .challenge ? anchors.filter {
            Set($0.observedPartsOfSpeech).intersection(["noun", "verb", "adjective", "adverb"]).count >= 2
        }.count : nil,
        otherWordAnchorCount: options.panel == .challenge
            ? anchors.filter { $0.observedPartsOfSpeech.contains("otherWord") }.count
            : nil,
        sampledTextSHA256: sampledTextSHA256,
        containsExtractedProse: false
    )

    try writeJSON(template, to: options.template)
    try writeJSON(metadata, to: options.metadata)
    print("wrote \(anchors.count) \(options.panel.rawValue) anchors / \(metadata.candidateOccurrenceCount) review occurrences")
    print("annotation template: \(options.template.path)")
    print("safe metadata: \(options.metadata.path)")
}

private func selfTest() throws {
    let sample = RepresentativeBookSourceSupport.sampledUnitIndexes(unitCount: 213, requestedCount: 5)
    guard sample == [11, 59, 106, 154, 201] else {
        throw ToolError.invalid("unit sampling changed: \(sample)")
    }
    let seededSample = RepresentativeBookSourceSupport.sampledUnitIndexes(
        unitCount: 213,
        requestedCount: 5,
        selectionSeed: "ordinary-self-test"
    )
    guard seededSample.count == 5,
          seededSample == RepresentativeBookSourceSupport.sampledUnitIndexes(
            unitCount: 213,
            requestedCount: 5,
            selectionSeed: "ordinary-self-test"
          ) else {
        throw ToolError.invalid("seeded ordinary-occurrence unit sampling is not deterministic")
    }
    let sourceWindowText = String(repeating: "prefix ", count: 80)
        + "target words stay complete inside the selected window "
        + String(repeating: "suffix ", count: 80)
    let firstWindow = try RepresentativeBookSourceSupport.deterministicWindow(
        text: sourceWindowText,
        sourceUnitNumber: 7,
        maximumUTF16Length: 160,
        selectionSeed: "ordinary-window-self-test"
    )
    let secondWindow = try RepresentativeBookSourceSupport.deterministicWindow(
        text: sourceWindowText,
        sourceUnitNumber: 7,
        maximumUTF16Length: 160,
        selectionSeed: "ordinary-window-self-test"
    )
    let reconstructedWindow = try RepresentativeBookSourceSupport.windowText(
        in: sourceWindowText,
        window: firstWindow.window
    )
    guard firstWindow.window == secondWindow.window,
          firstWindow.text == secondWindow.text,
          reconstructedWindow == firstWindow.text,
          firstWindow.window.utf16Length <= 160,
          firstWindow.text.utf16.count == firstWindow.window.utf16Length,
          !firstWindow.text.trimmingCharacters(in: .whitespacesAndNewlines).isEmpty else {
        throw ToolError.invalid("ordinary-occurrence source-window selection changed")
    }
    let boundarylessWindow = try? RepresentativeBookSourceSupport.deterministicWindow(
        text: String(repeating: "a", count: 1_000),
        sourceUnitNumber: 8,
        maximumUTF16Length: 160,
        selectionSeed: "ordinary-window-self-test"
    )
    guard boundarylessWindow == nil else {
        throw ToolError.invalid("ordinary-occurrence window accepted a partial boundaryless token")
    }
    guard canonicalToken("Record") == "record",
          canonicalToken("Fußgänger") == "fußgänger",
          canonicalToken("don't") == "don't",
          canonicalToken("123") == nil else {
        throw ToolError.invalid("canonical token policy changed")
    }
    guard capitalizationPattern("Haus") == "initial-uppercase",
          capitalizationPattern("HOUSE") == "uppercase",
          capitalizationPattern("house") == "lowercase" else {
        throw ToolError.invalid("capitalization policy changed")
    }
    let chunks = RepresentativeBookSourceSupport.epubTextUnits(
        "First paragraph.\n\nSecond paragraph.",
        characterLimit: 20
    )
    guard chunks == ["First paragraph.", "Second paragraph."] else {
        throw ToolError.invalid("EPUB paragraph packing changed: \(chunks)")
    }
    let readablePDFPages = RepresentativeBookSourceSupport.sampledReadablePDFPages(
        ["cover", "   ", nil, "middle", "", "ending"],
        requestedCount: 3
    )
    guard readablePDFPages.map(\.number) == [1, 4, 6],
          readablePDFPages.map(\.text) == ["cover", "middle", "ending"] else {
        throw ToolError.invalid("readable PDF page sampling changed")
    }
    let representativeRows = [
        RawOccurrence(
            sourceUnitNumber: 1,
            sampledUnitIndex: 0,
            ordinal: 0,
            utf16Location: 0,
            utf16Length: 6,
            surface: "Record",
            lemma: nil,
            partOfSpeech: nil,
            context: "Record this."
        ),
        RawOccurrence(
            sourceUnitNumber: 2,
            sampledUnitIndex: 1,
            ordinal: 0,
            utf16Location: 0,
            utf16Length: 6,
            surface: "record",
            lemma: nil,
            partOfSpeech: nil,
            context: "A record."
        ),
        RawOccurrence(
            sourceUnitNumber: 3,
            sampledUnitIndex: 2,
            ordinal: 0,
            utf16Location: 0,
            utf16Length: 7,
            surface: "archive",
            lemma: nil,
            partOfSpeech: nil,
            context: "An archive."
        )
    ]
    let representative = candidateAnchors(
        occurrences: representativeRows,
        alias: "self-test",
        panel: .representative,
        maxAnchors: 10,
        maxOccurrences: 10
    )
    guard representative.count == 1,
          representative[0].anchorBasis == "canonicalSurface",
          representative[0].anchorValue == "record",
          representative[0].observedPartsOfSpeech.isEmpty,
          representative[0].priorityScore == nil else {
        throw ToolError.invalid("representative selection depends on prediction fields")
    }
    let ordinary = candidateAnchors(
        occurrences: representativeRows,
        alias: "self-test",
        panel: .ordinaryOccurrence,
        maxAnchors: 1,
        maxOccurrences: 1
    )
    guard ordinary.count == 3,
          ordinary.allSatisfy({ $0.anchorBasis == "sampledSourceUnit" }),
          ordinary.reduce(0, { $0 + $1.occurrences.count }) == 3,
          ordinary.flatMap(\.occurrences).contains(where: { $0.surface == "archive" }) else {
        throw ToolError.invalid(
            "ordinary-occurrence selection must exhaust eligible tokens in every selected scoring unit"
        )
    }
    print("representative book candidate builder self-test passed")
}

@main
private enum RepresentativeBookCandidateBuilderCLI {
    static func main() {
        do {
            let arguments = Array(CommandLine.arguments.dropFirst())
            if arguments == ["--self-test"] {
                try selfTest()
            } else {
                try build(parseOptions(arguments))
            }
        } catch {
            FileHandle.standardError.write(Data("\(error)\n".utf8))
            exit(2)
        }
    }
}
