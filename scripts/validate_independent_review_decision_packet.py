#!/usr/bin/env python3
"""Validate the blocked categorical-guardrail and independent-review packet."""

from __future__ import annotations

import argparse
import copy
import hashlib
import json
import subprocess
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
BASE = ROOT / "docs/plans/vocabulary-validation-evidence"
PRETEST = BASE / "pretest-interference-development-protocol-v3.json"
PRETEST_MD = BASE / "pretest-interference-development-protocol-v3.md"
CHECKLIST = BASE / "independent-review-decision-checklist-v1.json"
CHECKLIST_MD = BASE / "independent-review-decision-checklist-v1.md"
SOURCE_PATHS = {
    "alignmentCheckpoint": "protocol-alignment-checkpoint-2026-09-14.md",
    "pretestProtocolV2": "pretest-interference-development-protocol-v2.json",
    "repeatProtocolV2": "repeat-response-dependence-protocol-v2.json",
    "tailNomenclature": "tail-risk-nomenclature-amendment-v1.json",
}
SOURCE_REVISION = "415fe54c05a6bfb812ed5e7a981b1e3d51145617"
REVIEW_DECISIONS = (
    ("primary pretest interference", "practical known-claim equivalence margin and inferential method"),
    ("complete categorical evidence stream", "decision-relevant distributional guardrail method, margin or margins, estimator, joint uncertainty, multiplicity, and support"),
    ("baseline criterion K", "criterion acquisition protocol, misclassification/error treatment, rater uncertainty, and sensitivity analysis for conditioning on K=unknown"),
    ("production contract binding", "immutable product UI and evidence-mapping revisions used by the studies"),
    ("repeat-response operational protocol", "confirmation prompt, definition presentation, distractor count, maximum delay, and target precision/support for distinct K=unknown plus known-supporting-E1 records"),
    ("formal conditional tail severity", "choose one formal release severity endpoint: conditionalTargetShortfall or conditionalThresholdExcessSeverity"),
    ("support and governance", "sample size, clustering, missingness, consent, retention/deletion, named approvers, and approval revision"),
)


class ValidationError(ValueError):
    pass


def require(condition, message):
    if not condition:
        raise ValidationError(message)


def require_exact_keys(value, expected, message):
    require(isinstance(value, dict) and set(value) == expected, message)


def git_bytes(revision, path):
    return subprocess.check_output(["git", "show", f"{revision}:{path}"], cwd=ROOT)


def validate(pretest, checklist, pretest_md, checklist_md):
    require_exact_keys(pretest, {
        "schemaVersion", "status", "supersedesForFutureCollection", "inheritAllV2Contracts",
        "primaryEndpoint", "categoricalDistributionGuardrail", "jointDecisionRule", "requiredData",
        "actualStudyDecisionFieldsAddedByV3", "accessBoundary", "unblockRule",
    }, "pretest v3 schema changed")
    require(pretest.get("schemaVersion") == 3, "unsupported pretest v3")
    require(
        pretest.get("status") == "distribution-guardrail-required-collection-blocked",
        "pretest v3 status changed",
    )
    require(pretest["inheritAllV2Contracts"] is True, "v2 contracts not inherited")
    base = pretest["supersedesForFutureCollection"]
    require_exact_keys(base, {"path", "sha256"}, "pretest v2 source schema changed")
    require(base["path"] == str((BASE / SOURCE_PATHS["pretestProtocolV2"]).relative_to(ROOT)), "pretest v2 source path changed")
    require(
        hashlib.sha256((ROOT / base["path"]).read_bytes()).hexdigest() == base["sha256"],
        "pretest v2 checksum mismatch",
    )
    primary = pretest["primaryEndpoint"]
    require_exact_keys(primary, {"name", "formula", "role", "margin"}, "primary endpoint schema changed")
    require(primary["name"] == "firstStageKnownClaimRateDifference", "primary endpoint name changed")
    require(primary["formula"] == "Pr(known claim | criterion first) - Pr(known claim | product first)", "primary formula changed")
    require(primary["role"] == "primary equivalence endpoint", "primary role changed")
    require(primary["margin"] is None, "primary margin invented")
    guardrail = pretest["categoricalDistributionGuardrail"]
    require_exact_keys(guardrail, {
        "role", "population", "categories", "exclusionAction", "allowedMethodFamiliesForReview",
        "selectedMethod", "totalVariationFormulaIfSelected", "totalVariationMargin",
        "categorySpecificMargins", "estimator", "intervalOrJointRegion", "confidenceLevel",
        "multiplicityRelationToPrimary",
    }, "guardrail schema changed")
    require(guardrail["role"] == "decision-relevant equivalence guardrail", "guardrail demoted")
    require(guardrail["categories"] == ["I know it", "Not sure", "I don’t know"], "guardrail categories changed")
    require(guardrail["population"] == "non-exclusion first-stage product responses", "guardrail population changed")
    require(guardrail["exclusionAction"] == "Not a word/name is reported separately and is not renormalized into the knowledge-response distribution", "guardrail exclusion handling changed")
    require(guardrail["allowedMethodFamiliesForReview"] == [
        "total-variation-distance", "predeclared-category-specific-margins",
        "another-statistically-reviewed-equivalence formulation",
    ], "guardrail method families changed")
    require(guardrail["totalVariationFormulaIfSelected"] == "TV = 0.5 * sum_k |P_k(criterion first) - P_k(product first)|", "TV formula changed")
    require(guardrail["selectedMethod"] is None, "guardrail method invented")
    require(guardrail["totalVariationMargin"] is None, "TV margin invented")
    category_margins = guardrail.get("categorySpecificMargins")
    require_exact_keys(category_margins, {"I know it", "Not sure", "I don’t know"}, "category margins are incomplete or unexpected")
    require(all(value is None for value in category_margins.values()), "category margin invented")
    for key in ("estimator", "intervalOrJointRegion", "confidenceLevel", "multiplicityRelationToPrimary"):
        require(guardrail[key] is None, f"guardrail decision invented: {key}")
    decision = pretest["jointDecisionRule"]
    require_exact_keys(decision, {
        "equivalenceSupported", "primaryPassGuardrailFail", "primaryPassGuardrailInconclusive",
        "primaryFail", "guardrailMayBeDescriptiveOnly",
    }, "joint decision schema changed")
    require(decision["guardrailMayBeDescriptiveOnly"] is False, "guardrail made descriptive")
    require(decision["equivalenceSupported"] == "primary endpoint and categorical-distribution guardrail both satisfy their separately approved equivalence criteria", "joint pass rule weakened")
    for key in ("primaryPassGuardrailFail", "primaryPassGuardrailInconclusive"):
        require(decision[key] == "interference not ruled out; confirmatory collection remains blocked", f"joint block rule changed: {key}")
    require(decision["primaryFail"] == "material or inconclusive primary interference; confirmatory collection remains blocked", "primary block rule changed")
    required_data = pretest.get("requiredData")
    expected_data = {
        "completeFirstStageCategoryForEveryAssignedItem": True,
        "missingProductResponseRetained": True,
        "exclusionRetainedSeparately": True,
        "conditioningOnObservedNonmissingResponseForPrimary": False,
    }
    require_exact_keys(required_data, set(expected_data), "required data schema changed")
    require(all(required_data[key] is value for key, value in expected_data.items()), "required data policy changed")
    v3_decisions = pretest.get("actualStudyDecisionFieldsAddedByV3")
    require_exact_keys(v3_decisions, {
        "categoricalGuardrailConfidenceLevel", "categoricalGuardrailEstimator",
        "categoricalGuardrailIntervalOrJointRegion", "categoricalGuardrailMarginOrMargins",
        "categoricalGuardrailMethod", "distributionalMinimumCellSupport",
        "primaryGuardrailMultiplicityRule",
    }, "v3 study decision fields are incomplete or unexpected")
    require(all(value is None for value in v3_decisions.values()), "v3 study decision filled")
    pretest_boundary = pretest.get("accessBoundary")
    require_exact_keys(pretest_boundary, {
        "confirmatoryCollectionAuthorized", "developmentConfirmationAccessAuthorized",
        "productionChangeAuthorized", "realParticipantCollectionAuthorized",
        "releaseHoldoutAccessAuthorized",
    }, "v3 access boundary is incomplete or unexpected")
    require(all(value is False for value in pretest_boundary.values()), "v3 access boundary relaxed")
    require(pretest["unblockRule"] == "independent statistical review must select and freeze the primary margin and a decision-relevant categorical-distribution equivalence guardrail, including estimator, uncertainty, multiplicity, and support, before real developmental collection", "v3 unblock rule changed")

    require_exact_keys(checklist, {
        "schemaVersion", "status", "sourceRevision", "lockedInputs", "decisions", "authorization",
        "completionRule",
    }, "checklist schema changed")
    require(checklist.get("schemaVersion") == 1, "unsupported checklist")
    require(
        checklist.get("status") == "ready-for-independent-review-decisions-unapproved",
        "checklist status changed",
    )
    revision = checklist["sourceRevision"]
    require(revision == SOURCE_REVISION, "review source revision changed")
    locked_inputs = checklist.get("lockedInputs")
    require_exact_keys(locked_inputs, set(SOURCE_PATHS), "review source locks are incomplete or unexpected")
    for key, filename in SOURCE_PATHS.items():
        source = locked_inputs[key]
        require_exact_keys(source, {"path", "sha256"}, "review source lock schema changed")
        require(source["path"] == str((BASE / filename).relative_to(ROOT)), f"review source path changed: {key}")
        require(
            hashlib.sha256(git_bytes(revision, source["path"])).hexdigest()
            == source["sha256"],
            f"checklist source lock mismatch: {source['path']}",
        )
    require(base == locked_inputs["pretestProtocolV2"], "pretest v2 source locks disagree")
    decisions = checklist["decisions"]
    require(isinstance(decisions, list) and len(decisions) == len(REVIEW_DECISIONS), "review decision count changed")
    for index, item in enumerate(decisions, start=1):
        expected_id = f"REVIEW-{index:03d}"
        expected_keys = {"id", "topic", "requiredDecision", "value"}
        if expected_id == "REVIEW-006":
            expected_keys.add("identity")
        require_exact_keys(item, expected_keys, f"review decision schema changed: {expected_id}")
        require(item["id"] == expected_id, "review IDs changed")
        require((item["topic"], item["requiredDecision"]) == REVIEW_DECISIONS[index - 1], f"review decision wording changed: {expected_id}")
    require(all(item["value"] is None for item in decisions), "review decision silently filled")
    severity = next(item for item in decisions if item["id"] == "REVIEW-006")
    require(
        severity["identity"]
        == "conditionalTargetShortfall = (0.98 - c_severe) + conditionalThresholdExcessSeverity when c_severe < 0.98",
        "tail severity identity changed",
    )
    authorization = checklist.get("authorization")
    require_exact_keys(authorization, {
        "confirmatoryCollectionAuthorized", "developmentConfirmationAccessAuthorized",
        "independentReviewCompleted", "productionChangeAuthorized",
        "realDevelopmentalCollectionAuthorized", "releaseHoldoutAccessAuthorized",
    }, "review authorization is incomplete or unexpected")
    require(all(value is False for value in authorization.values()), "review authorization overclaimed")
    require(checklist.get("completionRule") == "every decision value must be supplied in a separately versioned approved review record; this checklist is not itself approval", "review completion rule changed")

    for markdown, anchors in (
        (pretest_md, ("equivalence of the `I know it` rate alone is insufficient", "decision-relevant equivalence guardrail", "guardrail cannot be downgraded")),
        (checklist_md, ("misclassification/error treatment", "one formal conditional tail-severity endpoint", "Every decision value remains null")),
    ):
        for anchor in anchors:
            require(anchor in markdown, f"review markdown missing anchor: {anchor}")


def self_test(pretest, checklist, pretest_md, checklist_md):
    validate(pretest, checklist, pretest_md, checklist_md)
    documents = (pretest, checklist)

    def reject(document_index, path, replacement, expected_message):
        changed = copy.deepcopy(documents[document_index])
        target = changed
        for key in path[:-1]:
            target = target[key]
        target[path[-1]] = replacement
        inputs = list(documents)
        inputs[document_index] = changed
        try:
            validate(*inputs, pretest_md, checklist_md)
        except ValidationError as error:
            if str(error) != expected_message:
                raise AssertionError((path, expected_message, str(error))) from error
        else:
            raise AssertionError(f"invalid independent-review packet unexpectedly passed: {path}")

    for document_index, path, invalid_value, schema_message, value_message in (
        (0, ("categoricalDistributionGuardrail", "categorySpecificMargins"), 0,
         "category margins are incomplete or unexpected", "category margin invented"),
        (0, ("actualStudyDecisionFieldsAddedByV3",), False,
         "v3 study decision fields are incomplete or unexpected", "v3 study decision filled"),
        (0, ("accessBoundary",), 0,
         "v3 access boundary is incomplete or unexpected", "v3 access boundary relaxed"),
        (1, ("lockedInputs",), None,
         "review source locks are incomplete or unexpected", "review source lock schema changed"),
        (1, ("authorization",), 0,
         "review authorization is incomplete or unexpected", "review authorization overclaimed"),
    ):
        original = documents[document_index]
        for key in path:
            original = original[key]
        for replacement in ({}, None, [], {**original, "unexpectedField": invalid_value}):
            reject(document_index, path, replacement, schema_message)
        for key in original:
            reject(document_index, path, {k: v for k, v in original.items() if k != key}, schema_message)
            reject(document_index, path, {**original, key: invalid_value}, value_message)

    reject(0, ("jointDecisionRule", "guardrailMayBeDescriptiveOnly"), True, "guardrail made descriptive")
    reject(0, ("categoricalDistributionGuardrail", "selectedMethod"), "total-variation-distance", "guardrail method invented")
    reject(0, ("primaryEndpoint", "formula"), "Pr(known claim | product first)", "primary formula changed")
    reject(0, ("jointDecisionRule", "equivalenceSupported"), "both satisfy or primary passes", "joint pass rule weakened")
    reject(0, ("jointDecisionRule", "primaryPassGuardrailInconclusive"), "collection allowed", "joint block rule changed: primaryPassGuardrailInconclusive")
    reject(0, ("requiredData", "conditioningOnObservedNonmissingResponseForPrimary"), True, "required data policy changed")
    reject(0, ("unblockRule",), "collection allowed", "v3 unblock rule changed")
    reject(1, ("authorization", "independentReviewCompleted"), True, "review authorization overclaimed")
    reject(1, ("sourceRevision",), "HEAD", "review source revision changed")
    reject(1, ("lockedInputs", "repeatProtocolV2"), checklist["lockedInputs"]["pretestProtocolV2"], "review source path changed: repeatProtocolV2")
    reject(1, ("lockedInputs", "alignmentCheckpoint"), {"path": checklist["lockedInputs"]["alignmentCheckpoint"]["path"]}, "review source lock schema changed")
    reject(1, ("lockedInputs", "repeatProtocolV2", "sha256"), "0" * 64, f"checklist source lock mismatch: {checklist['lockedInputs']['repeatProtocolV2']['path']}")
    reject(1, ("decisions",), [], "review decision count changed")
    reject(1, ("decisions", 0), {}, "review decision schema changed: REVIEW-001")
    reject(1, ("decisions", 5), {k: v for k, v in checklist["decisions"][5].items() if k != "identity"}, "review decision schema changed: REVIEW-006")
    reject(1, ("decisions", 0, "value"), "approved", "review decision silently filled")
    for index in range(len(REVIEW_DECISIONS)):
        reject(1, ("decisions", index, "requiredDecision"), "optional descriptive review", f"review decision wording changed: REVIEW-{index + 1:03d}")
    reject(1, ("completionRule",), "this checklist is approval", "review completion rule changed")


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--self-test", action="store_true")
    args = parser.parse_args()
    pretest = json.loads(PRETEST.read_text())
    checklist = json.loads(CHECKLIST.read_text())
    if args.self_test:
        self_test(pretest, checklist, PRETEST_MD.read_text(), CHECKLIST_MD.read_text())
        print("vocabulary independent-review decision packet self-test passed")
    else:
        validate(pretest, checklist, PRETEST_MD.read_text(), CHECKLIST_MD.read_text())
        print("vocabulary independent-review decision packet valid")


if __name__ == "__main__":
    main()
