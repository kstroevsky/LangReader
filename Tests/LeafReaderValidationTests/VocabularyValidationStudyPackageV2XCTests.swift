import Foundation
import XCTest
@testable import LeafReaderCore
@testable import LeafReaderValidation

final class VocabularyValidationStudyPackageV2XCTests: XCTestCase {
    func testFabricatedRelationalPackageValidatesAndRoundTripsWithoutPrivateFields() throws {
        let package = validPackage()
        XCTAssertNoThrow(try package.validate())
        let data = try JSONEncoder().encode(package)
        XCTAssertEqual(try JSONDecoder().decode(ConsentedValidationStudyPackageV2.self, from: data), package)
        let json = String(decoding: data, as: UTF8.self)
        for forbidden in ["documentTitle", "filePath", "rawDocumentText", "typedMeaning", "accountID"] {
            XCTAssertFalse(json.contains(forbidden))
        }
        XCTAssertTrue(json.contains("fabricated-rehearsal"))
        XCTAssertTrue(json.contains("provisional-not-approved"))
    }

    func testAmbiguousMissingAndDelayedRecordsRemainDistinct() throws {
        var package = validPackage()
        package = replacingCriteria(in: package, with: [
            criterion(status: .ambiguous, ambiguity: "multiple-context-free-senses"),
            criterion(phase: .immediatePostLearning, status: .missing, missing: "participant-declined"),
            criterion(phase: .delayedRetest, status: .known, retest: "retest-1")
        ])
        XCTAssertNoThrow(try package.validate())
    }

    func testBrokenInventoryNearDuplicateDeckAndRealCollectionAreRejected() {
        let package = validPackage()
        XCTAssertThrowsError(try copy(package, realCollectionAuthorized: true).validate())
        XCTAssertThrowsError(try copy(package, itemPredictions: []).validate()) {
            XCTAssertEqual($0 as? VocabularyValidationStudyPackageV2Error, .inventoryMismatch)
        }
        let leaked = package.documents + [VocabularyStudyDocumentV2(
            opaqueStudyDocumentID: "doc-confirmatory",
            nearDuplicateGroupID: "near-1",
            languageCode: "en",
            genre: "news",
            format: "epub",
            analysisSplit: .confirmatory,
            inventorySnapshotID: "inventory-2",
            eligibleLexicalItemCount: 1,
            eligibleOccurrenceMass: 10
        )]
        XCTAssertThrowsError(try copy(package, documents: leaked).validate()) {
            XCTAssertEqual($0 as? VocabularyValidationStudyPackageV2Error, .nearDuplicateLeakage)
        }
        let badDeck = package.deckSnapshots.map {
            VocabularyStudyDeckSnapshotV2(
                assessmentID: $0.assessmentID,
                snapshotID: $0.snapshotID,
                role: $0.role,
                inventorySnapshotID: $0.inventorySnapshotID,
                selectedLexicalItemIDs: [lexical("not-in-inventory")],
                targetCoverage: $0.targetCoverage,
                expectedCoverage: $0.expectedCoverage,
                conservativeCoverage: $0.conservativeCoverage
            )
        }
        XCTAssertThrowsError(try copy(package, deckSnapshots: badDeck).validate())
    }

    func testFabricatedFixtureRejectsCrossScopeLinksAndDuplicateDeckMembership() throws {
        let root = URL(fileURLWithPath: #filePath)
            .deletingLastPathComponent()
            .deletingLastPathComponent()
            .deletingLastPathComponent()
        let url = root.appendingPathComponent("scripts/fixtures/vocabulary-validation-study-v2-valid.json")
        let data = try Data(contentsOf: url)
        let decoder = JSONDecoder()
        try decoder.decode(ConsentedValidationStudyPackageV2.self, from: data).validate()
        let fixture = try XCTUnwrap(JSONSerialization.jsonObject(with: data) as? [String: Any])
        let criteria = try XCTUnwrap(fixture["criterionRecords"] as? [[String: Any]])
        let delayedIndex = try XCTUnwrap(criteria.firstIndex { $0["phase"] as? String == "delayedRetest" })
        let decks = try XCTUnwrap(fixture["deckSnapshots"] as? [[String: Any]])
        let members = try XCTUnwrap(decks[0]["selectedLexicalItemIDs"] as? [[String: Any]])
        let missingItem = ["language": "en", "lemma": "not-in-inventory", "partOfSpeech": "noun"]

        func reject(
            _ table: String, _ index: Int, _ field: String, _ value: Any,
            _ expected: VocabularyValidationStudyPackageV2Error
        ) throws {
            var changed = fixture
            var rows = try XCTUnwrap(changed[table] as? [[String: Any]])
            rows[index][field] = value
            changed[table] = rows
            let changedData = try JSONSerialization.data(withJSONObject: changed)
            let package = try decoder.decode(ConsentedValidationStudyPackageV2.self, from: changedData)
            XCTAssertThrowsError(try package.validate(), "\(table).\(field)") {
                XCTAssertEqual($0 as? VocabularyValidationStudyPackageV2Error, expected)
            }
        }

        try reject("criterionRecords", 0, "samplingStageID", "sample-de", .invalidCriterion)
        try reject("criterionRecords", 0, "lexicalItemID", missingItem, .invalidCriterion)
        try reject("criterionRecords", delayedIndex, "retestLinkageID", "retest-de", .invalidRetest)
        try reject("questionTraces", 0, "lexicalItemID", missingItem, .invalidQuestionTrace)
        try reject("deckSnapshots", 0, "selectedLexicalItemIDs", members + members, .invalidDeck)
    }

    func testSamplingDiagnosticsRejectNonfiniteValues() throws {
        let data = try JSONEncoder().encode(validPackage())
        let fixture = try XCTUnwrap(JSONSerialization.jsonObject(with: data) as? [String: Any])
        let decoder = JSONDecoder()
        decoder.nonConformingFloatDecodingStrategy = .convertFromString(
            positiveInfinity: "+Infinity", negativeInfinity: "-Infinity", nan: "NaN"
        )
        for field in [
            "maximumDesignWeight", "weightBasedEffectiveSampleSize",
            "expectedSelectedCardSupport", "expectedFinalTailSupport"
        ] {
            var changed = fixture
            var manifests = try XCTUnwrap(changed["samplingManifests"] as? [[String: Any]])
            manifests[0][field] = "+Infinity"
            changed["samplingManifests"] = manifests
            let changedData = try JSONSerialization.data(withJSONObject: changed)
            let package = try decoder.decode(ConsentedValidationStudyPackageV2.self, from: changedData)
            XCTAssertThrowsError(try package.validate(), field) {
                XCTAssertEqual($0 as? VocabularyValidationStudyPackageV2Error, .invalidSamplingDesign)
            }
        }
    }

    func testPackageDecoderRejectsUnknownFieldsAtEveryObjectBoundary() throws {
        let data = try JSONEncoder().encode(validPackage())
        let fixture = try XCTUnwrap(JSONSerialization.jsonObject(with: data) as? [String: Any])
        let decoder = JSONDecoder()

        func reject(_ changed: [String: Any], location: String) throws {
            let changedData = try JSONSerialization.data(withJSONObject: changed)
            XCTAssertThrowsError(
                try decoder.decode(ConsentedValidationStudyPackageV2.self, from: changedData), location
            ) { error in
                guard case DecodingError.dataCorrupted(let context) = error else {
                    return XCTFail("unexpected error at \(location): \(error)")
                }
                XCTAssertTrue(context.debugDescription.contains("privateAlias"), location)
            }
        }

        var top = fixture
        top["privateAlias"] = "fabricated private value"
        try reject(top, location: "package")
        for table in [
            "participants", "documents", "assessments", "itemPredictions", "criterionRecords",
            "questionTraces", "deckSnapshots", "samplingManifests", "retestManifests"
        ] {
            var changed = fixture
            var rows = try XCTUnwrap(changed[table] as? [[String: Any]])
            rows[0]["privateAlias"] = NSNull()
            changed[table] = rows
            try reject(changed, location: table)
        }
        for table in ["itemPredictions", "criterionRecords", "questionTraces"] {
            var changed = fixture
            var rows = try XCTUnwrap(changed[table] as? [[String: Any]])
            var item = try XCTUnwrap(rows[0]["lexicalItemID"] as? [String: Any])
            item["privateAlias"] = "fabricated private value"
            rows[0]["lexicalItemID"] = item
            changed[table] = rows
            try reject(changed, location: table + ".lexicalItemID")
        }
        var changed = fixture
        var decks = try XCTUnwrap(changed["deckSnapshots"] as? [[String: Any]])
        var members = try XCTUnwrap(decks[0]["selectedLexicalItemIDs"] as? [[String: Any]])
        members[0]["privateAlias"] = NSNull()
        decks[0]["selectedLexicalItemIDs"] = members
        changed["deckSnapshots"] = decks
        try reject(changed, location: "deckSnapshots.selectedLexicalItemIDs")
    }

    func testPackageDecoderPreservesOmittedAndExplicitNullOptionalFields() throws {
        let data = try JSONEncoder().encode(validPackage())
        let fixture = try XCTUnwrap(JSONSerialization.jsonObject(with: data) as? [String: Any])
        let decoder = JSONDecoder()
        let optionalFields = [
            "participants": ["l1LanguageCode"],
            "assessments": ["stopReason"],
            "itemPredictions": ["evidence"],
            "criterionRecords": [
                "firstRaterStatus", "secondRaterStatus", "adjudicatedStatus",
                "ambiguityReason", "missingnessReason", "retestLinkageID"
            ]
        ]

        for (table, fields) in optionalFields {
            for field in fields {
                var omitted = fixture
                var rows = try XCTUnwrap(omitted[table] as? [[String: Any]])
                rows[0].removeValue(forKey: field)
                omitted[table] = rows
                var explicitNull = omitted
                rows[0][field] = NSNull()
                explicitNull[table] = rows
                let omittedPackage = try decoder.decode(
                    ConsentedValidationStudyPackageV2.self,
                    from: JSONSerialization.data(withJSONObject: omitted)
                )
                let nullPackage = try decoder.decode(
                    ConsentedValidationStudyPackageV2.self,
                    from: JSONSerialization.data(withJSONObject: explicitNull)
                )
                XCTAssertEqual(omittedPackage, nullPackage, "\(table).\(field)")
            }
        }

        var explicitNullSense = fixture
        var predictions = try XCTUnwrap(explicitNullSense["itemPredictions"] as? [[String: Any]])
        var lexical = try XCTUnwrap(predictions[0]["lexicalItemID"] as? [String: Any])
        XCTAssertNil(lexical["senseKey"])
        lexical["senseKey"] = NSNull()
        predictions[0]["lexicalItemID"] = lexical
        explicitNullSense["itemPredictions"] = predictions
        let nullSensePackage = try decoder.decode(
            ConsentedValidationStudyPackageV2.self,
            from: JSONSerialization.data(withJSONObject: explicitNullSense)
        )
        XCTAssertEqual(nullSensePackage, validPackage())
        try nullSensePackage.validate()
    }

    func testRequiredVersionStringsRejectWhitespace() throws {
        let data = try JSONEncoder().encode(validPackage())
        let fixture = try XCTUnwrap(JSONSerialization.jsonObject(with: data) as? [String: Any])
        for (table, field) in [
            ("assessments", "modelVersion"), ("assessments", "observationVersion"),
            ("assessments", "resourceVersion"), ("criterionRecords", "rubricVersion")
        ] {
            var changed = fixture
            var rows = try XCTUnwrap(changed[table] as? [[String: Any]])
            rows[0][field] = "   "
            changed[table] = rows
            let package = try JSONDecoder().decode(
                ConsentedValidationStudyPackageV2.self, from: JSONSerialization.data(withJSONObject: changed)
            )
            XCTAssertThrowsError(try package.validate(), "\(table).\(field)") {
                XCTAssertEqual($0 as? VocabularyValidationStudyPackageV2Error, .emptyIdentifier)
            }
        }
    }

    func testInventoryOccurrenceMassOverflowIsRejected() throws {
        let data = try JSONEncoder().encode(validPackage())
        var fixture = try XCTUnwrap(JSONSerialization.jsonObject(with: data) as? [String: Any])
        var documents = try XCTUnwrap(fixture["documents"] as? [[String: Any]])
        documents[0]["eligibleLexicalItemCount"] = 2
        documents[0]["eligibleOccurrenceMass"] = Int.max
        fixture["documents"] = documents
        var predictions = try XCTUnwrap(fixture["itemPredictions"] as? [[String: Any]])
        predictions[0]["occurrenceCount"] = Int.max
        var additional = predictions[0]
        additional["lexicalItemID"] = ["language": "en", "lemma": "another", "partOfSpeech": "noun"]
        additional["occurrenceCount"] = 1
        predictions.append(additional)
        fixture["itemPredictions"] = predictions
        let package = try JSONDecoder().decode(
            ConsentedValidationStudyPackageV2.self, from: JSONSerialization.data(withJSONObject: fixture)
        )
        XCTAssertThrowsError(try package.validate()) {
            XCTAssertEqual($0 as? VocabularyValidationStudyPackageV2Error, .inventoryMismatch)
        }
    }

    func testLexicalLanguageUsesCoreResolvedIdentity() throws {
        let original = validPackage()
        let data = try JSONEncoder().encode(original)
        let fixture = try XCTUnwrap(JSONSerialization.jsonObject(with: data) as? [String: Any])
        func changedLanguage(_ table: String, _ language: String) throws -> Data {
            var changed = fixture
            var rows = try XCTUnwrap(changed[table] as? [[String: Any]])
            var lexical = try XCTUnwrap(rows[0]["lexicalItemID"] as? [String: Any])
            lexical["language"] = language
            rows[0]["lexicalItemID"] = lexical
            changed[table] = rows
            return try JSONSerialization.data(withJSONObject: changed)
        }

        for alias in [" EN ", "\u{200b}EN\u{200b}"] {
            let decoded = try JSONDecoder().decode(
                ConsentedValidationStudyPackageV2.self, from: changedLanguage("criterionRecords", alias)
            )
            XCTAssertEqual(decoded, original)
            try decoded.validate()
        }
        for (raw, expected) in [
            (" DE-lAtN-de-1901 ", "de-Latn-DE-1901"), ("ZH-cmn-hANS-cn", "zh-cmn-Hans-CN"),
            ("en-001", "en-001"), ("abcd-1234", "abcd-1234")
        ] {
            XCTAssertEqual(VocabularyLanguageID(raw)?.bcp47, expected, raw)
        }
        for invalid in [
            "und", "mul", "zxx", "en_US", "en--US", "en-u-ca-gregory",
            "x-test", "e", "en-abcdefghi", "\u{001c}EN"
        ] {
            XCTAssertThrowsError(try JSONDecoder().decode(
                ConsentedValidationStudyPackageV2.self, from: changedLanguage("itemPredictions", invalid)
            ), invalid) { error in
                guard case DecodingError.dataCorrupted = error else {
                    return XCTFail("unexpected language decoding error: \(error)")
                }
            }
        }
    }

    func testLexicalIdentityRequiresNonemptyLemmaAndPreservesCanonicalEquivalence() throws {
        let data = try JSONEncoder().encode(validPackage())
        let fixture = try XCTUnwrap(JSONSerialization.jsonObject(with: data) as? [String: Any])
        func changedIdentity(_ predictionLemma: String, _ referenceLemma: String) throws -> ConsentedValidationStudyPackageV2 {
            var changed = fixture
            for table in ["itemPredictions", "criterionRecords", "questionTraces", "deckSnapshots"] {
                var rows = try XCTUnwrap(changed[table] as? [[String: Any]])
                for index in rows.indices {
                    if table == "deckSnapshots" {
                        var identities = try XCTUnwrap(rows[index]["selectedLexicalItemIDs"] as? [[String: Any]])
                        for itemIndex in identities.indices {
                            identities[itemIndex]["lemma"] = referenceLemma
                        }
                        rows[index]["selectedLexicalItemIDs"] = identities
                    } else {
                        var identity = try XCTUnwrap(rows[index]["lexicalItemID"] as? [String: Any])
                        identity["lemma"] = table == "itemPredictions" ? predictionLemma : referenceLemma
                        rows[index]["lexicalItemID"] = identity
                    }
                }
                changed[table] = rows
            }
            return try JSONDecoder().decode(
                ConsentedValidationStudyPackageV2.self, from: JSONSerialization.data(withJSONObject: changed)
            )
        }
        for blank in ["", "  ", "\u{200b}"] {
            let package = try changedIdentity(blank, blank)
            XCTAssertThrowsError(try package.validate(), "blank lemma: \(blank.debugDescription)") {
                XCTAssertEqual($0 as? VocabularyValidationStudyPackageV2Error, .emptyIdentifier)
            }
        }
        try changedIdentity("café", "cafe\u{0301}").validate()
    }

    private func validPackage() -> ConsentedValidationStudyPackageV2 {
        let item = lexical("develop")
        return ConsentedValidationStudyPackageV2(
            schemaVersion: 2,
            dataRole: "fabricated-rehearsal",
            realCollectionAuthorized: false,
            studyProtocolVersion: "fabricated-v2",
            rubricVersion: "fabricated-rubric-v1",
            analysisConfigurationVersion: "provisional-analysis-v1",
            estimatorStatus: "provisional-not-approved",
            participants: [VocabularyStudyParticipantV2(
                participantPseudonym: "p-1", consentProtocolVersion: "fabricated-consent-v1",
                consentRecorded: true, languageCode: "en", l1LanguageCode: "de",
                proficiencyBand: "B1/B2", analysisSplit: .training, cohort: "fabricated"
            )],
            documents: [VocabularyStudyDocumentV2(
                opaqueStudyDocumentID: "doc-1", nearDuplicateGroupID: "near-1",
                languageCode: "en", genre: "news", format: "pdf", analysisSplit: .training,
                inventorySnapshotID: "inventory-1", eligibleLexicalItemCount: 1,
                eligibleOccurrenceMass: 10
            )],
            assessments: [VocabularyStudyAssessmentV2(
                assessmentID: "assessment-1", participantPseudonym: "p-1",
                opaqueStudyDocumentID: "doc-1", condition: .cold, algorithmVersion: 3,
                modelVersion: "model-v3", observationVersion: "categorical-evidence-v1",
                resourceVersion: "resource-v1", priorUsed: false, priorEligible: false,
                questionCount: 1, stopReason: "exhaustedCandidates", abandoned: false,
                lookupFailureCount: 0, expectedCurrentCoverage: 0.7,
                projectedCoverage: 1, conservativeCoverage: 0.98, sessionOrder: 1
            )],
            itemPredictions: [VocabularyStudyItemPredictionV2(
                assessmentID: "assessment-1", inventorySnapshotID: "inventory-1",
                lexicalItemID: item, finalKnownProbability: 0.7, occurrenceCount: 10,
                classification: .uncertain, status: .asked, evidence: .verifiedKnown
            )],
            criterionRecords: [criterion()],
            questionTraces: [VocabularyStudyQuestionTraceV2(
                assessmentID: "assessment-1", questionOrdinal: 1, lexicalItemID: item,
                evidence: .verifiedKnown, selectionType: .initialCalibration,
                predictedKnownBeforeAnswer: 0.5, revealedAfterResponse: true,
                elapsedMilliseconds: 120
            )],
            deckSnapshots: [VocabularyStudyDeckSnapshotV2(
                assessmentID: "assessment-1", snapshotID: "deck-1", role: .proposed,
                inventorySnapshotID: "inventory-1", selectedLexicalItemIDs: [item],
                targetCoverage: 0.98, expectedCoverage: 1, conservativeCoverage: 0.98
            )],
            samplingManifests: [VocabularyStudySamplingManifestV2(
                samplingStageID: "sample-1", opaqueStudyDocumentID: "doc-1",
                frameHash: "frame-hash", designVersion: "census-v1", seed: 1,
                census: true, minimumInclusionProbability: 1, maximumDesignWeight: 1,
                weightBasedEffectiveSampleSize: 1, expectedSelectedCardSupport: 1,
                expectedFinalTailSupport: 1
            )],
            retestManifests: [VocabularyStudyRetestManifestV2(
                retestLinkageID: "retest-1", assessmentID: "assessment-1",
                elapsedHours: 168, windowVersion: "week-1", missingnessStatus: "observed"
            )]
        )
    }

    private func criterion(
        phase: VocabularyValidationStudyPhase = .preReading,
        status: VocabularyStudyCriterionStatusV2 = .known,
        ambiguity: String? = nil,
        missing: String? = nil,
        retest: String? = nil
    ) -> VocabularyStudyCriterionRecordV2 {
        VocabularyStudyCriterionRecordV2(
            assessmentID: "assessment-1", lexicalItemID: lexical("develop"), phase: phase,
            collectedBeforeReveal: phase == .preReading,
            status: status, firstRaterStatus: status == .missing ? nil : .known,
            secondRaterStatus: status == .missing ? nil : .known,
            adjudicatedStatus: status == .ambiguous ? .ambiguous : nil,
            ambiguityReason: ambiguity, missingnessReason: missing,
            rubricVersion: "fabricated-rubric-v1", samplingStageID: "sample-1",
            inclusionProbability: 1, retestLinkageID: retest
        )
    }

    private func lexical(_ lemma: String) -> VocabularyLexicalItemID {
        VocabularyLexicalItemID(language: "en", lemma: lemma, partOfSpeech: .verb)
    }

    private func replacingCriteria(
        in package: ConsentedValidationStudyPackageV2,
        with records: [VocabularyStudyCriterionRecordV2]
    ) -> ConsentedValidationStudyPackageV2 { copy(package, criterionRecords: records) }

    private func copy(
        _ package: ConsentedValidationStudyPackageV2,
        realCollectionAuthorized: Bool? = nil,
        documents: [VocabularyStudyDocumentV2]? = nil,
        itemPredictions: [VocabularyStudyItemPredictionV2]? = nil,
        criterionRecords: [VocabularyStudyCriterionRecordV2]? = nil,
        deckSnapshots: [VocabularyStudyDeckSnapshotV2]? = nil
    ) -> ConsentedValidationStudyPackageV2 {
        ConsentedValidationStudyPackageV2(
            schemaVersion: package.schemaVersion, dataRole: package.dataRole,
            realCollectionAuthorized: realCollectionAuthorized ?? package.realCollectionAuthorized,
            studyProtocolVersion: package.studyProtocolVersion, rubricVersion: package.rubricVersion,
            analysisConfigurationVersion: package.analysisConfigurationVersion,
            estimatorStatus: package.estimatorStatus, participants: package.participants,
            documents: documents ?? package.documents, assessments: package.assessments,
            itemPredictions: itemPredictions ?? package.itemPredictions,
            criterionRecords: criterionRecords ?? package.criterionRecords,
            questionTraces: package.questionTraces,
            deckSnapshots: deckSnapshots ?? package.deckSnapshots,
            samplingManifests: package.samplingManifests,
            retestManifests: package.retestManifests
        )
    }
}
