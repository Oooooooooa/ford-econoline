import shutil
import sqlite3
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]


class ProjectCommandsTests(unittest.TestCase):
    def setUp(self):
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.parent = Path(directory.name)
        self.author = self.parent / "author"
        self.reader = self.parent / "reader"
        self.author.mkdir()
        self.git(self.author, "init", "-b", "main")
        self.git(self.author, "config", "user.name", "Test")
        self.git(self.author, "config", "user.email", "test@example.invalid")
        for name in (".gitignore", "tools/manuals.py", "tools/project.py", "data/ford-e350-2014-bulletins.csv"):
            target = self.author / name
            target.parent.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(ROOT / name, target)
        (self.author / "README.md").write_text("First version\n", encoding="utf-8")
        self.git(self.author, "add", ".")
        self.git(self.author, "commit", "-m", "First version")
        self.git(self.parent, "clone", self.author, self.reader)
        self.base = self.git(self.reader, "rev-parse", "HEAD")
        self.private = self.reader / ".local/owner/history.md"
        self.private.parent.mkdir(parents=True)
        self.private.write_text("Personal history\n", encoding="utf-8")
        self.manual_index = self.reader / ".local/manuals.sqlite"
        self.manual_index.write_bytes(b"existing index")
        (self.author / "README.md").write_text("Second version\n", encoding="utf-8")
        self.git(self.author, "commit", "-am", "Second version")

    def git(self, directory, *args):
        return subprocess.run(
            ["git", "-C", directory, *args], check=True, capture_output=True, text=True,
        ).stdout.strip()

    def run_project(self, command, *args):
        return subprocess.run(
            [sys.executable, self.reader / "tools/project.py", command, *args],
            capture_output=True, text=True,
        )

    def test_update_backs_up_checkout_and_preserves_personal_data_and_manual_index(self):
        result = self.run_project("update")
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(self.git(self.reader, "rev-parse", "HEAD"),
                         self.git(self.author, "rev-parse", "HEAD"))
        backups = list(self.parent.glob("reader-backup-*/reader"))
        self.assertEqual(len(backups), 1)
        self.assertEqual(self.git(backups[0], "rev-parse", "HEAD"), self.base)
        for checkout in [self.reader, *backups]:
            self.assertEqual((checkout / ".local/owner/history.md").read_text(), "Personal history\n")
            self.assertEqual((checkout / ".local/manuals.sqlite").read_bytes(), b"existing index")
        with sqlite3.connect(self.reader / ".local/bulletins.sqlite") as db:
            self.assertGreater(db.execute("SELECT COUNT(*) FROM sections").fetchone()[0], 0)
        self.assertEqual(self.run_project("update").returncode, 0)
        self.assertEqual(list(self.parent.glob("reader-backup-*/reader")), backups)

    def test_update_stops_before_touching_local_work(self):
        (self.reader / "README.md").write_text("Local notes\n", encoding="utf-8")
        result = self.run_project("update")
        self.assertNotEqual(result.returncode, 0)
        self.assertIn("README.md", result.stderr)
        self.assertEqual(self.git(self.reader, "rev-parse", "HEAD"), self.base)
        self.assertEqual((self.reader / "README.md").read_text(), "Local notes\n")
        self.assertFalse(list(self.parent.glob("reader-backup-*")))

    def test_update_cannot_overwrite_ignored_owner_records(self):
        source = self.author / ".local/owner/history.md"
        source.parent.mkdir(parents=True)
        source.write_text("Published collision\n", encoding="utf-8")
        self.git(self.author, "add", "-f", ".local/owner/history.md")
        self.git(self.author, "commit", "-m", "Would overwrite an ignored file")
        result = self.run_project("update")
        self.assertNotEqual(result.returncode, 0)
        self.assertIn(".local/owner/history.md", result.stderr)
        self.assertEqual(self.git(self.reader, "rev-parse", "HEAD"), self.base)
        self.assertEqual(self.private.read_text(), "Personal history\n")

    def test_install_refuses_to_replace_an_existing_manual_index(self):
        result = self.run_project("install")
        self.assertNotEqual(result.returncode, 0)
        self.assertIn("manuals.sqlite", result.stderr)
        self.assertEqual(self.manual_index.read_bytes(), b"existing index")
