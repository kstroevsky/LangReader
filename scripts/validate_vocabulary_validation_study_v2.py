"""Relational fabricated-only vocabulary study schema v2 validation."""

from __future__ import annotations

import math
import copy
import unicodedata

TABLES = ("participants", "documents", "assessments", "itemPredictions", "criterionRecords", "questionTraces", "deckSnapshots", "samplingManifests", "retestManifests")
CRITERION_STATUSES = {"known", "unknownOrPartial", "ambiguous", "missing"}
PHASES = {"preReading", "immediatePostLearning", "delayedRetest"}
SPLITS = {"training", "validation", "confirmatory"}
EVIDENCE = {"verifiedKnown", "typedVerifiedKnown", "verifiedUnknownOrPartial", "reportedUnknown", "unsure", "legacyKnown", "legacyUnknown", "excluded"}
CLASSIFICATIONS = {"verifiedKnown", "reportedUnknown", "notSure", "estimatedKnown", "uncertain", "estimatedUnknown", "excluded"}
SELECTION_TYPES = {"initialCalibration", "adaptiveLoss", "tailValidation", "calibration"}
PARTS_OF_SPEECH = {"noun", "verb", "adjective", "adverb", "pronoun", "determiner", "preposition", "conjunction", "interjection", "particle", "other", "unknown"}


# Foundation CharacterSet.whitespacesAndNewlines differs from Python strip(),
# including U+200B and excluding U+001C through U+001F.
FOUNDATION_WHITESPACE = (
    " \t\n\v\f\r\x85\xa0\u1680\u2000\u2001\u2002\u2003\u2004\u2005"
    "\u2006\u2007\u2008\u2009\u200a\u200b\u2028\u2029\u202f\u205f\u3000"
)

# These fields form relational identities in the Swift package. Normalize
# only their comparison keys, leaving the original package untouched.
RELATIONAL_IDENTIFIER_FIELDS = {
    "participantPseudonym", "opaqueStudyDocumentID", "nearDuplicateGroupID",
    "inventorySnapshotID", "assessmentID", "samplingStageID", "retestLinkageID",
    "snapshotID",
}


def identifier_key(value):
    return unicodedata.normalize("NFC", value)


def req(ok, message):
    if not ok:
        raise ValueError(f"dataset v2: {message}")


def string(value, name):
    req(isinstance(value, str) and bool(value.strip(FOUNDATION_WHITESPACE)), f"invalid {name}: expected nonempty string")


def integer(value, name, minimum=-(2**63), maximum=2**63 - 1):
    req(type(value) is int and minimum <= value <= maximum, f"invalid {name}: expected integer in range")


def number(value, name):
    try:
        valid = type(value) in (int, float) and math.isfinite(value)
    except OverflowError:
        valid = False
    req(valid, f"invalid {name}: expected finite number")


def array(value, name):
    req(isinstance(value, list), f"invalid {name}: expected array")


def object_fields(value, name, required, optional=()):
    req(isinstance(value, dict), f"invalid {name}: expected object")
    missing = set(required) - value.keys()
    unknown = value.keys() - set(required) - set(optional)
    req(not missing, f"{name}: missing fields {sorted(missing)}")
    req(not unknown, f"{name}: unsupported fields {sorted(unknown)}")


def category(value, choices, name):
    req(isinstance(value, str) and value in choices, f"invalid {name}: unknown category")


def canonical_lexical_language(value, name):
    """Match the resolved VocabularyLanguageID v1 subtag grammar."""
    string(value, name)
    parts = value.strip(FOUNDATION_WHITESPACE).split("-")
    valid = f"invalid {name}: unresolved or unsupported language"
    req(all(part and part.isascii() and part.isalnum() for part in parts), valid)
    primary = parts[0]
    req(2 <= len(primary) <= 8 and primary.isalpha(), valid)
    req(primary.lower() not in {"und", "mul", "zxx"}, valid)
    canonical = [primary.lower()]
    index = 1

    if len(primary) <= 3:
        for _ in range(3):
            if index >= len(parts) or len(parts[index]) != 3 or not parts[index].isalpha():
                break
            canonical.append(parts[index].lower())
            index += 1
    if index < len(parts) and len(parts[index]) == 4 and parts[index].isalpha():
        canonical.append(parts[index].title())
        index += 1
    if index < len(parts):
        region = parts[index]
        if (len(region) == 2 and region.isalpha()) or (len(region) == 3 and region.isdigit()):
            canonical.append(region.upper())
            index += 1
    for part in parts[index:]:
        req(5 <= len(part) <= 8 or (len(part) == 4 and part[0].isdigit()), valid)
        canonical.append(part.lower())
    return "-".join(canonical)


def lexical_item(value, name):
    object_fields(value, name, ("language", "lemma", "partOfSpeech"), ("senseKey",))
    canonical_lexical_language(value["language"], f"{name}.language")
    string(value["lemma"], f"{name}.lemma")
    category(value["partOfSpeech"], PARTS_OF_SPEECH, f"{name}.partOfSpeech")
    req(value.get("senseKey") is None or isinstance(value["senseKey"], str), f"invalid {name}.senseKey")


# Field names and types follow the v2 Codable records. Unknown fields are
# rejected at every object boundary, including nested lexical identities.
# Optional Codable fields may be omitted or explicitly null.
ROW_FIELDS = {
    "participants": dict(
        strings="participantPseudonym consentProtocolVersion languageCode proficiencyBand cohort",
        booleans="consentRecorded", categories={"analysisSplit": SPLITS}, optional_strings="l1LanguageCode",
    ),
    "documents": dict(
        strings="opaqueStudyDocumentID nearDuplicateGroupID languageCode genre format inventorySnapshotID",
        integers="eligibleLexicalItemCount eligibleOccurrenceMass", categories={"analysisSplit": SPLITS},
    ),
    "assessments": dict(
        strings="assessmentID participantPseudonym opaqueStudyDocumentID modelVersion observationVersion resourceVersion",
        booleans="priorUsed priorEligible abandoned", integers="algorithmVersion questionCount lookupFailureCount sessionOrder",
        numbers="expectedCurrentCoverage projectedCoverage conservativeCoverage",
        categories={"condition": {"cold", "warm"}}, optional_strings="stopReason",
    ),
    "itemPredictions": dict(
        strings="assessmentID inventorySnapshotID", integers="occurrenceCount", numbers="finalKnownProbability",
        categories={"classification": CLASSIFICATIONS, "status": {"asked", "unasked", "skipped", "excluded"}},
        optional_categories={"evidence": EVIDENCE}, lexical=True,
    ),
    "criterionRecords": dict(
        strings="assessmentID rubricVersion samplingStageID", booleans="collectedBeforeReveal", numbers="inclusionProbability",
        categories={"phase": PHASES, "status": CRITERION_STATUSES},
        optional_categories={field: CRITERION_STATUSES for field in ("firstRaterStatus", "secondRaterStatus", "adjudicatedStatus")},
        optional_strings="ambiguityReason missingnessReason retestLinkageID", lexical=True,
    ),
    "questionTraces": dict(
        strings="assessmentID", booleans="revealedAfterResponse", integers="questionOrdinal",
        numbers="predictedKnownBeforeAnswer elapsedMilliseconds",
        categories={"evidence": EVIDENCE, "selectionType": SELECTION_TYPES}, lexical=True,
    ),
    "deckSnapshots": dict(
        strings="assessmentID snapshotID inventorySnapshotID", numbers="targetCoverage expectedCoverage conservativeCoverage",
        categories={"role": {"proposed", "edited"}}, lexical_array=True,
    ),
    "samplingManifests": dict(
        strings="samplingStageID opaqueStudyDocumentID frameHash designVersion", booleans="census",
        numbers="minimumInclusionProbability maximumDesignWeight weightBasedEffectiveSampleSize expectedSelectedCardSupport expectedFinalTailSupport",
        seed=True,
    ),
    "retestManifests": dict(
        strings="retestLinkageID assessmentID windowVersion missingnessStatus", numbers="elapsedHours",
    ),
}


def validate_row(row, name, *, strings="", booleans="", integers="", numbers="",
                 categories=None, optional_strings="", optional_categories=None,
                 lexical=False, lexical_array=False, seed=False):
    categories = categories or {}
    optional_categories = optional_categories or {}
    required = set(strings.split() + booleans.split() + integers.split() + numbers.split()) | categories.keys()
    if lexical: required.add("lexicalItemID")
    if lexical_array: required.add("selectedLexicalItemIDs")
    if seed: required.add("seed")
    object_fields(row, name, required, set(optional_strings.split()) | optional_categories.keys())
    for field in strings.split(): string(row[field], f"{name}.{field}")
    for field in booleans.split():
        req(type(row[field]) is bool, f"invalid {name}.{field}: expected boolean")
    for field in integers.split(): integer(row[field], f"{name}.{field}")
    for field in numbers.split(): number(row[field], f"{name}.{field}")
    for field, choices in categories.items(): category(row[field], choices, f"{name}.{field}")
    for field in optional_strings.split():
        req(row.get(field) is None or isinstance(row[field], str), f"invalid {name}.{field}: expected string or null")
    for field, choices in optional_categories.items():
        if row.get(field) is not None: category(row[field], choices, f"{name}.{field}")
    if lexical: lexical_item(row["lexicalItemID"], f"{name}.lexicalItemID")
    if lexical_array:
        array(row["selectedLexicalItemIDs"], f"{name}.selectedLexicalItemIDs")
        for index, item in enumerate(row["selectedLexicalItemIDs"]):
            lexical_item(item, f"{name}.selectedLexicalItemIDs[{index}]")
    if seed: integer(row["seed"], f"{name}.seed", 0, 2**64 - 1)


def unique(rows, key):
    values = [row[key] for row in rows]
    req(all(isinstance(value, str) and value.strip(FOUNDATION_WHITESPACE) for value in values), f"empty {key}")
    req(len(values) == len(set(values)), f"duplicate {key}")
    return set(values)


def probability(value, name):
    number(value, name)
    req(0 <= value <= 1, f"invalid {name}")


def item_key(assessment_id, item):
    # Swift String equality and hashing recognize canonical Unicode equivalence.
    # The decoded lemma/sense otherwise retain their original content.
    return (identifier_key(assessment_id), canonical_lexical_language(item["language"], "lexicalItemID.language"),
            unicodedata.normalize("NFC", item["lemma"]), item["partOfSpeech"],
            unicodedata.normalize("NFC", item.get("senseKey") or ""))


def validate_dataset_v2(payload):
    versions = ("studyProtocolVersion", "rubricVersion", "analysisConfigurationVersion")
    object_fields(payload, "package", (*TABLES, *versions, "schemaVersion", "dataRole", "realCollectionAuthorized", "estimatorStatus"))
    integer(payload["schemaVersion"], "schemaVersion", 2, 2)
    for version in versions: string(payload[version], version)
    req(payload.get("dataRole") == "fabricated-rehearsal", "not fabricated rehearsal")
    req(payload.get("realCollectionAuthorized") is False, "real collection must be false")
    req(payload.get("estimatorStatus") == "provisional-not-approved", "estimator status")
    for table in TABLES:
        array(payload[table], table)
        for index, row in enumerate(payload[table]):
            validate_row(row, f"{table}[{index}]", **ROW_FIELDS[table])
    # Swift String equality and hashing recognize canonical equivalence for
    # opaque IDs too. Project the validated tables for relational comparisons.
    payload = payload.copy()
    for table in TABLES:
        rows = [row.copy() for row in payload[table]]
        for row in rows:
            for field in RELATIONAL_IDENTIFIER_FIELDS & row.keys():
                if row[field] is not None:
                    row[field] = identifier_key(row[field])
        payload[table] = rows
    participants, documents, assessments = payload["participants"], payload["documents"], payload["assessments"]
    pids = unique(participants, "participantPseudonym"); dids = unique(documents, "opaqueStudyDocumentID"); aids = unique(assessments, "assessmentID")
    unique(payload["samplingManifests"], "samplingStageID")
    unique(payload["retestManifests"], "retestLinkageID")
    unique(payload["deckSnapshots"], "snapshotID")
    sampling = {row["samplingStageID"]: row for row in payload["samplingManifests"]}
    retests = {row["retestLinkageID"]: row for row in payload["retestManifests"]}
    req(all(row["consentRecorded"] is True for row in participants), "consent missing")
    req(all(row["opaqueStudyDocumentID"] in dids for row in sampling.values()), "broken sampling document join")
    req(all(row["assessmentID"] in aids for row in retests.values()), "broken retest assessment join")
    doc_by_id = {row["opaqueStudyDocumentID"]: row for row in documents}
    psplit = {row["participantPseudonym"]: row["analysisSplit"] for row in participants}
    dsplit = {row["opaqueStudyDocumentID"]: row["analysisSplit"] for row in documents}
    groups = {}
    for row in documents:
        req(row["eligibleLexicalItemCount"] > 0 and row["eligibleOccurrenceMass"] > 0, "invalid document inventory count")
        group = row["nearDuplicateGroupID"]
        req(group not in groups or groups[group] == row["analysisSplit"], "near-duplicate split leakage")
        groups[group] = row["analysisSplit"]
    by_assessment = {}
    for row in assessments:
        req(row["participantPseudonym"] in pids and row["opaqueStudyDocumentID"] in dids, "broken assessment join")
        req(psplit[row["participantPseudonym"]] == dsplit[row["opaqueStudyDocumentID"]], "split leakage")
        req(0 <= row["questionCount"] <= 80, "question count")
        req(row["lookupFailureCount"] >= 0 and row["sessionOrder"] > 0, "invalid assessment count")
        for name in ("expectedCurrentCoverage", "projectedCoverage", "conservativeCoverage"): probability(row[name], name)
        by_assessment[row["assessmentID"]] = row
    prediction_keys = set()
    for row in payload["itemPredictions"]:
        req(row["assessmentID"] in aids, "broken prediction join"); probability(row["finalKnownProbability"], "prediction")
        req(row["occurrenceCount"] > 0, "occurrence count")
        doc = doc_by_id[by_assessment[row["assessmentID"]]["opaqueStudyDocumentID"]]
        req(row["inventorySnapshotID"] == doc["inventorySnapshotID"], "prediction inventory mismatch")
        key = item_key(row["assessmentID"], row["lexicalItemID"])
        req(key not in prediction_keys, "duplicate prediction")
        prediction_keys.add(key)
    for aid, assessment in by_assessment.items():
        if assessment["abandoned"]: continue
        rows = [row for row in payload["itemPredictions"] if row["assessmentID"] == aid and row["status"] != "excluded"]
        doc = doc_by_id[assessment["opaqueStudyDocumentID"]]
        req(len(rows) == doc["eligibleLexicalItemCount"] and sum(row["occurrenceCount"] for row in rows) == doc["eligibleOccurrenceMass"], "inventory denominator mismatch")
    criterion_keys = set()
    for row in payload["criterionRecords"]:
        aid = row["assessmentID"]
        req(aid in aids and row["samplingStageID"] in sampling, "broken criterion join")
        key = item_key(aid, row["lexicalItemID"])
        req(key in prediction_keys, "criterion item missing")
        req(sampling[row["samplingStageID"]]["opaqueStudyDocumentID"] == by_assessment[aid]["opaqueStudyDocumentID"], "criterion sampling document mismatch")
        req(row.get("firstRaterStatus") == row.get("secondRaterStatus") or row["status"] == "ambiguous" or row.get("adjudicatedStatus") is not None, "unadjudicated rater disagreement")
        criterion_key = (*key, row["phase"])
        req(criterion_key not in criterion_keys, "duplicate criterion")
        criterion_keys.add(criterion_key)
        probability(row["inclusionProbability"], "inclusion")
        req(row["inclusionProbability"] > 0, "zero inclusion")
        if row["status"] == "ambiguous": string(row.get("ambiguityReason"), "ambiguous reason")
        if row["status"] == "missing": string(row.get("missingnessReason"), "missing reason")
        if row["phase"] == "preReading": req(row.get("collectedBeforeReveal") is True, "post-reveal pre-reading criterion")
        if row["phase"] == "delayedRetest":
            req(row.get("retestLinkageID") in retests, "retest join")
            req(retests[row["retestLinkageID"]]["assessmentID"] == aid, "retest assessment mismatch")
    question_keys = set()
    for row in payload["questionTraces"]:
        aid = row["assessmentID"]
        req(aid in aids and row["questionOrdinal"] > 0 and row["revealedAfterResponse"] is True, "invalid question trace")
        probability(row["predictedKnownBeforeAnswer"], "question prediction")
        req(row["elapsedMilliseconds"] >= 0, "negative question duration")
        req(item_key(aid, row["lexicalItemID"]) in prediction_keys, "question item missing")
        key = (aid, row["questionOrdinal"])
        req(key not in question_keys, "duplicate question")
        question_keys.add(key)
    for row in payload["deckSnapshots"]:
        aid = row["assessmentID"]
        req(aid in aids, "broken deck join")
        doc = doc_by_id[by_assessment[aid]["opaqueStudyDocumentID"]]
        req(row["inventorySnapshotID"] == doc["inventorySnapshotID"], "deck inventory mismatch")
        for name in ("targetCoverage", "expectedCoverage", "conservativeCoverage"): probability(row[name], name)
        members = [item_key(aid, item) for item in row["selectedLexicalItemIDs"]]
        req(len(members) == len(set(members)), "duplicate deck item")
        req(all(key in prediction_keys for key in members), "deck item missing")
    for row in sampling.values():
        probability(row["minimumInclusionProbability"], "minimum inclusion probability")
        req(row["minimumInclusionProbability"] > 0 and row["maximumDesignWeight"] >= 1
            and row["weightBasedEffectiveSampleSize"] > 0 and row["expectedSelectedCardSupport"] >= 0
            and row["expectedFinalTailSupport"] >= 0, "invalid sampling design")
    for row in retests.values():
        req(row["elapsedHours"] >= 0, "negative retest duration")
    return {"schemaVersion": 2, **{table: len(payload[table]) for table in TABLES}}


def self_test_v2(payload):
    summary = validate_dataset_v2(payload)
    req(summary["assessments"] > 0, "empty rehearsal")
    mutations = []
    post_reveal = copy.deepcopy(payload)
    post_reveal["criterionRecords"][0]["collectedBeforeReveal"] = False
    mutations.append(post_reveal)
    missing_predictions = copy.deepcopy(payload)
    missing_predictions["itemPredictions"] = missing_predictions["itemPredictions"][1:]
    mutations.append(missing_predictions)
    broken_deck = copy.deepcopy(payload)
    broken_deck["deckSnapshots"][0]["selectedLexicalItemIDs"] = [{"language": "en", "lemma": "absent", "partOfSpeech": "noun"}]
    mutations.append(broken_deck)
    missing_retest = copy.deepcopy(payload)
    missing_retest["retestManifests"] = []
    mutations.append(missing_retest)
    def changed(table, index, **fields):
        mutation = copy.deepcopy(payload)
        mutation[table][index].update(fields)
        return mutation

    missing_item = {"language": "en", "lemma": "not-in-inventory", "partOfSpeech": "noun"}
    delayed_index = next(i for i, row in enumerate(payload["criterionRecords"]) if row["phase"] == "delayedRetest")
    mutations.extend([
        changed("participants", 0, consentRecorded=False),
        changed("itemPredictions", 0, inventorySnapshotID="wrong-inventory"),
        changed("criterionRecords", 0, lexicalItemID=missing_item),
        changed("criterionRecords", 0, samplingStageID=payload["samplingManifests"][1]["samplingStageID"]),
        changed("criterionRecords", delayed_index, retestLinkageID=payload["retestManifests"][1]["retestLinkageID"]),
        changed("questionTraces", 0, lexicalItemID=missing_item),
        changed("deckSnapshots", 0, inventorySnapshotID="wrong-inventory"),
        changed("criterionRecords", 0, status="invalid"),
        changed("criterionRecords", 0, secondRaterStatus="unknownOrPartial"),
        changed("criterionRecords", 0, documentText="fabricated private text"),
        changed("deckSnapshots", 0, selectedLexicalItemIDs=payload["deckSnapshots"][0]["selectedLexicalItemIDs"] * 2),
    ])
    for table in ("criterionRecords", "questionTraces", "deckSnapshots"):
        duplicate = copy.deepcopy(payload)
        duplicate[table].append(copy.deepcopy(duplicate[table][0]))
        mutations.append(duplicate)
    for mutation in mutations:
        try:
            validate_dataset_v2(mutation)
        except ValueError:
            continue
        raise AssertionError("invalid v2 study package unexpectedly passed")

    def reject(mutation, expected):
        try:
            validate_dataset_v2(mutation)
        except ValueError as error:
            if expected not in str(error):
                raise AssertionError(f"expected {expected!r}, got {error}") from error
        else:
            raise AssertionError(f"invalid v2 study package unexpectedly passed: {expected}")

    top_private = copy.deepcopy(payload)
    top_private["privateEmail"] = "fabricated@example.invalid"
    reject(top_private, "unsupported fields ['privateEmail']")
    missing_version = copy.deepcopy(payload)
    del missing_version["studyProtocolVersion"]
    reject(missing_version, "missing fields ['studyProtocolVersion']")
    blank_version = copy.deepcopy(payload)
    blank_version["rubricVersion"] = "  "
    reject(blank_version, "invalid rubricVersion")
    wrong_row = copy.deepcopy(payload)
    wrong_row["participants"][0] = []
    reject(wrong_row, "participants[0]: expected object")
    missing_field = copy.deepcopy(payload)
    del missing_field["assessments"][0]["resourceVersion"]
    reject(missing_field, "missing fields ['resourceVersion']")
    nested_item = dict(payload["itemPredictions"][0]["lexicalItemID"], privateNote="fabricated secret")
    deck_item = dict(payload["deckSnapshots"][0]["selectedLexicalItemIDs"][0], privateNote="fabricated secret")
    ambiguous_index = next(i for i, row in enumerate(payload["criterionRecords"]) if row["status"] == "ambiguous")
    missing_index = next(i for i, row in enumerate(payload["criterionRecords"]) if row["status"] == "missing")
    for mutation, expected in [
        (changed("participants", 0, privateEmail="fabricated@example.invalid"), "unsupported fields ['privateEmail']"),
        (changed("participants", 0, consentProtocolVersion=""), "consentProtocolVersion"),
        (changed("participants", 0, analysisSplit="invalid"), "analysisSplit"),
        (changed("participants", 0, l1LanguageCode=7), "l1LanguageCode"),
        (changed("documents", 0, eligibleOccurrenceMass=0), "invalid document inventory count"),
        (changed("assessments", 0, condition="invalid"), "condition"),
        (changed("assessments", 0, questionCount=True), "questionCount"),
        (changed("assessments", 0, questionCount=1.5), "questionCount"),
        (changed("assessments", 0, priorUsed=1), "priorUsed"),
        (changed("assessments", 0, lookupFailureCount=-1), "invalid assessment count"),
        (changed("assessments", 0, sessionOrder=0), "invalid assessment count"),
        (changed("itemPredictions", 0, occurrenceCount=True), "occurrenceCount"),
        (changed("itemPredictions", 0, classification="invalid"), "classification"),
        (changed("itemPredictions", 0, status="invalid"), "status"),
        (changed("itemPredictions", 0, evidence="invalid"), "evidence"),
        (changed("itemPredictions", 0, lexicalItemID=nested_item), "unsupported fields ['privateNote']"),
        (changed("itemPredictions", 0, lexicalItemID=dict(nested_item, privateNote=None)), "unsupported fields ['privateNote']"),
        (changed("itemPredictions", 0, lexicalItemID=dict(payload["itemPredictions"][0]["lexicalItemID"], partOfSpeech="invalid")), "partOfSpeech"),
        (changed("criterionRecords", ambiguous_index, ambiguityReason="  "), "ambiguous reason"),
        (changed("criterionRecords", missing_index, missingnessReason="  "), "missing reason"),
        (changed("questionTraces", 0, elapsedMilliseconds=-1), "negative question duration"),
        (changed("questionTraces", 0, elapsedMilliseconds=float("nan")), "elapsedMilliseconds"),
        (changed("questionTraces", 0, selectionType="invalid"), "selectionType"),
        (changed("deckSnapshots", 0, expectedCoverage=2), "expectedCoverage"),
        (changed("deckSnapshots", 0, role="invalid"), "role"),
        (changed("deckSnapshots", 0, selectedLexicalItemIDs=[deck_item]), "unsupported fields ['privateNote']"),
        (changed("samplingManifests", 0, seed=-1), "seed"),
        (changed("samplingManifests", 0, seed=2**64), "seed"),
        (changed("samplingManifests", 0, minimumInclusionProbability=0), "invalid sampling design"),
        (changed("samplingManifests", 0, maximumDesignWeight=float("inf")), "maximumDesignWeight"),
        (changed("samplingManifests", 0, weightBasedEffectiveSampleSize=0), "invalid sampling design"),
        (changed("samplingManifests", 0, expectedSelectedCardSupport=-1), "invalid sampling design"),
        (changed("samplingManifests", 0, expectedFinalTailSupport=float("inf")), "expectedFinalTailSupport"),
        (changed("retestManifests", 0, elapsedHours=-1), "negative retest duration"),
        (changed("retestManifests", 0, windowVersion=" "), "windowVersion"),
    ]:
        reject(mutation, expected)

    # A resolved language is normalized by Swift before the lexical join.
    alias = copy.deepcopy(payload)
    alias["criterionRecords"][0]["lexicalItemID"]["language"] = " EN "
    validate_dataset_v2(alias)
    for raw, expected in ((" DE-lAtN-de-1901 ", "de-Latn-DE-1901"),
                          ("ZH-cmn-hANS-cn", "zh-cmn-Hans-CN"),
                          ("en-001", "en-001"), ("abcd-1234", "abcd-1234"), ("\u200bEN\u200b", "en")):
        req(canonical_lexical_language(raw, "language") == expected, "language canonicalization")
    for raw in ("und", "mul", "zxx", "en_US", "en--US", "en-u-ca-gregory", "x-test", "e", "en-abcdefghi", "\x1cEN"):
        invalid = dict(payload["itemPredictions"][0]["lexicalItemID"], language=raw)
        reject(changed("itemPredictions", 0, lexicalItemID=invalid), "unresolved or unsupported language")

    equivalent = copy.deepcopy(payload)
    original_item = equivalent["itemPredictions"][0]["lexicalItemID"].copy()
    for table in ("itemPredictions", "criterionRecords", "questionTraces", "deckSnapshots"):
        for row in equivalent[table]:
            identities = row["selectedLexicalItemIDs"] if table == "deckSnapshots" else [row["lexicalItemID"]]
            for identity in identities:
                if identity == original_item:
                    if table == "itemPredictions":
                        identity.update(lemma="café", senseKey="résumé")
                    else:
                        identity.update(lemma="cafe\u0301", senseKey="re\u0301sume\u0301")
    validate_dataset_v2(equivalent)
    duplicate = copy.deepcopy(equivalent)
    duplicate_row = copy.deepcopy(duplicate["itemPredictions"][0])
    duplicate_row["lexicalItemID"].update(language=" EN ", lemma="cafe\u0301", senseKey="re\u0301sume\u0301")
    duplicate["itemPredictions"].append(duplicate_row)
    reject(duplicate, "duplicate prediction")
    for blank in ("", "  ", "\u200b"):
        invalid = dict(original_item, lemma=blank)
        reject(changed("itemPredictions", 0, lexicalItemID=invalid), "expected nonempty string")
        blank_version = copy.deepcopy(payload)
        blank_version["studyProtocolVersion"] = blank
        reject(blank_version, "expected nonempty string")
    control_version = copy.deepcopy(payload)
    control_version["studyProtocolVersion"] = "\x1c"
    validate_dataset_v2(control_version)

    # Exercise each opaque identifier domain using different equivalent
    # spellings on owning rows and references, including the optional retest.
    equivalent_ids = copy.deepcopy(payload)
    owners = {
        "participantPseudonym": "participants", "opaqueStudyDocumentID": "documents",
        "nearDuplicateGroupID": "documents", "inventorySnapshotID": "documents",
        "assessmentID": "assessments", "samplingStageID": "samplingManifests",
        "retestLinkageID": "retestManifests", "snapshotID": "deckSnapshots",
    }
    for field, owner in owners.items():
        original = equivalent_ids[owner][0][field]
        for table in TABLES:
            for row in equivalent_ids[table]:
                if row.get(field) == original:
                    row[field] = field + ("-café" if table == owner else "-cafe\u0301")
    before_validation = copy.deepcopy(equivalent_ids)
    validate_dataset_v2(equivalent_ids)
    req(equivalent_ids == before_validation, "identifier comparisons mutated the package")
    for field in ("participantPseudonym", "opaqueStudyDocumentID", "assessmentID",
                  "samplingStageID", "retestLinkageID", "snapshotID"):
        duplicate = copy.deepcopy(equivalent_ids)
        owner = owners[field]
        row = dict(duplicate[owner][0], **{field: field + "-cafe\u0301"})
        duplicate[owner].append(row)
        reject(duplicate, f"duplicate {field}")
    leakage = copy.deepcopy(payload)
    leakage["documents"][0]["nearDuplicateGroupID"] = "group-café"
    leakage["documents"][1]["nearDuplicateGroupID"] = "group-cafe\u0301"
    reject(leakage, "near-duplicate split leakage")

    # Codable supports absent and null optional values.
    optional = copy.deepcopy(payload)
    optional["participants"][0].pop("l1LanguageCode", None)
    optional["itemPredictions"][0].pop("evidence", None)
    validate_dataset_v2(optional)
    optional["participants"][0]["l1LanguageCode"] = None
    optional["itemPredictions"][0]["evidence"] = None
    validate_dataset_v2(optional)
