import Foundation
import LeafReaderCore
import NaturalLanguage

private struct FinalAssignment {
    let finalLexicalKey: String?
    let resolutionState: String
    let assessmentIdentityPolicy: String
    let reconcilerVersion: String
}

private struct ReconciliationExport {
    let assignments: [VocabularyOccurrenceAnalysisID: FinalAssignment]
    let splitEvents: [RepresentativeBookSplitEvent]
}

private struct ProductionSummaryMember {
    let canonicalKey: String
    let resolutionState: VocabularyLexicalResolutionState
    let assessmentPolicy: VocabularyAssessmentIdentityPolicy
}

private func verifyReconciliationMembership(
    occurrences: [VocabularyOccurrenceAnalysis],
    production: [VocabularyOccurrenceAnalysisID: ProductionSummaryMember],
    exported: [VocabularyOccurrenceAnalysisID: FinalAssignment]
) throws {
    guard production.count == occurrences.count, exported.count == occurrences.count else {
        throw RepresentativeBookCheckpointExportError.invalid(
            "checkpoint B/C production and export membership coverage differs"
        )
    }
    var directOrdinals: [VocabularyOccurrenceAnalysisID: Int] = [:]
    for anchorOccurrences in Dictionary(grouping: occurrences, by: \.anchor).values {
        let ordered = anchorOccurrences.sorted {
            let lhs = $0.sourceRange
            let rhs = $1.sourceRange
            if lhs.unitIndex != rhs.unitIndex { return lhs.unitIndex < rhs.unitIndex }
            if lhs.utf16Location != rhs.utf16Location { return lhs.utf16Location < rhs.utf16Location }
            return lhs.utf16Length < rhs.utf16Length
        }
        for (ordinal, occurrence) in ordered.enumerated() {
            directOrdinals[occurrence.occurrenceID] = ordinal
        }
    }
    for occurrence in occurrences {
        guard let member = production[occurrence.occurrenceID],
              let assignment = exported[occurrence.occurrenceID],
              assignment.resolutionState == member.resolutionState.rawValue,
              assignment.assessmentIdentityPolicy == member.assessmentPolicy.rawValue,
              assignment.finalLexicalKey == (
                  member.assessmentPolicy == .fullInference ? member.canonicalKey : nil
              ) else {
            throw RepresentativeBookCheckpointExportError.invalid(
                "checkpoint B/C occurrence assignment disagrees with production summary membership"
            )
        }
        if member.assessmentPolicy == .directEvidenceOnly {
            let isResidual = member.resolutionState == .resolvedSingle
                || member.resolutionState == .resolvedSplit
            guard let ordinal = directOrdinals[occurrence.occurrenceID],
                  member.canonicalKey == occurrence.anchor.canonicalKey
                    + (isResidual ? "|residual" : "") + "|direct|\(ordinal)" else {
                throw RepresentativeBookCheckpointExportError.invalid(
                    "checkpoint B/C direct-evidence candidate identity disagrees with production"
                )
            }
        }
    }
}

private func reconciliationExport(
    occurrences: [VocabularyOccurrenceAnalysis],
    scopeID: String
) -> ReconciliationExport {
    let reconciler = VocabularyLexicalReconciler()
    let byAnchor = Dictionary(grouping: occurrences, by: \.anchor)
    let physicalIDs = Dictionary(uniqueKeysWithValues: occurrences.map { occurrence in
        let range = occurrence.sourceRange
        return (
            occurrence.occurrenceID,
            representativeBookPhysicalOccurrenceID(
                unitIndex: range.unitIndex,
                location: range.utf16Location,
                length: range.utf16Length
            )
        )
    })
    var result: [VocabularyOccurrenceAnalysisID: FinalAssignment] = [:]
    var splitEvents: [RepresentativeBookSplitEvent] = []

    func set(
        ids: [VocabularyOccurrenceAnalysisID],
        finalKey: String?,
        state: VocabularyLexicalResolutionState,
        policy: String,
        reconcilerVersion: String
    ) {
        for id in ids {
            result[id] = FinalAssignment(
                finalLexicalKey: finalKey,
                resolutionState: state.rawValue,
                assessmentIdentityPolicy: policy,
                reconcilerVersion: reconcilerVersion
            )
        }
    }

    for anchor in byAnchor.keys.sorted(by: { $0.canonicalKey < $1.canonicalKey }) {
        let anchorOccurrences = byAnchor[anchor] ?? []
        let resolution = reconciler.reconcile(anchor: anchor, occurrences: anchorOccurrences)
        switch resolution {
        case .resolvedSingle(let group):
            set(
                ids: group.assignedOccurrenceIDs,
                finalKey: group.lexicalItemID.canonicalKey,
                state: .resolvedSingle,
                policy: "fullInference",
                reconcilerVersion: group.diagnostics.reconcilerVersion
            )
            set(
                ids: group.residualOccurrenceIDs,
                finalKey: nil,
                state: .resolvedSingle,
                policy: "directEvidenceOnly",
                reconcilerVersion: group.diagnostics.reconcilerVersion
            )
        case .resolvedSplit(let partition):
            for child in partition.children {
                set(
                    ids: child.assignedOccurrenceIDs,
                    finalKey: child.lexicalItemID.canonicalKey,
                    state: .resolvedSplit,
                    policy: "fullInference",
                    reconcilerVersion: partition.diagnostics.reconcilerVersion
                )
            }
            set(
                ids: partition.residualOccurrenceIDs,
                finalKey: nil,
                state: .resolvedSplit,
                policy: "directEvidenceOnly",
                reconcilerVersion: partition.diagnostics.reconcilerVersion
            )

            let members = anchorOccurrences.compactMap {
                physicalIDs[$0.occurrenceID]
            }.sorted()
            let children = partition.children.map { child in
                RepresentativeBookSplitChild(
                    lexicalKey: child.lexicalItemID.canonicalKey,
                    assignedPhysicalOccurrenceIDs: child.assignedOccurrenceIDs.compactMap {
                        physicalIDs[$0]
                    }.sorted()
                )
            }.sorted { $0.lexicalKey < $1.lexicalKey }
            let residuals = partition.residualOccurrenceIDs.compactMap {
                physicalIDs[$0]
            }.sorted()
            let decisionMaterial = [
                scopeID,
                anchor.canonicalKey,
                members.joined(separator: ","),
                partition.diagnostics.reconcilerVersion
            ].joined(separator: "|")
            splitEvents.append(RepresentativeBookSplitEvent(
                decisionID: representativeBookSHA256(decisionMaterial),
                anchorKey: anchor.canonicalKey,
                resolutionState: VocabularyLexicalResolutionState.resolvedSplit.rawValue,
                memberPhysicalOccurrenceIDs: members,
                children: children,
                residualPhysicalOccurrenceIDs: residuals,
                support: partition.diagnostics.childSupport.map { support in
                    RepresentativeBookSplitSupport(
                        partOfSpeech: support.partOfSpeech.rawValue,
                        supportingOccurrenceCount: support.supportingOccurrenceCount,
                        distinctContextCount: support.distinctContextCount,
                        strongContextualOccurrenceCount: support.strongContextualOccurrenceCount,
                        attestationSources: support.attestationSources.map(\.rawValue).sorted()
                    )
                }.sorted { $0.partOfSpeech < $1.partOfSpeech },
                providers: partition.diagnostics.providers.map(\.rawValue).sorted(),
                reconcilerVersion: partition.diagnostics.reconcilerVersion
            ))
        case .ambiguous(let group):
            set(
                ids: group.occurrenceIDs,
                finalKey: nil,
                state: .ambiguous,
                policy: "directEvidenceOnly",
                reconcilerVersion: group.diagnostics.reconcilerVersion
            )
        case .unresolved(let group):
            set(
                ids: group.occurrenceIDs,
                finalKey: nil,
                state: .unresolved,
                policy: "directEvidenceOnly",
                reconcilerVersion: group.diagnostics.reconcilerVersion
            )
        }
    }

    return ReconciliationExport(
        assignments: result,
        splitEvents: splitEvents.sorted { $0.decisionID < $1.decisionID }
    )
}

private func strongestPart(_ analyses: [VocabularyMorphologicalAnalysis]) -> String? {
    analyses.first(where: { $0.confidence == .strong || $0.confidence == .usable })?.partOfSpeech.rawValue
        ?? analyses.first?.partOfSpeech.rawValue
}

private func exportCheckpoint(
    bundle: RepresentativeBookSampleBundle,
    checkpointID: String,
    revision: String,
    harnessSHA256: String,
    languageMode: String
) throws -> RepresentativeBookCheckpointExport {
    let detectedLanguage: String?
    let routedLanguage: String?
    let index: VocabularyDocumentLemmaIndex?
    let runtimeDescription: String
    let languageDecision: RepresentativeBookLanguageDecision
    let executionStatus: String

    #if CHECKPOINT_C
    guard let requestedLanguage = VocabularyLanguageID(bundle.languageCode) else {
        throw RepresentativeBookCheckpointExportError.invalid("invalid BCP-47 language in sample bundle")
    }
    switch languageMode {
    case "requested":
        let capabilities = AppleVocabularyLinguisticCapabilities.probe(language: requestedLanguage)
        guard let built = VocabularyDocumentLemmaIndex(
            texts: bundle.sampledTexts,
            language: requestedLanguage,
            maximumWorkerCount: 1,
            analyzerFactory: capabilities.analyzerFactory
        ) else {
            throw RepresentativeBookCheckpointExportError.invalid(
                "checkpoint C requested-language mode could not build vocabulary index"
            )
        }
        detectedLanguage = nil
        routedLanguage = requestedLanguage.bcp47
        index = built
        runtimeDescription = capabilities.runtimeSignature
        executionStatus = "completed"
        languageDecision = RepresentativeBookLanguageDecision(
            mode: languageMode,
            requestedLanguage: bundle.languageCode,
            detectedLanguage: nil,
            routedLanguage: requestedLanguage.bcp47,
            provenance: "requestedLanguage",
            status: "resolved",
            undeterminedReason: nil
        )
    case "automatic":
        let detection = VocabularyLanguageDetector.resolution(
            pageCount: bundle.sampledTexts.count,
            pageText: { bundle.sampledTexts.indices.contains($0) ? bundle.sampledTexts[$0] : nil },
            recognizer: AppleVocabularyLanguageRecognizer()
        )
        switch detection {
        case .resolved(let resolved):
            let capabilities = AppleVocabularyLinguisticCapabilities.probe(language: resolved.id)
            guard let built = VocabularyDocumentLemmaIndex(
                texts: bundle.sampledTexts,
                language: resolved.id,
                maximumWorkerCount: 1,
                analyzerFactory: capabilities.analyzerFactory
            ) else {
                throw RepresentativeBookCheckpointExportError.invalid(
                    "checkpoint C automatic mode could not build vocabulary index"
                )
            }
            detectedLanguage = resolved.id.bcp47
            routedLanguage = resolved.id.bcp47
            index = built
            runtimeDescription = capabilities.runtimeSignature
            executionStatus = "completed"
            languageDecision = RepresentativeBookLanguageDecision(
                mode: languageMode,
                requestedLanguage: bundle.languageCode,
                detectedLanguage: resolved.id.bcp47,
                routedLanguage: resolved.id.bcp47,
                provenance: resolved.provenance.rawValue,
                status: "resolved",
                undeterminedReason: nil
            )
        case .undetermined(let evidence):
            detectedLanguage = nil
            routedLanguage = nil
            index = nil
            runtimeDescription = "Apple NaturalLanguage; automatic language undetermined"
            executionStatus = "completedWithUndeterminedLanguage"
            languageDecision = RepresentativeBookLanguageDecision(
                mode: languageMode,
                requestedLanguage: bundle.languageCode,
                detectedLanguage: nil,
                routedLanguage: nil,
                provenance: "automaticDetection",
                status: "undetermined",
                undeterminedReason: evidence.undeterminedReason?.rawValue
            )
        }
    default:
        throw RepresentativeBookCheckpointExportError.invalid(
            "checkpoint C language mode must be requested or automatic"
        )
    }
    #else
    guard languageMode == "requested" else {
        throw RepresentativeBookCheckpointExportError.invalid(
            "checkpoint B supports requested-language export only"
        )
    }
    detectedLanguage = nil
    routedLanguage = bundle.languageCode
    guard let built = VocabularyDocumentLemmaIndex(
        texts: bundle.sampledTexts,
        language: NLLanguage(rawValue: bundle.languageCode),
        maximumWorkerCount: 1
    ) else {
        throw RepresentativeBookCheckpointExportError.invalid("checkpoint B could not build vocabulary index")
    }
    index = built
    runtimeDescription = "Apple NaturalLanguage; pre-ADR-0002 routing"
    executionStatus = "completed"
    languageDecision = RepresentativeBookLanguageDecision(
        mode: languageMode,
        requestedLanguage: bundle.languageCode,
        detectedLanguage: nil,
        routedLanguage: bundle.languageCode,
        provenance: "requestedLanguage",
        status: "resolved",
        undeterminedReason: nil
    )
    #endif

    // Observe the prepared occurrences and final member identities from the
    // historical lexicalSummaries projection, including anchor promotion.
    var occurrences: [VocabularyOccurrenceAnalysis] = []
    var productionMembers: [VocabularyOccurrenceAnalysisID: ProductionSummaryMember] = [:]
    var hasDuplicateProductionMember = false
    let productionSummaries = index?.lexicalSummaries(onPreparedOccurrences: {
        occurrences = $0
    }, onSummaryMember: { id, canonicalKey, state, policy in
        let previous = productionMembers.updateValue(
            ProductionSummaryMember(
                canonicalKey: canonicalKey,
                resolutionState: state,
                assessmentPolicy: policy
            ),
            forKey: id
        )
        if previous != nil { hasDuplicateProductionMember = true }
    }) ?? []
    let reconciled = reconciliationExport(
        occurrences: occurrences,
        scopeID: "\(bundle.documentAlias)|\(bundle.sampledTextSHA256)|\(languageMode)"
    )
    let productionFullInference = Dictionary(
        grouping: productionSummaries.filter { $0.assessmentPolicy == .fullInference },
        by: \.canonicalKey
    ).mapValues { $0.reduce(0) { $0 + $1.occurrenceCount } }
    let exportedFullInference = Dictionary(
        grouping: reconciled.assignments.values.compactMap { assignment -> String? in
            assignment.assessmentIdentityPolicy == "fullInference"
                ? assignment.finalLexicalKey : nil
        },
        by: { $0 }
    ).mapValues(\.count)
    let productionDirectCount = productionSummaries
        .filter { $0.assessmentPolicy == .directEvidenceOnly }
        .reduce(0) { $0 + $1.occurrenceCount }
    let exportedDirectCount = reconciled.assignments.values.filter {
        $0.assessmentIdentityPolicy == "directEvidenceOnly"
    }.count
    guard !hasDuplicateProductionMember,
          productionFullInference == exportedFullInference,
          productionDirectCount == exportedDirectCount,
          reconciled.assignments.count == occurrences.count else {
        throw RepresentativeBookCheckpointExportError.invalid(
            "checkpoint B/C observed reconciliation disagrees with its production summaries"
        )
    }
    try verifyReconciliationMembership(
        occurrences: occurrences,
        production: productionMembers,
        exported: reconciled.assignments
    )
    let finalByID = reconciled.assignments
    let records = occurrences.compactMap { occurrence -> RepresentativeBookCheckpointRecord? in
        let range = occurrence.sourceRange
        guard bundle.sampledTexts.indices.contains(range.unitIndex),
              bundle.sampledUnitNumbers.indices.contains(range.unitIndex) else { return nil }
        let final = finalByID[occurrence.occurrenceID]
        let physicalID = representativeBookPhysicalOccurrenceID(
            unitIndex: range.unitIndex,
            location: range.utf16Location,
            length: range.utf16Length
        )
        let analysisRows = occurrence.analyses.map {
            RepresentativeBookExportAnalysis(
                lemma: $0.lemma,
                partOfSpeech: $0.partOfSpeech.rawValue,
                source: $0.source.rawValue,
                rawScore: $0.rawScore,
                confidence: $0.confidence.rawValue
            )
        }
        let providerNames = Array(Set(occurrence.analyses.map(\.source.rawValue))).sorted()
        return RepresentativeBookCheckpointRecord(
            assignmentID: representativeBookSHA256(
                "\(physicalID)|\(final?.finalLexicalKey ?? occurrence.anchor.canonicalKey)"
            ),
            physicalOccurrenceID: physicalID,
            sampledUnitIndex: range.unitIndex,
            sourceUnitNumber: bundle.sampledUnitNumbers[range.unitIndex],
            utf16Location: range.utf16Location,
            utf16Length: range.utf16Length,
            surface: occurrence.surface,
            requestedLanguage: bundle.languageCode,
            detectedLanguage: detectedLanguage,
            routedLanguage: routedLanguage,
            lemmaOrAnchor: occurrence.anchor.displayValue,
            anchorKey: occurrence.anchor.canonicalKey,
            predictedPartOfSpeech: strongestPart(occurrence.analyses),
            finalLexicalKey: final?.finalLexicalKey,
            resolutionState: final?.resolutionState,
            assessmentIdentityPolicy: final?.assessmentIdentityPolicy,
            contextFingerprint: occurrence.contextFingerprint,
            providers: providerNames,
            reconcilerVersion: final?.reconcilerVersion,
            analyses: analysisRows
        )
    }.sorted {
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
        languageDecision: languageDecision,
        executionStatus: executionStatus,
        splitEventCapability: "actualReconcilerEvents",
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
            naturalLanguageRuntime: runtimeDescription,
            languageSelectionMode: languageMode,
            experimentHarnessSHA256: harnessSHA256
        ),
        records: records,
        splitEvents: reconciled.splitEvents
    )
}

@main
private enum CheckpointBCExporterCLI {
    static func main() {
        do {
            let arguments = Array(CommandLine.arguments.dropFirst())
            guard arguments.count == 6 else {
                throw RepresentativeBookCheckpointExportError.usage
            }
            let bundle = try representativeBookReadBundle(arguments[0])
            let result = try exportCheckpoint(
                bundle: bundle,
                checkpointID: arguments[2],
                revision: arguments[3],
                harnessSHA256: arguments[4],
                languageMode: arguments[5]
            )
            try representativeBookWriteExport(result, path: arguments[1])
            print(
                "wrote \(result.records.count) checkpoint-\(arguments[2]) "
                    + "\(languageModeLabel(result.languageMode)) occurrence records"
            )
        } catch {
            FileHandle.standardError.write(Data("\(error)\n".utf8))
            exit(2)
        }
    }

    private static func languageModeLabel(_ mode: String) -> String {
        "\(mode)-language"
    }
}
