#!/usr/bin/env python3
"""Verify independent, source-bound approval for development calibration only."""
from __future__ import annotations

import json
import subprocess
from pathlib import Path

from build_representative_book_development_audit_inventory import private_file
from representative_book_probability_audit_contract import digest, require_hash, sha


def verify_authorization(root: Path, campaign: dict, preparation: dict,
                         authorization: Path, signature: Path, verifier_key: Path,
                         trusted_key_sha256: str) -> dict:
    """Return a key-free receipt after checking an externally trusted signature.

    This approves calibration preparation only. It grants no browser session,
    reviewer qualification, probability review, or adjudication authority.
    """
    selected = private_file(root, authorization, "calibration authorization")
    signed_bytes = selected.read_bytes()
    signed = json.loads(signed_bytes)
    if not isinstance(signed, dict):
        raise ValueError("calibration authorization must be a JSON object")
    signature_path = private_file(root, signature, "calibration authorization signature")
    require_hash(trusted_key_sha256, "trusted calibration verifier key SHA256")
    if any(path.is_symlink() for path in (verifier_key, *verifier_key.parents)) \
            or not verifier_key.is_file() or verifier_key.resolve().is_relative_to(root) \
            or sha(verifier_key) != trusted_key_sha256:
        raise ValueError("calibration verifier key must be externally pinned outside private inputs")

    expected = {
        "schemaVersion": 1,
        "artifactKind": "developmentCalibrationAuthorization",
        "role": "development",
        "action": "humanCalibrationOnly",
        "decision": "approved",
        "campaignSHA256": campaign["campaignSHA256"],
        "frameSHA256": preparation["frameSHA256"],
        "originalAuditDesignSHA256": preparation["originalAuditDesignSHA256"],
        "calibrationAuditDesignSHA256": preparation["calibrationAuditDesignSHA256"],
        "preparationSHA256": preparation["preparationSHA256"],
        "independentReferenceFileSHA256": preparation["independentReferenceFileSHA256"],
        "rubricSHA256": preparation["rubricSHA256"],
    }
    for field, value in expected.items():
        if signed.get(field) != value:
            raise ValueError(f"calibration authorization identity mismatch: {field}")

    operator = signed.get("operatorID")
    verifier = signed.get("independentVerifierID")
    if not all(isinstance(value, str) and value.strip() for value in (operator, verifier)) \
            or operator == verifier:
        raise ValueError("calibration approval requires distinct named operator and verifier")
    for field in ("timingEstimatorProcedure", "adjudicationReserveProcedure"):
        if not isinstance(signed.get(field), str) or len(signed[field].strip()) < 30:
            raise ValueError(f"calibration approval requires a documented {field}")
    evidence_checks = []
    for label in ("operator", "independentVerifier"):
        evidence_path = signed.get(f"{label}EvidencePath")
        if not isinstance(evidence_path, str) or not evidence_path:
            raise ValueError(f"calibration approval requires {label} evidence")
        evidence = private_file(root, Path(evidence_path), f"{label} approval evidence")
        expected_sha = require_hash(signed.get(f"{label}EvidenceSHA256"),
                                    f"{label}EvidenceSHA256")
        if sha(evidence) != expected_sha:
            raise ValueError(f"{label} calibration approval evidence changed")
        evidence_checks.append((Path(evidence_path), label, expected_sha))

    assignments = signed.get("calibrationReviewers")
    if not isinstance(assignments, list) or not assignments:
        raise ValueError("calibration approval requires named reviewer assignments")
    reviewer_ids = set()
    languages = set()
    for assignment in assignments:
        if not isinstance(assignment, dict) or set(assignment) != {"actorID", "languages"}:
            raise ValueError("calibration approval contains malformed reviewer assignment")
        actor = assignment["actorID"]
        assigned = assignment["languages"]
        if not isinstance(actor, str) or not actor.strip() or actor in reviewer_ids \
                or actor in {operator, verifier} or not isinstance(assigned, list) \
                or not assigned or any(not isinstance(lang, str) for lang in assigned) \
                or len(assigned) != len(set(assigned)) \
                or set(assigned) - {"en", "de"}:
            raise ValueError("calibration approval contains invalid reviewer identities or languages")
        reviewer_ids.add(actor)
        languages.update(assigned)
    if languages != {"en", "de"}:
        raise ValueError("calibration approval must cover English and German")

    original_signature = sha(signature_path)
    original_key = sha(verifier_key)
    try:
        verified = subprocess.run(
            ["openssl", "pkeyutl", "-verify", "-pubin", "-inkey", str(verifier_key),
             "-rawin", "-in", str(selected), "-sigfile", str(signature_path)],
            capture_output=True, check=False,
        )
    except OSError as exc:
        raise ValueError("OpenSSL is required to verify signed calibration authorization") from exc
    if verified.returncode:
        raise ValueError("independent calibration authorization signature is invalid")
    if selected.read_bytes() != signed_bytes or sha(signature_path) != original_signature \
            or sha(verifier_key) != original_key:
        raise ValueError("signed calibration authorization inputs changed during verification")
    for path, label, expected_sha in evidence_checks:
        evidence = private_file(root, path, f"{label} approval evidence")
        if sha(evidence) != expected_sha:
            raise ValueError(f"{label} calibration approval evidence changed during verification")

    receipt = {
        "schemaVersion": 1,
        "artifactKind": "developmentCalibrationAuthorizationVerification",
        "role": "development",
        "action": "humanCalibrationOnly",
        "campaignSHA256": campaign["campaignSHA256"],
        "preparationSHA256": preparation["preparationSHA256"],
        "authorizationFileSHA256": sha(selected),
        "signatureSHA256": original_signature,
        "trustedVerifierKeySHA256": trusted_key_sha256,
        "assignedLanguages": sorted(languages),
        "assignedReviewerCount": len(reviewer_ids),
    }
    receipt["verificationSHA256"] = digest(receipt)
    return receipt
