"""SWeLL doctor — local, non-interactive diagnostics."""
import argparse
import json
import os
from pathlib import Path
import platform
import re
import shutil
import struct
import subprocess
import sys

VERSION = "0.6.0-beta.3"
LAYERS = (
    ("GE front", "wayland_steam_overlay_front", "libVkLayer_GE_Wayland_SteamOverlay_Front.so"),
    ("Steam component", "steam_overlay_component", "steamoverlayvulkanlayer.so"),
    ("GE back", "wayland_steam_overlay_back", "libVkLayer_GE_Wayland_SteamOverlay_Back.so"),
)


class Report:
    """Public results use fixed vocabulary. Never interpolate raw machine data."""
    def __init__(self, args):
        self.markdown = args.report
        self.verbose = args.verbose and not args.report
        self.color = (sys.stdout.isatty() and not args.report and
                      "NO_COLOR" not in os.environ and os.getenv("TERM") != "dumb")
        self.failed = self.warned = 0
        print(("## " if self.markdown else "") + f"SWeLL {VERSION} diagnostics")

    def section(self, name):
        print(("\n### " if self.markdown else "\n") + name)
        if self.markdown:
            print("\n| Status | Check | Finding |\n| --- | --- | --- |")

    def row(self, level, name, message):
        self.failed += level == "FAIL"
        self.warned += level == "WARN"
        if self.markdown:
            print(f"| {level} | {name} | {message} |")
        else:
            tag = f"{level:4}"
            if self.color:
                code = {"OK": 32, "INFO": 36, "WARN": 33, "FAIL": 31}[level]
                tag = f"\033[{code}m{tag}\033[0m"
            print(f"  {tag}  {name:20} {message}")

    def detail(self, value):
        if self.verbose:
            print(" " * 8 + ascii(str(value)))

    def finish(self):
        print(f"\n{self.failed} failure(s), {self.warned} warning(s). Overlay visibility still needs an in-game test.")
        return int(bool(self.failed))


def system(r):
    r.section("Session")
    try:
        distro = platform.freedesktop_os_release()["ID"]
    except (OSError, KeyError):
        distro = ""
    known = {"arch": "Arch", "cachyos": "CachyOS", "fedora": "Fedora", "ubuntu": "Ubuntu",
             "debian": "Debian", "bazzite": "Bazzite", "opensuse-leap": "openSUSE Leap",
             "opensuse-tumbleweed": "openSUSE Tumbleweed"}
    r.row("INFO", "Distribution", known.get(distro, "Other or unknown"))
    desktop = os.getenv("XDG_CURRENT_DESKTOP", "").split(":")
    r.row("INFO", "Desktop", next((d for d in desktop if d in
          ("KDE", "GNOME", "Hyprland", "sway", "XFCE", "COSMIC")), "Other or unknown"))
    if platform.machine() == "x86_64" and sys.platform == "linux":
        r.row("OK", "Platform", "Linux x86-64")
    else:
        r.row("FAIL", "Platform", "The bridge installer requires x86-64 Linux.")
    if os.getenv("WAYLAND_DISPLAY") or os.getenv("WAYLAND_SOCKET"):
        r.row("INFO", "Wayland", "Display variable present")
    else:
        r.row("WARN", "Wayland", "Run this in the Wayland session used by Steam.")
    if os.getenv("DISPLAY"):
        r.row("INFO", "X11 proxy", "DISPLAY set. Connectivity untested.")
    else:
        r.row("WARN", "X11 proxy", "Check XWayland and DISPLAY in Steam's session.")
    missing = [t for t in ("awk", "grep", "xargs", "readlink") if not shutil.which(t)]
    r.row("FAIL" if missing else "OK", "Diagnostic tools",
          "Install " + ", ".join(missing) if missing else "Found awk, grep, xargs and readlink")
    if os.getenv("VK_LAYER_PATH"):
        r.row("WARN", "Manifest search", "VK_LAYER_PATH overrides normal discovery. Check the explicit manifests.")


def vulkan(r):
    r.section("Vulkan")
    if not shutil.which("vulkaninfo"):
        r.row("INFO", "Runtime probe", "Optional vulkaninfo unavailable. Install vulkan-tools for this check.")
        return
    try:
        result = subprocess.run(["vulkaninfo", "--summary"], timeout=8, stdout=subprocess.PIPE,
                                stderr=subprocess.DEVNULL, text=True, errors="replace",
                                env={**os.environ, "LC_ALL": "C"})
    except (OSError, subprocess.TimeoutExpired):
        r.row("WARN", "Runtime probe", "Could not complete vulkaninfo within 8 seconds. Run it separately.")
        return
    if result.returncode:
        r.row("WARN", "Runtime probe", "vulkaninfo failed. Check the Vulkan loader and graphics driver.")
        return
    out = result.stdout
    surface = "VK_KHR_wayland_surface" in out
    r.row("OK" if surface else "WARN", "Wayland extension",
          "Advertised by the loader" if surface else "Not listed. Check the Vulkan loader and session.")
    devices = re.findall(r"(?m)^\s*deviceName\s*=\s*(.+)$", out)
    drivers = re.findall(r"(?m)^\s*driverName\s*=\s*(.+)$", out)
    r.row("OK" if devices else "WARN", "Vulkan devices",
          f"{len(devices)} enumerated" if devices else "No device names reported. Check the Vulkan driver.")
    for name in devices + drivers:
        r.detail(name)
    known = ("radv", "nvidia", "anv", "amdvlk", "llvmpipe", "intel", "nouveau", "nvk")
    families = [d.upper() for d in known if any(d in name.lower() for name in drivers)]
    if families:
        r.row("INFO", "Driver families", ", ".join(families))


def library(path):
    if not path.is_file():
        return False
    with path.open("rb") as stream:
        head = stream.read(20)
    return head[:6] == b"\x7fELF\x02\x01" and head[16:20] == b"\x03\x00\x3e\x00"


def bridge(r, home):
    r.section("Steam and bridge")
    data = Path(os.getenv("XDG_DATA_HOME") or home / ".local/share")
    lib = home / ".local/lib/steam-overlay-wayland"
    manifests = data / "vulkan/explicit_layer.d"
    roots = [home / ".local/share/Steam", home / ".steam/root", home / ".steam/steam"]
    if os.getenv("STEAM_ROOT"):
        roots.insert(0, Path(os.environ["STEAM_ROOT"]))
    runtime = [p / d for p in roots for d in ("steamrt64", "ubuntu12_64")]
    files = [manifests / f"VkLayer_GE_{key}_64.json" for _, key, _ in LAYERS]
    empty = not any(os.path.lexists(p) for p in files + [lib / row[2] for row in LAYERS[::2]])
    if empty:
        r.row("FAIL", "Bridge", "No default files found. Run bash install.sh --with-bridge from the checkout.")
        files = []
    for (label, key, name), manifest in zip(LAYERS, files):
        r.detail(manifest)
        try:
            if not manifest.is_file():
                r.row("FAIL", label, "Missing. Inspect partial installation with swell --check before repair.")
                continue
            layer = json.loads(manifest.read_text())["layer"]
            target = Path(layer["library_path"])
            if (layer["name"] != f"VK_LAYER_GE_{key}_64" or target.name != name or not target.is_absolute()
                    or (name.startswith("lib") and target.resolve() != (lib / name).resolve())):
                raise ValueError
            r.detail(target)
            if not library(target):
                r.row("FAIL", label, "Target missing or wrong architecture. Check the manifest library path.")
                continue
            if name.startswith("steam"):
                runtime.insert(0, target.parent)
            r.row("OK", label, "Manifest and x86-64 library header verified")
        except (OSError, KeyError, ValueError, TypeError, RuntimeError):
            r.row("FAIL", label, "Unreadable or invalid layer. Check the manifest name, path and permissions.")
    for folder in runtime:
        try:
            if library(folder / "gameoverlayrenderer.so"):
                r.row("OK", "Steam renderer", "64-bit library found")
                r.detail(folder / "gameoverlayrenderer.so")
                break
        except OSError:
            continue
    else:
        r.row("WARN", "Steam renderer", "Start native Steam or check STEAM_ROOT and the client installation.")
    if empty:
        return
    receipt = lib / "swell-sources.json"
    if not receipt.is_file():
        r.row("INFO", "Bridge revision", "Unknown. No source record. Earlier installs can still work.")
        return
    try:
        value = json.loads(receipt.read_text())["bridge"]
        if value == "unknown":
            value = "Unknown original revision"
        elif value == "local":
            value = "Local source"
        elif re.fullmatch("[0-9a-f]{40}", value):
            value = value[:12] if not r.markdown else "Recorded Git revision"
        else:
            raise ValueError
        r.row("INFO", "Bridge revision", value)
    except (OSError, KeyError, ValueError, TypeError):
        r.row("WARN", "Bridge revision", "Invalid source record. Verify the build source separately.")


STEAM_ID = re.compile(r"[1-9][0-9]*")


def profile_id(filename):
    stem = filename.removesuffix(".conf")
    return stem if stem != filename and STEAM_ID.fullmatch(stem) else None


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
}


def profile_entries(folder):
    try:
        return sorted(folder.iterdir())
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


def profiles(r, home, app, wrapper):
    r.section("Configuration")
    folder = Path(os.getenv("XDG_CONFIG_HOME") or home / ".config") / "swell"
    r.detail(folder)
    try:
        candidates = [(p, profile_id(p.name)) for p in profile_entries(folder) if p.name.endswith(".conf")]
    except OSError:
        r.row("FAIL", "Profile directory", "Check config directory permissions.")
        return
    if app:
        candidates = [(p, ident) for p, ident in candidates if ident == app]
    if not candidates:
        r.row("INFO", "Profile", "No matching profile. Steam launch arguments pass through by default.")
        return
    valid = 0
    unexpected = "Could not complete the profile dry run. Retry locally with --dry-run."
    for index, (p, ident) in enumerate(candidates, 1):
        r.detail(p)
        label = f"Profile {index}" if r.markdown else ascii(p.name)[1:-1]
        if not ident:
            r.row("WARN", label, "Ignored filename. Use a positive Steam ID without leading zeros and the .conf suffix.")
            continue
        try:
            check = subprocess.run([wrapper, "--dry-run", "/bin/true"],
                                   env={**os.environ, "SteamAppId": ident, "SWELL_DOCTOR_PROBE": "1"},
                                   stdout=subprocess.DEVNULL, stderr=subprocess.PIPE,
                                   timeout=4, text=True, errors="replace")
        except (OSError, subprocess.TimeoutExpired):
            r.row("FAIL", label, unexpected)
            continue
        code = check.returncode
        if not code:
            valid += 1
        elif code in PROFILE_ERRORS and check.stderr.splitlines()[-1:] == [f"SWELL_PROFILE:{code}"]:
            r.row("WARN" if code == 85 else "FAIL", label, PROFILE_ERRORS[code])
        else:
            r.row("FAIL", label, unexpected)
    if valid:
        r.row("OK", "Profile dry run", f"{valid} passed from the current directory")


def secure_execution(p):
    """Read AT_SECURE for the target ELF ABI. Never assume the host word size."""
    try:
        with (p / "exe").open("rb") as src:
            ident = src.read(6)
        if len(ident) != 6 or ident[:4] != b"\x7fELF" or ident[5] != 1:
            return None
        pair = {1: struct.Struct("<II"), 2: struct.Struct("<QQ")}.get(ident[4])
        if pair is None:
            return None
        data = (p / "auxv").read_bytes()
    except OSError:
        return None
    if len(data) % pair.size:
        return None
    for key, value in pair.iter_unpack(data):
        if key == 0:
            break
        if key == 23:  # AT_SECURE
            return bool(value)
    return None


def window_hint(libs):
    """Loaded plugins provide clues only. A game can use multiple windows."""
    wayland = any(lib.startswith(b"libqwayland") and lib.endswith(b".so") for lib in libs)
    xcb = b"libqxcb.so" in libs
    if wayland and xcb:
        return "Both Qt plugins mapped. Check the game window."
    if xcb:
        return "Qt XCB plugin mapped. Check for X11 before using SWeLL."
    if wayland:
        return "Qt Wayland plugin mapped. Verify the game window."
    if b"UnityPlayer.so" in libs:
        return "Unity detected. Check the selected window backend in Player.log."
    return "Unknown. Check the game log or compositor for the active backend."


def processes(r, app, proc=Path("/proc")):
    r.section("Running applications")
    seen = False
    matches = []
    try:
        entries = list(proc.iterdir())
    except OSError:
        r.row("WARN", "Process access", "Linux procfs is unavailable.")
        return
    for p in entries:
        if not p.name.isdecimal():
            continue
        try:
            if p.stat().st_uid != os.getuid():
                continue
            seen |= (p / "comm").read_bytes().strip() == b"steam"
            if not app:
                continue
            entries_env = (p / "environ").read_bytes().split(b"\0")
            env = dict(line.split(b"=", 1) for line in entries_env if b"=" in line)
            if (env.get(b"SteamAppId") or env.get(b"SteamGameId")) != app.encode():
                continue
            with (p / "maps").open("rb") as src:
                libs = {fields[5].removesuffix(b" (deleted)").rsplit(b"/", 1)[-1] for line in src
                        if len(fields := line.rstrip(b"\n").split(None, 5)) >= 6}
            wanted = env.get(b"VK_INSTANCE_LAYERS", b"").split(b":")
            chain = [f"VK_LAYER_GE_{key}_64".encode() for _, key, _ in LAYERS]
            ordered = any(wanted[i:i+3] == chain for i in range(len(wanted)))
            mapped = [name.encode() in libs for _, _, name in LAYERS]
            matches.append((p.name, any(s.startswith(b"libvulkan.so") for s in libs) or any(mapped),
                            b"gameoverlayrenderer.so" in libs, ordered, mapped, secure_execution(p), window_hint(libs)))
        except OSError:
            continue
    r.row("INFO", "Steam process", "Detected" if seen else "Not seen. Start Steam before testing.")
    if not app:
        return
    active = [m for m in matches if m[1]]
    if not active:
        r.row("WARN", "Game snapshot", "No readable matching Vulkan process. Check during gameplay. Restricted processes can be invisible.")
        return
    complete = False
    for index, (pid, _, renderer, ordered, mapped, secure, hint) in enumerate(active, 1):
        r.detail("PID " + pid)
        summary = "Renderer {} · ordered request {} · layers {}/3".format(
            "yes" if renderer else "no", "yes" if ordered else "no", sum(mapped))
        ready = renderer and all(mapped)
        complete |= ready
        r.row("OK" if ready else "INFO", f"Vulkan process {index}", summary)
        r.row("INFO", f"Window clues {index}", hint)
        if secure:
            r.row("WARN", f"Execution {index}", "AT_SECURE=1. Steam preload and layer settings may be ignored.")
        else:
            state = "AT_SECURE=0" if secure is False else "AT_SECURE unknown"
            r.row("INFO", f"Execution {index}", state)
    if complete:
        r.row("INFO", "Live test", "At least one process has all libraries. Test Shift+Tab and the game layout.")
    elif any(m[5] is not True for m in active):
        active = [m for m in active if m[5] is not True]
        r.row("WARN", "Game snapshot", "No complete process. Verify the game is rendering, then repeat.")
        if any(not m[2] for m in active):
            r.row("INFO", "Steam injection", "Check per-game overlay settings and launcher preload handling.")
        if any(not m[3] for m in active):
            r.row("INFO", "Layer request", "Check launch options and whether a launcher filtered VK_INSTANCE_LAYERS.")
        if any(m[3] and not all(m[4]) for m in active):
            r.row("INFO", "Layer discovery", "Use swell --debug and check the game's manifest search paths.")


def main():
    if sys.version_info < (3, 10):
        sys.exit("SWeLL doctor requires Python 3.10 or newer.")
    parser = argparse.ArgumentParser(prog="swell --doctor", allow_abbrev=False)
    parser.add_argument("wrapper", help=argparse.SUPPRESS)
    parser.add_argument("--app", metavar="APPID")
    parser.add_argument("--verbose", action="store_true", help="show local paths, GPU names and PIDs")
    parser.add_argument("--report", action="store_true", help="produce shareable Markdown without verbose details")
    args = parser.parse_args()
    if args.app is not None and not STEAM_ID.fullmatch(args.app):
        parser.error("expected a positive Steam ID using ASCII digits without leading zeros")
    r = Report(args)
    home = Path.home()
    system(r)
    vulkan(r)
    bridge(r, home)
    profiles(r, home, args.app, args.wrapper)
    processes(r, args.app)
    return r.finish()


if __name__ == "__main__":
    sys.exit(main())
