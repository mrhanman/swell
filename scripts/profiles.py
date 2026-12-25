# SWeLL profiles helper
"""SWeLL profiles — local inventory, wrapper validation and safe renaming."""
from __future__ import annotations

from collections import Counter
import errno
import os
import stat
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


def load_rename():
    try:
        import ctypes
        rename = ctypes.CDLL(None, use_errno=True).renameat2
    except (ImportError, AttributeError) as exc:
        raise OSError(errno.ENOSYS, "renameat2 unavailable") from exc
    rename.argtypes = [ctypes.c_int, ctypes.c_char_p, ctypes.c_int, ctypes.c_char_p, ctypes.c_uint]
    rename.restype = ctypes.c_int
    return rename


def rename_noreplace(rename, fd, source, target):
    import ctypes
    # Linux RENAME_NOREPLACE. Never retry with ordinary rename.
    if rename(fd, os.fsencode(source), fd, os.fsencode(target), 1):
        code = ctypes.get_errno()
        raise OSError(code, os.strerror(code))


def rename_profile(folder, source, target, dry):
    # Bash has validated the descriptions. Only accept single components
    # of the same ID here, even when called outside the wrapper.
    ident = parse_filename(Path(source)).ident
    for name in (source, target):
        if not ident or "/" in name or not name.endswith(".conf") or parse_filename(Path(name)).ident != ident:
            sys.exit("Expected two profile filenames for the same AppID.")
    fd = os.open(folder, os.O_DIRECTORY | os.O_RDONLY)
    try:
        original = os.stat(source, dir_fd=fd, follow_symlinks=False)
        if not stat.S_ISREG(original.st_mode):
            sys.exit("Rename requires a regular profile. Remove symbolic links or nonregular entries manually.")
        matches = [name for name in os.listdir(fd)
                   if name.endswith(".conf") and parse_filename(Path(name)).ident == ident]
        if matches != [source]:
            sys.exit("Profile selection changed or duplicates exist. Check swell --list-profiles.")
        old, new = ascii(str(folder / source)), ascii(str(folder / target))
        if source == target:
            print(f"No changes needed for {old}.")
            return
        limit = os.fpathconf(fd, "PC_NAME_MAX")
        if limit >= 0 and len(os.fsencode(target)) > limit:
            raise OSError(errno.ENAMETOOLONG, "filename too long")
        if not os.access(".", os.W_OK | os.X_OK, dir_fd=fd):
            raise PermissionError(errno.EACCES, "directory access")
        # A case-folding filesystem may also resolve an alternate spelling.
        try:
            os.stat(target, dir_fd=fd, follow_symlinks=False)
        except FileNotFoundError:
            pass
        else:
            raise FileExistsError(errno.EEXIST, "destination exists")
        rename = load_rename()
        if dry:
            print(f"Would rename profile {old} to {new}")
            return
        # A source swap after this check remains possible. Only the
        # destination exclusion is atomic with the rename.
        current = os.stat(source, dir_fd=fd, follow_symlinks=False)
        if not stat.S_ISREG(current.st_mode) or not os.path.samestat(original, current):
            sys.exit("Source profile changed. Check swell --list-profiles before retrying.")
        rename_noreplace(rename, fd, source, target)
        print(f"Renamed profile {old} to {new}")
    finally:
        os.close(fd)


def rename_command(folder, source, target, dry):
    try:
        rename_profile(Path(folder), source, target, dry == "1")
    except OSError as exc:
        unsupported = "Safe rename requires Python ctypes, libc renameat2 and filesystem support for RENAME_NOREPLACE."
        message = {
            errno.EEXIST: "Destination exists. Check swell --list-profiles.",
            errno.ENOENT: "Source or directory disappeared. Check swell --list-profiles.",
            errno.EACCES: "Check profile directory read, write and search permissions.",
            errno.EPERM: "Permission denied. Check directory ownership and filesystem restrictions.",
            errno.EROFS: "Profile filesystem is read-only.",
            errno.ENAMETOOLONG: "Profile filename too long. Choose a shorter name.",
            errno.EXDEV: "Cannot rename across filesystems.",
            errno.ENOSYS: unsupported, errno.EINVAL: unsupported, errno.EOPNOTSUPP: unsupported,
        }.get(exc.errno, f"Filesystem error {exc.errno}. Check swell --list-profiles.")
        sys.exit(f"Cannot rename profile. {message}")


if __name__ == "__main__":
    if sys.version_info < (3, 10):
        sys.exit("Profile management requires Python 3.10 or newer.")
    if len(sys.argv) == 7 and sys.argv[2] == "rename" and sys.argv[6] in ("0", "1"):
        rename_command(*sys.argv[3:])
    elif len(sys.argv) == 2:
        sys.exit(list_profiles(sys.argv[1]))
    else:
        sys.exit("Run swell --help for profile commands.")
