#!/usr/bin/env python3
"""Deterministic tests for the accepted-artifact release publication boundary."""

from __future__ import annotations

import copy
import hashlib
import json
import os
import plistlib
import shutil
import stat
import subprocess
import tempfile
from dataclasses import dataclass
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
VERSION = "9.9.9"
REPOSITORY = "example/LeafReader"
INSTALLER_IDENTITY = "Developer ID Installer: Test Release (TEAM123456)"


def sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def isolated_environment(env: dict[str, str] | None = None) -> dict[str, str]:
    # These fixtures own their repositories, remotes and configuration. Git
    # variables inherited from a caller must never redirect fixture mutations.
    isolated = {
        key: value for key, value in (os.environ if env is None else env).items()
        if not key.startswith("GIT_")
    }
    isolated["GIT_CONFIG_NOSYSTEM"] = "1"
    isolated["GIT_CONFIG_GLOBAL"] = os.devnull
    return isolated


def run(
    args: list[str | os.PathLike[str]],
    *,
    cwd: Path | None = None,
    env: dict[str, str] | None = None,
    check: bool = True,
) -> subprocess.CompletedProcess[str]:
    completed = subprocess.run(
        [os.fspath(arg) for arg in args],
        cwd=cwd,
        env=isolated_environment(env),
        text=True,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        check=False,
    )
    if check and completed.returncode != 0:
        raise AssertionError(
            f"command failed ({completed.returncode}): {' '.join(map(os.fspath, args))}\n"
            f"stdout:\n{completed.stdout}\nstderr:\n{completed.stderr}"
        )
    return completed


def expect_failure(
    args: list[str | os.PathLike[str]],
    *,
    cwd: Path | None = None,
    env: dict[str, str] | None = None,
    contains: str | None = None,
) -> subprocess.CompletedProcess[str]:
    completed = run(args, cwd=cwd, env=env, check=False)
    if completed.returncode == 0:
        raise AssertionError(f"command unexpectedly passed: {' '.join(map(os.fspath, args))}")
    if contains and contains not in completed.stdout + completed.stderr:
        raise AssertionError(
            f"expected failure output to contain {contains!r}\n"
            f"stdout:\n{completed.stdout}\nstderr:\n{completed.stderr}"
        )
    return completed


def executable(path: Path, text: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8")
    path.chmod(path.stat().st_mode | stat.S_IXUSR | stat.S_IXGRP | stat.S_IXOTH)


def git(repo: Path, *args: str) -> str:
    return run(["git", *args], cwd=repo).stdout.strip()


def evidence(path: Path, text: str) -> dict[str, object]:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8")
    return {"status": "pass", "path": str(path), "sha256": sha256(path)}


def write_appcast(path: Path, package_size: int, signature: str = "test-signature") -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(
        f'''<?xml version="1.0" encoding="utf-8"?>
<rss version="2.0" xmlns:sparkle="http://www.andymatuschak.org/xml-namespaces/sparkle">
  <channel>
    <item>
      <sparkle:version>{VERSION}</sparkle:version>
      <sparkle:shortVersionString>{VERSION}</sparkle:shortVersionString>
      <enclosure url="https://github.com/{REPOSITORY}/releases/download/v{VERSION}/LeafReader-{VERSION}.pkg" sparkle:edSignature="{signature}" length="{package_size}" type="application/octet-stream" />
    </item>
  </channel>
</rss>
''',
        encoding="utf-8",
    )


@dataclass
class PublishFixture:
    root: Path
    repo: Path
    remote: Path
    artifact_dir: Path
    evidence_dir: Path
    fakebin: Path
    gh_state: Path
    receipt: Path
    package: Path
    accepted_package_bytes: bytes
    source_commit: str
    remote_base_commit: str
    env: dict[str, str]


def make_gh_stub(path: Path) -> None:
    executable(
        path,
        r'''#!/usr/bin/env python3
import json
import os
import shutil
import sys
from pathlib import Path

args = sys.argv[1:]
state = Path(os.environ["FAKE_GH_STATE"])
state.mkdir(parents=True, exist_ok=True)
with (state / "calls.jsonl").open("a", encoding="utf-8") as handle:
    handle.write(json.dumps(args) + "\n")

if args[:2] == ["api", "user"]:
    print('{"login":"test"}')
    raise SystemExit(0)

if len(args) < 3 or args[0] != "release":
    print("unsupported fake gh invocation", args, file=sys.stderr)
    raise SystemExit(64)

action = args[1]
tag = args[2]
release_dir = state / "releases" / tag
meta = release_dir / "meta.json"

if action == "view":
    raise SystemExit(0 if meta.is_file() else 1)

if action == "create":
    release_dir.mkdir(parents=True, exist_ok=True)
    meta.write_text(json.dumps({"tag": tag}), encoding="utf-8")
    raise SystemExit(0)

if action == "edit":
    if not meta.is_file():
        raise SystemExit(1)
    raise SystemExit(0)

if action == "upload":
    if not meta.is_file():
        raise SystemExit(1)
    marker = os.environ.get("FAKE_GH_FAIL_UPLOAD_ONCE_FILE")
    if marker and not Path(marker).exists():
        Path(marker).write_text("failed once\n", encoding="utf-8")
        print("injected upload failure", file=sys.stderr)
        raise SystemExit(77)
    source = Path(args[3])
    assets = release_dir / "assets"
    assets.mkdir(parents=True, exist_ok=True)
    shutil.copyfile(source, assets / source.name)
    raise SystemExit(0)

if action == "download":
    pattern = args[args.index("--pattern") + 1]
    destination = Path(args[args.index("--dir") + 1])
    source = release_dir / "assets" / pattern
    if not source.is_file():
        raise SystemExit(1)
    destination.mkdir(parents=True, exist_ok=True)
    shutil.copyfile(source, destination / pattern)
    raise SystemExit(0)

print("unsupported fake gh release action", action, file=sys.stderr)
raise SystemExit(64)
''',
    )


def make_publish_fixture(parent: Path, name: str) -> PublishFixture:
    root = parent / name
    repo = root / "repo"
    remote = root / "remote.git"
    artifact_dir = root / "artifacts"
    evidence_dir = root / "evidence"
    fakebin = root / "fakebin"
    gh_state = root / "gh-state"
    for path in (repo, artifact_dir, evidence_dir, fakebin, gh_state):
        path.mkdir(parents=True, exist_ok=True)

    run(["git", "init", "-b", "main", repo])
    git(repo, "config", "user.email", "release-test@example.invalid")
    git(repo, "config", "user.name", "Release Test")

    scripts = repo / "scripts"
    scripts.mkdir()
    shutil.copy2(ROOT / "scripts/publish_release.sh", scripts / "publish_release.sh")
    shutil.copy2(ROOT / "scripts/validate_release_receipt.py", scripts / "validate_release_receipt.py")
    executable(scripts / "check.sh", "#!/usr/bin/env bash\nset -euo pipefail\nexit 0\n")
    executable(scripts / "bump_version.sh", "#!/usr/bin/env bash\nset -euo pipefail\nexit 0\n")
    executable(
        scripts / "smoke_release_pkg.sh",
        '''#!/usr/bin/env bash
set -euo pipefail
if [[ "${FAKE_MUTATE_ORIGINAL_DURING_SMOKE:-0}" == "1" ]]; then
  printf 'substituted after staging' > "$ORIGINAL_PACKAGE_PATH"
fi
exit 0
''',
    )
    executable(scripts / "cleanup_releases.sh", "#!/usr/bin/env bash\nset -euo pipefail\nexit 0\n")
    executable(scripts / "update_wiki.sh", "#!/usr/bin/env bash\nset -euo pipefail\nexit 0\n")
    executable(
        scripts / "release_pkg.sh",
        '''#!/usr/bin/env bash
set -euo pipefail
printf 'release_pkg invoked\n' > "$RELEASE_PKG_MARKER"
exit 88
''',
    )

    speech_model = repo / "Sources/LeafReaderApp/Platform/SpeechRuntime/SpeechRuntimeModel.swift"
    speech_model.parent.mkdir(parents=True, exist_ok=True)
    speech_model.write_text(
        'enum SpeechRuntimeModel { static let runtimeAssetsReleaseTag = "v0.0.1" }\n',
        encoding="utf-8",
    )
    (repo / "README.md").write_text("# Fixture\n", encoding="utf-8")
    (repo / ".gitignore").write_text("release/\n", encoding="utf-8")
    git(repo, "add", ".")
    git(repo, "commit", "-m", "Base release fixture")

    run(["git", "init", "--bare", remote])
    git(repo, "remote", "add", "origin", str(remote))
    git(repo, "push", "-u", "origin", "main")
    remote_base_commit = git(repo, "rev-parse", "HEAD")

    accepted_package_bytes = b"accepted package bytes for immutable publication\n"
    package = artifact_dir / f"LeafReader-{VERSION}.pkg"
    package.write_bytes(accepted_package_bytes)
    appcast = repo / "docs/appcast.xml"
    write_appcast(appcast, package.stat().st_size)
    (repo / "README.md").write_text(
        f"# Fixture\n\n## What's New in {VERSION}\n\nAccepted release fixture.\n",
        encoding="utf-8",
    )
    git(repo, "add", "README.md", "docs/appcast.xml")
    git(repo, "commit", "-m", "Prepare accepted release source")
    source_commit = git(repo, "rev-parse", "HEAD")

    acceptance = {
        name: evidence(evidence_dir / f"{name}.txt", f"{name} passed\n")
        for name in (
            "candidate",
            "package-smoke",
            "clean-install",
            "reinstall",
            "upgrade",
            "recovery",
        )
    }
    signature_evidence = evidence(evidence_dir / "signature.txt", "installer signature passed\n")
    notarization_evidence = evidence(evidence_dir / "notarization.txt", "notarization accepted\n")
    authority_evidence = evidence(evidence_dir / "authority.txt", "release owner approved test destination\n")

    receipt_data = {
        "schemaVersion": 1,
        "version": VERSION,
        "source": {
            "commit": source_commit,
            "branch": "main",
            "remote": "origin",
            "remoteURL": str(remote),
            "remotePushURL": str(remote),
        },
        "artifact": {
            "package": {
                "path": str(package),
                "sha256": sha256(package),
                "sizeBytes": package.stat().st_size,
            },
            "app": {
                "bundleIdentifier": "dev.wordslist.leafvocabulary",
                "shortVersion": VERSION,
                "bundleVersion": VERSION,
                "architectures": ["arm64", "x86_64"],
                "executableSha256": "1" * 64,
            },
            "signature": {
                "status": "pass",
                "installerIdentity": INSTALLER_IDENTITY,
                "evidence": signature_evidence,
            },
            "notarization": {
                "status": "accepted",
                "evidence": notarization_evidence,
            },
        },
        "appcast": {
            "path": "docs/appcast.xml",
            "sha256": sha256(appcast),
            "downloadURL": f"https://github.com/{REPOSITORY}/releases/download/v{VERSION}/LeafReader-{VERSION}.pkg",
            "edSignature": "test-signature",
            "length": package.stat().st_size,
        },
        "acceptance": {"results": acceptance},
        "publication": {
            "githubRepository": REPOSITORY,
            "tag": f"v{VERSION}",
            "authority": {
                "status": "approved",
                "reference": "test-release-owner-approval",
                "evidence": authority_evidence,
            },
        },
        "additionalArtifacts": [],
    }
    receipt = root / "accepted-release-receipt.json"
    receipt.write_text(json.dumps(receipt_data, indent=2) + "\n", encoding="utf-8")

    make_gh_stub(fakebin / "gh")
    marker = root / "release-pkg-marker.txt"
    env = os.environ.copy()
    env["PATH"] = f"{fakebin}:{env['PATH']}"
    env["FAKE_GH_STATE"] = str(gh_state)
    env["RELEASE_PKG_MARKER"] = str(marker)
    env["ORIGINAL_PACKAGE_PATH"] = str(package)

    return PublishFixture(
        root=root,
        repo=repo,
        remote=remote,
        artifact_dir=artifact_dir,
        evidence_dir=evidence_dir,
        fakebin=fakebin,
        gh_state=gh_state,
        receipt=receipt,
        package=package,
        accepted_package_bytes=accepted_package_bytes,
        source_commit=source_commit,
        remote_base_commit=remote_base_commit,
        env=env,
    )


def receipt_data(fixture: PublishFixture) -> dict[str, object]:
    return json.loads(fixture.receipt.read_text(encoding="utf-8"))


def write_receipt_variant(fixture: PublishFixture, name: str, data: dict[str, object]) -> Path:
    path = fixture.root / name
    path.write_text(json.dumps(data, indent=2) + "\n", encoding="utf-8")
    return path


def validator_command(fixture: PublishFixture, receipt: Path | None = None, version: str = VERSION) -> list[str]:
    return [
        "python3",
        fixture.repo / "scripts/validate_release_receipt.py",
        receipt or fixture.receipt,
        "--root",
        fixture.repo,
        "--version",
        version,
    ]


def publish_command(fixture: PublishFixture, receipt: Path | None = None, *extra: str) -> list[str]:
    return [
        fixture.repo / "scripts/publish_release.sh",
        VERSION,
        "--receipt",
        receipt or fixture.receipt,
        *extra,
    ]


def gh_calls(fixture: PublishFixture) -> list[list[str]]:
    path = fixture.gh_state / "calls.jsonl"
    if not path.is_file():
        return []
    return [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines()]


def remote_ref(remote: Path, ref: str) -> str:
    return run(["git", "--git-dir", remote, "rev-parse", ref]).stdout.strip()


def test_receipt_validation(parent: Path) -> None:
    fixture = make_publish_fixture(parent, "receipt-validation")
    run(validator_command(fixture), cwd=fixture.repo)

    fixture.package.write_bytes(b"swapped package\n")
    expect_failure(validator_command(fixture), cwd=fixture.repo, contains="artifact.package")
    fixture.package.write_bytes(fixture.accepted_package_bytes)

    appcast = fixture.repo / "docs/appcast.xml"
    original_appcast = appcast.read_bytes()
    write_appcast(appcast, fixture.package.stat().st_size, signature="changed-signature")
    expect_failure(validator_command(fixture), cwd=fixture.repo, contains="appcast.sha256")
    appcast.write_bytes(original_appcast)

    wrong_destination = receipt_data(fixture)
    wrong_destination["publication"]["githubRepository"] = "wrong/Destination"  # type: ignore[index]
    wrong_destination_path = write_receipt_variant(fixture, "wrong-destination.json", wrong_destination)
    expect_failure(
        validator_command(fixture, wrong_destination_path),
        cwd=fixture.repo,
        contains="appcast.downloadURL",
    )

    wrong_push_destination = receipt_data(fixture)
    wrong_push_destination["source"]["remotePushURL"] = "https://github.com/wrong/Destination.git"  # type: ignore[index]
    wrong_push_destination_path = write_receipt_variant(
        fixture,
        "wrong-push-destination.json",
        wrong_push_destination,
    )
    expect_failure(
        validator_command(fixture, wrong_push_destination_path),
        cwd=fixture.repo,
        contains="source.remotePushURL GitHub repository",
    )

    expect_failure(validator_command(fixture, version="9.9.8"), cwd=fixture.repo, contains="receipt version")

    missing_acceptance = receipt_data(fixture)
    del missing_acceptance["acceptance"]["results"]["recovery"]  # type: ignore[index]
    missing_acceptance_path = write_receipt_variant(fixture, "missing-acceptance.json", missing_acceptance)
    expect_failure(
        validator_command(fixture, missing_acceptance_path),
        cwd=fixture.repo,
        contains="missing required result: recovery",
    )


def test_publish_preflight_and_exact_bytes(parent: Path) -> None:
    fixture = make_publish_fixture(parent, "exact-publish")
    stale = receipt_data(fixture)
    stale["source"]["commit"] = "a" * 40  # type: ignore[index]
    stale_path = write_receipt_variant(fixture, "stale-receipt.json", stale)
    expect_failure(
        publish_command(fixture, stale_path, "--dry-run"),
        cwd=fixture.repo,
        env=fixture.env,
        contains="receipt source commit",
    )
    if any(call[:2] in (["release", "create"], ["release", "upload"]) for call in gh_calls(fixture)):
        raise AssertionError("stale receipt reached a GitHub release mutation")

    run(publish_command(fixture, None, "--dry-run"), cwd=fixture.repo, env=fixture.env)
    if run(["git", "--git-dir", fixture.remote, "show-ref", "--verify", f"refs/tags/v{VERSION}"], check=False).returncode == 0:
        raise AssertionError("dry run created a remote tag")
    if remote_ref(fixture.remote, "refs/heads/main") != fixture.remote_base_commit:
        raise AssertionError("dry run advanced the remote branch")

    publish_env = fixture.env.copy()
    publish_env["FAKE_MUTATE_ORIGINAL_DURING_SMOKE"] = "1"
    run(publish_command(fixture), cwd=fixture.repo, env=publish_env)

    remote_asset = fixture.gh_state / "releases" / f"v{VERSION}" / "assets" / fixture.package.name
    if remote_asset.read_bytes() != fixture.accepted_package_bytes:
        raise AssertionError("published bytes differ from the accepted package after local substitution")
    if remote_ref(fixture.remote, f"refs/tags/v{VERSION}") != fixture.source_commit:
        raise AssertionError("remote release tag does not point at the accepted source commit")
    if remote_ref(fixture.remote, "refs/heads/main") != fixture.source_commit:
        raise AssertionError("remote branch did not advance to the accepted source commit")
    if (fixture.root / "release-pkg-marker.txt").exists():
        raise AssertionError("publish_release.sh rebuilt the package")


def test_partial_upload_retry(parent: Path) -> None:
    fixture = make_publish_fixture(parent, "partial-retry")
    fail_marker = fixture.root / "upload-failed-once.txt"
    first_env = fixture.env.copy()
    first_env["FAKE_GH_FAIL_UPLOAD_ONCE_FILE"] = str(fail_marker)
    expect_failure(
        publish_command(fixture),
        cwd=fixture.repo,
        env=first_env,
        contains="injected upload failure",
    )
    if remote_ref(fixture.remote, f"refs/tags/v{VERSION}") != fixture.source_commit:
        raise AssertionError("partial publication did not preserve the accepted release tag")
    if remote_ref(fixture.remote, "refs/heads/main") != fixture.remote_base_commit:
        raise AssertionError("branch advanced before the package upload was verified")

    run(publish_command(fixture), cwd=fixture.repo, env=first_env)
    remote_asset = fixture.gh_state / "releases" / f"v{VERSION}" / "assets" / fixture.package.name
    if sha256(remote_asset) != hashlib.sha256(fixture.accepted_package_bytes).hexdigest():
        raise AssertionError("retry did not publish the exact accepted package")
    if remote_ref(fixture.remote, "refs/heads/main") != fixture.source_commit:
        raise AssertionError("retry did not finish publication of the accepted source commit")


def make_smoke_tool_stubs(fakebin: Path) -> None:
    executable(
        fakebin / "pkgutil",
        f'''#!/usr/bin/env bash
set -euo pipefail
if [[ "$1" == "--check-signature" ]]; then
  echo "Status: signed by a certificate trusted by macOS"
  echo "1. {INSTALLER_IDENTITY}"
  exit 0
fi
if [[ "$1" == "--expand-full" ]]; then
  cp -R "$FAKE_EXPANDED_TEMPLATE" "$3"
  exit 0
fi
exit 64
''',
    )
    executable(fakebin / "spctl", "#!/usr/bin/env bash\nset -euo pipefail\nexit 0\n")
    executable(fakebin / "xcrun", "#!/usr/bin/env bash\nset -euo pipefail\nexit 0\n")
    executable(fakebin / "codesign", "#!/usr/bin/env bash\nset -euo pipefail\nexit 0\n")
    executable(fakebin / "lipo", "#!/usr/bin/env bash\nset -euo pipefail\necho 'arm64 x86_64'\n")
    executable(fakebin / "sqlite3", "#!/usr/bin/env bash\nset -euo pipefail\necho '12345'\n")


def make_expanded_package_template(root: Path) -> tuple[Path, Path]:
    template = root / "expanded-template"
    app = template / "Payload/Applications/Leaf Reader.app"
    executable_path = app / "Contents/MacOS/Leaf Reader"
    executable_path.parent.mkdir(parents=True, exist_ok=True)
    executable_path.write_bytes(b"fake universal executable\n")
    executable_path.chmod(0o755)

    info_plist = app / "Contents/Info.plist"
    with info_plist.open("wb") as handle:
        plistlib.dump(
            {
                "CFBundleShortVersionString": VERSION,
                "CFBundleVersion": VERSION,
                "CFBundleIdentifier": "dev.wordslist.leafvocabulary",
            },
            handle,
        )
    resources = app / "Contents/Resources"
    resources.mkdir(parents=True, exist_ok=True)
    (resources / "AIPrompts.json").write_text("{}\n", encoding="utf-8")
    (resources / "AppIcon.icns").write_bytes(b"icon")
    ecdict = resources / "ECDICT/ecdict.db"
    ecdict.parent.mkdir(parents=True, exist_ok=True)
    ecdict.write_bytes(b"db")
    speech = resources / "SpeechRuntimes"
    for runtime in ("piper-tts-runtime", "kokoro-coreml", "supertonic-coreml"):
        (speech / runtime).mkdir(parents=True, exist_ok=True)

    sparkle = app / "Contents/Frameworks/Sparkle.framework"
    current_version = sparkle / "Versions/B"
    (current_version / "Resources").mkdir(parents=True, exist_ok=True)
    (current_version / "Sparkle").write_bytes(b"framework binary")
    (sparkle / "Versions").mkdir(parents=True, exist_ok=True)
    (sparkle / "Versions/Current").symlink_to("B")
    (sparkle / "Sparkle").symlink_to("Versions/Current/Sparkle")
    (sparkle / "Resources").symlink_to("Versions/Current/Resources")
    return template, executable_path


def test_smoke_preserves_framework_symlinks(parent: Path) -> None:
    root = parent / "smoke-symlinks"
    root.mkdir()
    fakebin = root / "fakebin"
    fakebin.mkdir()
    make_smoke_tool_stubs(fakebin)
    template, executable_path = make_expanded_package_template(root)
    package = root / f"LeafReader-{VERSION}.pkg"
    package.write_bytes(b"fake package\n")
    env = os.environ.copy()
    env["PATH"] = f"{fakebin}:{env['PATH']}"
    env["FAKE_EXPANDED_TEMPLATE"] = str(template)
    env["LEAFREADER_EXPECTED_BUNDLE_IDENTIFIER"] = "dev.wordslist.leafvocabulary"
    env["LEAFREADER_EXPECTED_EXECUTABLE_SHA256"] = sha256(executable_path)
    env["LEAFREADER_EXPECTED_APP_ARCHITECTURES"] = "arm64,x86_64"
    env["LEAFREADER_EXPECTED_INSTALLER_IDENTITY"] = INSTALLER_IDENTITY
    run([ROOT / "scripts/smoke_release_pkg.sh", package, VERSION], env=env)

    current = template / "Payload/Applications/Leaf Reader.app/Contents/Frameworks/Sparkle.framework/Versions/Current"
    current.unlink()
    shutil.copytree(current.parent / "B", current)
    expect_failure(
        [ROOT / "scripts/smoke_release_pkg.sh", package, VERSION],
        env=env,
        contains="Versions/Current symlink was not preserved",
    )


def test_inherited_git_environment(parent: Path) -> None:
    caller = parent / "caller-repository"
    fixture = parent / "isolated-repository"
    for repo in (caller, fixture):
        run(["git", "init", "-b", "main", repo])
    git(caller, "config", "user.name", "Caller Identity")
    git(fixture, "config", "user.name", "Fixture Identity")
    poisoned = dict(os.environ, GIT_DIR=str(caller / ".git"), GIT_WORK_TREE=str(caller),
                    GIT_INDEX_FILE=str(caller / ".git/index"), GIT_CONFIG_COUNT="1",
                    GIT_CONFIG_KEY_0="user.name", GIT_CONFIG_VALUE_0="Injected Identity")
    top_level = run(["git", "rev-parse", "--show-toplevel"], cwd=fixture, env=poisoned)
    if Path(top_level.stdout.strip()).resolve() != fixture.resolve():
        raise AssertionError("inherited Git environment redirected the fixture repository")
    run(["git", "config", "user.name", "Updated Fixture Identity"], cwd=fixture, env=poisoned)
    if git(caller, "config", "user.name") != "Caller Identity":
        raise AssertionError("fixture changed the caller repository configuration")
    if git(fixture, "config", "user.name") != "Updated Fixture Identity":
        raise AssertionError("fixture configuration did not change in its own repository")


def main() -> int:
    with tempfile.TemporaryDirectory(prefix="leafreader-release-publication-test.") as temporary:
        parent = Path(temporary)
        test_inherited_git_environment(parent)
        test_receipt_validation(parent)
        test_publish_preflight_and_exact_bytes(parent)
        test_partial_upload_retry(parent)
        test_smoke_preserves_framework_symlinks(parent)
    print("Accepted-artifact release publication tests passed.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
