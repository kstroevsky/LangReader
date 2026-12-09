# Release Runbook

Keywords: release, packaging, signing, notarization, Sparkle, appcast, GitHub Release, version number.

This page is the command-by-command release procedure. Use [Release Checklist](release-checklist.md) as the short preflight list.

## 1. Confirm Version State

```sh
./scripts/bump_version.sh --check <version>
git status --short
```

Expected:

- Version references already match `<version>`, or the release task intentionally updates them.
- The working tree contains only intended release changes.
- `README.md` includes `## What's New in <version>` with user-facing release notes.

## 2. Run Full Local Verification

```sh
./scripts/check.sh
```

Expected:

- JavaScript syntax checks pass.
- Swift logic tests pass.
- `Leaf Reader.app` builds and signs successfully.

If this fails, fix the code or signing environment before producing release artifacts.

## 3. Build The Installer

```sh
SPARKLE_PRIVATE_KEY_FILE=/path/to/sparkle-ed25519-private-key ./scripts/release_pkg.sh <version>
```

Expected:

- A signed package exists under `release/<version>/`.
- Release notes HTML exists or was generated.
- The script emits Sparkle metadata needed for `docs/appcast.xml`.

## 4. Verify Package

```sh
pkgutil --check-signature release/<version>/LeafReader-<version>.pkg
spctl --assess --type install release/<version>/LeafReader-<version>.pkg
./scripts/smoke_release_pkg.sh <version>
./scripts/release_size_report.sh <version>
```

Expected:

- Package signature is valid.
- Gatekeeper assessment succeeds.
- The expanded package contains a signed app with the expected version and bundled resources.
- Speech runtime size and signable file count are visible before publication.

## 5. Finalize The Accepted Release Receipt

Complete the candidate, package-smoke, clean-install, reinstall, upgrade, and recovery acceptance against the exact package from Step 3. Preserve each result in a file that can be hashed and reviewed. Record the source, artifact, appcast, acceptance, destination, and release-owner approval in a local JSON receipt. The receipt is an execution artifact for an already reviewed decision and does not create publication authority by itself.

The required shape is:

```json
{
  "schemaVersion": 1,
  "version": "<version>",
  "source": {
    "commit": "<full-git-object-id>",
    "branch": "main",
    "remote": "origin",
    "remoteURL": "<reviewed-fetch-url>",
    "remotePushURL": "<reviewed-push-url>"
  },
  "artifact": {
    "package": {"path": "release/<version>/LeafReader-<version>.pkg", "sha256": "<sha256>", "sizeBytes": 0},
    "app": {
      "bundleIdentifier": "dev.wordslist.leafvocabulary",
      "shortVersion": "<version>",
      "bundleVersion": "<version>",
      "architectures": ["arm64", "x86_64"],
      "executableSha256": "<sha256>"
    },
    "signature": {
      "status": "pass",
      "installerIdentity": "Developer ID Installer: ...",
      "evidence": {"status": "pass", "path": "<evidence-path>", "sha256": "<sha256>"}
    },
    "notarization": {
      "status": "accepted",
      "evidence": {"status": "pass", "path": "<evidence-path>", "sha256": "<sha256>"}
    }
  },
  "appcast": {
    "path": "docs/appcast.xml",
    "sha256": "<sha256>",
    "downloadURL": "https://github.com/<owner>/<repo>/releases/download/v<version>/LeafReader-<version>.pkg",
    "edSignature": "<sparkle-signature>",
    "length": 0
  },
  "acceptance": {
    "results": {
      "candidate": {"status": "pass", "path": "<evidence-path>", "sha256": "<sha256>"},
      "package-smoke": {"status": "pass", "path": "<evidence-path>", "sha256": "<sha256>"},
      "clean-install": {"status": "pass", "path": "<evidence-path>", "sha256": "<sha256>"},
      "reinstall": {"status": "pass", "path": "<evidence-path>", "sha256": "<sha256>"},
      "upgrade": {"status": "pass", "path": "<evidence-path>", "sha256": "<sha256>"},
      "recovery": {"status": "pass", "path": "<evidence-path>", "sha256": "<sha256>"}
    }
  },
  "publication": {
    "githubRepository": "<owner>/<repo>",
    "tag": "v<version>",
    "authority": {
      "status": "approved",
      "reference": "<reviewed-approval-reference>",
      "evidence": {"status": "pass", "path": "<evidence-path>", "sha256": "<sha256>"}
    }
  },
  "additionalArtifacts": []
}
```

For `--with-speech-models`, add each uploaded speech archive/manifest to `additionalArtifacts` with `path`, `sha256`, and `sizeBytes`.

Run the preflight against the reviewed receipt before any external mutation:

```sh
./scripts/publish_release.sh <version> --receipt release/<version>/accepted-release-receipt.json --dry-run
```

Expected:

- The source commit, branch and remote URLs match the reviewed receipt.
- A GitHub push remote must resolve to the same repository named by the receipt's publication destination and appcast download URL.
- The package and appcast hashes, sizes and Sparkle metadata match the receipt.
- The exact package is copied to private staging, re-hashed, and smoke-tested with the receipt-bound app identity and installer identity.
- Existing local/remote release tags must point at the accepted source commit.
- Git push dry-runs succeed for the accepted branch and tag.
- No tag, push, GitHub Release, asset upload, wiki update or cleanup mutation occurs.

## 6. Publish

```sh
./scripts/publish_release.sh <version> --receipt release/<version>/accepted-release-receipt.json
```

For a full maintenance publish, include wiki sync and release cleanup:

```sh
./scripts/publish_release.sh <version> --receipt release/<version>/accepted-release-receipt.json --push-wiki --cleanup-releases
```

Expected:

- Receipt, version, source, appcast, package and smoke checks pass before mutation.
- The accepted tag is pushed, the GitHub Release is created or reused, and the exact accepted package is uploaded.
- The uploaded package is downloaded and its SHA-256 and size are compared with the receipt before the accepted source branch is pushed.
- `docs/appcast.xml`, `README.md`, and website references are current.
- With `--push-wiki`, GitHub Wiki and `docs/wiki` source are updated after publication.
- With `--cleanup-releases`, old ignored local release artifacts are removed after publication.

If publication stops after a tag or GitHub Release was created, keep the same accepted receipt and package. A retry accepts an existing tag only when it points at the receipt-bound source commit, reuses the release, re-uploads the accepted asset, and verifies the downloaded bytes before continuing.

## 7. Verify Public Endpoints

```sh
curl -I -L <receipt-appcast-download-url>
curl -I -L <reviewed-appcast-feed-url>
curl -I -L <reviewed-website-url>
```

Expected:

- Release asset returns success.
- Appcast is reachable over HTTPS.
- Website is reachable over HTTPS.

## 8. App Update Check

- Open the installed app.
- Run the update check.
- Confirm Sparkle can retrieve update information.
- Confirm the update dialog references the expected version.

## 9. Sync Wiki

```sh
./scripts/update_wiki.sh --push
```

Expected:

- Code Map and Type Index are regenerated.
- GitHub Wiki receives updated pages.
- `docs/wiki` source changes are committed and pushed to `main`.

Skip this manual step when `publish_release.sh` was run with `--push-wiki`.

## Recovery

- If GitHub Release upload fails, inspect the existing release and asset list, keep the accepted receipt/package unchanged, and retry the same publish command after the receipt still validates.
- If the appcast is wrong, fix `docs/appcast.xml`, push `main`, and re-check the appcast URL.
- If notarization or signing fails, do not publish the appcast entry until the package verifies.
- If the update dialog fails, check [Troubleshooting](troubleshooting.md) before changing Sparkle configuration.
