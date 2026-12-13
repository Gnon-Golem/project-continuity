"""Exercise the public, read-only CLI against isolated Markdown projects."""

from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from urllib.parse import quote


SCRIPT = Path(__file__).resolve().parents[1] / "scripts" / "check_worklog.py"
WORK = "2026-12-07-服务调优"
ALIAS = "2026-12-06-旧试验"
OTHER = "2026-12-08-另一目标"
HOME = f"logs/服务/{WORK}/工作.md"
TOP = (
    "# 服务调优\n\n"
    "- 目标与授权：完成已授权的离线调优，以本地读回为完成条件\n"
    "- 状态：进行中\n"
    "- 停点与证据：2026-12-07 +08:00 已完成本地读回；运行未验\n"
    "- 下一步：核对本次交付范围\n\n"
    "## 进展\n\n保留当轮结果。\n"
)
INDEX_HEADER = "| 目标 | 工作 ID | 交付摘要 |\n| --- | --- | --- |\n"
STATUS_HEADER = "| 工作 ID | 状态 | 工作页 |\n| --- | --- | --- |\n"


class WorklogCliTests(unittest.TestCase):
    def setUp(self):
        self.temporary = tempfile.TemporaryDirectory(prefix="worklog-tests-")
        self.addCleanup(self.temporary.cleanup)
        self.root = Path(self.temporary.name) / "project"
        self.root.mkdir()
        self.build()

    def write(self, name, content):
        path = self.root / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(content, encoding="utf-8")
        return path

    def catalog_row(self, ids=(WORK,), target=None, summary="离线调优"):
        target = target or self.home.removeprefix("logs/")
        keys = " · ".join(f"`{key}`" for key in ids)
        return f"| [工作页]({target}) | {keys} | {summary} |\n"

    def activity_row(self, key=WORK, state="进行中", target=None):
        return f"| `{key}` | {state} | [工作页]({target or self.home}) |\n"

    def build(self, home=HOME, top=TOP, ids=(WORK,), state="进行中"):
        self.home = home
        self.write(home, top)
        self.write("logs/INDEX.md", "# 索引\n\n" + INDEX_HEADER + self.catalog_row(ids))
        self.write("STATUS.md", "# 状态\n\n" + STATUS_HEADER + self.activity_row(state=state))

    def check(self, *options):
        return subprocess.run(
            [sys.executable, "-B", str(SCRIPT), str(self.root), *options],
            capture_output=True, text=True, timeout=10,
        )

    def assert_clean(self, result):
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        self.assertIn("0 个错误，0 项需人工复核", result.stdout)
        self.assertEqual(result.stderr, "")

    def assert_error(self, result, clue=None):
        self.assertEqual(result.returncode, 1, result.stdout + result.stderr)
        self.assertNotIn("Traceback", result.stderr)
        self.assertIn("错误", result.stderr)
        if clue:
            self.assertIn(clue, result.stdout + result.stderr)

    def assert_review(self, result, code=0):
        self.assertEqual(result.returncode, code, result.stdout + result.stderr)
        self.assertTrue(
            any(line.startswith("人工复核 ") for line in result.stdout.splitlines()),
            result.stdout + result.stderr,
        )
        self.assertNotIn("Traceback", result.stderr)

    def test_standard_theme_layout(self):
        self.assert_clean(self.check())

    def test_old_flat_layout(self):
        self.build(home=f"logs/{WORK}.md")
        self.assert_clean(self.check())

    def test_equivalent_filename_with_standard_fields(self):
        self.build(home=f"logs/服务/{WORK}/任务.md")
        self.assert_clean(self.check())

    def test_empty_project_tables(self):
        self.write("logs/INDEX.md", INDEX_HEADER)
        self.write("STATUS.md", STATUS_HEADER)
        self.assert_clean(self.check())

    def test_closed_goal_with_empty_activity(self):
        self.write(self.home, TOP.replace("状态：进行中", "状态：已关闭；结果：完成离线交付"))
        self.write("STATUS.md", STATUS_HEADER)
        self.assert_clean(self.check())

    def test_selected_primary_id(self):
        result = self.check("--work", WORK)
        self.assert_clean(result)
        self.assertIn(WORK, result.stdout)
        self.assertIn(self.home, result.stdout)

    def test_selected_alias_resolves_primary_id(self):
        self.build(ids=(WORK, ALIAS))
        result = self.check("--work", ALIAS)
        self.assert_clean(result)
        self.assertIn(f"{WORK} →", result.stdout)
        self.assertIn(self.home, result.stdout)

    def test_missing_selected_id(self):
        self.assert_error(self.check("--work", OTHER), OTHER)

    def test_missing_required_files(self):
        for name in ("logs/INDEX.md", "STATUS.md", HOME):
            with self.subTest(file=name):
                path = self.root / name
                original = path.read_bytes()
                path.unlink()
                try:
                    self.assert_error(self.check())
                finally:
                    path.write_bytes(original)

    def test_missing_required_table(self):
        self.write("logs/INDEX.md", "# 索引\n没有登记表。\n")
        self.assert_error(self.check(), "表格")

    def test_duplicate_catalog_id(self):
        self.write("logs/INDEX.md", INDEX_HEADER + self.catalog_row() * 2)
        self.assert_error(self.check(), WORK)

    def test_duplicate_alias_across_goals(self):
        other_home = f"logs/服务/{OTHER}/工作.md"
        self.write(other_home, TOP.replace("状态：进行中", "状态：已关闭"))
        self.write("logs/INDEX.md", INDEX_HEADER + self.catalog_row((WORK, ALIAS)) +
                   self.catalog_row((OTHER, ALIAS), other_home.removeprefix("logs/")))
        self.assert_error(self.check(), ALIAS)

    def test_duplicate_activity(self):
        self.write("STATUS.md", STATUS_HEADER + self.activity_row() * 2)
        self.assert_error(self.check(), WORK)

    def test_closed_goal_cannot_remain_active(self):
        self.write(self.home, TOP.replace("状态：进行中", "状态：已关闭"))
        self.assert_error(self.check(), "已关闭")

    def test_open_goal_requires_activity(self):
        self.write("STATUS.md", STATUS_HEADER)
        self.assert_error(self.check(), WORK)

    def test_activity_state_must_match_home(self):
        self.write("STATUS.md", STATUS_HEADER + self.activity_row(state="等待"))
        self.assert_error(self.check(), "等待")

    def test_activity_needs_catalog_entry(self):
        self.write("STATUS.md", STATUS_HEADER + self.activity_row() + self.activity_row(OTHER))
        self.assert_error(self.check(), OTHER)

    def test_activity_uses_primary_not_alias(self):
        self.build(ids=(WORK, ALIAS))
        self.write("STATUS.md", STATUS_HEADER + self.activity_row(ALIAS))
        self.assert_error(self.check(), ALIAS)

    def test_activity_home_must_match_catalog(self):
        self.write("other.md", TOP)
        self.write("STATUS.md", STATUS_HEADER + self.activity_row(target="other.md"))
        self.assert_error(self.check(), WORK)

    def test_missing_fields_have_explicit_standard_or_legacy_diagnosis(self):
        for name in ("工作.md", "任务.md"):
            with self.subTest(filename=name):
                self.build(home=f"logs/服务/{WORK}/{name}",
                           top="# 服务调优\n\n- 状态：进行中\n\n## 进展\n")
                if name == "工作.md":
                    self.assert_error(self.check(), "下一步")
                else:
                    self.assert_review(self.check())
                    self.assert_review(self.check("--strict"), code=1)

    def test_old_flat_home_missing_fields_is_compatible_review(self):
        self.build(home=f"logs/{WORK}.md",
                   top="# 旧记录\n\n- 状态：进行中\n\n## 历史\n")
        self.assert_review(self.check())

    def test_legacy_home_reports_incomplete_coverage(self):
        self.build(home="logs/服务/旧记录.md",
                   top="# 旧记录\n\n- 状态：进行中\n\n## 历史\n")
        self.assert_review(self.check())

    def test_id_parent_checked_for_equivalent_filename(self):
        self.build(home=f"logs/服务/{ALIAS}/任务.md")
        self.assert_error(self.check(), ALIAS)

    def test_id_parent_may_match_registered_alias(self):
        self.build(home=f"logs/服务/{ALIAS}/任务.md", ids=(WORK, ALIAS))
        self.assert_clean(self.check())

    def test_comment_only_home_fields_are_not_current(self):
        fields = TOP.split("\n\n", 1)[1].split("## 进展")[0]
        self.write(self.home, "# 服务调优\n\n<!--\n" + fields + "-->\n\n## 进展\n")
        self.assert_error(self.check(), "目标与授权")

    def test_commented_catalog_table_is_ignored(self):
        hidden = INDEX_HEADER + self.catalog_row((OTHER,), "不存在.md")
        path = self.root / "logs/INDEX.md"
        self.write("logs/INDEX.md", path.read_text() + "\n<!--\n" + hidden + "-->\n")
        self.assert_clean(self.check())

    def test_inline_comments_do_not_change_home_state(self):
        self.write(self.home, TOP.replace("- 状态：进行中", "- 状态：进行中 <!-- 已关闭 -->"))
        self.assert_clean(self.check())

    def test_inline_comments_do_not_hide_visible_table(self):
        self.write("logs/INDEX.md", INDEX_HEADER + "<!-- 旧草稿 --> " + self.catalog_row())
        self.assert_clean(self.check())

    def test_fenced_catalog_examples_are_ignored(self):
        for fence in ("```", "~~~~"):
            with self.subTest(fence=fence):
                hidden = INDEX_HEADER + self.catalog_row((OTHER,), "不存在.md")
                self.write("logs/INDEX.md", INDEX_HEADER + self.catalog_row() +
                           f"\n{fence}markdown\n{hidden}{fence}\n")
                self.assert_clean(self.check())

    def test_comment_marker_inside_fence_does_not_hide_later_table(self):
        self.write("logs/INDEX.md", "```text\n<!--\n```\n\n" + INDEX_HEADER + self.catalog_row())
        self.assert_clean(self.check())

    def test_comment_marker_in_fence_info_does_not_hide_later_table(self):
        self.write("logs/INDEX.md", "```text <!--\nexample\n```\n\n" + INDEX_HEADER + self.catalog_row())
        self.assert_clean(self.check())

    def test_comment_marker_in_inline_code_does_not_hide_later_table(self):
        self.write("logs/INDEX.md", "说明：`<!--` 是字面量。\n\n" + INDEX_HEADER + self.catalog_row())
        self.assert_clean(self.check())

    def test_fence_marker_inside_comment_does_not_hide_later_table(self):
        self.write("logs/INDEX.md", "<!--\n```text\n-->\n\n" + INDEX_HEADER + self.catalog_row())
        self.assert_clean(self.check())

    def test_fenced_home_example_does_not_override_real_fields(self):
        example = "```markdown\n- 状态：已关闭\n```\n\n"
        self.write(self.home, "# 服务调优\n\n" + example + TOP.split("\n\n", 1)[1])
        self.assert_clean(self.check())

    def test_conflicting_duplicate_fields_are_errors(self):
        self.write(self.home, TOP.replace("- 状态：进行中", "- 状态：进行中\n- 状态：已关闭"))
        self.assert_error(self.check(), "状态")

    def test_identical_duplicate_fields_need_review(self):
        self.write(self.home, TOP.replace("- 状态：进行中", "- 状态：进行中\n- 状态：进行中"))
        self.assert_review(self.check())

    def test_unfilled_top_placeholders_are_errors(self):
        for field in ("目标与授权", "停点与证据", "下一步"):
            with self.subTest(field=field):
                lines = TOP.splitlines()
                self.write(self.home, "\n".join(
                    f"- {field}：{{{{待填写}}}}" if line.startswith(f"- {field}：") else line
                    for line in lines
                ))
                self.assert_error(self.check(), field)

    def test_unfilled_visible_table_placeholder_is_error(self):
        self.write("logs/INDEX.md", INDEX_HEADER + self.catalog_row(summary="{{交付摘要}}"))
        self.assert_error(self.check())

    def test_inline_template_examples_are_literal_in_home_index_and_status(self):
        example = "验证 `{{ user.name }}` 与 ``fmt(`{{ title }}`)`` 的渲染"
        self.write(self.home, TOP.replace("核对本次交付范围", example))
        self.write("logs/INDEX.md", INDEX_HEADER + self.catalog_row(summary=example))
        self.write("STATUS.md", "| 工作 ID | 状态 | 工作页 | 下一步 |\n"
                   "| --- | --- | --- | --- |\n" + self.activity_row().rstrip() + f" {example} |\n")
        self.assert_clean(self.check("--strict"))

    def test_inline_example_does_not_hide_unfilled_prose_placeholder(self):
        value = "验证 `{{ user.name }}`，负责人：{{负责人}}"
        self.write(self.home, TOP.replace("核对本次交付范围", value))
        self.assert_error(self.check(), "下一步 含未填写的模板占位符")

    def test_unmatched_backtick_does_not_hide_unfilled_placeholder(self):
        self.write("logs/INDEX.md", INDEX_HEADER + self.catalog_row(summary="待核对 `{{交付摘要}}"))
        self.assert_error(self.check(), "未填写的模板占位符")

    def test_placeholders_in_historical_examples_are_not_errors(self):
        self.write(self.home, TOP + "\n历史模板示例：{{下一步}}\n\n```text\n{{证据}}\n```\n")
        self.write("logs/INDEX.md", INDEX_HEADER + self.catalog_row() +
                   "\n<!--\n" + INDEX_HEADER + self.catalog_row(summary="{{交付摘要}}") + "-->\n")
        self.assert_clean(self.check())

    def test_custom_states_require_review_by_default(self):
        self.build(top=TOP.replace("状态：进行中", "状态：处理中"), state="处理中")
        self.assert_review(self.check())

    def test_strict_mode_fails_pending_review(self):
        self.build(top=TOP.replace("状态：进行中", "状态：处理中"), state="处理中")
        self.assert_review(self.check("--strict"), code=1)

    def test_strict_mode_accepts_clean_project(self):
        self.assert_clean(self.check("--strict"))

    def test_selected_goal_detects_shared_path_in_full_index(self):
        self.build(home="logs/服务/共享目标/工作.md")
        self.write("logs/INDEX.md", INDEX_HEADER + self.catalog_row() + self.catalog_row((OTHER,)))
        self.assert_error(self.check("--work", WORK))

    def test_selected_goal_does_not_parse_unrelated_home(self):
        other_home = f"logs/服务/{OTHER}/工作.md"
        path = self.write(other_home, "")
        path.write_bytes(b"\xff\xfe\xff")
        self.write("logs/INDEX.md", INDEX_HEADER + self.catalog_row() +
                   self.catalog_row((OTHER,), other_home.removeprefix("logs/")))
        self.assert_clean(self.check("--work", WORK))
        self.assert_error(self.check())

    def test_work_links_are_local_markdown_files(self):
        self.write("result.txt", "plain text")
        for target in ("https://example.invalid/work.md", "../../outside.md", "/tmp/outside.md", "../result.txt"):
            with self.subTest(target=target):
                self.write("logs/INDEX.md", INDEX_HEADER + self.catalog_row(target=target))
                self.assert_error(self.check())

    def make_symlink(self, target, name):
        try:
            (self.root / name).symlink_to(target)
        except (OSError, NotImplementedError) as exc:
            self.skipTest(f"symbolic links unavailable: {exc}")

    def test_symlink_cannot_escape_project(self):
        external = self.root.parent / "external.md"
        external.write_text(TOP, encoding="utf-8")
        self.make_symlink(external, "logs/escape.md")
        self.write("logs/INDEX.md", INDEX_HEADER + self.catalog_row(target="escape.md"))
        self.assert_error(self.check())

    def test_symlink_loop_reports_normal_error(self):
        self.make_symlink("loop.md", "logs/loop.md")
        self.write("logs/INDEX.md", INDEX_HEADER + self.catalog_row(target="loop.md"))
        self.assert_error(self.check())

    def test_bom_and_crlf_files(self):
        for name in ("logs/INDEX.md", "STATUS.md", self.home):
            path = self.root / name
            text = path.read_text(encoding="utf-8")
            path.write_bytes(b"\xef\xbb\xbf" + text.replace("\n", "\r\n").encode())
        self.assert_clean(self.check())

    def test_url_encoded_space_and_unicode_paths(self):
        self.build(home=f"logs/服务 调优/{WORK}/工作.md")
        self.write("logs/INDEX.md", INDEX_HEADER + self.catalog_row(
            target=quote(self.home.removeprefix("logs/"), safe="/") + "#进展"))
        self.write("STATUS.md", STATUS_HEADER + self.activity_row(target=quote(self.home, safe="/")))
        self.assert_clean(self.check())

    def test_angle_bracket_paths_with_spaces(self):
        self.build(home=f"logs/服务 调优/{WORK}/工作.md")
        self.write("logs/INDEX.md", INDEX_HEADER + self.catalog_row(
            target="<" + self.home.removeprefix("logs/") + ">"))
        self.write("STATUS.md", STATUS_HEADER + self.activity_row(target="<" + self.home + ">"))
        self.assert_clean(self.check())

    def test_custom_index_and_status_locations(self):
        self.write("registry/index.md", INDEX_HEADER + self.catalog_row(target="../" + self.home))
        self.write("board/current.md", STATUS_HEADER + self.activity_row(target="../" + self.home))
        (self.root / "logs/INDEX.md").unlink()
        (self.root / "STATUS.md").unlink()
        self.assert_clean(self.check("--index", "registry/index.md", "--status", "board/current.md"))

    def test_unknown_argument_returns_usage_error(self):
        result = self.check("--not-a-supported-option")
        self.assertEqual(result.returncode, 2)
        self.assertNotIn("Traceback", result.stderr)

    def test_checker_does_not_change_project_files(self):
        def snapshot():
            return {
                path.relative_to(self.root).as_posix(): path.read_bytes()
                for path in self.root.rglob("*") if path.is_file()
            }
        before = snapshot()
        self.assert_clean(self.check())
        self.assert_clean(self.check("--work", WORK))
        self.assertEqual(snapshot(), before)


if __name__ == "__main__":
    unittest.main()
