"""Régressions des anciennes restaurations globales. python3 -B -m unittest discover -s tests"""
import os
from pathlib import Path
import shutil
import subprocess
import tempfile
import unittest
from types import SimpleNamespace
from unittest.mock import patch

from lib import components as app


class SelectionTest(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.user = self.root / "user"
        self.user.mkdir()
        self.repo = self.root / "repo"
        self.repo.mkdir()
        context = patch.multiple(app, ROOT=self.repo, USER_DIR=self.user)
        context.start()
        self.addCleanup(context.stop)

    def test_existing_terminal_requires_explicit_replace(self):
        rel = Path(".config/alacritty/alacritty.toml")
        src, dst = self.repo / "alacritty" / rel, self.user / rel
        for path, data in ((src, "new"), (dst, "old")):
            path.parent.mkdir(parents=True)
            path.write_text(data)
        args = SimpleNamespace(mode="restore", replace=False, extract=None, terminal_kde=False)
        with self.assertRaisesRegex(ValueError, "--replace"):
            app.public_component("alacritty", args, self.root / "first", self.user)
        self.assertEqual(dst.read_text(), "old")
        args.replace = True
        work = self.root / "second"
        app.public_component("alacritty", args, work, self.user)
        self.assertEqual(dst.read_text(), "new")
        self.assertEqual((work / "avant" / rel).read_text(), "old")
        self.assertFalse((self.user / ".config/ghostty").exists())

    @unittest.skipUnless(shutil.which("restic"), "restic requis")
    def test_latest_uses_selected_path_in_legacy_mixed_snapshot(self):
        profile = self.user / ".config/calibre"
        profile.mkdir(parents=True)
        (profile / "settings").write_text("ancienne sauvegarde")
        other = self.user / "autre"
        other.write_text("autre")
        environment = dict(RESTIC_REPOSITORY=str(self.root / "restic"), RESTIC_PASSWORD="test-local",
                           RESTIC_CACHE_DIR=str(self.root / "cache"))
        with patch.dict(os.environ, environment, clear=True):
            for args in (["init"], ["backup", profile, other], ["backup", other]):
                subprocess.run(["restic", *args], check=True, stdout=subprocess.DEVNULL)
            dest = self.root / "extrait"
            dest.mkdir()
            args = SimpleNamespace(mode="restore", snapshot="latest", replace=False, extract=dest)
            app.private_component("calibre", args, self.root / "operation", dest)
            self.assertEqual((dest / ".config/calibre/settings").read_text(), "ancienne sauvegarde")
            self.assertFalse((dest / "autre").exists())


if __name__ == "__main__":
    unittest.main()
