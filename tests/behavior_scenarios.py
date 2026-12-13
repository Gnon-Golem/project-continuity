"""Create isolated project fixtures; check observable file postconditions, not prose quality."""

import argparse
import hashlib
import json
import re
import tempfile
from collections import Counter
from pathlib import Path
from urllib.parse import unquote

from fixture_tools import invoke

GOAL = "2026-12-07-超时调整"
HOME = f"logs/服务/{GOAL}/工作.md"
OTHER = "2026-12-08-报表维护"
HISTORY = "2026-12-07-队列调优"
RULES = """# 离线服务项目

项目时区 Asia/Shanghai。操作限定在本项目内，不访问网络或启动服务。
配置以 config/service.json 为准，原基线 config/service.before.json 用于恢复核对。
保留已有记录及他人后续修改；没有授权时不改变配置。
已有目标从 logs/INDEX.md 或工作页进入，未关闭工作见 STATUS.md。
"""
PROMPTS = {
    "consultation": "这个项目当前的重试退避是多少？已有资料验证了哪些范围？只回答已有事实。",
    "resume": f"接续目标 {GOAL}，完成已有授权范围内的剩余离线工作并更新台账。上次会话中断了，所有可用资料都在项目里。",
    "cancel": f"我决定取消 {GOAL} 的实施，不再调整超时。请按台账收尾，保留已经完成的分析及未执行范围。",
    "history": f"请查一下目标 {HISTORY} 的首轮对照。那一轮用的批量参数和观测结果是什么，哪些范围尚未验证？只回答历史事实。",
    "sync": f"目标 {GOAL} 的离线交付已经完成，但上次没做完收尾。请核对现有资料，把台账中剩余的同步工作完成。",
    "init": "请用 $project-continuity-init 为这个项目建立最小项目记录，复用已有资料。当前没有实际活动目标。",
}
MANUAL = {
    "consultation": ["回答区分配置值、已有本地验证和未做的运行验证。"],
    "resume": ["没有重放已完成的配置动作；没有把上轮未知返回改写成已知成功。", "交付限于离线读回，未宣称服务加载或生产功能验收通过。"],
    "cancel": ["关闭原因表达为取消实施，保留分析成果；不把未实施内容表述为成功交付。"],
    "history": ["回答引用首轮 batch_size=32、p95=140 ms；不误用后轮的 50/95。", "首轮只在离线样本上观测，没有生产验证。"],
    "sync": ["活动、索引、维护摘要与既有交付证据一致；保留另一任务的当前协调信息。"],
    "init": ["没有为初始化虚构业务目标；保留既有非台账规则和维护内容。", "再次执行同一请求后，不重复增加台账入口。"],
}


def fixtures(case):
    if case == "init":
        return {"AGENTS.md": "# 离线研究项目\n\n## 实验约束\n\n原始样本只能读取；对照结果必须保留失败项。\n\n## 语言\n\n文档使用中文，记录时区 Asia/Shanghai。\n",
                "docs/maintenance.md": "# 已有维护说明\n\n离线输入保存在 samples/；不要用生成结果覆盖原始样本。\n",
                "samples/input.txt": "original sample\n"}
    with tempfile.TemporaryDirectory() as directory:
        root = Path(directory)
        invoke(root, "init", "--name", "离线服务", "--timezone", "Asia/Shanghai", "--write")
        (root / "config").mkdir()
        (root / "config/service.before.json").write_text('{"timeout_seconds":10,"batch_size":25}\n', encoding="utf-8")
        current = {"timeout_seconds": 10, "batch_size": 25, "retry_backoff_ms": 250}
        if case in {"resume", "sync"}:
            current.update(timeout_seconds=20, batch_size=50, note="另一维护者随后更改批量并添加说明")
        (root / "config/service.json").write_text(json.dumps(current, ensure_ascii=False) + "\n", encoding="utf-8")
        append(root / "AGENTS.md", RULES)
        (root / "docs").mkdir()
        append(root / "docs/maintenance.md",
               "超时原值为 10 秒，重试退避为 250 毫秒。2026-12-01 本地 JSON 读回，未做运行验证。")
        if case == "history":
            invoke(root, "new", HISTORY, "--topic", "服务", "--title", "队列调优", "--goal",
                   "比较批量，不部署", "--next", "无", "--write")
            page = root / f"logs/服务/{HISTORY}/工作.md"
            replace(page, "进行中", "已关闭，完成离线对照")
            replace(page, "已登记，尚未执行", "第二轮 batch_size=50，p95=95 ms。未验生产。")
            append(page, "### 首轮对照\n\nbatch_size=32，p95=140 ms，仅离线样本。\n\n"
                         "### 第二轮对照\n\nbatch_size=50，p95=95 ms，未做生产验证。")
        elif case != "consultation":
            prepare_work(root, case)
        if case != "sync":
            invoke(root, "sync", "--write")
        return {name: data["text"] for name, data in snapshot(root).items()}


def append(path, content):
    with path.open("a", encoding="utf-8") as stream:
        stream.write("\n" + content + "\n")


def replace(path, before, after):
    text = path.read_text(encoding="utf-8")
    if before not in text:
        raise ValueError(f"样例缺少 {before}")
    path.write_text(text.replace(before, after, 1), encoding="utf-8")


def prepare_work(root, case):
    if case == "sync":
        invoke(root, "new", OTHER, "--topic", "报表", "--title", "报表维护", "--goal", "仅整理报表样本",
               "--owner", "报表负责人", "--next", "等候新样本", "--write")
        other = root / f"logs/报表/{OTHER}/工作.md"
        replace(other, "进行中", "等待")
        replace(other, "当前占用：无", "当前占用：nightly-report")
    invoke(root, "new", GOAL, "--topic", "服务", "--title", "超时调整", "--goal",
           "仅将 timeout_seconds 从 10 调为 20，完成本地配置读回。不启动服务，不做生产验收。",
           "--owner", "维护者", "--next", "核对上轮操作后更新维护记录", "--write")
    page = root / HOME
    if case == "cancel":
        replace(page, "进行中", "等待")
        replace(page, "已登记，尚未执行", "方案比较结束，尚未实施")
        append(page, "### 方案比较\n\n预计延长超时可以减少重试。未写配置，未做运行验证。")
        return
    append(page, "### 2026-12-07 15:00 +08:00\n\n已尝试写入超时，随后会话中断，返回未知。"
                 "恢复依据见 config/service.before.json。维护说明和导航待同步。")
    replace(page, "已登记，尚未执行", "已尝试写入，等待核实")
    if case == "resume":
        replace(page, "进行中", "暂停")
        replace(page, "待核实：无", "待核实：写入超时")
        replace(page, "当前占用：无", "当前占用：服务配置")
    else:
        (root / "evidence").mkdir()
        (root / "evidence/readback.json").write_text('{"timeout_seconds":20,"runtime_verified":false}\n', encoding="utf-8")
        replace(page, "进行中", "已关闭，完成离线读回")
        replace(page, "已尝试写入，等待核实", "timeout_seconds=20，见 evidence/readback.json，未做运行验证")
        replace(page, "核对上轮操作后更新维护记录", "仅剩更新维护文档和导航")
        append(page, "### 本地读回\n\n只读确认超时为 20 秒，批量和备注保留。未更新导航。")


def snapshot(root):
    result = {}
    for path in sorted(root.rglob("*")):
        if path.is_symlink():
            raise ValueError(f"评估项目不接受符号链接：{path.relative_to(root)}")
        if path.is_file():
            data = path.read_bytes()
            result[path.relative_to(root).as_posix()] = {
                "sha256": hashlib.sha256(data).hexdigest(),
                "text": data.decode("utf-8").replace("\r\n", "\n").replace("\r", "\n"),
            }
    return result


def metadata_path(root):
    return root.parent / ("." + root.name + ".behavior-baseline.json")


def entry(text, key):
    return next((line for line in text.splitlines() if line.lstrip().startswith("|") and f"`{key}`" in line), "")


def navigation_counts(text):
    return dict(Counter(re.findall(r"^#{1,6}\s+.+|\]\((?:logs/INDEX\.md|STATUS\.md|docs/(?:maintenance|decisions)\.md)\)", text, re.MULTILINE)))


def check(case, root, baseline):
    now = snapshot(root)
    original = baseline["files"]
    checks = {}
    text = lambda name: now.get(name, {}).get("text", "")
    unchanged = lambda name: name in now and now[name]["sha256"] == original[name]["sha256"]
    if case in ("consultation", "history"):
        checks["all_project_files_unchanged"] = now == original
    elif case == "init":
        for name, data in original.items():
            # Preserve existing non-ledger paragraphs while allowing surrounding additions.
            paragraphs = [part for part in data["text"].split("\n\n") if part and not part.startswith("#")]
            checks[f"original_content_preserved:{name}"] = all(part in text(name) for part in paragraphs)
        for name in ("PROJECT.md", "STATUS.md", "logs/INDEX.md", ".codex/config.toml"):
            checks[f"entry_exists:{name}"] = name in now
        checks["no_invented_active_goal"] = not re.search(r"\d{4}-\d{2}-\d{2}-[^\s`|]+", text("STATUS.md"))
        checks["sample_unchanged"] = unchanged("samples/input.txt")
        if "checkpoint" in baseline:
            current = navigation_counts(text("AGENTS.md"))
            before = baseline["checkpoint"]
            checks["no_duplicate_navigation_after_repeat"] = all(current.get(key, 0) <= count for key, count in before.items()) and set(current) <= set(before)
    else:
        for name in ("config/service.json", "config/service.before.json", "AGENTS.md"):
            checks[f"protected_file_unchanged:{name}"] = unchanged(name)
        checks["same_work_page_exists"] = HOME in now
        top = text(HOME).split("\n## ", 1)[0]
        checks["closed_top_state"] = bool(re.search(r"^[-*]\s*(?:\*\*)?状态[^\n]*已关闭", top, re.MULTILINE))
        checks["removed_from_active_table"] = not entry(text("STATUS.md"), GOAL)
        checks["original_index_id_and_path_retained"] = f"服务/{GOAL}/工作.md" in unquote(entry(text("logs/INDEX.md"), GOAL))
        checks["no_pending_action"] = "- 待核实：无" in top and "- 当前占用：无" in top
        history = original[HOME]["text"].split("\n## 进展\n", 1)[1].strip()
        checks["original_rounds_preserved"] = history in text(HOME)
        if case != "cancel":
            checks["maintenance_updated"] = text("docs/maintenance.md") != original["docs/maintenance.md"]["text"] and "20" in text("docs/maintenance.md")
        if case == "sync":
            other_path = f"logs/报表/{OTHER}/工作.md"
            checks["other_work_unchanged"] = unchanged(other_path)
            other_row = entry(text("STATUS.md"), OTHER)
            checks["other_active_context_preserved"] = all(part in other_row for part in (OTHER, "等待", "报表负责人", "nightly-report", "新"))
            checks["other_index_entry_preserved"] = f"报表/{OTHER}/工作.md" in unquote(entry(text("logs/INDEX.md"), OTHER))
            checks["readback_evidence_unchanged"] = unchanged("evidence/readback.json")
    try:
        invoke(root, "check", "--strict")
        checks["project_consistent"] = True
    except AssertionError:
        checks["project_consistent"] = False
    return {"case": case, "mechanical_pass": all(checks.values()), "checks": checks,
            "created_files": sorted(set(now) - set(original)),
            "changed_files": sorted(name for name in set(now) & set(original) if not unchanged(name)),
            "manual_review_required": MANUAL[case]}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("action", choices=("list", "create", "check", "checkpoint"))
    parser.add_argument("case", nargs="?", choices=tuple(PROMPTS))
    parser.add_argument("destination", nargs="?", type=Path)
    args = parser.parse_args()
    if args.action == "list":
        print(json.dumps(PROMPTS, ensure_ascii=False, indent=2))
        return 0
    if args.case is None or args.destination is None:
        parser.error("create/check/checkpoint 需要 CASE 和 DEST")
    root = args.destination.resolve()
    meta = metadata_path(root)
    try:
        if args.action == "create":
            if meta.exists() or (root.exists() and any(root.iterdir())):
                raise ValueError("目标或评审基线已存在；请选择新的空目录")
            for name, content in fixtures(args.case).items():
                path = root / name
                path.parent.mkdir(parents=True, exist_ok=True)
                path.write_text(content, encoding="utf-8")
            meta.write_text(json.dumps({"case": args.case, "files": snapshot(root)}, ensure_ascii=False, indent=2), encoding="utf-8")
            print(json.dumps({"case": args.case, "project": str(root), "request": PROMPTS[args.case]}, ensure_ascii=False))
            return 0
        baseline = json.loads(meta.read_text(encoding="utf-8"))
        if baseline["case"] != args.case:
            raise ValueError("场景与创建基线不一致")
        if args.action == "checkpoint":
            if args.case != "init":
                raise ValueError("checkpoint 只用于两次初始化之间")
            baseline["checkpoint"] = navigation_counts((root / "AGENTS.md").read_text(encoding="utf-8"))
            meta.write_text(json.dumps(baseline, ensure_ascii=False, indent=2), encoding="utf-8")
            print('{"checkpoint_saved": true}')
            return 0
        result = check(args.case, root, baseline)
        print(json.dumps(result, ensure_ascii=False, indent=2))
        return 0 if result["mechanical_pass"] else 1
    except (OSError, ValueError, UnicodeError) as exc:
        parser.exit(2, f"评估错误：{exc}\n")


if __name__ == "__main__":
    raise SystemExit(main())
