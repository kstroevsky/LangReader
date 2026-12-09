# Release Checklist

Use this checklist before publishing a Leaf Reader release.

## Before Building

- Confirm the working tree is clean or only contains intended release changes.
- Add a `## What's New in <version>` section to `README.md` with user-facing release notes.
- Confirm the target version is valid:

```sh
./scripts/bump_version.sh --check <version>
```

- Run the full local check:

```sh
./scripts/check.sh
```

## Package

- Build the signed and notarized installer:

```sh
SPARKLE_PRIVATE_KEY_FILE=/path/to/sparkle-ed25519-private-key ./scripts/release_pkg.sh <version>
```

- Verify package signature:

```sh
pkgutil --check-signature release/<version>/LeafReader-<version>.pkg
```

- Verify Gatekeeper assessment when needed:

```sh
spctl --assess --type install release/<version>/LeafReader-<version>.pkg
```

- Run the package smoke test:

```sh
./scripts/smoke_release_pkg.sh <version>
```

- Confirm the smoke test reports both `arm64` and `x86_64` app architectures.

- Review app, package, speech runtime size, and the largest bundled runtime files:

```sh
./scripts/release_size_report.sh <version>
```

- Complete clean-install, reinstall, upgrade, recovery, package-smoke, and candidate acceptance against this exact package. Preserve the evidence files used for the reviewed release receipt.

## Appcast

- Confirm `docs/appcast.xml` uses the intended version.
- Confirm the enclosure URL points to the GitHub Release asset.
- Confirm the package length and Sparkle EdDSA signature are current.
- Check the appcast URL:

```sh
curl -I -L https://dowellhz.github.io/LeafReader/appcast.xml
curl -I -L https://leafreader.space/appcast.xml
```

## Publish

- Finalize a reviewed acceptance receipt that binds the exact source commit, fetch/push remote URLs, target branch, package path/SHA-256/size, installed app identity, installer/notary evidence, appcast SHA-256/signature/size/URL, required acceptance evidence, GitHub destination/tag, and publication authority.
- Rehearse the publication preflight without external mutation:

```sh
./scripts/publish_release.sh <version> --receipt release/<version>/accepted-release-receipt.json --dry-run
```

- Publish the accepted package:

```sh
./scripts/publish_release.sh <version> --receipt release/<version>/accepted-release-receipt.json
```

Use `--push-wiki` when the release should sync GitHub Wiki after the accepted package is verified remotely. Use `--cleanup-releases` to remove old ignored local release artifacts after a successful publish.

- Confirm the Git tag exists:

```sh
git tag --list "v<version>"
```

- Confirm the GitHub Release asset downloads:

```sh
curl -I -L <receipt-appcast-download-url>
```

## After Publishing

- Open Leaf Reader and run the update check.
- Confirm the website download link points to the new version.
- Confirm `README.md` current version, tag, and installer link are updated.
- Run Wiki update if it was not included in the publish command and the release changed architecture, scripts, or docs:

```sh
./scripts/update_wiki.sh --push
```

## Rollback Notes

- If GitHub Release upload fails, keep the accepted receipt, tag, and local package. Retry the same publish command only after confirming the receipt still validates. The publish flow reuses an existing exact tag/release and verifies the uploaded bytes before advancing the source branch.
- If appcast metadata is wrong, fix `docs/appcast.xml`, commit, push, and re-check the update dialog.
- If notarization fails, do not publish the appcast entry until the package is signed and accepted.
