import Cocoa
import LeafReaderCore

extension ReaderWindowController {
    var vocabularyReviewPreferences: VocabularyReviewPreferences? {
        guard let currentFileMD5, !currentFileMD5.isEmpty else { return nil }
        return VocabularyReviewPreferences(fileID: currentFileMD5)
    }

    @objc func showVocabularyBook() {
        presentVocabularyTrainer()
    }

    @discardableResult
    func presentVocabularyTrainer() -> Bool {
        let records = makeCurrentVocabularyExportRecords()
        guard !records.isEmpty else {
            NSSound.beep()
            return false
        }

        currentVocabularyExportRecords = records
        loadVocabularyReviewPreferences()
        if records.contains(where: { !$0.answer.trimmingCharacters(in: .whitespacesAndNewlines).isEmpty }) {
            vocabularyReviewSession.filter = .due
            vocabularyReviewSession.resetForReviewMode()
        } else {
            vocabularyReviewSession.resetForListMode(filter: .all)
        }
        vocabularyPanelController.show(records: records)
        if !vocabularyReviewSession.listModeEnabled {
            backfillFrequencyForCurrentTrainerIfNeeded(autoPlayAfterCompletion: false)
        }
        return true
    }

    func makeCurrentVocabularyExportRecords() -> [VocabularyExportRecord] {
        let runtime = vocabularyDocumentLanguageID.flatMap {
            vocabularyLanguageCatalog.resolve(language: $0)
        }
        return VocabularyRecordProvider.records(
            documentKind: currentDocumentKind,
            pdfRecords: storedWordRecords,
            webRecords: storedWebWordRecords,
            pdfContext: { [weak self] in
                let context = VocabularyContextProvider.pdfContext(
                    for: $0,
                    document: self?.pdfView.document
                )
                return self?.normalizedPDFVocabularyContext(context) ?? context
            },
            formLabel: VocabularyFormLabeling.persistentCachedFormLabelResolver(runtime: runtime)
        )
    }

    func backfillFrequencyForCurrentTrainerIfNeeded(autoPlayAfterCompletion: Bool) {
        guard vocabularyReviewSession.priority == .frequencyFirst,
              let root = vocabularyPanelController.rootView else { return }
        showVocabularyFrequencyLoading(in: root)
        backfillVocabularyFrequenciesIfNeeded(progress: { [weak self, weak root] word, current, total in
            guard let self, let root else { return }
            self.updateVocabularyFrequencyLoading(in: root, word: word, current: current, total: total)
        }) { [weak self, weak root] in
            guard let self, let root else { return }
            self.showVocabularyReviewMode(in: root, autoPlay: autoPlayAfterCompletion)
        }
    }

    func loadVocabularyReviewPriorityPreference() {
        vocabularyReviewSession.priority = vocabularyReviewPreferences?.reviewPriority ?? .frequencyFirst
    }

    func loadVocabularyReviewPreferences() {
        loadVocabularyReviewPriorityPreference()
        vocabularyReviewSession.dailyReviewGoal = vocabularyReviewPreferences?.dailyReviewGoal ?? VocabularyDailyGoalPolicy.defaultGoal
    }

    func saveVocabularyReviewPriorityPreference(_ priority: VocabularyReviewPriority) {
        guard let preferences = vocabularyReviewPreferences else { return }
        preferences.reviewPriority = priority
    }

    func saveVocabularyDailyGoalPreference(_ goal: Int) {
        guard let preferences = vocabularyReviewPreferences else { return }
        preferences.dailyReviewGoal = goal
    }
}
