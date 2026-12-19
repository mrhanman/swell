"""Offline distro selection and transaction tests. No package changes."""
import contextlib
import io
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from scripts import bridge as b


class Packages(unittest.TestCase):
    def test_commands(self):
        for distro, command, missing in (
            ("arch", "pacman -S --needed", "ninja"),
            ("cachyos", "pacman -S --needed", "wayland"),
            ("ubuntu", "apt-get --no-remove install", "libwayland-bin"),
            ("debian", "apt-get --no-remove install", "libvulkan-dev"),
            ("fedora", "dnf install", "vulkan-loader-devel"),
            ("opensuse-tumbleweed", "zypper install", "vulkan-devel"),
            ("opensuse-leap", "zypper install", "gcc-c++"),
        ):
            with self.subTest(distro=distro), patch.object(b.platform, "freedesktop_os_release",
                    return_value={"ID": distro}), patch.object(Path, "exists", return_value=False), \
                    patch.object(b.shutil, "which", return_value="found"), patch.object(b, "installed",
                    side_effect=lambda tool, p: p != missing), patch.object(b, "run") as run:
                self.assertEqual(b.dependencies(False), [missing])
                run.assert_not_called()
                self.assertEqual(b.dependencies(True), [missing])
                run.assert_called_once_with("sudo", *command.split(), missing)

    def test_unknown_and_immutable(self):
        for distro, immutable in (("other", False), ("fedora", True), ("opensuse-leap", True)):
            with patch.object(b.platform, "freedesktop_os_release", return_value={"ID": distro}), \
                    patch.object(Path, "exists", return_value=immutable), patch.object(b, "run") as run:
                with self.assertRaisesRegex(ValueError, "--with-bridge"):
                    b.dependencies(True)
                run.assert_not_called()

    def test_native_architecture_and_status(self):
        for tool, value, expected in (("apt-get", "installed amd64", True), ("apt-get", "installed all", True),
                ("apt-get", "installed i386", False), ("apt-get", "config-files amd64", False),
                ("dnf", "i686\nx86_64\n", True), ("dnf", "i686\n", False), ("zypper", "noarch\n", True)):
            with patch.object(subprocess, "run", return_value=subprocess.CompletedProcess([], 0, value)):
                self.assertEqual(b.installed(tool, "example"), expected)

    def test_query_error(self):
        with patch.object(subprocess, "run", return_value=subprocess.CompletedProcess([], 2)):
            with self.assertRaises(subprocess.CalledProcessError):
                b.installed("apt-get", "git")

    def test_no_missing(self):
        with patch.object(b, "manager", return_value="dnf"), patch.object(b.shutil, "which", return_value="ok"), \
                patch.object(b, "installed", return_value=True), patch.object(b, "run") as run:
            self.assertEqual(b.dependencies(True), [])
            run.assert_not_called()

    @unittest.skipUnless(b.shutil.which("dpkg-query"), "dpkg-query unavailable")
    def test_real_dpkg_query(self):
        with tempfile.TemporaryDirectory() as root, patch.dict(os.environ, {"DPKG_ADMINDIR": root}):
            (Path(root) / "status").write_text(
                "Package: swell-fixture\nStatus: install ok installed\nArchitecture: amd64\n"
                "Version: 1\nMaintainer: Test <test@example.invalid>\nDescription: fixture\n\n")
            self.assertTrue(b.installed("apt-get", "swell-fixture"))
            self.assertFalse(b.installed("apt-get", "swell-absent"))

    def test_build_failure_details(self):
        def fail(*cmd, **kw):
            kw["stdout"].write(b"compiler failure")
            raise subprocess.CalledProcessError(1, cmd)
        with patch.object(subprocess, "run", fail), contextlib.redirect_stderr(io.StringIO()) as output:
            with self.assertRaises(subprocess.CalledProcessError):
                b.run("cmake", "--build", "fixture")
        self.assertIn("compiler failure", output.getvalue())
        self.assertIn("--verbose", output.getvalue())

    def test_verbose_and_prompt_passthrough(self):
        with patch.object(subprocess, "run") as run:
            with patch.object(b, "VERBOSE", True):
                b.run("cmake", "--version")
            run.assert_called_once_with(("cmake", "--version"), check=True)
            b.run("sudo", "dnf", "install", "fixture")
            run.assert_called_with(("sudo", "dnf", "install", "fixture"), check=True)


if __name__ == "__main__":
    unittest.main()
