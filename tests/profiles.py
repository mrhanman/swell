"""Offline profile discovery, inventory and import regressions."""
import errno
import os
import sys
from unittest.mock import patch
from pathlib import Path
import subprocess
import tempfile
import unittest

WRAPPER = Path(__file__).resolve().parents[1] / "swell"
sys.path.insert(0, str(WRAPPER.parent))
from scripts import profiles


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

    def game_pid(self, **env):
        child = subprocess.Popen(["sleep", "60"], cwd=self.home, env={**self.env, **env})
        self.addCleanup(child.wait)
        self.addCleanup(child.terminate)
        return str(child.pid)

    def test_creation_preview(self):
        pid = self.game_pid()
        before = list(self.home.rglob("*"))
        result = self.command("--dry-run", "--create-profile", pid,
                              XDG_CONFIG_HOME=str(self.home / "missing/tree"))
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(list(self.home.rglob("*")), before)
        self.assertIn("Would create", result.stdout)
        for config in (self.home / "missing/tree", self.home / ".config"):
            out = self.ok("--dry-run", "--create-profile", pid, "--name", "A $(touch BAD)",
                          XDG_CONFIG_HOME=str(config))
            self.assertIn("Would create", out)
            self.assertEqual(list(self.home.rglob("*")), before)
        self.numeric.write_text("original")
        before = list(self.home.rglob("*"))
        self.reject("--dry-run", "--create-profile", pid)
        self.ok("--dry-run", "--rename-profile", "123", "A $(touch BAD)")
        self.assertEqual(list(self.home.rglob("*")), before)
        self.assertEqual(self.numeric.read_text(), "original")

    def ok(self, *args, **env):
        result = self.command(*args, **env)
        self.assertEqual(result.returncode, 0, result.stderr)
        return result.stdout

    def reject(self, *args, **env):
        result = self.command(*args, **env)
        self.assertEqual(result.returncode, 1, (args, result))
        self.assertNotIn("Traceback", result.stderr)
        return result.stderr

    def test_management_arguments(self):
        pid = self.game_pid()
        create = ("--create-profile", pid)
        rename = ("--rename-profile", "123")
        for args in [create[:1], rename[:1], rename, (*create, "A"), (*create, "--numeric"),
                     (*create, "--name"), (*create, "--name", "--dry-run"),
                     (*create, "--name", "--"), (*create, "--name", "A", "--name", "B"),
                     (*rename, "--"), (*rename, "--unknown"), (*rename, "--numeric", "A"),
                     (*rename, "A", "--dry-run"), (*create, "--dry-run")]:
            self.reject(*args)
        for flags in [("--debug",), ("--sdl",), ("--no-profile",), ("--dry-run", "--dry-run")]:
            self.reject(*flags, *create)
            self.reject(*flags, *rename, "A")
        self.assertEqual(os.listdir(self.folder), [])
        self.numeric.touch()
        for ident in ("", "0", "001", "１２３", "-123", "1.2", "123\n"):
            self.assertIn("ASCII", self.reject("--rename-profile", ident, "A"))
        for name in ("", ".bad", " bad", "bad ", "bad\n", "x\033", "x\u202e", "a/b",
                     "x\udcff", "\u00a0x", "-Game"):
            self.reject(*rename, name)
            self.numeric.unlink()
            self.reject(*create, "--name", name)
            self.numeric.touch()

    def test_management_bashopts(self):
        self.check_management_nocasematch(BASHOPTS="nocasematch")

    def test_management_bash_env(self):
        hook = self.home / "startup"
        hook.write_text("shopt -s nocasematch\nexport BASHOPTS\n")
        self.check_management_nocasematch(BASH_ENV=str(hook))

    def check_management_nocasematch(self, **env):
        pid = self.game_pid(SteamAppId="456")
        create = ("--create-profile", pid, "--name", "Example")
        rename = ("--rename-profile", "123", "Test Game")
        self.numeric.write_text("# original")

        def snapshot():
            return {p.name: p.read_bytes() for p in self.folder.iterdir()}

        before = snapshot()
        for args in [("--CREATE-PROFILE", "123", "Unexpected"),
                     ("--Rename-Profile", "123", "Unexpected"),
                     ("--Create-Profile", pid), ("--create-profile", pid, "--Name", "A"),
                     ("--rename-profile", "123", "A", "B"),
                     ("--DRY-RUN", *create), ("--Dry-Run", *rename),
                     ("--dry-run", "--RENAME-PROFILE", "123", "A")]:
            result = self.command(*args, **env)
            self.assertEqual(snapshot(), before, (args, result.returncode))
            self.assertNotEqual(result.returncode, 0, args)
        for args in (create, rename):
            self.ok("--dry-run", *args, **env)
            self.assertEqual(snapshot(), before)
        self.ok(*create, **env)
        (self.folder / "Example - 456.conf").unlink()
        self.ok(*rename, **env)
        self.reject("--rename-profile", "123", "--Numeric", **env)
        self.assertEqual(self.named.read_text(), "# original")
        self.ok("--rename-profile", "123", "--numeric", **env)
        self.assertEqual(snapshot(), before)
        self.ok("/bin/bash", "-c", "shopt -q nocasematch", **env)

    def test_python_free(self):
        pid = self.game_pid()
        tools = self.home / "bin"
        tools.mkdir()
        for name in "readlink xargs grep getconf mkdir mktemp ln rm chmod env nice".split():
            (tools / name).symlink_to("/usr/bin/" + name)
        env = dict(PATH=str(tools))
        self.assertIn(pid + "\t123.conf", self.ok("--identify", **env))
        self.ok("--create-profile", pid, **env)
        template = self.numeric.read_bytes()
        self.assertIn(b"# Steam profile 123", template)
        self.assertEqual(self.numeric.stat().st_mode & 0o777, 0o600)
        self.numeric.unlink()
        name = "日本語 🎮 - $(touch BAD) * [x] `id` $HOME ; & '"
        self.ok("--create-profile", pid, "--name", name, **env)
        path = self.folder / f"{name} - 123.conf"
        self.assertEqual(path.read_bytes(), template)
        self.assertEqual(path.stat().st_mode & 0o777, 0o600)
        self.ok("/bin/true", **env)
        self.assertFalse((self.home / "BAD").exists())
        self.reject("--rename-profile", "123", "--numeric", **env)

    def test_filename_limits(self):
        pid = self.game_pid()
        limit = os.pathconf(self.folder, "PC_NAME_MAX") - len(" - 123.conf")
        for unit in ("a", "遊"):
            count, extra = divmod(limit, len(unit.encode()))
            name = unit * count + "x" * extra
            create = ("--create-profile", pid, "--name")
            for flags in [(), ("--dry-run",)]:
                self.assertIn("long", self.reject(*flags, *create, name + "x"))
            self.ok(*create, name)
            self.assertTrue((self.folder / f"{name} - 123.conf").exists())
            self.ok("--rename-profile", "123", "--numeric")
            self.assertIn("long", self.reject("--rename-profile", "123", name + "x"))
            self.ok("--rename-profile", "123", name)
            (self.folder / f"{name} - 123.conf").unlink()

    def test_publication(self):
        pid = self.game_pid()
        env = dict(PATH=f"{self.home}:/usr/bin", DEST=str(self.numeric))
        link = self.home / "ln"
        for action in ('printf keep > "$DEST"', '/bin/ln -s "$HOME" "$DEST"',
                       '/bin/ln -s missing "$DEST"', 'mkdir "$DEST"', 'mkfifo "$DEST"', 'exit 1'):
            with self.subTest(action=action):
                link.write_text(f'#!/bin/bash -e\n{action}\nexec /bin/ln "$@"\n')
                link.chmod(0o700)
                self.reject("--create-profile", pid, **env)
                if action == "exit 1":
                    self.assertEqual(os.listdir(self.folder), [])
                    continue
                self.assertEqual(os.listdir(self.folder), ["123.conf"])
                if action.startswith("mkdir"):
                    self.numeric.rmdir()
                    continue
                if action.startswith("printf"):
                    self.assertEqual(self.numeric.read_text(), "keep")
                elif action.startswith("/bin"):
                    self.assertEqual(str(self.numeric.readlink()), "missing" if "missing" in action else str(self.home))
                else:
                    self.assertTrue(self.numeric.is_fifo())
                self.numeric.unlink()
        link.unlink()
        # Fail a middle template write, allowing later printf calls to succeed.
        hook = self.home / "hook"
        hook.write_text('printf() { if [[ $1 == "# %s=%s"* ]]; then builtin printf partial; return 1; fi; builtin printf "$@"; }\n')
        self.reject("--create-profile", pid, BASH_ENV=str(hook))
        self.assertEqual(os.listdir(self.folder), [])
        # A different name can reserve the same ID while the template is written.
        hook.write_text('printf() { builtin printf "$@"; if [[ $1 == "# %s=%s"* ]]; then : > "$DEST"; fi; }\n')
        self.reject("--create-profile", pid, BASH_ENV=str(hook), DEST=str(self.named))
        self.assertEqual(os.listdir(self.folder), [self.named.name])

    def test_transitions(self):
        ident = "9" * 70
        pid = self.game_pid(SteamAppId="", SteamGameId=ident)
        self.ok("--create-profile", pid, "--name", "--", "--dry-run")
        path = self.folder / f"--dry-run - {ident}.conf"
        path.write_bytes(b"invalid-directive=\xff")
        path.chmod(0o000)
        original = path.stat()
        rename = ("--rename-profile", ident)
        for args, base in [(("--", "--numeric"), "--numeric - "), (("--numeric",), ""),
                           (("Test Game",), "Test Game - ")]:
            target = self.folder / f"{base}{ident}.conf"
            before = path.stat()
            self.assertIn("Would rename", self.ok("--dry-run", *rename, *args))
            self.assertEqual(path.stat().st_ctime_ns, before.st_ctime_ns)
            self.assertFalse(target.exists())
            self.ok(*rename, *args)
            self.assertFalse(path.exists())
            path = target
            current = path.stat()
            self.assertEqual(current[:6], original[:6])
            for flags in [(), ("--dry-run",)]:
                self.assertIn("No changes", self.ok(*flags, *rename, *args))
                self.assertEqual(path.stat().st_ctime_ns, current.st_ctime_ns)
            self.assertEqual(os.listdir(self.folder), [path.name])
        path.chmod(0o600)
        self.assertEqual(path.read_bytes(), b"invalid-directive=\xff")

    def test_sources(self):
        pid = self.game_pid()
        rename = ("--rename-profile", "123", "--numeric")
        self.reject(*rename)
        for kind in ("unsafe", "fifo", "directory", "link", "dangling", "duplicate"):
            path = self.folder / ".hidden - 123.conf" if kind == "unsafe" else self.numeric
            if kind == "fifo":
                os.mkfifo(path)
            elif kind == "directory":
                path.mkdir()
            elif kind in ("link", "dangling"):
                path.symlink_to(WRAPPER if kind == "link" else "missing")
            else:
                path.touch()
            if kind == "duplicate":
                self.named.symlink_to("missing")
            before = list(self.home.rglob("*"))
            for flags in [(), ("--dry-run",)]:
                self.reject(*flags, *rename)
                self.reject(*flags, "--create-profile", pid, "--name", "Other")
            self.assertEqual(list(self.home.rglob("*")), before)
            if kind == "directory":
                path.rmdir()
            else:
                path.unlink()
            if kind == "duplicate":
                self.named.unlink()

    def test_management_access(self):
        pid = self.game_pid(SteamAppId="456")
        self.numeric.touch()
        for mode in (0o300, 0o600, 0o500):
            self.folder.chmod(mode)
            try:
                if os.access(self.folder, os.R_OK | os.W_OK | os.X_OK):
                    self.skipTest("Directory mode restrictions bypassed")
                for flags in [(), ("--dry-run",)]:
                    self.reject(*flags, "--rename-profile", "123", "Other")
                    self.reject(*flags, "--create-profile", pid)
            finally:
                self.folder.chmod(0o700)

    def test_source_replacement(self):
        self.numeric.touch()
        def swap():
            self.numeric.rename(self.home / "saved")
            self.numeric.write_text("replacement")
        with patch.object(profiles, "load_rename", swap), self.assertRaisesRegex(SystemExit, "changed"):
            profiles.rename_profile(self.folder, self.numeric.name, self.named.name, False)
        self.assertEqual(self.numeric.read_text(), "replacement")
        self.assertFalse(self.named.exists())

    def test_missing_ctypes(self):
        self.numeric.touch()
        with patch.dict(sys.modules, ctypes=None):
            self.assertEqual(len(profiles.inventory(self.folder)), 1)
            with self.assertRaisesRegex(SystemExit, "ctypes"):
                profiles.rename_command(str(self.folder), self.numeric.name, self.named.name, "0")
        self.assertTrue(self.numeric.exists())

    def test_atomic_rename(self):
        self.numeric.write_text("original")
        real = profiles.rename_noreplace
        for collision in ("file", "link", "unsupported"):
            def late(*args):
                if collision == "unsupported":
                    raise OSError(errno.EOPNOTSUPP, "unsupported")
                if collision == "file":
                    self.named.write_text("keep")
                else:
                    self.named.symlink_to("missing")
                real(*args)
            with patch.object(profiles, "rename_noreplace", late), self.assertRaises(OSError):
                profiles.rename_profile(self.folder, self.numeric.name, self.named.name, False)
            self.assertEqual(self.numeric.read_text(), "original")
            if collision == "file":
                self.assertEqual(self.named.read_text(), "keep")
            elif collision == "link":
                self.assertEqual(str(self.named.readlink()), "missing")
            else:
                self.assertFalse(self.named.exists())
                continue
            self.named.unlink()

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
