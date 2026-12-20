"""Offline doctor and privacy regression tests."""
import contextlib
import io
import json
import os
from pathlib import Path
import struct
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch
from types import SimpleNamespace

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from scripts import doctor as d


class Doctor(unittest.TestCase):
    def setUp(self):
        t = tempfile.TemporaryDirectory(prefix="private-machine-")
        self.addCleanup(t.cleanup)
        self.home = Path(t.name)
        self.profile = self.home / ".config/swell/998877665.conf"
        self.profile.parent.mkdir(parents=True)
        self.profile.write_text("args=secret-game-token\nenv.DEMO=private-setting\n")
        self.lib = self.home / ".local/lib/steam-overlay-wayland"
        self.manifests = self.home / ".local/share/vulkan/explicit_layer.d"
        steam = self.home / ".local/share/Steam/steamrt64"
        for folder in (self.lib, self.manifests, steam):
            folder.mkdir(parents=True)
        elf = b"\x7fELF\x02\x01" + bytes(10) + b"\x03\x00\x3e\x00"
        (steam / "gameoverlayrenderer.so").write_bytes(elf)
        for _, key, name in d.LAYERS:
            location = (self.lib if name.startswith("lib") else steam) / name
            location.write_bytes(elf)
            mf = self.manifests / f"VkLayer_GE_{key}_64.json"
            mf.write_text(json.dumps({"layer": {"name": f"VK_LAYER_GE_{key}_64", "library_path": str(location)}}))
        tool = self.home / "vulkaninfo"
        tool.write_text("#!/bin/sh\necho VK_KHR_wayland_surface\necho deviceName = private-device\necho driverName = radv\n")
        tool.chmod(0o755)
        self.env = dict(HOME=str(self.home), PATH=f"{self.home}:/usr/bin:/bin", DISPLAY=":1",
                        XDG_CURRENT_DESKTOP="private-desktop", WAYLAND_DISPLAY="wayland-0")

    def check(self, *args, status=0):
        x = subprocess.run(["./swell", "--doctor", *args], capture_output=True, text=True, env=self.env)
        self.assertEqual(x.returncode, status, x.stdout+x.stderr)
        return x.stdout + x.stderr

    def test_report(self):
        out = self.check("--app", self.profile.stem, "--report", "--verbose")
        self.assertIn("| OK | GE front", out)
        self.assertIn("RADV", out)
        self.assertIn("Unknown. No source", out)
        for secret in [self.profile.stem, "private-", "secret-game-token", str(self.home), "\033"]:
            self.assertNotIn(secret, out)

    def test_verbose_and_receipt(self):
        (self.lib/"swell-sources.json").write_text(json.dumps({"bridge":"a"*40}))
        out = self.check("--verbose")
        self.assertIn(str(self.home), out)
        self.assertIn("private-device", out)
        self.assertIn("a"*12, out)
        self.assertNotIn("\033", out)

    def test_adopted(self):
        (self.lib/"swell-sources.json").write_text(json.dumps({"bridge": "unknown", "origin": "adopted"}))
        self.assertIn("| INFO | Bridge revision | Unknown original revision", self.check("--report"))

    def test_bad_profile(self):
        self.profile.write_text("bad-private-directive=value\n")
        out = self.check("--report", status=1)
        self.assertIn("Profile dry run", out)
        self.assertNotIn("bad-private", out)
        self.assertIn("No matching profile", self.check("--app", "123456789"))

    def test_absent(self):
        for directory in (self.lib, self.manifests):
            for f in directory.iterdir():
                f.unlink()
        out = self.check("--report", status=1)
        self.assertIn("No default files", out)
        self.assertEqual(out.count("| FAIL |"), 1)

    def test_malformed(self):
        next(self.manifests.iterdir()).write_text("{invalid")
        self.assertIn("invalid layer", self.check("--report", status=1))

    def test_missing_and_invalid(self):
        next(self.lib.iterdir()).unlink()
        self.assertIn("Target missing", self.check(status=1))
        self.check("--app", "not-an-id", status=2)

    def test_execution_and_window_clues(self):
        proc = self.home / "proc"
        p = proc / "9876543"
        p.mkdir(parents=True)
        (p/"comm").write_text("private-game")
        (p/"environ").write_bytes(b"SteamAppId=123\0")
        (p/"maps").write_text("a b c d e /private path/libvulkan.so.1\n"
                              "a b c d e /private path/libqxcb.so\n")
        for abi, fmt in [(1, "<II"), (2, "<QQ")]:
            (p/"exe").write_bytes(b"\x7fELF" + bytes([abi, 1]))
            for state in (0, 1):
                (p/"auxv").write_bytes(struct.pack(fmt, 23, state) + struct.pack(fmt, 0, 0))
                self.assertIs(d.secure_execution(p), bool(state))
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            d.processes(d.Report(SimpleNamespace(report=True, verbose=True)), "123", proc)
        report = out.getvalue()
        self.assertIn("WARN | Execution 1 | AT_SECURE=1", report)
        self.assertIn("Qt XCB", report)
        for token in ("9876543", "private", "Layer discovery", "Steam injection"):
            self.assertNotIn(token, report)
        for invalid in [b"", b"broken", struct.pack("<QQQQ", 0, 0, 23, 1)]:
            (p/"auxv").write_bytes(invalid)
            self.assertIsNone(d.secure_execution(p))
        with patch.object(Path, "read_bytes", side_effect=PermissionError):
            self.assertIsNone(d.secure_execution(p))
        (p/"exe").unlink()
        self.assertIsNone(d.secure_execution(p))

    def test_backend_uncertainty(self):
        self.assertIn("Unknown", d.window_hint({b"libwayland-client.so.0", b"libX11.so"}))
        self.assertIn("Both", d.window_hint({b"libqwayland.so", b"libqxcb.so"}))
        self.assertIn("Qt Wayland", d.window_hint({b"libqwayland.so", b"libX11.so"}))
        self.assertIn("Player.log", d.window_hint({b"UnityPlayer.so"}))

    def test_process_group(self):
        proc = self.home / "proc"
        out = io.StringIO()
        for n in [777777, 888888]:
            p = proc / str(n)
            p.mkdir(parents=True)
            (p/"comm").write_text("private-game")
            (p/"environ").write_bytes(b"SteamAppId=123\0")
            (p/"maps").write_text("a b c d e /private/libvulkan.so.1\n")
        with contextlib.redirect_stdout(out):
            r = d.Report(SimpleNamespace(report=True, verbose=True))
            d.processes(r, "123", proc)
            self.assertEqual(r.warned, 1)
            with (p/"maps").open("a") as f:
                for name in ["gameoverlayrenderer.so"] + [a[2] for a in d.LAYERS]:
                    f.write(f"a b c d e /private/{name}\n")
            d.processes(r, "123", proc)
            self.assertEqual(r.warned, 1)
        self.assertIn("layers 3/3", out.getvalue())
        self.assertNotIn("private", out.getvalue())
        self.assertNotIn("888888", out.getvalue())


if __name__ == "__main__":
    unittest.main()
