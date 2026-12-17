import json
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]


class ThemeInit(unittest.TestCase):
    def test_theme_and_title_survive_reinitializing_without_a_theme_change(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            for folder in ("scripts", "web"):
                shutil.copytree(ROOT / folder, root / folder)
            shutil.copy(ROOT / "tool.json", root)
            command = [sys.executable, "scripts/init.py", "test-town", "--title", "Town", "--description", "Test town"]
            subprocess.run(command + ["--theme", "orchid", "--search-title", "Town & city"], cwd=root, check=True)
            subprocess.run(command, cwd=root, check=True)
            html = (root / "web/index.html").read_text()
            self.assertIn('data-theme="orchid"', html)
            self.assertIn('Town &amp; city', html)
            self.assertEqual(json.loads((root / "tool.json").read_text())["id"], "test-town")
