#!/usr/bin/env python3
"""Verify and bind a selected private development probability-audit package.

The output contains hashes and workload metadata only. No human responses,
book text, or machine reference labels are copied into the inventory.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import os
import subprocess
import tempfile
from collections import Counter
from pathlib import Path

from analyze_representative_book_probability_audit import _load_predictions, precision_preflight
from build_representative_book_development_automated_report import _resource_cost_summary
from build_representative_book_development_feasibility import build_feasibility_report
from build_representative_book_probability_audit import validate_design
from build_representative_book_reference import UPOS, validate_configuration_output
from freeze_representative_book_experiment import _safe_frame_documents
from representative_book_probability_audit_contract import (
    certificate_identity, development_package_path, digest, probability_audit_harness_sha256,
    read_development_source_bundles, require_hash, sha, validate_certificate, validate_frame_source_bundles,
    validate_reference_output, validate_run_dispositions,
    validate_development_producer_outputs,
)
from run_representative_book_checkpoint_exports import (
    AUDIT_MODE_BINDINGS, harness_sha256, validate_export,
)

INPUT_FILES = {
    "frame": "source-frame.json",
    "design": "audit-design.json",
    "configurations": "reference-configurations.json",
    "reference": "machine-reference.json",
    "certificate": "pre-output-certificate.json",
    "schedule": "scheduled-run-manifest.json",
    "bundles": "bundle-index.json",
    "preflight": "precision-preflight.json",
    "costs": "resource-costs.json",
}
RULES = "docs/plans/vocabulary-validation-evidence/representative-book-analysis-rules-v1.json"
RESERVATION = "docs/plans/vocabulary-validation-evidence/development-confirmation-reservation-v19.json"


def private_file(root: Path, path: Path, label: str) -> Path:
    """Confine all selected inputs and their nested references to one private root."""
    candidate = path if path.is_absolute() else root / path
    if ".." in path.parts:
        raise ValueError(f"{label} contains path traversal")
    resolved = candidate.resolve()
    if resolved == root or not resolved.is_relative_to(root):
        raise ValueError(f"{label} must stay within the selected private development root")
    if not candidate.is_relative_to(root):
        raise ValueError(f"{label} must stay within the selected private development root")
    for part in (candidate, *candidate.parents):
        if part == root:
            break
        if part.is_symlink():
            raise ValueError(f"{label} contains a symlink")
    if not resolved.is_file():
        raise ValueError(f"{label} missing from selected private development root")
    return resolved


def read_private(root: Path, path: Path, label: str) -> tuple[dict, str]:
    selected = private_file(root, path, label)
    raw = selected.read_bytes()
    value = json.loads(raw)
    if not isinstance(value, dict):
        raise ValueError(f"{label} must be an object")
    return value, hashlib.sha256(raw).hexdigest()


def reference_resource_evidence(configurations: dict) -> tuple[dict, dict]:
    """Verify the exact offline model bytes and return identities plus inspectable file evidence."""
    identities = {}
    files = {}
    for language, config in sorted(configurations.items()):
        if language not in {"en", "de"} or config.get("language") != language:
            raise ValueError("unexpected reference configuration language")
        model_root = Path(config["modelDirectory"])
        if not model_root.is_dir():
            raise ValueError(f"{language} pinned reference model directory missing")
        model_files = sorted(path for path in model_root.rglob("*.pt") if path.is_file())
        checksums = {str(path.relative_to(model_root)): sha(path) for path in model_files}
        if digest(checksums) != config["modelFilesSHA256"]:
            raise ValueError(f"{language} pinned Stanza model bytes changed")
        resources = model_root / "resources.json"
        if not resources.is_file() or sha(resources) != config["resourcesSHA256"]:
            raise ValueError(f"{language} pinned Stanza resources changed")
        if config["mappingPolicySHA256"] != digest(UPOS):
            raise ValueError(f"{language} reference POS mapping changed")
        identities[language] = {
            "configurationSHA256": digest(config),
            "modelFilesSHA256": config["modelFilesSHA256"],
            "resourcesSHA256": config["resourcesSHA256"],
            "mappingPolicySHA256": config["mappingPolicySHA256"],
        }
        files[language] = {
            "modelDirectory": str(model_root.resolve()),
            "resources": {"path": str(resources.resolve()), "sha256": config["resourcesSHA256"]},
            "modelFiles": [
                {
                    "relativePath": relative,
                    "path": str((model_root / relative).resolve()),
                    "sha256": checksum,
                }
                for relative, checksum in sorted(checksums.items())
            ],
        }
    return identities, files


def verify_reference_resources(configurations: dict) -> dict:
    """Check the exact offline model files without invoking Stanza or downloading data."""
    return reference_resource_evidence(configurations)[0]


def verify_independent_signoff(
    root: Path, signoff: Path, signature: Path, key: Path, trusted_key_sha: str,
    expected: dict,
) -> dict:
    """Accept only an externally pinned verifier key and exact selected-package signature."""
    selected = private_file(root, signoff, "validation-owner signoff")
    signed_bytes = selected.read_bytes()
    signed = json.loads(signed_bytes)
    signed_sha = hashlib.sha256(signed_bytes).hexdigest()
    if not isinstance(signed, dict):
        raise ValueError("validation-owner signoff must be an object")
    signature_path = private_file(root, signature, "independent verifier signature")
    signature_bytes = signature_path.read_bytes()
    require_hash(trusted_key_sha, "trusted verifier key SHA256")
    if any(part.is_symlink() for part in (key, *key.parents)) \
            or not key.is_file() or key.resolve().is_relative_to(root):
        raise ValueError("independent verifier key must be externally pinned outside private inputs")
    key_bytes = key.read_bytes()
    if hashlib.sha256(key_bytes).hexdigest() != trusted_key_sha:
        raise ValueError("independent verifier key must be externally pinned outside private inputs")
    required = {
        "schemaVersion": 1,
        "artifactKind": "developmentFidelityIntegritySignoff",
        "role": "development",
        "sampledScope": "sampledTextAndIndex",
        "fidelityDecision": "passed",
        "integrityDecision": "passed",
        **expected,
    }
    for field, required_value in required.items():
        if signed.get(field) != required_value:
            raise ValueError(f"independent signoff mismatch: {field}")
    if not isinstance(signed.get("validationOwnerID"), str) or not signed["validationOwnerID"] \
            or not isinstance(signed.get("independentVerifierID"), str) \
            or not signed["independentVerifierID"] \
            or signed["validationOwnerID"] == signed["independentVerifierID"]:
        raise ValueError("signoff requires distinct named validation owner and verifier")
    evidence_checks = []
    for label, path_field, hash_field in (
        ("validation-owner evidence", "validationEvidencePath", "validationEvidenceSHA256"),
        ("independent-verifier evidence", "independentVerificationEvidencePath",
         "independentVerificationEvidenceSHA256"),
    ):
        evidence_path = signed.get(path_field)
        if not isinstance(evidence_path, str) or not evidence_path:
            raise ValueError(f"{label} requires a private evidence path")
        evidence = private_file(root, Path(evidence_path), label)
        expected_sha = require_hash(signed.get(hash_field), hash_field)
        if evidence.stat().st_nlink != 1 or sha(evidence) != expected_sha:
            raise ValueError(f"{label} differs from signed evidence hash")
        evidence_checks.append((Path(evidence_path), label, expected_sha))
    with tempfile.TemporaryDirectory(prefix="development-signoff-") as temporary:
        snapshot = Path(temporary)
        for name, raw in (("signoff", signed_bytes), ("signature", signature_bytes), ("key", key_bytes)):
            (snapshot / name).write_bytes(raw)
        verified = subprocess.run(
            ["openssl", "pkeyutl", "-verify", "-pubin", "-inkey", str(snapshot / "key"),
             "-rawin", "-in", str(snapshot / "signoff"), "-sigfile", str(snapshot / "signature")],
            capture_output=True, check=False,
        )
    if verified.returncode:
        raise ValueError("independent verifier signature invalid for selected signoff bytes")
    if private_file(root, signoff, "validation-owner signoff") != selected \
            or private_file(root, signature, "independent verifier signature") != signature_path \
            or selected.stat().st_nlink != 1 or signature_path.stat().st_nlink != 1 \
            or selected.read_bytes() != signed_bytes or signature_path.read_bytes() != signature_bytes \
            or any(part.is_symlink() for part in (key, *key.parents)) \
            or key.read_bytes() != key_bytes or any(
                (evidence := private_file(root, path, label)).stat().st_nlink != 1
                or sha(evidence) != expected_sha for path, label, expected_sha in evidence_checks
            ):
        raise ValueError("independent signoff inputs changed during verification")
    return {"status": "independentlyVerified", "signoffFileSHA256": signed_sha,
            "signatureSHA256": hashlib.sha256(signature_bytes).hexdigest(), "trustedVerifierKeySHA256": trusted_key_sha,
            "validationOwnerID": signed["validationOwnerID"],
            "independentVerifierID": signed["independentVerifierID"]}


def _build_inventory(
    private_root: Path, repo_root: Path, *, schedule: Path | None = None,
    signoff: Path | None = None, signature: Path | None = None,
    verifier_key: Path | None = None, trusted_key_sha: str | None = None,
    include_feasibility: bool = False,
) -> tuple[dict, dict | None]:
    root = private_root.resolve()
    if private_root.is_symlink() or not root.is_dir() or "confirmatory" in root.parts:
        raise ValueError("select an existing private development root")
    repo = repo_root.resolve()
    paths = {name: root / filename for name, filename in INPUT_FILES.items()}
    if schedule is not None:
        paths["schedule"] = schedule
    certificate_input = read_private(root, paths["certificate"], "certificate")
    bound = "developmentProducerRunID" in certificate_input[0]
    if bound:
        # Retain the caller's lexical root for alias and traversal checks.
        development_package_path(private_root, private_root / INPUT_FILES["certificate"])
        for name, path in paths.items():
            selected = development_package_path(root, path if path.is_absolute() else root / path)
            if not selected.is_file() or selected.stat().st_nlink != 1:
                raise ValueError(f"{name} must be an independent regular file")
            paths[name] = selected
    loaded = {name: read_private(root, path, name) for name, path in paths.items()
              if name != "certificate"}
    loaded["certificate"] = certificate_input
    values = {name: result[0] for name, result in loaded.items()}
    hashes = {name: result[1] for name, result in loaded.items()}
    frame, design = values["frame"], values["design"]
    reference, cert, manifest = values["reference"], values["certificate"], values["schedule"]
    if frame.get("role") != "development" or frame.get("panel") != "ordinaryOccurrence":
        raise ValueError("inventory supports only development ordinary-occurrence evidence")
    validate_design(frame, design)
    validate_reference_output(reference, frame)
    validate_certificate(cert, phase="preOutput")
    validate_run_dispositions(manifest, frame["documents"])
    if manifest.get("role") != "development" or manifest.get("frameSHA256") != frame["frameSHA256"]:
        raise ValueError("scheduled run manifest differs from development frame")
    if cert["frameSHA256"] != frame["frameSHA256"] \
            or cert["auditDesignSHA256"] != design["auditDesignSHA256"] \
            or cert["frameDocuments"] != _safe_frame_documents(frame) \
            or cert["processingScope"] != frame["processingScope"] \
            or cert["languageProbeScope"] != frame["languageProbeScope"]:
        raise ValueError("original producer certificate differs from frozen development frame/design")
    if cert["referenceConfigurationSHA256"] != hashes["configurations"]:
        raise ValueError("reference configuration bytes differ from original certificate")
    if not {"machineReference", "checkpointExports", "analysis"} <= set(cert["actionAuthorization"]):
        raise ValueError("original producer certificate lacks machine diagnostic authorization")
    validate_configuration_output(frame, values["configurations"], reference)
    model_resources = verify_reference_resources(values["configurations"])
    bundles = values["bundles"]
    eligible = {doc["documentID"] for doc in frame["documents"] if doc["disposition"] == "eligible"}
    if set(bundles) != eligible:
        raise ValueError("private bundle inventory differs from selected eligible documents")
    def package_file(path: Path, label: str) -> Path:
        if bound:
            path = development_package_path(root, path if path.is_absolute() else root / path)
        selected = private_file(root, path, label)
        if bound and selected.stat().st_nlink != 1:
            raise ValueError(f"{label} must be an independent regular file")
        return selected
    selected_bundles = {doc_id: str(package_file(Path(path), f"bundle {doc_id}"))
                        for doc_id, path in bundles.items()}
    if bound:
        captured, bundle_binding = read_development_source_bundles(frame, selected_bundles)
    else:
        captured = {doc_id: Path(path).read_bytes() for doc_id, path in selected_bundles.items()}
        validate_frame_source_bundles(frame, selected_bundles, bundle_bytes=captured)
        bundle_binding = digest({doc_id: hashlib.sha256(raw).hexdigest() for doc_id, raw in captured.items()})
    bundle_hashes = {doc_id: hashlib.sha256(raw).hexdigest() for doc_id, raw in captured.items()}
    validate_development_producer_outputs(cert, manifest, reference, source_bundle_binding=bundle_binding)
    doc_by_id = {doc["documentID"]: doc for doc in frame["documents"]}
    historical_harnesses = cert.get("checkpointExportHarnessSHA256")
    if not isinstance(historical_harnesses, dict) or set(historical_harnesses) != {"A", "B", "C"}:
        raise ValueError("original producer certificate lacks checkpoint-specific harness identities")
    for checkpoint, expected_hash in historical_harnesses.items():
        require_hash(expected_hash, f"historical {checkpoint} harness")
    rows = []
    verified_predictions = {doc_id: {} for doc_id in eligible}
    captured_outputs = {}
    for row in sorted(manifest["runs"], key=lambda item: (item["documentID"], item["mode"])):
        doc = doc_by_id[row["documentID"]]
        status = row["status"]
        if doc["disposition"] != "eligible" and status != doc["disposition"]:
            raise ValueError("scheduled extraction disposition differs from source frame")
        if doc["disposition"] == "eligible" and status == "extractionFailure":
            raise ValueError("eligible source unexpectedly marked extraction failure")
        selected_row = {"documentID": doc["documentID"], "mode": row["mode"], "status": status,
                        "sourceSHA256": row["sourceSHA256"]}
        prediction_source = {"runStatus": status}
        if status in {"validOutput", "undetermined"}:
            output = package_file(Path(row["outputPath"]), "scheduled checkpoint output")
            raw = output.read_bytes()
            actual_sha = hashlib.sha256(raw).hexdigest()
            if actual_sha != row["outputSHA256"]:
                raise ValueError("scheduled checkpoint output bytes differ from frozen manifest")
            checkpoint, language_mode = AUDIT_MODE_BINDINGS[row["mode"]]
            bundle = json.loads(captured[doc["documentID"]])
            validate_export(output, checkpoint, language_mode, bundle, historical_harnesses[checkpoint], output_bytes=raw)
            snapshot_path = str(Path(row["outputPath"]))
            if snapshot_path in captured_outputs and captured_outputs[snapshot_path] != raw:
                raise ValueError("scheduled output changed during capture")
            captured_outputs[snapshot_path] = raw
            selected_row["outputSHA256"] = actual_sha
            prediction_source.update(path=snapshot_path, sha256=actual_sha)
        if doc["documentID"] in verified_predictions:
            verified_predictions[doc["documentID"]][row["mode"]] = prediction_source
        rows.append(selected_row)
    # The analyzer additionally validates per-occurrence UTF-16 identities and lexical records.
    predictions = _load_predictions(frame, verified_predictions, output_bytes=captured_outputs)
    preflight = precision_preflight(frame, design)
    if values["preflight"] != preflight:
        raise ValueError("design precision preflight differs from recomputed frozen design")
    _resource_cost_summary(values["costs"])
    current_harness = probability_audit_harness_sha256(repo)
    current_exporters = {checkpoint: harness_sha256(repo, checkpoint) for checkpoint in ("A", "B", "C")}
    rules_hash = sha(repo / RULES)
    reservation_hash = sha(repo / RESERVATION)
    selected_output_sha = digest(rows)
    contrast_support = {}
    for first, second in (("A-requested", "B-requested"), ("B-requested", "C-automatic")):
        observed = [predictions[item_id] for item_id in design["reviewOrder"]]
        contrast_support[f"{first}->{second}"] = {
            "drawnUniqueItems": len(observed),
            "unavailableInEitherMode": sum(
                item[first]["status"] == "unavailable" or item[second]["status"] == "unavailable"
                for item in observed
            ),
            "predictedStatusesFirst": dict(sorted(Counter(item[first]["status"] for item in observed).items())),
            "predictedStatusesSecond": dict(sorted(Counter(item[second]["status"] for item in observed).items())),
        }
    precision_binding = {
        "frameSHA256": frame["frameSHA256"],
        "auditDesignSHA256": design["auditDesignSHA256"],
        "referenceConfigurationFileSHA256": hashes["configurations"],
        "referenceOutputSHA256": reference["referenceOutputSHA256"],
        "referenceFileSHA256": hashes["reference"],
        "scheduledRunManifestSHA256": manifest["scheduledRunManifestSHA256"],
        "scheduledRunManifestFileSHA256": hashes["schedule"],
        "selectedOutputSHA256": selected_output_sha,
        "sourceBundleBindingSHA256": bundle_binding,
        "referenceResourcesBindingSHA256": digest(model_resources),
        "precisionPreflightSHA256": preflight["precisionPreflightSHA256"],
        "scheduledDrawSupport": contrast_support,
    }
    precision_binding["selectedPrecisionBindingSHA256"] = digest(precision_binding)
    signoff_expected = {
        "frameSHA256": frame["frameSHA256"],
        "auditDesignSHA256": design["auditDesignSHA256"],
        "referenceConfigurationFileSHA256": hashes["configurations"],
        "referenceFileSHA256": hashes["reference"],
        "referenceOutputSHA256": reference["referenceOutputSHA256"],
        "scheduledRunManifestSHA256": manifest["scheduledRunManifestSHA256"],
        "scheduledRunManifestFileSHA256": hashes["schedule"],
        "selectedOutputSHA256": selected_output_sha,
        "sourceBundleBindingSHA256": bundle_binding,
        "referenceResourcesBindingSHA256": digest(model_resources),
        "originalProducerCertificateFileSHA256": hashes["certificate"],
        "originalProducerCertificateSHA256": certificate_identity(cert),
        "selectedPrecisionBindingSHA256": precision_binding["selectedPrecisionBindingSHA256"],
    }
    gaps = []
    if cert["harnessSHA256"] != current_harness:
        gaps.append("currentAnalysisHarnessDiffersFromFrozenProducer")
    if historical_harnesses != current_exporters:
        gaps.append("currentCheckpointHarnessesDifferFromFrozenProducer")
    if rules_hash != cert["rulesSHA256"]:
        gaps.append("currentAnalysisRulesDifferFromFrozenProducer")
    if reservation_hash != cert["reservationInventorySHA256"]:
        gaps.append("currentReservationInventoryDiffersFromFrozenProducer")
    if "humanProbabilityReview" not in cert["actionAuthorization"]:
        gaps.append("humanProbabilityReviewNotAuthorized")
    if design["reviewBudget"]["status"] != "frozen":
        gaps.append("humanReviewBudgetNotFrozen")
    if not design["diagnosticIDs"]:
        gaps.append("diagnosticCalibrationNotPrepared")
    signoff_args = (signoff, signature, verifier_key, trusted_key_sha)
    if any(arg is not None for arg in signoff_args):
        if not all(arg is not None for arg in signoff_args):
            raise ValueError("independent signoff requires document, signature, trusted key and pinned key hash")
        signoff_result = verify_independent_signoff(
            root, signoff, signature, verifier_key, trusted_key_sha, signoff_expected,
        )
    else:
        signoff_result = {"status": "missing"}
        gaps.append("independentProducerFidelityIntegritySignoffMissing")
    result = {
        "schemaVersion": 1,
        "artifactKind": "privateDevelopmentAuditInputInventory",
        "evidenceRoute": "probabilityAudit",
        "role": "development",
        "status": "machineDiagnosticsAndSyntheticRehearsalOnly",
        "rawInputFileSHA256": hashes,
        "frameSHA256": frame["frameSHA256"],
        "auditDesignSHA256": design["auditDesignSHA256"],
        "referenceOutputSHA256": reference["referenceOutputSHA256"],
        "originalProducerCertificateSHA256": certificate_identity(cert),
        "scheduledRunManifestSHA256": manifest["scheduledRunManifestSHA256"],
        "documentCount": len(frame["documents"]),
        "documentDispositions": dict(sorted(Counter(doc["disposition"] for doc in frame["documents"]).items())),
        "reviewSlots": len(design["draws"]),
        "documentIdentity": [
            {"documentID": doc["documentID"], "sourceSHA256": doc["sourceSHA256"],
             "sampledTextSHA256": doc.get("sampledTextSHA256"),
             "bundleFileSHA256": bundle_hashes.get(doc["documentID"]),
             "occurrenceCount": doc["occurrenceCount"],
             "utf16SpanIdentitySHA256": digest([
                 [occ["itemID"], occ["sourceUnitNumber"], occ["sampledUnitIndex"],
                  occ["utf16Location"], occ["utf16Length"], occ["surface"], occ["contextFingerprint"]]
                 for occ in doc["occurrences"]
             ])}
            for doc in frame["documents"]
        ],
        "referenceResources": model_resources,
        "scheduledDispositions": dict(sorted(Counter(row["status"] for row in rows).items())),
        "selectedOutputs": rows,
        "selectedOutputSHA256": selected_output_sha,
        "sourceBundleBindingSHA256": bundle_binding,
        "historicalProducer": {"combinedHarnessSHA256": cert["harnessSHA256"],
                               "checkpointHarnessSHA256": historical_harnesses,
                               "rulesSHA256": cert["rulesSHA256"],
                               "reservationInventorySHA256": cert["reservationInventorySHA256"],
                               "authorizedActions": cert["actionAuthorization"]},
        "currentEnvironment": {"combinedHarnessSHA256": current_harness,
                               "checkpointHarnessSHA256": current_exporters,
                               "rulesSHA256": rules_hash,
                               "reservationInventorySHA256": reservation_hash},
        "designPrecisionPreflight": preflight,
        "selectedPrecisionBinding": precision_binding,
        "independentValidation": signoff_result,
        "gaps": gaps,
        "interpretation": "Machine-only, outcome-free selection binding. No human gold, fidelity approval or release decision is inferred.",
    }
    if not gaps:
        result["status"] = "packageValidatedForAuthorizedDevelopmentReviewPreparation"
    result["inventorySHA256"] = digest(result)
    feasibility = None
    if include_feasibility:
        feasibility = build_feasibility_report(
            frame, design, reference, manifest, cert,
            output_bytes=captured_outputs, costs=values["costs"],
        )
    return result, feasibility


def build_inventory(private_root: Path, repo_root: Path, **kwargs) -> dict:
    inventory, _ = _build_inventory(private_root, repo_root, **kwargs)
    return inventory


def build_inventory_with_feasibility(private_root: Path, repo_root: Path, **kwargs) -> tuple[dict, dict]:
    inventory, feasibility = _build_inventory(private_root, repo_root, include_feasibility=True, **kwargs)
    assert feasibility is not None
    return inventory, feasibility


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--private-root", type=Path, required=True)
    parser.add_argument("--repo-root", type=Path, default=Path(__file__).resolve().parents[1])
    parser.add_argument("--schedule", type=Path, help="explicit selected run manifest within private root")
    parser.add_argument("--signoff", type=Path)
    parser.add_argument("--signature", type=Path)
    parser.add_argument("--verifier-key", type=Path)
    parser.add_argument("--trusted-verifier-key-sha256")
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    root = args.private_root.resolve()
    output_candidate = args.output.absolute()
    output = output_candidate.resolve()
    if output == root or not output.is_relative_to(root) \
            or not output_candidate.is_relative_to(root) \
            or any(part.is_symlink() for part in (output_candidate, *output_candidate.parents)
                   if part != root and part.is_relative_to(root)):
        parser.error("output must stay inside selected private root")
    if output.exists():
        try:
            previous = json.loads(output.read_text(encoding="utf-8"))
        except (OSError, UnicodeError, json.JSONDecodeError) as exc:
            parser.error(f"output already exists and is not a valid inventory: {exc}")
        if not isinstance(previous, dict) or previous.get("artifactKind") != "privateDevelopmentAuditInputInventory":
            parser.error("output already exists and is not a development-audit inventory")
    inventory = build_inventory(
        args.private_root, args.repo_root, schedule=args.schedule,
        signoff=args.signoff, signature=args.signature,
        verifier_key=args.verifier_key, trusted_key_sha=args.trusted_verifier_key_sha256,
    )
    output.parent.mkdir(parents=True, exist_ok=True)
    temporary = None
    try:
        with tempfile.NamedTemporaryFile("w", encoding="utf-8", dir=output.parent,
                                         prefix=".inventory-", delete=False) as target:
            temporary = Path(target.name)
            json.dump(inventory, target, indent=2, ensure_ascii=False, sort_keys=True)
            target.write("\n")
            target.flush()
            os.fsync(target.fileno())
        os.replace(temporary, output)
    finally:
        if temporary is not None:
            temporary.unlink(missing_ok=True)
    print(f"{inventory['status']} | {inventory['inventorySHA256']}")
    print(f"{len(inventory['gaps'])} named gaps | private inventory written to {output}")


if __name__ == "__main__":
    main()
