#!/usr/bin/env python3
"""Synthetic signed EN/DE qualification, operator budget freeze and recovery tests."""
from __future__ import annotations

import hashlib
import json
import io
import os
import stat
import sys
import tempfile
from concurrent.futures import ThreadPoolExecutor
from contextlib import redirect_stdout
from pathlib import Path
from unittest.mock import patch
from urllib.error import HTTPError
from urllib.request import Request, urlopen

import serve_representative_book_probability_audit as server
import build_representative_book_reference as reference_builder
from analyze_representative_book_probability_audit import evaluate, precision_preflight, validate_sealed_analysis_inputs
from build_representative_book_development_audit_inventory import build_inventory
from test_representative_book_probability_audit import make_frame, make_reference
from test_representative_book_development_calibration_preparation import expect_invalid
import validate_vocabulary_development_confirmation_reservation_v19 as reservation_v19
from freeze_representative_book_experiment import (
    build_probability_audit_label_output_seal,
)
from representative_book_probability_audit_contract import (
    AUDIT_HARNESS_FILES, DEVELOPMENT_REGENERATION_INPUTS, development_producer_binding, digest,
    read_development_source_bundles, sha,
    validate_development_regeneration_selection,
)
from run_representative_book_checkpoint_exports import (
    AUDIT_MODE_BINDINGS, CHECKPOINTS, CONFIRMATORY_ANALYSIS_RULES, CONFIRMATORY_RESERVATION_INVENTORY,
    checkpoint_harness_paths, harness_sha256,
)
from test_representative_book_development_audit_inventory import write_json
from test_representative_book_development_audit_preflight import request, running
from test_representative_book_development_calibration_authorization import (
    generate_key_pair,
    signed_artifacts, sign,
)
from test_representative_book_development_calibration_preparation import setup



def synthetic_configurations(base: Path) -> dict:
    configurations = {}
    for language in ("en", "de"):
        model_dir = base / f"models-{language}"
        model_dir.mkdir()
        model = model_dir / "tokenize.pt"
        model.write_bytes(b"synthetic model")
        resources = model_dir / "resources.json"
        resources.write_bytes(b"synthetic resources")
        configurations[language] = {
            "schemaVersion": 1, "language": language,
            "pipeline": ["tokenize", "mwt", "pos", "lemma"],
            "pipelineVersion": reference_builder.REFERENCE_PIPELINE_VERSION,
            "contextPolicy": reference_builder.REFERENCE_CONTEXT_POLICY,
            "normalizationPolicy": reference_builder.REFERENCE_NORMALIZATION_POLICY,
            "alignmentPolicy": reference_builder.REFERENCE_ALIGNMENT_POLICY,
            "device": "cpu", "downloadMethod": "none",
            "resourcesSHA256": sha(resources),
            "modelFilesSHA256": digest({"tokenize.pt": sha(model)}),
            "mappingPolicySHA256": digest(reference_builder.UPOS),
            "modelDirectory": str(model_dir), "package": "synthetic",
            "stanzaVersion": "synthetic-stanza",
            "assetProvenance": {"license": "synthetic", "trainingTreebanks": ["synthetic"],
                                "publicGoldOverlapStatus": "notUsedForBookClaims"},
        }
    return configurations


def exercise_probability_admission(root, package, repo, frame, design, configurations,
                                   bundles, certificate, binding, private_key, calibration, operator,
                                   prepare_fidelity_review):
    """Use real package validators and signatures on synthetic producer outputs."""
    reference = make_reference(frame)
    reference.pop("referenceOutputSHA256")
    reference["configurations"] = {
        language: reference_builder.configuration_record(config)
        for language, config in configurations.items()
    }
    reference["developmentProducerBinding"] = binding
    reference["referenceOutputSHA256"] = digest(reference)
    write_json(package / "machine-reference.json", reference)
    runs = []
    outputs = []
    for doc in frame["documents"]:
        for mode, (checkpoint, language_mode) in AUDIT_MODE_BINDINGS.items():
            row = {"documentID": doc["documentID"], "mode": mode, "sourceSHA256": doc["sourceSHA256"]}
            if doc["disposition"] != "eligible":
                row.update(status=doc["disposition"], reason="synthetic unavailable source")
            else:
                bundle = json.loads(Path(bundles[doc["documentID"]]).read_bytes())
                language = bundle["languageCode"]
                decision = {"mode": language_mode, "requestedLanguage": language,
                            "status": "resolved", "routedLanguage": language}
                if language_mode == "automatic":
                    decision["detectedLanguage"] = language
                output = {
                    "schemaVersion": 2, "checkpoint": {"id": checkpoint, "revision": CHECKPOINTS[checkpoint]},
                    "languageMode": language_mode, "languageDecision": decision, "executionStatus": "completed",
                    **{key: bundle[key] for key in ("sourceSHA256", "annotationSHA256",
                        "candidateSelectionPolicyVersion", "sampledTextSHA256", "sampledUnitNumbers")},
                    "sourceUnitKind": "page" if doc["sourceFormat"] == "pdf" else "chapter",
                    "environment": {**{key: "synthetic" for key in ("osVersion", "osBuildVersion",
                        "machineArchitecture", "xcodeVersion", "swiftVersion", "naturalLanguageRuntime",
                        "languageSelectionMode", "dictionaryAttestationState")},
                        "experimentHarnessSHA256": certificate["checkpointExportHarnessSHA256"][checkpoint]},
                    "records": [], "splitEvents": [],
                    "splitEventCapability": "unavailableHistoricalBaseline" if checkpoint == "A"
                    else "actualReconcilerEvents",
                }
                path = write_json(package / f"{doc['documentID']}-{mode}.json", output)
                outputs.append(path)
                row.update(status="validOutput", outputPath=str(path), outputSHA256=sha(path))
            runs.append(row)
    manifest = {"schemaVersion": 1, "evidenceRoute": "probabilityAudit", "artifactKind": "scheduledRunManifest",
                "frameSHA256": frame["frameSHA256"], "role": "development",
                "developmentProducerBinding": binding, "runs": runs}
    manifest["scheduledRunManifestSHA256"] = digest(manifest)
    write_json(package / "scheduled-run-manifest.json", manifest)
    write_json(package / "precision-preflight.json", precision_preflight(frame, design))
    costs = write_json(package / "resource-costs.json", {
        "schemaVersion": 1, "scope": "development-machine-only-probability-audit",
        "measurements": {"sourceFrameGenerationWallSeconds": 1.25}, "notes": ["Synthetic fixture."],
    })
    inventory = build_inventory(package, repo)
    assert inventory["gaps"] == ["independentProducerFidelityIntegritySignoffMissing"], inventory["gaps"]
    review_status, review = prepare_fidelity_review()
    assert review_status == 200, review
    assert review["stage"] == "fidelityReviewPrepared"
    assert prepare_fidelity_review() == (review_status, review)
    assert review["currentGaps"] == ["independentProducerFidelityIntegritySignoffMissing"]
    assert review["releaseEvidenceAuthorized"] is False
    review_path = Path(review["reviewPackagePath"])
    review_package = json.loads(review_path.read_bytes())
    assert review_package["reviewPackageSHA256"] == review["reviewPackageSHA256"]
    assert review_package["requiredSignoffBindings"] == review["requiredSignoffBindings"]
    assert review_package["independentVerifierID"] == calibration["independentVerifierID"]
    assert review_package["releaseEvidenceAuthorized"] is False
    assert review_package["feasibility"]["humanGoldUsed"] is False
    assert {row["documentID"] for row in review_package["documentIdentity"]} == {
        row["documentID"] for row in frame["documents"]
    }
    assert all("utf16SpanIdentitySHA256" in row for row in review_package["documentIdentity"])
    combined_harness = review_package["currentHarnessFiles"]["combined"]
    assert combined_harness["aggregateSHA256"] == certificate["harnessSHA256"]
    assert combined_harness["matchesHistoricalProducer"] is True
    assert [row["relativePath"] for row in combined_harness["files"]] == list(AUDIT_HARNESS_FILES)
    assert all(Path(row["path"]).is_file() and sha(Path(row["path"])) == row["sha256"]
               for row in combined_harness["files"])
    for checkpoint in ("A", "B", "C"):
        harness = review_package["currentHarnessFiles"]["checkpointExports"][checkpoint]
        assert harness["aggregateSHA256"] == harness_sha256(repo, checkpoint)
        assert harness["aggregateSHA256"] == certificate["checkpointExportHarnessSHA256"][checkpoint]
        assert harness["matchesHistoricalProducer"] is True
        assert [row["relativePath"] for row in harness["files"]] == [
            path.relative_to(repo).as_posix() for path in checkpoint_harness_paths(repo, checkpoint)
        ]
        assert all(Path(row["path"]).is_file() and sha(Path(row["path"])) == row["sha256"]
                   for row in harness["files"])
    for language, config in configurations.items():
        resources = review_package["referenceResourceFiles"][language]
        model_root = Path(config["modelDirectory"]).resolve()
        assert Path(resources["modelDirectory"]) == model_root
        assert Path(resources["resources"]["path"]) == model_root / "resources.json"
        assert resources["resources"]["sha256"] == config["resourcesSHA256"]
        assert resources["modelFiles"] == [{
            "relativePath": "tokenize.pt",
            "path": str((model_root / "tokenize.pt").resolve()),
            "sha256": sha(model_root / "tokenize.pt"),
        }]
    assert stat.S_IMODE(review_path.stat().st_mode) == 0o600
    operator_actor = server.development_actor_session(root, operator)
    assert operator_actor is not None and operator_actor["role"] == "operator"
    assert server.development_probability_readiness(root, operator_actor)["stage"] == "probabilityAdmissionRequired"
    stale_inputs = [
        package / "scheduled-run-manifest.json",
        outputs[0],
        package / "machine-reference.json",
        Path(next(iter(bundles.values()))),
        package / "pre-output-certificate.json",
        package / "precision-preflight.json",
    ]
    for stale_path in stale_inputs:
        original = stale_path.read_bytes()
        stale_path.write_bytes(original + b" ")
        stale = server.development_probability_readiness(root, operator_actor)
        assert stale["stage"] in {"regenerationInvalid", "fidelityReviewInvalid"}, (stale_path, stale)
        stale_path.write_bytes(original)
        assert server.development_probability_readiness(root, operator_actor)["stage"] == "probabilityAdmissionRequired"
    os.chmod(review_path, 0o644)
    assert server.development_probability_readiness(root, operator_actor)["stage"] == "fidelityReviewInvalid"
    os.chmod(review_path, 0o600)
    assert server.development_probability_readiness(root, operator_actor)["stage"] == "probabilityAdmissionRequired"
    review_alias = review_path.with_name("fidelity-integrity-review-package-hardlink.json")
    os.link(review_path, review_alias)
    try:
        assert server.development_probability_readiness(root, operator_actor)["stage"] == "fidelityReviewInvalid"
    finally:
        review_alias.unlink()
    assert server.development_probability_readiness(root, operator_actor)["stage"] == "probabilityAdmissionRequired"
    owner = write_json(package / "fidelity.json", {"conclusion": "synthetic pass"})
    verifier = write_json(package / "verification.json", {"conclusion": "synthetic checked"})
    fidelity = {
        "schemaVersion": 1, "artifactKind": "developmentFidelityIntegritySignoff",
        "role": "development", "sampledScope": "sampledTextAndIndex",
        "fidelityDecision": "passed", "integrityDecision": "passed",
        **review_package["requiredSignoffBindings"],
        "validationOwnerID": "synthetic-owner", "independentVerifierID": calibration["independentVerifierID"],
        "validationEvidencePath": str(owner), "validationEvidenceSHA256": sha(owner),
        "independentVerificationEvidencePath": str(verifier), "independentVerificationEvidenceSHA256": sha(verifier),
    }
    signoff, fidelity_signature = package / "signoff.json", package / "signoff.sig"
    sign(fidelity, signoff, fidelity_signature, private_key)
    proposal = server.development_probability_proposal(root, signoff, fidelity_signature)
    cli = ["audit", "--development-preflight-root", str(root),
           "--development-fidelity-signoff", str(signoff),
           "--development-fidelity-signature", str(fidelity_signature)]
    output = io.StringIO()
    with patch.object(sys, "argv", cli + ["--export-development-probability-proposal"]), redirect_stdout(output):
        assert server.main() == 0
    assert json.loads(output.getvalue()) == proposal
    assert len(proposal["qualifiedStaff"]) == 6
    assert proposal["feasibility"]["humanGoldUsed"] is False
    assignments = [
        {"actorID": "synthetic-English-reviewer" if language == "en" else "synthetic-German-reviewer",
         "language": language, "role": "first"} for language in ("en", "de")
    ] + [
        {"actorID": f"synthetic-{language}-{role}", "language": language, "role": role}
        for language in ("en", "de") for role in ("second", "adjudicator")
    ]
    staffing = root / "staffing.txt"
    staffing.write_text("synthetic staffing and availability", encoding="utf-8")
    approval = {
        "schemaVersion": 1, "artifactKind": "developmentProbabilityAuthorization",
        "role": "development", "action": "humanProbabilityReview", "decision": "approved",
        **{key: proposal[key] for key in ("proposalSHA256", "operatorID", "independentVerifierID", "validationOwnerID")},
        "distinctPeopleAndAvailabilityAttested": True, "assignments": assignments,
        "staffingEvidencePath": str(staffing), "staffingEvidenceSHA256": sha(staffing),
    }
    authorization, signature = root / "probability-authorization.json", root / "probability-authorization.sig"
    sign(approval, authorization, signature, private_key)
    args = (root, signoff, fidelity_signature, authorization, signature)
    admission = server.admit_development_probability(*args)
    output = io.StringIO()
    with patch.object(sys, "argv", cli + ["--admit-development-probability",
                      "--probability-authorization", str(authorization),
                      "--probability-signature", str(signature)]), redirect_stdout(output):
        assert server.main() == 0
    assert admission["admissionSHA256"] in output.getvalue()
    assert server.current_development_probability_admission(root) == admission
    session_args = ["audit", "--development-preflight-root", str(root),
                    "--issue-development-probability-actor-session", "--actor-id", assignments[0]["actorID"],
                    "--actor-role", "first", "--actor-language", "en"]
    with patch.object(sys, "argv", session_args), redirect_stdout(io.StringIO()) as output:
        assert server.main() == 0
    probability_token = output.getvalue().strip().split("#session=")[1]
    actor = server.development_probability_actor_session(root, probability_token)
    assert actor == {**assignments[0], "expiresAtEpoch": actor["expiresAtEpoch"]}
    assert server.development_actor_session(root, probability_token) is None
    schedule = package / "scheduled-run-manifest.json"
    original_schedule = schedule.read_bytes()
    changed_schedule = json.loads(original_schedule)
    changed_schedule["runs"] = list(reversed(changed_schedule["runs"]))
    changed_schedule["scheduledRunManifestSHA256"] = digest({
        key: value for key, value in changed_schedule.items() if key != "scheduledRunManifestSHA256"
    })
    write_json(schedule, changed_schedule)
    expect_invalid(lambda: server.current_development_probability_admission(root), "scheduledRunManifestSHA256")
    expect_invalid(
        lambda: server.development_probability_actor_session(root, probability_token),
        "scheduledRunManifestSHA256",
    )
    schedule.write_bytes(original_schedule)
    assert server.current_development_probability_admission(root) == admission
    for path in (outputs[0], costs, package / "machine-reference.json", package / "bundle-index.json"):
        original = path.read_bytes()
        path.write_bytes(original + b" ")
        expect_invalid(lambda: server.current_development_probability_admission(root), "")
        expect_invalid(lambda: server.development_probability_actor_session(root, probability_token), "")
        path.write_bytes(original)
        assert server.current_development_probability_admission(root) == admission

    # Synthetic HTTP integration only. The production HTTP queue remains closed.
    handler = server.configured_review_handler(private_root=root, campaign_enabled=True)
    assert handler.development_probability_enabled is True

    def http(operation, token=probability_token, body=None, **extra_headers):
        headers = {"Authorization": f"Bearer {token}", "Content-Type": "application/json",
                   "X-Development-Action": handler.development_action_token, **extra_headers}
        with running(handler) as base:
            status, _, raw = request(base, "/api/development-probability/" + operation,
                                     method="GET" if body is None else "POST",
                                     body=None if body is None else json.dumps(body).encode(), headers=headers)
        return status, json.loads(raw)

    def ok(operation, token=probability_token, body=None):
        status, result = http(operation, token, body)
        assert status == 200, (operation, status, result)
        return result

    def mutate(operation, body, token=probability_token):
        return server._development_first_pass_mutation(root, token, operation, body)

    second = server.issue_development_probability_actor_session(root, "synthetic-en-second", "second", "en")
    german = server.issue_development_probability_actor_session(root, "synthetic-German-reviewer", "first", "de")
    early_adjudicator = server.issue_development_probability_actor_session(
        root, "synthetic-en-adjudicator", "adjudicator", "en",
    )
    expect_invalid(lambda: server._development_adjudication_mutation(root, early_adjudicator, "claim", {}),
                   "requires guarded first-pass closure")
    expect_invalid(lambda: mutate("claim", {}, second), "first reviewer session")
    expect_invalid(lambda: server._development_second_review_mutation(root, second, "claim", {}),
                   "requires guarded first-pass closure")
    expect_invalid(lambda: mutate("claim", {}, "x" * 43), "first reviewer session")
    expect_invalid(lambda: mutate("claim", {"reviewerID": "another"}), "request fields")
    original_costs = costs.read_bytes()
    costs.write_bytes(original_costs + b" ")
    expect_invalid(lambda: mutate("claim", {}), "")
    costs.write_bytes(original_costs)
    def close(token=operator):
        return server._development_first_pass_closure(root, token)

    def terminal(token=operator):
        return server._development_terminal_snapshot(root, token)

    def seal_review(token=operator):
        return server._development_label_output_seal(root, token)

    def publish_report(token=operator):
        return server._development_sealed_report(root, token)

    for token in (probability_token, second, "x" * 43):
        expect_invalid(lambda: close(token), "signed operator session")
        expect_invalid(lambda: terminal(token), "signed operator session")
        expect_invalid(lambda: seal_review(token), "signed operator session")
        expect_invalid(lambda: publish_report(token), "signed operator session")
    expect_invalid(terminal, "requires guarded first-pass closure")
    expect_invalid(seal_review, "requires a terminal review snapshot")
    expect_invalid(publish_report, "requires a terminal review snapshot")
    expect_invalid(close, "queue can still accept")
    initial_status = ok("status")
    assert initial_status["stage"] == "firstReview" and initial_status["probabilityQueueOpen"]
    assert not ok("status", second)["probabilityQueueOpen"]
    assert http("claim", body={}, Origin="http://example.invalid")[0] == 403
    assert http("claim", body={}, **{"X-Development-Action": "wrong"})[0] == 403
    assert http("claim", body={"reviewerID": "another"})[0] == 422
    assert http("close-first-pass", body={})[0] == 422
    claim = ok("claim", body={})
    expect_invalid(close, "active assignments")
    item = claim["item"]
    assert item["language"] == "en"
    assert item["contextUtf16Length"] == item["utf16Length"]
    assert set(item) == {"itemID", "language", "surface", "context", "contextFingerprint", "sourceUnitNumber",
                         "sampledUnitIndex", "utf16Location", "utf16Length", "contextUtf16Location", "contextUtf16Length"}
    assignment = {"assignmentID": claim["assignmentID"]}
    assert mutate("claim", {})["assignmentID"] == claim["assignmentID"]
    expect_invalid(lambda: mutate("renew", assignment, german), "signed scope")
    assert ok("renew", body=assignment)["assignmentID"] == claim["assignmentID"]
    assert ok("pause", body=assignment) == {"paused": True}
    expect_invalid(lambda: mutate("renew", assignment), "stale or expired")
    replacement = mutate("claim", {})
    assert replacement["item"] == item and replacement["assignmentID"] != claim["assignmentID"]
    answer = {"assignmentID": replacement["assignmentID"], "itemID": item["itemID"],
              "action": "cannotJudge", "reason": "Synthetic uncertainty"}
    expect_invalid(lambda: mutate("submit", {**answer, "pass": "second"}), "request fields")
    with patch.object(server.os, "fsync", side_effect=OSError("synthetic probability response fsync failure")):
        status, failed = http("submit", body=answer)
    assert status == 422 and not failed.get("accepted", False)
    assert len(server.read_jsonl(server.development_campaign_dir(root) / "frozen-review-state" /
                                 "submissions.jsonl")) == 1
    accepted = ok("submit", body=answer)
    assert accepted["accepted"] and accepted["replayed"]
    assert mutate("submit", answer) == {**accepted, "replayed": True}
    expect_invalid(lambda: mutate("submit", {**answer, "reason": "Changed"}), "immutable")
    state = server.development_campaign_dir(root) / "frozen-review-state"
    submissions_path = state / "submissions.jsonl"
    valid_submissions = submissions_path.read_bytes()
    damaged_submissions = valid_submissions + b'{"partial"'
    submissions_path.write_bytes(damaged_submissions)
    status, blocked = http("submit", body=answer)
    assert status == 422 and blocked["journalRecovery"] == {
        "status": "operatorRecoveryRequired",
        "journalName": "submissions.jsonl",
        "reason": "incompleteFinalRecord",
        "validatedPrefix": {
            "byteCount": len(valid_submissions),
            "recordCount": 1,
            "sha256": hashlib.sha256(valid_submissions).hexdigest(),
        },
        "originalByteCount": len(damaged_submissions),
        "originalSHA256": hashlib.sha256(damaged_submissions).hexdigest(),
    }
    assert submissions_path.read_bytes() == damaged_submissions
    submissions_path.write_bytes(valid_submissions)
    assert not server._first_pass_assignments(state)[1]
    assert mutate("claim", {})["item"] is None
    expect_invalid(close, "queue can still accept")
    original = submissions_path.read_bytes()
    submissions_path.write_bytes(original + original)
    expect_invalid(close, "invalid first-pass submission roster")
    submissions_path.write_bytes(original)
    journal_path = state / "first-pass-assignments.jsonl"
    journal = journal_path.read_bytes()
    rows = server.read_jsonl(journal_path)
    rows[0]["reviewerID"] = "synthetic-en-second"
    journal_path.write_text("".join(json.dumps(row) + "\n" for row in rows), encoding="utf-8")
    expect_invalid(lambda: mutate("claim", {}, german), "signed scope")
    assert journal_path.read_bytes() != journal
    journal_path.write_bytes(journal)
    other = mutate("claim", {}, german)
    assert other["item"]["language"] == "de"
    mutate("submit", {"assignmentID": other["assignmentID"], "itemID": other["item"]["itemID"],
                      "action": "approve", "lemma": "word", "pos": "noun"}, german)
    roster_path = state / "first-pass-roster-seal.json"
    closure_path = state / "first-pass-closure.json"
    expected = server.first_pass_roster_seal(design, [item["itemID"], other["item"]["itemID"]])
    server.immutable_private_json(roster_path, expected)
    expect_invalid(close, "lacks guarded closure")
    roster_path.unlink()
    publish = server.immutable_private_json

    def interrupt(path, value):
        if path == roster_path:
            raise OSError("synthetic roster publication interruption")
        publish(path, value)

    with patch.object(server, "immutable_private_json", side_effect=interrupt):
        try:
            close()
        except OSError as error:
            assert "synthetic roster publication interruption" in str(error)
        else:
            raise AssertionError("expected closure interruption")
    assert closure_path.is_file() and not roster_path.exists()
    expect_invalid(lambda: mutate("claim", {}), "requires operator recovery")
    assert ok("close-first-pass", operator, {}) == {"stage": "firstPassClosed", "releaseEvidenceAuthorized": False}
    receipt = close()
    assert receipt["reason"] == "queueExhausted" and receipt["unsubmittedItemIDs"] == []
    assert receipt["firstPassRosterSeal"] == expected
    assert json.loads(roster_path.read_bytes()) == expected
    assert close() == receipt
    expect_invalid(lambda: mutate("claim", {}), "roster is sealed")
    assert mutate("submit", answer) == {**accepted, "replayed": True}
    original = roster_path.read_bytes()
    tampered = {**expected, "secondReviewItemIDs": []}
    roster_path.write_text(json.dumps(tampered), encoding="utf-8")
    expect_invalid(close, "roster differs from guarded closure")
    roster_path.write_bytes(original)
    original = closure_path.read_bytes()
    closure_path.write_text(json.dumps({**receipt, "reason": "personTimeCapReached"}), encoding="utf-8")
    expect_invalid(close, "closure differs from recorded evidence")
    closure_path.write_bytes(original)
    assert close() == receipt

    selected_id = expected["secondReviewItemIDs"][0]
    selected_language = server.item_index(frame)[selected_id][0]["language"]
    selected_reviewer = f"synthetic-{selected_language}-second"
    selected_token = server.issue_development_probability_actor_session(root, selected_reviewer,
                                                                        "second", selected_language)
    other_language = "de" if selected_language == "en" else "en"
    other_token = server.issue_development_probability_actor_session(
        root, f"synthetic-{other_language}-second", "second", other_language,
    )

    def review(operation, body, token=selected_token):
        return server._development_second_review_mutation(root, token, operation, body)

    expect_invalid(terminal, "remaining independent reviews")
    expect_invalid(lambda: review("claim", {}, probability_token), "second reviewer session")
    expect_invalid(lambda: review("claim", {}, "x" * 43), "second reviewer session")
    assert review("claim", {}, other_token)["item"] is None
    first_bytes = journal_path.read_bytes()
    assert ok("status", selected_token)["stage"] == "independentReview"
    independent = ok("claim", selected_token, {})
    assert "firstAnswer" not in independent and "secondAnswer" not in independent
    expect_invalid(terminal, "active assignments")
    assert independent["item"]["itemID"] == selected_id
    assert set(independent["item"]) == set(item)
    scope = {"assignmentID": independent["assignmentID"]}
    assert review("claim", {})["assignmentID"] == independent["assignmentID"]
    expect_invalid(lambda: review("renew", scope, other_token), "signed scope")
    assert review("renew", scope)["assignmentID"] == independent["assignmentID"]
    assert review("pause", scope) == {"paused": True}
    expect_invalid(lambda: review("renew", scope), "stale or expired")
    independent = review("claim", {})
    assert independent["assignmentID"] != scope["assignmentID"]
    adjudicator_token = server.issue_development_probability_actor_session(
        root, f"synthetic-{selected_language}-adjudicator", "adjudicator", selected_language,
    )
    other_adjudicator = server.issue_development_probability_actor_session(
        root, f"synthetic-{other_language}-adjudicator", "adjudicator", other_language,
    )

    def adjudicate(operation, body, token=adjudicator_token):
        return server._development_adjudication_mutation(root, token, operation, body)

    expect_invalid(lambda: adjudicate("claim", {}), "requires completed independent review")
    expect_invalid(lambda: adjudicate("claim", {}, selected_token), "adjudicator reviewer session")
    expect_invalid(lambda: adjudicate("claim", {}, "x" * 43), "adjudicator reviewer session")
    selected_response = {"assignmentID": independent["assignmentID"], "itemID": selected_id,
                         "action": "invalid", "reason": "Synthetic disagreement"}
    expect_invalid(lambda: review("submit", {**selected_response, **scope}), "stale or expired")
    expect_invalid(lambda: review("submit", {**selected_response, "itemID": (
        other["item"]["itemID"] if selected_id == item["itemID"] else item["itemID"]
    )}), "no matching assignment")
    second_journal = state / "second-review-assignments.jsonl"
    saved_journal = second_journal.read_bytes()
    rows = server.read_jsonl(second_journal)
    rows[0]["reviewerID"] = "synthetic-English-reviewer"
    second_journal.write_text("".join(json.dumps(row) + "\n" for row in rows), encoding="utf-8")
    expect_invalid(lambda: review("submit", selected_response), "signed scope")
    second_journal.write_bytes(saved_journal)

    append = server.append_jsonl

    def interrupt_completion(path, value):
        if path == second_journal and value["action"] == "complete":
            raise OSError("synthetic independent-review completion interruption")
        append(path, value)

    with patch.object(server, "append_jsonl", side_effect=interrupt_completion):
        try:
            review("submit", selected_response)
        except OSError as error:
            assert "synthetic independent-review completion interruption" in str(error)
        else:
            raise AssertionError("expected independent-review interruption")
    second_accepted = ok("submit", selected_token, selected_response)
    assert second_accepted["accepted"] and second_accepted["replayed"]
    assert review("submit", {**selected_response, "reason": " Synthetic disagreement "}) == second_accepted
    expect_invalid(lambda: review("submit", {**selected_response, "reason": "Changed"}), "immutable")
    assert not server._review_assignments(state, "second")[1]
    assert review("claim", {})["item"] is None
    expect_invalid(terminal, "remaining adjudications")
    second_bytes = second_journal.read_bytes()
    submission_bytes = (state / "submissions.jsonl").read_bytes()
    assert adjudicate("claim", {}, other_adjudicator)["item"] is None
    claim = adjudicate("claim", {})
    expect_invalid(terminal, "active assignments")
    assert claim["item"]["itemID"] == selected_id
    assert set(claim["item"]) == set(item)
    assert claim["secondAnswer"] == {
        "action": "invalid", "reason": "Synthetic disagreement", "lemma": None, "pos": None,
    }
    originals = {row["pass"]: row for row in server.read_jsonl(state / "submissions.jsonl")
                 if row["itemID"] == selected_id}
    assert claim["firstAnswer"] == server._answer_projection(originals["first"])
    assert adjudicate("claim", {})["firstAnswer"] == claim["firstAnswer"]
    assert adjudicate("claim", {})["assignmentID"] == claim["assignmentID"]
    scope = {"assignmentID": claim["assignmentID"]}
    expect_invalid(lambda: adjudicate("renew", scope, other_adjudicator), "signed scope")
    assert adjudicate("renew", scope)["assignmentID"] == claim["assignmentID"]
    assert adjudicate("pause", scope) == {"paused": True}
    claim = adjudicate("claim", {})
    assert claim["assignmentID"] != scope["assignmentID"]
    resolution = {"assignmentID": claim["assignmentID"], "itemID": selected_id,
                  "action": "cannotJudge", "reason": "Synthetic unresolved disagreement"}
    expect_invalid(lambda: adjudicate("submit", {**resolution, **scope}), "stale or expired")
    expect_invalid(lambda: adjudicate("submit", {**resolution, "reason": ""}), "requires a reason")
    expect_invalid(lambda: adjudicate("submit", {**resolution, "action": "other"}), "invalid adjudication action")
    timer_path = state / "timer-events.jsonl"
    saved_timers = timer_path.read_bytes()
    rows = server.read_jsonl(timer_path)
    rows[-1]["assignmentID"] = independent["assignmentID"]
    timer_path.write_text("".join(json.dumps(row) + "\n" for row in rows), encoding="utf-8")
    expect_invalid(lambda: adjudicate("submit", resolution), "valid assigned interval")
    timer_path.write_bytes(saved_timers)

    def interrupt_pause(path, value):
        if path == timer_path and value["action"] == "pause":
            raise OSError("synthetic adjudication pause interruption")
        append(path, value)

    with patch.object(server, "append_jsonl", side_effect=interrupt_pause):
        try:
            adjudicate("submit", resolution)
        except OSError as error:
            assert "synthetic adjudication pause interruption" in str(error)
        else:
            raise AssertionError("expected adjudication interruption")
    adjudicated = ok("submit", adjudicator_token, resolution)
    assert adjudicated["accepted"] and adjudicated["replayed"]
    assert adjudicate("submit", {**resolution, "reason": " Synthetic unresolved disagreement "}) == adjudicated
    expect_invalid(lambda: adjudicate("submit", {**resolution, "reason": "Changed"}), "immutable")
    saved = server.read_jsonl(state / "adjudications.jsonl")
    assert len(saved) == 1 and saved[0]["firstSubmissionSHA256"] == server.digest(originals["first"])
    assert saved[0]["secondSubmissionSHA256"] == server.digest(originals["second"])
    assert adjudicated["adjudicationSHA256"] == server.digest(saved[0])
    assert adjudicate("claim", {})["item"] is None
    assert second_journal.read_bytes() == second_bytes
    assert (state / "submissions.jsonl").read_bytes() == submission_bytes
    assert review("submit", selected_response) == second_accepted
    assert close() == receipt
    assert journal_path.read_bytes() == first_bytes
    assert closure_path.read_bytes() == original
    assert mutate("submit", answer) == {**accepted, "replayed": True}
    snapshot = terminal()
    terminal_path = state / "terminal-review-snapshot.json"
    terminal_bytes = terminal_path.read_bytes()
    assert snapshot["reason"] == "requiredReviewsCompleted"
    assert snapshot["missingFirstReviewItemIDs"] == []
    assert snapshot["missingSecondReviewItemIDs"] == []
    assert snapshot["missingAdjudicationItemIDs"] == []
    assert selected_id in snapshot["unknownItemIDs"]
    assert snapshot["humanLabelLog"]["timerSummary"]["asOfEpochSeconds"] == snapshot["cutoffEpochSeconds"]
    assert snapshot["humanLabelLog"]["timerSummary"]["activeReviewers"] == []
    assert snapshot == terminal()
    assert snapshot["humanLabelLog"] == server.export_human_label_log_unlocked(frame, design, state)
    assert close() == receipt
    export_path = state.parent / "terminal-human-log.json"
    assert server.export_human_label_log(frame, design, state, export_path) == snapshot["humanLabelLog"]
    assert server.export_human_label_log(frame, design, state, export_path) == snapshot["humanLabelLog"]
    for target in (terminal_path, timer_path, state / "unused.json"):
        expect_invalid(lambda: server.export_human_label_log(frame, design, state, target),
                       "outside frozen review state")
    alias = state.parent / "terminal-evidence-alias"
    alias.symlink_to(terminal_path)
    expect_invalid(lambda: server.export_human_label_log(frame, design, state, alias),
                   "outside frozen review state")
    alias.unlink()
    for operation in ("claim", "renew", "pause", "submit"):
        for fn, response in ((mutate, answer), (review, selected_response), (adjudicate, resolution)):
            body = {} if operation == "claim" else response if operation == "submit" else {
                "assignmentID": response["assignmentID"],
            }
            expect_invalid(lambda: fn(operation, body), "terminal review snapshot has closed collection")
    expect_invalid(lambda: server.register_reviewer(state, "late-reviewer", ["en"], True), "closed collection")
    assert terminal_path.read_bytes() == terminal_bytes
    assert server._terminal_evidence_hashes(state) == snapshot["evidenceFileSHA256"]
    timer_path.write_bytes(timer_path.read_bytes() + b"\n")
    expect_invalid(terminal, "differs from recorded evidence")
    expect_invalid(close, "differs from recorded evidence")
    expect_invalid(lambda: server.export_human_label_log_unlocked(frame, design, state), "differs from recorded evidence")
    timer_path.write_bytes(timer_path.read_bytes()[:-1])
    assert terminal() == snapshot

    archive_path = state.parent / "private-archive-manifest.json"
    seal_path = state.parent / "label-output-seal.json"
    config_path = package / "reference-configurations.json"
    def build_seal(path=archive_path, **changes):
        return build_probability_audit_label_output_seal(**{
            "parent": certificate, "frame": frame, "design": design, "run_manifest": manifest,
            "human_log": snapshot["humanLabelLog"], "reference_output": reference,
            "reference_configuration_path": config_path, "archive_manifest_path": path, **changes,
        })

    def validate_seal(value):
        return validate_sealed_analysis_inputs(frame, design, manifest, reference, snapshot["humanLabelLog"],
                                               certificate, value, config_path, archive_path, repo)

    empty_archive = write_json(state.parent / "empty-archive.json", {})
    expect_invalid(lambda: build_seal(empty_archive), "canonical private archive")
    original_publish = server.immutable_private_json
    def interrupt_seal(path, value):
        if path == seal_path:
            raise ValueError("synthetic interruption before seal publication")
        original_publish(path, value)

    with patch.object(server, "immutable_private_json", side_effect=interrupt_seal):
        expect_invalid(seal_review, "synthetic interruption")
    assert archive_path.is_file() and not seal_path.exists()
    expect_invalid(publish_report, "missing from selected private development root")
    archive_bytes = archive_path.read_bytes()
    archive = json.loads(archive_bytes)
    assert archive["terminalSnapshotSHA256"] == snapshot["terminalSnapshotSHA256"]
    assert archive["admissionSHA256"] == admission["admissionSHA256"]
    assert archive["producerBinding"] == binding
    assert archive["memberFileSHA256"][str(timer_path.relative_to(root))] == sha(timer_path)
    assert archive["memberFileSHA256"][str(outputs[0].relative_to(root))] == sha(outputs[0])
    assert all("actor-sessions" not in member for member in archive["memberFileSHA256"])
    expect_invalid(lambda: validate_seal(build_seal()), "missing from selected private development root")
    seal = seal_review()
    assert archive_path.read_bytes() == archive_bytes
    assert seal == seal_review() == build_seal()
    assert seal["developmentTerminalSnapshotSHA256"] == snapshot["terminalSnapshotSHA256"]
    assert seal["developmentAdmissionSHA256"] == admission["admissionSHA256"]
    assert seal["missingFirstReviewItemIDs"] == snapshot["missingFirstReviewItemIDs"]
    assert seal["archiveManifestSHA256"] == sha(archive_path)
    assert stat.S_IMODE(seal_path.stat().st_mode) == stat.S_IMODE(archive_path.stat().st_mode) == 0o600
    captured = validate_seal(seal)
    assert captured == {str(path): path.read_bytes() for path in outputs}
    altered = {**seal, "releaseBoundary": "release approved"}
    altered["certificateSHA256"] = digest({key: value for key, value in altered.items() if key != "certificateSHA256"})
    expect_invalid(lambda: validate_seal(altered), "releaseBoundary")
    for path in (timer_path, outputs[0], signoff, archive_path):
        raw = path.read_bytes()
        path.write_bytes(raw + b"\n")
        expect_invalid(lambda: validate_seal(seal), "")
        path.write_bytes(raw)
    removed_member = json.loads(archive_bytes)
    removed_member["memberFileSHA256"].pop(str(timer_path.relative_to(root)))
    removed_member["archiveSHA256"] = digest({key: value for key, value in removed_member.items() if key != "archiveSHA256"})
    archive_path.write_text(json.dumps(removed_member))
    expect_invalid(lambda: build_seal(), "manifest differs")
    archive_path.write_bytes(archive_bytes)
    original_output = outputs[0].read_bytes()
    outputs[0].write_bytes(b"invalid after capture")
    # Registered evaluation consumes the exact validated bytes, never reopens the changed output.
    result = evaluate(frame, design, manifest, reference, snapshot["humanLabelLog"],
                      design["registeredLambdas"], output_bytes=captured)
    outputs[0].write_bytes(original_output)
    assert result == evaluate(frame, design, manifest, reference, snapshot["humanLabelLog"], design["registeredLambdas"])
    assert seal_review() == seal
    report_path = state.parent / server._DEVELOPMENT_REPORT_NAME
    receipt_path = state.parent / server._DEVELOPMENT_COMPLETION_NAME

    def interrupt_receipt(path, value):
        if path == receipt_path:
            raise ValueError("synthetic interruption before receipt publication")
        original_publish(path, value)

    with patch.object(server, "immutable_private_json", side_effect=interrupt_receipt):
        expect_invalid(publish_report, "synthetic interruption")
    assert report_path.is_file() and not receipt_path.exists()
    report_bytes = report_path.read_bytes()
    report = json.loads(report_bytes)
    assert ok("report", operator, {}) == {"stage": "reportPublished", "releaseEvidenceAuthorized": False}
    receipt = publish_report()
    assert receipt == publish_report()
    assert report_path.read_bytes() == report_bytes
    assert receipt["reportFileSHA256"] == sha(report_path)
    assert receipt["developmentReportSHA256"] == report["developmentReportSHA256"]
    assert report["developmentReportSHA256"] == digest({
        key: value for key, value in report.items() if key != "developmentReportSHA256"
    })
    assert report["labelOutputSealSHA256"] == seal["certificateSHA256"]
    assert report["registeredLambdas"] == design["registeredLambdas"]
    assert report["contrasts"] == json.loads(json.dumps(result["contrasts"]))
    assert report["evidenceMaturity"] == "sealedDevelopment"
    assert report["releaseDecision"] == "inconclusive"
    assert not receipt["releaseEvidenceAuthorized"]
    assert report["calibration"]["diagnosticJudgmentCount"] == 18
    assert report["effort"]["completedFirstReviewCount"] == 2
    assert report["effort"]["completedSecondReviewCount"] == 1
    assert report["effort"]["completedAdjudicationCount"] == 1
    for language in ("en", "de"):
        comparison = report["humanReferenceComparison"]["languages"][language]
        assert comparison["plannedUniqueItems"] == comparison["plannedDrawSlots"] == 1
        assert sum(comparison["uniqueItemDispositionCounts"].values()) == 1
        for contrast in ("A-requested->B-requested", "B-requested->C-automatic"):
            region = report["contrasts"][contrast]["languages"][language]
            assert region["realizedDrawResidualVariance"]["status"] == "notMeasured"
    assert stat.S_IMODE(report_path.stat().st_mode) == stat.S_IMODE(receipt_path.stat().st_mode) == 0o600
    assert "contrasts" not in receipt and "humanReferenceComparison" not in receipt
    completion = ok("status")
    assert completion["stage"] == "reportPublished" and not completion["probabilityQueueOpen"]
    assert not completion["releaseEvidenceAuthorized"]
    assert set(completion) == {"stage", "probabilityQueueOpen", "personSeconds", "personTimeCapSeconds",
                               "capReached", "releaseEvidenceAuthorized", "role", "language", "expiresAtEpoch"}
    assert http("claim", body={})[0] == 422
    assert http("report", body={})[0] == 422
    for path in (seal_path, report_path, receipt_path):
        raw = path.read_bytes()
        path.write_bytes(raw + b"\n")
        # A semantically identical seal with different bytes currently remains valid;
        # the report and receipt themselves require byte-identical publication.
        if path == seal_path:
            path.write_text("{}")
        expect_invalid(publish_report, "")
        assert http("status")[0] == 422
        path.write_bytes(raw)
    assert publish_report() == receipt
    return probability_token


def test_operator_freeze_and_recover_interrupted_import() -> None:
    with tempfile.TemporaryDirectory() as temporary:
        root = Path(temporary).resolve() / "development"
        inventory, _, reference = setup(root)
        frame = json.loads((root / "source-frame.json").read_bytes())
        original_bundles = json.loads((root / "bundle-index.json").read_bytes())
        configurations = synthetic_configurations(Path(temporary).resolve())
        write_json(root / "reference-configurations.json", configurations)
        inventory["rawInputFileSHA256"]["configurations"] = sha(root / "reference-configurations.json")
        for original in original_bundles.values():
            path = Path(original)
            bundle = json.loads(path.read_bytes())
            bundle["annotationSHA256"] = digest({"syntheticAnnotation": bundle["sourceSHA256"]})
            write_json(path, bundle)
        _, inventory["sourceBundleBindingSHA256"] = read_development_source_bundles(frame, original_bundles)
        write_json(root / "independent-diagnostic-reference.json", reference)
        private_key, public_key = generate_key_pair(Path(temporary).resolve())
        with patch.object(server, "build_inventory", return_value=inventory):
            server.start_development_campaign(root)
            server.prepare_development_calibration(root)
            signed, authorization, signature = signed_artifacts(root, private_key)
            for language in ("en", "de"):
                for role in ("second", "adjudicator"):
                    signed["calibrationReviewers"].append({
                        "actorID": f"synthetic-{language}-{role}", "languages": [language],
                    })
            sign(signed, authorization, signature, private_key)
            server.verify_development_calibration_authorization(
                root, authorization, signature, public_key, sha(public_key)
            )

            def invite(actor_id: str, role: str, language: str | None = None) -> str:
                return server.issue_development_actor_session(
                    root, authorization, actor_id, role, language,
                    signature=signature, verifier_key=public_key,
                    trusted_key_sha256=sha(public_key),
                )

            english = invite("synthetic-English-reviewer", "reviewer", "en")
            german = invite("synthetic-German-reviewer", "reviewer", "de")
            reviewers = [(english, "en"), (german, "de")]
            reviewers.extend((invite(row["actorID"], "reviewer", row["languages"][0]),
                              row["languages"][0]) for row in signed["calibrationReviewers"][2:])
            verifier = invite(signed["independentVerifierID"], "verifier")
            operator = invite(signed["operatorID"], "operator")

        directory = root / ".development-audit-campaign"
        handler = server.configured_review_handler(private_root=root, campaign_enabled=True)
        with running(handler) as base:
            def call(method: str, endpoint: str, token: str | None,
                     body: dict | None = None, *, action: bool = False,
                     cross_origin: bool = False) -> tuple[int, dict]:
                headers = {"Content-Type": "application/json"}
                if token is not None:
                    headers["Authorization"] = f"Bearer {token}"
                if action:
                    headers["X-Development-Action"] = handler.development_action_token
                if cross_origin:
                    headers["Origin"] = "https://cross-site.example"
                status, _, response = request(
                    base, "/api/development-calibration/" + endpoint,
                    method=method, headers=headers,
                    body=json.dumps(body).encode() if body is not None else None,
                )
                return status, json.loads(response)

            def get(endpoint: str, token: str | None) -> tuple[int, dict]:
                return call("GET", endpoint, token)

            def post(endpoint: str, token: str | None, body: dict,
                     *, action: bool = False) -> tuple[int, dict]:
                return call("POST", endpoint, token, body, action=action)

            assert get("freeze", None)[0] == 401
            assert get("freeze", verifier)[0] == 403
            assert get("freeze", english)[0] == 403
            assert get("freeze", operator)[0] == 422
            assert post("freeze", None, {}, action=True)[0] == 401
            assert post("freeze", verifier, {}, action=True)[0] == 403
            assert post("freeze", operator, {})[0] == 403
            assert call("POST", "freeze", operator, {}, action=True, cross_origin=True)[0] == 401
            assert post("freeze", operator, {}, action=True)[0] == 422
            status, _, html = request(base, "/")
            assert status == 200 and 'id="freeze-submit"' in html
            assert "X-Development-Action" in html and "correctnessIndependentAttested" in html
            assert 'id="probability-review-resume"' in html
            assert 'id="probability-operator-action"' in html
            assert "/api/development-probability/" in html
            for endpoint in ("/api/development-regeneration/prepare", "/api/development-regeneration/select"):
                assert endpoint in html
            for operation in ("claim", "renew", "pause", "submit"):
                assert f"probabilityAPI('{operation}'" in html
            for operation in ("close-first-pass", "freeze-terminal", "seal", "report"):
                assert operation in html
            assert "visibilitychange" in html and "pauseProbabilityOnExit" in html
            assert "firstAnswer" in html and "secondAnswer" in html
            assert "awaiting guided workflow verification" not in html

            registration = {"ontologyAcknowledged": True, "privacyAcknowledged": True,
                            "languageProficiencyDeclared": True}
            for token, language in reviewers:
                assert post("register", token, {
                    **registration, "proficiencyLanguage": language,
                })[0] == 200
                assert post("timer", token, {"action": "start"})[0] == 200
                for _ in range(3):
                    state = get("next", token)[1]
                    assert state["stage"] == "exercise"
                    assert post("submit", token, {
                        "itemID": state["item"]["itemID"],
                        "action": "approve", "lemma": "word", "pos": "noun", "reason": "",
                    })[0] == 200
                assert get("next", token)[1]["stage"] == "awaitingQualification"

            task = get("verify-next", verifier)[1]
            assert task["stage"] == "verify"

            def attest(task: dict) -> dict:
                return {
                    "reviewerID": task["reviewerID"], "language": task["language"],
                    "rubricSHA256": task["rubricSHA256"],
                    "referenceFileSHA256": task["referenceFileSHA256"],
                    "decisions": [
                        {"itemID": item["itemID"],
                         "submissionSHA256": item["submissionSHA256"],
                         "referenceItemSHA256": item["referenceItemSHA256"],
                         "assessment": "acceptable", "reason": ""}
                        for item in task["items"] if item["step"] == "scoredCalibration"
                    ],
                    "attested": True,
                }

            assert post("qualify", verifier, attest(task))[1]["status"] == "qualified"
            assert get("freeze", operator)[0] == 422
            for _ in reviewers[1:]:
                task = get("verify-next", verifier)[1]
                assert task["stage"] == "verify"
                assert post("qualify", verifier, attest(task))[1]["status"] == "qualified"
            status, proposal = get("freeze", operator)
            assert status == 200 and proposal["stage"] == "calibrationReadyToFreeze"
            assert proposal["qualifiedLanguages"] == ["de", "en"]
            assert proposal["reviewerCount"] == 6 and proposal["diagnosticJudgments"] == 18
            assert proposal["observedPersonSeconds"] >= 0
            assert proposal["timingEstimatorProcedure"] == signed["timingEstimatorProcedure"]
            assert proposal["adjudicationReserveProcedure"] == signed["adjudicationReserveProcedure"]
            assert len(proposal["proposalSHA256"]) == 64

            # Completed guided exercises automatically pause timers. Simulate an
            # interrupted interval to verify the sealed snapshot rejects it.
            timer_path = directory / "timer-events.jsonl"
            timer_bytes = timer_path.read_bytes()
            starts = [row for row in server.read_jsonl(timer_path) if row["action"] == "start"]
            server.append_jsonl(timer_path, starts[0])
            assert get("freeze", operator)[0] == 422
            timer_path.write_bytes(timer_bytes)
            assert get("freeze", operator)[1]["proposalSHA256"] == proposal["proposalSHA256"]

            body = {
                "proposalSHA256": proposal["proposalSHA256"],
                "forecastSecondsPerJudgment": 20,
                "adjudicationReserveSeconds": 200,
                "procedureAuthorityAttested": True,
                "correctnessIndependentAttested": True,
                "rationale": "Synthetic test of preapproved time and reserve procedures",
            }
            for invalid in (
                {**body, "proposalSHA256": "0" * 64},
                {**body, "forecastSecondsPerJudgment": 0},
                {**body, "forecastSecondsPerJudgment": float("inf")},
                {**body, "forecastSecondsPerJudgment": 10 ** 400},
                {**body, "forecastSecondsPerJudgment": True},
                {**body, "adjudicationReserveSeconds": -1},
                {**body, "adjudicationReserveSeconds": 1.5},
                {**body, "adjudicationReserveSeconds": True},
                {**body, "adjudicationReserveSeconds": 6000},
                {**body, "procedureAuthorityAttested": False},
                {**body, "correctnessIndependentAttested": False},
                {**body, "rationale": "  "},
                {**body, "extra": "unapproved"},
            ):
                assert post("freeze", operator, invalid, action=True)[0] == 422
            assert not (directory / "calibration-evidence-source.json").exists()

            source_path = directory / "calibration-evidence-source.json"
            receipt_path = directory / "calibration-freeze.json"
            review_state = directory / "frozen-review-state"
            original_immutable = server.immutable_private_json

            def interrupt_after_source(path: Path, value: dict) -> None:
                if path.name == "audit-design.json":
                    raise OSError("simulated interruption before review design")
                original_immutable(path, value)

            with patch.object(server, "immutable_private_json", side_effect=interrupt_after_source):
                assert post("freeze", operator, body, action=True)[0] == 422
            assert source_path.is_file() and not receipt_path.exists()
            assert server.development_calibration_freeze_proposal(root)["stage"] == "freezeRecoveryRequired"
            assert get("freeze", operator)[1]["stage"] == "freezeRecoveryRequired"
            intact_source = source_path.read_bytes()
            source_path.write_bytes(intact_source.replace(
                b"humanCalibrationEvidence", b"alteredCalibrationEvidence",
            ))
            assert get("freeze", operator)[0] == 422
            source_path.write_bytes(intact_source)

            with patch.object(server, "import_calibration_evidence", side_effect=OSError("simulated interrupted import")):
                assert post("freeze", operator, body, action=True)[0] == 422
            assert source_path.is_file() and receipt_path.is_file()
            for artifact in (source_path, receipt_path, review_state / "audit-design.json"):
                assert stat.S_IMODE(artifact.stat().st_mode) == 0o600
            source_bytes, receipt_bytes = source_path.read_bytes(), receipt_path.read_bytes()
            assert get("freeze", operator)[1]["stage"] == "freezeRecoveryRequired"
            assert get("next", english)[1]["stage"] == "calibrationFrozen"
            assert get("verify-next", verifier)[1]["stage"] == "calibrationFrozen"
            assert post("timer", english, {"action": "start"})[0] == 422
            assert post("register", german, {
                **registration, "proficiencyLanguage": "de",
            })[0] == 422
            assert post("qualify", verifier, attest(task))[0] == 422

            with ThreadPoolExecutor(max_workers=4) as workers:
                outcomes = list(workers.map(
                    lambda _: post("freeze", operator, body, action=True), range(4)
                ))
            assert all(status == 200 and result["frozen"] for status, result in outcomes)
            assert source_path.read_bytes() == source_bytes
            assert receipt_path.read_bytes() == receipt_bytes
            assert get("freeze", operator)[1]["stage"] == "frozenReviewPrepared"
            assert get("freeze", operator)[1]["frozen"] is True
            assert post("freeze", operator, {**body, "adjudicationReserveSeconds": 201},
                        action=True)[0] == 422

            source = json.loads(source_bytes)
            receipt = json.loads(receipt_bytes)
            frozen = json.loads((review_state / "audit-design.json").read_text())
            assert source["calibrationEvidenceSHA256"] == receipt["calibrationEvidenceSHA256"]
            assert frozen["auditDesignSHA256"] == receipt["frozenAuditDesignSHA256"]
            assert frozen["reviewBudget"]["status"] == "frozen"
            assert frozen["reviewBudget"]["forecastSecondsPerJudgment"] == 20
            assert server.read_jsonl(review_state / "reviewers.jsonl") == source["sourceHumanLabelLog"]["reviewers"]
            assert server.read_jsonl(review_state / "timer-events.jsonl") == source["sourceHumanLabelLog"]["timerEvents"]

            reviewer_id = source["sourceHumanLabelLog"]["reviewers"][0]["reviewerID"]
            last_event = max(row["epochSeconds"] for row in source["sourceHumanLabelLog"]["timerEvents"])
            server.record_timer_event(review_state, frozen, reviewer_id, "start", epoch_seconds=last_event + 1)
            server.record_timer_event(review_state, frozen, reviewer_id, "pause", epoch_seconds=last_event + 2)
            assert get("freeze", operator)[1]["stage"] == "frozenReviewPrepared"
            assert post("freeze", operator, body, action=True)[1]["frozen"] is True
            assert len(server.read_jsonl(review_state / "timer-events.jsonl")) == len(
                source["sourceHumanLabelLog"]["timerEvents"]
            ) + 2

            # Exercise signed campaign preparation, selection and real certificate validation.
            # Only the historical original inventory and reservation source-lock
            # are synthetic fixtures; no live corpus producer runs here.
            package = directory / "regeneration"
            repo = Path(server.__file__).resolve().parents[1]
            historical_inputs = reservation_v19.v2.historical_source_lock(reservation_v19.SOURCE_REVISION)
            prepare_endpoint = "/api/development-regeneration/prepare"
            select_endpoint = "/api/development-regeneration/select"
            fidelity_endpoint = "/api/development-fidelity-review/prepare"
            readiness_endpoint = "/api/development-probability/readiness"

            def regeneration_request(endpoint: str, token: str | None, *, action: bool = True,
                                     body: bytes = b"{}") -> tuple[int, dict]:
                headers = {"Content-Type": "application/json"}
                if token is not None:
                    headers["Authorization"] = f"Bearer {token}"
                if action:
                    headers["X-Development-Action"] = handler.development_action_token
                request_value = Request(base + endpoint, data=body, method="POST", headers=headers)
                try:
                    response = urlopen(request_value, timeout=30)
                except HTTPError as error:
                    response = error
                with response:
                    return response.status, json.loads(response.read().decode("utf-8"))

            def prepare(token: str | None, *, action: bool = True, body: bytes = b"{}") -> tuple[int, dict]:
                return regeneration_request(prepare_endpoint, token, action=action, body=body)

            def select(token: str | None, *, action: bool = True) -> tuple[int, dict]:
                return regeneration_request(select_endpoint, token, action=action)

            def prepare_fidelity(token: str | None, *, action: bool = True) -> tuple[int, dict]:
                return regeneration_request(fidelity_endpoint, token, action=action)

            def readiness(token: str) -> tuple[int, dict]:
                status, _, payload = request(base, readiness_endpoint, headers={
                    "Authorization": f"Bearer {token}",
                })
                return status, json.loads(payload)

            with patch.object(server, "build_inventory", return_value=inventory), patch.object(
                reservation_v19.v2, "current_source_lock", return_value=historical_inputs,
            ):
                assert readiness(operator)[1]["stage"] == "regenerationRequired"
                assert prepare(None)[0] == 401
                assert prepare(english)[0] == 403
                assert prepare(verifier)[0] == 403
                assert prepare(operator, action=False)[0] == 403
                assert prepare(operator, body=b'{"unexpected":true}')[0] == 422
                prepared = [prepare(operator), prepare(operator)]
                assert prepared[0][0] == 200, prepared
                assert all(result == prepared[0] for result in prepared)
                assert prepared[0][1]["stage"] == "regenerationPrepared"
                assert stat.S_IMODE(package.stat().st_mode) == 0o700
                assert stat.S_IMODE((package / "bundles").stat().st_mode) == 0o700
                for name in DEVELOPMENT_REGENERATION_INPUTS:
                    assert stat.S_IMODE((package / name).stat().st_mode) == 0o600
                config = package / "reference-configurations.json"
                bundles = json.loads((package / "bundle-index.json").read_text())
                assert set(bundles) == set(original_bundles)
                assert all(stat.S_IMODE(Path(path).stat().st_mode) == 0o600 for path in bundles.values())
                cert_path = package / "pre-output-certificate.json"
                cert_bytes = cert_path.read_bytes()
                cert = json.loads(cert_bytes)
                assert prepare(operator) == prepared[0]
                assert cert_path.read_bytes() == cert_bytes
                assert readiness(operator)[1]["stage"] == "regenerationSelectionRequired"

                source_paths = [
                    root / "source-frame.json",
                    root / "reference-configurations.json",
                    Path(next(iter(original_bundles.values()))),
                ]
                for source_path in source_paths:
                    source_bytes_before = source_path.read_bytes()
                    source_path.write_bytes(source_bytes_before + b" ")
                    assert prepare(operator)[0] == 422
                    source_path.write_bytes(source_bytes_before)
                    assert prepare(operator) == prepared[0]

                assert select(None)[0] == 401
                assert select(english)[0] == 403
                assert select(verifier)[0] == 403
                assert select(operator, action=False)[0] == 403
                attempt = package / ".machine-reference-attempt.json"
                attempt.touch()
                assert prepare(operator)[0] == 422
                assert select(operator)[0] == 422
                attempt.unlink()
                with ThreadPoolExecutor(max_workers=3) as workers:
                    results = list(workers.map(lambda _: select(operator), range(3)))
                assert results[0][0] == 200, results
                assert all(result == results[0] for result in results)
                selection = directory / "regeneration-selection.json"
                assert stat.S_IMODE(selection.stat().st_mode) == 0o600
                binding = development_producer_binding(cert, inventory["sourceBundleBindingSHA256"])
                assert validate_development_regeneration_selection(package, frame, bundles, cert, binding)[
                    "selectionSHA256"] == results[0][1]["selectionSHA256"]
                attempt.touch()
                assert select(operator) == results[0]
                index = package / "bundle-index.json"
                raw = index.read_bytes()
                index.write_bytes(raw + b" ")
                assert select(operator)[0] == 422
                index.write_bytes(raw)
                assert select(operator) == results[0]
                session_endpoint = "/api/development-probability/session"

                def get(base_url, endpoint, token, **extra_headers):
                    status, _, payload = request(base_url, endpoint, headers={
                        "Authorization": f"Bearer {token}", **extra_headers,
                    })
                    return status, json.loads(payload)

                readiness_after_selection = get(base, readiness_endpoint, operator)[1]
                assert readiness_after_selection["stage"] == "fidelityReviewPreparationBlocked", readiness_after_selection
                assert get(base, readiness_endpoint, english)[0] == 403
                assert get(base, readiness_endpoint, verifier)[0] == 403
                assert prepare_fidelity(None)[0] == 401
                assert prepare_fidelity(english)[0] == 403
                assert prepare_fidelity(verifier)[0] == 403
                assert prepare_fidelity(operator, action=False)[0] == 403
                assert prepare_fidelity(operator)[0] == 422
                probability_token = exercise_probability_admission(root, package, repo, frame, frozen, configurations,
                                                                    bundles, cert, binding, private_key, signed, operator,
                                                                    lambda: prepare_fidelity(operator))
                # Start a fresh HTTP handler with the same durable campaign.
                restarted_handler = server.configured_review_handler(private_root=root, campaign_enabled=True)
                assert restarted_handler.development_probability_enabled is True
                with running(restarted_handler) as restarted:
                    status, readiness = get(restarted, readiness_endpoint, operator)
                    assert status == 200 and readiness["stage"] == "reportPublished", readiness
                    assert readiness["probabilityQueueOpen"] is False
                    assert len(readiness["assignments"]) == 6
                    assert readiness["workload"]["minimumPlannedSecondReviewSlots"] > 0
                    assert readiness["outcomeFreePrecision"]
                    assert readiness["projectedFullWorkloadPersonSeconds"] >= readiness["calibrationPersonSeconds"]
                    for forbidden in (english, verifier, probability_token):
                        assert get(restarted, readiness_endpoint, forbidden)[0] in (401, 403)
                    status, actor = get(restarted, session_endpoint, probability_token)
                    assert status == 200 and set(actor) == {"actorID", "role", "language", "expiresAtEpoch"}
                    assert actor["actorID"] == "synthetic-English-reviewer" and actor["role"] == "first"
                    assert get(restarted, session_endpoint, probability_token, Origin="http://example.invalid")[0] == 401
                    assert get(restarted, session_endpoint, probability_token, **{"Sec-Fetch-Site": "cross-site"})[0] == 401
                    assert get(restarted, "/api/development-session", probability_token)[0] == 401
                    for calibration_token in (english, verifier, operator):
                        assert get(restarted, session_endpoint, calibration_token)[0] == 401
                    headers = {"Authorization": f"Bearer {probability_token}", "Content-Type": "application/json",
                               "X-Development-Action": restarted_handler.development_action_token}
                    for endpoint in ("/api/development-regeneration/select", "/api/development-calibration/timer",
                                     "/api/first-pass/claim", "/api/first-pass/renew", "/api/submit", "/api/timer",
                                     ):
                        status, _, payload = request(restarted, endpoint, method="POST", headers=headers, body=b"{}")
                        assert status in (401, 403), (endpoint, status, payload)
                    status, _, payload = request(
                        restarted, "/api/development-probability/claim", method="POST", headers=headers, body=b"{}",
                    )
                    assert status == 422, payload
                    assert get(restarted, "/api/next", probability_token)[0] == 403
                    assert get(restarted, "/api/adjudication-next", probability_token)[0] == 403
                    # A signed evidence change must revoke the current grant and be visible to the operator.
                    path = package / "bundle-index.json"
                    original = path.read_bytes()
                    path.write_bytes(original + b" ")
                    assert get(restarted, session_endpoint, probability_token)[0] == 422
                    assert get(restarted, readiness_endpoint, operator)[1]["stage"] == "probabilityAdmissionInvalid"
                    path.write_bytes(original)
                    assert get(restarted, session_endpoint, probability_token)[0] == 200


        with running(server.configured_review_handler(private_root=root, campaign_enabled=True)) as base:
            status, _, payload = request(base, "/api/development-calibration/freeze",
                                         headers={"Authorization": f"Bearer {operator}"})
            assert status == 200 and json.loads(payload)["stage"] == "frozenReviewPrepared"
            # Admission alone cannot repurpose a calibration bearer or expose the legacy queues.
            for token in (english, operator, verifier):
                headers = {"Authorization": f"Bearer {token}", "Content-Type": "application/json"}
                for method, endpoint in (("GET", "/api/next"), ("GET", "/api/adjudication-next"),
                                         ("POST", "/api/first-pass/claim"), ("POST", "/api/first-pass/renew"),
                                         ("POST", "/api/submit"), ("POST", "/api/timer")):
                    status, _, payload = request(base, endpoint, method=method, headers=headers,
                                                 body=b"{}" if method == "POST" else None)
                    assert status == 403, (method, endpoint, status, payload)

        source_path.write_bytes(source_bytes.replace(b"humanCalibrationEvidence", b"alteredCalibrationEvidence"))
        try:
            server.development_calibration_freeze_proposal(root)
        except ValueError:
            pass
        else:
            raise AssertionError("tampered sealed source must fail validation")


def test_first_pass_stop_boundaries() -> None:
    design = {
        "reviewOrder": ["en", "de"], "sessionLimitSeconds": 600,
        "timeLimitPersonSeconds": 5400,
        "reviewBudget": {"status": "frozen", "forecastSecondsPerJudgment": 20,
                         "adjudicationReserveSeconds": 200},
    }
    events = []
    # Nine completed sessions charge 5160 person-seconds in total.
    for index in range(9):
        start = 1000 + index * 600
        events.extend([
            {"reviewerID": "synthetic-first", "action": "start", "epochSeconds": start},
            {"reviewerID": "synthetic-first", "action": "pause",
             "epochSeconds": start + (600 if index < 8 else 360)},
        ])
    now = 6400
    timer = server.review_timer_summary(events, design, now=now)
    assert timer["personSeconds"] == 5160
    expect_invalid(lambda: server._first_pass_stop_reason(design, 1, timer), "queue can still accept")
    events.extend([
        {"reviewerID": "synthetic-first", "action": "start", "epochSeconds": now},
        {"reviewerID": "synthetic-first", "action": "pause", "epochSeconds": now + 1},
    ])
    assert server._first_pass_stop_reason(design, 1, server.review_timer_summary(
        events, design, now=now + 1)) == "frozenReserveReached"
    events.append({"reviewerID": "synthetic-first", "action": "start", "epochSeconds": now + 2})
    assert server._first_pass_stop_reason(design, 1, server.review_timer_summary(
        events, design, now=now + 241)) == "personTimeCapReached"


def test_first_pass_acceptance_cutoff_recovery() -> None:
    design = {
        "auditDesignSHA256": "synthetic-design",
        "sessionLimitSeconds": 600,
        "timeLimitPersonSeconds": 5400,
        "reviewBudget": {"status": "frozen", "forecastSecondsPerJudgment": 30,
                         "adjudicationReserveSeconds": 60},
    }

    def claim(state: Path, assignment_id: str, item_id: str, epoch: float, expires: float,
              *, predecessor: str | None = None) -> None:
        value = {
            "assignmentID": assignment_id, "action": "claim", "reviewerID": "synthetic-first",
            "itemID": item_id, "frameSHA256": "synthetic-frame",
            "auditDesignSHA256": design["auditDesignSHA256"],
            "epochSeconds": epoch, "expiresEpochSeconds": expires,
        }
        if predecessor is not None:
            value["predecessorAssignmentID"] = predecessor
        server.append_jsonl(server._assignment_journal(state, "first"), value)

    def response(state: Path, submitted_at: str) -> None:
        server.append_jsonl(state / "submissions.jsonl", {
            "reviewerID": "synthetic-first", "itemID": "item-1",
            "queue": "probability", "pass": "first",
            "frameSHA256": "synthetic-frame",
            "auditDesignSHA256": design["auditDesignSHA256"],
            "submittedAtUTC": submitted_at,
        })

    with tempfile.TemporaryDirectory() as raw:
        state = Path(raw)
        claim(state, "old", "item-1", 1000, 1060)
        server.append_jsonl(state / "timer-events.jsonl", {
            "reviewerID": "synthetic-first", "action": "start", "epochSeconds": 1000,
        })
        response(state, "1970-01-01T00:16:50+00:00")

        assert not server._settle_first_pass_assignments(state, design, 1100)
        timer = server.review_timer_summary(
            server.read_jsonl(state / "timer-events.jsonl"), design, now=1100)
        assert timer["byReviewer"] == {"synthetic-first": 10}
        assert not timer["activeReviewers"]
        assert any(
            row["action"] == "pause"
            and row["epochSeconds"] == 1010
            and row.get("reason") == "assignmentCompletionRecovered"
            for row in server.read_jsonl(state / "timer-events.jsonl")
        )

    with tempfile.TemporaryDirectory() as raw:
        state = Path(raw)
        claim(state, "old", "item-1", 1000, 1060)
        claim(state, "next", "item-2", 1010, 1070, predecessor="old")
        server.append_jsonl(state / "timer-events.jsonl", {
            "reviewerID": "synthetic-first", "action": "start", "epochSeconds": 1000,
        })
        response(state, "1970-01-01T00:16:50+00:00")

        active = server._settle_first_pass_assignments(state, design, 1020)
        assert set(active) == {"next"}
        timer = server.review_timer_summary(
            server.read_jsonl(state / "timer-events.jsonl"), design, now=1020)
        assert timer["byReviewer"] == {"synthetic-first": 20}
        assert timer["activeReviewers"] == ["synthetic-first"]
        assert not any(row["action"] == "pause"
                       for row in server.read_jsonl(state / "timer-events.jsonl"))

        assert not server._settle_first_pass_assignments(state, design, 1100)
        timer = server.review_timer_summary(
            server.read_jsonl(state / "timer-events.jsonl"), design, now=1100)
        assert timer["byReviewer"] == {"synthetic-first": 70}
        assert not timer["activeReviewers"]

    with tempfile.TemporaryDirectory() as raw:
        state = Path(raw)
        claim(state, "old", "item-1", 1000, 1060)
        server.append_jsonl(state / "timer-events.jsonl", {
            "reviewerID": "synthetic-first", "action": "start", "epochSeconds": 1000,
        })
        response(state, "1970-01-01T00:17:50+00:00")
        expect_invalid(
            lambda: server._settle_first_pass_assignments(state, design, 1100),
            "acceptance time differs from assignment interval",
        )


def test_independent_review_timer_custody() -> None:
    frame = make_frame()
    items = {language: next(item["itemID"] for doc in frame["documents"]
                           if doc["language"] == language for item in doc["occurrences"])
             for language in ("en", "de")}
    design = {"auditDesignSHA256": "synthetic-design", "sessionLimitSeconds": 600,
              "timeLimitPersonSeconds": 100}
    admission = {"verification": {"assignments": [
        {"actorID": language, "role": "second", "language": language} for language in items
    ]}}
    closure = {"timerEventCount": 0}
    with tempfile.TemporaryDirectory() as raw:
        state = Path(raw)
        journal_path = server._assignment_journal(state, "second")
        timer_path = state / "timer-events.jsonl"
        for language, item_id in items.items():
            server.append_jsonl(journal_path, {
                "assignmentID": language, "action": "claim", "reviewerID": language,
                "itemID": item_id, "frameSHA256": frame["frameSHA256"],
                "auditDesignSHA256": design["auditDesignSHA256"], "epochSeconds": 1000,
                "expiresEpochSeconds": 1060,
            })
            server.append_jsonl(timer_path, {"assignmentID": language, "reviewerID": language,
                                            "action": "start", "epochSeconds": 1000})
        response = {"reviewerID": "en", "itemID": items["en"], "queue": "probability",
                    "pass": "second", "frameSHA256": frame["frameSHA256"],
                    "auditDesignSHA256": design["auditDesignSHA256"],
                    "submittedAtUTC": "1970-01-01T00:16:50+00:00"}
        server.append_jsonl(state / "submissions.jsonl", response)

        def validate(now):
            responses, journal = server._guided_assignment_evidence(
                frame, design, state, admission, now, "second", list(items.values()), cutoff=999,
            )
            server._validate_later_review_timers(state, design, closure, now, journal, "second", responses)

        validate(1100)
        assert server.review_timer_summary(server.read_jsonl(timer_path), design, now=1100)["capReached"]
        # The English response was durable after 10 seconds. The other lease
        # expired after 60 seconds. Recovery must charge neither idle delay.
        assert not server._settle_review_assignments(state, design, 1100, "second")
        validate(1100)
        events = server.read_jsonl(timer_path)
        timer = server.review_timer_summary(events, design, now=1100)
        assert timer["byReviewer"] == {"en": 10, "de": 60}
        assert timer["personSeconds"] == 70 and not timer["capReached"]
        original = timer_path.read_bytes()

        def replace_events(rows):
            timer_path.write_text("".join(json.dumps(row) + "\n" for row in rows), encoding="utf-8")

        replace_events([row for row in events if not (row["assignmentID"] == "en" and row["action"] == "pause")])
        expect_invalid(lambda: validate(1100), "durable stop")
        replace_events([{**row, "assignmentID": "de"} if row["assignmentID"] == "en" else row for row in events])
        expect_invalid(lambda: validate(1100), "valid assigned interval")
        replace_events([{**row, "epochSeconds": 1101} if row["action"] == "pause" else row for row in events])
        expect_invalid(lambda: validate(1100), "valid assigned interval")
        timer_path.write_bytes(original)
        validate(1100)
        original_journal = journal_path.read_bytes()
        rows = server.read_jsonl(journal_path)
        renewal = {"assignmentID": "de", "action": "renew", "epochSeconds": 1060,
                   "expiresEpochSeconds": 1120}
        journal_path.write_text("".join(json.dumps(row) + "\n" for row in rows[:2] + [renewal] + rows[2:]),
                                encoding="utf-8")
        expect_invalid(lambda: validate(1100), "expired guided second-pass assignment renewal")
        journal_path.write_bytes(original_journal)
        validate(1100)

    with tempfile.TemporaryDirectory() as raw:
        state = Path(raw)
        item_id = items["en"]
        assignment_id = "synthetic-adjudicator"
        reviewer_id = "adjudicator-en"
        server.append_jsonl(server._assignment_journal(state, "adjudicator"), {
            "assignmentID": assignment_id, "action": "claim", "reviewerID": reviewer_id,
            "itemID": item_id, "frameSHA256": frame["frameSHA256"],
            "auditDesignSHA256": design["auditDesignSHA256"], "epochSeconds": 1000,
            "expiresEpochSeconds": 1060,
        })
        server.append_jsonl(state / "timer-events.jsonl", {
            "assignmentID": assignment_id, "reviewerID": reviewer_id,
            "action": "start", "epochSeconds": 1000,
        })
        server.append_jsonl(state / "adjudications.jsonl", {
            "reviewerID": reviewer_id, "itemID": item_id,
            "frameSHA256": frame["frameSHA256"], "auditDesignSHA256": design["auditDesignSHA256"],
            "submittedAtUTC": "1970-01-01T00:16:45+00:00",
        })
        assert not server._settle_review_assignments(state, design, 1100, "adjudicator")
        timer = server.review_timer_summary(server.read_jsonl(state / "timer-events.jsonl"), design, now=1100)
        assert timer["byReviewer"] == {reviewer_id: 5}
        assert any(row["action"] == "complete" for row in server.read_jsonl(
            server._assignment_journal(state, "adjudicator")
        ))

    # Genuine cap crossing charges concurrent effort exactly once and closes
    # both assignment timers, including when no browser sends a pause.
    with tempfile.TemporaryDirectory() as raw:
        state = Path(raw)
        journal_path = server._assignment_journal(state, "second")
        timer_path = state / "timer-events.jsonl"
        for language, item_id in items.items():
            server.append_jsonl(journal_path, {
                "assignmentID": language, "action": "claim", "reviewerID": language,
                "itemID": item_id, "frameSHA256": frame["frameSHA256"],
                "auditDesignSHA256": design["auditDesignSHA256"], "epochSeconds": 1000,
                "expiresEpochSeconds": 1060,
            })
            server.append_jsonl(timer_path, {"assignmentID": language, "reviewerID": language,
                                            "action": "start", "epochSeconds": 1000})
        assert not server._settle_review_assignments(state, design, 1050, "second")
        validate(1050)
        timer = server.review_timer_summary(server.read_jsonl(timer_path), design, now=1050)
        assert timer["byReviewer"] == {"en": 50, "de": 50}
        assert timer["capReached"] and not timer["activeReviewers"]


if __name__ == "__main__":
    test_first_pass_stop_boundaries()
    test_first_pass_acceptance_cutoff_recovery()
    test_independent_review_timer_custody()
    test_operator_freeze_and_recover_interrupted_import()
