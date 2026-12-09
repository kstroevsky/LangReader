#!/usr/bin/env python3
from __future__ import annotations

import argparse
import hashlib
import json
import os
import subprocess
import tempfile
from contextlib import ExitStack
from pathlib import Path

from prepare_representative_book_checkpoint_source import prepare_checkpoint_source
from representative_book_probability_audit_contract import (
    MODES as AUDIT_MODES,
    development_package_bundles,
    development_package_path,
    development_producer_binding,
    development_source_bundle_binding,
    read_development_source_bundles,
    digest as audit_digest,
    probability_audit_harness_sha256,
    validate_certificate as validate_audit_certificate,
    validate_development_regeneration_selection,
    validate_frame as validate_audit_frame,
    validate_run_dispositions,
)


CHECKPOINTS = {
    "A": "d74a198551f437814b6f305342c235523ecf8df3",
    "B": "ac321721cdd52d966cc859040106feb544a67735",
    "C": "970b049d7aa3a0770c6b9dfa84e6b40e6e327da9",
}
RUN_MODES = {
    "A": ("requested",),
    "B": ("requested",),
    "C": ("requested", "automatic"),
}
AUDIT_MODE_BINDINGS = {
    "A-requested": ("A", "requested"),
    "B-requested": ("B", "requested"),
    "C-requested": ("C", "requested"),
    "C-automatic": ("C", "automatic"),
}

CONFIRMATORY_RELEASE_BINDING_FILES = {
    "corpusManifestSHA256": "docs/plans/vocabulary-validation-evidence/representative-book-corpus-manifest-v1.json",
    "holdoutManifestSHA256": "docs/plans/vocabulary-validation-evidence/representative-book-holdout-manifest-v1.json",
    "endpointRegistrySHA256": "docs/plans/vocabulary-validation-evidence/representative-book-endpoint-registry-v1.json",
    "samplingAmendmentSHA256": "docs/plans/vocabulary-validation-evidence/representative-book-sampling-amendment-v1.json",
    "executionPrerequisitesSHA256": "docs/plans/vocabulary-validation-evidence/representative-book-execution-prerequisites-v1.json",
    "analysisCodeSHA256": "scripts/analyze_representative_book_checkpoints.py",
    "releaseAggregatorCodeSHA256": "scripts/aggregate_representative_book_release_evidence.py",
}
CONFIRMATORY_ANALYSIS_RULES = (
    "docs/plans/vocabulary-validation-evidence/representative-book-analysis-rules-v1.json"
)
CONFIRMATORY_RESERVATION_INVENTORY = (
    "docs/plans/vocabulary-validation-evidence/development-confirmation-reservation-v19.json"
)


def file_sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def _resolve_repo_artifact(repo: Path, raw_path: object, label: str) -> Path:
    if not isinstance(raw_path, str) or not raw_path.strip():
        raise ValueError(f"{label} is missing a frozen path")
    path = Path(raw_path)
    resolved = (path if path.is_absolute() else repo / path).resolve()
    try:
        resolved.relative_to(repo.resolve())
    except ValueError as error:
        raise ValueError(f"{label} escapes the repository") from error
    if not resolved.is_file():
        raise ValueError(f"{label} is missing: {resolved}")
    return resolved


def _validate_declared_artifact(repo: Path, value: object, label: str) -> tuple[Path, str]:
    if not isinstance(value, dict):
        raise ValueError(f"{label} is missing its frozen artifact record")
    expected = value.get("sha256")
    if not isinstance(expected, str) or len(expected) != 64:
        raise ValueError(f"{label} is missing a frozen SHA-256")
    path = _resolve_repo_artifact(repo, value.get("path"), label)
    actual = file_sha256(path)
    if actual != expected:
        raise ValueError(f"{label} differs from its frozen SHA-256")
    return path, actual


def validate_probability_audit_release_prerequisite_bindings(
    certificate: dict,
    repo: Path,
) -> None:
    """Recompute every confirmatory prerequisite that can authorize holdout execution."""
    # Import lazily because the freeze module imports harness_sha256 from this
    # module.  By execution time this module is fully initialized, so reusing
    # the canonical freeze validators here does not create an import-time cycle.
    from freeze_representative_book_experiment import (
        validate_confirmatory_release_prerequisites,
        validate_probability_audit_reservation_inventory,
    )

    bindings = certificate.get("releasePrerequisiteBindings")
    if not isinstance(bindings, dict):
        raise ValueError("probability-audit confirmation is missing release-prerequisite bindings")

    expected_hashes: dict[str, str] = {}
    for binding, relative in CONFIRMATORY_RELEASE_BINDING_FILES.items():
        path = repo / relative
        if not path.is_file():
            raise ValueError(f"confirmatory release prerequisite is missing: {relative}")
        expected_hashes[binding] = file_sha256(path)
    for binding, expected in expected_hashes.items():
        if bindings.get(binding) != expected:
            raise ValueError(
                f"confirmatory release-prerequisite binding {binding} differs from the actual frozen artifact"
            )

    rules_path = repo / CONFIRMATORY_ANALYSIS_RULES
    if not rules_path.is_file() or certificate.get("rulesSHA256") != file_sha256(rules_path):
        raise ValueError("confirmatory analysis rules differ from the pre-output certificate")
    reservation_path = repo / CONFIRMATORY_RESERVATION_INVENTORY
    if not reservation_path.is_file() \
            or certificate.get("reservationInventorySHA256") != file_sha256(reservation_path):
        raise ValueError("confirmatory reservation inventory differs from the pre-output certificate")

    corpus = json.loads(
        (repo / CONFIRMATORY_RELEASE_BINDING_FILES["corpusManifestSHA256"]).read_text(
            encoding="utf-8"
        )
    )
    holdout = json.loads(
        (repo / CONFIRMATORY_RELEASE_BINDING_FILES["holdoutManifestSHA256"]).read_text(
            encoding="utf-8"
        )
    )
    rules = json.loads(rules_path.read_text(encoding="utf-8"))
    endpoint_registry = json.loads(
        (repo / CONFIRMATORY_RELEASE_BINDING_FILES["endpointRegistrySHA256"]).read_text(
            encoding="utf-8"
        )
    )
    sampling_amendment = json.loads(
        (repo / CONFIRMATORY_RELEASE_BINDING_FILES["samplingAmendmentSHA256"]).read_text(
            encoding="utf-8"
        )
    )
    execution_prerequisites = json.loads(
        (repo / CONFIRMATORY_RELEASE_BINDING_FILES["executionPrerequisitesSHA256"]).read_text(
            encoding="utf-8"
        )
    )
    validated = validate_confirmatory_release_prerequisites(
        repo_root=repo,
        corpus=corpus,
        holdout=holdout,
        rules=rules,
        endpoint_registry=endpoint_registry,
        sampling_amendment=sampling_amendment,
        execution_prerequisites=execution_prerequisites,
    )

    reservation = json.loads(reservation_path.read_text(encoding="utf-8"))
    validate_probability_audit_reservation_inventory(reservation_path, reservation)
    if certificate.get("reservationID") != reservation.get("reservationID") \
            or certificate.get("reservationExecutionStatus") != reservation.get("executionStatus") \
            or certificate.get("reservationOutcomesInspected") \
            != reservation.get("freezeAndConsumption", {}).get("outcomesInspected"):
        raise ValueError("confirmatory reservation identity/state differs from the pre-output certificate")

    expected_bindings: dict[str, object] = {
        **expected_hashes,
        **validated["prerequisiteHashes"],
    }
    if set(bindings) != set(expected_bindings):
        raise ValueError("confirmatory release-prerequisite binding set differs from the frozen contract")
    for binding, expected in expected_bindings.items():
        if bindings.get(binding) != expected:
            raise ValueError(
                f"confirmatory release-prerequisite binding {binding} differs from the actual frozen artifact"
            )


def validate_probability_audit_execution_certificate(
    path: Path | None,
    frame: dict,
    repo: Path,
) -> dict:
    if path is None:
        raise ValueError("probability-audit checkpoint execution requires a pre-output certificate")
    certificate = json.loads(path.read_text(encoding="utf-8"))
    validate_audit_certificate(certificate, phase="preOutput")
    expected_purpose = (
        "developmentLimitedAudit" if frame.get("role") == "development"
        else "confirmatoryReleaseEvaluation"
    )
    if certificate.get("role") != frame.get("role") \
            or certificate.get("purpose") != expected_purpose \
            or certificate.get("frameSHA256") != frame.get("frameSHA256"):
        raise ValueError("probability-audit certificate belongs to another role/frame/purpose")
    if "checkpointExports" not in certificate.get("actionAuthorization", []):
        raise ValueError("probability-audit certificate did not authorize checkpoint exports")
    if certificate.get("harnessSHA256") != probability_audit_harness_sha256(repo):
        raise ValueError("probability-audit harness changed after pre-output freeze")
    expected_harnesses = {
        checkpoint: harness_sha256(repo, checkpoint) for checkpoint in CHECKPOINTS
    }
    if certificate.get("checkpointExportHarnessSHA256") != expected_harnesses:
        raise ValueError("checkpoint export harness changed after probability-audit freeze")
    if frame.get("role") == "confirmatory" \
            and certificate.get("legacyReleasePrerequisitesVerified") is not True:
        raise ValueError("probability-audit confirmation lacks frozen legacy release prerequisites")
    if frame.get("role") == "confirmatory":
        validate_probability_audit_release_prerequisite_bindings(certificate, repo)
    if "developmentProducerRunID" in certificate:
        from freeze_representative_book_experiment import (
            _safe_frame_documents, validate_probability_audit_reservation_inventory,
        )
        if frame.get("panel") != "ordinaryOccurrence" or any(
            certificate.get(field) != expected for field, expected in (
                ("frameDocuments", _safe_frame_documents(frame)),
                ("processingScope", frame.get("processingScope")),
                ("languageProbeScope", frame.get("languageProbeScope")),
            )
        ):
            raise ValueError("regeneration certificate differs from development ordinary-occurrence scope")
        from build_representative_book_probability_audit import validate_design
        root = path.absolute().parent
        if development_package_path(root, path) != root / "pre-output-certificate.json":
            raise ValueError("regeneration requires canonical private certificate")
        design_path = development_package_path(root, root / "audit-design.json")
        design = json.loads(design_path.read_bytes())
        validate_design(frame, design)
        if design["auditDesignSHA256"] != certificate["auditDesignSHA256"] \
                or design["reviewBudget"]["status"] != "frozen":
            raise ValueError("regeneration requires the exact frozen audit design")
        rules = repo / CONFIRMATORY_ANALYSIS_RULES
        reservation = repo / CONFIRMATORY_RESERVATION_INVENTORY
        if certificate["rulesSHA256"] != file_sha256(rules) \
                or certificate["reservationInventorySHA256"] != file_sha256(reservation):
            raise ValueError("regeneration rules or reservation differ from the current frozen inputs")
        validate_probability_audit_reservation_inventory(reservation, json.loads(reservation.read_text(encoding="utf-8")))
    return certificate


def checkpoint_harness_paths(repo: Path, checkpoint: str) -> list[Path]:
    return [
        repo / "scripts/representative_book_checkpoint_export_common.swift",
        repo / (
            "scripts/export_representative_book_checkpoint_a.swift"
            if checkpoint == "A"
            else "scripts/export_representative_book_checkpoint_bc.swift"
        ),
        repo / "scripts/run_representative_book_checkpoint_exports.py",
        repo / "scripts/prepare_representative_book_checkpoint_source.py",
        repo / "scripts/test_representative_book_checkpoint_reconciliation.swift",
    ]


def checkpoint_harness_evidence(repo: Path, checkpoint: str) -> tuple[str, list[tuple[Path, str]]]:
    digest = hashlib.sha256()
    files = []
    for path in checkpoint_harness_paths(repo, checkpoint):
        raw = path.read_bytes()
        digest.update(path.relative_to(repo).as_posix().encode())
        digest.update(b"\x00")
        digest.update(raw)
        digest.update(b"\x00")
        files.append((path, hashlib.sha256(raw).hexdigest()))
    return digest.hexdigest(), files


def harness_sha256(repo: Path, checkpoint: str) -> str:
    return checkpoint_harness_evidence(repo, checkpoint)[0]


def run(command: list[str], cwd: Path, **kwargs) -> subprocess.CompletedProcess:
    return subprocess.run(command, cwd=cwd, check=True, text=True, **kwargs)


def archive_checkpoint(repo: Path, revision: str, destination: Path, include_c_app: bool) -> None:
    paths = ["Sources/LeafReaderCore", "scripts/build_core_module.sh"]
    if include_c_app:
        paths.extend([
            "Sources/LeafReaderApp/VocabularyReview/AppleVocabularyLinguisticAnalyzer.swift",
            "Sources/LeafReaderApp/VocabularyReview/AppleVocabularyLanguageRecognizer.swift",
        ])
    archive = subprocess.Popen(
        ["git", "archive", revision, *paths],
        cwd=repo,
        stdout=subprocess.PIPE,
    )
    assert archive.stdout is not None
    try:
        subprocess.run(
            ["tar", "-x", "-C", str(destination)],
            cwd=repo,
            stdin=archive.stdout,
            check=True,
        )
    finally:
        archive.stdout.close()
    status = archive.wait()
    if status != 0:
        raise subprocess.CalledProcessError(status, archive.args)


def compile_exporter(
    repo: Path, checkpoint: str, revision: str, temp: Path, *, fidelity_test: bool = False
) -> Path:
    archived = temp / "source"
    archived.mkdir()
    archive_checkpoint(repo, revision, archived, include_c_app=checkpoint == "C")
    prepare_checkpoint_source(archived, checkpoint)
    build = temp / "build"
    build.mkdir()
    run(
        ["bash", "scripts/build_core_module.sh", str(build), "-O", "-warnings-as-errors"],
        cwd=archived,
        stdout=subprocess.DEVNULL,
    )

    output = temp / f"checkpoint-{checkpoint.lower()}-export"
    command = [
        "xcrun", "swiftc",
        "-O", "-warnings-as-errors", "-swift-version", "6", "-parse-as-library",
        "-package-name", "LeafReader",
        "-I", str(build), "-L", str(build), "-lLeafReaderCore",
        "-framework", "NaturalLanguage", "-framework", "CryptoKit",
        str(repo / "scripts/representative_book_checkpoint_export_common.swift"),
    ]
    if checkpoint == "A":
        command.append(str(repo / "scripts/export_representative_book_checkpoint_a.swift"))
    else:
        if checkpoint == "C":
            command.extend([
                "-D", "CHECKPOINT_C",
                str(archived / "Sources/LeafReaderApp/VocabularyReview/AppleVocabularyLinguisticAnalyzer.swift"),
                str(archived / "Sources/LeafReaderApp/VocabularyReview/AppleVocabularyLanguageRecognizer.swift"),
            ])
        command.append(str(repo / "scripts/export_representative_book_checkpoint_bc.swift"))
    command.extend(["-o", str(output)])
    run(command, cwd=repo)
    if fidelity_test and checkpoint in ("B", "C"):
        source_path = repo / "scripts/export_representative_book_checkpoint_bc.swift"
        source = source_path.read_text(encoding="utf-8")
        marker = "\n@main\nprivate enum CheckpointBCExporterCLI"
        if source.count(marker) != 1:
            raise ValueError("checkpoint B/C exporter entry-point boundary changed")
        fixture_source = temp / "reconciliation-fidelity.swift"
        fixture_source.write_text(
            source.split(marker, 1)[0] + "\n"
            + (repo / "scripts/test_representative_book_checkpoint_reconciliation.swift").read_text(),
            encoding="utf-8",
        )
        fixture_command = command[:command.index(str(source_path))]
        fixture_command += [str(fixture_source), "-o", str(temp / "reconciliation-fidelity")]
        run(fixture_command, cwd=repo)
        run([str(temp / "reconciliation-fidelity")], cwd=repo)
    return output


def validate_export(
    path: Path,
    checkpoint: str,
    language_mode: str,
    bundle: dict,
    harness_sha: str,
    *,
    output_bytes: bytes | None = None,
) -> None:
    value = json.loads(path.read_bytes() if output_bytes is None else output_bytes)
    run_id = f"{checkpoint}-{language_mode}"
    if value.get("schemaVersion") != 2:
        raise ValueError(f"{checkpoint}: unexpected export schema")
    if value.get("checkpoint") != {"id": checkpoint, "revision": CHECKPOINTS[checkpoint]}:
        raise ValueError(f"{checkpoint}: checkpoint provenance mismatch")
    if value.get("languageMode") != language_mode:
        raise ValueError(f"{run_id}: language mode mismatch")
    language_decision = value.get("languageDecision")
    if not isinstance(language_decision, dict) or language_decision.get("mode") != language_mode:
        raise ValueError(f"{run_id}: missing language decision")
    if language_decision.get("requestedLanguage") != bundle["languageCode"]:
        raise ValueError(f"{run_id}: requested-language provenance mismatch")
    if value.get("executionStatus") not in {"completed", "completedWithUndeterminedLanguage"}:
        raise ValueError(f"{run_id}: invalid execution status")
    if value.get("sourceSHA256") != bundle["sourceSHA256"]:
        raise ValueError(f"{checkpoint}: source hash mismatch")
    if value.get("annotationSHA256") != bundle["annotationSHA256"]:
        raise ValueError(f"{checkpoint}: annotation hash mismatch")
    if value.get("candidateSelectionPolicyVersion") != bundle["candidateSelectionPolicyVersion"]:
        raise ValueError(f"{checkpoint}: candidate-selection policy mismatch")
    if value.get("sampledTextSHA256") != bundle["sampledTextSHA256"]:
        raise ValueError(f"{checkpoint}: sampled-text hash mismatch")
    if value.get("sampledUnitNumbers") != bundle["sampledUnitNumbers"]:
        raise ValueError(f"{checkpoint}: sampled-unit mismatch")
    environment = value.get("environment")
    if not isinstance(environment, dict):
        raise ValueError(f"{checkpoint}: missing runtime environment provenance")
    for field in (
        "osVersion",
        "osBuildVersion",
        "machineArchitecture",
        "xcodeVersion",
        "swiftVersion",
        "naturalLanguageRuntime",
        "languageSelectionMode",
        "dictionaryAttestationState",
        "experimentHarnessSHA256",
    ):
        if not isinstance(environment.get(field), str) or not environment[field]:
            raise ValueError(f"{checkpoint}: runtime environment is missing {field}")
    if environment["experimentHarnessSHA256"] != harness_sha:
        raise ValueError(f"{checkpoint}: experiment harness hash mismatch")
    records = value.get("records")
    if not isinstance(records, list):
        raise ValueError(f"{run_id}: occurrence records must be an array")
    for row in records:
        for field in (
            "assignmentID", "physicalOccurrenceID", "sampledUnitIndex", "sourceUnitNumber",
            "utf16Location", "utf16Length", "surface", "requestedLanguage",
            "contextFingerprint", "providers", "analyses",
        ):
            if field not in row:
                raise ValueError(f"{run_id}: record missing {field}")

    split_events = value.get("splitEvents")
    if not isinstance(split_events, list):
        raise ValueError(f"{run_id}: splitEvents must be an array")
    if checkpoint == "A":
        if value.get("splitEventCapability") != "unavailableHistoricalBaseline":
            raise ValueError("A: historical baseline split-event capability changed")
        if split_events:
            raise ValueError("A: historical baseline must not emulate reconciler split events")
    else:
        if value.get("splitEventCapability") != "actualReconcilerEvents":
            raise ValueError(f"{run_id}: actual reconciler split-event capability is missing")
        decision_ids: set[str] = set()
        for event in split_events:
            decision_id = event.get("decisionID")
            if not isinstance(decision_id, str) or len(decision_id) != 64:
                raise ValueError(f"{run_id}: split event has invalid decisionID")
            if decision_id in decision_ids:
                raise ValueError(f"{run_id}: duplicate split decisionID")
            decision_ids.add(decision_id)
            members = event.get("memberPhysicalOccurrenceIDs")
            children = event.get("children")
            residuals = event.get("residualPhysicalOccurrenceIDs")
            if not isinstance(members, list) or not members:
                raise ValueError(f"{run_id}: split event has no complete membership")
            if not isinstance(children, list) or len(children) < 2 or not isinstance(residuals, list):
                raise ValueError(f"{run_id}: split event partition is incomplete")
            assigned = [
                occurrence_id
                for child in children
                for occurrence_id in child.get("assignedPhysicalOccurrenceIDs", [])
            ]
            if len(set(assigned + residuals)) != len(assigned) + len(residuals):
                raise ValueError(f"{run_id}: split event assigns one member more than once")
            if set(assigned) | set(residuals) != set(members):
                raise ValueError(f"{run_id}: split event membership does not equal children plus residuals")

    if checkpoint == "A":
        if any(row.get("resolutionState") is not None for row in records):
            raise ValueError("A: baseline must not emulate ADR-0001 resolution state")
        if any(row.get("assessmentIdentityPolicy") is not None for row in records):
            raise ValueError("A: baseline must not emulate ADR-0001 assessment identity policy")
    if checkpoint == "B" and any(row.get("detectedLanguage") is not None for row in records):
        raise ValueError("B: pre-ADR-0002 export unexpectedly contains detected language")
    if language_mode == "requested":
        if language_decision.get("status") != "resolved":
            raise ValueError(f"{run_id}: requested-language run did not resolve requested language")
        if language_decision.get("detectedLanguage") is not None:
            raise ValueError(f"{run_id}: requested-language run unexpectedly contains detection")
        if language_decision.get("routedLanguage") != bundle["languageCode"]:
            raise ValueError(f"{run_id}: requested-language run routed to another language")
    elif checkpoint == "C":
        status = language_decision.get("status")
        if status == "resolved":
            if not language_decision.get("detectedLanguage"):
                raise ValueError("C-automatic: resolved detection is missing detected language")
            if language_decision.get("routedLanguage") != language_decision.get("detectedLanguage"):
                raise ValueError("C-automatic: detected and routed languages differ")
        elif status == "undetermined":
            if language_decision.get("detectedLanguage") is not None \
                    or language_decision.get("routedLanguage") is not None:
                raise ValueError(
                    "C-automatic: undetermined detection must not fall back to requested/gold language"
                )
            if records or split_events:
                raise ValueError("C-automatic: undetermined language emitted lexical predictions")
            if value.get("executionStatus") != "completedWithUndeterminedLanguage":
                raise ValueError("C-automatic: undetermined language status is inconsistent")
        else:
            raise ValueError("C-automatic: invalid language decision status")


def validate_confirmatory_freeze(path: Path | None, bundle: dict, repo: Path) -> None:
    if path is None:
        raise ValueError(
            "confirmatory checkpoint execution requires --confirmatory-freeze after human gold and analysis rules are frozen"
        )
    freeze = json.loads(path.read_text(encoding="utf-8"))
    if freeze.get("evidenceRoute") == "probabilityAudit":
        validate_audit_certificate(freeze, phase="preOutput")
        if freeze.get("purpose") != "confirmatoryReleaseEvaluation" \
                or freeze.get("role") != "confirmatory":
            raise ValueError("probability-audit certificate cannot authorize confirmatory checkpoint execution")
        if "checkpointExports" not in freeze.get("actionAuthorization", []):
            raise ValueError("probability-audit certificate did not authorize checkpoint exports")
        if freeze.get("legacyReleasePrerequisitesVerified") is not True:
            raise ValueError("probability-audit confirmation lacks frozen legacy release prerequisites")
        validate_probability_audit_release_prerequisite_bindings(freeze, repo)
        if freeze.get("harnessSHA256") != probability_audit_harness_sha256(repo):
            raise ValueError("probability-audit harness changed after pre-output freeze")
        if bundle.get("evidenceRoute") != "probabilityAudit" \
                or bundle.get("frameSHA256") != freeze.get("frameSHA256"):
            raise ValueError("confirmatory sample bundle is not bound to the probability-audit frame")
        document_id = bundle.get("documentID")
        if not isinstance(document_id, str) or not document_id:
            raise ValueError("probability-audit sample bundle requires a frozen documentID")
        expected = {
            "documentID": document_id,
            "sourceSHA256": bundle.get("sourceSHA256"),
            "sampledTextSHA256": bundle.get("sampledTextSHA256"),
            "candidateSelectionPolicyVersion": bundle.get("candidateSelectionPolicyVersion"),
            "panel": bundle.get("panel"),
        }
        if not any(
            all(row.get(key) == value for key, value in expected.items())
            for row in freeze.get("frameDocuments", [])
        ):
            raise ValueError("confirmatory sample bundle differs from the frozen probability-audit frame")
        expected_harnesses = {
            checkpoint: harness_sha256(repo, checkpoint) for checkpoint in CHECKPOINTS
        }
        if freeze.get("checkpointExportHarnessSHA256") != expected_harnesses:
            raise ValueError("checkpoint export harness changed after probability-audit freeze")
        return
    if freeze.get("status") != "frozen":
        raise ValueError("confirmatory freeze record is not frozen")
    if freeze.get("checkpoints") != CHECKPOINTS:
        raise ValueError("confirmatory freeze record does not match checkpoint A/B/C revisions")
    for field in (
        "corpusManifestSHA256",
        "analysisRulesSHA256",
        "analysisCodeSHA256",
        "holdoutManifestSHA256",
    ):
        value = freeze.get(field)
        if not isinstance(value, str) or len(value) != 64:
            raise ValueError(f"confirmatory freeze record is missing {field}")
    gold_hashes = freeze.get("goldManifestSHA256ByPanel")
    if not isinstance(gold_hashes, dict) or set(gold_hashes) != {
        "ordinaryOccurrence",
        "representative",
    }:
        raise ValueError("confirmatory freeze record is missing both frozen gold panels")
    if any(not isinstance(value, str) or len(value) != 64 for value in gold_hashes.values()):
        raise ValueError("confirmatory freeze gold manifest hashes are invalid")
    documents = freeze.get("documents")
    if not isinstance(documents, list):
        raise ValueError("confirmatory freeze record is missing frozen document/sample provenance")
    expected = {
        "sourceSHA256": bundle["sourceSHA256"],
        "annotationSHA256": bundle["annotationSHA256"],
        "sampledTextSHA256": bundle["sampledTextSHA256"],
        "candidateSelectionPolicyVersion": bundle["candidateSelectionPolicyVersion"],
    }
    panel = bundle.get("panel")
    if panel not in {"ordinaryOccurrence", "representative"}:
        raise ValueError("confirmatory sample bundle is missing a frozen scoring panel")
    expected["panel"] = panel
    if not any(all(row.get(key) == value for key, value in expected.items()) for row in documents):
        raise ValueError("confirmatory sample bundle is not part of the frozen gold population")
    sampling_policies = freeze.get("samplingPolicies")
    if not isinstance(sampling_policies, dict) \
            or bundle.get("candidateSelectionPolicyVersion") != sampling_policies.get(panel):
        raise ValueError("confirmatory sample bundle does not use its frozen panel sampling policy")
    expected_harnesses = {
        checkpoint: harness_sha256(repo, checkpoint) for checkpoint in CHECKPOINTS
    }
    if freeze.get("checkpointExportHarnessSHA256") != expected_harnesses:
        raise ValueError("checkpoint export harness changed after confirmatory freeze")


def run_bundle_with_exporters(
    repo: Path,
    bundle_path: Path,
    output_dir: Path,
    checkpoints: list[str],
    executables: dict[str, Path],
    confirmatory_freeze: Path | None = None,
) -> None:
    bundle = json.loads(bundle_path.read_text(encoding="utf-8"))
    if bundle.get("dataRole") == "confirmatory":
        validate_confirmatory_freeze(confirmatory_freeze, bundle, repo)
    output_dir.mkdir(parents=True, exist_ok=True)
    for checkpoint in checkpoints:
        revision = CHECKPOINTS[checkpoint]
        harness_sha = harness_sha256(repo, checkpoint)
        for language_mode in RUN_MODES[checkpoint]:
            output = output_dir / f"checkpoint-{checkpoint.lower()}-{language_mode}.json"
            run(
                [
                    str(executables[checkpoint]),
                    str(bundle_path),
                    str(output),
                    checkpoint,
                    revision,
                    harness_sha,
                    language_mode,
                ],
                cwd=repo,
            )
            validate_export(output, checkpoint, language_mode, bundle, harness_sha)
            print(f"validated checkpoint {checkpoint} {language_mode}: {output}")


def export_bundles(
    repo: Path,
    bundle_paths: list[Path],
    output_dir: Path,
    checkpoints: list[str],
    confirmatory_freeze: Path | None = None,
    fidelity_test: bool = False,
) -> None:
    bundles = [
        (path, json.loads(path.read_text(encoding="utf-8")))
        for path in bundle_paths
    ]
    aliases = [value.get("documentAlias") for _, value in bundles]
    if any(not isinstance(alias, str) or not alias for alias in aliases):
        raise ValueError("every sample bundle must have a non-empty documentAlias")
    if len(set(aliases)) != len(aliases):
        raise ValueError("sample bundle documentAlias values must be unique in a batch")

    with ExitStack() as stack:
        executables: dict[str, Path] = {}
        for checkpoint in checkpoints:
            raw_temp = stack.enter_context(
                tempfile.TemporaryDirectory(
                    prefix=f"leafreader-checkpoint-{checkpoint.lower()}-"
                )
            )
            executables[checkpoint] = compile_exporter(
                repo,
                checkpoint,
                CHECKPOINTS[checkpoint],
                Path(raw_temp),
                fidelity_test=fidelity_test,
            )

        multiple = len(bundle_paths) > 1
        for (bundle_path, bundle), alias in zip(bundles, aliases):
            destination = output_dir / alias if multiple else output_dir
            if bundle.get("dataRole") == "confirmatory":
                validate_confirmatory_freeze(confirmatory_freeze, bundle, repo)
            run_bundle_with_exporters(
                repo,
                bundle_path,
                destination,
                checkpoints,
                executables,
                confirmatory_freeze,
            )


def export_bundle(
    repo: Path,
    bundle_path: Path,
    output_dir: Path,
    checkpoints: list[str],
    confirmatory_freeze: Path | None = None,
    fidelity_test: bool = False,
) -> None:
    export_bundles(
        repo,
        [bundle_path],
        output_dir,
        checkpoints,
        confirmatory_freeze,
        fidelity_test=fidelity_test,
    )


def export_probability_audit_schedule(
    repo: Path,
    frame: dict,
    bundle_index: dict[str, str],
    output_dir: Path,
    manifest_output: Path,
    execution_certificate: Path | None = None,
) -> dict:
    """Execute/account for every frozen document × mode in a probability audit.

    Source/extraction failures remain explicit scheduled rows. Build failures are
    infrastructure failures. A deterministic exporter failure/invalid output on
    a valid source is a model failure. C-automatic unresolved language retains
    its validated output artifact but is typed `undetermined`.
    """
    validate_audit_frame(frame)
    certificate = validate_probability_audit_execution_certificate(execution_certificate, frame, repo)
    producer_binding = None
    captured_bundles = None
    if "developmentProducerRunID" in certificate:
        root = execution_certificate.absolute().parent
        if execution_certificate.name != "pre-output-certificate.json":
            raise ValueError("producer certificate requires its canonical package filename")
        development_package_path(root, execution_certificate)
        manifest_output = development_package_path(root, manifest_output)
        output_dir = development_package_path(root, output_dir)
        if manifest_output != root / "scheduled-run-manifest.json" or output_dir != root / "checkpoint-exports":
            raise ValueError("regeneration requires the canonical scheduled manifest and checkpoint-exports destinations")
        bundle_index = development_package_bundles(root, bundle_index)
        if manifest_output.exists() or manifest_output.is_symlink():
            raise ValueError("regeneration requires a new scheduled manifest destination")
        for document in frame["documents"]:
            document_id = document["documentID"]
            if not document_id or Path(document_id).name != document_id or document_id in {".", ".."}:
                raise ValueError("unsafe document identifier for regeneration output")
        captured_bundles, source_binding = read_development_source_bundles(frame, bundle_index)
        producer_binding = development_producer_binding(certificate, source_binding)
        selection = validate_development_regeneration_selection(root, frame, bundle_index, certificate, producer_binding)
        output_dir.mkdir(mode=0o700, parents=True, exist_ok=False)
    else:
        output_dir.mkdir(parents=True, exist_ok=True)
    compile_errors: dict[str, str] = {}
    rows: list[dict] = []
    with ExitStack() as stack:
        executables: dict[str, Path] = {}
        for checkpoint in CHECKPOINTS:
            raw_temp = stack.enter_context(
                tempfile.TemporaryDirectory(prefix=f"leafreader-audit-{checkpoint.lower()}-")
            )
            try:
                executables[checkpoint] = compile_exporter(
                    repo,
                    checkpoint,
                    CHECKPOINTS[checkpoint],
                    Path(raw_temp),
                )
            except (subprocess.CalledProcessError, OSError, ValueError) as error:
                compile_errors[checkpoint] = f"checkpoint exporter unavailable: {error}"

        for document in frame["documents"]:
            document_id = document["documentID"]
            if document["disposition"] in {"extractionFailure", "noEligibleTokens"}:
                for mode in AUDIT_MODES:
                    rows.append({
                        "documentID": document_id,
                        "mode": mode,
                        "status": document["disposition"],
                        "sourceSHA256": document["sourceSHA256"],
                        "reason": document.get("failureReason") or (
                            "no eligible occurrences in source frame" if document["disposition"] == "noEligibleTokens"
                            else "source frame extraction failed"
                        ),
                    })
                continue

            bundle_path_raw = bundle_index.get(document_id)
            if not bundle_path_raw:
                for mode in AUDIT_MODES:
                    rows.append({
                        "documentID": document_id,
                        "mode": mode,
                        "status": "infrastructureFailure",
                        "sourceSHA256": document["sourceSHA256"],
                        "reason": "no sample bundle supplied for scheduled readable source",
                    })
                continue
            source_bundle = json.loads(
                Path(bundle_path_raw).read_bytes() if captured_bundles is None else captured_bundles[document_id]
            )
            expected = {
                "sourceSHA256": document["sourceSHA256"],
                "sampledTextSHA256": document.get("sampledTextSHA256"),
                "candidateSelectionPolicyVersion": document.get("candidateSelectionPolicyVersion"),
            }
            if any(source_bundle.get(field) != value for field, value in expected.items()):
                raise ValueError(
                    f"{document_id}: sample bundle identity differs from frozen source frame"
                )
            bound_bundle = dict(source_bundle)
            bound_bundle.update({
                "documentID": document_id,
                "evidenceRoute": "probabilityAudit",
                "frameSHA256": frame["frameSHA256"],
                "panel": frame["panel"],
                "dataRole": frame["role"],
            })
            bound_path = output_dir / document_id / "bound-sample-bundle.json"
            bound_path.parent.mkdir(parents=True, exist_ok=True)
            bound_path.write_text(
                json.dumps(bound_bundle, ensure_ascii=False, indent=2, sort_keys=True) + "\n",
                encoding="utf-8",
            )
            if frame["role"] == "confirmatory":
                validate_confirmatory_freeze(execution_certificate, bound_bundle, repo)

            for mode in AUDIT_MODES:
                checkpoint, language_mode = AUDIT_MODE_BINDINGS[mode]
                base_row = {
                    "documentID": document_id,
                    "mode": mode,
                    "sourceSHA256": document["sourceSHA256"],
                }
                if checkpoint in compile_errors:
                    rows.append({
                        **base_row,
                        "status": "infrastructureFailure",
                        "reason": compile_errors[checkpoint],
                    })
                    continue
                output = bound_path.parent / f"checkpoint-{checkpoint.lower()}-{language_mode}.json"
                harness_sha = harness_sha256(repo, checkpoint)
                try:
                    run(
                        [
                            str(executables[checkpoint]),
                            str(bound_path),
                            str(output),
                            checkpoint,
                            CHECKPOINTS[checkpoint],
                            harness_sha,
                            language_mode,
                        ],
                        cwd=repo,
                        stdout=subprocess.DEVNULL,
                        stderr=subprocess.PIPE,
                    )
                    output_bytes = output.read_bytes()
                    validate_export(output, checkpoint, language_mode, bound_bundle, harness_sha, output_bytes=output_bytes)
                    exported = json.loads(output_bytes)
                    output_hash = hashlib.sha256(output_bytes).hexdigest()
                    if exported.get("executionStatus") == "completedWithUndeterminedLanguage":
                        rows.append({
                            **base_row,
                            "status": "undetermined",
                            "reason": "C-automatic language detection was undetermined",
                            "outputSHA256": output_hash,
                            "outputPath": str(output),
                        })
                    else:
                        rows.append({
                            **base_row,
                            "status": "validOutput",
                            "outputSHA256": output_hash,
                            "outputPath": str(output),
                        })
                except subprocess.CalledProcessError as error:
                    reason = (error.stderr or "").strip()
                    rows.append({
                        **base_row,
                        "status": "modelFailure",
                        "reason": reason[-2000:] or f"exporter exited with status {error.returncode}",
                    })
                except (OSError, ValueError, json.JSONDecodeError) as error:
                    rows.append({
                        **base_row,
                        "status": "modelFailure",
                        "reason": f"invalid scheduled model output: {error}",
                    })
    manifest = {
        "schemaVersion": 1,
        "evidenceRoute": "probabilityAudit",
        "artifactKind": "scheduledRunManifest",
        "frameSHA256": frame["frameSHA256"],
        "role": frame["role"],
        "runs": rows,
    }
    if producer_binding is not None:
        if development_source_bundle_binding(frame, bundle_index) != producer_binding["sourceBundleBindingSHA256"]:
            raise ValueError("source bundles changed during development regeneration")
        if validate_probability_audit_execution_certificate(execution_certificate, frame, repo) != certificate:
            raise ValueError("pre-output certificate changed during development regeneration")
        if validate_development_regeneration_selection(root, frame, bundle_index, certificate, producer_binding) != selection:
            raise ValueError("regeneration selection changed during checkpoint exports")
        manifest["developmentProducerBinding"] = producer_binding
    manifest["scheduledRunManifestSHA256"] = audit_digest(manifest)
    validate_run_dispositions(manifest, frame["documents"])
    manifest_output.parent.mkdir(parents=True, exist_ok=True)
    manifest_text = json.dumps(manifest, ensure_ascii=False, indent=2, sort_keys=True) + "\n"
    if producer_binding is not None:
        with os.fdopen(os.open(manifest_output, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600), "w", encoding="utf-8") as handle:
            handle.write(manifest_text)
            handle.flush()
            os.fsync(handle.fileno())
    else:
        manifest_output.write_text(manifest_text, encoding="utf-8")
    return manifest


def write_self_test_bundle(path: Path) -> None:
    texts = [
        "They record the record every day. The record can record another event.",
        "A bright light can light the room while the light remains visible.",
    ]
    joined = "\n\x1e\n".join(texts)
    value = {
        "schemaVersion": 1,
        "documentAlias": "checkpoint-export-self-test",
        "sourceSHA256": "0" * 64,
        "annotationSHA256": "1" * 64,
        "candidateSelectionPolicyVersion": "representative-book-challenge-v3",
        "sampledTextSHA256": hashlib.sha256(joined.encode()).hexdigest(),
        "languageCode": "en",
        "documentFormat": "pdf",
        "dataRole": "development",
        "sourceUnitKind": "synthetic-unit",
        "sourceUnitCount": 2,
        "sampledUnitNumbers": [1, 2],
        "sampledTexts": texts,
        "containsExtractedProse": True,
    }
    path.write_text(json.dumps(value, indent=2, sort_keys=True) + "\n", encoding="utf-8")


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--bundle", type=Path, action="append")
    parser.add_argument("--output-dir", type=Path)
    parser.add_argument("--checkpoint", choices=["A", "B", "C", "all"], default="all")
    parser.add_argument("--confirmatory-freeze", type=Path)
    parser.add_argument("--execution-certificate", type=Path)
    parser.add_argument("--audit-frame", type=Path)
    parser.add_argument("--audit-bundle-index", type=Path)
    parser.add_argument("--audit-run-manifest", type=Path)
    parser.add_argument("--self-test", action="store_true")
    args = parser.parse_args()
    if args.confirmatory_freeze and args.execution_certificate:
        parser.error("use only one of --confirmatory-freeze or --execution-certificate")
    repo = Path(__file__).resolve().parents[1]
    checkpoints = list(CHECKPOINTS) if args.checkpoint == "all" else [args.checkpoint]

    if args.self_test:
        with tempfile.TemporaryDirectory(prefix="leafreader-checkpoint-export-self-test-") as raw_temp:
            temp = Path(raw_temp)
            bundle = temp / "bundle.json"
            write_self_test_bundle(bundle)
            export_bundle(repo, bundle, temp / "out", checkpoints, fidelity_test=True)
        print("representative-book checkpoint exporter self-test passed")
        return 0

    if args.audit_frame or args.audit_bundle_index or args.audit_run_manifest:
        if args.checkpoint != "all":
            parser.error("probability-audit execution always schedules all A/B/C run modes")
        if not args.audit_frame or not args.audit_bundle_index or not args.audit_run_manifest or not args.output_dir:
            parser.error(
                "probability-audit execution requires --audit-frame, --audit-bundle-index, "
                "--audit-run-manifest, and --output-dir"
            )
        certificate = args.execution_certificate or args.confirmatory_freeze
        if certificate is None:
            parser.error("probability-audit execution requires a pre-output certificate")
        if "developmentProducerRunID" in json.loads(certificate.read_bytes()):
            root = certificate.absolute().parent
            for path, filename in (
                (certificate, "pre-output-certificate.json"),
                (args.audit_frame, "source-frame.json"),
                (args.audit_bundle_index, "bundle-index.json"),
                (args.audit_run_manifest, "scheduled-run-manifest.json"),
                (args.output_dir, "checkpoint-exports"),
            ):
                if development_package_path(root, path) != root / filename:
                    raise ValueError("regeneration requires canonical private package paths")
        export_probability_audit_schedule(
            repo,
            json.loads(args.audit_frame.read_text(encoding="utf-8")),
            json.loads(args.audit_bundle_index.read_text(encoding="utf-8")),
            args.output_dir.absolute(),
            args.audit_run_manifest.absolute(),
            certificate.absolute() if certificate else None,
        )
        print(f"wrote probability-audit scheduled run manifest: {args.audit_run_manifest}")
        return 0

    if not args.bundle or not args.output_dir:
        parser.error("--bundle and --output-dir are required")
    certificate = args.execution_certificate or args.confirmatory_freeze
    export_bundles(
        repo,
        [path.resolve() for path in args.bundle],
        args.output_dir.resolve(),
        checkpoints,
        certificate.resolve() if certificate else None,
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
