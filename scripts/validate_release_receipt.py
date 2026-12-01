#!/usr/bin/env python3
"""Validate the reviewed receipt that binds an accepted release to publication."""

from __future__ import annotations

import argparse
import hashlib
import json
import re
import sys
import xml.etree.ElementTree as ET
from pathlib import Path
from typing import Any
from urllib.parse import urlparse


SHA256_RE = re.compile(r"^[0-9a-f]{64}$")
COMMIT_RE = re.compile(r"^[0-9a-f]{40,64}$")
VERSION_RE = re.compile(r"^[0-9]+(?:\.[0-9]+)+$")
REPOSITORY_RE = re.compile(r"^[^/\s]+/[^/\s]+$")
SPARKLE_NS = "http://www.andymatuschak.org/xml-namespaces/sparkle"
REQUIRED_ACCEPTANCE_RESULTS = (
    "candidate",
    "package-smoke",
    "clean-install",
    "reinstall",
    "upgrade",
    "recovery",
)


class ReceiptError(ValueError):
    pass


def fail(message: str) -> None:
    raise ReceiptError(message)


def object_value(value: Any, label: str) -> dict[str, Any]:
    if not isinstance(value, dict):
        fail(f"{label} must be an object")
    return value


def string_value(value: Any, label: str) -> str:
    if not isinstance(value, str) or not value.strip():
        fail(f"{label} must be a non-empty string")
    if "\n" in value or "\r" in value or "\t" in value:
        fail(f"{label} must not contain control whitespace")
    return value


def integer_value(value: Any, label: str) -> int:
    if not isinstance(value, int) or isinstance(value, bool) or value < 0:
        fail(f"{label} must be a non-negative integer")
    return value


def sha256_value(value: Any, label: str) -> str:
    digest = string_value(value, label)
    if not SHA256_RE.fullmatch(digest):
        fail(f"{label} must be a lowercase SHA-256 digest")
    return digest


def sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def github_repository_from_remote_url(value: str) -> str | None:
    scp_match = re.fullmatch(r"(?:[^@]+@)?github\.com:([^\s]+)", value)
    if scp_match is not None:
        repository = scp_match.group(1).removesuffix(".git")
        if not REPOSITORY_RE.fullmatch(repository):
            fail("source.remotePushURL must identify one GitHub owner/repository")
        return repository

    parsed = urlparse(value)
    if parsed.hostname is None or parsed.hostname.casefold() != "github.com":
        return None
    repository = parsed.path.strip("/").removesuffix(".git")
    if not REPOSITORY_RE.fullmatch(repository):
        fail("source.remotePushURL must identify one GitHub owner/repository")
    return repository


def resolve_path(root: Path, value: Any, label: str) -> Path:
    raw = string_value(value, label)
    path = Path(raw).expanduser()
    if not path.is_absolute():
        path = root / path
    return path.resolve()


def validate_file_identity(
    root: Path,
    record: dict[str, Any],
    label: str,
) -> tuple[Path, str, int]:
    path = resolve_path(root, record.get("path"), f"{label}.path")
    expected_sha = sha256_value(record.get("sha256"), f"{label}.sha256")
    expected_size = integer_value(record.get("sizeBytes"), f"{label}.sizeBytes")
    if not path.is_file():
        fail(f"{label}.path does not exist: {path}")
    actual_size = path.stat().st_size
    if actual_size != expected_size:
        fail(f"{label}.sizeBytes is {expected_size}, actual size is {actual_size}: {path}")
    actual_sha = sha256_file(path)
    if actual_sha != expected_sha:
        fail(f"{label}.sha256 is {expected_sha}, actual SHA-256 is {actual_sha}: {path}")
    return path, expected_sha, expected_size


def validate_evidence(root: Path, value: Any, label: str) -> tuple[Path, str]:
    record = object_value(value, label)
    if string_value(record.get("status"), f"{label}.status") != "pass":
        fail(f"{label}.status must be pass")
    path = resolve_path(root, record.get("path"), f"{label}.path")
    expected_sha = sha256_value(record.get("sha256"), f"{label}.sha256")
    if not path.is_file():
        fail(f"{label}.path does not exist: {path}")
    actual_sha = sha256_file(path)
    if actual_sha != expected_sha:
        fail(f"{label}.sha256 does not match {path}")
    return path, expected_sha


def appcast_identity(path: Path) -> tuple[str, str, str, int]:
    try:
        root = ET.parse(path).getroot()
    except (OSError, ET.ParseError) as error:
        fail(f"unable to parse appcast {path}: {error}")
    item = root.find("./channel/item")
    if item is None:
        fail(f"appcast has no channel/item: {path}")
    version = item.findtext(f"{{{SPARKLE_NS}}}version")
    short_version = item.findtext(f"{{{SPARKLE_NS}}}shortVersionString")
    enclosure = item.find("enclosure")
    if enclosure is None:
        fail(f"appcast item has no enclosure: {path}")
    download_url = enclosure.get("url")
    signature = enclosure.get(f"{{{SPARKLE_NS}}}edSignature")
    length_text = enclosure.get("length")
    if not version or not short_version or not download_url or not signature or not length_text:
        fail(f"appcast release identity is incomplete: {path}")
    try:
        length = int(length_text)
    except ValueError:
        fail(f"appcast enclosure length is not an integer: {length_text}")
    return version, short_version, download_url, signature, length


def validate_receipt(
    receipt_path: Path,
    root: Path,
    expected_version: str,
    required_additional_artifacts: list[Path],
) -> dict[str, Any]:
    try:
        receipt = json.loads(receipt_path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as error:
        fail(f"unable to read release receipt {receipt_path}: {error}")
    receipt = object_value(receipt, "receipt")

    if receipt.get("schemaVersion") != 1:
        fail("schemaVersion must be 1")
    version = string_value(receipt.get("version"), "version")
    if not VERSION_RE.fullmatch(version):
        fail(f"version is invalid: {version}")
    if version != expected_version:
        fail(f"receipt version is {version}, expected {expected_version}")

    source = object_value(receipt.get("source"), "source")
    source_commit = string_value(source.get("commit"), "source.commit")
    if not COMMIT_RE.fullmatch(source_commit):
        fail("source.commit must be a full Git object ID")
    source_branch = string_value(source.get("branch"), "source.branch")
    source_remote = string_value(source.get("remote"), "source.remote")
    source_remote_url = string_value(source.get("remoteURL"), "source.remoteURL")
    source_remote_push_url = string_value(
        source.get("remotePushURL"), "source.remotePushURL"
    )

    artifact = object_value(receipt.get("artifact"), "artifact")
    package_record = object_value(artifact.get("package"), "artifact.package")
    package_path, package_sha, package_size = validate_file_identity(
        root, package_record, "artifact.package"
    )
    expected_package_name = f"LeafReader-{version}.pkg"
    if package_path.name != expected_package_name:
        fail(
            f"artifact.package.path must end in {expected_package_name}, got {package_path.name}"
        )

    app = object_value(artifact.get("app"), "artifact.app")
    bundle_identifier = string_value(app.get("bundleIdentifier"), "artifact.app.bundleIdentifier")
    short_version = string_value(app.get("shortVersion"), "artifact.app.shortVersion")
    bundle_version = string_value(app.get("bundleVersion"), "artifact.app.bundleVersion")
    if short_version != version or bundle_version != version:
        fail("artifact.app version/build identity must match receipt version")
    executable_sha = sha256_value(app.get("executableSha256"), "artifact.app.executableSha256")
    architectures_value = app.get("architectures")
    if not isinstance(architectures_value, list) or not architectures_value:
        fail("artifact.app.architectures must be a non-empty array")
    architectures = [
        string_value(value, f"artifact.app.architectures[{index}]")
        for index, value in enumerate(architectures_value)
    ]
    if len(set(architectures)) != len(architectures):
        fail("artifact.app.architectures must not contain duplicates")

    signature = object_value(artifact.get("signature"), "artifact.signature")
    if string_value(signature.get("status"), "artifact.signature.status") != "pass":
        fail("artifact.signature.status must be pass")
    installer_identity = string_value(
        signature.get("installerIdentity"), "artifact.signature.installerIdentity"
    )
    validate_evidence(root, signature.get("evidence"), "artifact.signature.evidence")

    notarization = object_value(artifact.get("notarization"), "artifact.notarization")
    if string_value(notarization.get("status"), "artifact.notarization.status") != "accepted":
        fail("artifact.notarization.status must be accepted")
    validate_evidence(root, notarization.get("evidence"), "artifact.notarization.evidence")

    appcast = object_value(receipt.get("appcast"), "appcast")
    appcast_path = resolve_path(root, appcast.get("path"), "appcast.path")
    appcast_sha = sha256_value(appcast.get("sha256"), "appcast.sha256")
    appcast_url = string_value(appcast.get("downloadURL"), "appcast.downloadURL")
    appcast_signature = string_value(appcast.get("edSignature"), "appcast.edSignature")
    appcast_length = integer_value(appcast.get("length"), "appcast.length")
    if not appcast_path.is_file():
        fail(f"appcast.path does not exist: {appcast_path}")
    if sha256_file(appcast_path) != appcast_sha:
        fail(f"appcast.sha256 does not match {appcast_path}")
    (
        parsed_version,
        parsed_short_version,
        parsed_url,
        parsed_signature,
        parsed_length,
    ) = appcast_identity(appcast_path)
    if parsed_version != version or parsed_short_version != version:
        fail("appcast version does not match receipt version")
    if parsed_url != appcast_url:
        fail("appcast.downloadURL does not match the enclosure URL")
    if parsed_signature != appcast_signature:
        fail("appcast.edSignature does not match the enclosure signature")
    if parsed_length != appcast_length or appcast_length != package_size:
        fail("appcast.length must match both the enclosure length and package size")

    acceptance = object_value(receipt.get("acceptance"), "acceptance")
    acceptance_results = object_value(acceptance.get("results"), "acceptance.results")
    for result_name in REQUIRED_ACCEPTANCE_RESULTS:
        if result_name not in acceptance_results:
            fail(f"acceptance.results is missing required result: {result_name}")
        validate_evidence(
            root,
            acceptance_results[result_name],
            f"acceptance.results.{result_name}",
        )
    for result_name, result in acceptance_results.items():
        if result_name not in REQUIRED_ACCEPTANCE_RESULTS:
            string_value(result_name, "acceptance.results key")
            validate_evidence(root, result, f"acceptance.results.{result_name}")

    publication = object_value(receipt.get("publication"), "publication")
    github_repository = string_value(
        publication.get("githubRepository"), "publication.githubRepository"
    )
    if not REPOSITORY_RE.fullmatch(github_repository):
        fail("publication.githubRepository must be owner/repository")
    source_push_repository = github_repository_from_remote_url(source_remote_push_url)
    if (
        source_push_repository is not None
        and source_push_repository.casefold() != github_repository.casefold()
    ):
        fail(
            "source.remotePushURL GitHub repository does not match publication.githubRepository"
        )
    tag = string_value(publication.get("tag"), "publication.tag")
    if tag != f"v{version}":
        fail(f"publication.tag must be v{version}")
    expected_download_url = (
        f"https://github.com/{github_repository}/releases/download/{tag}/{expected_package_name}"
    )
    if appcast_url != expected_download_url:
        fail(
            "appcast.downloadURL does not match publication.githubRepository, tag, and package name"
        )

    authority = object_value(publication.get("authority"), "publication.authority")
    if string_value(authority.get("status"), "publication.authority.status") != "approved":
        fail("publication.authority.status must be approved")
    authority_reference = string_value(
        authority.get("reference"), "publication.authority.reference"
    )
    validate_evidence(root, authority.get("evidence"), "publication.authority.evidence")

    additional_artifacts_value = receipt.get("additionalArtifacts", [])
    if not isinstance(additional_artifacts_value, list):
        fail("additionalArtifacts must be an array")
    additional_artifacts: list[tuple[Path, str, int]] = []
    seen_additional_paths: set[Path] = set()
    for index, value in enumerate(additional_artifacts_value):
        record = object_value(value, f"additionalArtifacts[{index}]")
        identity = validate_file_identity(root, record, f"additionalArtifacts[{index}]")
        if identity[0] in seen_additional_paths:
            fail(f"duplicate additional artifact path: {identity[0]}")
        seen_additional_paths.add(identity[0])
        additional_artifacts.append(identity)

    for required_path in required_additional_artifacts:
        resolved_required_path = required_path.expanduser()
        if not resolved_required_path.is_absolute():
            resolved_required_path = root / resolved_required_path
        resolved_required_path = resolved_required_path.resolve()
        if resolved_required_path not in seen_additional_paths:
            fail(f"receipt does not bind required additional artifact: {resolved_required_path}")

    return {
        "package_path": package_path,
        "package_sha256": package_sha,
        "package_size": package_size,
        "bundle_identifier": bundle_identifier,
        "short_version": short_version,
        "bundle_version": bundle_version,
        "architectures": ",".join(architectures),
        "executable_sha256": executable_sha,
        "installer_identity": installer_identity,
        "source_commit": source_commit,
        "source_branch": source_branch,
        "source_remote": source_remote,
        "source_remote_url": source_remote_url,
        "source_remote_push_url": source_remote_push_url,
        "appcast_path": appcast_path,
        "appcast_sha256": appcast_sha,
        "appcast_signature": appcast_signature,
        "appcast_length": appcast_length,
        "appcast_download_url": appcast_url,
        "github_repository": github_repository,
        "tag": tag,
        "authority_reference": authority_reference,
        "additional_artifacts": additional_artifacts,
    }


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("receipt", type=Path)
    parser.add_argument("--root", type=Path, required=True)
    parser.add_argument("--version", required=True)
    parser.add_argument(
        "--require-additional-artifact",
        action="append",
        default=[],
        type=Path,
    )
    args = parser.parse_args()

    root = args.root.resolve()
    receipt_path = args.receipt.expanduser().resolve()
    try:
        result = validate_receipt(
            receipt_path,
            root,
            args.version,
            args.require_additional_artifact,
        )
    except ReceiptError as error:
        print(f"Release receipt validation failed: {error}", file=sys.stderr)
        return 1

    fields = (
        "package_path",
        "package_sha256",
        "package_size",
        "bundle_identifier",
        "short_version",
        "bundle_version",
        "architectures",
        "executable_sha256",
        "installer_identity",
        "source_commit",
        "source_branch",
        "source_remote",
        "source_remote_url",
        "source_remote_push_url",
        "appcast_path",
        "appcast_sha256",
        "appcast_signature",
        "appcast_length",
        "appcast_download_url",
        "github_repository",
        "tag",
        "authority_reference",
    )
    for field in fields:
        print(f"{field}\t{result[field]}")
    for path, digest, size in result["additional_artifacts"]:
        print(f"additional_artifact\t{path}\t{digest}\t{size}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
