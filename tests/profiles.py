"""Offline profile discovery, inventory and import regressions."""
import os
from pathlib import Path
import subprocess
import tempfile
import unittest

WRAPPER = Path(__file__).resolve().parents[1] / "swell"


class Profiles(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.home = Path(tmp.name)
        self.folder = self.home / ".config/swell"
        self.folder.mkdir(parents=True)
        self.env = dict(HOME=str(self.home), PATH="/usr/bin:/bin", SteamAppId="123", LC_ALL="C")
        self.named = self.folder / "Test Game - 123.conf"
        self.numeric = self.folder / "123.conf"

    def command(self, *args, wrapper=WRAPPER, **env):
        return subprocess.run([wrapper, *args], cwd=self.home, env={**self.env, **env},
                              capture_output=True, text=True, timeout=5)

    def launch(self, **env):
        return self.command("/usr/bin/printf", "%s", **env)

    def test_lookup(self):
        for name in ("Test - 456 - 日本語 🎮", "$(touch BAD) * [x] `id` $HOME ; & '", "A-B"):
            path = self.folder / f"{name} - 123.conf"
            path.write_text("args=found")
            for opts in ("", "dotglob:nullglob:failglob:nocaseglob:nocasematch"):
                self.assertEqual(self.launch(BASHOPTS=opts, GLOBIGNORE="*", PATH="/missing").stdout, "found")
            self.assertIn(name, self.command("--list-profiles").stdout)
            self.assertFalse((self.home / "BAD").exists())
            path.unlink()
        for name in ("Wrong - 123.CONF", "Wrong - 0123.conf", "Wrong-123.conf"):
            (self.folder / name).write_text("args=wrong")
        result = self.launch(BASHOPTS="failglob:nocaseglob")
        self.assertEqual((result.returncode, result.stdout), (0, ""))

    def test_child_glob_settings(self):
        self.named.touch()
        for opts in ("failglob:nocaseglob", "dotglob:nullglob", ""):
            args = ("/usr/bin/printenv", "BASHOPTS", "GLOBIGNORE")
            env = dict(BASHOPTS=opts, GLOBIGNORE="*")
            baseline = self.command("--no-profile", *args, **env)
            self.assertEqual(baseline.returncode, 0)
            self.assertEqual(self.command(*args, **env).stdout, baseline.stdout)

    def test_active_glob_settings(self):
        # Bash can ignore GLOBIGNORE on environment import. Activate it
        # inside the new shell too, as a startup file would.
        startup = self.home / "startup"
        startup.write_text("set -f\nshopt -s failglob nocaseglob nullglob\nGLOBIGNORE='*'\n")
        self.named.write_text("args=active")
        self.assertEqual(self.launch(BASH_ENV=str(startup)).stdout, "active")
        self.numeric.touch()
        self.assertEqual(self.launch(BASH_ENV=str(startup)).returncode, 1)

    def test_large_id(self):
        ident = "9" * 60
        (self.folder / f"Test - 123 - {ident}.conf").write_text("args=large")
        self.assertEqual(self.launch(SteamAppId="", SteamGameId=ident).stdout, "large")
        self.assertEqual(self.launch(SteamAppId="001", SteamGameId=ident).stdout, "")
        self.assertIn(ident, self.command("--list-profiles").stdout)

    def test_duplicates(self):
        self.named.write_text("args=named")
        for name in ("123.conf", "Other - 123.conf", ".Hidden - 123.conf", " - 123.conf"):
            other = self.folder / name
            other.symlink_to("missing")
            result = self.launch(BASHOPTS="failglob:nullglob", GLOBIGNORE="*")
            self.assertIn("Duplicate", result.stderr)
            probe = self.command("--dry-run", "/bin/true", SWELL_DOCTOR_PROBE="1")
            self.assertEqual(probe.returncode, 87)
            self.assertEqual(result.returncode, 1)
            self.assertEqual(self.command("--no-profile", "/bin/true").returncode, 0)
            self.assertEqual(self.launch(SteamAppId="456").returncode, 0)
            listing = self.command("--list-profiles")
            self.assertEqual(listing.returncode, 1)
            self.assertEqual(listing.stdout.count("Duplicate"), 2)
            other.unlink()

    def test_unsafe(self):
        for name in ("", ".hidden", " bad", "bad ", "x\n", "a\033[31m", "a\u202e", "\u00a0x", "a\udcff"):
            with self.subTest(name=name):
                path = self.folder / f"{name} - 123.conf"
                path.write_text("args=unsafe")
                result = self.launch()
                self.assertEqual(result.returncode, 1)
                self.assertIn("Unsafe", result.stderr)
                self.assertEqual(self.command("--no-profile", "/bin/true").returncode, 0)
                listing = self.command("--list-profiles")
                self.assertIn("Unsafe", listing.stdout)
                self.assertNotIn("\033", result.stderr + listing.stdout)
                path.unlink()

    def test_invalid_utf8(self):
        for raw in ("f4908080", "f888808080", "eda080", "c080", "e08080", "f0808080", "e282"):
            path = self.folder / f"Game{os.fsdecode(bytes.fromhex(raw))} - 123.conf"
            path.write_text("args=unsafe")
            with self.subTest(raw=raw):
                listing = self.command("--list-profiles")
                self.assertEqual((self.launch(PATH="/missing").returncode, listing.returncode),
                                 (1, 1), listing.stdout)
                self.assertIn("Unsafe", listing.stdout)
                self.assertEqual(self.command("--no-profile", "/bin/true").returncode, 0)
                self.numeric.touch()
                self.assertIn("Duplicate", self.launch().stderr)
                self.numeric.unlink()
            path.unlink()

    def test_access(self):
        self.named.symlink_to("target")
        self.assertEqual(self.launch().returncode, 1)
        (self.folder / "target").write_text("args=linked")
        self.assertEqual(self.launch().stdout, "linked")
        self.folder.chmod(0o400)
        try:
            if not os.access(self.folder, os.X_OK):
                listing = self.command("--list-profiles")
                self.assertEqual(listing.returncode, 1)
                self.assertIn("permissions", listing.stderr)
                self.assertNotIn("Traceback", listing.stderr)
        finally:
            self.folder.chmod(0o700)
        self.folder.chmod(0o100)
        try:
            if not os.access(self.folder, os.R_OK):
                self.assertEqual(self.launch().returncode, 1)
                self.assertEqual(self.command("--no-profile", "/bin/true").returncode, 0)
        finally:
            self.folder.chmod(0o700)

    def test_process(self):
        self.named.touch()
        with subprocess.Popen(["sleep", "30"], env=self.env) as child:
            try:
                pid = str(child.pid)
                self.assertIn(pid + "\tTest Game - 123.conf\t", self.command("--identify").stdout)
                self.assertEqual(self.command("--create-profile", pid).returncode, 1)
                self.assertFalse(self.numeric.exists())
            finally:
                child.terminate()

    def test_import(self):
        self.named.write_text("args=keep")
        (self.folder / "321.conf").touch()
        (self.folder / "Broken - 654.conf").symlink_to("missing")
        src = self.home / "source"
        src.mkdir()
        for name in ("123.conf", "Game - 456.conf", "789.conf", "Other - 789.conf", "001.conf",
                     "Name - 321.conf", "654.conf", "Invalid - 001.conf", "Game - 456.CONF"):
            (src / name).write_text("args=imported")
        (src / "Link - 555.conf").symlink_to("123.conf")
        subprocess.run(["bash", "install.sh", "--import", src], env=self.env, check=True)
        self.assertEqual(set(os.listdir(self.folder)),
                         {self.named.name, "Game - 456.conf", "001.conf", "321.conf", "Broken - 654.conf"})
        self.assertEqual((self.folder / "Game - 456.conf").stat().st_mode & 0o777, 0o600)
        self.assertEqual(self.named.read_text(), "args=keep")
        self.assertEqual(self.launch(SteamAppId="456").stdout, "imported")

    def test_import_retry(self):
        src = self.home / "source"
        src.mkdir()
        profile = src / self.named.name
        profile.write_text("args=recovered")
        profile.chmod(0)
        env = self.env.copy()
        if os.access(profile, os.R_OK):
            # Privileged test runners can read mode 000. Simulate a short copy.
            cat = self.home / "cat"
            cat.write_text("#!/bin/bash\nprintf partial\nexit 1\n")
            cat.chmod(0o700)
            env["PATH"] = f"{self.home}:{env['PATH']}"
        install = ["bash", "install.sh", "--import", src]
        self.assertNotEqual(subprocess.run(install, env=env).returncode, 0)
        self.assertEqual(os.listdir(self.folder), [])
        profile.chmod(0o600)
        subprocess.run(install, env=self.env, check=True)
        self.assertEqual(self.named.read_bytes(), profile.read_bytes())
        self.assertEqual(os.listdir(self.folder), [self.named.name])

    def test_import_late_collision(self):
        src = self.home / "source"
        src.mkdir()
        (src / self.numeric.name).write_text("args=new")
        # Create a competing entry after the installer scans the directory.
        cat = self.home / "cat"
        env = dict(self.env, PATH=f"{self.home}:{self.env['PATH']}", DEST=str(self.numeric))
        for action in ('printf keep > "$DEST"', 'ln -s "$HOME" "$DEST"'):
            cat.write_text(f"#!/bin/bash -e\n{action}\nexec /bin/cat \"$@\"\n")
            cat.chmod(0o700)
            result = subprocess.run(["bash", "install.sh", "--import", src], env=env)
            self.assertNotEqual(result.returncode, 0)
            self.assertEqual(os.listdir(self.folder), [self.numeric.name])
            if action.startswith("ln"):
                self.assertEqual(self.numeric.readlink(), self.home)
                self.assertFalse(list(self.home.glob(".import.*")))
            else:
                self.assertEqual(self.numeric.read_text(), "keep")
            self.numeric.unlink()

    def test_helper_lookalike(self):
        helper = self.home / ".local/lib/swell/profiles.py"
        contents = "# My SWeLL profiles utility\n"
        subprocess.run(["bash", "install.sh"], env=self.env, check=True)
        helper.write_text(contents)
        with self.subTest(action="install"):
            self.assertNotEqual(subprocess.run(["bash", "install.sh"], env=self.env).returncode, 0)
            self.assertEqual(helper.read_text(), contents)
        helper.write_text(contents)
        subprocess.run(["bash", "uninstall.sh"], env=self.env, check=True)
        self.assertTrue(helper.is_file())
        self.assertEqual(helper.read_text(), contents)

    def test_helper_protection(self):
        helper = self.home / ".local/lib/swell/profiles.py"
        helper.parent.mkdir(parents=True)
        helper.write_text("unrelated")
        self.assertNotEqual(subprocess.run(["bash", "install.sh"], env=self.env).returncode, 0)
        self.assertEqual(helper.read_text(), "unrelated")
        helper.unlink()
        subprocess.run(["bash", "install.sh"], env=self.env, check=True)
        helper.unlink()
        helper.symlink_to(WRAPPER.parent / "scripts/profiles.py")
        self.assertNotEqual(subprocess.run(["bash", "install.sh"], env=self.env).returncode, 0)
        wrapper = self.home / ".local/bin/swell"
        self.assertNotEqual(self.command("--list-profiles", wrapper=wrapper).returncode, 0)
        self.assertNotEqual(self.command("--doctor", "--help", wrapper=wrapper, PYTHONPATH=str(self.home)).returncode, 0)
        subprocess.run(["bash", "uninstall.sh"], env=self.env, check=True)
        self.assertTrue(helper.is_symlink())

    def test_listing(self):
        self.assertIn("No profiles", self.command("--list-profiles").stdout)
        self.named.write_text("exec=./unresolved")
        (self.folder / "456.conf").touch()
        (self.home / "profiles.py").write_text("raise RuntimeError('untrusted')")
        subprocess.run(["bash", "install.sh"], env=self.env, check=True)
        for wrapper in (WRAPPER, self.home / ".local/bin/swell"):
            result = self.command("--list-profiles", wrapper=wrapper, PYTHONPATH=str(self.home))
            self.assertEqual(result.returncode, 0, result.stderr)
            for value in ("123", "Test Game", "WARN", "Start In", "456", "OK"):
                self.assertIn(value, result.stdout)
            self.assertNotEqual(self.command("--list-profiles", "--report", wrapper=wrapper).returncode, 0)
            self.assertEqual(self.command("--doctor", "--help", wrapper=wrapper, PYTHONPATH=str(self.home)).returncode, 0)


if __name__ == "__main__":
    unittest.main()
