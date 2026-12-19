"""A finding deleted from the current tree must still be reported privately."""
from pathlib import Path
import subprocess
import sys
import tempfile

script = Path(__file__).resolve().parents[1] / "scripts/review_history.py"
with tempfile.TemporaryDirectory() as repo:
    def git(*args):
        subprocess.run(["git", "-c", "user.name=Fixture", "-c", "user.email=test@example.invalid",
                        *args], cwd=repo, check=True)

    def review():
        return subprocess.run([sys.executable, "-IB", script], cwd=repo, text=True, capture_output=True)

    git("init", "-q")
    git("commit", "--allow-empty", "-qm", "First")
    git("tag", "-a", "v1", "-m", "Snapshot")
    clean = review()
    assert clean.returncode == 0 and "'tag': 1" in clean.stdout, clean
    private = "fixture-private-name"
    file = Path(repo) / "sample"
    file.write_text("/home/" + private + "/example")
    git("add", "sample")
    git("commit", "-qm", "Add sample")
    file.unlink()
    git("commit", "-qam", "Remove sample")
    result = review()
    assert result.returncode == 1 and "home path" in result.stdout, result
    assert private not in result.stdout + result.stderr
