"""Offline tests. The build fixture never uses the network, pacman or Steam."""
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from scripts import bridge as b


class Installer(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.overlay = self.root / "Steam Client/steamrt64/steamoverlayvulkanlayer.so"
        env = patch.dict(os.environ, {"HOME": str(self.root), "PATH": os.environ["PATH"],
                         "STEAM_ROOT": str(self.overlay.parents[1]),
                         "XDG_DATA_HOME": str(self.root / "game data")}, clear=True)
        env.start()
        self.addCleanup(env.stop)
        self.files = b.paths()
        self.elf = Path("/bin/true").read_bytes()
        self.overlay.parent.mkdir(parents=True)
        self.overlay.write_bytes(self.elf)
        self.stage = self.root / "stage"
        self.stage.mkdir()
        for path in self.files[:2]:
            (self.stage / path.name).write_bytes(self.elf)
        for mf, (name, lib) in zip(self.files[2:], b.LAYERS):
            target = self.overlay if name == "steam_overlay_component" else self.files[0].parent / lib
            data = {"layer": {"name": f"VK_LAYER_GE_{name}_64", "library_path": str(target)}}
            (self.stage / mf.name).write_text(json.dumps(data))

    def invoke(self, *args):
        with patch.object(sys, "argv", ["bridge.py", *args]), patch.object(os, "geteuid", return_value=1000):
            b.main()

    def test_install_and_reuse(self):
        b.verify(self.files, self.stage)
        b.publish(self.files, self.stage)
        with patch.object(b, "run", side_effect=AssertionError):
            self.invoke("--install-deps")
            self.invoke("--plan")
        subprocess.run(["bash", "swell", "--check"], check=True)
        self.overlay.unlink()
        with self.assertRaises(FileNotFoundError):
            self.invoke()

    def test_collision_rolls_back(self):
        collision = self.files[3]
        collision.parent.mkdir(parents=True)
        collision.write_text("original")
        with self.assertRaises(FileExistsError):
            b.publish(self.files, self.stage)
        self.assertEqual(collision.read_text(), "original")
        self.assertFalse(any(p.exists() for p in self.files[:3]))
        with self.assertRaisesRegex(ValueError, "Partial"):
            self.invoke()

    def test_invalid_library(self):
        self.overlay.write_bytes(b"not a library")
        with self.assertRaises(ValueError):
            self.invoke()

    def test_invalid_manifest(self):
        (self.stage / self.files[2].name).write_text("invalid")
        with self.assertRaises(ValueError):
            b.verify(self.files, self.stage)

    def test_pacman_and_plan(self):
        def query(cmd, **kwargs):
            self.assertEqual(cmd[:2], ["pacman", "-Q"])
            return subprocess.CompletedProcess(cmd, int(cmd[2] == "ninja"))
        with patch.object(b, "arch", return_value=True), patch.object(b.shutil, "which", return_value="tool"), \
                patch.object(subprocess, "run", side_effect=query), patch.object(b, "run") as run, \
                patch.object(b, "build") as build:
            self.invoke("--plan")
            run.assert_not_called()
            build.assert_not_called()
            self.invoke("--install-deps")
            run.assert_any_call("sudo", "pacman", "-S", "--needed", "ninja")
            build.assert_called_once()

    def test_staged_build(self):
        def fake_cmake(*args, **kw):
            if args[1] == "--install":
                dest = Path(kw["env"]["DESTDIR"]) / str(self.root).lstrip("/") / ".local"
                for path in self.files:
                    folder = "share/vulkan/explicit_layer.d" if path.suffix == ".json" else "lib/steam-overlay-wayland"
                    (dest / folder).mkdir(parents=True, exist_ok=True)
                    (dest / folder / path.name).write_bytes((self.stage / path.name).read_bytes())
        with patch.object(b, "run", side_effect=fake_cmake), patch.object(
                b, "sources", return_value=(self.root, self.root, self.root)):
            build = self.root / "work"
            build.mkdir()
            (build / b.RECEIPT).write_text('{"bridge":"local"}')
            b.build(self.overlay, self.files, build)
        self.assertEqual(json.loads((self.files[0].parent / b.RECEIPT).read_text()), {"bridge":"local"})
        b.verify(self.files)
        assert not (self.root / "game data/vulkan/implicit_layer.d").exists()

    def test_pinned_commit_after_branch_moves(self):
        upstream = self.root / "upstream"
        b.run("git", "init", "-q", "--object-format=sha1", upstream)
        commits = []
        for message in ("tested", "newer"):
            b.run("git", "-C", upstream, "-c", "user.name=Test", "-c",
                  "user.email=test@example.invalid", "commit", "--allow-empty", "-qm", message)
            commits.append(b.revision(upstream))
        dest = self.root / "checkout"
        with patch.dict(os.environ, {"GIT_DEFAULT_HASH": "sha256"}):
            self.assertEqual(b.clone(upstream.as_uri(), commits[0], dest), commits[0])
        with self.assertRaisesRegex(ValueError, "expected"):
            b.revision(dest, commits[1])

    def test_local_metadata(self):
        b.verify(self.files, self.stage)
        b.publish(self.files, self.stage)
        self.invoke("--plan")
        self.assertFalse((self.files[0].parent / b.RECEIPT).exists())

    def test_local_sources(self):
        src = self.root / "local"
        for file in ("CMakeLists.txt", "vkroots.h", "vulkan/vulkan.h"):
            (src / file).parent.mkdir(parents=True, exist_ok=True)
            (src / file).touch()
        for name in ("SWELL_BRIDGE_SOURCE", "VKROOTS_INCLUDE_DIR", "VULKAN_HEADERS_INCLUDE_DIR"):
            os.environ[name] = str(src)
        self.assertEqual(b.sources(self.root), (src, src, src))


if __name__ == "__main__":
    unittest.main()
