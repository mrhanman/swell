# Working on SWeLL

SWeLL (Steam Wayland Layer Loader) targets native Steam on x86-64 Linux
and 64-bit Vulkan games using native Wayland windows. The GE bridge needs
XWayland for overlay input. Flatpak Steam and 32-bit bridge installation
are outside the current installer's scope. If the game's default launch
already provides the overlay and desired layout, leave that setup alone.

## Before editing

- Read `CONTRIBUTING.md`, check `git status --short --branch`, and inspect
  the relevant code, docs and tests. Preserve unrelated work and staged changes.
- Keep the diff focused on the requested behavior. For review-only tasks,
  report findings with file locations and distinguish observations from hypotheses.
- Use the current task's authorization. If the maintainer asks for a design
  review first, stop after presenting the design. Otherwise proceed with
  scoped edits and isolated tests.
- Leave the installed wrapper, live profiles, Steam settings and system packages
  alone unless the task explicitly includes them. Keep GitHub actions such as
  pushing, merging, tagging and publishing under maintainer control.

## Preserve launch behavior

- Keep the normal launch path in `swell` independent of Python. Python 3.10+
  is used for management tools, tests and packaging. Keep shell examples for
  interactive use compatible with fish or invoke Bash explicitly.
- Treat profiles as data. Never source or evaluate them. A nonempty `exec=`
  replaces Steam's entire command, including its arguments. Otherwise keep
  the original command intact. In either case, append each `args=` line as
  one literal argument, including empty values.
- Apply Vulkan and SDL defaults first. Resolve profile assignments and
  removals in file order. The last directive for each name wins within that
  step. Distinguish absent and empty values. Keep child names isolated from
  Bash state. Use the same effective values for dry runs and execution.
- Apply manifest discovery last. If the effective data directory changes,
  prepend the original manifest directory to `VK_ADD_LAYER_PATH` when it
  exists and is absent from the list. Skip this adjustment when
  `VK_LAYER_PATH` is nonempty.
- Preserve argument boundaries, process replacement, signals and exit status.
  Keep tests for the `env` and `nice -n 0` launch path with executable names
  containing `=` or consisting of a single `-`.
- Keep the default GE front → Steam component → GE back ordering. Preserve
  unrelated explicit layers and respect documented profile overrides.

## Installation and recovery

- Refuse to overwrite unrelated files. Back up existing wrappers and preserve
  existing profiles on import. Wrapper removal keeps profiles, logs, backups
  and the separately managed bridge.
- Follow `docs/installation.md` for bridge operations. Adoption records
  checksums but cannot establish provenance. Keep direct removal of adopted
  files blocked. Preserve source pins and ownership checks. An explicit
  upstream update runs third-party build code with the header pins unchanged.
- Preserve staged verification, backups and rollback. The five bridge files
  cannot be replaced atomically as a group. Keep recovery directories after
  an interruption.

## Diagnostics and privacy

- Keep `--check` lightweight. Use `scripts/doctor.py` for deeper diagnostics.
  Dry runs can show paths and arguments. Verbose local output can also
  include device details and PIDs. Verify that `--report` suppresses these
  details and colors even with `--verbose`. Review reports before sharing.
- Keep secrets out of profiles. Assignments can appear briefly in the
  argument list of `env`. For history checks, see `scripts/review_history.py`
  and `tests/history.py`.
- Use synthetic profiles and identifiers. Keep personal paths, account and
  shortcut IDs, credentials, raw process environments and private logs out
  of commits, reports and examples. Use generic paths in public documentation.
- A relative `exec=` without an explicit `cwd=` may depend on Steam's Start In
  directory. Distinguish an unresolved path from a confirmed broken profile.
- Loaded libraries alone cannot establish window backend, overlay visibility
  or Steam Input behavior. Report launcher and game processes separately.

## Verify changes

For bug fixes, reproduce the failure with an isolated regression test first
when practical. Use temporary homes and synthetic processes. Avoid relying on
renamed coreutils symlinks as probes. Some implementations reject those names.
Use a small direct-interpreter fixture when testing the child's environment.

Ordinary regression tests need no Steam account, games or network access.
Run relevant checks from the repository root. Check Bash files individually.

```sh
bash -n swell
bash -n install.sh
bash -n uninstall.sh
bash -n tests/test.sh
bash -n tests/shells.sh
shellcheck swell install.sh uninstall.sh tests/test.sh tests/shells.sh
bash tests/test.sh
git diff --check
git diff --cached --check
```

Use `env SWELL_REQUIRE_SHELLS=1 bash tests/test.sh` to match the wrapper CI
regression step with Bash, fish and Zsh. Use `env SWELL_TEST_VERBOSE=1 bash tests/test.sh`
to investigate failures. Explain any narrowly scoped ShellCheck suppression.
Report skipped checks and remaining uncertainties.

For gameplay checks, compare runs with and without SWeLL using the same
build, desktop session and game settings. Test Shift+Tab, the Steam button, automatic layout selection and a
custom binding in gameplay. Recheck with debug logging off. Keep build-only
results separate from gameplay evidence in `docs/compatibility.md`.

## Delivery

- Summarize changed behavior, tests and open issues. Review the staged diff
  before committing. Prefer a focused branch and pull request for each fix.
- Keep versions unchanged during ordinary development. For release work,
  follow `CONTRIBUTING.md`. Packaging reads the working tree, including
  uncommitted changes to listed files. Check the list in `scripts/package.py`
  and preserve normalized timestamps, permissions and ownership.
- Manual dispatch of `release.yml` rehearses the build and tests. A matching
  version tag push creates a draft after verification. Review the archive,
  checksum and release notes before manual publication. Keep published tags fixed.
