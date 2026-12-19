"""Optional, per-user SWeLL bridge bootstrap for native Steam on x86-64 Linux."""
import argparse
import fcntl
import hashlib
import json
import os
from pathlib import Path
import platform
import re
import shutil
import subprocess
import sys
import tempfile

BRIDGE = "https://github.com/nanomatters/ge-steam-overlay-wayland.git"
HEADERS = "https://github.com/jp7677/dxvk-nvapi.git"
BRIDGE_COMMIT = "829603f5ab8e491ba6c4a128694632fe92d07411"
HEADER_COMMIT = "9c0f214cb66b543ed6604ef04c29fde98832dc77"  # DXVK-NVAPI v0.9.3
SUBMODULES = {
    "external/vkroots": "20733b938267dcac60f6ac105dbb757f9cc8df9c",
    "external/Vulkan-Headers": "e3b1eec08173d6b825cd3ac88c885a63b621504a",
}
RECEIPT = "swell-sources.json"
LAYERS = (
    ("wayland_steam_overlay_front", "libVkLayer_GE_Wayland_SteamOverlay_Front.so"),
    ("steam_overlay_component", "steamoverlayvulkanlayer.so"),
    ("wayland_steam_overlay_back", "libVkLayer_GE_Wayland_SteamOverlay_Back.so"),
)


VERBOSE = False
DISTROS = {
    "arch": "pacman", "cachyos": "pacman",
    "debian": "apt-get", "ubuntu": "apt-get",
    "fedora": "dnf",
    "opensuse-tumbleweed": "zypper", "opensuse-leap": "zypper",
}
PACKAGES = {
    "pacman": "git cmake ninja gcc pkgconf libx11 wayland vulkan-icd-loader",
    "apt-get": "git cmake ninja-build gcc g++ pkg-config libx11-dev libwayland-dev libwayland-bin libvulkan-dev",
    "dnf": "git-core cmake ninja-build gcc gcc-c++ pkgconf-pkg-config libX11-devel wayland-devel vulkan-loader-devel",
    "zypper": "git-core cmake ninja gcc gcc-c++ pkgconf-pkg-config libX11-devel wayland-devel vulkan-devel",
}
INSTALL = {
    "pacman": ("pacman", "-S", "--needed"),
    "apt-get": ("apt-get", "--no-remove", "install"),
    "dnf": ("dnf", "install"),
    "zypper": ("zypper", "install"),
}


def manager():
    try:
        info = platform.freedesktop_os_release()
    except OSError:
        return None
    if Path("/run/ostree-booted").exists() or Path("/usr/sbin/transactional-update").exists():
        return None
    distro = info.get("ID", "")
    if distro in DISTROS:
        return DISTROS[distro]
    # Preserve support for Arch derivatives with an actual pacman installation.
    if "arch" in info.get("ID_LIKE", "").split() and shutil.which("pacman"):
        return "pacman"
    return None


def installed(tool, package):
    if tool == "pacman":
        cmd = ["pacman", "-Q", package]
    elif tool == "apt-get":
        cmd = ["dpkg-query", "-W", "-f=${db:Status-Status} ${Architecture}", package]
    else:
        cmd = ["rpm", "-q", "--qf", "%{ARCH}\\n", package]
    result = subprocess.run(cmd, text=True, capture_output=True)
    if result.returncode == 1:
        return False
    result.check_returncode()
    if tool == "apt-get":
        return result.stdout.strip() in ("installed amd64", "installed all")
    if tool == "pacman":
        return True
    return bool({"x86_64", "noarch"}.intersection(result.stdout.splitlines()))


def dependencies(auto):
    tool = manager()
    query = {"apt-get": "dpkg-query", "pacman": "pacman"}.get(tool, "rpm")
    if not tool or not shutil.which(tool) or not shutil.which(query):
        msg = "Automatic package setup unavailable. Install build tools manually and use --with-bridge."
        if auto:
            raise ValueError(msg)
        print(msg)
        return []
    missing = [p for p in PACKAGES[tool].split() if not installed(tool, p)]
    print("Package manager:", tool)
    print("Missing packages:", " ".join(missing) or "none")
    if missing:
        command = ("sudo", *INSTALL[tool], *missing)
        print("Package command:", *command, flush=True)
        if auto:
            print("Review the package transaction before proceeding.", flush=True)
            run(*command)
    return missing


def run(*args, **kwargs):
    if VERBOSE or args[0] not in ("git", "cmake"):
        subprocess.run(args, check=True, **kwargs)
        return
    with tempfile.TemporaryFile() as log:
        try:
            subprocess.run(args, check=True, stdout=log, stderr=subprocess.STDOUT, **kwargs)
        except subprocess.CalledProcessError:
            log.seek(max(0, log.tell() - 16384))
            print(log.read().decode(errors="replace"), file=sys.stderr)
            print("Retry with --verbose for full build output.", file=sys.stderr)
            raise


def elf64(path):
    with path.open("rb") as f:
        head = f.read(20)
    if head[:6] != b"\x7fELF\x02\x01" or head[16:20] != b"\x03\x00\x3e\x00":
        raise ValueError(f"Expected an x86-64 shared library: {path}")


def find_overlay():
    if os.getenv("STEAM_OVERLAY_LIBRARY"):
        candidates = [Path(os.environ["STEAM_OVERLAY_LIBRARY"])]
    else:
        home = Path.home()
        roots = [home / ".local/share/Steam", home / ".steam/root", home / ".steam/steam"]
        if os.getenv("STEAM_ROOT"):
            roots = [Path(os.environ["STEAM_ROOT"])]
        candidates = [r / sub / "steamoverlayvulkanlayer.so" for r in roots
                      for sub in ("steamrt64", "ubuntu12_64")]
    for path in candidates:
        if path.is_file():
            elf64(path)
            return path.resolve()
    raise ValueError("No 64-bit Steam overlay found. Start native Steam first or set STEAM_OVERLAY_LIBRARY.")


def paths():
    prefix = Path.home() / ".local"
    data = Path(os.getenv("XDG_DATA_HOME") or prefix / "share")
    if not data.is_absolute():
        raise ValueError("XDG_DATA_HOME must be absolute")
    manifests = data / "vulkan/explicit_layer.d"
    libs = prefix / "lib/steam-overlay-wayland"
    return [libs / lib for _, lib in LAYERS if lib.startswith("lib")] + [
        manifests / f"VkLayer_GE_{key}_64.json" for key, _ in LAYERS]


def verify(files, stage=None):
    for manifest, (key, library) in zip(files[2:], LAYERS):
        source = manifest if stage is None else stage / manifest.name
        layer = json.loads(source.read_text())["layer"]
        target = Path(layer["library_path"])
        if layer["name"] != f"VK_LAYER_GE_{key}_64" or target.name != library or not target.is_absolute():
            raise ValueError(f"Unexpected layer in {source}")
        if library.startswith("lib"):
            expected = files[0].parent / library
            if target.resolve() != expected.resolve():
                raise ValueError(f"Unexpected library path in {source}")
            if stage is not None:
                target = stage / library
        elf64(target)


def check_tools():
    for name in ("git", "cmake", "ninja", "cc", "c++", "pkg-config", "wayland-scanner"):
        if not shutil.which(name):
            raise ValueError(f"Missing build tool: {name}")
    run("pkg-config", "--print-errors", "--exists", "x11", "wayland-client", "wayland-cursor")


def revision(dest, expected=None):
    actual = subprocess.check_output(
        ["git", "-C", dest, "rev-parse", "--verify", "HEAD^{commit}"], text=True).strip()
    if expected and actual != expected:
        raise ValueError(f"{dest.name}: expected {expected}, got {actual}")
    return actual


def clone(url, ref, dest):
    if re.fullmatch("[0-9a-f]{40}", ref):
        # The public dependencies use 40-character Git IDs even in a SHA-256 checkout.
        run("git", "init", "--quiet", "--object-format=sha1", dest)
        run("git", "-C", dest, "remote", "add", "origin", url)
        run("git", "-C", dest, "fetch", "--no-tags", "--depth=1", "origin", ref)
        run("git", "-C", dest, "checkout", "--quiet", "--detach", "FETCH_HEAD")
        actual = revision(dest, ref)
    else:
        run("git", "clone", "--depth", "1", "--branch", ref, "--", url, dest)
        actual = revision(dest)
    if VERBOSE:
        print("Source revision:", url, actual, flush=True)
    return actual


def sources(root, selected=None):
    record = {"bridge": "local", "headers": "local"}
    if os.getenv("SWELL_BRIDGE_SOURCE"):
        src = Path(os.environ["SWELL_BRIDGE_SOURCE"]).resolve()
    else:
        src = root / "bridge"
        record["bridge"] = clone(BRIDGE, selected or os.getenv("SWELL_BRIDGE_REF") or BRIDGE_COMMIT, src)
    if not (src / "CMakeLists.txt").is_file():
        raise ValueError(f"No CMakeLists.txt under {src}")
    if os.getenv("VKROOTS_INCLUDE_DIR") and os.getenv("VULKAN_HEADERS_INCLUDE_DIR"):
        vk, vulkan = (Path(os.environ[k]).resolve() for k in
                      ("VKROOTS_INCLUDE_DIR", "VULKAN_HEADERS_INCLUDE_DIR"))
    else:
        checkout = root / "headers"
        record["headers"] = clone(HEADERS, HEADER_COMMIT, checkout)
        run("git", "-C", checkout, "submodule", "update", "--init", "--depth", "1", "--",
            "external/vkroots", "external/Vulkan-Headers")
        for path, expected in SUBMODULES.items():
            record[path] = revision(checkout / path, expected)
        vk = checkout / "external/vkroots"
        vulkan = checkout / "external/Vulkan-Headers/include"
    for header in (vk / "vkroots.h", vulkan / "vulkan/vulkan.h"):
        if not header.is_file():
            raise ValueError(f"Missing header {header}")
    (root / RECEIPT).write_text(json.dumps(record, indent=2) + "\n")
    return src, vk, vulkan


def publish(files, stage, receipt=None):
    # Create exclusive destinations and undo only this run's files on failure.
    created = []
    try:
        targets = list(files)
        if receipt is not None:
            data = managed(files, stage, read_record(receipt), "built")
            (stage / RECEIPT).write_text(json.dumps(data, indent=2) + "\n")
            targets.append(files[0].parent / RECEIPT)
        for path in targets:
            path.parent.mkdir(parents=True, exist_ok=True)
            with (stage / path.name).open("rb") as src, path.open("xb") as dst:
                created.append(path)
                shutil.copyfileobj(src, dst)
        verify(files)
    except BaseException:
        for path in reversed(created):
            path.unlink(missing_ok=True)
        raise


def stage_build(overlay, files, root, selected=None):
    print("Preparing bridge sources...", flush=True)
    src, vk, vulkan = sources(root, selected)
    print("Building and verifying 64-bit bridge...", flush=True)
    out = root / "build"
    stage = root / "stage"
    stage.mkdir()
    run("cmake", "-S", src, "-B", out, "-G", "Ninja", "-DCMAKE_BUILD_TYPE=Release",
        f"-DCMAKE_INSTALL_PREFIX={Path.home() / '.local'}", "-DCMAKE_INSTALL_LIBDIR=lib",
        "-DCMAKE_INSTALL_DATADIR=share", f"-DSTEAM_OVERLAY_LIBRARY={overlay}",
        f"-DVULKAN_HEADERS_INCLUDE_DIR={vulkan}", f"-DVKROOTS_INCLUDE_DIR={vk}")
    run("cmake", "--build", out, "--parallel", "2")
    run("cmake", "--install", out, env={**os.environ, "DESTDIR": str(root / "dest")})
    # Only publish the explicit chain. Never enable a global implicit layer.
    for path in files:
        source = root / "dest" / str(Path.home()).lstrip("/") / ".local"
        folder = "share/vulkan/explicit_layer.d" if path.suffix == ".json" else "lib/steam-overlay-wayland"
        shutil.copyfile(source / folder / path.name, stage / path.name)
    verify(files, stage)
    return stage


def build(overlay, files, root):
    stage = stage_build(overlay, files, root)
    publish(files, stage, root / RECEIPT)


def fingerprints(files, folder=None):
    result = {}
    for file in files:
        path = folder / file.name if folder else file
        if path.is_symlink() or not path.is_file():
            raise ValueError(f"Expected a regular file: {path}")
        result[file.name] = hashlib.sha256(path.read_bytes()).hexdigest()
    return result


def read_record(path):
    if path.is_symlink() or not path.is_file():
        raise ValueError("Expected a regular source record.")
    record = json.loads(path.read_text())
    if not isinstance(record, dict) or not re.fullmatch(r"unknown|local|[a-f0-9]{40}", record.get("bridge", "")):
        raise ValueError("Invalid source record.")
    return record


def managed(files, folder, record, origin):
    return {**record, "origin": origin, "sha256": fingerprints(files, folder),
            "manifest_dir": hashlib.sha256(os.fsencode(files[-1].parent.resolve())).hexdigest()}


def inspect_bridge(files, folder=None):
    if folder is not None and (folder.is_symlink() or not folder.is_dir()):
        raise ValueError("Invalid rollback directory.")
    receipt = (folder or files[0].parent) / RECEIPT
    present = sum(os.path.lexists(folder / f.name if folder else f) for f in files)
    if not present and not folder and not os.path.lexists(receipt):
        return {}
    if present != len(files):
        raise ValueError("Partial bridge or orphaned record. Inspect with swell --check.")
    hashes = fingerprints(files, folder)
    verify(files, folder)
    if not os.path.lexists(receipt):
        if folder:
            raise ValueError("Missing rollback record.")
        return {"bridge": "unknown"}
    record = read_record(receipt)
    if not folder and not {"origin", "sha256", "manifest_dir"}.intersection(record):
        return record
    if (record.get("origin") not in ("built", "adopted") or record.get("sha256") != hashes
            or record.get("manifest_dir") != hashlib.sha256(os.fsencode(files[-1].parent.resolve())).hexdigest()):
        raise ValueError("Bridge files or location changed. Refusing to modify them.")
    return record


def replace_file(source, target):
    with tempfile.NamedTemporaryFile(dir=target.parent, delete=False) as tmp:
        name = Path(tmp.name)
    try:
        shutil.copy2(source, name)
        os.replace(name, target)
    finally:
        name.unlink(missing_ok=True)


def previous(files):
    return files[0].parent / ".swell-previous"


def switch(files, current, stage):
    # Keep a complete copy on disk until verification and backup rotation finish.
    lib = files[0].parent
    backup = previous(files) if stage else lib / ".swell-removed"
    targets = [*files, lib / RECEIPT]
    candidate = inspect_bridge(files, stage) if stage else {}
    if inspect_bridge(files) != current:
        raise ValueError("Installation changed during preparation.")
    old = inspect_bridge(files, backup) if os.path.lexists(backup) else {}
    saved = Path(tempfile.mkdtemp(prefix=".swell-save-", dir=lib))
    retired = saved.with_name(saved.name + "-old")
    try:
        for file in targets:
            shutil.copy2(file, saved / file.name)
        if inspect_bridge(files, saved) != current:
            raise ValueError("Backup verification failed.")
    except BaseException:
        shutil.rmtree(saved)
        raise
    touched = []
    try:
        for file in targets:
            if stage:
                replace_file(stage / file.name, file)
            else:
                file.unlink()
            touched.append(file)
        if inspect_bridge(files) != candidate:
            raise ValueError("Installed files failed verification.")
        if backup.exists():
            backup.rename(retired)
        saved.rename(backup)
    except BaseException:
        if saved.exists():
            print("Restoring original files from", saved, file=sys.stderr)
            if retired.exists():
                retired.rename(backup)
            for file in reversed(touched):
                replace_file(saved / file.name, file)
            if inspect_bridge(files) != current:
                raise ValueError(f"Restore failed. Backup retained at {saved}")
            shutil.rmtree(saved)
        raise
    if retired.exists() and old.get("origin") == "adopted" and old != candidate:
        print("Retained older adopted backup at", retired)
    elif retired.exists():
        # Leave unrelated files alone, even inside a backup folder.
        for file in targets:
            (retired / file.name).unlink()
        if not any(retired.iterdir()):
            retired.rmdir()


def upstream():
    output = subprocess.check_output(["git", "ls-remote", "--exit-code", BRIDGE, "refs/heads/main"],
                                     text=True, timeout=30)
    match = re.fullmatch(r"([0-9a-f]{40})\s+refs/heads/main", output.strip())
    if not match:
        raise ValueError("Cannot resolve upstream main.")
    return match[1]


def lifecycle(args, files):
    action = args.action
    dry = args.dry_run
    current = inspect_bridge(files)
    lib = files[0].parent
    receipt = lib / RECEIPT
    backup = previous(files) if current else lib / ".swell-removed"
    origin = current.get("origin")
    selected = upstream() if args.upstream else BRIDGE_COMMIT
    expected = {"bridge": selected, "headers": HEADER_COMMIT, **SUBMODULES}
    matches = all(current.get(k) == v for k, v in expected.items())
    print("Installation:", origin or ("unmanaged" if current else "absent"))
    print("Installed revision:", current.get("bridge", "none"))
    print("Recommended revision:", BRIDGE_COMMIT)
    if args.upstream:
        print("Upstream main (experimental):", selected)
    if action == "bridge-info":
        print("Rollback revision:", inspect_bridge(files, backup)["bridge"] if os.path.lexists(backup) else "none")
        return
    if action == "check-updates":
        if not current:
            print("Install with bash install.sh --with-bridge.")
        elif matches:
            print("Recorded sources match the selected revisions.")
        elif current["bridge"] in ("unknown", "local"):
            print("Cannot compare the installed revision. A build of the selected revision is available.")
        else:
            print("Selected build inputs differ or are incomplete. No version ordering inferred.")
        if current and not origin:
            print("Adopt with swell --adopt-bridge before making changes.")
        return
    if not current and action == "rollback-bridge" and os.path.lexists(backup):
        prior = inspect_bridge(files, backup)
        print("Restore removed build:", prior["bridge"])
        if not dry:
            with tempfile.TemporaryDirectory() as tmp:
                stage = Path(tmp)
                for file in files:
                    shutil.copy2(backup / file.name, stage / file.name)
                if fingerprints(files, stage) != prior["sha256"]:
                    raise ValueError("Backup changed during restore.")
                publish(files, stage, backup / RECEIPT)
            print("Restored removed build.")
        return
    if not current:
        raise ValueError("No bridge installed. Use bash install.sh --with-bridge.")
    if action == "adopt-bridge":
        if origin:
            print("Already managed.")
            return
        data = managed(files, None, current, "adopted")
        if dry:
            print("Would record checksums only. All five files stay in place.")
            return
        with tempfile.TemporaryDirectory(dir=lib) as tmp:
            new = Path(tmp) / RECEIPT
            new.write_text(json.dumps(data, indent=2) + "\n")
            if os.path.lexists(receipt):
                os.replace(new, receipt)
            else:
                os.link(new, receipt)
        print("Adopted existing bridge. All five files unchanged.")
        return
    if not origin:
        raise ValueError("Unmanaged bridge. Review it before using --adopt-bridge.")
    if action == "remove-bridge":
        if origin != "built":
            raise ValueError("Adopted files are protected. Only SWeLL builds can be removed.")
        if dry:
            print("Would remove the five active files and receipt, keeping a backup.")
            return
        if not args.yes:
            raise ValueError("Close games and confirm with --remove-bridge --yes.")
        switch(files, current, None)
        print("Removed active bridge. Use --rollback-bridge to restore it.")
        return
    if action == "rollback-bridge":
        if not os.path.lexists(backup):
            raise ValueError("No previous installation to restore.")
        prior = inspect_bridge(files, backup)
        print("Rollback target:", prior["bridge"])
        if not dry:
            switch(files, current, backup)
            print("Restored and verified previous bridge.")
        return
    if action != "update-bridge":
        raise ValueError("Unknown bridge action.")
    if matches:
        print("Already at selected revisions.")
        return
    if any(os.getenv(k) for k in ("SWELL_BRIDGE_SOURCE", "SWELL_BRIDGE_REF",
                                   "VKROOTS_INCLUDE_DIR", "VULKAN_HEADERS_INCLUDE_DIR")):
        raise ValueError("Unset source and header overrides before updating.")
    if dry:
        print("Would build and verify the selected revision before replacement.")
        return
    check_tools()
    with tempfile.TemporaryDirectory(prefix="swell-") as tmp:
        root = Path(tmp)
        stage = stage_build(find_overlay(), files, root, selected)
        record = read_record(root / RECEIPT)
        if any(record.get(k) != v for k, v in expected.items()):
            raise ValueError("Unexpected build revisions.")
        (stage / RECEIPT).write_text(json.dumps(managed(files, stage, record, "built"), indent=2) + "\n")
        switch(files, current, stage)
    print("Updated and verified bridge. Use --rollback-bridge to undo.")


def main():
    parser = argparse.ArgumentParser(allow_abbrev=False)
    actions = parser.add_mutually_exclusive_group()
    for action in ("bridge-info", "check-updates", "adopt-bridge", "update-bridge", "rollback-bridge", "remove-bridge"):
        actions.add_argument("--" + action, dest="action", action="store_const", const=action)
    parser.add_argument("--upstream", action="store_true")
    parser.add_argument("--dry-run", action="store_true")
    parser.add_argument("--yes", action="store_true")
    parser.add_argument("--plan", action="store_true")
    parser.add_argument("--install-deps", action="store_true")
    global VERBOSE
    parser.add_argument("--verbose", action="store_true")
    args = parser.parse_args()
    VERBOSE = args.verbose
    if platform.system() != "Linux" or platform.machine() != "x86_64":
        raise ValueError("Bridge setup currently supports x86-64 Linux only.")
    read_only = args.action in ("bridge-info", "check-updates")
    if (args.action and (args.plan or args.install_deps)
            or args.upstream and args.action not in ("check-updates", "update-bridge")
            or args.yes and args.action != "remove-bridge"
            or args.dry_run and (read_only or not args.action)):
        parser.error("Incompatible options")
    if os.geteuid() == 0 and not (args.plan or (read_only or args.dry_run) and not args.upstream):
        raise ValueError("Run the installer as your regular Steam user.")
    files = paths()
    if args.action:
        if read_only or args.dry_run or not files[0].parent.is_dir():
            return lifecycle(args, files)
        fd = os.open(files[0].parent, os.O_RDONLY | os.O_DIRECTORY)
        try:
            fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
            return lifecycle(args, files)
        finally:
            os.close(fd)
    present = [p for p in files if os.path.lexists(p)]
    receipt = files[0].parent / RECEIPT
    if present:
        if len(present) != len(files):
            raise ValueError("Partial bridge found. No files changed. Inspect missing paths with ./swell --check.")
        record = inspect_bridge(files)
        print("Existing 64-bit bridge verified. Skipping package installation and build.")
        print("Recorded revision:", record["bridge"])
        if args.verbose or args.plan:
            print("Installation:", record.get("origin", "unmanaged"))
            if args.verbose and receipt.is_file():
                print("Recorded sources:", receipt.read_text().strip())
        return
    if os.path.lexists(receipt):
        raise ValueError(f"Orphaned source record. Review {receipt} before rebuilding.")
    if bool(os.getenv("VKROOTS_INCLUDE_DIR")) != bool(os.getenv("VULKAN_HEADERS_INCLUDE_DIR")):
        raise ValueError("Supply both header overrides together.")
    overlay = find_overlay()
    if args.verbose or args.plan:
        print("Steam overlay:", overlay)
        print("Libraries:", files[0].parent)
        print("Manifests:", files[-1].parent)
    else:
        print("Steam Vulkan overlay library found.")
    missing = dependencies(args.install_deps and not args.plan) if args.plan or args.install_deps else []
    if args.plan:
        print("Bridge:", os.getenv("SWELL_BRIDGE_SOURCE") or BRIDGE + " " + (os.getenv("SWELL_BRIDGE_REF") or BRIDGE_COMMIT))
        print("Headers:", "local" if os.getenv("VKROOTS_INCLUDE_DIR") else HEADERS + " " + HEADER_COMMIT)
        if not missing:
            check_tools()
        return
    check_tools()
    print("Build tools verified.")
    with tempfile.TemporaryDirectory(prefix="swell-") as tmp:
        build(overlay, files, Path(tmp))
    print("Installed and verified the explicit 64-bit bridge.")


if __name__ == "__main__":
    try:
        main()
    except (OSError, ValueError, KeyError, TypeError, subprocess.SubprocessError) as exc:
        sys.exit(f"SWeLL bridge setup failed: {exc}")
