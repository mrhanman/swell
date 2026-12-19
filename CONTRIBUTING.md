# Contributing

Run `bash tests/test.sh` from the project root. Run `env SWELL_TEST_VERBOSE=1 bash tests/test.sh` for full output. Tests require Python 3.10+ and use a temporary home and synthetic processes. No games, network access or Steam account are required. Run ShellCheck locally if available with `shellcheck swell install.sh uninstall.sh tests/test.sh`.

For a live comparison, use the same game build, session and launch settings with and without SWeLL. Check Shift+Tab, the Steam button, and automatic gamepad layout selection after gameplay starts. Record launcher behavior separately. Retest without debug logging.

Keep personal configurations outside the repository. Inspect `git diff --cached` before committing. Remove user names, private paths, tokens, account IDs and local shortcut IDs from examples and reports.
