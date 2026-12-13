"""Project Continuity v1 的字段、作用域与导航边界。"""

import tempfile
import unittest
from pathlib import Path

from fixture_tools import invoke

KEY = "2026-03-01-编辑条目"
HOME = f"logs/编辑操作/{KEY}/工作.md"
INDEX = "logs/INDEX.md"
STATUS = "STATUS.md"


class RecordTests(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.root = Path(temporary.name)
        invoke(self.root, "init", "--name", "测试", "--timezone", "Asia/Shanghai", "--write")
        invoke(self.root, "new", KEY, "--topic", "编辑操作", "--title", "条目编辑", "--goal", "验证样例",
               "--next", "核实输入", "--write")
        self.home = self.root / HOME
        self.raw = self.home.read_text(encoding="utf-8")

    def audit(self, code=0):
        return invoke(self.root, "check", "--strict", code=code)

    def test_missing_each_required_field(self):
        for line in self.raw.splitlines():
            if line.startswith("- "):
                field = line[2:].split("：")[0]
                with self.subTest(field=field):
                    self.home.write_text(self.raw.replace(line, ""), encoding="utf-8")
                    self.assertIn(field, self.audit(1))

    def test_unknown_empty_and_duplicate_fields(self):
        for line in ("- 状态：进行中", "- 状态：暂停", "- 未知：其他", "- 关联约定：", "- 当前占用："):
            with self.subTest(line=line):
                self.home.write_text(self.raw.replace("## 进展", line + "\n## 进展"), encoding="utf-8")
                self.audit(1)

    def test_invalid_title_or_body_boundary(self):
        for sample in (self.raw[2:], self.raw.replace("## 进展", "## 其他")):
            self.home.write_text(sample, encoding="utf-8")
            self.audit(1)

    def test_history_never_overrides_header(self):
        self.home.write_text(self.raw + "\n- 状态：已关闭\n- 目标与授权：{{变更}}\n", encoding="utf-8")
        self.audit()
        self.assertNotIn("已关闭", invoke(self.root, "context", "--work", KEY))

    def test_commented_out_fields_are_missing(self):
        self.home.write_text(self.raw.replace("- 状态：进行中", "<!-- - 状态：进行中 -->"), encoding="utf-8")
        self.assertIn("缺少状态", self.audit(1))

    def test_fences_and_comments_do_not_produce_fields(self):
        for start, end in (("```md", "```"), ("~~~", "~~~"), ("<!--", "-->"), ("``` <!--", "```")):
            with self.subTest(start=start):
                block = f"{start}\n- 状态：阻塞\n## 进展\n{end}\n"
                self.home.write_text(self.raw.replace("- 状态：", block + "- 状态："), encoding="utf-8")
                self.audit()

    def test_inline_comments_and_markdown_examples(self):
        sample = self.raw.replace("验证样例", "演示 ``{{name}}`` 示例").replace("进行中", "进行中 <!-- 注释 -->")
        self.home.write_text(sample, encoding="utf-8")
        self.audit()

    def test_unfilled_prose_is_not_hidden_by_inline_code(self):
        for value in ("{{缺失}}", "`{{示例}}` 和 {{缺失}}", "`未结束 {{缺失}}"):
            self.home.write_text(self.raw.replace("验证样例", value), encoding="utf-8")
            self.assertIn("未填写", self.audit(1))

    def test_utf8_bom_and_crlf(self):
        self.home.write_bytes(self.raw.replace("\n", "\r\n").encode("utf-8-sig"))
        self.audit()

    def test_bad_state_is_not_used_to_generate_status(self):
        self.home.write_text(self.raw.replace("进行中", "进行中断"), encoding="utf-8")
        self.assertIn("状态无法识别", self.audit(1))
        invoke(self.root, "sync", "--write", code=1)

    def test_unknown_id_rejected(self):
        invoke(self.root, "context", "--work", "2026-04-01-不存在", code=1)

    def test_missing_generated_views_are_not_silently_replaced(self):
        for name in (INDEX, STATUS):
            path = self.root / name
            data = path.read_bytes()
            path.unlink()
            self.audit(1)
            invoke(self.root, "sync", "--write", code=1)
            self.assertFalse(path.exists())
            path.write_bytes(data)

    def test_missing_project_entries_are_reported(self):
        for name in ("AGENTS.md", "PROJECT.md", "docs/maintenance.md", "docs/decisions.md"):
            path = self.root / name
            data = path.read_bytes()
            path.unlink()
            self.assertIn(name, self.audit(1))
            path.write_bytes(data)

    def test_outside_tables_do_not_change_project_state(self):
        for name in (INDEX, STATUS):
            path = self.root / name
            data = path.read_bytes() + b"\n| ID | link |\n| --- | --- |\n| x | [a](missing.md) |\n"
            path.write_bytes(data)
            self.audit()
            invoke(self.root, "sync", "--write")
            self.assertEqual(data, path.read_bytes())

    def test_duplicate_and_damaged_management_sections(self):
        p = self.root / INDEX
        original = p.read_bytes()
        for contents in (original * 2, original.replace(b"v1:", b"v8:"), original[:-10], original + original[80:]):
            p.write_bytes(contents)
            self.audit(1)
            invoke(self.root, "sync", "--write", code=1)
            self.assertEqual(contents, p.read_bytes())

    def test_evidence_files_must_stay_within_project(self):
        logs = self.root / "logs"
        for link in ("../../../../out.md", "/private/missing", "file:///tmp/private", "missing.json"):
            self.home.write_text(self.raw.replace("已登记，尚未执行", f"[证据]({link})"), encoding="utf-8")
            self.audit(1)
        (logs / "结果 样本.json").write_text("{}", encoding="utf-8")
        for link in ("../../结果%20样本.json", "<../../结果 样本.json>"):
            self.home.write_text(self.raw.replace("已登记，尚未执行", f"[读回]({link})"), encoding="utf-8")
            self.audit()

    def test_attachment_tree_is_outside_inventory(self):
        material = self.home.parent / "资料/离线样本/工作.md"
        material.parent.mkdir(parents=True)
        material.write_bytes(b"\xff")
        self.audit()

    def test_directory_symlinks_cannot_read_other_projects(self):
        original = self.home.parent
        moved = self.root / "copy"
        original.rename(moved)
        try:
            original.symlink_to(moved, target_is_directory=True)
        except (OSError, NotImplementedError):
            self.skipTest("directory symlink unavailable")
        self.audit(1)
        invoke(self.root, "context", "--work", KEY, code=1)


if __name__ == "__main__":
    unittest.main()
