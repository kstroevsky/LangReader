import Cocoa
import Observation
import LeafReaderCore

enum VocabularyPreparationPhase: Equatable {
    case welcome
    case analyzing
    case inventory
    case assessment
    case results
    case predictionAudit
    case predictionAuditResults
    case importing
    case error(String)
}

enum VocabularyPreparationDefinitionState: Equatable {
    case hidden
    case loading
    case available(String)
    case unavailable(String)
}

enum VocabularyAssessmentInteractionState: Equatable {
    case awaitingAnswer
    case pendingKnownVerification
    case learningAfterAnswer
}

struct VocabularyPreparationInventoryPayload: Sendable {
    let inventory: DocumentVocabularyInventory
    let domainDetection: VocabularyDocumentDomainDetection?
    let contexts: [String: String]
    let sourceTexts: [String]
    let readerPrior: VocabularyReaderPrior?
    let sourceSnapshotMilliseconds: Double
    let inventoryModelMilliseconds: Double
    let contextMaterializationMilliseconds: Double
    let algorithmVersion: Int
    let compatibilityFingerprint: VocabularyPreparationCompatibilityFingerprint
    let documentIdentity: String
    let textIdentity: String
    let candidateInventoryIdentity: String
    let lexicalShadowMilliseconds: Double
    let lexicalShadowCandidateDelta: Int
    let lexicalShadowDirectEvidenceCount: Int
}

private final class VocabularyPreparationCancellationToken: @unchecked Sendable {
    private let lock = NSLock()
    private var cancelled = false

    func cancel() { lock.withLock { cancelled = true } }
    var isCancelled: Bool { lock.withLock { cancelled } }
}

private enum VocabularyAssessmentMutation: Sendable {
    case none
    case score(VocabularyKnowledgeEvidence, String, typedMeaning: String?)
    case exclude(String)
    case skipQuestion
}

private struct VocabularyAssessmentAdvance: Sendable {
    let assessment: AdaptiveVocabularyAssessment
    let candidate: DocumentVocabularyCandidate?
    let result: VocabularyAssessmentResult?
    let durationMilliseconds: Double
    let initializationMilliseconds: Double
    let posteriorUpdateMilliseconds: Double
    let nextQuestionMilliseconds: Double
    let resultBuildMilliseconds: Double
    let holdsAnsweredCandidate: Bool
    let deferredCoverageStopping: Bool
}

private struct VocabularyPendingKnownScore: Equatable, Sendable {
    let canonicalKey: String
    let evidence: VocabularyKnowledgeEvidence
    let typedMeaning: String?
}

enum VocabularyPreparationPerformanceCaptureOutcome: String, Codable, Equatable, Sendable {
    case success
    case failure
    case cancelledOrStale = "cancelled_or_stale"
    case incomplete
}

struct VocabularyPreparationPerformanceCaptureCompletion: Equatable, Sendable {
    let requestID: UUID
    let outcome: VocabularyPreparationPerformanceCaptureOutcome
}

@MainActor
private final class VocabularyPreparationPerformanceCaptureCompletionRelay {
    let requestID: UUID
    private var continuation: CheckedContinuation<VocabularyPreparationPerformanceCaptureCompletion, Never>?

    init(
        requestID: UUID,
        continuation: CheckedContinuation<VocabularyPreparationPerformanceCaptureCompletion, Never>
    ) {
        self.requestID = requestID
        self.continuation = continuation
    }

    func finish(_ outcome: VocabularyPreparationPerformanceCaptureOutcome) {
        guard let continuation else { return }
        self.continuation = nil
        continuation.resume(returning: VocabularyPreparationPerformanceCaptureCompletion(
            requestID: requestID,
            outcome: outcome
        ))
    }
}

@MainActor
@Observable
final class VocabularyPreparationCoordinator {
    private static let experimentalLexicalReconciliationKey =
        "LeafReader.experimentalLexicalReconciliation"
    private static let legacyExperimentalLexicalReconciliationV4Key =
        "LeafReader.experimentalLexicalReconciliationV4"

    private weak var documentSource: (any VocabularyPreparationDocumentSource)?
    private weak var library: (any VocabularyPreparationLibraryAccess)?
    private let languageCatalog: VocabularyLanguageCatalog
    private let readerPriorStore: any VocabularyReaderPriorStoring
    private let researchEvidenceStore: any VocabularyResearchEvidenceStoring
    private let mainThreadWorkTiming: ReaderMainThreadWorkTiming
    private var assessment: AdaptiveVocabularyAssessment?
    private var session = VocabularyPreparationSession()
    private var sessionStore: VocabularyPreparationSessionStore?
    private var requestID = UUID()
    private var cancellationToken = VocabularyPreparationCancellationToken()
    private var sourceTexts: [String] = []
    private var readerPrior: VocabularyReaderPrior?
    private var contexts: [String: String] = [:]
    private var definitions: [String: VocabularyPreparedDefinition] = [:]
    private var definitionFailures: [String: String] = [:]
    private var definitionTask: Task<Void, Never>?
    private var workflowTask: Task<Void, Never>?
    private var activePerformanceCaptureCompletion: VocabularyPreparationPerformanceCaptureCompletionRelay?
    private var assessmentUpdatePending = false
    private var continueAfterPendingAssessmentUpdate = false
    private var knownAdvanceTask: Task<Void, Never>?
    private var coverageStoppingTask: Task<Void, Never>?
    private var precomputedKnownAdvance: VocabularyAssessmentAdvance?
    private var precomputedKnownScore: VocabularyPendingKnownScore?
    private var pendingKnownScore: VocabularyPendingKnownScore?
    private var revealedDefinitionKey: String?
    private var interactionTiming = VocabularyPreparationInteractionTiming.live
    private var activeIdentity: VocabularyPreparationDocumentIdentity?
    private var activeDocumentKind: ReaderDocumentKind?
    private var activeRuntime: VocabularyLanguageRuntime?
    private(set) var inventory: DocumentVocabularyInventory?
    private(set) var currentCandidate: DocumentVocabularyCandidate?
    private(set) var definitionState: VocabularyPreparationDefinitionState = .hidden
    private(set) var interactionState: VocabularyAssessmentInteractionState = .awaitingAnswer
    private(set) var results: VocabularyAssessmentResult?
    private(set) var alreadySavedKeys = Set<String>()
    private(set) var domainDetection: VocabularyDocumentDomainDetection?
    private(set) var isPreparingNextQuestion = false
    private(set) var isKnownAnswerPrepared = false
    var isAnswerInteractionReady: Bool { coverageStoppingTask == nil }
    var selectedKeys = Set<String>()
    var mode: VocabularyAssessmentMode = .allUnknown
    var selectedLanguage: VocabularyLanguageSelection = .auto
    var phase: VocabularyPreparationPhase = .welcome
    var progressText = ""
    var typedModeEnabled = false
    var typedMeaningDraft = ""

    var experimentalDomainsEnabled: Bool {
        UserDefaults.standard.bool(forKey: "LeafReader.experimentalVocabularyDomains")
    }

    var experimentalLexicalReconciliationEnabled: Bool {
        UserDefaults.standard.bool(forKey: Self.experimentalLexicalReconciliationKey)
    }

    private var desiredAlgorithmVersion: Int {
        experimentalLexicalReconciliationEnabled
            ? VocabularyPreparationSession.lexicalReconciliationAlgorithmVersion
            : VocabularyPreparationSession.currentAlgorithmVersion
    }

    var selectedDocumentDomain: VocabularyDocumentDomain {
        session.documentDomain ?? domainDetection?.suggestedDomain ?? .general
    }

    init(
        documentSource: any VocabularyPreparationDocumentSource,
        library: any VocabularyPreparationLibraryAccess,
        languageCatalog: VocabularyLanguageCatalog,
        readerPriorStore: any VocabularyReaderPriorStoring = VocabularyReaderPriorStore.shared,
        researchEvidenceStore: any VocabularyResearchEvidenceStoring = VocabularyResearchEvidenceStore.shared,
        mainThreadWorkTiming: ReaderMainThreadWorkTiming = .live
    ) {
        Self.migrateLegacyExperimentalLexicalReconciliationToggle()
        self.documentSource = documentSource
        self.library = library
        self.languageCatalog = languageCatalog
        self.readerPriorStore = readerPriorStore
        self.researchEvidenceStore = researchEvidenceStore
        self.mainThreadWorkTiming = mainThreadWorkTiming
    }

    var preparationLanguageChoices: [VocabularyLanguageID] {
        languageCatalog.releasedLanguages(for: .vocabularyPreparation)
    }

    private static func migrateLegacyExperimentalLexicalReconciliationToggle() {
        let defaults = UserDefaults.standard
        guard defaults.object(forKey: experimentalLexicalReconciliationKey) == nil,
              defaults.object(forKey: legacyExperimentalLexicalReconciliationV4Key) != nil else {
            return
        }
        defaults.set(
            defaults.bool(forKey: legacyExperimentalLexicalReconciliationV4Key),
            forKey: experimentalLexicalReconciliationKey
        )
    }

    var currentContext: String {
        currentCandidate.flatMap { contexts[$0.canonicalKey] } ?? ""
    }

    var answeredCount: Int { assessment?.answeredQuestionCount ?? 0 }
    var hasSavedAnswers: Bool { !session.answers.isEmpty }
    var predictionAudit: VocabularyPredictionAuditSession? { session.predictionAudit }
    var currentPredictionAuditItem: VocabularyPredictionAuditItem? {
        session.predictionAudit?.nextItem
    }
    var predictionAuditResult: VocabularyPredictionAuditResult? {
        session.predictionAudit?.result()
    }
    var hasCompatiblePredictionAudit: Bool {
        guard let audit = session.predictionAudit, let inventory else { return false }
        return audit.isCompatible(
            inventory: inventory,
            mode: mode,
            algorithmVersion: desiredAlgorithmVersion
        )
    }

    var predictionAuditProgressText: String {
        guard let audit = session.predictionAudit else { return "0 / 0" }
        return "\(audit.answeredCount) / \(audit.totalCount)"
    }

    var questionLimitText: String {
        "\(answeredCount) / 80"
    }

    func resetForCurrentDocument() {
        cancel()
        inventory = nil
        currentCandidate = nil
        definitionState = .hidden
        interactionState = .awaitingAnswer
        results = nil
        selectedKeys = []
        contexts = [:]
        definitions = [:]
        definitionFailures = [:]
        revealedDefinitionKey = nil
        activeIdentity = nil
        activeDocumentKind = nil
        activeRuntime = nil
        sourceTexts = []
        readerPrior = nil
        domainDetection = nil
        phase = .welcome
        progressText = ""
        typedMeaningDraft = ""
        assessmentUpdatePending = false
        continueAfterPendingAssessmentUpdate = false
        isPreparingNextQuestion = false
        guard let documentID = documentSource?.vocabularyPreparationIdentity?.documentID else {
            sessionStore = nil
            session = VocabularyPreparationSession()
            return
        }
        let store = VocabularyPreparationSessionStore(documentID: documentID)
        sessionStore = store
        session = store.load() ?? VocabularyPreparationSession()
        mode = session.mode
    }

    func selectDocumentDomain(_ domain: VocabularyDocumentDomain) {
        guard experimentalDomainsEnabled else { return }
        session.documentDomain = domain
        sessionStore?.save(session)
        guard let inventory else { return }
        self.inventory = DocumentVocabularyInventory(
            languageCode: inventory.languageCode,
            candidates: inventory.candidates,
            excludedCount: inventory.excludedCount,
            documentDomain: domain
        )
    }

    func startAnalysis() {
        finishActivePerformanceCapture(.cancelledOrStale)
        guard let documentSource else {
            phase = .error(AppText.localized("没有打开的文档。", "No document is open."))
            return
        }
        requestID = UUID()
        cancellationToken.cancel()
        cancellationToken = VocabularyPreparationCancellationToken()
        workflowTask?.cancel()
        let activeRequestID = requestID
        let activeToken = cancellationToken
        session.mode = mode
        session.invitationState = .started
        sessionStore?.save(session)
        phase = .analyzing
        progressText = AppText.localized("正在建立词汇清单…", "Building the vocabulary inventory…")
        let analysisStartedAt = ProcessInfo.processInfo.systemUptime

        workflowTask = Task { [weak self, weak documentSource] in
            do {
                guard let sourceSnapshot = try await documentSource?.vocabularyPreparationSnapshot(
                    selection: self?.selectedLanguage ?? .auto
                ), let self,
                self.requestID == activeRequestID,
                !activeToken.isCancelled,
                documentSource?.acceptsVocabularyPreparationIdentity(sourceSnapshot.identity) == true,
                let runtime = self.languageCatalog.resolve(language: sourceSnapshot.language),
                runtime.status(for: .vocabularyPreparation).isAvailable,
                runtime.releaseState(for: .vocabularyPreparation) != .disabled,
                runtime.definitions != nil,
                runtime.difficulty != nil else { return }
                let snapshot = VocabularyPreparationSourceSnapshot(
                    identity: sourceSnapshot.identity,
                    kind: sourceSnapshot.kind,
                    languageResolution: sourceSnapshot.languageResolution,
                    runtime: runtime,
                    texts: sourceSnapshot.texts,
                    index: sourceSnapshot.index
                )
                self.activeIdentity = snapshot.identity
                self.activeDocumentKind = snapshot.kind
                self.activeRuntime = runtime
                self.buildPayload(
                    snapshot: snapshot,
                    requestID: activeRequestID,
                    cancellationToken: activeToken,
                    analysisStartedAt: analysisStartedAt,
                    sourceSnapshotMilliseconds: (
                        ProcessInfo.processInfo.systemUptime - analysisStartedAt
                    ) * 1_000
                )
            } catch {
                guard let self, self.requestID == activeRequestID, !activeToken.isCancelled else { return }
                if case VocabularyPreparationSourceError.cancelled = error { return }
                self.phase = .error(error.localizedDescription)
            }
        }
    }

    func beginAssessment() {
        guard let inventory else { return }
        var restored = session.answers
        if session.algorithmVersion != desiredAlgorithmVersion {
            restored = []
        }
        phase = .analyzing
        progressText = AppText.localized("正在选择第一道题…", "Selecting the first question…")
        let activeRequestID = requestID
        let mode = mode
        let readerPrior = readerPrior
        let algorithmVersion = session.algorithmVersion
        if session.readerPriorContributionID == nil {
            session.readerPriorContributionID = UUID().uuidString
            sessionStore?.save(session)
        }
        Task.detached { [weak self] in
            let initializationStartedAt = ProcessInfo.processInfo.systemUptime
            let assessment = AdaptiveVocabularyAssessment(
                inventory: inventory,
                mode: mode,
                restoredAnswers: restored,
                readerPrior: readerPrior,
                algorithmVersion: algorithmVersion
            )
            let advance = Self.advance(
                assessment,
                mutation: .none,
                initializationMilliseconds: (
                    ProcessInfo.processInfo.systemUptime - initializationStartedAt
                ) * 1_000
            )
            await self?.apply(advance: advance, requestID: activeRequestID)
        }
    }

    func beginPredictionAudit() {
        guard let inventory else { return }
        if let audit = session.predictionAudit,
           audit.isCompatible(
            inventory: inventory,
            mode: mode,
            algorithmVersion: desiredAlgorithmVersion
           ) {
            phase = audit.isComplete ? .predictionAuditResults : .predictionAudit
            return
        }
        phase = .analyzing
        progressText = AppText.localized(
            "正在冻结无测试预测…",
            "Freezing the no-assessment prediction…"
        )
        let activeRequestID = requestID
        let mode = mode
        let algorithmVersion = desiredAlgorithmVersion
        Task.detached { [weak self] in
            let prediction = AdaptiveVocabularyAssessment(
                inventory: inventory,
                mode: mode,
                readerPrior: nil,
                algorithmVersion: algorithmVersion
            ).result()
            let audit = VocabularyPredictionAuditSession(
                inventory: inventory,
                prediction: prediction,
                mode: mode,
                algorithmVersion: algorithmVersion
            )
            await self?.applyPredictionAudit(audit, requestID: activeRequestID)
        }
    }

    func recordPredictionAudit(_ answer: VocabularyPredictionAuditAnswer) {
        guard phase == .predictionAudit,
              let key = session.predictionAudit?.nextItem?.canonicalKey else { return }
        session.predictionAudit?.record(answer, for: key)
        sessionStore?.save(session)
        if session.predictionAudit?.isComplete == true {
            phase = .predictionAuditResults
        }
    }

    func resetPredictionAudit() {
        session.predictionAudit = nil
        sessionStore?.save(session)
        phase = inventory == nil ? .welcome : .inventory
    }

    func returnToInventoryFromPredictionAudit() {
        phase = inventory == nil ? .welcome : .inventory
    }

    func resetAssessment() {
        interactionTiming.cancel()
        requestID = UUID()
        clearKnownAdvancePrecomputation()
        clearDeferredCoverageStopping()
        definitionTask?.cancel()
        definitionTask = nil
        assessment = nil
        currentCandidate = nil
        definitionState = .hidden
        interactionState = .awaitingAnswer
        results = nil
        selectedKeys = []
        definitions = [:]
        definitionFailures = [:]
        revealedDefinitionKey = nil
        typedMeaningDraft = ""
        assessmentUpdatePending = false
        continueAfterPendingAssessmentUpdate = false
        isPreparingNextQuestion = false
        session.answers = []
        session.finalSelection = []
        session.readerPriorContributionRecorded = false
        session.readerPriorContributionID = nil
        session.algorithmVersion = desiredAlgorithmVersion
        sessionStore?.save(session)
        phase = inventory == nil ? .welcome : .inventory
    }

    func revealCurrentQuestion() {
        guard let candidate = currentCandidate else { return }
        revealedDefinitionKey = candidate.canonicalKey
        if let cached = definitionFromResults(for: candidate.canonicalKey) {
            definitionState = .available(cached)
            return
        }
        if let failure = definitionFailures[candidate.canonicalKey] {
            definitionState = .unavailable(failure)
            if interactionState == .learningAfterAnswer {
                interactionTiming.learningContentFailed()
            }
            return
        }
        definitionState = .loading
        if definitionTask == nil { prefetchDefinition(for: candidate) }
    }

    func chooseKnown() {
        guard isAnswerInteractionReady,
              interactionState == .awaitingAnswer,
              currentCandidate != nil else { return }
        clearKnownAdvancePrecomputation()
        interactionState = .pendingKnownVerification
        revealCurrentQuestion()
        if case .available = definitionState {
            beginKnownAdvancePrecomputation()
        }
    }

    func chooseReportedUnknown() {
        recordEvidenceAndReveal(.reportedUnknown)
    }

    func chooseUnsure() {
        recordEvidenceAndReveal(.unsure)
    }

    func verifyKnown(correct: Bool) {
        guard isAnswerInteractionReady,
              interactionState == .pendingKnownVerification,
              case .available = definitionState,
              let key = currentCandidate?.canonicalKey else { return }
        interactionTiming.knownVerificationTapped()
        let typedMeaning = typedModeEnabled
            ? typedMeaningDraft.trimmingCharacters(in: .whitespacesAndNewlines)
            : ""
        let score = VocabularyPendingKnownScore(
            canonicalKey: key,
            evidence: correct
                ? (typedMeaning.isEmpty ? .verifiedKnown : .typedVerifiedKnown)
                : .verifiedUnknownOrPartial,
            typedMeaning: typedMeaning.isEmpty ? nil : typedMeaning
        )
        guard persistAcceptedAnswer(score.evidence, for: key, typedMeaning: score.typedMeaning) else { return }
        if correct,
           precomputedKnownScore == score,
           let advance = precomputedKnownAdvance {
            clearKnownAdvancePrecomputation()
            apply(advance: advance, requestID: requestID)
            return
        }
        if correct, knownAdvanceTask != nil, precomputedKnownScore == score {
            pendingKnownScore = score
            isPreparingNextQuestion = true
            return
        }
        clearKnownAdvancePrecomputation()
        advanceAssessment(
            .score(score.evidence, key, typedMeaning: score.typedMeaning),
            persistAnswers: false
        )
    }

    func continueAfterLearning() {
        guard interactionState == .learningAfterAnswer else { return }
        interactionTiming.continueTapped()
        if assessmentUpdatePending || coverageStoppingTask != nil {
            continueAfterPendingAssessmentUpdate = true
            isPreparingNextQuestion = true
            return
        }
        advanceAssessment(.none, persistAnswers: false)
    }

    func questionBecameVisible(candidateKey: String) {
        guard phase == .assessment,
              currentCandidate?.canonicalKey == candidateKey else { return }
        interactionTiming.nextWordVisible()
    }

    func answerControlsBecameUsable(candidateKey: String) {
        guard phase == .assessment,
              currentCandidate?.canonicalKey == candidateKey,
              interactionState == .awaitingAnswer,
              isAnswerInteractionReady else { return }
        interactionTiming.nextWordAnswerable()
    }

    func learningContentBecameVisible(candidateKey: String) {
        guard phase == .assessment,
              currentCandidate?.canonicalKey == candidateKey,
              interactionState == .learningAfterAnswer,
              case .available = definitionState else { return }
        interactionTiming.learningContentVisible()
    }

    func retryDefinition() {
        guard let candidate = currentCandidate else { return }
        definitionFailures[candidate.canonicalKey] = nil
        definitionState = .hidden
        definitionTask?.cancel()
        definitionTask = nil
        revealCurrentQuestion()
    }

    func skipDefinition() {
        if interactionState == .learningAfterAnswer {
            continueAfterLearning()
        } else {
            clearKnownAdvancePrecomputation()
            advanceAssessment(.skipQuestion, persistAnswers: false)
        }
    }

    func score(_ evidence: VocabularyKnowledgeEvidence) {
        guard evidence != .excluded, case .available = definitionState,
              let key = currentCandidate?.canonicalKey else { return }
        advanceAssessment(.score(evidence, key, typedMeaning: nil), persistAnswers: true)
    }

    func excludeCurrentCandidate() {
        guard isAnswerInteractionReady, let key = currentCandidate?.canonicalKey else { return }
        advanceAssessment(.exclude(key), persistAnswers: true)
    }

    func updateSelection(_ key: String, selected: Bool) {
        guard !alreadySavedKeys.contains(key) else { return }
        if selected { selectedKeys.insert(key) } else { selectedKeys.remove(key) }
        session.finalSelection = selectedKeys
        sessionStore?.save(session)
        if let results {
            self.results = results.applyingSelection(selectedKeys)
        }
    }

    func createAndReview() {
        _ = startCreateAndReview(captureCompletion: nil)
    }

    var performanceCaptureRequestID: UUID {
        requestID
    }

    func createAndReviewForPerformanceCapture(
        expectedRequestID: UUID
    ) async -> VocabularyPreparationPerformanceCaptureCompletion {
        guard expectedRequestID == requestID, phase == .results else {
            return VocabularyPreparationPerformanceCaptureCompletion(
                requestID: expectedRequestID,
                outcome: .incomplete
            )
        }
        return await withCheckedContinuation { continuation in
            let captureCompletion = VocabularyPreparationPerformanceCaptureCompletionRelay(
                requestID: expectedRequestID,
                continuation: continuation
            )
            activePerformanceCaptureCompletion = captureCompletion
            guard startCreateAndReview(captureCompletion: captureCompletion) else {
                finishPerformanceCapture(captureCompletion, outcome: .incomplete)
                return
            }
        }
    }

    @discardableResult
    private func startCreateAndReview(
        captureCompletion: VocabularyPreparationPerformanceCaptureCompletionRelay?
    ) -> Bool {
        guard let inventory, !selectedKeys.isEmpty,
              let identity = activeIdentity,
              let runtime = activeRuntime,
              let provider = runtime.definitions,
              documentSource?.acceptsVocabularyPreparationIdentity(identity) == true,
              library != nil else { return false }
        let selected = inventory.candidates.filter {
            selectedKeys.contains($0.canonicalKey) && !alreadySavedKeys.contains($0.canonicalKey)
        }
        guard !selected.isEmpty else { return false }

        let activeRequestID = requestID
        phase = .importing
        progressText = AppText.localized("正在准备释义…", "Preparing definitions…")
        let candidateContexts = contexts
        let importStartedAt = ProcessInfo.processInfo.systemUptime
        workflowTask?.cancel()
        workflowTask = Task { [weak self] in
            guard let self else { return }
            var resolved = self.definitions
            let missing = selected.filter { resolved[$0.canonicalKey] == nil }
            let definitionBatchStartedAt = ProcessInfo.processInfo.systemUptime
            var iterator = missing.makeIterator()
            await withTaskGroup(of: (String, VocabularyPreparedDefinition?).self) { group in
                func addNext() {
                    guard let candidate = iterator.next() else { return }
                    group.addTask {
                        let definition = try? await provider.definition(for: VocabularyDefinitionRequest(
                            language: runtime.language,
                            lemma: candidate.displayLemma,
                            surfaceForm: candidate.displayLemma,
                            context: candidateContexts[candidate.canonicalKey] ?? "",
                            lexicalItemID: candidate.lexicalItemID
                        ))
                        let prepared = definition.map {
                            VocabularyDefinition(
                                markdown: $0.markdown,
                                resolvedLemma: $0.resolvedLemma,
                                tags: $0.tags,
                                frequency: $0.frequency ?? candidate.generalFrequencyRank,
                                provenance: $0.provenance
                            )
                        }
                        return (candidate.canonicalKey, prepared)
                    }
                }
                for _ in 0..<min(4, missing.count) { addNext() }
                while let (key, definition) = await group.next() {
                    if let definition { resolved[key] = definition }
                    addNext()
                }
            }
            guard !Task.isCancelled,
                  self.requestID == activeRequestID,
                  self.documentSource?.acceptsVocabularyPreparationIdentity(identity) == true else {
                self.finishPerformanceCapture(captureCompletion, outcome: .cancelledOrStale)
                return
            }
            let definitionBatchMilliseconds = (
                ProcessInfo.processInfo.systemUptime - definitionBatchStartedAt
            ) * 1_000
            let resolvedMissingCount = missing.reduce(0) { count, candidate in
                count + (resolved[candidate.canonicalKey] == nil ? 0 : 1)
            }
            ReaderPerformance.record(
                .vocabularyPreparationDefinitionBatch,
                milliseconds: definitionBatchMilliseconds
            )
            ReaderPerformance.logVocabularyPreparation(
                .definitionBatch,
                milliseconds: definitionBatchMilliseconds,
                itemCount: missing.count,
                auxiliaryCount: resolvedMissingCount
            )
            await self.finishImport(
                selected: selected,
                definitions: resolved,
                identity: identity,
                requestID: activeRequestID,
                importStartedAt: importStartedAt,
                captureCompletion: captureCompletion
            )
        }
        return true
    }

    func cancel() {
        finishActivePerformanceCapture(.cancelledOrStale)
        interactionTiming.cancel()
        requestID = UUID()
        cancellationToken.cancel()
        workflowTask?.cancel()
        workflowTask = nil
        definitionTask?.cancel()
        definitionTask = nil
        clearKnownAdvancePrecomputation()
        clearDeferredCoverageStopping()
        assessmentUpdatePending = false
        continueAfterPendingAssessmentUpdate = false
        isPreparingNextQuestion = false
    }

    private func clearKnownAdvancePrecomputation() {
        knownAdvanceTask?.cancel()
        knownAdvanceTask = nil
        precomputedKnownAdvance = nil
        precomputedKnownScore = nil
        pendingKnownScore = nil
        isKnownAnswerPrepared = false
    }

    private func clearDeferredCoverageStopping() {
        coverageStoppingTask?.cancel()
        coverageStoppingTask = nil
    }

    private func applyPredictionAudit(
        _ audit: VocabularyPredictionAuditSession,
        requestID activeRequestID: UUID
    ) {
        guard requestID == activeRequestID,
              let inventory,
              audit.isCompatible(
                inventory: inventory,
                mode: mode,
                algorithmVersion: desiredAlgorithmVersion
              ),
              let identity = activeIdentity,
              documentSource?.acceptsVocabularyPreparationIdentity(identity) == true else { return }
        session.predictionAudit = audit
        sessionStore?.save(session)
        phase = audit.totalCount == 0
            ? .error(AppText.localized("没有可盲测的词元。", "There are no assessable lemmas to audit."))
            : audit.isComplete ? .predictionAuditResults : .predictionAudit
    }

    private func buildPayload(
        snapshot: VocabularyPreparationSourceSnapshot,
        requestID: UUID,
        cancellationToken: VocabularyPreparationCancellationToken,
        analysisStartedAt: TimeInterval,
        sourceSnapshotMilliseconds: Double
    ) {
        let domainsEnabled = experimentalDomainsEnabled
        let reconciledIdentityEnabled = experimentalLexicalReconciliationEnabled
        let algorithmVersion = reconciledIdentityEnabled
            ? VocabularyPreparationSession.lexicalReconciliationAlgorithmVersion
            : VocabularyPreparationSession.currentAlgorithmVersion
        guard let compatibilityFingerprint = snapshot.runtime.preparationCompatibilityFingerprint(
            algorithmVersion: algorithmVersion
        ) else { return }
        let restoredDomain = session.documentDomain
        let priorStore = readerPriorStore
        DispatchQueue.global(qos: .userInitiated).async { [weak self] in
            guard !cancellationToken.isCancelled else { return }
            let inventoryModelStartedAt = ProcessInfo.processInfo.systemUptime
            let legacySummaries = snapshot.index.lemmaSummaries()
            guard !cancellationToken.isCancelled else { return }
            let lexicalShadowStartedAt = ProcessInfo.processInfo.systemUptime
            let reconciledSummaries = snapshot.index.lexicalSummaries()
            let lexicalShadowMilliseconds = (
                ProcessInfo.processInfo.systemUptime - lexicalShadowStartedAt
            ) * 1_000
            guard !cancellationToken.isCancelled else { return }
            let summaries = reconciledIdentityEnabled ? reconciledSummaries : legacySummaries
            guard let difficultyProvider = snapshot.runtime.difficulty else { return }
            let inventory = DocumentVocabularyInventory(
                summaries: summaries,
                languageCode: snapshot.language.bcp47,
                difficultyProvider: difficultyProvider
            )
            let domainDetection: VocabularyDocumentDomainDetection?
            if domainsEnabled {
                domainDetection = VocabularyDocumentDomainResources.detector.detect(
                    summaries: summaries,
                    languageCode: snapshot.language.bcp47
                )
            } else {
                domainDetection = nil
            }
            let selectedDomain = restoredDomain
                ?? domainDetection?.suggestedDomain
                ?? .general
            let domainInventory = DocumentVocabularyInventory(
                languageCode: inventory.languageCode,
                candidates: inventory.candidates,
                excludedCount: inventory.excludedCount,
                documentDomain: selectedDomain
            )
            let inventoryModelMilliseconds = (
                ProcessInfo.processInfo.systemUptime - inventoryModelStartedAt
            ) * 1_000
            guard !cancellationToken.isCancelled else { return }
            let contextStartedAt = ProcessInfo.processInfo.systemUptime
            let contexts = Dictionary(uniqueKeysWithValues: domainInventory.candidates.map { candidate in
                (candidate.canonicalKey, Self.context(for: candidate.representativeRange, texts: snapshot.texts))
            })
            let contextMaterializationMilliseconds = (
                ProcessInfo.processInfo.systemUptime - contextStartedAt
            ) * 1_000
            let payload = VocabularyPreparationInventoryPayload(
                inventory: domainInventory,
                domainDetection: domainDetection,
                contexts: contexts,
                sourceTexts: snapshot.texts,
                readerPrior: priorStore.load(
                    languageCode: snapshot.language.bcp47,
                    compatibilityFingerprint: compatibilityFingerprint
                ),
                sourceSnapshotMilliseconds: sourceSnapshotMilliseconds,
                inventoryModelMilliseconds: inventoryModelMilliseconds,
                contextMaterializationMilliseconds: contextMaterializationMilliseconds,
                algorithmVersion: algorithmVersion,
                compatibilityFingerprint: compatibilityFingerprint,
                documentIdentity: snapshot.identity.documentID,
                textIdentity: VocabularyPreparationStateIdentity.text(
                    documentID: snapshot.identity.documentID,
                    texts: snapshot.texts
                ),
                candidateInventoryIdentity: VocabularyPreparationStateIdentity.inventory(domainInventory),
                lexicalShadowMilliseconds: lexicalShadowMilliseconds,
                lexicalShadowCandidateDelta: reconciledSummaries.count - legacySummaries.count,
                lexicalShadowDirectEvidenceCount: reconciledSummaries.lazy.filter {
                    $0.assessmentPolicy == .directEvidenceOnly
                }.count
            )
            Task { @MainActor [weak self] in
                guard let self,
                      self.requestID == requestID,
                      self.documentSource?.acceptsVocabularyPreparationIdentity(snapshot.identity) == true else { return }
                self.apply(
                    payload: payload,
                    durationMilliseconds: (ProcessInfo.processInfo.systemUptime - analysisStartedAt) * 1_000
                )
            }
        }
    }

    private func apply(payload: VocabularyPreparationInventoryPayload, durationMilliseconds: Double) {
        let mainWorkStartedAt = ProcessInfo.processInfo.systemUptime
        let isCompatible = session.compatibilityFingerprint == payload.compatibilityFingerprint
            && session.documentIdentity == payload.documentIdentity
            && session.textIdentity == payload.textIdentity
            && session.candidateInventoryIdentity == payload.candidateInventoryIdentity
        if !isCompatible {
            let fresh = VocabularyPreparationSession(
                mode: session.mode,
                invitationState: session.invitationState,
                algorithmVersion: payload.algorithmVersion,
                documentDomain: session.documentDomain,
                compatibilityFingerprint: payload.compatibilityFingerprint,
                documentIdentity: payload.documentIdentity,
                textIdentity: payload.textIdentity,
                candidateInventoryIdentity: payload.candidateInventoryIdentity
            )
            if let sessionStore,
               !sessionStore.archiveAndReplace(
                with: fresh,
                reason: "incompatible-preparation-semantics"
               ) {
                phase = .error(AppText.localized(
                    "无法安全迁移旧的词汇准备会话。",
                    "The previous vocabulary preparation session could not be migrated safely."
                ))
                return
            }
            session = fresh
        }
        inventory = payload.inventory
        domainDetection = payload.domainDetection
        contexts = payload.contexts
        sourceTexts = payload.sourceTexts
        readerPrior = payload.readerPrior
        alreadySavedKeys = existingVocabularyKeys()
        phase = .inventory
        progressText = AppText.localized(
            "找到 \(payload.inventory.candidates.count) 个可测试词元。",
            "Found \(payload.inventory.candidates.count) assessable lemmas."
        )
        ReaderPerformance.record(
            .vocabularyPreparationSourceSnapshot,
            milliseconds: payload.sourceSnapshotMilliseconds
        )
        ReaderPerformance.record(
            .vocabularyPreparationInventoryModelBuild,
            milliseconds: payload.inventoryModelMilliseconds
        )
        ReaderPerformance.record(
            .vocabularyPreparationContextMaterialization,
            milliseconds: payload.contextMaterializationMilliseconds
        )
        ReaderPerformance.logVocabularyPreparation(
            .lexicalReconciliationShadow,
            milliseconds: payload.lexicalShadowMilliseconds,
            itemCount: payload.lexicalShadowCandidateDelta,
            auxiliaryCount: payload.lexicalShadowDirectEvidenceCount
        )
        ReaderPerformance.record(.vocabularyPreparationInventoryBuild, milliseconds: durationMilliseconds)
        ReaderPerformance.logVocabularyPreparation(
            .inventory,
            milliseconds: durationMilliseconds,
            itemCount: payload.inventory.candidates.count,
            auxiliaryCount: payload.inventory.excludedCount
        )
        ReaderPerformance.recordMainThreadWork(startedAt: mainWorkStartedAt)
    }

    private func recordEvidenceAndReveal(_ evidence: VocabularyKnowledgeEvidence) {
        guard isAnswerInteractionReady,
              interactionState == .awaitingAnswer,
              let key = currentCandidate?.canonicalKey else { return }
        interactionTiming.answerTapped()
        advanceAssessment(
            .score(evidence, key, typedMeaning: nil),
            persistAnswers: true,
            holdCurrent: true,
            revealWhileUpdating: true
        )
    }

    private func advanceAssessment(
        _ mutation: VocabularyAssessmentMutation,
        persistAnswers: Bool,
        holdCurrent: Bool = false,
        revealWhileUpdating: Bool = false
    ) {
        guard let assessment else { return }
        if persistAnswers {
            switch mutation {
            case let .score(evidence, key, typedMeaning):
                guard persistAcceptedAnswer(evidence, for: key, typedMeaning: typedMeaning) else { return }
            case let .exclude(key):
                guard persistAcceptedAnswer(.excluded, for: key) else { return }
            case .none, .skipQuestion:
                break
            }
        }
        let heldCandidate = holdCurrent ? currentCandidate : nil
        if revealWhileUpdating, heldCandidate != nil {
            assessmentUpdatePending = true
            continueAfterPendingAssessmentUpdate = false
            isPreparingNextQuestion = false
            interactionState = .learningAfterAnswer
            phase = .assessment
            revealCurrentQuestion()
        } else {
            definitionTask?.cancel()
            definitionTask = nil
            revealedDefinitionKey = nil
            phase = .analyzing
            progressText = AppText.localized("正在更新估计…", "Updating the estimate…")
            currentCandidate = nil
            definitionState = .hidden
        }
        let activeRequestID = requestID
        Task.detached { [weak self] in
            let advance = Self.advance(
                assessment,
                mutation: mutation,
                heldCandidate: heldCandidate
            )
            await self?.apply(
                advance: advance,
                requestID: activeRequestID
            )
        }
    }

    nonisolated private static func advance(
        _ assessment: AdaptiveVocabularyAssessment,
        mutation: VocabularyAssessmentMutation,
        heldCandidate: DocumentVocabularyCandidate? = nil,
        initializationMilliseconds: Double = 0
    ) -> VocabularyAssessmentAdvance {
        let startedAt = ProcessInfo.processInfo.systemUptime
        var assessment = assessment
        let mutationStartedAt = ProcessInfo.processInfo.systemUptime
        switch mutation {
        case .none:
            break
        case let .score(evidence, key, typedMeaning):
            assessment.recordPreparingNextQuestion(evidence, for: key, typedMeaning: typedMeaning)
        case let .exclude(key):
            assessment.recordPreparingNextQuestion(.excluded, for: key)
        case .skipQuestion:
            assessment.skipCurrentQuestion()
        }
        let posteriorUpdateMilliseconds = (
            ProcessInfo.processInfo.systemUptime - mutationStartedAt
        ) * 1_000
        if let heldCandidate {
            return VocabularyAssessmentAdvance(
                assessment: assessment,
                candidate: heldCandidate,
                result: nil,
                durationMilliseconds: (ProcessInfo.processInfo.systemUptime - startedAt) * 1_000,
                initializationMilliseconds: initializationMilliseconds,
                posteriorUpdateMilliseconds: posteriorUpdateMilliseconds,
                nextQuestionMilliseconds: 0,
                resultBuildMilliseconds: 0,
                holdsAnsweredCandidate: true,
                deferredCoverageStopping: assessment.hasDeferredCoverageStoppingUpdate
            )
        }
        if assessment.isFinished {
            let resultStartedAt = ProcessInfo.processInfo.systemUptime
            let result = assessment.result()
            return VocabularyAssessmentAdvance(
                assessment: assessment,
                candidate: nil,
                result: result,
                durationMilliseconds: (ProcessInfo.processInfo.systemUptime - startedAt) * 1_000,
                initializationMilliseconds: initializationMilliseconds,
                posteriorUpdateMilliseconds: posteriorUpdateMilliseconds,
                nextQuestionMilliseconds: 0,
                resultBuildMilliseconds: (
                    ProcessInfo.processInfo.systemUptime - resultStartedAt
                ) * 1_000,
                holdsAnsweredCandidate: false,
                deferredCoverageStopping: false
            )
        }
        let nextQuestionStartedAt = ProcessInfo.processInfo.systemUptime
        let candidate = assessment.nextQuestion()
        let nextQuestionMilliseconds = (
            ProcessInfo.processInfo.systemUptime - nextQuestionStartedAt
        ) * 1_000
        let resultStartedAt = ProcessInfo.processInfo.systemUptime
        let result = candidate == nil ? assessment.result() : nil
        return VocabularyAssessmentAdvance(
            assessment: assessment,
            candidate: candidate,
            result: result,
            durationMilliseconds: (ProcessInfo.processInfo.systemUptime - startedAt) * 1_000,
            initializationMilliseconds: initializationMilliseconds,
            posteriorUpdateMilliseconds: posteriorUpdateMilliseconds,
            nextQuestionMilliseconds: nextQuestionMilliseconds,
            resultBuildMilliseconds: result == nil
                ? 0
                : (ProcessInfo.processInfo.systemUptime - resultStartedAt) * 1_000,
            holdsAnsweredCandidate: false,
            deferredCoverageStopping: assessment.hasDeferredCoverageStoppingUpdate
        )
    }

    private func apply(
        advance: VocabularyAssessmentAdvance,
        requestID: UUID
    ) {
        guard self.requestID == requestID,
              let identity = activeIdentity,
              documentSource?.acceptsVocabularyPreparationIdentity(identity) == true else { return }
        if advance.initializationMilliseconds > 0 {
            ReaderPerformance.record(
                .vocabularyAssessmentInitialization,
                milliseconds: advance.initializationMilliseconds
            )
            ReaderPerformance.logVocabularyPreparation(
                .assessmentInitialization,
                milliseconds: advance.initializationMilliseconds,
                itemCount: inventory?.candidates.count ?? 0
            )
        }
        ReaderPerformance.record(
            .vocabularyAssessmentPosteriorUpdate,
            milliseconds: advance.posteriorUpdateMilliseconds
        )
        if advance.nextQuestionMilliseconds > 0 {
            ReaderPerformance.record(
                .vocabularyAssessmentNextQuestion,
                milliseconds: advance.nextQuestionMilliseconds
            )
        }
        if advance.resultBuildMilliseconds > 0 {
            ReaderPerformance.record(
                .vocabularyAssessmentResultBuild,
                milliseconds: advance.resultBuildMilliseconds
            )
            ReaderPerformance.logVocabularyPreparation(
                .assessmentResults,
                milliseconds: advance.resultBuildMilliseconds,
                itemCount: inventory?.candidates.count ?? 0,
                auxiliaryCount: advance.assessment.answeredQuestionCount
            )
        } else if advance.durationMilliseconds >= 100 {
            ReaderPerformance.logVocabularyPreparation(
                .assessmentAdvance,
                outcome: .slow,
                milliseconds: advance.durationMilliseconds,
                itemCount: inventory?.candidates.count ?? 0,
                auxiliaryCount: advance.assessment.answeredQuestionCount
            )
        }
        ReaderPerformance.record(.vocabularyAssessmentAdvance, milliseconds: advance.durationMilliseconds)
        assessment = advance.assessment
        if advance.deferredCoverageStopping {
            beginDeferredCoverageStopping(
                for: advance.assessment,
                requestID: requestID
            )
        }
        if advance.holdsAnsweredCandidate, assessmentUpdatePending {
            assessmentUpdatePending = false
            let shouldContinue = continueAfterPendingAssessmentUpdate
            continueAfterPendingAssessmentUpdate = false
            isPreparingNextQuestion = false
            if shouldContinue {
                if coverageStoppingTask != nil {
                    continueAfterPendingAssessmentUpdate = true
                    isPreparingNextQuestion = true
                } else {
                    advanceAssessment(.none, persistAnswers: false)
                }
            } else {
                phase = .assessment
                interactionState = .learningAfterAnswer
                if definitionState == .hidden { revealCurrentQuestion() }
            }
            return
        }
        if let result = advance.result {
            interactionTiming.terminalResult()
            showResults(result)
            return
        }
        currentCandidate = advance.candidate
        definitionState = .hidden
        phase = .assessment
        if let candidate = advance.candidate {
            prefetchDefinition(for: candidate)
            if advance.holdsAnsweredCandidate {
                interactionState = .learningAfterAnswer
                revealCurrentQuestion()
            } else {
                interactionState = .awaitingAnswer
                typedMeaningDraft = ""
            }
        }
    }

    private func beginDeferredCoverageStopping(
        for assessment: AdaptiveVocabularyAssessment,
        requestID activeRequestID: UUID
    ) {
        coverageStoppingTask?.cancel()
        let expectedAnswers = assessment.answers
        coverageStoppingTask = Task.detached(priority: .utility) { [weak self] in
            let startedAt = ProcessInfo.processInfo.systemUptime
            var completed = assessment
            completed.completeDeferredCoverageStoppingUpdate()
            let durationMilliseconds = (
                ProcessInfo.processInfo.systemUptime - startedAt
            ) * 1_000
            guard !Task.isCancelled else { return }
            await self?.receiveDeferredCoverageStopping(
                completed,
                expectedAnswers: expectedAnswers,
                durationMilliseconds: durationMilliseconds,
                requestID: activeRequestID
            )
        }
    }

    private func receiveDeferredCoverageStopping(
        _ completed: AdaptiveVocabularyAssessment,
        expectedAnswers: [VocabularyAssessmentAnswer],
        durationMilliseconds: Double,
        requestID activeRequestID: UUID
    ) {
        guard requestID == activeRequestID,
              assessment?.answers == expectedAnswers,
              let identity = activeIdentity,
              documentSource?.acceptsVocabularyPreparationIdentity(identity) == true else { return }
        coverageStoppingTask = nil
        assessment = completed
        ReaderPerformance.record(
            .vocabularyAssessmentCoverageStopping,
            milliseconds: durationMilliseconds
        )
        if durationMilliseconds >= 100 {
            ReaderPerformance.logVocabularyPreparation(
                .assessmentCoverageStopping,
                outcome: .slow,
                milliseconds: durationMilliseconds,
                itemCount: inventory?.candidates.count ?? 0,
                auxiliaryCount: completed.answeredQuestionCount
            )
        }
        if continueAfterPendingAssessmentUpdate {
            continueAfterPendingAssessmentUpdate = false
            isPreparingNextQuestion = false
            advanceAssessment(.none, persistAnswers: false)
        }
    }

    private func beginKnownAdvancePrecomputation() {
        guard knownAdvanceTask == nil,
              precomputedKnownAdvance == nil,
              interactionState == .pendingKnownVerification,
              let assessment,
              let candidate = currentCandidate,
              let identity = activeIdentity else { return }
        let typedMeaning = typedModeEnabled
            ? typedMeaningDraft.trimmingCharacters(in: .whitespacesAndNewlines)
            : ""
        let score = VocabularyPendingKnownScore(
            canonicalKey: candidate.canonicalKey,
            evidence: typedMeaning.isEmpty ? .verifiedKnown : .typedVerifiedKnown,
            typedMeaning: typedMeaning.isEmpty ? nil : typedMeaning
        )
        let activeRequestID = requestID
        precomputedKnownScore = score
        knownAdvanceTask = Task.detached(priority: .userInitiated) { [weak self] in
            let advance = Self.advance(
                assessment,
                mutation: .score(
                    score.evidence,
                    score.canonicalKey,
                    typedMeaning: score.typedMeaning
                )
            )
            guard !Task.isCancelled else { return }
            await self?.receiveKnownAdvance(
                advance,
                score: score,
                identity: identity,
                requestID: activeRequestID
            )
        }
    }

    private func receiveKnownAdvance(
        _ advance: VocabularyAssessmentAdvance,
        score: VocabularyPendingKnownScore,
        identity: VocabularyPreparationDocumentIdentity,
        requestID activeRequestID: UUID
    ) {
        guard requestID == activeRequestID,
              documentSource?.acceptsVocabularyPreparationIdentity(identity) == true,
              currentCandidate?.canonicalKey == score.canonicalKey,
              interactionState == .pendingKnownVerification else { return }
        ReaderPerformance.record(
            .vocabularyAssessmentKnownPrecomputation,
            milliseconds: advance.durationMilliseconds
        )
        if advance.durationMilliseconds >= 100 {
            ReaderPerformance.logVocabularyPreparation(
                .assessmentPrecomputation,
                outcome: .slow,
                milliseconds: advance.durationMilliseconds,
                itemCount: inventory?.candidates.count ?? 0,
                auxiliaryCount: advance.assessment.answeredQuestionCount
            )
        }
        knownAdvanceTask = nil
        if pendingKnownScore == score {
            pendingKnownScore = nil
            isPreparingNextQuestion = false
            apply(advance: advance, requestID: activeRequestID)
        } else {
            precomputedKnownAdvance = advance
            precomputedKnownScore = score
            isKnownAnswerPrepared = true
        }
    }

    private func prefetchDefinition(for candidate: DocumentVocabularyCandidate) {
        guard definitionTask == nil,
              definitions[candidate.canonicalKey] == nil,
              definitionFailures[candidate.canonicalKey] == nil,
              let runtime = activeRuntime,
              let provider = runtime.definitions,
              let identity = activeIdentity else { return }
        let key = candidate.canonicalKey
        let context = contexts[key] ?? ""
        let activeRequestID = requestID
        definitionTask = Task { [weak self] in
            let lookupStartedAt = ProcessInfo.processInfo.systemUptime
            do {
                guard let definition = try await provider.definition(for: VocabularyDefinitionRequest(
                    language: runtime.language,
                    lemma: candidate.displayLemma,
                    surfaceForm: candidate.displayLemma,
                    context: context,
                    lexicalItemID: candidate.lexicalItemID
                )) else {
                    throw VocabularyPreparationDefinitionError.notFound
                }
                guard !Task.isCancelled, let self,
                      self.requestID == activeRequestID,
                      self.currentCandidate?.canonicalKey == key,
                      self.documentSource?.acceptsVocabularyPreparationIdentity(identity) == true else { return }
                let lookupMilliseconds = (
                    ProcessInfo.processInfo.systemUptime - lookupStartedAt
                ) * 1_000
                ReaderPerformance.record(
                    .vocabularyDefinitionLookup,
                    milliseconds: lookupMilliseconds
                )
                if lookupMilliseconds >= 500 {
                    ReaderPerformance.logVocabularyPreparation(
                        .definitionLookup,
                        outcome: .slow,
                        milliseconds: lookupMilliseconds
                    )
                }
                self.definitions[key] = definition
                self.definitionTask = nil
                if self.revealedDefinitionKey == key {
                    self.definitionState = .available(definition.markdown)
                    if self.interactionState == .pendingKnownVerification {
                        self.beginKnownAdvancePrecomputation()
                    }
                }
            } catch {
                guard !Task.isCancelled, let self,
                      self.requestID == activeRequestID,
                      self.currentCandidate?.canonicalKey == key,
                      self.documentSource?.acceptsVocabularyPreparationIdentity(identity) == true else { return }
                let lookupMilliseconds = (
                    ProcessInfo.processInfo.systemUptime - lookupStartedAt
                ) * 1_000
                ReaderPerformance.record(
                    .vocabularyDefinitionLookup,
                    milliseconds: lookupMilliseconds
                )
                ReaderPerformance.logVocabularyPreparation(
                    .definitionLookup,
                    outcome: .failed,
                    milliseconds: lookupMilliseconds
                )
                self.definitionFailures[key] = error.localizedDescription
                self.definitionTask = nil
                if self.revealedDefinitionKey == key {
                    self.definitionState = .unavailable(error.localizedDescription)
                    if self.interactionState == .learningAfterAnswer {
                        self.interactionTiming.learningContentFailed()
                    }
                }
            }
        }
    }

    private func showResults(_ proposed: VocabularyAssessmentResult) {
        let publicationWork = mainThreadWorkTiming.begin()
        let span = ReaderPerformance.begin(.vocabularyPreparationResults)
        defer {
            ReaderPerformance.end(span)
            mainThreadWorkTiming.end(publicationWork)
        }
        let restored = session.finalSelection
        let baseSelection = restored.isEmpty
            ? Set(proposed.items.filter(\.isSelected).map(\.id))
            : restored
        selectedKeys = baseSelection.subtracting(alreadySavedKeys)
        results = proposed.applyingSelection(selectedKeys)
        session.finalSelection = selectedKeys
        sessionStore?.save(session)
        phase = .results
        recordReaderPriorContributionIfNeeded()
    }

    private func recordReaderPriorContributionIfNeeded() {
        guard session.readerPriorContributionRecorded != true,
              let contributionID = session.readerPriorContributionID,
              let assessment,
              assessment.answeredQuestionCount > 0,
              let inventory else { return }
        let languageCode = inventory.languageCode
        let posterior = assessment.thetaPosteriorSnapshot
        let inferenceAnswerCount = assessment.inferenceAnswerCount
        let verifiedInferenceCount = assessment.verifiedInferenceEvidenceCount
        let store = readerPriorStore
        let researchStore = researchEvidenceStore
        let answers = assessment.answers
        let activeRequestID = requestID
        let algorithmVersion = session.algorithmVersion
        guard let compatibilityFingerprint = session.compatibilityFingerprint else { return }
        Task { [weak self] in
            let saved = await Task.detached {
                let priorSaved = inferenceAnswerCount == 0 || store.recordCompletedSession(
                    contributionID: contributionID,
                    languageCode: languageCode,
                    thetaPosterior: posterior,
                    verifiedEvidenceCount: verifiedInferenceCount,
                    completedAt: Date(),
                    algorithmVersion: algorithmVersion,
                    compatibilityFingerprint: compatibilityFingerprint
                )
                _ = researchStore.recordCompletedSession(
                    contributionID: contributionID,
                    inventory: inventory,
                    answers: answers,
                    protocolVersion: algorithmVersion,
                    compatibilityFingerprint: compatibilityFingerprint
                )
                return priorSaved
            }.value
            guard saved else { return }
            guard let self, self.requestID == activeRequestID else { return }
            self.session.readerPriorContributionRecorded = true
            self.sessionStore?.save(self.session)
        }
    }

    private func persistAcceptedAnswer(
        _ evidence: VocabularyKnowledgeEvidence,
        for key: String,
        typedMeaning: String? = nil
    ) -> Bool {
        guard phase == .assessment,
              !cancellationToken.isCancelled,
              let identity = activeIdentity,
              documentSource?.acceptsVocabularyPreparationIdentity(identity) == true,
              currentCandidate?.canonicalKey == key,
              !session.answers.contains(where: { $0.canonicalKey == key }),
              let assessment,
              let answer = assessment.answerForRecording(evidence, for: key, typedMeaning: typedMeaning),
              let sessionStore else { return false }
        var updated = session
        updated.mode = mode
        updated.answers = assessment.answers + [answer]
        guard sessionStore.save(updated) else {
            phase = .error(AppText.localized("无法保存回答。", "The answer could not be saved."))
            return false
        }
        session = updated
        return true
    }

    private func existingVocabularyKeys() -> Set<String> {
        guard let library, let kind = activeDocumentKind,
              let languageCode = inventory?.languageCode,
              let language = VocabularyLanguageID(languageCode) else { return [] }
        let persistedKeys = library.vocabularyPreparationExistingKeys(
            language: language,
            kind: kind
        )
        guard let inventory else { return persistedKeys }
        return Set(inventory.candidates.compactMap { candidate in
            persistedKeys.contains(candidate.canonicalKey) || persistedKeys.contains(candidate.lemmaKey)
                ? candidate.canonicalKey
                : nil
        })
    }

    private func definitionFromResults(for key: String) -> String? {
        definitions[key]?.markdown
    }

    private func finishImport(
        selected: [DocumentVocabularyCandidate],
        definitions: [String: VocabularyPreparedDefinition],
        identity: VocabularyPreparationDocumentIdentity,
        requestID: UUID,
        importStartedAt: TimeInterval,
        captureCompletion: VocabularyPreparationPerformanceCaptureCompletionRelay?
    ) async {
        guard let library, let kind = activeDocumentKind,
              let languageCode = inventory?.languageCode,
              let language = VocabularyLanguageID(languageCode),
              let runtime = activeRuntime,
              self.requestID == requestID,
              documentSource?.acceptsVocabularyPreparationIdentity(identity) == true else {
            captureCompletion?.finish(.cancelledOrStale)
            return
        }
        let materializationWork = mainThreadWorkTiming.begin()
        self.definitions = definitions
        let materializationStartedAt = ProcessInfo.processInfo.systemUptime
        let createdAt = Date()
        let existingKeys = existingVocabularyKeys()
        let candidates = selected.filter { !existingKeys.contains($0.canonicalKey) }
        let texts = sourceTexts

        func frequencyProvenance(
            candidate: DocumentVocabularyCandidate,
            definition: VocabularyPreparedDefinition?
        ) -> VocabularyFrequencyProvenance? {
            if candidate.generalFrequencyRank != nil, let difficulty = runtime.difficulty {
                let scale = difficulty.frequencyScale
                return VocabularyFrequencyProvenance(
                    language: language,
                    languageProfileVersion: runtime.profile.version,
                    provider: VocabularyProviderDescriptor(
                        id: "difficulty.\(scale.sourceID)",
                        version: scale.version,
                        supportedLanguageRanges: [VocabularyLanguageRange(language: language, includesDescendants: true)]
                    )
                )
            }
            guard definition?.frequency != nil, let definition else { return nil }
            return VocabularyFrequencyProvenance(
                language: language,
                languageProfileVersion: runtime.profile.version,
                provider: definition.provenance
            )
        }

        let pdfRecords: [StoredPDFWordRecord]
        let webRecords: [StoredWebWordRecord]
        if kind == .pdf {
            pdfRecords = candidates.compactMap { candidate in
                let range = candidate.representativeRange
                guard texts.indices.contains(range.unitIndex),
                      let anchor = TextQuoteAnchor(
                        unitOrdinal: range.unitIndex,
                        sourceRange: NSRange(location: range.utf16Location, length: range.utf16Length),
                        sourceText: texts[range.unitIndex]
                      ) else { return nil }
                let definition = definitions[candidate.canonicalKey]
                return StoredPDFWordRecord(
                    id: UUID().uuidString,
                    vocabularyID: UUID().uuidString,
                    word: candidate.displayLemma,
                    language: language,
                    lemma: candidate.displayLemma,
                    lexicalKey: candidate.lexicalItemID?.canonicalKey,
                    partOfSpeech: candidate.partOfSpeech,
                    surfaceForm: candidate.observedForms.first?.surface ?? candidate.displayLemma,
                    pageIndex: range.unitIndex,
                    bounds: StoredPDFWordRect(.zero),
                    textAnchor: anchor,
                    context: contexts[candidate.canonicalKey] ?? "",
                    question: "",
                    answer: definition?.markdown ?? "",
                    dictionaryTags: definition?.tags,
                    dictionaryFrequency: candidate.generalFrequencyRank ?? definition?.frequency,
                    dictionaryFrequencyProvenance: frequencyProvenance(
                        candidate: candidate,
                        definition: definition
                    ),
                    createdAt: createdAt,
                    srs: VocabularySRSState.initial(createdAt: createdAt)
                )
            }
            webRecords = []
        } else {
            pdfRecords = []
            let textLength = max(1, texts.first?.utf16.count ?? 0)
            webRecords = candidates.map { candidate in
                let definition = definitions[candidate.canonicalKey]
                let range = candidate.representativeRange
                return StoredWebWordRecord(
                    id: UUID().uuidString,
                    vocabularyID: UUID().uuidString,
                    word: candidate.displayLemma,
                    language: language,
                    lemma: candidate.displayLemma,
                    lexicalKey: candidate.lexicalItemID?.canonicalKey,
                    partOfSpeech: candidate.partOfSpeech,
                    surfaceForm: candidate.observedForms.first?.surface ?? candidate.displayLemma,
                    context: contexts[candidate.canonicalKey] ?? "",
                    occurrenceIndex: nil,
                    scrollProgress: min(1, max(0, Double(range.utf16Location) / Double(textLength))),
                    question: "",
                    answer: definition?.markdown ?? "",
                    dictionaryTags: definition?.tags,
                    dictionaryFrequency: candidate.generalFrequencyRank ?? definition?.frequency,
                    dictionaryFrequencyProvenance: frequencyProvenance(
                        candidate: candidate,
                        definition: definition
                    ),
                    createdAt: createdAt,
                    srs: VocabularySRSState.initial(createdAt: createdAt)
                )
            }
        }
        progressText = AppText.localized("正在原子写入词库…", "Saving the vocabulary set atomically…")
        let batch: VocabularyPreparationImportBatch = kind == .pdf ? .pdf(pdfRecords) : .web(webRecords)
        let materializationMilliseconds = (
            ProcessInfo.processInfo.systemUptime - materializationStartedAt
        ) * 1_000
        ReaderPerformance.record(
            .vocabularyPreparationImportMaterialization,
            milliseconds: materializationMilliseconds
        )
        mainThreadWorkTiming.end(materializationWork)
        let persistenceStartedAt = ProcessInfo.processInfo.systemUptime
        let didPersist = await library.persistVocabularyPreparationBatch(batch, documentID: identity.documentID)
        let resumedWork = mainThreadWorkTiming.begin()
        guard !Task.isCancelled,
              self.requestID == requestID,
              documentSource?.acceptsVocabularyPreparationIdentity(identity) == true else {
            mainThreadWorkTiming.end(resumedWork)
            finishPerformanceCapture(captureCompletion, outcome: .cancelledOrStale)
            return
        }
        let persistenceMilliseconds = (
            ProcessInfo.processInfo.systemUptime - persistenceStartedAt
        ) * 1_000
        ReaderPerformance.record(
            .vocabularyPreparationImportPersistence,
            milliseconds: persistenceMilliseconds
        )
        let importMilliseconds = (
            ProcessInfo.processInfo.systemUptime - importStartedAt
        ) * 1_000
        ReaderPerformance.record(
            .vocabularyPreparationImport,
            milliseconds: importMilliseconds
        )
        ReaderPerformance.logVocabularyPreparation(
            .importRecords,
            outcome: didPersist ? .completed : .failed,
            milliseconds: importMilliseconds,
            itemCount: batch.count,
            auxiliaryCount: batch.unresolvedDefinitions.count
        )
        guard didPersist else {
            phase = .error(AppText.localized(
                "无法写入词库；没有创建任何记录。",
                "The vocabulary library could not be updated; no records were created."
            ))
            mainThreadWorkTiming.end(resumedWork)
            finishPerformanceCapture(captureCompletion, outcome: .failure)
            return
        }
        session.invitationState = .completed
        session.finalSelection = selectedKeys
        sessionStore?.save(session)
        guard let captureCompletion else {
            library.finishVocabularyPreparationImport(batch)
            mainThreadWorkTiming.end(resumedWork)
            return
        }
        let uiAcknowledged = await withCheckedContinuation { continuation in
            library.finishVocabularyPreparationImportForPerformanceCapture(batch) { acknowledged in
                continuation.resume(returning: acknowledged)
            }
            mainThreadWorkTiming.end(resumedWork)
        }
        guard !Task.isCancelled,
              self.requestID == requestID,
              documentSource?.acceptsVocabularyPreparationIdentity(identity) == true else {
            finishPerformanceCapture(captureCompletion, outcome: .cancelledOrStale)
            return
        }
        finishPerformanceCapture(captureCompletion, outcome: uiAcknowledged ? .success : .failure)
        cancel()
    }

    private func finishPerformanceCapture(
        _ captureCompletion: VocabularyPreparationPerformanceCaptureCompletionRelay?,
        outcome: VocabularyPreparationPerformanceCaptureOutcome
    ) {
        guard let captureCompletion else { return }
        if activePerformanceCaptureCompletion === captureCompletion {
            activePerformanceCaptureCompletion = nil
        }
        captureCompletion.finish(outcome)
    }

    private func finishActivePerformanceCapture(_ outcome: VocabularyPreparationPerformanceCaptureOutcome) {
        guard let captureCompletion = activePerformanceCaptureCompletion else { return }
        activePerformanceCaptureCompletion = nil
        captureCompletion.finish(outcome)
    }

    nonisolated private static func context(
        for sourceRange: VocabularyDocumentSourceRange,
        texts: [String]
    ) -> String {
        guard texts.indices.contains(sourceRange.unitIndex) else { return "" }
        let source = texts[sourceRange.unitIndex] as NSString
        let start = max(0, sourceRange.utf16Location - 100)
        let end = min(source.length, sourceRange.utf16Location + sourceRange.utf16Length + 100)
        guard end > start else { return "" }
        return source.substring(with: NSRange(location: start, length: end - start))
            .replacingOccurrences(of: #"\s+"#, with: " ", options: .regularExpression)
            .trimmingCharacters(in: .whitespacesAndNewlines)
    }
}
