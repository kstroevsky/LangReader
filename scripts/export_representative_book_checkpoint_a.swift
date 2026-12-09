import Foundation
import LeafReaderCore
import NaturalLanguage

private func exportBaseline(
    bundle: RepresentativeBookSampleBundle,
    checkpointID: String,
    revision: String,
    harnessSHA256: String,
    languageMode: String
) throws -> RepresentativeBookCheckpointExport {
    guard languageMode == "requested" else {
        throw RepresentativeBookCheckpointExportError.invalid(
            "checkpoint A supports requested-language export only"
        )
    }
    guard let index = VocabularyDocumentLemmaIndex(
        texts: bundle.sampledTexts,
        language: NLLanguage(rawValue: bundle.languageCode),
        maximumWorkerCount: 1
    ) else {
        throw RepresentativeBookCheckpointExportError.invalid("checkpoint A could not build vocabulary index")
    }

    // Observe the historical production aggregation after its POS reconciliation.
    // The broad `matches(lemma:selectedForm:)` lookup crosses lexical groups.
    var membersByKey: [String: [(unitIndex: Int, location: Int, length: Int, surface: String)]] = [:]
    let summaries = index.lemmaSummaries(onMember: { key, unitIndex, location, length, surface in
        membersByKey[key, default: []].append((unitIndex, location, length, surface))
    })
    var records: [RepresentativeBookCheckpointRecord] = []
    for summary in summaries {
        let members = membersByKey[summary.canonicalKey] ?? []
        guard members.count == summary.occurrenceCount else {
            throw RepresentativeBookCheckpointExportError.invalid(
                "checkpoint A production summary membership count disagrees with its observed members"
            )
        }
        for member in members {
            let unitIndex = member.unitIndex
            guard bundle.sampledUnitNumbers.indices.contains(unitIndex) else {
                throw RepresentativeBookCheckpointExportError.invalid(
                    "checkpoint A observed occurrence lies outside the sampled text"
                )
            }
            let physicalID = representativeBookPhysicalOccurrenceID(
                unitIndex: unitIndex,
                location: member.location,
                length: member.length
            )
            records.append(RepresentativeBookCheckpointRecord(
                assignmentID: representativeBookSHA256(
                    "\(physicalID)|\(summary.canonicalKey)"
                ),
                physicalOccurrenceID: physicalID,
                sampledUnitIndex: unitIndex,
                sourceUnitNumber: bundle.sampledUnitNumbers[unitIndex],
                utf16Location: member.location,
                utf16Length: member.length,
                surface: member.surface,
                requestedLanguage: bundle.languageCode,
                detectedLanguage: nil,
                routedLanguage: bundle.languageCode,
                lemmaOrAnchor: summary.lemmaKey,
                anchorKey: nil,
                predictedPartOfSpeech: summary.partOfSpeech.rawValue,
                finalLexicalKey: summary.canonicalKey,
                resolutionState: nil,
                assessmentIdentityPolicy: nil,
                contextFingerprint: representativeBookContextFingerprint(
                    text: bundle.sampledTexts[unitIndex],
                    location: member.location,
                    length: member.length
                ),
                providers: ["appleNaturalLanguage@osManaged"],
                reconcilerVersion: nil,
                analyses: []
            ))
        }
    }
    records.sort {
        if $0.sampledUnitIndex != $1.sampledUnitIndex {
            return $0.sampledUnitIndex < $1.sampledUnitIndex
        }
        if $0.utf16Location != $1.utf16Location { return $0.utf16Location < $1.utf16Location }
        if $0.utf16Length != $1.utf16Length { return $0.utf16Length < $1.utf16Length }
        return $0.assignmentID < $1.assignmentID
    }

    return RepresentativeBookCheckpointExport(
        schemaVersion: 2,
        checkpoint: RepresentativeBookCheckpointDescriptor(id: checkpointID, revision: revision),
        languageMode: languageMode,
        languageDecision: RepresentativeBookLanguageDecision(
            mode: languageMode,
            requestedLanguage: bundle.languageCode,
            detectedLanguage: nil,
            routedLanguage: bundle.languageCode,
            provenance: "requestedLanguage",
            status: "resolved",
            undeterminedReason: nil
        ),
        executionStatus: "completed",
        splitEventCapability: "unavailableHistoricalBaseline",
        documentAlias: bundle.documentAlias,
        sourceSHA256: bundle.sourceSHA256,
        annotationSHA256: bundle.annotationSHA256,
        candidateSelectionPolicyVersion: bundle.candidateSelectionPolicyVersion,
        sampledTextSHA256: bundle.sampledTextSHA256,
        languageCode: bundle.languageCode,
        documentFormat: bundle.documentFormat,
        dataRole: bundle.dataRole,
        sourceUnitKind: bundle.sourceUnitKind,
        sourceUnitCount: bundle.sourceUnitCount,
        sampledUnitNumbers: bundle.sampledUnitNumbers,
        environment: representativeBookEnvironment(
            naturalLanguageRuntime: "Apple NaturalLanguage; model revision not exposed",
            languageSelectionMode: languageMode,
            experimentHarnessSHA256: harnessSHA256
        ),
        records: records,
        splitEvents: []
    )
}

@main
private enum CheckpointABaselineExporterCLI {
    static func main() {
        do {
            let arguments = Array(CommandLine.arguments.dropFirst())
            guard arguments.count == 6 else {
                throw RepresentativeBookCheckpointExportError.usage
            }
            let bundle = try representativeBookReadBundle(arguments[0])
            let result = try exportBaseline(
                bundle: bundle,
                checkpointID: arguments[2],
                revision: arguments[3],
                harnessSHA256: arguments[4],
                languageMode: arguments[5]
            )
            try representativeBookWriteExport(result, path: arguments[1])
            print("wrote \(result.records.count) checkpoint-A assignments")
        } catch {
            FileHandle.standardError.write(Data("\(error)\n".utf8))
            exit(2)
        }
    }
}
