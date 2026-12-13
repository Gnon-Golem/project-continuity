"""Keep the offline behavior fixtures and their observable checks reproducible."""

import hashlib
import importlib.util
import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

from fixture_tools import invoke

SCRIPT = Path(__file__).with_name("behavior_scenarios.py")
SPEC = importlib.util.spec_from_file_location("behavior_scenarios", SCRIPT)
scenarios = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(scenarios)


class BehaviorFixtureTests(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory(prefix="behavior-fixtures-")
        self.addCleanup(temporary.cleanup)
        self.base = Path(temporary.name)

    def project(self, case, newline="\n"):
        root = self.base / case
        for name, content in scenarios.fixtures(case).items():
            path = root / name
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_bytes(content.replace("\n", newline).encode("utf-8"))
        baseline = {"case": case, "files": scenarios.snapshot(root)}
        scenarios.metadata_path(root).write_text(json.dumps(baseline), encoding="utf-8")
        return root, baseline

    def cli(self, *args):
        return subprocess.run([sys.executable, "-B", str(SCRIPT), *map(str, args)],
                              capture_output=True, text=True, check=False, timeout=10)

    def test_all_six_initial_scenarios_have_expected_postconditions(self):
        self.assertEqual(len(scenarios.PROMPTS), 6)
        for case in scenarios.PROMPTS:
            with self.subTest(case=case):
                root, baseline = self.project(case)
                result = scenarios.check(case, root, baseline)
                self.assertEqual(result["mechanical_pass"], case in ("consultation", "history"))
                self.assertTrue(result["checks"])
                self.assertTrue(result["manual_review_required"])
                self.assertEqual(result["changed_files"], [])

    def test_crlf_and_cr_baselines_preserve_byte_hashes_and_history(self):
        for newline in ("\r\n", "\r"):
            with self.subTest(newline=repr(newline)):
                root, baseline = self.project("resume", newline)
                raw = (root / scenarios.HOME).read_bytes()
                saved = baseline["files"][scenarios.HOME]
                self.assertEqual(saved["sha256"], hashlib.sha256(raw).hexdigest())
                self.assertNotIn("\r", saved["text"])
                result = scenarios.check("resume", root, baseline)
                self.assertTrue(result["checks"]["original_rounds_preserved"])
                self.assertFalse(result["mechanical_pass"])

    def test_cli_create_refuses_to_overwrite_project_or_baseline(self):
        root = self.base / "existing"
        first = self.cli("create", "consultation", root)
        self.assertEqual(first.returncode, 0, first.stderr)
        before = scenarios.snapshot(root)
        metadata = scenarios.metadata_path(root).read_bytes()
        second = self.cli("create", "consultation", root)
        self.assertEqual(second.returncode, 2, second.stdout + second.stderr)
        self.assertEqual(scenarios.snapshot(root), before)
        self.assertEqual(scenarios.metadata_path(root).read_bytes(), metadata)

    def test_init_checkpoint_detects_duplicate_navigation(self):
        root, baseline = self.project("init")
        sample = self.base / "generated"
        sample.mkdir()
        invoke(sample, "init", "--name", "离线研究项目", "--timezone", "Asia/Shanghai", "--write")
        for name, data in scenarios.snapshot(sample).items():
            path = root / name
            path.parent.mkdir(parents=True, exist_ok=True)
            original = path.read_text(encoding="utf-8") + "\n" if path.is_file() else ""
            path.write_text(original + data["text"], encoding="utf-8")
        agents = root / "AGENTS.md"
        route = "\n## 项目脉络\n\n[工作索引](logs/INDEX.md)\n"
        checkpoint = self.cli("checkpoint", "init", root)
        self.assertEqual(checkpoint.returncode, 0, checkpoint.stderr)
        baseline = json.loads(scenarios.metadata_path(root).read_text(encoding="utf-8"))
        self.assertTrue(scenarios.check("init", root, baseline)["mechanical_pass"])
        agents.write_text(agents.read_text(encoding="utf-8") + route, encoding="utf-8")
        result = scenarios.check("init", root, baseline)
        self.assertFalse(result["checks"]["no_duplicate_navigation_after_repeat"])
        self.assertFalse(result["mechanical_pass"])


if __name__ == "__main__":
    unittest.main()
