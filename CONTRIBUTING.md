# Contributing

From a source checkout, run `bash tests/test.sh` at the project root. Shell tests skip unavailable shells locally. Use `env SWELL_REQUIRE_SHELLS=1 bash tests/test.sh` to require Bash, Fish and Zsh. Run `env SWELL_TEST_VERBOSE=1 bash tests/test.sh` for full output. Tests require Python 3.10+ and use a temporary home and synthetic processes. No games, network access or Steam account are required. Run ShellCheck locally if available with `shellcheck swell install.sh uninstall.sh tests/test.sh`.

For a live comparison, use the same game build, session and launch settings with and without SWeLL. Check Shift+Tab, the Steam button, and automatic gamepad layout selection after gameplay starts. Record launcher behavior separately. Retest without debug logging.

Keep personal configurations outside the repository. Inspect `git diff --cached` before committing. Remove user names, private paths, tokens, account IDs and local shortcut IDs from examples and reports.

## Preparing a release

Use a clean source checkout. The installer archive excludes the packaging script, workflows and tests. The local packaging script reads files from the working tree, including edits to listed files. Review those edits first.

1. Set the same version in `VERSION`, `swell`, `scripts/doctor.py`, the README (including download names) and `tests/test.sh`. Use MAJOR.MINOR.PATCH with optional `-alpha.N`, `-beta.N` or `-rc.N` starting at 1. Put a single matching version section such as `## 0.6.0-beta.1` first in the changelog with the release notes below it.
2. Run `bash tests/test.sh` and `python3 -IB scripts/package.py`. Inspect the archive, checksum and release notes in `dist/`. Run `sha256sum --check` on the checksum file from that directory. The script requires Python 3.10+, Bash, GNU tar, gzip and coreutils.
3. Commit and push the reviewed changes. Run `gh workflow run release.yml --ref main` for a rehearsal. Download the `swell-package` workflow artifact to inspect the files. Manual runs only build and test.
4. After checking the commit and CI results, push its matching annotated version tag. A push of a matching v-prefixed tag runs the tests again and creates a draft with the archive and checksum. Versions with a suffix also set the prerelease flag. The draft job needs repository contents write permission. It refuses to replace an existing release.
5. Review the notes, verify both downloads and test in a game before publishing manually. If an upload failed after draft creation, inspect that draft before retrying. Keep a published tag fixed.

The package file list is explicit in `scripts/package.py`. Review it when adding documentation, examples, assets or runtime helpers. Dates, file modes and owner fields are normalized. Compare checksums from the same compressor version when checking reproducibility.
