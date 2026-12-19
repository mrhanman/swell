"""Optional, per-user SWeLL bridge bootstrap for native Steam on x86-64 Linux."""
import argparse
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
PACKAGES = ("git", "cmake", "ninja", "gcc", "pkgconf", "libx11", "wayland", "vulkan-icd-loader")
LAYERS = (
    ("wayland_steam_overlay_front", "libVkLayer_GE_Wayland_SteamOverlay_Front.so"),
    ("steam_overlay_component", "steamoverlayvulkanlayer.so"),
    ("wayland_steam_overlay_back", "libVkLayer_GE_Wayland_SteamOverlay_Back.so"),
)


def run(*args, **kwargs):
    subprocess.run(args, check=True, **kwargs)


def arch():
    info = platform.freedesktop_os_release()
    return bool({"arch", "cachyos"} & {info["ID"], *info.get("ID_LIKE", "").split()})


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
    print("Source revision:", url, actual, flush=True)
    return actual


def sources(root):
    record = {"bridge": "local", "headers": "local"}
    if os.getenv("SWELL_BRIDGE_SOURCE"):
        src = Path(os.environ["SWELL_BRIDGE_SOURCE"]).resolve()
    else:
        src = root / "bridge"
        record["bridge"] = clone(BRIDGE, os.getenv("SWELL_BRIDGE_REF") or BRIDGE_COMMIT, src)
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
            shutil.copyfile(receipt, stage / RECEIPT)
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


def build(overlay, files, root):
    src, vk, vulkan = sources(root)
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
    publish(files, stage, root / RECEIPT)


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--plan", action="store_true")
    parser.add_argument("--install-deps", action="store_true")
    args = parser.parse_args()
    if platform.system() != "Linux" or platform.machine() != "x86_64":
        raise ValueError("Bridge setup currently supports x86-64 Linux only.")
    if os.geteuid() == 0 and not args.plan:
        raise ValueError("Run the installer as your regular Steam user.")
    files = paths()
    present = [p for p in files if os.path.lexists(p)]
    receipt = files[0].parent / RECEIPT
    if present:
        if len(present) != len(files):
            raise ValueError("Partial bridge found. No files changed. Inspect missing paths with ./swell --check.")
        verify(files)
        if receipt.is_file():
            print("Recorded sources:", receipt.read_text().strip())
        else:
            print("Existing bridge has no SWeLL source record. Revision unknown.")
        print("Existing 64-bit bridge verified. Skipping package installation and build.")
        return
    if os.path.lexists(receipt):
        raise ValueError(f"Orphaned source record. Review {receipt} before rebuilding.")
    if bool(os.getenv("VKROOTS_INCLUDE_DIR")) != bool(os.getenv("VULKAN_HEADERS_INCLUDE_DIR")):
        raise ValueError("Supply both header overrides together.")
    overlay = find_overlay()
    print("Steam overlay:", overlay)
    print("Install libraries in", files[0].parent, "and manifests in", files[-1].parent)
    missing = []
    if shutil.which("pacman") and arch():
        missing = [p for p in PACKAGES if subprocess.run(
            ["pacman", "-Q", p], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL).returncode]
        print("Missing Arch packages:", " ".join(missing) or "none")
    elif args.install_deps:
        raise ValueError("Automatic package installation requires Arch or CachyOS. Try --with-bridge.")
    if args.plan:
        print("Bridge:", os.getenv("SWELL_BRIDGE_SOURCE") or BRIDGE + " " + (os.getenv("SWELL_BRIDGE_REF") or BRIDGE_COMMIT))
        print("Headers:", "local" if os.getenv("VKROOTS_INCLUDE_DIR") else HEADERS + " " + HEADER_COMMIT)
        if not missing:
            check_tools()
        return
    if missing and args.install_deps:
        print("Review pacman's transaction before proceeding.", flush=True)
        run("sudo", "pacman", "-S", "--needed", *missing)
    check_tools()
    with tempfile.TemporaryDirectory(prefix="swell-") as tmp:
        build(overlay, files, Path(tmp))
    print("Installed and verified the explicit 64-bit bridge.")


if __name__ == "__main__":
    try:
        main()
    except (OSError, ValueError, KeyError, TypeError, subprocess.CalledProcessError) as exc:
        sys.exit(f"SWeLL bridge setup failed: {exc}")
