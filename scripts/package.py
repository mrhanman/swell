"""Build and test the SWeLL Linux distribution archive using only local tools."""
import argparse
import hashlib
import io
import os
from pathlib import Path
import re
import subprocess
import sys
import tarfile
import tempfile

ROOT = Path(__file__).resolve().parents[1]
EXEC = ("swell", "install.sh", "uninstall.sh")
FILES = EXEC + (
    "VERSION", "README.md", "LICENSE", "CHANGELOG.md", "CONTRIBUTING.md",
    "scripts/bridge.py", "scripts/doctor.py", "scripts/profiles.py", "examples/renut.conf", "examples/whiterecomp.conf",
    "examples/README.md", "examples/native-sdl.conf", "examples/native-qt.conf", "examples/native-unity.conf", "examples/proton-wayland.conf", "examples/custom-data.conf",
    "docs/installation.md", "docs/troubleshooting.md", "docs/compatibility.md", "docs/configuration.md",
    "assets/brand/README.md", "assets/brand/banner.svg", "assets/brand/icon.svg",
    "assets/brand/logo-dark.svg", "assets/brand/logo-light.svg", "assets/brand/mono.svg",
)


NUMBER = r"(?:0|[1-9][0-9]*)"
RELEASE = re.compile(rf"{NUMBER}\.{NUMBER}\.{NUMBER}(?:-(?:alpha|beta|rc)\.[1-9][0-9]*)?")


def inputs(root, tag):
    data = {}
    for name in FILES:
        path = root / name
        if path.resolve() != path or not path.is_file():
            raise ValueError(f"Missing file or symlink in package path: {name}")
        data[name] = path.read_bytes()
    version = data["VERSION"].decode().strip()
    if not RELEASE.fullmatch(version):
        raise ValueError("Expected major.minor.patch with optional -alpha.N, -beta.N or -rc.N")
    if tag is not None and tag != "v" + version:
        raise ValueError(f"Tag {tag!r} does not match v{version}")
    checks = {
        "README.md": (f"**Steam Wayland Layer Loader** · {version}", f"swell-{version}.tar.gz.sha256"),
        "scripts/doctor.py": (f'VERSION = "{version}"',),
        "swell": (f'--version) echo "SWeLL {version}"',),
    }
    for name, markers in checks.items():
        if not all(m in data[name].decode() for m in markers):
            raise ValueError(f"Version mismatch in {name}")
    sections = re.split(r"^## ", data["CHANGELOG.md"].decode(), flags=re.M)[1:]
    if not sections or sections[0].partition("\n")[0] != version:
        raise ValueError("First changelog heading must match VERSION")
    notes = sections[0].partition("\n")[2].strip()
    if not notes or sum(s.partition("\n")[0] == version for s in sections) != 1:
        raise ValueError("Missing notes or duplicate changelog heading")
    return version, data, notes


def archive(path, data):
    # Fixed names, modes, timestamps and ownership. Never walk the working tree.
    buf = io.BytesIO()
    with tarfile.open(fileobj=buf, mode="w", format=tarfile.USTAR_FORMAT) as tar:
        for name, raw in sorted(data.items()):
            member = tarfile.TarInfo(path.name.removesuffix(".tar.gz") + "/" + name)
            member.mode = 0o755 if name in EXEC else 0o644
            member.size = len(raw)
            tar.addfile(member, io.BytesIO(raw))
    with path.open("xb") as f:
        subprocess.run(["gzip", "-n", "-9"], input=buf.getvalue(), stdout=f, check=True,
                       env={"PATH": os.environ["PATH"]})


def smoke(path, version, data):
    with tempfile.TemporaryDirectory(prefix="swell release ") as tmp:
        home = Path(tmp) / "home"
        home.mkdir()
        tree = Path(tmp) / ("swell-" + version)
        with tarfile.open(path, "r:gz") as tar:
            members = tar.getmembers()
            expected = [tree.name + "/" + n for n in sorted(data)]
            if [m.name for m in members] != expected or not all(m.isfile() for m in members):
                raise ValueError("Unexpected archive contents")
        env = {"HOME": str(home), "PATH": os.environ["PATH"], "LC_ALL": "C.UTF-8"}
        subprocess.run(["tar", "-xzf", path], cwd=tmp, env=env, check=True)
        for name, raw in data.items():
            if (tree / name).read_bytes() != raw:
                raise ValueError(f"Archive mismatch in {name}")
        for script in EXEC:
            subprocess.run(["bash", "-n", script], cwd=tree, env=env, check=True)
        exe = home / ".local/bin/swell"
        def run(*args):
            return subprocess.check_output(args, cwd=tree, env=env, text=True).strip()
        run("./install.sh")
        if run(exe, "--version") != "SWeLL " + version:
            raise ValueError("Installed version mismatch")
        run(exe, "--self-test")
        for shell in ("fish", "bash", "zsh"):
            if not run(exe, "--completion", shell):
                raise ValueError(f"Missing {shell} completion")
        run(exe, "--doctor", "--help")
        run(exe, "--list-profiles")
        run(exe, "--bridge-info")
        if "Command: echo demo" not in run(exe, "--dry-run", "echo", "demo"):
            raise ValueError("Wrapper dry run failed")
        run("./uninstall.sh")
        if exe.exists() or any((home / ".local/lib/swell").glob("*.py")):
            raise ValueError("Uninstall left wrapper or helpers behind")


def build(root, output, tag=None):
    version, data, notes = inputs(root, tag)
    output.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(dir=output) as tmp:
        path = Path(tmp).resolve() / f"swell-{version}.tar.gz"
        archive(path, data)
        digest = hashlib.sha256(path.read_bytes()).hexdigest()
        checksum = path.with_name(path.name + ".sha256")
        checksum.write_text(f"{digest}  {path.name}\n")
        subprocess.run(["sha256sum", "--check", checksum.name], cwd=path.parent, check=True)
        smoke(path, version, data)
        body = path.with_name("release-notes.md")
        intro = ("**Prerelease for testing.** Keep your current Steam launch options handy. "
                 "Try one game first and report overlay and controller results separately.\n\n"
                 if "-" in version else "")
        body.write_text(intro + f"## Changes\n\n{notes}\n\n## Install on Linux\n\n"
                        "Download both named assets below and run these commands in the download folder. "
                        "Keep the archive and checksum together.\n\n"
                        f"```sh\nsha256sum --check {checksum.name} &&\n"
                        f"    tar -xzf {path.name} &&\n    cd swell-{version} &&\n"
                        "    bash install.sh --plan\n```\n\n"
                        "Review the plan, then run `bash install.sh --install-deps`. "
                        "See `docs/installation.md` in the archive for manual setup.\n")
        for file in (path, checksum, body):
            file.replace(output / file.name)
    print(f"Verified SWeLL {version} in {output}")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--tag", help="Require a matching vMAJOR.MINOR.PATCH tag")
    parser.add_argument("--output", type=Path, default=ROOT / "dist")
    args = parser.parse_args()
    try:
        build(ROOT, args.output, args.tag)
    except (OSError, ValueError, tarfile.TarError, subprocess.SubprocessError) as exc:
        sys.exit(f"Packaging failed: {exc}")
