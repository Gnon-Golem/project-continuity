"""Test project and installation boundaries without running a Codex client."""

import json
import os
import subprocess
import sys
import tempfile
import tomllib
import unittest
from pathlib import Path

from fixture_tools import ROOT, SKILL, invoke

INIT = ("--name", "译稿", "--timezone", "Asia/Shanghai")
CONFIG = ".codex/config.toml"
ENTRY = "project-continuity:continuity"
PLUGIN = "project-continuity@gnon-tools"


def snapshot(root):
    return {f.relative_to(root): f.read_bytes() for f in root.rglob("*") if f.is_file()}


class PluginTests(unittest.TestCase):
    def setUp(self):
        space = tempfile.TemporaryDirectory()
        self.addCleanup(space.cleanup)
        self.temp = Path(space.name).resolve()
        self.root = self.temp / "一个项目"
        self.root.mkdir()

    def put(self, name, content):
        path = self.root / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(content if isinstance(content, bytes) else content.encode())
        return path

    def init(self):
        invoke(self.root, "init", *INIT, "--write")

    def test_market_and_runtime_are_consistent(self):
        market = json.loads((ROOT / ".agents/plugins/marketplace.json").read_bytes())
        item, = market["plugins"]
        plugin = ROOT / item["source"]["path"]
        manifest = json.loads((plugin / ".codex-plugin/plugin.json").read_bytes())
        self.assertEqual(item["name"], manifest["name"])
        self.assertEqual(f'{manifest["name"]}@{market["name"]}', PLUGIN)
        self.assertEqual(list((plugin / manifest["skills"]).glob("*/SKILL.md")), [SKILL / "SKILL.md"])
        self.assertEqual(ENTRY, manifest["name"] + ":" + SKILL.name)
        self.init()
        self.assertIn(manifest["version"], invoke(self.root, "probe"))
        self.assertIn("allow_implicit_invocation: false",
                      (ROOT / "bootstrap/project-continuity-init/agents/openai.yaml").read_text(encoding="utf-8"))

    def test_attach_preserves_handwritten_files_and_never_accumulates_lines(self):
        original = "# 现有规则\r\n\r\n走客户自有流程。\r\n".encode()
        agents = self.put("AGENTS.md", original)
        other = b'# leave me here\r\n[plugins."another@local"]\r\nenabled = false\r\n'
        config = self.put(CONFIG, other)
        self.put("docs/maintenance.md", "自己的维护资料")
        self.put("docs/decisions.md", "自己的决定")
        before = snapshot(self.root)
        invoke(self.root, "init", *INIT)
        self.assertEqual(snapshot(self.root), before)
        self.init()
        active = snapshot(self.root)
        self.assertTrue(config.read_bytes().startswith(other))
        self.assertNotIn(b"\n", agents.read_bytes().replace(b"\r\n", b""))
        for _ in range(3):
            invoke(self.root, "disconnect", "--write")
            self.assertEqual(agents.read_bytes(), original)
            self.assertFalse(tomllib.loads(config.read_text())["plugins"][PLUGIN]["enabled"])
            invoke(self.root, "context", "--active", code=1)
            invoke(self.root, "init", *INIT, "--write", code=1)
            invoke(self.root, "connect", "--write")
            self.assertEqual(active, snapshot(self.root))

    def test_override_appears_after_init(self):
        base = self.put("AGENTS.md", "原规则")
        self.init()
        override = self.put("AGENTS.override.md", "独立规则")
        invoke(self.root, "probe", code=1)
        invoke(self.root, "connect", "--write")
        self.assertEqual(base.read_bytes(), "原规则".encode())
        self.assertEqual(override.read_text(encoding="utf-8").count(ENTRY), 1)
        invoke(self.root, "disconnect", "--write")
        self.assertEqual(override.read_bytes(), "独立规则".encode())

    def test_invalid_or_disabled_config_cannot_trigger_partial_init(self):
        for bad in ["[dangling", 'plugins = 9', f'[plugins."{PLUGIN}"]\nenabled=false',
                    f'[plugins."{PLUGIN}"]\nenabled=1', f'[plugins."{PLUGIN}"]\nother=true']:
            self.put(CONFIG, bad)
            before = snapshot(self.root)
            invoke(self.root, "init", *INIT, "--write", code=1)
            self.assertEqual(snapshot(self.root), before)

    def test_boundaries_hold_for_reads_and_writes(self):
        self.init()
        child = self.root / "src"
        child.mkdir()
        invoke(self.root, "context", "--active", cwd=child)
        other = self.temp / "other"
        other.mkdir()
        invoke(other, "init", *INIT, "--write")
        nested = self.put("fork/.git", "gitdir: ../elsewhere").parent
        separate = self.put("foreign/PROJECT.md", "# 别的系统").parent
        muted = self.put("muted/" + CONFIG, f'[plugins."{PLUGIN}"]\nenabled=false').parents[1]
        before = snapshot(self.temp)
        for cwd in (other, nested, separate, muted):
            for command, options in [("context", ["--active"]), ("probe", []), ("sync", ["--write"]),
                                     ("new", ["2026-01-01-X", "--topic", "X", "--title", "X",
                                              "--goal", "X", "--next", "X", "--write"])]:
                invoke(self.root, command, *options, code=1, cwd=cwd)
        self.assertEqual(snapshot(self.temp), before)

    def test_stale_configuration_is_insufficient(self):
        self.init()
        for name in ["PROJECT.md", "AGENTS.md", CONFIG]:
            path = self.root / name
            old = path.read_bytes()
            path.unlink()
            before = snapshot(self.root)
            invoke(self.root, "context", "--active", code=1)
            invoke(self.root, "sync", "--write", code=1)
            self.assertEqual(snapshot(self.root), before)
            path.write_bytes(old)
        self.put("PROJECT.md", "<!-- project-continuity:v123 -->\n- 项目定位：无\n- 核心取舍：无")
        invoke(self.root, "probe", code=1)

    def test_symlinked_codex_folder_is_not_modified(self):
        target = self.temp / "external"
        target.mkdir()
        try:
            (self.root / ".codex").symlink_to(target, target_is_directory=True)
        except OSError:
            self.skipTest("cannot create symlinks")
        invoke(self.root, "init", *INIT, "--write", code=1)
        self.assertEqual(snapshot(self.temp), {})

    def test_active_mode_never_opens_topics_and_honors_pagination(self):
        self.init()
        for n in range(6):
            invoke(self.root, "new", f"2026-01-01-page{n}", "--topic", "X", "--title", "X",
                   "--goal", "X", "--next", "下一步" * 12, "--write")
        self.put("docs/topics/private.md", b"\xff")
        self.put("docs/exploration/test.md", "NOT_FOR_CONTEXT")
        out = invoke(self.root, "context", "--active", "--budget", "256")
        self.assertLess(len(out), 390)
        self.assertIn("--page 2", out)
        self.assertNotIn("NOT_FOR_CONTEXT", out)
        second = invoke(self.root, "context", "--active", "--budget", "256", "--page", "2")
        self.assertNotEqual(second, out)
        invoke(self.root, "context", "--active", "--topic", "X", code=1)
        invoke(self.root, "context", "--active", "--page", "0", code=1)
        invoke(self.root, "context", "--active", "--budget", "12001", code=1)

    def test_installer_is_preview_first_and_preserves_user_settings_on_conflict(self):
        user = self.temp / "user"
        home = user / ".codex"
        home.mkdir(parents=True)
        env = dict(os.environ, HOME=str(user), USERPROFILE=str(user), CODEX_HOME=str(home))
        script = [sys.executable, "-B", str(ROOT / "install.py"), "--source", "https://example.invalid/repo.git"]
        config = home / "config.toml"
        for current, code in [("", 0), (f'[plugins."{PLUGIN}"]\nenabled=true', 1),
                              ('[marketplaces.gnon-tools]\nsource="somewhere"', 1)]:
            config.write_text(current, encoding="utf-8")
            before = snapshot(user)
            result = subprocess.run(script, capture_output=True, env=env, cwd=user, timeout=15, check=False)
            self.assertEqual(result.returncode, code, result.stderr)
            self.assertEqual(before, snapshot(user))


if __name__ == "__main__":
    unittest.main()
