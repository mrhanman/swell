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
        with patch.object(b, "manager", return_value="pacman"), patch.object(b.shutil, "which", return_value="tool"), \
                patch.object(subprocess, "run", side_effect=query), patch.object(b, "run") as run, \
                patch.object(b, "build") as build:
            self.invoke("--plan")
            run.assert_not_called()
            build.assert_not_called()
            self.invoke("--install-deps")
            run.assert_any_call("sudo", "pacman", "-S", "--needed", "ninja")
            build.assert_called_once()

    def test_transaction_abort(self):
        with patch.object(b, "manager", return_value="apt-get"), patch.object(b.shutil, "which", return_value="ok"), \
                patch.object(b, "installed", return_value=False), patch.object(b, "build") as build, \
                patch.object(b, "run", side_effect=subprocess.CalledProcessError(1, "sudo")) as run:
            self.invoke("--plan", "--install-deps")
            run.assert_not_called()
            with self.assertRaises(subprocess.CalledProcessError):
                self.invoke("--install-deps")
            build.assert_not_called()
            self.assertFalse(any(p.exists() for p in self.files))

    def test_existing_bridge_summary(self):
        b.publish(self.files, self.stage)
        out = subprocess.check_output(["bash", "install.sh", "--plan", "--verbose"], text=True)
        self.assertIn("Skipping package installation", out)
        self.assertFalse((self.root / ".local/bin/swell").exists())
        if os.geteuid() != 0:
            out = subprocess.check_output(["bash", "install.sh", "--install-deps"], text=True)
            self.assertIn("Installation complete", out)
            self.assertIn("swell", out)
            self.assertIn("%command%", out)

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
        self.assertEqual(json.loads((self.files[0].parent / b.RECEIPT).read_text())["bridge"], "local")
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


    def test_adopt_and_protect(self):
        b.publish(self.files, self.stage)
        receipt = self.files[0].parent / b.RECEIPT
        original = [(f.stat().st_ino, f.stat().st_mtime_ns, f.read_bytes()) for f in self.files]
        for action in ("--update-bridge", "--remove-bridge", "--rollback-bridge"):
            with self.assertRaisesRegex(ValueError, "Unmanaged"):
                self.invoke(action)
        self.invoke("--adopt-bridge", "--dry-run")
        self.assertFalse(receipt.exists())
        self.invoke("--adopt-bridge")
        self.invoke("--bridge-info")
        self.invoke("--check-updates")
        self.invoke("--update-bridge", "--dry-run")
        self.assertEqual(b.inspect_bridge(self.files)["bridge"], "unknown")
        with self.assertRaisesRegex(ValueError, "protected"):
            self.invoke("--remove-bridge", "--yes")
        self.assertEqual(original, [(f.stat().st_ino, f.stat().st_mtime_ns, f.read_bytes()) for f in self.files])

    def test_legacy_receipt(self):
        b.publish(self.files, self.stage)
        record = self.files[0].parent / b.RECEIPT
        record.write_text('{"bridge":"local"}')
        self.invoke("--adopt-bridge")
        self.assertEqual(b.inspect_bridge(self.files)["bridge"], "local")

    def fake_build(self, overlay, files, root, selected):
        stage = root / "stage"
        b.shutil.copytree(self.stage, stage)
        (stage / files[0].name).write_bytes(self.elf + selected.encode())
        (root / b.RECEIPT).write_text(json.dumps({"bridge": selected, "headers": b.HEADER_COMMIT, **b.SUBMODULES}))
        return stage

    def update(self, *args):
        with patch.object(b, "stage_build", self.fake_build), patch.object(b, "check_tools"):
            self.invoke("--update-bridge", *args)

    def test_full_cycle(self):
        b.publish(self.files, self.stage)
        self.invoke("--adopt-bridge")
        original = b.inspect_bridge(self.files)
        self.update()
        new = b.inspect_bridge(self.files)
        self.assertEqual(new["bridge"], b.BRIDGE_COMMIT)
        with patch.object(b, "check_tools", side_effect=AssertionError):
            self.invoke("--update-bridge")
        self.invoke("--rollback-bridge", "--dry-run")
        self.assertEqual(new, b.inspect_bridge(self.files))
        self.invoke("--rollback-bridge")
        self.assertEqual(original, b.inspect_bridge(self.files))
        self.invoke("--rollback-bridge")
        self.assertEqual(new, b.inspect_bridge(self.files))
        with self.assertRaisesRegex(ValueError, "confirm"):
            self.invoke("--remove-bridge")
        self.invoke("--remove-bridge", "--dry-run")
        self.assertEqual(new, b.inspect_bridge(self.files))
        self.invoke("--remove-bridge", "--yes")
        self.assertEqual(b.inspect_bridge(self.files), {})
        self.assertEqual(self.overlay.read_bytes(), self.elf)
        self.invoke("--rollback-bridge")
        self.assertEqual(new, b.inspect_bridge(self.files))
        self.invoke("--rollback-bridge")
        self.assertEqual(original, b.inspect_bridge(self.files))

    def test_fault_during_update(self):
        b.publish(self.files, self.stage)
        self.invoke("--adopt-bridge")
        old = b.inspect_bridge(self.files)
        original = b.replace_file
        def fail_once(source, target):
            if target == self.files[2] and source.parent.name == "stage":
                raise OSError("fixture error")
            original(source, target)
        with patch.object(b, "replace_file", fail_once), self.assertRaisesRegex(OSError, "fixture error"):
            self.update()
        self.assertEqual(old, b.inspect_bridge(self.files))
        self.assertFalse(b.previous(self.files).exists())

    def test_reject_changed_files(self):
        b.publish(self.files, self.stage)
        self.invoke("--adopt-bridge")
        self.update()
        (b.previous(self.files) / self.files[0].name).write_bytes(self.elf + b"changed")
        with self.assertRaisesRegex(ValueError, "changed"):
            self.invoke("--rollback-bridge")
        path = self.files[1]
        path.write_bytes(self.elf + b"changed")
        with self.assertRaisesRegex(ValueError, "changed"):
            self.invoke("--remove-bridge", "--yes")
        path.unlink()
        path.symlink_to(self.overlay)
        with self.assertRaisesRegex(ValueError, "regular"):
            self.invoke("--remove-bridge", "--yes")
        self.assertTrue(path.is_symlink())

    def test_bad_candidate_keeps_prior_backup(self):
        b.publish(self.files, self.stage)
        self.invoke("--adopt-bridge")
        self.update()
        prior = b.inspect_bridge(self.files, b.previous(self.files))
        active = b.inspect_bridge(self.files)
        (self.stage / self.files[2].name).write_text("broken")
        with patch.object(b, "upstream", return_value="b"*40), self.assertRaises(ValueError):
            self.update("--upstream")
        self.assertEqual(active, b.inspect_bridge(self.files))
        self.assertEqual(prior, b.inspect_bridge(self.files, b.previous(self.files)))

    def test_upstream_opt_in(self):
        b.publish(self.files, self.stage)
        self.invoke("--adopt-bridge")
        with patch.object(subprocess, "check_output", return_value="a"*40 + "\trefs/heads/main\n") as query:
            self.invoke("--check-updates")
            query.assert_not_called()
            self.update("--upstream")
            query.assert_called_once()
            self.assertEqual(b.inspect_bridge(self.files)["bridge"], "a"*40)
            with patch.dict(os.environ, {"SWELL_BRIDGE_REF": "main"}), self.assertRaises(ValueError):
                self.update()
            self.update()
            self.assertEqual(b.inspect_bridge(self.files)["bridge"], b.BRIDGE_COMMIT)


if __name__ == "__main__":
    unittest.main()
