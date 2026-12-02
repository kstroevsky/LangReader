import Foundation
import NaturalLanguage
import XCTest
import LeafReaderCore
@testable import LeafReaderApp

@MainActor
final class VocabularyPreparationCoordinatorXCTests: XCTestCase {
    private let fixtureText = "They develop tools. She developed one while developing another. Development continues. Readers learn vocabulary."
    private let readerPriorStore = FakeVocabularyReaderPriorStore()
    private let researchEvidenceStore = FakeVocabularyResearchEvidenceStore()

    func testPDFAndWebSnapshotsProduceEquivalentInventories() async throws {
        let text = fixtureText
        let pdfSource = try FakeVocabularyPreparationSource(text: text, kind: .pdf)
        let webSource = try FakeVocabularyPreparationSource(text: text, kind: .epub)
        let pdfLibrary = FakeVocabularyPreparationLibrary()
        let webLibrary = FakeVocabularyPreparationLibrary()
        let provider = FakeVocabularyPreparationDefinitionProvider()
        let pdf = VocabularyPreparationCoordinator(
            documentSource: pdfSource,
            library: pdfLibrary,
            languageCatalog: VocabularyLanguageCatalogFactory.live(definitionProviderOverride: provider),
            readerPriorStore: readerPriorStore,
            researchEvidenceStore: researchEvidenceStore
        )
        let web = VocabularyPreparationCoordinator(
            documentSource: webSource,
            library: webLibrary,
            languageCatalog: VocabularyLanguageCatalogFactory.live(definitionProviderOverride: provider),
            readerPriorStore: readerPriorStore,
            researchEvidenceStore: researchEvidenceStore
        )

        pdf.resetForCurrentDocument()
        web.resetForCurrentDocument()
        pdf.startAnalysis()
        web.startAnalysis()
        try await waitUntil { pdf.phase == .inventory && web.phase == .inventory }

        XCTAssertGreaterThan(pdfSource.lemmaSummaryCount, 0)
        XCTAssertNotEqual(pdfSource.lemmaNameFlags.values.filter { $0 }.count, pdfSource.lemmaSummaryCount)
        XCTAssertGreaterThan(pdf.inventory?.candidates.count ?? 0, 0)
        XCTAssertEqual(
            pdf.inventory?.candidates.map { "\($0.canonicalKey):\($0.occurrenceCount)" },
            web.inventory?.candidates.map { "\($0.canonicalKey):\($0.occurrenceCount)" }
        )
    }

    func testLexicalReconciliationVersionChangeClearsIncompatiblePersistedSessionState() async throws {
        let source = try FakeVocabularyPreparationSource(text: fixtureText, kind: .pdf)
        let sessionStore = VocabularyPreparationSessionStore(documentID: source.identity.documentID)
        let flagKey = "LeafReader.experimentalLexicalReconciliation"
        let legacyFlagKey = "LeafReader.experimentalLexicalReconciliationV4"
        let previousFlag = UserDefaults.standard.object(forKey: flagKey)
        let previousLegacyFlag = UserDefaults.standard.object(forKey: legacyFlagKey)
        defer {
            sessionStore.clear()
            if let previousFlag {
                UserDefaults.standard.set(previousFlag, forKey: flagKey)
            } else {
                UserDefaults.standard.removeObject(forKey: flagKey)
            }
            if let previousLegacyFlag {
                UserDefaults.standard.set(previousLegacyFlag, forKey: legacyFlagKey)
            } else {
                UserDefaults.standard.removeObject(forKey: legacyFlagKey)
            }
        }
        sessionStore.save(VocabularyPreparationSession(
            answers: [VocabularyAssessmentAnswer(canonicalKey: "legacy-item", evidence: .legacyKnown)],
            finalSelection: ["legacy-item"],
            // Version 6 is the superseded experimental lexical protocol whose
            // renderer-offset candidate identity must not resume under v7.
            algorithmVersion: 6,
            readerPriorContributionRecorded: true,
            readerPriorContributionID: "legacy-contribution"
        ))
        UserDefaults.standard.removeObject(forKey: flagKey)
        UserDefaults.standard.set(true, forKey: legacyFlagKey)

        let coordinator = VocabularyPreparationCoordinator(
            documentSource: source,
            library: FakeVocabularyPreparationLibrary(),
            languageCatalog: VocabularyLanguageCatalogFactory.live(definitionProviderOverride: FakeVocabularyPreparationDefinitionProvider()),
            readerPriorStore: readerPriorStore,
            researchEvidenceStore: researchEvidenceStore
        )
        XCTAssertTrue(coordinator.experimentalLexicalReconciliationEnabled)
        XCTAssertTrue(UserDefaults.standard.bool(forKey: flagKey))
        coordinator.resetForCurrentDocument()
        coordinator.startAnalysis()
        try await waitUntil { coordinator.phase == .inventory }

        let migrated = try XCTUnwrap(sessionStore.load())
        XCTAssertEqual(
            migrated.algorithmVersion,
            VocabularyPreparationSession.lexicalReconciliationAlgorithmVersion
        )
        XCTAssertEqual(migrated.algorithmVersion, 7)
        XCTAssertTrue(migrated.answers.isEmpty)
        XCTAssertTrue(migrated.finalSelection.isEmpty)
        XCTAssertNil(migrated.predictionAudit)
        XCTAssertNil(migrated.readerPriorContributionRecorded)
        XCTAssertNil(migrated.readerPriorContributionID)
        XCTAssertNotNil(migrated.compatibilityFingerprint)
        XCTAssertEqual(migrated.documentIdentity, source.identity.documentID)
        let archivedSessions = sessionStore.archivedSessions()
        XCTAssertEqual(archivedSessions.count, 1)
        let archived = try XCTUnwrap(archivedSessions.first)
        XCTAssertEqual(archived.session.algorithmVersion, 6)
        XCTAssertEqual(archived.session.finalSelection, ["legacy-item"])
    }

    func testStaleSnapshotNeverPublishesInventoryAcrossPDFAndWebReopen() async throws {
        for kind in [ReaderDocumentKind.pdf, .epub] {
            let source = try FakeVocabularyPreparationSource(
                text: fixtureText,
                kind: kind,
                snapshotDelayNanoseconds: 80_000_000
            )
            let coordinator = VocabularyPreparationCoordinator(
                documentSource: source,
                library: FakeVocabularyPreparationLibrary(),
                languageCatalog: VocabularyLanguageCatalogFactory.live(definitionProviderOverride: FakeVocabularyPreparationDefinitionProvider()),
                readerPriorStore: readerPriorStore,
                researchEvidenceStore: researchEvidenceStore
            )
            coordinator.resetForCurrentDocument()
            coordinator.startAnalysis()
            source.advanceGeneration()

            try await Task.sleep(nanoseconds: 150_000_000)
            XCTAssertNil(coordinator.inventory, "stale \(kind) snapshot must not publish after reopen")
            XCTAssertNotEqual(coordinator.phase, .inventory)
        }
    }

    func testDelayedDefinitionNeverPublishesAfterLanguageRevisionAcrossPDFAndWeb() async throws {
        for kind in [ReaderDocumentKind.pdf, .epub] {
            let source = try FakeVocabularyPreparationSource(text: fixtureText, kind: kind)
            let provider = ControlledVocabularyPreparationDefinitionProvider()
            let coordinator = VocabularyPreparationCoordinator(
                documentSource: source,
                library: FakeVocabularyPreparationLibrary(),
                languageCatalog: VocabularyLanguageCatalogFactory.live(definitionProviderOverride: provider),
                readerPriorStore: readerPriorStore,
                researchEvidenceStore: researchEvidenceStore
            )
            coordinator.resetForCurrentDocument()
            coordinator.startAnalysis()
            try await waitUntil { coordinator.phase == .inventory }
            coordinator.beginAssessment()
            try await waitUntil { await provider.requestCount() == 1 }

            source.advanceLanguageRevision()
            await provider.release()
            try await waitUntil { await provider.completedCount() == 1 }
            await Task.yield()

            XCTAssertEqual(coordinator.definitionState, .hidden, "stale \(kind) definition must not publish after language change")
        }
    }

    func testDelayedDefinitionNeverPublishesAfterSameDocumentReopenAcrossPDFAndWeb() async throws {
        for kind in [ReaderDocumentKind.pdf, .epub] {
            let source = try FakeVocabularyPreparationSource(text: fixtureText, kind: kind)
            let provider = ControlledVocabularyPreparationDefinitionProvider()
            let coordinator = VocabularyPreparationCoordinator(
                documentSource: source,
                library: FakeVocabularyPreparationLibrary(),
                languageCatalog: VocabularyLanguageCatalogFactory.live(definitionProviderOverride: provider),
                readerPriorStore: readerPriorStore,
                researchEvidenceStore: researchEvidenceStore
            )
            coordinator.resetForCurrentDocument()
            coordinator.startAnalysis()
            try await waitUntil { coordinator.phase == .inventory }
            coordinator.beginAssessment()
            try await waitUntil { await provider.requestCount() == 1 }

            source.advanceGeneration()
            await provider.release()
            try await waitUntil { await provider.completedCount() == 1 }
            await Task.yield()

            XCTAssertEqual(coordinator.definitionState, .hidden, "stale \(kind) definition must not publish after reopen")
        }
    }

    func testPrefetchStaysHiddenUntilRevealAndRetryRecovers() async throws {
        let source = try FakeVocabularyPreparationSource(
            text: fixtureText,
            kind: .epub
        )
        let library = FakeVocabularyPreparationLibrary()
        let provider = FakeVocabularyPreparationDefinitionProvider(failFirstRequest: true)
        let coordinator = VocabularyPreparationCoordinator(
            documentSource: source,
            library: library,
            languageCatalog: VocabularyLanguageCatalogFactory.live(definitionProviderOverride: provider),
            readerPriorStore: readerPriorStore,
            researchEvidenceStore: researchEvidenceStore
        )
        coordinator.resetForCurrentDocument()
        coordinator.startAnalysis()
        try await waitUntil { coordinator.phase == .inventory }
        coordinator.beginAssessment()
        try await waitUntil { coordinator.phase == .assessment }
        try await waitUntil { await provider.requestCount() == 1 }

        XCTAssertEqual(coordinator.definitionState, .hidden)
        coordinator.revealCurrentQuestion()
        try await waitUntil {
            if case .unavailable = coordinator.definitionState { return true }
            return false
        }
        coordinator.retryDefinition()
        try await waitUntil {
            if case .available = coordinator.definitionState { return true }
            return false
        }
        let requestCount = await provider.requestCount()
        XCTAssertEqual(requestCount, 2)
    }

    func testSkipMovesOnWithoutConsumingAnsweredSlot() async throws {
        let source = try FakeVocabularyPreparationSource(
            text: fixtureText,
            kind: .pdf
        )
        let coordinator = VocabularyPreparationCoordinator(
            documentSource: source,
            library: FakeVocabularyPreparationLibrary(),
            languageCatalog: VocabularyLanguageCatalogFactory.live(definitionProviderOverride: FakeVocabularyPreparationDefinitionProvider()),
            readerPriorStore: readerPriorStore,
            researchEvidenceStore: researchEvidenceStore
        )
        coordinator.resetForCurrentDocument()
        coordinator.startAnalysis()
        try await waitUntil { coordinator.phase == .inventory }
        coordinator.beginAssessment()
        try await waitUntil { coordinator.phase == .assessment }
        let firstKey = try XCTUnwrap(coordinator.currentCandidate?.canonicalKey)

        coordinator.skipDefinition()
        try await waitUntil {
            coordinator.phase == .assessment && coordinator.currentCandidate?.canonicalKey != firstKey
        }
        XCTAssertEqual(coordinator.answeredCount, 0)
    }

    func testKnownAnswerDoesNotCountUntilVerifiedAfterReveal() async throws {
        let source = try FakeVocabularyPreparationSource(text: fixtureText, kind: .pdf)
        let coordinator = VocabularyPreparationCoordinator(
            documentSource: source,
            library: FakeVocabularyPreparationLibrary(),
            languageCatalog: VocabularyLanguageCatalogFactory.live(definitionProviderOverride: FakeVocabularyPreparationDefinitionProvider()),
            readerPriorStore: readerPriorStore,
            researchEvidenceStore: researchEvidenceStore
        )
        coordinator.resetForCurrentDocument()
        coordinator.startAnalysis()
        try await waitUntil { coordinator.phase == .inventory }
        coordinator.beginAssessment()
        try await waitUntil { coordinator.phase == .assessment }

        coordinator.chooseKnown()
        XCTAssertEqual(coordinator.interactionState, .pendingKnownVerification)
        XCTAssertEqual(coordinator.answeredCount, 0)
        try await waitUntil {
            if case .available = coordinator.definitionState { return true }
            return false
        }
        XCTAssertEqual(coordinator.answeredCount, 0)
        coordinator.verifyKnown(correct: true)
        try await waitUntil { coordinator.answeredCount == 1 && coordinator.phase == .assessment }
    }

    func testVerifiedKnownUsesExactPrecomputedAdvanceWhenReady() async throws {
        let source = try FakeVocabularyPreparationSource(text: fixtureText, kind: .pdf)
        let coordinator = VocabularyPreparationCoordinator(
            documentSource: source,
            library: FakeVocabularyPreparationLibrary(),
            languageCatalog: VocabularyLanguageCatalogFactory.live(definitionProviderOverride: FakeVocabularyPreparationDefinitionProvider()),
            readerPriorStore: readerPriorStore,
            researchEvidenceStore: researchEvidenceStore
        )
        coordinator.resetForCurrentDocument()
        coordinator.startAnalysis()
        try await waitUntil { coordinator.phase == .inventory }
        coordinator.beginAssessment()
        try await waitUntil { coordinator.phase == .assessment }
        let firstKey = try XCTUnwrap(coordinator.currentCandidate?.canonicalKey)

        coordinator.chooseKnown()
        try await waitUntil {
            if case .available = coordinator.definitionState {
                return coordinator.isKnownAnswerPrepared
            }
            return false
        }
        XCTAssertEqual(coordinator.answeredCount, 0)

        coordinator.verifyKnown(correct: true)

        XCTAssertEqual(coordinator.answeredCount, 1)
        XCTAssertEqual(coordinator.phase, .assessment)
        XCTAssertNotEqual(coordinator.currentCandidate?.canonicalKey, firstKey)
        XCTAssertFalse(coordinator.isPreparingNextQuestion)
    }

    func testBlindPredictionAuditBypassesAssessmentAndStaysOutOfProfilesAndResearch() async throws {
        let source = try FakeVocabularyPreparationSource(text: fixtureText, kind: .pdf)
        let priorStore = FakeVocabularyReaderPriorStore()
        let researchStore = FakeVocabularyResearchEvidenceStore()
        let provider = FakeVocabularyPreparationDefinitionProvider()
        let sessionStore = VocabularyPreparationSessionStore(documentID: source.identity.documentID)
        defer { sessionStore.clear() }
        let coordinator = VocabularyPreparationCoordinator(
            documentSource: source,
            library: FakeVocabularyPreparationLibrary(),
            languageCatalog: VocabularyLanguageCatalogFactory.live(definitionProviderOverride: provider),
            readerPriorStore: priorStore,
            researchEvidenceStore: researchStore
        )
        coordinator.resetForCurrentDocument()
        coordinator.startAnalysis()
        try await waitUntil { coordinator.phase == .inventory }

        coordinator.beginPredictionAudit()
        try await waitUntil { coordinator.phase == .predictionAudit }
        XCTAssertEqual(coordinator.predictionAudit?.totalCount, coordinator.inventory?.candidates.count)
        let firstKey = try XCTUnwrap(coordinator.currentPredictionAuditItem?.canonicalKey)
        coordinator.recordPredictionAudit(.known)
        coordinator.returnToInventoryFromPredictionAudit()
        coordinator.beginPredictionAudit()
        XCTAssertEqual(coordinator.predictionAudit?.answeredCount, 1)
        XCTAssertNotEqual(coordinator.currentPredictionAuditItem?.canonicalKey, firstKey)

        while coordinator.phase == .predictionAudit {
            coordinator.recordPredictionAudit(.unknown)
        }
        XCTAssertEqual(coordinator.phase, .predictionAuditResults)
        XCTAssertNotNil(coordinator.predictionAuditResult)
        XCTAssertEqual(coordinator.answeredCount, 0)
        XCTAssertNil(priorStore.load(languageCode: "en"))
        XCTAssertEqual(researchStore.recordedSessionCount, 0)
        let definitionRequestCount = await provider.requestCount()
        XCTAssertEqual(definitionRequestCount, 0)
        XCTAssertTrue(sessionStore.load()?.predictionAudit?.isComplete == true)
    }

    func testTypedKnownAnswerRemainsPendingUntilSelfVerificationAndPersistsLocally() async throws {
        let source = try FakeVocabularyPreparationSource(text: fixtureText, kind: .pdf)
        let sessionStore = VocabularyPreparationSessionStore(documentID: source.identity.documentID)
        defer { sessionStore.clear() }
        let coordinator = VocabularyPreparationCoordinator(
            documentSource: source,
            library: FakeVocabularyPreparationLibrary(),
            languageCatalog: VocabularyLanguageCatalogFactory.live(definitionProviderOverride: FakeVocabularyPreparationDefinitionProvider()),
            readerPriorStore: readerPriorStore,
            researchEvidenceStore: researchEvidenceStore
        )
        coordinator.resetForCurrentDocument()
        coordinator.startAnalysis()
        try await waitUntil { coordinator.phase == .inventory }
        coordinator.beginAssessment()
        try await waitUntil { coordinator.phase == .assessment }
        coordinator.typedModeEnabled = true
        coordinator.typedMeaningDraft = "to create or improve over time"

        coordinator.chooseKnown()
        XCTAssertEqual(coordinator.answeredCount, 0)
        try await waitUntil {
            if case .available = coordinator.definitionState { return true }
            return false
        }
        XCTAssertEqual(coordinator.answeredCount, 0)

        coordinator.verifyKnown(correct: true)
        try await waitUntil { coordinator.answeredCount == 1 }
        let answer = try XCTUnwrap(sessionStore.load()?.answers.first)
        XCTAssertEqual(answer.evidence, .typedVerifiedKnown)
        XCTAssertEqual(answer.typedMeaning, "to create or improve over time")
    }

    func testUnknownEvidenceCountsBeforeFailedDefinitionAndSkipOnlyContinues() async throws {
        let source = try FakeVocabularyPreparationSource(text: fixtureText, kind: .epub)
        let provider = FakeVocabularyPreparationDefinitionProvider(failFirstRequest: true)
        let coordinator = VocabularyPreparationCoordinator(
            documentSource: source,
            library: FakeVocabularyPreparationLibrary(),
            languageCatalog: VocabularyLanguageCatalogFactory.live(definitionProviderOverride: provider),
            readerPriorStore: readerPriorStore,
            researchEvidenceStore: researchEvidenceStore
        )
        coordinator.resetForCurrentDocument()
        coordinator.startAnalysis()
        try await waitUntil { coordinator.phase == .inventory }
        coordinator.beginAssessment()
        try await waitUntil { coordinator.phase == .assessment }
        let firstKey = try XCTUnwrap(coordinator.currentCandidate?.canonicalKey)

        coordinator.chooseReportedUnknown()
        try await waitUntil {
            coordinator.answeredCount == 1 && coordinator.interactionState == .learningAfterAnswer
        }
        try await waitUntil {
            if case .unavailable = coordinator.definitionState { return true }
            return false
        }
        coordinator.skipDefinition()
        try await waitUntil {
            coordinator.phase == .assessment && coordinator.currentCandidate?.canonicalKey != firstKey
        }
        XCTAssertEqual(coordinator.answeredCount, 1)
    }

    func testUnknownAnswerRevealsImmediatelyAndHidesUpdateBehindLearning() async throws {
        let source = try FakeVocabularyPreparationSource(text: fixtureText, kind: .epub)
        let coordinator = VocabularyPreparationCoordinator(
            documentSource: source,
            library: FakeVocabularyPreparationLibrary(),
            languageCatalog: VocabularyLanguageCatalogFactory.live(definitionProviderOverride: FakeVocabularyPreparationDefinitionProvider()),
            readerPriorStore: readerPriorStore,
            researchEvidenceStore: researchEvidenceStore
        )
        coordinator.resetForCurrentDocument()
        coordinator.startAnalysis()
        try await waitUntil { coordinator.phase == .inventory }
        coordinator.beginAssessment()
        try await waitUntil { coordinator.phase == .assessment }
        let firstKey = try XCTUnwrap(coordinator.currentCandidate?.canonicalKey)

        coordinator.chooseUnsure()

        XCTAssertEqual(coordinator.phase, .assessment)
        XCTAssertEqual(coordinator.interactionState, .learningAfterAnswer)
        XCTAssertEqual(coordinator.answeredCount, 0)
        XCTAssertNotEqual(coordinator.definitionState, .hidden)

        coordinator.continueAfterLearning()
        XCTAssertTrue(coordinator.isPreparingNextQuestion)
        try await waitUntil {
            coordinator.phase == .assessment
                && coordinator.currentCandidate?.canonicalKey != firstKey
        }
        XCTAssertEqual(coordinator.answeredCount, 1)
        XCTAssertFalse(coordinator.isPreparingNextQuestion)
    }

    func testAcceptedLearningAnswerSurvivesImmediateCloseAndReopen() async throws {
        for kind in [ReaderDocumentKind.pdf, .epub] {
            let source = try FakeVocabularyPreparationSource(text: fixtureText, kind: kind)
            let store = VocabularyPreparationSessionStore(documentID: source.identity.documentID)
            defer { store.clear() }
            let coordinator = VocabularyPreparationCoordinator(
                documentSource: source,
                library: FakeVocabularyPreparationLibrary(),
                languageCatalog: VocabularyLanguageCatalogFactory.live(definitionProviderOverride: FakeVocabularyPreparationDefinitionProvider()),
                readerPriorStore: readerPriorStore,
                researchEvidenceStore: researchEvidenceStore
            )
            coordinator.resetForCurrentDocument()
            coordinator.startAnalysis()
            try await waitUntil { coordinator.phase == .inventory }
            coordinator.beginAssessment()
            try await waitUntil { coordinator.phase == .assessment }
            let key = try XCTUnwrap(coordinator.currentCandidate?.canonicalKey)
            let evidence: VocabularyKnowledgeEvidence = kind == .pdf ? .reportedUnknown : .unsure
            if kind == .pdf { coordinator.chooseReportedUnknown() } else { coordinator.chooseUnsure() }
            coordinator.cancel()
            let saved = store.load()?.answers ?? []
            XCTAssertEqual(saved.count, 1)
            XCTAssertEqual(saved.first?.canonicalKey, key)
            XCTAssertEqual(saved.first?.evidence, evidence)
            XCTAssertEqual(saved.first?.questionOrdinal, 1)
            XCTAssertNotNil(saved.first?.selectionType)
            XCTAssertNotNil(saved.first?.predictedKnownBeforeAnswer)

            coordinator.resetForCurrentDocument()
            coordinator.startAnalysis()
            try await waitUntil { coordinator.phase == .inventory }
            coordinator.beginAssessment()
            try await waitUntil { coordinator.phase == .assessment }
            XCTAssertEqual(coordinator.answeredCount, 1)
            XCTAssertNotEqual(coordinator.currentCandidate?.canonicalKey, key)
            XCTAssertEqual(store.load()?.answers, saved)
            coordinator.resetAssessment()
            XCTAssertEqual(store.load()?.answers, [])
            coordinator.cancel()
        }
    }

    func testKnownVerificationPersistsOnlyAcceptedEvidenceAcrossReopen() async throws {
        for kind in [ReaderDocumentKind.pdf, .epub] {
            let source = try FakeVocabularyPreparationSource(text: fixtureText, kind: kind)
            let store = VocabularyPreparationSessionStore(documentID: source.identity.documentID)
            defer { store.clear() }
            let coordinator = VocabularyPreparationCoordinator(
                documentSource: source,
                library: FakeVocabularyPreparationLibrary(),
                languageCatalog: VocabularyLanguageCatalogFactory.live(definitionProviderOverride: FakeVocabularyPreparationDefinitionProvider()),
                readerPriorStore: readerPriorStore,
                researchEvidenceStore: researchEvidenceStore
            )
            func reopenAssessment() async throws {
                coordinator.resetForCurrentDocument()
                coordinator.startAnalysis()
                try await waitUntil { coordinator.phase == .inventory }
                coordinator.beginAssessment()
                try await waitUntil { coordinator.phase == .assessment }
            }
            try await reopenAssessment()
            let key = try XCTUnwrap(coordinator.currentCandidate?.canonicalKey)
            coordinator.chooseKnown()
            coordinator.cancel()
            XCTAssertEqual(store.load()?.answers, [])

            try await reopenAssessment()
            XCTAssertEqual(coordinator.currentCandidate?.canonicalKey, key)
            coordinator.typedModeEnabled = true
            coordinator.typedMeaningDraft = "first meaning"
            coordinator.chooseKnown()
            try await waitUntil {
                if case .available = coordinator.definitionState { return true }
                return false
            }
            XCTAssertEqual(store.load()?.answers, [])
            coordinator.typedMeaningDraft = "revised meaning"
            let correct = kind == .pdf
            coordinator.verifyKnown(correct: correct)
            coordinator.cancel()

            let saved = try XCTUnwrap(store.load()?.answers)
            XCTAssertEqual(saved.count, 1)
            XCTAssertEqual(saved.first?.canonicalKey, key)
            XCTAssertEqual(saved.first?.evidence, correct ? .typedVerifiedKnown : .verifiedUnknownOrPartial)
            XCTAssertEqual(saved.first?.typedMeaning, "revised meaning")
            XCTAssertEqual(saved.first?.questionOrdinal, 1)
            XCTAssertNotNil(saved.first?.selectionType)
            XCTAssertNotNil(saved.first?.predictedKnownBeforeAnswer)

            try await reopenAssessment()
            XCTAssertEqual(coordinator.answeredCount, 1)
            XCTAssertNotEqual(coordinator.currentCandidate?.canonicalKey, key)
            XCTAssertEqual(store.load()?.answers, saved)
            coordinator.cancel()
        }
    }

    func testAlreadySavedLemmaIsProtectedAndSuccessfulImportOpensReview() async throws {
        let source = try FakeVocabularyPreparationSource(
            text: fixtureText,
            kind: .epub
        )
        let library = FakeVocabularyPreparationLibrary(existingKeys: ["reader"])
        let coordinator = VocabularyPreparationCoordinator(
            documentSource: source,
            library: library,
            languageCatalog: VocabularyLanguageCatalogFactory.live(definitionProviderOverride: FakeVocabularyPreparationDefinitionProvider()),
            readerPriorStore: readerPriorStore,
            researchEvidenceStore: researchEvidenceStore
        )
        coordinator.resetForCurrentDocument()
        coordinator.startAnalysis()
        try await waitUntil { coordinator.phase == .inventory }
        let savedReadKey = try XCTUnwrap(
            coordinator.inventory?.candidates.first { $0.lemmaKey == "reader" }?.canonicalKey
        )
        XCTAssertTrue(coordinator.alreadySavedKeys.contains(savedReadKey))

        try await answerEveryAvailableQuestionUnknown(in: coordinator)
        let importable = try XCTUnwrap(
            coordinator.results?.items.first { !coordinator.alreadySavedKeys.contains($0.id) }
        )
        for item in coordinator.results?.items ?? [] {
            coordinator.updateSelection(item.id, selected: false)
        }
        coordinator.updateSelection(importable.id, selected: true)
        coordinator.updateSelection(savedReadKey, selected: true)
        XCTAssertFalse(coordinator.selectedKeys.contains(savedReadKey))

        coordinator.createAndReview()
        try await waitUntil { library.finishedBatchCount == 1 }
        XCTAssertEqual(library.persistedBatchCount, 1)
        XCTAssertEqual(library.lastPersistedDocumentID, source.identity.documentID)
        XCTAssertEqual(library.lastBatch?.count, 1)
    }

    func testImportFailureDoesNotOpenReview() async throws {
        let source = try FakeVocabularyPreparationSource(
            text: fixtureText,
            kind: .pdf
        )
        let library = FakeVocabularyPreparationLibrary(shouldPersist: false)
        let coordinator = VocabularyPreparationCoordinator(
            documentSource: source,
            library: library,
            languageCatalog: VocabularyLanguageCatalogFactory.live(definitionProviderOverride: FakeVocabularyPreparationDefinitionProvider()),
            readerPriorStore: readerPriorStore,
            researchEvidenceStore: researchEvidenceStore
        )
        coordinator.resetForCurrentDocument()
        coordinator.startAnalysis()
        try await waitUntil { coordinator.phase == .inventory }
        try await answerEveryAvailableQuestionUnknown(in: coordinator)
        let key = try XCTUnwrap(coordinator.results?.items.first?.id)
        coordinator.updateSelection(key, selected: true)

        coordinator.createAndReview()
        try await waitUntil {
            if case .error = coordinator.phase { return true }
            return false
        }
        XCTAssertEqual(library.persistedBatchCount, 1)
        XCTAssertEqual(library.finishedBatchCount, 0)
    }

    func testPerformanceCaptureWaitsForFinalAcknowledgement() async throws {
        let source = try FakeVocabularyPreparationSource(text: fixtureText, kind: .epub)
        let library = FakeVocabularyPreparationLibrary(suspendCaptureAcknowledgement: true)
        let coordinator = VocabularyPreparationCoordinator(
            documentSource: source,
            library: library,
            languageCatalog: VocabularyLanguageCatalogFactory.live(definitionProviderOverride: FakeVocabularyPreparationDefinitionProvider()),
            readerPriorStore: readerPriorStore,
            researchEvidenceStore: researchEvidenceStore
        )
        coordinator.resetForCurrentDocument()
        coordinator.startAnalysis()
        try await waitUntil { coordinator.phase == .inventory }
        try await answerEveryAvailableQuestionUnknown(in: coordinator)
        let key = try XCTUnwrap(coordinator.results?.items.first?.id)
        coordinator.updateSelection(key, selected: true)
        let requestID = coordinator.performanceCaptureRequestID

        let completionTask = Task { @MainActor in
            await coordinator.createAndReviewForPerformanceCapture(expectedRequestID: requestID)
        }
        try await waitUntil { library.captureFinishCallCount == 1 }
        XCTAssertTrue(library.hasPendingCaptureAcknowledgement)
        XCTAssertEqual(library.finishedBatchCount, 1)

        library.resumeCaptureAcknowledgement(true)
        let completion = await completionTask.value
        XCTAssertEqual(completion.requestID, requestID)
        XCTAssertEqual(completion.outcome, .success)
    }

    func testPerformanceCaptureReportsFailedPersistence() async throws {
        let source = try FakeVocabularyPreparationSource(text: fixtureText, kind: .pdf)
        let library = FakeVocabularyPreparationLibrary(shouldPersist: false)
        let coordinator = VocabularyPreparationCoordinator(
            documentSource: source,
            library: library,
            languageCatalog: VocabularyLanguageCatalogFactory.live(definitionProviderOverride: FakeVocabularyPreparationDefinitionProvider()),
            readerPriorStore: readerPriorStore,
            researchEvidenceStore: researchEvidenceStore
        )
        coordinator.resetForCurrentDocument()
        coordinator.startAnalysis()
        try await waitUntil { coordinator.phase == .inventory }
        try await answerEveryAvailableQuestionUnknown(in: coordinator)
        let key = try XCTUnwrap(coordinator.results?.items.first?.id)
        coordinator.updateSelection(key, selected: true)
        let requestID = coordinator.performanceCaptureRequestID

        let completion = await coordinator.createAndReviewForPerformanceCapture(expectedRequestID: requestID)

        XCTAssertEqual(completion.requestID, requestID)
        XCTAssertEqual(completion.outcome, .failure)
        XCTAssertEqual(library.persistedBatchCount, 1)
        XCTAssertEqual(library.finishedBatchCount, 0)
    }

    func testPerformanceCaptureReportsFailedFinalAcknowledgement() async throws {
        let source = try FakeVocabularyPreparationSource(text: fixtureText, kind: .epub)
        let library = FakeVocabularyPreparationLibrary(captureAcknowledgementResult: false)
        let coordinator = VocabularyPreparationCoordinator(
            documentSource: source,
            library: library,
            languageCatalog: VocabularyLanguageCatalogFactory.live(definitionProviderOverride: FakeVocabularyPreparationDefinitionProvider()),
            readerPriorStore: readerPriorStore,
            researchEvidenceStore: researchEvidenceStore
        )
        coordinator.resetForCurrentDocument()
        coordinator.startAnalysis()
        try await waitUntil { coordinator.phase == .inventory }
        try await answerEveryAvailableQuestionUnknown(in: coordinator)
        let key = try XCTUnwrap(coordinator.results?.items.first?.id)
        coordinator.updateSelection(key, selected: true)
        let requestID = coordinator.performanceCaptureRequestID

        let completion = await coordinator.createAndReviewForPerformanceCapture(expectedRequestID: requestID)

        XCTAssertEqual(completion.requestID, requestID)
        XCTAssertEqual(completion.outcome, .failure)
        XCTAssertEqual(library.persistedBatchCount, 1)
        XCTAssertEqual(library.finishedBatchCount, 1)
        XCTAssertEqual(library.captureFinishCallCount, 1)
    }

    func testPerformanceCaptureRejectsDocumentSwitchAfterPersistenceStarts() async throws {
        let source = try FakeVocabularyPreparationSource(text: fixtureText, kind: .pdf)
        let library = FakeVocabularyPreparationLibrary(suspendPersistence: true)
        let coordinator = VocabularyPreparationCoordinator(
            documentSource: source,
            library: library,
            languageCatalog: VocabularyLanguageCatalogFactory.live(definitionProviderOverride: FakeVocabularyPreparationDefinitionProvider()),
            readerPriorStore: readerPriorStore,
            researchEvidenceStore: researchEvidenceStore
        )
        coordinator.resetForCurrentDocument()
        coordinator.startAnalysis()
        try await waitUntil { coordinator.phase == .inventory }
        try await answerEveryAvailableQuestionUnknown(in: coordinator)
        let key = try XCTUnwrap(coordinator.results?.items.first?.id)
        coordinator.updateSelection(key, selected: true)
        let requestID = coordinator.performanceCaptureRequestID
        let completionTask = Task { @MainActor in
            await coordinator.createAndReviewForPerformanceCapture(expectedRequestID: requestID)
        }
        try await waitUntil { library.persistedBatchCount == 1 }

        source.advanceGeneration()
        library.resumePersistence(true)
        let completion = await completionTask.value

        XCTAssertEqual(completion.requestID, requestID)
        XCTAssertEqual(completion.outcome, .cancelledOrStale)
        XCTAssertEqual(library.finishedBatchCount, 0)
    }

    func testPerformanceCaptureCancellationResolvesWhilePersistenceIsSuspended() async throws {
        let source = try FakeVocabularyPreparationSource(text: fixtureText, kind: .pdf)
        let library = FakeVocabularyPreparationLibrary(suspendPersistence: true)
        let coordinator = VocabularyPreparationCoordinator(
            documentSource: source,
            library: library,
            languageCatalog: VocabularyLanguageCatalogFactory.live(definitionProviderOverride: FakeVocabularyPreparationDefinitionProvider()),
            readerPriorStore: readerPriorStore,
            researchEvidenceStore: researchEvidenceStore
        )
        coordinator.resetForCurrentDocument()
        coordinator.startAnalysis()
        try await waitUntil { coordinator.phase == .inventory }
        try await answerEveryAvailableQuestionUnknown(in: coordinator)
        let key = try XCTUnwrap(coordinator.results?.items.first?.id)
        coordinator.updateSelection(key, selected: true)
        let requestID = coordinator.performanceCaptureRequestID
        let completionTask = Task { @MainActor in
            await coordinator.createAndReviewForPerformanceCapture(expectedRequestID: requestID)
        }
        try await waitUntil { library.persistedBatchCount == 1 }

        coordinator.cancel()
        let completion = await completionTask.value
        XCTAssertEqual(completion.requestID, requestID)
        XCTAssertEqual(completion.outcome, .cancelledOrStale)

        library.resumePersistence(true)
        try await Task.sleep(nanoseconds: 20_000_000)
        XCTAssertEqual(library.finishedBatchCount, 0)
    }

    func testPerformanceCaptureRejectsOldRequestIdentity() async throws {
        let source = try FakeVocabularyPreparationSource(text: fixtureText, kind: .epub)
        let coordinator = VocabularyPreparationCoordinator(
            documentSource: source,
            library: FakeVocabularyPreparationLibrary(),
            languageCatalog: VocabularyLanguageCatalogFactory.live(definitionProviderOverride: FakeVocabularyPreparationDefinitionProvider()),
            readerPriorStore: readerPriorStore,
            researchEvidenceStore: researchEvidenceStore
        )
        coordinator.resetForCurrentDocument()
        coordinator.startAnalysis()
        try await waitUntil { coordinator.phase == .inventory }
        try await answerEveryAvailableQuestionUnknown(in: coordinator)
        let oldRequestID = coordinator.performanceCaptureRequestID

        coordinator.startAnalysis()
        let completion = await coordinator.createAndReviewForPerformanceCapture(expectedRequestID: oldRequestID)

        XCTAssertEqual(completion.requestID, oldRequestID)
        XCTAssertEqual(completion.outcome, .incomplete)
    }

    func testResultPublicationRecordsOneMainThreadRegion() async throws {
        var now = 0.0
        var samples: [Double] = []
        let timing = ReaderMainThreadWorkTiming(
            isEnabled: { true },
            clock: {
                let value = now
                now += 0.001
                return value
            },
            sink: { samples.append($0) }
        )
        let source = try FakeVocabularyPreparationSource(text: fixtureText, kind: .pdf)
        let coordinator = VocabularyPreparationCoordinator(
            documentSource: source,
            library: FakeVocabularyPreparationLibrary(),
            languageCatalog: VocabularyLanguageCatalogFactory.live(definitionProviderOverride: FakeVocabularyPreparationDefinitionProvider()),
            readerPriorStore: readerPriorStore,
            researchEvidenceStore: researchEvidenceStore,
            mainThreadWorkTiming: timing
        )

        coordinator.resetForCurrentDocument()
        coordinator.startAnalysis()
        try await waitUntil { coordinator.phase == .inventory }
        try await answerEveryAvailableQuestionUnknown(in: coordinator)
        try await waitUntil { samples.count == 1 }

        XCTAssertEqual(samples.count, 1)
        XCTAssertEqual(samples[0], 1, accuracy: 0.000_001)
    }

    func testImportMainThreadTimingExcludesSuspendedPersistence() async throws {
        var now = 0.0
        var samples: [Double] = []
        let timing = ReaderMainThreadWorkTiming(
            isEnabled: { true },
            clock: { now },
            sink: { samples.append($0) }
        )
        let library = FakeVocabularyPreparationLibrary(
            onExistingKeys: { now += 0.004 },
            onPersist: { now += 5.0 },
            onFinish: { now += 0.006 }
        )
        let source = try FakeVocabularyPreparationSource(text: fixtureText, kind: .pdf)
        let coordinator = VocabularyPreparationCoordinator(
            documentSource: source,
            library: library,
            languageCatalog: VocabularyLanguageCatalogFactory.live(definitionProviderOverride: FakeVocabularyPreparationDefinitionProvider()),
            readerPriorStore: readerPriorStore,
            researchEvidenceStore: researchEvidenceStore,
            mainThreadWorkTiming: timing
        )

        coordinator.resetForCurrentDocument()
        coordinator.startAnalysis()
        try await waitUntil { coordinator.phase == .inventory }
        try await answerEveryAvailableQuestionUnknown(in: coordinator)
        samples.removeAll()
        now = 0
        let key = try XCTUnwrap(coordinator.results?.items.first?.id)
        for item in coordinator.results?.items ?? [] {
            coordinator.updateSelection(item.id, selected: false)
        }
        coordinator.updateSelection(key, selected: true)

        coordinator.createAndReview()
        try await waitUntil { library.finishedBatchCount == 1 }

        XCTAssertEqual(samples.count, 2)
        XCTAssertEqual(samples[0], 4, accuracy: 0.000_001)
        XCTAssertEqual(samples[1], 6, accuracy: 0.000_001)
    }

    func testFailedImportStillClosesResumedMainThreadRegion() async throws {
        var now = 0.0
        var samples: [Double] = []
        let timing = ReaderMainThreadWorkTiming(
            isEnabled: { true },
            clock: { now },
            sink: { samples.append($0) }
        )
        let library = FakeVocabularyPreparationLibrary(
            shouldPersist: false,
            onExistingKeys: { now += 0.003 },
            onPersist: { now += 5.0 }
        )
        let source = try FakeVocabularyPreparationSource(text: fixtureText, kind: .pdf)
        let coordinator = VocabularyPreparationCoordinator(
            documentSource: source,
            library: library,
            languageCatalog: VocabularyLanguageCatalogFactory.live(definitionProviderOverride: FakeVocabularyPreparationDefinitionProvider()),
            readerPriorStore: readerPriorStore,
            researchEvidenceStore: researchEvidenceStore,
            mainThreadWorkTiming: timing
        )

        coordinator.resetForCurrentDocument()
        coordinator.startAnalysis()
        try await waitUntil { coordinator.phase == .inventory }
        try await answerEveryAvailableQuestionUnknown(in: coordinator)
        samples.removeAll()
        now = 0
        let key = try XCTUnwrap(coordinator.results?.items.first?.id)
        coordinator.updateSelection(key, selected: true)

        coordinator.createAndReview()
        try await waitUntil {
            if case .error = coordinator.phase { return true }
            return false
        }

        XCTAssertEqual(samples.count, 2)
        XCTAssertEqual(samples[0], 3, accuracy: 0.000_001)
        XCTAssertEqual(samples[1], 0, accuracy: 0.000_001)
        XCTAssertEqual(library.finishedBatchCount, 0)
    }

    func testCancelledImportClosesStaleResumedMainThreadRegion() async throws {
        var now = 0.0
        var samples: [Double] = []
        let timing = ReaderMainThreadWorkTiming(
            isEnabled: { true },
            clock: { now },
            sink: { samples.append($0) }
        )
        let library = FakeVocabularyPreparationLibrary(
            suspendPersistence: true,
            onExistingKeys: { now += 0.002 }
        )
        let source = try FakeVocabularyPreparationSource(text: fixtureText, kind: .pdf)
        let coordinator = VocabularyPreparationCoordinator(
            documentSource: source,
            library: library,
            languageCatalog: VocabularyLanguageCatalogFactory.live(definitionProviderOverride: FakeVocabularyPreparationDefinitionProvider()),
            readerPriorStore: readerPriorStore,
            researchEvidenceStore: researchEvidenceStore,
            mainThreadWorkTiming: timing
        )

        coordinator.resetForCurrentDocument()
        coordinator.startAnalysis()
        try await waitUntil { coordinator.phase == .inventory }
        try await answerEveryAvailableQuestionUnknown(in: coordinator)
        samples.removeAll()
        now = 0
        let key = try XCTUnwrap(coordinator.results?.items.first?.id)
        coordinator.updateSelection(key, selected: true)

        coordinator.createAndReview()
        try await waitUntil { library.persistedBatchCount == 1 }
        coordinator.cancel()
        library.resumePersistence(true)
        try await waitUntil { samples.count == 2 }

        XCTAssertEqual(samples[0], 2, accuracy: 0.000_001)
        XCTAssertEqual(samples[1], 0, accuracy: 0.000_001)
        XCTAssertEqual(library.finishedBatchCount, 0)
    }

    func testOnlyCompletedAssessmentUpdatesLocalReaderProfile() async throws {
        let source = try FakeVocabularyPreparationSource(text: fixtureText, kind: .pdf)
        let store = FakeVocabularyReaderPriorStore()
        let researchStore = FakeVocabularyResearchEvidenceStore(shouldRecord: false)
        let coordinator = VocabularyPreparationCoordinator(
            documentSource: source,
            library: FakeVocabularyPreparationLibrary(),
            languageCatalog: VocabularyLanguageCatalogFactory.live(definitionProviderOverride: FakeVocabularyPreparationDefinitionProvider()),
            readerPriorStore: store,
            researchEvidenceStore: researchStore
        )
        coordinator.resetForCurrentDocument()
        coordinator.startAnalysis()
        try await waitUntil { coordinator.phase == .inventory }
        coordinator.beginAssessment()
        try await waitUntil { coordinator.phase == .assessment }
        XCTAssertNil(store.load(languageCode: "en"))

        try await answerEveryAvailableQuestionUnknown(in: coordinator)
        try await waitUntil { store.load(languageCode: "en")?.completedSessionCount == 1 }
        XCTAssertEqual(store.load(languageCode: "en")?.verifiedEvidenceCount, 0)
        XCTAssertEqual(researchStore.recordedSessionCount, 0)
    }

    func testFailedPriorContributionRetriesFromRestoredCompletedAssessment() async throws {
        let source = try FakeVocabularyPreparationSource(text: fixtureText, kind: .pdf)
        let sessionStore = VocabularyPreparationSessionStore(documentID: source.identity.documentID)
        defer { sessionStore.clear() }
        let store = FakeVocabularyReaderPriorStore(failuresRemaining: 1)
        let coordinator = VocabularyPreparationCoordinator(
            documentSource: source,
            library: FakeVocabularyPreparationLibrary(),
            languageCatalog: VocabularyLanguageCatalogFactory.live(definitionProviderOverride: FakeVocabularyPreparationDefinitionProvider()),
            readerPriorStore: store,
            researchEvidenceStore: FakeVocabularyResearchEvidenceStore()
        )
        coordinator.resetForCurrentDocument()
        coordinator.startAnalysis()
        try await waitUntil { coordinator.phase == .inventory }
        try await answerEveryAvailableQuestionUnknown(in: coordinator)
        try await waitUntil { store.recordAttemptCount == 1 }
        XCTAssertNil(store.load(languageCode: "en"))
        XCTAssertNotEqual(sessionStore.load()?.readerPriorContributionRecorded, true)

        coordinator.beginAssessment()
        try await waitUntil { store.recordAttemptCount == 2 }
        try await waitUntil { sessionStore.load()?.readerPriorContributionRecorded == true }
        XCTAssertEqual(store.load(languageCode: "en")?.completedSessionCount, 1)
    }

    func testStaleContributionCompletionRetriesIdempotentlyForCurrentRequest() async throws {
        let source = try FakeVocabularyPreparationSource(text: fixtureText, kind: .pdf)
        let sessionStore = VocabularyPreparationSessionStore(documentID: source.identity.documentID)
        defer { sessionStore.clear() }
        let store = FakeVocabularyReaderPriorStore(delaySeconds: 0.15)
        let coordinator = VocabularyPreparationCoordinator(
            documentSource: source,
            library: FakeVocabularyPreparationLibrary(),
            languageCatalog: VocabularyLanguageCatalogFactory.live(definitionProviderOverride: FakeVocabularyPreparationDefinitionProvider()),
            readerPriorStore: store,
            researchEvidenceStore: FakeVocabularyResearchEvidenceStore()
        )
        coordinator.resetForCurrentDocument()
        coordinator.startAnalysis()
        try await waitUntil { coordinator.phase == .inventory }
        try await answerEveryAvailableQuestionUnknown(in: coordinator)
        coordinator.cancel()
        try await waitUntil { store.load(languageCode: "en")?.completedSessionCount == 1 }
        XCTAssertNotEqual(sessionStore.load()?.readerPriorContributionRecorded, true)

        coordinator.beginAssessment()
        try await waitUntil { store.recordAttemptCount == 2 }
        try await waitUntil { sessionStore.load()?.readerPriorContributionRecorded == true }
        XCTAssertEqual(store.load(languageCode: "en")?.completedSessionCount, 1)
    }

    private func answerEveryAvailableQuestionUnknown(
        in coordinator: VocabularyPreparationCoordinator
    ) async throws {
        coordinator.beginAssessment()
        while coordinator.phase != .results {
            try await waitUntil { coordinator.phase == .assessment || coordinator.phase == .results }
            if coordinator.phase == .results { break }
            coordinator.revealCurrentQuestion()
            try await waitUntil {
                if case .available = coordinator.definitionState { return true }
                return false
            }
            coordinator.score(.unknown)
        }
    }

    private func waitUntil(
        timeoutNanoseconds: UInt64 = 3_000_000_000,
        _ condition: @escaping @MainActor () async -> Bool
    ) async throws {
        let start = ContinuousClock.now
        while !(await condition()) {
            if ContinuousClock.now - start > .nanoseconds(Int64(timeoutNanoseconds)) {
                XCTFail("Timed out waiting for coordinator state")
                throw CocoaError(.coderReadCorrupt)
            }
            try await Task.sleep(nanoseconds: 10_000_000)
        }
    }
}

@MainActor
private final class FakeVocabularyPreparationSource: VocabularyPreparationDocumentSource {
    private(set) var identity: VocabularyPreparationDocumentIdentity
    private let snapshotTemplate: VocabularyPreparationSourceSnapshot
    private let snapshotDelayNanoseconds: UInt64

    init(
        text: String,
        kind: ReaderDocumentKind,
        snapshotDelayNanoseconds: UInt64 = 0
    ) throws {
        let identity = VocabularyPreparationDocumentIdentity(
            documentID: UUID().uuidString,
            loadGeneration: 1,
            webPlainTextGeneration: kind == .pdf ? nil : 1,
            languageRevision: 1
        )
        self.identity = identity
        self.snapshotDelayNanoseconds = snapshotDelayNanoseconds
        let runtime = try XCTUnwrap(
            VocabularyLanguageCatalogFactory.live().resolve(language: .english)
        )
        snapshotTemplate = VocabularyPreparationSourceSnapshot(
            identity: identity,
            kind: kind,
            languageResolution: .resolved(VocabularyResolvedLanguage(
                id: .english,
                provenance: .automaticDetection
            )),
            runtime: runtime,
            texts: [text],
            index: try XCTUnwrap(VocabularyDocumentLemmaIndex(
                texts: [text],
                language: .english,
                maximumWorkerCount: 1,
                semanticIdentity: runtime.linguisticCacheIdentity,
                analyzerFactory: runtime.linguisticAnalyzerFactory
            ))
        )
    }

    var vocabularyPreparationIdentity: VocabularyPreparationDocumentIdentity? { identity }
    var lemmaSummaryCount: Int { snapshotTemplate.index.lemmaSummaries().count }
    var lemmaNameFlags: [String: Bool] {
        Dictionary(uniqueKeysWithValues: snapshotTemplate.index.lemmaSummaries().map {
            ($0.canonicalKey, $0.isConfidentName)
        })
    }

    func vocabularyPreparationSnapshot(
        selection: VocabularyLanguageSelection
    ) async throws -> VocabularyPreparationSourceSnapshot {
        if snapshotDelayNanoseconds > 0 {
            try await Task.sleep(nanoseconds: snapshotDelayNanoseconds)
        }
        return snapshotTemplate
    }

    func acceptsVocabularyPreparationIdentity(_ identity: VocabularyPreparationDocumentIdentity) -> Bool {
        self.identity == identity
    }

    func advanceGeneration() {
        identity = VocabularyPreparationDocumentIdentity(
            documentID: identity.documentID,
            loadGeneration: identity.loadGeneration + 1,
            webPlainTextGeneration: identity.webPlainTextGeneration.map { $0 + 1 },
            languageRevision: identity.languageRevision
        )
    }

    func advanceLanguageRevision() {
        identity = VocabularyPreparationDocumentIdentity(
            documentID: identity.documentID,
            loadGeneration: identity.loadGeneration,
            webPlainTextGeneration: identity.webPlainTextGeneration,
            languageRevision: identity.languageRevision + 1
        )
    }
}

private actor ControlledVocabularyPreparationDefinitionProvider: VocabularyDefinitionProviding {
    nonisolated let descriptor = VocabularyProviderDescriptor(
        id: "dictionary.controlled-test-fixture",
        version: "1",
        supportedLanguageRanges: [VocabularyLanguageRange(language: .english, includesDescendants: true)]
    )
    private var calls = 0
    private var completions = 0
    private var continuation: CheckedContinuation<Void, Never>?

    func definition(for request: VocabularyDefinitionRequest) async throws -> VocabularyDefinition? {
        calls += 1
        await withCheckedContinuation { continuation = $0 }
        completions += 1
        return VocabularyDefinition(
            markdown: "Definition of \(request.lemma)",
            resolvedLemma: request.lemma,
            tags: nil,
            frequency: nil,
            provenance: descriptor
        )
    }

    func requestCount() -> Int { calls }
    func completedCount() -> Int { completions }

    func release() {
        continuation?.resume()
        continuation = nil
    }
}

private actor FakeVocabularyPreparationDefinitionProvider: VocabularyDefinitionProviding {
    nonisolated let descriptor = VocabularyProviderDescriptor(
        id: "dictionary.test-fixture",
        version: "1",
        supportedLanguageRanges: [VocabularyLanguageRange(language: .english, includesDescendants: true)]
    )
    private var calls = 0
    private let failFirstRequest: Bool

    init(failFirstRequest: Bool = false) {
        self.failFirstRequest = failFirstRequest
    }

    func definition(for request: VocabularyDefinitionRequest) async throws -> VocabularyDefinition? {
        calls += 1
        if failFirstRequest && calls == 1 {
            throw CocoaError(.fileReadUnknown)
        }
        return VocabularyDefinition(
            markdown: "Definition of \(request.lemma)",
            resolvedLemma: request.lemma,
            tags: nil,
            frequency: nil,
            provenance: descriptor
        )
    }

    func requestCount() -> Int { calls }
}

private final class FakeVocabularyReaderPriorStore: VocabularyReaderPriorStoring, @unchecked Sendable {
    private let lock = NSLock()
    private var values: [String: VocabularyReaderPrior] = [:]
    private var contributions = Set<String>()
    private var failuresRemaining: Int
    private let delaySeconds: TimeInterval
    private var _recordAttemptCount = 0

    var recordAttemptCount: Int { lock.withLock { _recordAttemptCount } }

    init(failuresRemaining: Int = 0, delaySeconds: TimeInterval = 0) {
        self.failuresRemaining = failuresRemaining
        self.delaySeconds = delaySeconds
    }

    func load(languageCode: String) -> VocabularyReaderPrior? {
        lock.withLock { values[languageCode] }
    }

    func summaries() -> [VocabularyReaderPriorSummary] {
        lock.withLock {
            values.values.map {
                VocabularyReaderPriorSummary(
                    languageCode: $0.languageCode,
                    completedSessionCount: $0.completedSessionCount,
                    verifiedEvidenceCount: $0.verifiedEvidenceCount,
                    lastUpdatedAt: $0.lastUpdatedAt
                )
            }.sorted { $0.languageCode < $1.languageCode }
        }
    }

    func recordCompletedSession(
        contributionID: String,
        languageCode: String,
        thetaPosterior: [Double],
        verifiedEvidenceCount: Int,
        completedAt: Date,
        algorithmVersion: Int
    ) -> Bool {
        if delaySeconds > 0 { Thread.sleep(forTimeInterval: delaySeconds) }
        let shouldFail = lock.withLock { () -> Bool in
            _recordAttemptCount += 1
            guard failuresRemaining > 0 else { return false }
            failuresRemaining -= 1
            return true
        }
        if shouldFail { return false }
        lock.withLock {
            guard contributions.insert(contributionID).inserted else { return }
            let existing = values[languageCode]
            values[languageCode] = VocabularyReaderPrior(
                languageCode: languageCode,
                thetaPosterior: thetaPosterior,
                completedSessionCount: (existing?.completedSessionCount ?? 0) + 1,
                verifiedEvidenceCount: (existing?.verifiedEvidenceCount ?? 0) + verifiedEvidenceCount,
                lastUpdatedAt: completedAt,
                algorithmVersion: algorithmVersion
            )
        }
        return true
    }

    func reset(languageCode: String) -> Bool {
        lock.withLock {
            values[languageCode] = nil
            contributions = []
        }
        return true
    }
}

private final class FakeVocabularyResearchEvidenceStore: VocabularyResearchEvidenceStoring, @unchecked Sendable {
    private let lock = NSLock()
    private let shouldRecord: Bool
    private var contributionIDs = Set<String>()

    init(shouldRecord: Bool = true) {
        self.shouldRecord = shouldRecord
    }

    var recordedSessionCount: Int {
        lock.withLock { contributionIDs.count }
    }

    func recordCompletedSession(
        contributionID: String,
        inventory: DocumentVocabularyInventory,
        answers: [VocabularyAssessmentAnswer],
        protocolVersion: Int
    ) -> Bool {
        guard shouldRecord else { return false }
        lock.withLock {
            _ = contributionIDs.insert(contributionID)
        }
        return true
    }

    func export(profile: VocabularyResearchProfile) -> VocabularyResearchExport {
        VocabularyResearchExport(participant: profile, records: [])
    }

    func recordCount() -> Int { 0 }
}

@MainActor
private final class FakeVocabularyPreparationLibrary: VocabularyPreparationLibraryAccess {
    let existingKeys: Set<String>
    let shouldPersist: Bool
    let suspendPersistence: Bool
    let suspendCaptureAcknowledgement: Bool
    let captureAcknowledgementResult: Bool
    let onExistingKeys: (() -> Void)?
    let onPersist: (() -> Void)?
    let onFinish: (() -> Void)?
    private(set) var persistedBatchCount = 0
    private(set) var finishedBatchCount = 0
    private(set) var lastBatch: VocabularyPreparationImportBatch?
    private(set) var lastPersistedDocumentID: String?
    private(set) var captureFinishCallCount = 0
    private var persistenceContinuation: CheckedContinuation<Bool, Never>?
    private var captureAcknowledgement: (@MainActor @Sendable (Bool) -> Void)?

    init(
        existingKeys: Set<String> = [],
        shouldPersist: Bool = true,
        suspendPersistence: Bool = false,
        suspendCaptureAcknowledgement: Bool = false,
        captureAcknowledgementResult: Bool = true,
        onExistingKeys: (() -> Void)? = nil,
        onPersist: (() -> Void)? = nil,
        onFinish: (() -> Void)? = nil
    ) {
        self.existingKeys = existingKeys
        self.shouldPersist = shouldPersist
        self.suspendPersistence = suspendPersistence
        self.suspendCaptureAcknowledgement = suspendCaptureAcknowledgement
        self.captureAcknowledgementResult = captureAcknowledgementResult
        self.onExistingKeys = onExistingKeys
        self.onPersist = onPersist
        self.onFinish = onFinish
    }

    func vocabularyPreparationExistingKeys(language: VocabularyLanguageID, kind: ReaderDocumentKind) -> Set<String> {
        onExistingKeys?()
        return existingKeys
    }

    func persistVocabularyPreparationBatch(
        _ batch: VocabularyPreparationImportBatch,
        documentID: String
    ) async -> Bool {
        persistedBatchCount += 1
        lastBatch = batch
        lastPersistedDocumentID = documentID
        onPersist?()
        if suspendPersistence {
            return await withCheckedContinuation { continuation in
                persistenceContinuation = continuation
            }
        }
        return shouldPersist
    }

    func finishVocabularyPreparationImport(_ batch: VocabularyPreparationImportBatch) {
        onFinish?()
        finishedBatchCount += 1
        lastBatch = batch
    }

    func finishVocabularyPreparationImportForPerformanceCapture(
        _ batch: VocabularyPreparationImportBatch,
        completion: @escaping @MainActor @Sendable (Bool) -> Void
    ) {
        captureFinishCallCount += 1
        finishVocabularyPreparationImport(batch)
        if suspendCaptureAcknowledgement {
            captureAcknowledgement = completion
        } else {
            completion(captureAcknowledgementResult)
        }
    }

    var hasPendingCaptureAcknowledgement: Bool {
        captureAcknowledgement != nil
    }

    func resumePersistence(_ result: Bool? = nil) {
        let continuation = persistenceContinuation
        persistenceContinuation = nil
        continuation?.resume(returning: result ?? shouldPersist)
    }

    func resumeCaptureAcknowledgement(_ result: Bool? = nil) {
        let completion = captureAcknowledgement
        captureAcknowledgement = nil
        completion?(result ?? captureAcknowledgementResult)
    }
}
