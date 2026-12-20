# Changelog

## 0.6.0-beta.3

- Explain when SWeLL helps and when to keep a working Steam setup.
- Document emulator results, input limitations and optional native Wayland setups.
- Add Qt and Unity profiles and show how to pass multiple arguments.
- Report secure execution and window backend clues for matching Vulkan processes in `--doctor --app`.

## 0.6.0-beta.2

- Add optional profiles for native SDL games, Proton Wayland and a custom data folder.
- Use launcher-neutral paths in the WhiteRecomp and reNut examples.
- Explain when Steam keeps the original command and how to try a profile without overwriting one.

## 0.6.0-beta.1

- Try the Steam overlay and Steam Input on 64-bit Vulkan games using Wayland. Start with `swell %command%` in one game's Steam Launch Options.
- Use `swell --self-test` for wrapper checks and `swell --doctor --report` for a reviewable Markdown report.
- Create owner-only debug logs and refuse symlink log destinations.
- Mark beta release drafts as prereleases. Run all three shell tests before packaging.

Known limits include launchers that drop Steam's renderer preload, 32-bit games and Flatpak Steam. The input proxy still needs XWayland. The compatibility notes distinguish gameplay results from container builds.

## 0.5.2

- Run `swell --self-test` without a game, Steam or a Vulkan bridge.
- Enable contextual completions for Fish, Bash or Zsh with `swell --completion SHELL`. See the README for setup.
- Find launch, diagnostic and bridge commands in the grouped `swell --help` output.
- Separate distribution build results from in-game observations and improve reporting guidance.

## 0.5.1

- Download a ready-to-install archive with a matching SHA-256 checksum.
- Verify versions and test installation from the extracted archive before creating a draft.
- Generate draft release notes from the changelog and keep publication manual.

## 0.5.0

- Add experimental apt-get, dnf and zypper support alongside pacman.
- Preview package commands and preserve interactive package transactions.
- Summarize setup and show launch instructions. Add `--verbose` for Git and CMake output.
- Add offline package tests and a manual container build workflow.

## 0.4.0

- Inspect bridge revisions and compare them with the bundled pins offline.
- Adopt an existing bridge without rebuilding it or guessing its source.
- Stage and verify updates, keep a rollback copy and protect adopted or changed files from removal.
- Support one-time upstream builds by explicit request.

## 0.3.0

- Add local diagnostics with per-game checks, color-aware output and Markdown reports.
- Validate profiles with the actual dry-run parser. Keep profile values out of reports.
- Summarize passing test groups and keep detailed output for failures.

## 0.2.1

- Pin the bridge and header revisions from a successful CachyOS build.
- Record source revisions for new builds and show them in the installation plan.
- Preserve existing installations without assigning a guessed revision.

## 0.2.0

- Add an optional per-user bridge build and an Arch package check.
- Verify existing explicit manifests and library headers before reusing them.
- Add offline installer tests and a manually triggered Linux build check.

## 0.1.0

- First repository development build. Version numbering restarts here.
- Request the 64-bit Wayland bridge layers for a single Steam launch.
- Support per-game profiles, literal arguments, and process diagnostics.
- Provide a per-user installer, uninstaller and optional example profiles.
