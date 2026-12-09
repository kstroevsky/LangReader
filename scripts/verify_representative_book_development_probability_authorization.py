#!/usr/bin/env python3
"""Verify distinct probability-review authority over a validated development proposal."""
from __future__ import annotations

import hashlib
import json
import subprocess
import tempfile
from pathlib import Path

from build_representative_book_development_audit_inventory import private_file
from representative_book_probability_audit_contract import digest, require_hash, sha


def qualified_staff(calibration: dict, source_log: dict) -> list[dict]:
    """Bind qualification and registration to the independently authorized identities."""
    assigned = {row["actorID"]: row["languages"] for row in calibration["calibrationReviewers"]}
    registered = {}
    for row in source_log["reviewers"]:
        actor, language = row["reviewerID"], row["proficiencyLanguage"]
        if actor in registered or language not in assigned.get(actor, []):
            raise ValueError("calibration registration differs from signed staffing")
        registered[actor] = language
    eligible = []
    seen = set()
    for row in source_log["qualifications"]:
        actor, language = row["reviewerID"], row["language"]
        if actor in seen or registered.get(actor) != language \
                or row["independentVerification"]["verifierID"] != calibration["independentVerifierID"]:
            raise ValueError("qualification differs from signed staffing or verifier")
        seen.add(actor)
        if row["status"] == "qualified":
            eligible.append({"actorID": actor, "language": language,
                             "qualificationSHA256": require_hash(row["qualificationSHA256"], "qualification")})
    if seen != set(registered):
        raise ValueError("calibration staffing has incomplete qualification evidence")
    return sorted(eligible, key=lambda row: (row["language"], row["actorID"]))


def validate_probability_staffing(proposal: dict, assignments: object) -> None:
    """Require available, distinct qualified first, second and adjudication staff in EN/DE."""
    if not isinstance(assignments, list) or not assignments:
        raise ValueError("probability approval requires explicit reviewer assignments")
    eligible = {row["actorID"]: row["language"] for row in proposal["qualifiedStaff"]}
    # These actors have access to the private validation and approval evidence.
    for field in ("operatorID", "independentVerifierID", "validationOwnerID"):
        eligible.pop(proposal[field], None)
    required = {(language, role) for language in ("en", "de")
                for role in ("first", "second", "adjudicator")}
    coverage, actors = set(), set()
    for row in assignments:
        if not isinstance(row, dict) or set(row) != {"actorID", "language", "role"}:
            raise ValueError("malformed probability staffing assignment")
        actor, language, role = row["actorID"], row["language"], row["role"]
        if not all(isinstance(value, str) for value in (actor, language, role)) \
                or actor in actors or eligible.get(actor) != language \
                or (language, role) not in required:
            raise ValueError("probability assignments require distinct qualified language-scoped actors")
        actors.add(actor)
        coverage.add((language, role))
    if coverage != required:
        raise ValueError("probability staffing requires first, independent second and adjudication coverage in EN/DE")


def verify_probability_authorization(root: Path, proposal: dict, authorization: Path,
                                     signature: Path, verifier_key: Path) -> dict:
    """Verify exact captured signed bytes using the independently pinned calibration key."""
    if proposal.get("proposalSHA256") != digest({key: value for key, value in proposal.items()
                                                if key != "proposalSHA256"}):
        raise ValueError("probability admission proposal failed integrity validation")
    root = root.resolve()
    selected = private_file(root, authorization, "probability authorization")
    signature_path = private_file(root, signature, "probability authorization signature")
    if selected.stat().st_nlink != 1 or signature_path.stat().st_nlink != 1:
        raise ValueError("probability authorization requires independent evidence files")
    signed_bytes, signature_bytes = selected.read_bytes(), signature_path.read_bytes()
    signed = json.loads(signed_bytes)
    if not isinstance(signed, dict):
        raise ValueError("probability authorization must be an object")
    expected = {
        "schemaVersion": 1, "artifactKind": "developmentProbabilityAuthorization",
        "role": "development", "action": "humanProbabilityReview", "decision": "approved",
        "proposalSHA256": proposal["proposalSHA256"],
        "operatorID": proposal["operatorID"],
        "independentVerifierID": proposal["independentVerifierID"],
        "validationOwnerID": proposal["validationOwnerID"],
        "distinctPeopleAndAvailabilityAttested": True,
    }
    for field, value in expected.items():
        if signed.get(field) != value or (value is True and signed.get(field) is not True):
            raise ValueError(f"probability authorization identity mismatch: {field}")
    validate_probability_staffing(proposal, signed.get("assignments"))
    evidence_path = signed.get("staffingEvidencePath")
    if not isinstance(evidence_path, str) or not evidence_path:
        raise ValueError("probability authorization requires private staffing evidence")
    evidence = private_file(root, Path(evidence_path), "probability staffing evidence")
    evidence_sha = require_hash(signed.get("staffingEvidenceSHA256"), "staffing evidence")
    if evidence.stat().st_nlink != 1 or sha(evidence) != evidence_sha:
        raise ValueError("probability staffing evidence changed")
    trusted_key_sha = require_hash(proposal["trustedVerifierKeySHA256"], "trusted verifier key")
    if any(path.is_symlink() for path in (verifier_key, *verifier_key.parents)) \
            or not verifier_key.is_file() or verifier_key.resolve().is_relative_to(root):
        raise ValueError("probability verifier key must be pinned outside private inputs")
    key_bytes = verifier_key.read_bytes()
    if hashlib.sha256(key_bytes).hexdigest() != trusted_key_sha:
        raise ValueError("probability verifier key differs from signed calibration authority")
    with tempfile.TemporaryDirectory(prefix="development-probability-approval-") as temporary:
        snapshot = Path(temporary)
        for name, raw in (("approval", signed_bytes), ("signature", signature_bytes), ("key", key_bytes)):
            (snapshot / name).write_bytes(raw)
        verified = subprocess.run(
            ["openssl", "pkeyutl", "-verify", "-pubin", "-inkey", str(snapshot / "key"),
             "-rawin", "-in", str(snapshot / "approval"), "-sigfile", str(snapshot / "signature")],
            capture_output=True, check=False,
        )
    if verified.returncode:
        raise ValueError("independent probability authorization signature is invalid")
    if private_file(root, authorization, "probability authorization") != selected \
            or private_file(root, signature, "probability authorization signature") != signature_path \
            or private_file(root, Path(evidence_path), "probability staffing evidence") != evidence \
            or any(path.stat().st_nlink != 1 for path in (selected, signature_path, evidence)) \
            or selected.read_bytes() != signed_bytes or signature_path.read_bytes() != signature_bytes \
            or any(path.is_symlink() for path in (verifier_key, *verifier_key.parents)) \
            or verifier_key.read_bytes() != key_bytes or sha(evidence) != evidence_sha:
        raise ValueError("probability authorization inputs changed during verification")
    receipt = {
        "schemaVersion": 1, "artifactKind": "developmentProbabilityAuthorizationVerification",
        "role": "development", "action": "humanProbabilityReview",
        "proposalSHA256": proposal["proposalSHA256"],
        "authorizationFileSHA256": hashlib.sha256(signed_bytes).hexdigest(),
        "signatureSHA256": hashlib.sha256(signature_bytes).hexdigest(),
        "trustedVerifierKeySHA256": trusted_key_sha,
        "staffingEvidenceSHA256": evidence_sha, "assignments": signed["assignments"],
    }
    receipt["verificationSHA256"] = digest(receipt)
    return receipt
