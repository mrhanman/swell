# SWeLL profiles helper
"""SWeLL profiles — local inventory and wrapper validation."""
from __future__ import annotations

from collections import Counter
import os
from pathlib import Path
import re
import subprocess
import sys
from typing import NamedTuple

STEAM_ID = re.compile(r"[1-9][0-9]*")


# Private dry-run protocol with swell's profile_error. Require both the
# exit status and final marker so unrelated subprocess errors stay failures.
PROFILE_ERRORS = {
    80: "Check profile permissions and symbolic links. A readable regular file is required.",
    81: "Check directive names and syntax with --dry-run.",
    82: "Check variable names in env.NAME and unset directives.",
    83: "Set cwd to an accessible directory or omit it to use Steam's Start In.",
    84: "Check exec, cwd and execute permissions. The launcher is missing or not executable.",
    85: "Relative exec could not be verified here. Check Steam's Start In directory or set cwd.",
    86: "Check LD_PRELOAD library access and spaces in the path.",
    87: "Duplicate AppID. Keep one profile per identifier.",
    88: "Unsafe profile name. Rename to the numeric filename or use a safe descriptive name.",
}


def profile_entries(folder):
    try:
        entries = sorted(folder.iterdir())
        if not os.access(folder, os.X_OK):
            raise PermissionError("Profile directory is not searchable")
        return entries
    except FileNotFoundError:
        # A dangling link also gives ENOENT. Check the nearest existing entry.
        for path in (folder, *folder.parents):
            try:
                path.lstat()
            except FileNotFoundError:
                continue
            path.stat()
            return []
        raise


class Profile(NamedTuple):
    path: Path
    ident: str | None
    name: str | None


def parse_filename(path):
    # Reserve the final suffix even for unsafe descriptions. The wrapper
    # checks name safety before opening the file (probe code 88).
    name, separator, ident = path.name.removesuffix(".conf").rpartition(" - ")
    return Profile(path, ident if STEAM_ID.fullmatch(ident) else None, name if separator else None)


def inventory(folder, app=None):
    entries = [parse_filename(p) for p in profile_entries(folder) if p.name.endswith(".conf")]
    return [entry for entry in entries if app is None or entry.ident == app]


def validate(wrapper, entry, counts):
    ident = entry.ident
    if not ident:
        return "WARN", "Ignored filename. Use a positive Steam ID without leading zeros and the .conf suffix."
    if counts[ident] > 1:
        return "FAIL", PROFILE_ERRORS[87]
    unexpected = "Could not complete the profile dry run. Retry locally with --dry-run."
    try:
        check = subprocess.run([wrapper, "--dry-run", "/bin/true"],
                               env={**os.environ, "SteamAppId": ident, "SWELL_DOCTOR_PROBE": "1"},
                               stdout=subprocess.DEVNULL, stderr=subprocess.PIPE,
                               timeout=4, text=True, errors="replace")
    except (OSError, subprocess.TimeoutExpired):
        return "FAIL", unexpected
    code = check.returncode
    if not code:
        return "OK", ""
    if code in PROFILE_ERRORS and check.stderr.splitlines()[-1:] == [f"SWELL_PROFILE:{code}"]:
        return "WARN" if code == 85 else "FAIL", PROFILE_ERRORS[code]
    return "FAIL", unexpected


def results(wrapper, entries):
    counts = Counter(entry.ident for entry in entries)
    for entry in entries:
        yield (entry, *validate(wrapper, entry, counts))


def display(text):
    # Keep ordinary Unicode readable. Escape backslashes too, so a literal
    # escape sequence stays distinct from an actual control character.
    return "".join(ch if ch.isprintable() and ch != "\\" else ascii(ch)[1:-1] for ch in text)


def label(entry):
    name = entry.name if entry.ident else entry.path.name
    text = "—" if name is None else display(name) or "(empty)"
    if name and (name.startswith(" ") or name.endswith(" ")):
        text = f'"{text}"'
    return text + (" (symlink)" if entry.path.is_symlink() else "")


def list_profiles(wrapper):
    folder = Path(os.getenv("XDG_CONFIG_HOME") or Path.home() / ".config") / "swell"
    try:
        entries = inventory(folder)
        entries.sort(key=lambda e: (e.ident is None, len(e.ident or ""), e.ident or ""))
        labels = [label(entry) for entry in entries]
    except OSError:
        sys.exit("Cannot list profiles. Check profile directory permissions.")
    if not entries:
        print("No profiles found.")
        return 0
    # Bound padding so one very long filename cannot stretch every row.
    id_width = min(20, max(5, max(len(e.ident or "") for e in entries)))
    name_width = min(36, max(4, max(map(len, labels))))
    print(f"{'APPID':{id_width}}  {'NAME':{name_width}}  STATUS")
    failed = False
    for name, (entry, status, message) in zip(labels, results(wrapper, entries)):
        print(f"{entry.ident or '—':{id_width}}  {name:{name_width}}  {status}"
              + (f": {message}" if message else ""))
        failed |= status == "FAIL"
    return int(failed)


if __name__ == "__main__":
    if sys.version_info < (3, 10):
        sys.exit("Profile listing requires Python 3.10 or newer.")
    sys.exit(list_profiles(sys.argv[1]))
