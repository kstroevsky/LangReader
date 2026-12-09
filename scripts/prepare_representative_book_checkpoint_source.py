"""Add read-only export observation hooks to isolated historical Core archives.

The source is taken from an immutable Git checkpoint. Each replacement is exact
and must occur once, so a source revision cannot silently change this probe.
Neither hook changes how production summaries are calculated.
"""

from pathlib import Path


INDEX_PATH = Path("Sources/LeafReaderCore/VocabularyReview/VocabularyDocumentLemmaIndex.swift")


def replace_once(source: str, before: str, after: str, checkpoint: str) -> str:
    if source.count(before) != 1:
        raise ValueError(
            f"checkpoint {checkpoint} source observation hook does not match its archived Core"
        )
    return source.replace(before, after, 1)


def prepare_checkpoint_source(archive: Path, checkpoint: str) -> None:
    path = archive / INDEX_PATH
    source = path.read_text(encoding="utf-8")
    if checkpoint == "A":
        source = replace_once(
            source,
            "package func lemmaSummaries() -> [VocabularyDocumentLemmaSummary] {",
            """package func lemmaSummaries(
        onMember: ((String, Int, Int, Int, String) -> Void)? = nil
    ) -> [VocabularyDocumentLemmaSummary] {""",
            checkpoint,
        )
        source = replace_once(
            source,
            """                aggregate.count += occurrences.count
                aggregate.nameCount += page.nameOccurrenceCountsByLexicalKey[sourceKey] ?? 0""",
            """                aggregate.count += occurrences.count
                for occurrence in occurrences {
                    onMember?(
                        key,
                        unitIndex,
                        occurrence.range.location,
                        occurrence.range.length,
                        occurrence.matchedText
                    )
                }
                aggregate.nameCount += page.nameOccurrenceCountsByLexicalKey[sourceKey] ?? 0""",
            checkpoint,
        )
    elif checkpoint in ("B", "C"):
        source = replace_once(
            source,
            """package func lexicalSummaries(
        reconciler: VocabularyLexicalReconciler = VocabularyLexicalReconciler()
    ) -> [VocabularyDocumentLemmaSummary] {""",
            """package func lexicalSummaries(
        reconciler: VocabularyLexicalReconciler = VocabularyLexicalReconciler(),
        onPreparedOccurrences: (([VocabularyOccurrenceAnalysis]) -> Void)? = nil,
        onSummaryMember: ((VocabularyOccurrenceAnalysisID, String, VocabularyLexicalResolutionState, VocabularyAssessmentIdentityPolicy) -> Void)? = nil
    ) -> [VocabularyDocumentLemmaSummary] {""",
            checkpoint,
        )
        source = replace_once(
            source,
            """            let canonicalKey = lexicalItemID?.canonicalKey
                ?? anchor.canonicalKey + (residual ? "|residual" : "") + directEvidenceSuffix
            summaries.append(VocabularyDocumentLemmaSummary(""",
            """            let canonicalKey = lexicalItemID?.canonicalKey
                ?? anchor.canonicalKey + (residual ? "|residual" : "") + directEvidenceSuffix
            for record in selected {
                onSummaryMember?(
                    record.analysis.occurrenceID, canonicalKey, resolutionState, assessmentPolicy
                )
            }
            summaries.append(VocabularyDocumentLemmaSummary(""",
            checkpoint,
        )
        source = replace_once(
            source,
            """        let recordsByID = Dictionary(uniqueKeysWithValues: records.map {
            ($0.analysis.occurrenceID, $0)
        })""",
            """        onPreparedOccurrences?(records.map(\\.analysis))
        let recordsByID = Dictionary(uniqueKeysWithValues: records.map {
            ($0.analysis.occurrenceID, $0)
        })""",
            checkpoint,
        )
    else:
        raise ValueError(f"unknown historical checkpoint: {checkpoint}")

    path.write_text(source, encoding="utf-8")
