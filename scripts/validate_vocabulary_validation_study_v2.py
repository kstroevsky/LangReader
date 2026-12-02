"""Relational fabricated-only vocabulary study schema v2 validation."""

from __future__ import annotations

import math
import copy

TABLES = ("participants", "documents", "assessments", "itemPredictions", "criterionRecords", "questionTraces", "deckSnapshots", "samplingManifests", "retestManifests")
FORBIDDEN = {"documentID", "documentTitle", "title", "filePath", "path", "context", "rawDocumentText", "documentText", "definition", "typedMeaning", "accountID", "account", "exactTimestamp", "timestamp"}
CRITERION_STATUSES = {"known", "unknownOrPartial", "ambiguous", "missing"}
PHASES = {"preReading", "immediatePostLearning", "delayedRetest"}


def req(ok, message):
    if not ok:
        raise ValueError(f"dataset v2: {message}")


def walk(value):
    if isinstance(value, dict):
        req(not (set(value) & FORBIDDEN), f"forbidden fields {sorted(set(value) & FORBIDDEN)}")
        for child in value.values(): walk(child)
    elif isinstance(value, list):
        for child in value: walk(child)


def unique(rows, key):
    values = [row[key] for row in rows]
    req(all(isinstance(value, str) and value.strip() for value in values), f"empty {key}")
    req(len(values) == len(set(values)), f"duplicate {key}")
    return set(values)


def probability(value, name):
    req(isinstance(value, (int, float)) and not isinstance(value, bool) and math.isfinite(value) and 0 <= value <= 1, f"invalid {name}")


def item_key(assessment_id, item):
    return (assessment_id, item["language"], item["lemma"], item["partOfSpeech"], item.get("senseKey") or "")


def validate_dataset_v2(payload):
    walk(payload)
    req(payload.get("schemaVersion") == 2, "unsupported schema")
    req(payload.get("dataRole") == "fabricated-rehearsal", "not fabricated rehearsal")
    req(payload.get("realCollectionAuthorized") is False, "real collection must be false")
    req(payload.get("estimatorStatus") == "provisional-not-approved", "estimator status")
    for table in TABLES: req(isinstance(payload.get(table), list), f"missing table {table}")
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
        group = row["nearDuplicateGroupID"]
        req(group not in groups or groups[group] == row["analysisSplit"], "near-duplicate split leakage")
        groups[group] = row["analysisSplit"]
    by_assessment = {}
    for row in assessments:
        req(row["participantPseudonym"] in pids and row["opaqueStudyDocumentID"] in dids, "broken assessment join")
        req(psplit[row["participantPseudonym"]] == dsplit[row["opaqueStudyDocumentID"]], "split leakage")
        req(0 <= row["questionCount"] <= 80, "question count")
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
        req(row["phase"] in PHASES and row["status"] in CRITERION_STATUSES, "invalid criterion category")
        for field in ("firstRaterStatus", "secondRaterStatus", "adjudicatedStatus"):
            req(row.get(field) is None or row[field] in CRITERION_STATUSES, "invalid rater category")
        req(row.get("firstRaterStatus") == row.get("secondRaterStatus") or row["status"] == "ambiguous" or row.get("adjudicatedStatus") is not None, "unadjudicated rater disagreement")
        criterion_key = (*key, row["phase"])
        req(criterion_key not in criterion_keys, "duplicate criterion")
        criterion_keys.add(criterion_key)
        probability(row["inclusionProbability"], "inclusion")
        req(row["inclusionProbability"] > 0, "zero inclusion")
        if row["status"] == "ambiguous": req(bool(row.get("ambiguityReason")), "ambiguous reason")
        if row["status"] == "missing": req(bool(row.get("missingnessReason")), "missing reason")
        if row["phase"] == "preReading": req(row.get("collectedBeforeReveal") is True, "post-reveal pre-reading criterion")
        if row["phase"] == "delayedRetest":
            req(row.get("retestLinkageID") in retests, "retest join")
            req(retests[row["retestLinkageID"]]["assessmentID"] == aid, "retest assessment mismatch")
    question_keys = set()
    for row in payload["questionTraces"]:
        aid = row["assessmentID"]
        req(aid in aids and row["questionOrdinal"] > 0 and row["revealedAfterResponse"] is True, "invalid question trace")
        probability(row["predictedKnownBeforeAnswer"], "question prediction")
        req(item_key(aid, row["lexicalItemID"]) in prediction_keys, "question item missing")
        key = (aid, row["questionOrdinal"])
        req(key not in question_keys, "duplicate question")
        question_keys.add(key)
    for row in payload["deckSnapshots"]:
        aid = row["assessmentID"]
        req(aid in aids, "broken deck join")
        doc = doc_by_id[by_assessment[aid]["opaqueStudyDocumentID"]]
        req(row["inventorySnapshotID"] == doc["inventorySnapshotID"], "deck inventory mismatch")
        members = [item_key(aid, item) for item in row["selectedLexicalItemIDs"]]
        req(len(members) == len(set(members)), "duplicate deck item")
        req(all(key in prediction_keys for key in members), "deck item missing")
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
