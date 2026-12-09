#!/usr/bin/env python3
"""Synthetic checks for private development-audit input selection and custody."""
from __future__ import annotations

import copy
import hashlib
import json
import subprocess
import tempfile
from contextlib import ExitStack
from pathlib import Path
from unittest.mock import patch

import build_representative_book_development_audit_inventory as inventory
from representative_book_probability_audit_contract import MODES, digest, sha

REPO = Path(__file__).resolve().parents[1]
HASH = "a" * 64


def write_json(path: Path, value: dict) -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(value, sort_keys=True), encoding="utf-8")
    return path


def fixture(root: Path) -> dict:
    root.mkdir()
    doc = {
        "documentID": "doc-one", "sourceSHA256": HASH, "disposition": "eligible",
        "sampledTextSHA256": "b" * 64, "occurrenceCount": 1,
        "occurrences": [{
            "itemID": "item-one", "sourceUnitNumber": 1, "sampledUnitIndex": 0,
            "utf16Location": 1, "utf16Length": 4, "surface": "Word",
            "contextFingerprint": "c" * 64,
        }],
    }
    frame = {
        "role": "development", "panel": "ordinaryOccurrence", "frameSHA256": "d" * 64,
        "processingScope": "sampledTextAndIndex", "languageProbeScope": "sampledTextDiagnostic",
        "documents": [doc],
    }
    design = {
        "auditDesignSHA256": "e" * 64, "reviewOrder": ["item-one"],
        "draws": [{"itemID": "item-one"}], "diagnosticIDs": [],
        "reviewBudget": {"status": "calibrationRequired"},
    }
    configs = {"en": {"language": "en"}}
    preflight = {"precisionPreflightSHA256": "f" * 64}
    cert = {
        "frameSHA256": frame["frameSHA256"],
        "auditDesignSHA256": design["auditDesignSHA256"],
        "frameDocuments": [doc["documentID"]],
        "processingScope": frame["processingScope"],
        "languageProbeScope": frame["languageProbeScope"],
        "referenceConfigurationSHA256": sha(write_json(root / "reference-configurations.json", configs)),
        "actionAuthorization": ["machineReference", "checkpointExports", "analysis"],
        "harnessSHA256": HASH,
        "checkpointExportHarnessSHA256": {"A": HASH, "B": HASH, "C": HASH},
        "rulesSHA256": sha(REPO / inventory.RULES),
        "reservationInventorySHA256": sha(REPO / inventory.RESERVATION),
    }
    rows = []
    for mode in MODES:
        output = write_json(root / f"{mode}.json", {"records": [], "sourceSHA256": HASH})
        rows.append({
            "documentID": doc["documentID"], "mode": mode, "status": "validOutput",
            "sourceSHA256": HASH, "outputSHA256": sha(output), "outputPath": str(output),
        })
    manifest = {
        "schemaVersion": 1, "evidenceRoute": "probabilityAudit",
        "artifactKind": "scheduledRunManifest", "role": "development",
        "frameSHA256": frame["frameSHA256"], "runs": rows,
    }
    manifest["scheduledRunManifestSHA256"] = digest(manifest)
    write_json(root / "source-frame.json", frame)
    write_json(root / "audit-design.json", design)
    write_json(root / "machine-reference.json", {"referenceOutputSHA256": "1" * 64})
    write_json(root / "pre-output-certificate.json", cert)
    write_json(root / "scheduled-run-manifest.json", manifest)
    write_json(root / "bundle-index.json", {doc["documentID"]: str(write_json(root / "bundle.json", {"sampledTexts": ["Word"]}))})
    write_json(root / "precision-preflight.json", preflight)
    write_json(root / "resource-costs.json", {"schemaVersion": 1})
    return {"frame": frame, "design": design, "manifest": manifest, "certificate": cert,
            "preflight": preflight}


def build(root: Path, data: dict, *, with_feasibility=False, **kwargs):
    """Patch upstream scientific validation only, retaining real inventory checks."""
    captured = None

    def predictions(frame: dict, verified: dict, *, output_bytes: dict) -> dict:
        nonlocal captured
        captured = output_bytes
        assert set(verified) == {"doc-one"}
        assert set(verified["doc-one"]) == set(MODES)
        for source in verified["doc-one"].values():
            assert (root / source["path"]).resolve().is_relative_to(root)
            assert hashlib.sha256(output_bytes[source["path"]]).hexdigest() == source["sha256"]
        return {"item-one": {mode: {"status": "absent"} for mode in MODES}}

    with ExitStack() as stack:
        for name in (
            "validate_design", "validate_reference_output", "validate_certificate",
            "validate_configuration_output", "validate_frame_source_bundles",
            "validate_export", "_resource_cost_summary",
        ):
            stack.enter_context(patch.object(inventory, name))
        stack.enter_context(patch.object(inventory, "_safe_frame_documents", return_value=["doc-one"]))
        stack.enter_context(patch.object(inventory, "verify_reference_resources",
                                         return_value={"en": {"resourcesSHA256": HASH}}))
        stack.enter_context(patch.object(inventory, "precision_preflight", return_value=data["preflight"]))
        stack.enter_context(patch.object(inventory, "_load_predictions", side_effect=predictions))
        stack.enter_context(patch.object(inventory, "probability_audit_harness_sha256", return_value=HASH))
        stack.enter_context(patch.object(inventory, "harness_sha256", return_value=HASH))
        if with_feasibility:
            def feasibility(frame, design, reference, manifest, cert, *, output_bytes, costs):
                assert output_bytes is captured
                assert manifest == data["manifest"]
                assert costs == {"schemaVersion": 1}
                for row in manifest["runs"]:
                    assert hashlib.sha256(output_bytes[row["outputPath"]]).hexdigest() == row["outputSHA256"]
                return {"captured": True}

            stack.enter_context(patch.object(inventory, "build_feasibility_report", side_effect=feasibility))
            return inventory.build_inventory_with_feasibility(root, REPO, **kwargs)
        return inventory.build_inventory(root, REPO, **kwargs)


def expect_error(action, fragment: str) -> None:
    try:
        action()
    except (ValueError, TypeError) as exc:
        assert fragment in str(exc), str(exc)
    else:
        raise AssertionError(f"expected failure containing {fragment}")


def test_selected_inputs_and_tamper() -> None:
    with tempfile.TemporaryDirectory() as temporary:
        root = (Path(temporary) / "development").resolve()
        data = fixture(root)
        selected = build(root, data)
        assert selected["status"] == "machineDiagnosticsAndSyntheticRehearsalOnly"
        assert selected["documentCount"] == selected["reviewSlots"] == 1
        assert len(selected["selectedOutputs"]) == len(MODES)
        assert len(selected["gaps"]) == 4
        assert selected["selectedPrecisionBinding"]["sourceBundleBindingSHA256"] == selected["sourceBundleBindingSHA256"]
        assert selected["selectedPrecisionBinding"]["scheduledRunManifestFileSHA256"] == selected["rawInputFileSHA256"]["schedule"]
        combined, diagnostics = build(root, data, with_feasibility=True)
        assert combined == selected
        assert diagnostics == {"captured": True}

        manifest = copy.deepcopy(data["manifest"])
        manifest["runs"][0]["outputPath"] = Path(manifest["runs"][0]["outputPath"]).name
        manifest["scheduledRunManifestSHA256"] = digest({
            field: value for field, value in manifest.items() if field != "scheduledRunManifestSHA256"
        })
        write_json(root / "scheduled-run-manifest.json", manifest)
        _, diagnostics = build(root, dict(data, manifest=manifest), with_feasibility=True)
        assert diagnostics == {"captured": True}
        write_json(root / "scheduled-run-manifest.json", data["manifest"])

        output = root / "A-requested.json"
        original = output.read_bytes()
        output.write_bytes(original + b" ")
        expect_error(lambda: build(root, data), "scheduled checkpoint output bytes")
        output.write_bytes(original)

        bundle = root / "bundle.json"
        bundle.unlink()
        expect_error(lambda: build(root, data), "bundle doc-one missing")
        write_json(bundle, {"sampledTexts": ["Word"]})

        manifest = copy.deepcopy(data["manifest"])
        manifest["runs"][0]["outputPath"] = str(root.parent / "secret.json")
        manifest["scheduledRunManifestSHA256"] = digest({
            field: value for field, value in manifest.items() if field != "scheduledRunManifestSHA256"
        })
        write_json(root / "scheduled-run-manifest.json", manifest)
        expect_error(lambda: build(root, data), "selected private development root")
        write_json(root / "scheduled-run-manifest.json", data["manifest"])

        changed = copy.deepcopy(data["certificate"])
        changed["referenceConfigurationSHA256"] = "0" * 64
        write_json(root / "pre-output-certificate.json", changed)
        expect_error(lambda: build(root, data), "reference configuration bytes")
        write_json(root / "pre-output-certificate.json", data["certificate"])

        write_json(root / "precision-preflight.json", {"precisionPreflightSHA256": "0" * 64})
        expect_error(lambda: build(root, data), "precision preflight")


def test_role_and_path_boundaries() -> None:
    with tempfile.TemporaryDirectory() as temporary:
        root = (Path(temporary) / "development").resolve()
        data = fixture(root)
        frame = copy.deepcopy(data["frame"])
        frame["role"] = "confirmatory"
        write_json(root / "source-frame.json", frame)
        expect_error(lambda: build(root, data), "only development")
        write_json(root / "source-frame.json", data["frame"])
        expect_error(lambda: inventory.private_file(root, Path("../secret"), "test"), "path traversal")
        expect_error(lambda: inventory.private_file(root, Path("nested/../bundle.json"), "test"), "path traversal")
        (root / "bundle-alias.json").symlink_to(root / "bundle.json")
        expect_error(lambda: inventory.private_file(root, Path("bundle-alias.json"), "test"), "symlink")
        (root / "linked").symlink_to(root, target_is_directory=True)
        expect_error(lambda: inventory.private_file(root, Path("linked/bundle.json"), "test"), "symlink")
        (root.parent / "confirmatory").mkdir()
        expect_error(lambda: build(root.parent / "confirmatory", data), "private development root")


def test_independent_signoff() -> None:
    with tempfile.TemporaryDirectory() as temporary:
        root = (Path(temporary) / "development").resolve()
        data = fixture(root)
        result = build(root, data)
        owner_evidence = write_json(root / "fidelity.json", {"conclusion": "synthetic pass"})
        verifier_evidence = write_json(root / "verification.json", {"conclusion": "synthetic checked"})
        raw_hashes = result["rawInputFileSHA256"]
        signed = {
            "schemaVersion": 1, "artifactKind": "developmentFidelityIntegritySignoff",
            "role": "development", "sampledScope": "sampledTextAndIndex",
            "fidelityDecision": "passed", "integrityDecision": "passed",
            "frameSHA256": result["frameSHA256"],
            "auditDesignSHA256": result["auditDesignSHA256"],
            "referenceConfigurationFileSHA256": raw_hashes["configurations"],
            "referenceFileSHA256": raw_hashes["reference"],
            "referenceOutputSHA256": result["referenceOutputSHA256"],
            "scheduledRunManifestSHA256": result["scheduledRunManifestSHA256"],
            "scheduledRunManifestFileSHA256": raw_hashes["schedule"],
            "selectedOutputSHA256": result["selectedOutputSHA256"],
            "sourceBundleBindingSHA256": result["sourceBundleBindingSHA256"],
            "referenceResourcesBindingSHA256": result["selectedPrecisionBinding"]["referenceResourcesBindingSHA256"],
            "originalProducerCertificateFileSHA256": raw_hashes["certificate"],
            "originalProducerCertificateSHA256": result["originalProducerCertificateSHA256"],
            "selectedPrecisionBindingSHA256": result["selectedPrecisionBinding"]["selectedPrecisionBindingSHA256"],
            "validationOwnerID": "synthetic-owner", "independentVerifierID": "synthetic-verifier",
            "validationEvidencePath": str(owner_evidence), "validationEvidenceSHA256": sha(owner_evidence),
            "independentVerificationEvidencePath": str(verifier_evidence),
            "independentVerificationEvidenceSHA256": sha(verifier_evidence),
        }
        signoff_path = write_json(root / "signoff.json", signed)
        key = root.parent / "synthetic-private.pem"
        public = root.parent / "synthetic-public.pem"
        signature = root / "signoff.sig"
        subprocess.run(["openssl", "genpkey", "-algorithm", "ED25519", "-out", str(key)], check=True, capture_output=True)
        subprocess.run(["openssl", "pkey", "-in", str(key), "-pubout", "-out", str(public)], check=True, capture_output=True)
        subprocess.run(["openssl", "pkeyutl", "-sign", "-inkey", str(key), "-rawin",
                        "-in", str(signoff_path), "-out", str(signature)], check=True, capture_output=True)
        options = {"signoff": signoff_path, "signature": signature,
                   "verifier_key": public, "trusted_key_sha": sha(public)}
        checked = build(root, data, **options)
        assert checked["independentValidation"]["status"] == "independentlyVerified"
        assert "independentProducerFidelityIntegritySignoffMissing" not in checked["gaps"]
        expect_error(lambda: build(root, data, **(options | {"trusted_key_sha": HASH})),
                     "externally pinned")
        write_json(verifier_evidence, {"conclusion": "altered"})
        expect_error(lambda: build(root, data, **options), "independent-verifier evidence differs")
        write_json(verifier_evidence, {"conclusion": "synthetic checked"})
        signed["selectedOutputSHA256"] = "0" * 64
        write_json(signoff_path, signed)
        expect_error(lambda: build(root, data, **options), "independent signoff mismatch")


def main() -> None:
    test_selected_inputs_and_tamper()
    test_role_and_path_boundaries()
    test_independent_signoff()
    print("private development-audit inventory synthetic checks passed")


if __name__ == "__main__":
    main()
