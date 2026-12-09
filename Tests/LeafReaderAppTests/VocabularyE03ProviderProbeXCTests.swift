import Foundation
import NaturalLanguage
import XCTest
import LeafReaderCore
@testable import LeafReaderApp

/// Development-only E03 probe through the production capability, analyzer,
/// index and reconciled projection seams. Fixture strings are authored here.
final class VocabularyE03ProviderProbeXCTests: XCTestCase {
    func testControlledProviderAvailabilityAndFinalMemberProjection() throws {
        let fixtures: [(language: VocabularyLanguageID, name: String, text: String)] = [
            (.english, "sparse", "A reader reads books. Another reader reads a book. 😀"),
            (.german, "sparse", "Ein Leser liest Bücher. Andere Leser lesen ein Buch. 😀"),
            (
                .english, "repeated-context",
                "The teacher reads the newspaper. My brother reads stories after dinner. "
                    + "Every child reads a poem."
            ),
            (
                .german, "repeated-context",
                "Der Lehrer liest die Zeitung. Mein Bruder liest Geschichten nach dem Abendessen. "
                    + "Jedes Kind liest ein Gedicht."
            )
        ]

        for (language, fixtureName, text) in fixtures {
            let host = AppleVocabularyLinguisticCapabilities.probe(language: language)
            var configurations: [(String, AppleVocabularyLinguisticCapabilities)] = [
                ("no-schemes", AppleVocabularyLinguisticCapabilities(availableTagSchemes: []))
            ]
            if host.supportsLemma {
                configurations.append(("lemma-only", .init(
                    availableTagSchemes: [NLTagScheme.lemma.rawValue]
                )))
            }
            if host.supportsLexicalClass {
                configurations.append(("lexical-only", .init(
                    availableTagSchemes: [NLTagScheme.lexicalClass.rawValue]
                )))
            }
            configurations.append(("host-reported", host))

            for (configurationName, capabilities) in configurations {
                let catalog = VocabularyLanguageCatalogFactory.live(
                    linguisticCapabilityProbe: { _ in capabilities }
                )
                let runtime = try XCTUnwrap(catalog.resolve(language: language))
                let analyzer = runtime.linguisticAnalyzerFactory.makeAnalyzer()
                let tokens = analyzer.tokenEvidence(in: text, language: language)
                let source = text as NSString

                XCTAssertEqual(runtime.language, language)
                XCTAssertTrue(runtime.status(for: .exactForm).isAvailable)
                XCTAssertEqual(runtime.status(for: .lemmaEvidence).isAvailable, capabilities.supportsLemma)
                XCTAssertEqual(
                    runtime.status(for: .partOfSpeechEvidence).isAvailable,
                    capabilities.supportsLexicalClass
                )
                XCTAssertEqual(
                    runtime.status(for: .vocabularyPreparation).isAvailable,
                    capabilities.supportsLemma && capabilities.supportsLexicalClass
                )
                for token in tokens {
                    XCTAssertNotNil(Range(token.range, in: text))
                    XCTAssertFalse(source.substring(with: token.range).isEmpty)
                    if !capabilities.supportsLemma { XCTAssertNil(token.taggedLemma) }
                    if !capabilities.supportsLexicalClass {
                        XCTAssertTrue(token.lexicalClassHypotheses.isEmpty)
                    }
                }

                let index = try XCTUnwrap(VocabularyDocumentLemmaIndex(
                    texts: [text],
                    language: language,
                    maximumWorkerCount: 1,
                    analyzerFactory: runtime.linguisticAnalyzerFactory
                ))
                let occurrences = index.lexicalOccurrenceAnalyses()
                let summaries = index.lexicalSummaries()
                let corroboratedSingleAnchors = Dictionary(grouping: occurrences.filter {
                    $0.anchor.resolvedLemma != nil
                }, by: \.anchor).compactMap { anchor, members -> VocabularyLexicalAnchorID? in
                    let classified = members.compactMap { member -> (VocabularyPartOfSpeech, String)? in
                        let parts = Set(member.analyses.filter {
                            $0.confidence.isUsable && $0.partOfSpeech != .unknown
                        }.map(\.partOfSpeech))
                        guard parts.count == 1, let part = parts.first else { return nil }
                        return (part, member.contextFingerprint)
                    }
                    guard Set(classified.map(\.0)).count == 1,
                          classified.count >= 2,
                          Set(classified.map(\.1)).count >= 2 else { return nil }
                    return anchor
                }
                XCTAssertEqual(occurrences.count, tokens.count)
                XCTAssertEqual(summaries.reduce(0) { $0 + $1.occurrenceCount }, occurrences.count)
                XCTAssertEqual(Set(occurrences.map(\.occurrenceID)).count, occurrences.count)
                XCTAssertTrue(occurrences.allSatisfy {
                    Range(NSRange(
                        location: $0.sourceRange.utf16Location,
                        length: $0.sourceRange.utf16Length
                    ), in: text) != nil
                })
                if !capabilities.supportsLemma {
                    XCTAssertTrue(occurrences.allSatisfy { $0.anchor.resolvedLemma == nil })
                }
                if !capabilities.supportsLexicalClass {
                    XCTAssertTrue(occurrences.allSatisfy {
                        $0.analyses.allSatisfy { !$0.confidence.isUsable }
                    })
                }
                if !capabilities.supportsLemma || !capabilities.supportsLexicalClass {
                    XCTAssertTrue(summaries.allSatisfy { $0.assessmentPolicy == .directEvidenceOnly })
                }
                for anchor in corroboratedSingleAnchors {
                    let resolved = summaries.filter {
                        $0.anchorID == anchor
                            && $0.resolutionState == .resolvedSingle
                            && $0.assessmentPolicy == .fullInference
                    }
                    XCTAssertEqual(resolved.count, 1)
                }
                if configurationName == "no-schemes" {
                    XCTAssertFalse(tokens.isEmpty)
                    XCTAssertTrue(tokens.allSatisfy {
                        $0.taggedLemma == nil && $0.lexicalClassHypotheses.isEmpty && !$0.isConfidentName
                    })
                    XCTAssertTrue(occurrences.allSatisfy { $0.anchor.resolvedLemma == nil })
                    XCTAssertTrue(summaries.allSatisfy { $0.resolutionState == .unresolved })
                }

                let output: [String: Any] = [
                    "language": language.bcp47,
                    "fixture": fixtureName,
                    "configuration": configurationName,
                    "hostSchemes": host.availableTagSchemes.sorted(),
                    "enabledSchemes": capabilities.availableTagSchemes.sorted(),
                    "runtime": capabilities.runtimeSignature,
                    "tokenCount": tokens.count,
                    "taggedLemmaCount": tokens.filter { $0.taggedLemma != nil }.count,
                    "lexicalHypothesisCount": tokens.filter { !$0.lexicalClassHypotheses.isEmpty }.count,
                    "occurrenceCount": occurrences.count,
                    "resolvedAnchorCount": occurrences.filter { $0.anchor.resolvedLemma != nil }.count,
                    "corroboratedSingleAnchorCount": corroboratedSingleAnchors.count,
                    "usablePOSOccurrenceCount": occurrences.filter {
                        $0.analyses.contains { $0.confidence.isUsable }
                    }.count,
                    "fullInferenceMemberCount": summaries.filter {
                        $0.assessmentPolicy == .fullInference
                    }.reduce(0) { $0 + $1.occurrenceCount },
                    "directEvidenceMemberCount": summaries.filter {
                        $0.assessmentPolicy == .directEvidenceOnly
                    }.reduce(0) { $0 + $1.occurrenceCount },
                    "residualMemberCount": summaries.filter {
                        $0.canonicalKey.contains("|residual|")
                    }.reduce(0) { $0 + $1.occurrenceCount },
                    "resolvedSingleGroupCount": summaries.filter {
                        $0.resolutionState == .resolvedSingle
                            && $0.assessmentPolicy == .fullInference
                    }.count,
                    "resolvedSplitGroupCount": summaries.filter {
                        $0.resolutionState == .resolvedSplit
                            && $0.assessmentPolicy == .fullInference
                    }.count
                ]
                let data = try JSONSerialization.data(withJSONObject: output, options: [.sortedKeys])
                print("E03_PROVIDER_PROBE \(String(decoding: data, as: UTF8.self))")
            }
        }
    }
}
