"""Release regression tests run without GitHub or a Steam installation."""
from pathlib import Path
import shutil
import sys
import tempfile
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from scripts import package as p


class Release(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name).resolve()
        for name in p.FILES:
            target = self.root / name
            target.parent.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(p.ROOT / name, target)
        self.version = (self.root / "VERSION").read_text().strip()

    def test_package(self):
        (self.root / ".env").write_text("private")
        (self.root / "examples/private.conf").touch()
        output = self.root / "out"
        p.build(self.root, output, "v" + self.version)
        archive = output / f"swell-{self.version}.tar.gz"
        notes = (output / "release-notes.md").read_text()
        self.assertEqual("Prerelease for testing" in notes, "-" in self.version)
        self.assertIn(archive.name + ".sha256", notes)
        self.assertNotIn("## 0.5.0", notes)
        self.assertEqual(len(list(output.iterdir())), 3)
        _, data, _ = p.inputs(self.root, None)
        self.assertEqual({n for n in data if n.startswith("examples/")}, {
            "examples/README.md", "examples/native-sdl.conf", "examples/native-qt.conf", "examples/native-unity.conf", "examples/proton-wayland.conf",
            "examples/custom-data.conf", "examples/whiterecomp.conf", "examples/renut.conf",
        })
        self.assertFalse(any(n.startswith(("tests/", ".github/", ".env", "examples/private")) for n in data))
        second = self.root / archive.name
        p.archive(second, data)
        self.assertEqual(second.read_bytes(), archive.read_bytes())

    def test_versions(self):
        for value in ("0.6.0", "1.0.0-alpha.1", "0.6.0-beta.1", "1.10.2-rc.12"):
            self.assertIsNotNone(p.RELEASE.fullmatch(value))
        for value in ("01.2.3", "1.2.3-", "0.6.0-beta", "0.6.0-beta.0", "1.0.0-rc.01", "1.0.0-rc.2/other"):
            self.assertIsNone(p.RELEASE.fullmatch(value))

    def test_bad_tags(self):
        for tag in ("v0.0.0", self.version, "v" + self.version + "-rc1", "v1/other"):
            with self.assertRaisesRegex(ValueError, "Tag"):
                p.inputs(self.root, tag)

    def test_inconsistent_sources(self):
        for name in ("swell", "scripts/doctor.py", "README.md", "CHANGELOG.md"):
            file = self.root / name
            original = file.read_text()
            file.write_text(original.replace(self.version, "9.9.9"))
            with self.subTest(name=name), self.assertRaises(ValueError):
                p.inputs(self.root, None)
            file.write_text(original)

    def test_empty_notes(self):
        (self.root / "CHANGELOG.md").write_text(f"## {self.version}\n\n## Older\nPrevious entry")
        with self.assertRaises(ValueError):
            p.inputs(self.root, None)

    def test_symlink(self):
        path = self.root / "examples/renut.conf"
        path.unlink()
        path.symlink_to(self.root / "README.md")
        with self.assertRaisesRegex(ValueError, "symlink"):
            p.inputs(self.root, None)


if __name__ == "__main__":
    unittest.main()
