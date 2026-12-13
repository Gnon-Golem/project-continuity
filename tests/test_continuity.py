"""Exercise preview, recovery, context boundaries and cross-session changes offline."""

import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

from fixture_tools import ROOT, SKILL, invoke

CLI = SKILL / "scripts/continuity.py"
GOAL = "2026-05-12-数量校验"
OTHER = "2026-04-22-方案复核"
WORK = f"logs/订单/{GOAL}/工作.md"
INIT = ("--name", "演示", "--timezone", "Asia/Shanghai")
INDEX = "logs/INDEX.md"
STATUS = "STATUS.md"
RULE = """### R-error 错误响应

- 性质：约定
- 适用：新增错误响应、错误码
- 结论：为新错误提供稳定错误码。
- 来源：用户提出
- 依据：5 月 12 日用户对订单接口的要求
- 验收：无效数量返回 COUNT_INVALID。
"""
FACT = """### R-offline 离线使用

- 性质：事实
- 适用：离线导入
- 结论：v1 存在离线读者。
- 来源：实测
- 依据：5 月 1 日离线读回
"""
GUESS = """### R-guess 建议

- 性质：推断
- 适用：新增错误响应
- 结论：可能偏好用弹窗提示。
- 来源：Agent归纳
- 依据：两次反馈看不清错误
- 重评：在表单内可读性测试后
"""


class ContinuityTests(unittest.TestCase):
    def setUp(self):
        t = tempfile.TemporaryDirectory()
        self.addCleanup(t.cleanup)
        self.project = Path(t.name) / "demo"
        self.project.mkdir()
        self.script = CLI

    def call(self, action, *args, code=0):
        if self.script == CLI:
            return invoke(self.project, action, *args, code=code)
        res = subprocess.run([sys.executable, "-B", str(self.script), action,
                              str(self.project), *args], cwd=self.project, check=False, text=True, capture_output=True, timeout=20)
        result = res.stdout + res.stderr
        self.assertNotIn("Traceback", result)
        self.assertEqual(res.returncode, code, result)
        return result

    def init(self):
        self.call("init", *INIT, "--write")

    def new(self, *options, key=GOAL, topic="订单", code=0, write=True):
        return self.call("new", key, "--topic", topic, "--title", "数量 [v1] | 校验",
                         "--goal", "交付方案", "--next", "准备样例", *options,
                         *(["--write"] if write else []), code=code)

    def get(self, name):
        return (self.project / name).read_bytes().decode()

    def put(self, name, body):
        p = self.project / name
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_bytes(body.encode() if isinstance(body, str) else body)

    def change(self, path, old, new):
        content = self.get(path)
        self.assertIn(old, content)
        self.put(path, content.replace(old, new))

    def snapshot(self):
        return {p.relative_to(self.project): p.read_bytes() for p in self.project.rglob("*") if p.is_file()}

    def topic(self, name, body):
        self.put(f"docs/topics/{name}.md", body)
        nav = self.get("PROJECT.md")
        link = f"[{name}](docs/topics/{name}.md)"
        if link not in nav:
            self.put("PROJECT.md", nav + f"\n{link}\n")

    def test_preview_is_default_and_abbreviated_write_is_rejected(self):
        self.assertIn("预览", self.call("init", *INIT))
        self.call("init", *INIT, "--w", code=2)
        self.assertEqual(list(self.project.iterdir()), [])
        self.init()
        self.assertEqual(len(self.snapshot()), 5)
        self.assertFalse(any(b"{{" in b for b in self.snapshot().values()))
        before = self.snapshot()
        self.new(write=False)
        self.call("sync")
        self.call("check", "--strict")
        self.assertEqual(before, self.snapshot())

    def test_repeated_init_preserves_project_edits(self):
        self.init()
        self.new()
        self.put("AGENTS.md", self.get("AGENTS.md") + "\n用户补充\n")
        before = self.snapshot()
        self.init()
        self.call("sync", "--write")
        self.assertEqual(before, self.snapshot())

    def test_init_does_not_partially_overwrite_existing_material(self):
        for path in (INDEX, WORK, STATUS):
            self.put(path, "# 原资料")
            saved = self.snapshot()
            self.call("init", *INIT, "--write", code=1)
            self.assertEqual(saved, self.snapshot())
            (self.project / path).unlink()

    def test_invalid_names_dates_and_partial_templates_never_create_work(self):
        self.init()
        before = self.snapshot()
        for topic in ("../outside", "CON", "abc|def", "a/b"):
            self.new(topic=topic, code=1)
        for key in ("2026-02-30-test", "2026-01-01-../../x", "bad"):
            self.new(key=key, code=1)
        for option in ("{{执行者}}", "x\n- 状态：暂停", "x<!--"):
            self.new("--owner", option, code=1)
        self.assertEqual(before, self.snapshot())

    def test_linked_directories_refuse_writes(self):
        self.init()
        outside = self.project.parent / "outside"
        outside.mkdir()
        try:
            (self.project / "logs/订单").symlink_to(outside, target_is_directory=True)
        except (OSError, NotImplementedError):
            self.skipTest("directory symlink unavailable")
        self.new(code=1)
        self.assertEqual([], list(outside.iterdir()))
        (self.project / "docs").mkdir()
        (self.project / "docs/topics").symlink_to(outside, target_is_directory=True)
        self.call("context", "--topic", "订单", code=1)

    def test_spaced_paths_status_crlf_and_unrelated_owner_survive_sync(self):
        self.init()
        self.new()
        self.new("--owner", "同事", topic="销售 (新版)", key=OTHER)
        self.put(STATUS, self.get(STATUS).replace("\n", "\r\n") + "\r\n保留手稿\r\n")
        self.change(WORK, "准备样例", "对照[输入](资料/input.json) | 复评")
        self.assertIn("未同步", self.call("check", code=1))
        before = self.snapshot()
        self.call("sync")
        self.assertEqual(before, self.snapshot())
        self.call("sync", "--write")
        self.call("check", "--strict")
        status = self.get(STATUS)
        self.assertIn("同事", status)
        self.assertIn("对照输入 &#124; 复评", status)
        self.assertTrue(status.endswith("\r\n保留手稿\r\n"))
        self.assertNotIn("\n", status.replace("\r\n", ""))

    def test_manual_change_inside_one_view_aborts_all_writes(self):
        self.init()
        self.new()
        self.change(STATUS, "准备样例", "同事已修改")
        before = self.snapshot()
        self.assertIn("外部编辑", self.new(key=OTHER, code=1))
        self.call("sync", "--write", code=1)
        self.assertEqual(before, self.snapshot())

    def test_interrupted_write_can_rebuild_views_from_work(self):
        self.init()
        old_index, old_status = self.get(INDEX), self.get(STATUS)
        self.new()
        complete = self.snapshot()
        self.put(INDEX, old_index)
        self.put(STATUS, old_status)
        self.call("check", code=1)
        self.new(code=1)
        self.call("sync", "--write")
        self.assertEqual(complete, self.snapshot())

    def test_dropped_work_cannot_be_silently_removed(self):
        self.init()
        self.new()
        shutil.rmtree((self.project / WORK).parent)
        self.assertIn(GOAL, self.call("sync", "--write", code=1))

    def test_duplicate_ids_across_topics_cannot_be_resumed(self):
        self.init()
        self.new()
        self.put(WORK.replace("订单", "报价"), self.get(WORK))
        before = self.snapshot()
        self.call("context", "--work", GOAL, code=1)
        self.call("sync", "--write", code=1)
        self.call("check", "--strict", code=1)
        self.assertEqual(before, self.snapshot())

    def test_new_cannot_reuse_id_of_disappeared_work(self):
        self.init()
        self.new()
        shutil.rmtree((self.project / WORK).parent)
        self.assertIn("已在索引", self.new(code=1))
        self.assertFalse((self.project / WORK).exists())

    def test_interrupted_action_is_not_presented_as_next_step(self):
        self.init()
        self.new()
        self.change(WORK, "待核实：无", "待核实：写入已尝试，结果未知")
        self.call("sync", "--write")
        out = self.call("context", "--work", GOAL)
        self.assertIn("禁止重放", out)
        self.assertNotIn("准备样例", out + self.get(STATUS))
        self.assertIn("人工复核", self.call("check", "--strict", code=1))
        self.change(WORK, "进行中", "已关闭，完成")
        self.call("sync", "--write", code=1)

    def test_closing_requires_result_and_release(self):
        self.init()
        self.new()
        self.change(WORK, "进行中", "已关闭")
        self.call("sync", "--write", code=1)
        self.change(WORK, "已关闭", "已关闭，取消")
        self.change(WORK, "当前占用：无", "当前占用：共享配置")
        self.call("sync", "--write", code=1)
        self.change(WORK, "当前占用：共享配置", "当前占用：无")
        self.call("sync", "--write")
        self.call("check", "--strict")
        self.assertNotIn(GOAL, self.get(STATUS))
        self.assertIn(GOAL, self.get(INDEX))
        self.assertNotIn("准备样例", self.call("context", "--work", GOAL))

    def test_action_finds_other_topics_and_transitive_dependencies(self):
        self.init()
        self.topic("离线", FACT)
        self.topic("协议", RULE + "- 依赖：R-offline\n")
        self.topic("文档", RULE.replace("R-error", "R-doc").replace("新增错误响应、错误码", "全项目"))
        self.topic("无关", RULE.replace("R-error", "R-unused").replace("新增错误响应", "修改价格"))
        answer = self.call("context", "--action", "计划新增错误响应")
        for expected in ("R-doc", "R-offline", "R-error", "COUNT_INVALID", "实测"):
            self.assertIn(expected, answer)
        self.assertNotIn("R-unused", answer)
        self.assertNotIn("R-error", self.call("context", "--topic", "订单"))
        self.assertIn("R-error", self.call("context", "--topic", "协议"))
        self.call("context", code=1)

    def test_inference_is_opt_in_exploration_is_never_parsed(self):
        self.init()
        self.topic("协议", GUESS + "\n" + RULE)
        self.put("docs/exploration/协议.md", b"\xff\xfe")
        self.put("docs/topics/nested/讨论.md", b"\xff")
        self.put("PROJECT.md", self.get("PROJECT.md") + "\n仅供追溯的导航描述\n")
        before = self.snapshot()
        out = self.call("context", "--topic", "协议")
        self.assertNotIn("弹窗", out)
        self.assertNotIn("导航描述", out)
        self.assertIn("推断，未确认", self.call("context", "--topic", "协议", "--discuss"))
        self.call("context", "--rule", "R-guess", code=1)
        self.new("--rule", "R-guess", code=1)
        self.call("check", "--strict")
        self.assertEqual(before, self.snapshot())

    def test_pending_and_rejected_proposals_are_not_active_requirements(self):
        self.init()
        self.topic("协议", GUESS.replace("推断", "已撤回") + RULE.replace("约定", "待复核"))
        out = self.call("context", "--topic", "协议", "--discuss")
        self.assertIn("待复核", out)
        self.assertNotIn("弹窗", out)
        self.assertNotIn("COUNT_INVALID", out)
        self.call("check")
        self.call("check", "--strict", code=1)

    def test_topic_requires_navigable_link_not_name_alone(self):
        self.init()
        self.topic("协议", RULE)
        self.change("PROJECT.md", "[协议](docs/topics/协议.md)", "协议")
        self.assertIn("收录专题", self.call("check", "--strict", code=1))

    def test_withdrawn_basis_requires_reevaluation_even_in_discussion(self):
        self.init()
        self.topic("协议", RULE.replace("约定", "已撤回") + GUESS + "- 依赖：R-error\n")
        out = self.call("context", "--topic", "协议", "--discuss", code=1)
        self.assertNotIn("弹窗", out)
        self.assertIn("重新评估", out)

    def test_invalid_sources_conditions_ids_and_links_fail_closed(self):
        self.init()
        self.put("docs/exploration/试验.md", "# 假说")
        for bad in (RULE.replace("用户提出", "Agent归纳"), FACT.replace("实测", "用户采纳"),
                    RULE.replace("验收", "其他"), GUESS.replace("重评", "理由"),
                    RULE + RULE, RULE.replace("用户提出", "{{来源}}"),
                    RULE + "- 依赖：R-missing\n", RULE + "- 依赖：R-error\n",
                    RULE + "- 替代为：R-error\n", RULE.replace("约定", "已替代"),
                    RULE.replace("依据", "历史"), RULE.replace("###", "##"),
                    RULE.replace("5 月", "[草稿](../exploration/试验.md)"),
                    RULE.replace("5 月", "[缺失](../missing.md)")):
            with self.subTest(bad=bad):
                self.topic("协议", bad)
                self.call("check", code=1)
                self.call("context", "--topic", "协议", code=1)

    def test_reverse_impact_finds_works_even_after_premise_expires(self):
        self.init()
        self.topic("协议", RULE)
        self.topic("界面", RULE.replace("R-error", "R-display") + "- 依赖：R-error\n")
        self.new("--rule", "R-display")
        self.topic("协议", RULE.replace("约定", "已撤回"))
        self.call("check", code=1)
        self.call("sync", "--write", code=1)
        impact = self.call("impact", "R-error")
        self.assertIn(GOAL, impact)
        self.assertIn("R-display", impact)
        self.assertNotIn("COUNT_INVALID", impact)

    def test_closed_work_keeps_history_active_work_must_reassess(self):
        self.init()
        self.topic("协议", RULE)
        self.new("--rule", "R-error")
        self.new("--rule", "R-error", key=OTHER)
        self.change(WORK, "进行中", "已关闭，完成")
        self.call("sync", "--write")
        self.topic("协议", RULE.replace("约定", "已替代") + "- 替代为：R-next\n"
                   + RULE.replace("R-error", "R-next").replace("COUNT_INVALID", "COUNT_BAD"))
        self.call("context", "--work", OTHER, code=1)
        self.call("check", code=1)
        self.change(f"logs/订单/{OTHER}/工作.md", "R-error", "R-next")
        self.call("check", "--strict")
        self.assertIn(GOAL, self.call("impact", "R-error"))
        out = self.call("context", "--topic", "协议")
        self.assertIn("COUNT_BAD", out)
        self.assertNotIn("COUNT_INVALID", out)

    def test_long_dependency_chain_is_walked_without_recursion(self):
        self.init()
        entries = []
        for i in range(1200):
            body = RULE.replace("R-error", f"R-{i}")
            if i < 1199:
                body += f"- 依赖：R-{i + 1}\n"
            entries.append(body)
        self.topic("长链", "".join(entries))
        rows = []
        for page in range(1, 30):
            out = self.call("impact", "R-1199", "--page", str(page))
            self.assertLess(len(out), 3350)
            rows.extend(line.split()[0] for line in out.splitlines() if "[约定]" in line)
            if "--page " not in out:
                break
        self.assertEqual(rows, sorted(f"R-{i}" for i in range(1200)))

    def test_cycle_reports_the_conflict(self):
        self.init()
        self.topic("循环", RULE + "- 依赖：R-sample\n" +
                   RULE.replace("R-error", "R-sample") + "- 依赖：R-error\n")
        error = self.call("check", code=1)
        self.assertIn("循环引用", error)
        self.assertIn("R-sample", error)
        self.assertIn("R-error", error)

    def test_five_revisions_keep_only_latest_without_rewriting_other_material(self):
        self.init()
        self.topic("假设", GUESS)
        self.topic("排版", "原来的 | 表格\n\n- 复杂文本\n")
        unrelated = (self.project / "docs/topics/排版.md").read_bytes()
        records = ""
        for n in range(1, 6):
            page = RULE.replace("R-error", f"R-{n}").replace("COUNT_INVALID", f"CASE_{n}")
            self.topic("协议", records + page)
            self.call("sync", "--write")
            self.call("check", "--strict")
            current = self.call("context", "--topic", "协议")
            self.assertEqual(current.count("CASE_"), 1)
            self.assertIn(f"CASE_{n}", current)
            self.assertNotIn("弹窗", current)
            self.assertEqual((self.project / "docs/topics/排版.md").read_bytes(), unrelated)
            records += page.replace("约定", "已替代") + f"- 替代为：R-{n + 1}\n"
        self.assertIn("Agent归纳", self.call("context", "--topic", "假设", "--discuss"))

    def test_selected_work_does_not_read_other_homes_or_history(self):
        self.init()
        self.new()
        self.put(WORK, self.get(WORK) + "\n旧记录不应加载\n")
        for n in range(200):
            self.put(f"logs/订单/2026-04-01-目标{n}/工作.md",
                     self.get(WORK).replace("进行中", "已关闭，完成") + ("x" * 4096))
        self.call("sync", "--write")
        self.call("check", "--strict")
        self.put("logs/订单/2026-04-01-目标2/工作.md", b"\xff")
        result = self.call("context", "--work", GOAL)
        self.assertLess(len(result), 500)
        self.assertNotIn("旧记录", result)
        self.assertNotIn("目标2", result)
        self.call("check", code=1)

    def test_unmanaged_projects_are_not_adopted(self):
        self.put("PROJECT.md", "# 私有项目记录")
        self.put(INDEX, "# 手写轮次表")
        self.put(STATUS, "# 现有项目进度")
        before = self.snapshot()
        self.call("init", *INIT, "--write", code=1)
        self.call("context", "--topic", "订单", code=1)
        self.call("sync", "--write", code=1)
        self.new(code=1)
        self.call("check", code=1)
        self.assertEqual(before, self.snapshot())

    def test_installable_payload_is_self_contained(self):
        installed = self.project.parent / "project-continuity"
        shutil.copytree(SKILL.parents[1], installed)
        payload = installed / "skills/continuity"
        self.script = payload / "scripts/continuity.py"
        self.init()
        self.new()
        self.call("check", "--strict")
        self.assertIn("allow_implicit_invocation: true", (payload / "agents/openai.yaml").read_text(encoding="utf-8"))

    def test_skill_identity_matches_generated_instructions(self):
        self.init()
        skill = (SKILL / "SKILL.md").read_text(encoding="utf-8")
        ui = (SKILL / "agents/openai.yaml").read_text(encoding="utf-8")
        self.assertIn("\nname: continuity\n", skill)
        self.assertIn('display_name: "项目脉络"', ui)
        self.assertIn("$project-continuity", ui)
        self.assertIn("project-continuity:continuity", self.get("AGENTS.md"))
        self.assertNotIn("scripts/continuity.py", self.get("AGENTS.md"))

    def test_direct_handoff_survives_interrupted_navigation(self):
        self.init()
        self.topic("协议", RULE)
        self.new("--rule", "R-error")
        self.put(INDEX, b"\\xff")
        self.put(STATUS, b"\\xff")
        self.assertIn(GOAL, self.call("context", "--work", GOAL))
        self.assertIn(GOAL, self.call("impact", "R-error"))
        self.assertIn("COUNT_INVALID", self.call("context", "--action", "新增错误响应"))
        self.call("check", code=1)
        self.call("sync", "--write", code=1)

    def test_work_id_not_a_path_or_glob(self):
        self.init()
        self.new()
        for key in ("*", "../订单", "2026-05-12-*", "2026-02-30-日期"):
            self.call("context", "--work", key, code=1)

    def test_missing_or_foreign_navigation_is_not_overwritten(self):
        self.init()
        self.new()
        self.change(STATUS, "project-continuity:v1:", "another-tool:v2:")
        before = self.snapshot()
        self.call("sync", "--write", code=1)
        self.new(key=OTHER, code=1)
        self.assertEqual(before, self.snapshot())

    def test_forward_fixtures_are_reproducible(self):
        for name in ("design", "correction"):
            self.project = self.project.parent / name
            result = subprocess.run([sys.executable, "-B", str(ROOT / "tests/alignment_scenarios.py"),
                                     name, str(self.project)], check=False, capture_output=True, text=True, timeout=20)
            self.assertEqual(result.returncode, 0, result.stderr)
            self.call("check", "--strict")
            self.assertIn("R-public", self.call("context", "--topic", "搜索"))
            self.assertEqual("2026-05-22-搜索" in self.get(STATUS), name == "correction")


if __name__ == "__main__":
    unittest.main()
