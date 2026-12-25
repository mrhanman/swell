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

    def wrapper(self, *args, **env):
        return subprocess.run(["./swell", *args], env={**self.env, "SteamAppId": self.profile.stem, **env},
                              capture_output=True, text=True, timeout=3)

    def test_eight_profiles(self):
        for n in range(7):
            self.profile.with_name(f"11111111{n}.conf").touch()
        self.profile.write_text("exec=/missing/private-directory\n")
        out = self.check(status=1)
        self.assertIn("FAIL  " + self.profile.name, out)
        self.assertIn("7 passed", out)
        self.profile.with_name("private-\033.conf").touch()
        for opts in [(), ("--verbose",)]:
            out = self.check("--report", *opts, status=1)
            self.assertIn("| FAIL | Profile 8 |", out)
            for secret in (self.profile.stem, "11111111", "private-", "998877665.conf", "\033", str(self.home)):
                self.assertNotIn(secret, out)

    def test_named_privacy(self):
        named = self.profile.with_name("private-title - " + self.profile.name)
        self.profile.rename(named)
        out = self.check()
        self.assertIn("1 passed", out)
        self.assertNotIn("private-title", out)
        self.profile.touch()
        for opts in [(), ("--verbose",)]:
            out = self.check("--report", *opts, status=1)
            self.assertEqual(out.count("Duplicate"), 2)
            for secret in ("private-title", self.profile.stem, str(self.home), ".conf", "\033"):
                self.assertNotIn(secret, out)

    def test_unsafe_privacy(self):
        self.profile.rename(self.profile.with_name("private-title\033 - " + self.profile.name))
        for opts in [(), ("--verbose",)]:
            out = self.check("--app", self.profile.stem, "--report", *opts, status=1)
            self.assertIn("Unsafe profile name", out)
            for secret in ("private-title", self.profile.stem, str(self.home), ".conf", "\033"):
                self.assertNotIn(secret, out)

    def test_protocol(self):
        for code, setting in enumerate(["", "bad=x", "unset=1", "cwd=/missing",
                                        "exec=/missing", "exec=./missing", "env.LD_PRELOAD=/missing"], 80):
            with self.subTest(code=code):
                self.profile.write_text(setting)
                if code == 80:
                    self.profile.unlink()
                    self.profile.mkdir()
                try:
                    args = ("--dry-run", "/bin/true")
                    result = self.wrapper(*args, SWELL_DOCTOR_PROBE="1")
                    self.assertEqual(result.returncode, code)
                    self.assertEqual(result.stderr.splitlines()[-1], f"SWELL_PROFILE:{code}")
                    self.assertEqual(self.wrapper(*args).returncode, 1)
                    self.assertEqual(self.wrapper("/bin/true", SWELL_DOCTOR_PROBE="1").returncode, 1)
                    self.check(status=0 if code == 85 else 1)
                finally:
                    if code == 80:
                        self.profile.rmdir()

    def test_unexpected_probe(self):
        for code, err in [(85, ""), (85, "SWELL_PROFILE:84"), (1, "SWELL_PROFILE:85"),
                          (-9, ""), (99, "SWELL_PROFILE:99")]:
            with patch.dict(os.environ, self.env, clear=True), \
                    patch.object(d.subprocess, "run", return_value=SimpleNamespace(returncode=code, stderr=err)), \
                    contextlib.redirect_stdout(io.StringIO()) as out:
                report = d.Report(SimpleNamespace(report=True, verbose=True))
                d.profiles(report, self.home, None, "./swell")
                self.assertEqual(report.failed, 1)
                self.assertIn("Could not complete", out.getvalue())

    def check_config_launch(self, config, blocked, expected="launched"):
        child = ("/bin/sh", "-c", 'echo "${DEMO-launched}"')
        for options in [(), ("--no-profile",)]:
            result = self.wrapper(*options, *child, XDG_CONFIG_HOME=str(config))
            refused = blocked and not options
            output = "launched" if options else expected
            self.assertEqual(result.stdout, "" if refused else output + "\n")
            self.assertEqual(result.returncode, 1 if refused else 0)

    def test_config_search(self):
        config = self.profile.parent.parent
        for folder in (config, self.home):
            with self.subTest(folder=folder):
                mode = folder.stat().st_mode
                folder.chmod(0o600)
                try:
                    self.check_config_launch(config, blocked=not os.access(folder, os.X_OK),
                                             expected="private-setting")
                finally:
                    folder.chmod(mode)

    def test_config_components(self):
        self.check_config_launch(self.home / "missing/nested", blocked=False)
        self.check_config_launch(str(self.profile) + "/nested/", blocked=True)

    def test_dangling_config(self):
        folder = self.profile.parent
        folder.rename(self.home / "saved")
        folder.symlink_to("private-missing")
        self.check_config_launch(folder.parent, blocked=True)
        out = self.check("--report", "--verbose", status=1)
        self.assertIn("| FAIL | Profile directory | Check config directory permissions.", out)
        for secret in ("No matching profile", "private-missing", str(self.home), "\033"):
            self.assertNotIn(secret, out)

    def test_access(self):
        self.profile.unlink()
        self.assertEqual(self.wrapper("/bin/true").returncode, 0)
        self.profile.symlink_to("missing")
        for kind in ("broken", "fifo", "unreadable"):
            if kind == "fifo":
                os.mkfifo(self.profile)
            elif kind == "unreadable":
                self.profile.touch(mode=0)
                if os.access(self.profile, os.R_OK):
                    self.skipTest("can read mode 000")
            self.assertEqual(self.wrapper("/bin/true").returncode, 1)
            self.assertEqual(self.wrapper("--no-profile", "/bin/true").returncode, 0)
            self.profile.unlink()

    def test_ids(self):
        large = "9" * 30
        self.profile.with_name(large + ".conf").write_text("args=large")
        for app in ("0", "001", "1x", "١"):
            self.profile.with_name(app + ".conf").write_text("args=wrong")
            self.assertEqual(self.wrapper("printf", "%s", SteamAppId=app, SteamGameId=large).stdout, "")
            self.check("--app", app, status=2)
        self.assertIn("001.conf", self.check())
        self.assertEqual(self.wrapper("printf", "%s", SteamAppId="", SteamGameId=large).stdout, "large")
        self.assertIn("1 passed", self.check("--app", large))

    def test_process_ids(self):
        large = "9" * 30
        for app in ("0", "001", ""):
            with subprocess.Popen(["sleep", "30"], env={**self.env, "SteamAppId": app,
                                                        "SteamGameId": large}) as child:
                try:
                    pid = str(child.pid)
                    listing = self.wrapper("--identify").stdout
                    created = self.wrapper("--create-profile", pid)
                    matched = self.wrapper("--diagnose-app", large)
                    if app:
                        self.assertNotIn(pid + "\t", listing)
                        self.assertEqual(created.returncode, 1)
                        self.assertNotIn(f"PID {pid} ", matched.stdout)
                        self.assertIn("leading zeros", self.wrapper("--diagnose-app", app).stderr)
                    else:
                        self.assertIn(f"{pid}\t{large}.conf", listing)
                        self.assertEqual(created.returncode, 0)
                        self.assertIn(f"PID {pid} ", matched.stdout)
                finally:
                    child.terminate()

    def test_start_in(self):
        self.profile.write_text("exec=./private-demo")
        self.assertIn("Start In", self.check())
        self.profile.write_text("cwd=~\nexec=./private-demo")
        self.check(status=1)
        demo = self.home / "private-demo"
        demo.touch()
        self.check(status=1)
        demo.chmod(0o700)
        self.assertIn("1 passed", self.check())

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
        self.assertIn("| FAIL | Profile 1 |", out)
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
