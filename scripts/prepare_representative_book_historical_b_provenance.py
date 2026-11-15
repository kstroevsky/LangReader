"""Version-bound, observation-only instrumentation for the archived B Core.

Only call after the frozen export observation hooks have been applied to an
isolated git archive. All edits happen under ignored .build, never in Core.
Each replacement must match the exact historical B implementation once.
"""

from pathlib import Path

from prepare_representative_book_checkpoint_source import INDEX_PATH, replace_once


B_REVISION = "ac321721cdd52d966cc859040106feb544a67735"


def instrument_historical_b(archive: Path) -> None:
    path = archive / INDEX_PATH
    source = path.read_text(encoding="utf-8")

    source = replace_once(source, "import NaturalLanguage\n", """import NaturalLanguage

// Development-only observations. This declaration exists only in the archived B build.
package struct VocabularyHistoricalBAttempt: Codable, Sendable {
    package let value: String
    package let state: String
    package let source: String?

    init(_ result: GermanLemmaResolution) {
        value = result.value
        switch result {
        case .resolved(_, let provenance):
            state = "resolved"
            switch provenance {
            case .naturalLanguage: source = "naturalLanguage"
            case .deterministicAdjectiveMorphology: source = "germanAdjective"
            }
        case .unresolved:
            state = "unresolved"
            source = nil
        }
    }
}

package struct VocabularyHistoricalBProvenance: Codable, Sendable {
    package let unitIndex: Int
    package let utf16Location: Int
    package let utf16Length: Int
    package let surface: String
    package let branch: String
    package let contextualTaggedLemma: String?
    package let contextualResolution: VocabularyHistoricalBAttempt?
    package let memoHit: Bool
    package let isolatedTaggedLemma: String?
    package let isolatedResolution: VocabularyHistoricalBAttempt?
    package let hyphenatedTaggedLemma: String?
    package let hyphenatedResolution: VocabularyHistoricalBAttempt?
    package let finalResolution: VocabularyHistoricalBAttempt
}

package struct VocabularyHistoricalBPOSObservation: Codable, Sendable {
    package let unitIndex: Int
    package let utf16Location: Int
    package let utf16Length: Int
    package let surface: String
    package let appleHypotheses: [String: Double]?
    package let analyses: [VocabularyMorphologicalAnalysis]
}
""", "B")
    source = replace_once(
        source,
        "        isCancelled: @escaping @Sendable () -> Bool = { false }\n    ) {",
        """        isCancelled: @escaping @Sendable () -> Bool = { false },
        onHistoricalBProvenance: @escaping @Sendable (VocabularyHistoricalBProvenance) -> Void = { _ in },
        onHistoricalBPOS: @escaping @Sendable (VocabularyHistoricalBPOSObservation) -> Void = { _ in }
    ) {""",
        "B",
    )
    source = replace_once(
        source,
        """                buffer.store(Self.buildPage(
                    text: texts[pageIndex],""",
        """                buffer.store(Self.buildPage(
                    unitIndex: pageIndex,
                    onProvenance: onHistoricalBProvenance,
                    onPOS: onHistoricalBPOS,
                    text: texts[pageIndex],""",
        "B",
    )
    source = replace_once(
        source,
        """    private static func buildPage(
        text: String,""",
        """    private static func buildPage(
        unitIndex: Int,
        onProvenance: @Sendable (VocabularyHistoricalBProvenance) -> Void,
        onPOS: @Sendable (VocabularyHistoricalBPOSObservation) -> Void,
        text: String,""",
        "B",
    )
    source = replace_once(
        source,
        """            let resolution = tokenResolution(
                surfaceForm: surface,
                taggedLemma: tag?.rawValue,""",
        """            let resolution = tokenResolution(
                unitIndex: unitIndex,
                range: range,
                onProvenance: onProvenance,
                surfaceForm: surface,
                taggedLemma: tag?.rawValue,""",
        "B",
    )
    source = replace_once(
        source,
        """            return LineWrap(
                occurrence: VocabularyTextOccurrence(range: match.range, matchedText: raw),
                dehyphenated: dehyphenated,
                hyphenated: hyphenated,
                dehyphenatedResolution: isolatedResolution(
                    surfaceForm: dehyphenated,
                    language: language,
                    tagger: fallbackTagger,
                    resolutionProvider: resolutionProvider
                ),
                hyphenatedResolution: isolatedResolution(
                    surfaceForm: hyphenated,
                    language: language,
                    tagger: fallbackTagger,
                    resolutionProvider: resolutionProvider
                )
            )""",
        """            var dehyphenatedTag: String?
            let dehyphenatedResolution = isolatedResolution(
                surfaceForm: dehyphenated,
                language: language,
                tagger: fallbackTagger,
                resolutionProvider: resolutionProvider,
                onTaggedLemma: { dehyphenatedTag = $0 }
            )
            var hyphenatedTag: String?
            let hyphenatedResolution = isolatedResolution(
                surfaceForm: hyphenated,
                language: language,
                tagger: fallbackTagger,
                resolutionProvider: resolutionProvider,
                onTaggedLemma: { hyphenatedTag = $0 }
            )
            onProvenance(VocabularyHistoricalBProvenance(
                unitIndex: unitIndex,
                utf16Location: match.range.location,
                utf16Length: match.range.length,
                surface: dehyphenated,
                branch: "lineWrap",
                contextualTaggedLemma: nil,
                contextualResolution: nil,
                memoHit: false,
                isolatedTaggedLemma: dehyphenatedTag,
                isolatedResolution: VocabularyHistoricalBAttempt(dehyphenatedResolution),
                hyphenatedTaggedLemma: hyphenatedTag,
                hyphenatedResolution: VocabularyHistoricalBAttempt(hyphenatedResolution),
                finalResolution: VocabularyHistoricalBAttempt(dehyphenatedResolution)
            ))
            return LineWrap(
                occurrence: VocabularyTextOccurrence(range: match.range, matchedText: raw),
                dehyphenated: dehyphenated,
                hyphenated: hyphenated,
                dehyphenatedResolution: dehyphenatedResolution,
                hyphenatedResolution: hyphenatedResolution
            )""",
        "B",
    )
    source = replace_once(
        source,
        """    private static func tokenResolution(
        surfaceForm: String,""",
        """    private static func tokenResolution(
        unitIndex: Int,
        range: NSRange,
        onProvenance: @Sendable (VocabularyHistoricalBProvenance) -> Void,
        surfaceForm: String,""",
        "B",
    )
    source = replace_once(
        source,
        """        let contextual = resolutionProvider(surfaceForm, taggedLemma, language)
        if case .resolved = contextual { return contextual }
        if let cached = lemmaMemo[surfaceForm] { return cached }
        let fallback = isolatedResolution(
            surfaceForm: surfaceForm,
            language: language,
            tagger: fallbackTagger,
            resolutionProvider: resolutionProvider
        )
        lemmaMemo[surfaceForm] = fallback
        return fallback""",
        """        let contextual = resolutionProvider(surfaceForm, taggedLemma, language)
        func emit(
            branch: String,
            memoHit: Bool,
            isolatedTaggedLemma: String?,
            isolated: GermanLemmaResolution?,
            final: GermanLemmaResolution
        ) {
            onProvenance(VocabularyHistoricalBProvenance(
                unitIndex: unitIndex,
                utf16Location: range.location,
                utf16Length: range.length,
                surface: surfaceForm,
                branch: branch,
                contextualTaggedLemma: taggedLemma,
                contextualResolution: VocabularyHistoricalBAttempt(contextual),
                memoHit: memoHit,
                isolatedTaggedLemma: isolatedTaggedLemma,
                isolatedResolution: isolated.map(VocabularyHistoricalBAttempt.init),
                hyphenatedTaggedLemma: nil,
                hyphenatedResolution: nil,
                finalResolution: VocabularyHistoricalBAttempt(final)
            ))
        }
        if case .resolved = contextual {
            emit(branch: "contextualResolved", memoHit: false,
                 isolatedTaggedLemma: nil, isolated: nil, final: contextual)
            return contextual
        }
        if let cached = lemmaMemo[surfaceForm] {
            emit(branch: "memoHit", memoHit: true,
                 isolatedTaggedLemma: nil, isolated: nil, final: cached)
            return cached
        }
        var isolatedTaggedLemma: String?
        let fallback = isolatedResolution(
            surfaceForm: surfaceForm,
            language: language,
            tagger: fallbackTagger,
            resolutionProvider: resolutionProvider,
            onTaggedLemma: { isolatedTaggedLemma = $0 }
        )
        lemmaMemo[surfaceForm] = fallback
        emit(branch: "isolatedFallback", memoHit: false,
             isolatedTaggedLemma: isolatedTaggedLemma, isolated: fallback, final: fallback)
        return fallback""",
        "B",
    )
    source = replace_once(
        source,
        """            let partOfSpeech = analyses.first { $0.confidence.isUsable }?.partOfSpeech ?? .unknown""",
        """            onPOS(VocabularyHistoricalBPOSObservation(
                unitIndex: unitIndex,
                utf16Location: range.location,
                utf16Length: range.length,
                surface: surface,
                appleHypotheses: Dictionary(uniqueKeysWithValues: hypotheses.map {
                    ($0.key, $0.value)
                }),
                analyses: analyses
            ))
            let partOfSpeech = analyses.first { $0.confidence.isUsable }?.partOfSpeech ?? .unknown""",
        "B",
    )
    source = replace_once(
        source,
        """        for lineWrap in lineWraps {
            let resolution = lineWrap.dehyphenatedResolution""",
        """        for lineWrap in lineWraps {
            let lineWrapAnalyses = [VocabularyMorphologicalAnalysis(
                lemma: lineWrap.dehyphenatedResolution.value,
                partOfSpeech: .unknown,
                source: .appleNaturalLanguage,
                confidence: .unavailable
            )]
            onPOS(VocabularyHistoricalBPOSObservation(
                unitIndex: unitIndex,
                utf16Location: lineWrap.occurrence.range.location,
                utf16Length: lineWrap.occurrence.range.length,
                surface: lineWrap.dehyphenated,
                appleHypotheses: nil,
                analyses: lineWrapAnalyses
            ))
            let resolution = lineWrap.dehyphenatedResolution""",
        "B",
    )
    source = replace_once(
        source,
        """                analyses: [VocabularyMorphologicalAnalysis(
                    lemma: displayLemma,
                    partOfSpeech: .unknown,
                    source: .appleNaturalLanguage,
                    confidence: .unavailable
                )],""",
        """                analyses: lineWrapAnalyses,""",
        "B",
    )
    source = replace_once(
        source,
        """    private static func isolatedResolution(
        surfaceForm: String,
        language: NLLanguage,
        tagger: NLTagger,
        resolutionProvider: VocabularyLemmaResolutionProvider
    ) -> GermanLemmaResolution {
        let word = VocabularyTextPolicy.normalizedVocabularyText(surfaceForm)
        guard VocabularyTextPolicy.isSingleEnglishWord(word), !word.isEmpty else {
            return .unresolved(surface: word)
        }""",
        """    private static func isolatedResolution(
        surfaceForm: String,
        language: NLLanguage,
        tagger: NLTagger,
        resolutionProvider: VocabularyLemmaResolutionProvider,
        onTaggedLemma: ((String?) -> Void)? = nil
    ) -> GermanLemmaResolution {
        let word = VocabularyTextPolicy.normalizedVocabularyText(surfaceForm)
        guard VocabularyTextPolicy.isSingleEnglishWord(word), !word.isEmpty else {
            onTaggedLemma?(nil)
            return .unresolved(surface: word)
        }""",
        "B",
    )
    source = replace_once(
        source,
        """        ).0?.rawValue
        return resolutionProvider(word, taggedLemma, language)
    }

    private static func exactSurfaceKey""",
        """        ).0?.rawValue
        onTaggedLemma?(taggedLemma)
        return resolutionProvider(word, taggedLemma, language)
    }

    private static func exactSurfaceKey""",
        "B",
    )
    path.write_text(source, encoding="utf-8")
