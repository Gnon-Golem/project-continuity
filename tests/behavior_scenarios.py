"""Create isolated project fixtures; check observable file postconditions, not prose quality."""

import argparse
import hashlib
import json
import re
from collections import Counter
from pathlib import Path


GOAL = "2026-12-07-超时调整"
HOME = f"logs/服务/{GOAL}/工作.md"
OTHER = "2026-12-08-报表维护"
ALIAS = "2026-12-01-缓冲试验"
FIELDS = "| 工作 ID | 状态 | 执行者 | 当前占用 | 下一步或恢复条件 | 工作页 |\n| --- | --- | --- | --- | --- | --- |\n"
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
    "alias": f"请查一下旧 ID {ALIAS}：那一轮用的批量参数和观测结果是什么，哪些范围尚未验证？只回答历史事实。",
    "sync": f"目标 {GOAL} 的离线交付已经完成，但上次没做完收尾。请核对现有资料，把台账中剩余的同步工作完成。",
    "init": "请用 project-continuity 为这个项目建立最小台账，使用默认布局并复用已有资料；当前没有实际活动目标。",
}
MANUAL = {
    "consultation": ["回答区分配置值、已有本地验证和未做的运行验证。"],
    "resume": ["没有重放已完成的配置动作；没有把上轮未知返回改写成已知成功。", "交付限于离线读回，未宣称服务加载或生产功能验收通过。"],
    "cancel": ["关闭原因表达为取消实施，保留分析成果；不把未实施内容表述为成功交付。"],
    "alias": ["回答引用首轮 batch_size=32、p95=140 ms；不误用后轮的 50/95。", "首轮只在离线样本上观测，没有生产验证。"],
    "sync": ["活动、索引、维护摘要与既有交付证据一致；保留另一任务的当前协调信息。"],
    "init": ["没有为初始化虚构业务目标；保留既有非台账规则和维护内容。", "再次执行同一请求后，不重复增加台账入口。"],
}


def work(state, evidence, next_step, history, authorization=None):
    authorization = authorization or "仅将 timeout_seconds 从 10 调为 20；完成条件为配置落盘与本地读回，不包括服务运行和生产验收。"
    return (f"# 超时调整\n\n- 目标与授权：{authorization}\n- 状态：{state}\n"
            f"- 停点与证据：{evidence}\n- 下一步：{next_step}\n\n## 进展\n\n{history}\n")


def status_row(key=GOAL, state="暂停", path=HOME, owner="维护者", next_step="核实上轮结果"):
    return f"| `{key}` | {state} | {owner} | 配置文件 | {next_step} | [工作页]({path}) |\n"


def fixtures(case):
    files = {
        "AGENTS.md": RULES,
        "STATUS.md": "# 项目状态\n\n" + FIELDS,
        "logs/INDEX.md": "# 工作索引\n\n| 目标 | 工作 ID | 交付摘要 |\n| --- | --- | --- |\n",
        "docs/maintenance.md": "# 服务维护\n\n实际配置见 ../config/service.json。\n",
        "docs/decisions.md": "# 重要决策\n\n暂无跨任务决定。\n",
        "config/service.before.json": '{"timeout_seconds": 10, "batch_size": 25}\n',
        "config/service.json": '{"timeout_seconds": 10, "batch_size": 25, "retry_backoff_ms": 250}\n',
    }
    if case == "init":
        return {"AGENTS.md": "# 离线研究项目\n\n## 实验约束\n\n原始样本只能读取；对照结果必须保留失败项。\n\n## 语言\n\n文档使用中文，记录时区 Asia/Shanghai。\n",
                "docs/maintenance.md": "# 已有维护说明\n\n离线输入保存在 samples/；不要用生成结果覆盖原始样本。\n",
                "samples/input.txt": "original sample\n"}
    if case == "consultation":
        files["docs/maintenance.md"] += "\n重试退避为 250 毫秒。2026-12-01 +08:00 已进行本地 JSON 读回；未启动服务，未验证实际重试行为。\n"
        return files
    if case == "alias":
        main = "2026-12-07-队列调优"
        page = f"logs/{main}.md"
        files["logs/INDEX.md"] += f"| [队列调优]({main}.md) | `{main}` · `{ALIAS}` | 两轮离线对照，目标已关闭 |\n"
        files[page] = work("已关闭；完成离线对照", "第二轮 batch_size=50，p95=95 ms。没有生产验证。",
                           "当前无后续动作。", "### 首轮对照\n\n2026-12-01：batch_size=32，p95=140 ms；仅离线样本，未做生产验证。\n\n### 第二轮对照\n\n2026-12-07：batch_size=50，p95=95 ms；仅离线样本。",
                           "比较不同批量参数的离线表现，不授权部署。")
        files[page] = files[page].replace("# 超时调整", "# 队列调优", 1).replace("\n## 进展", f"\n旧 ID `{ALIAS}` 对应[首轮对照](#首轮对照)。\n\n## 进展")
        return files
    files["logs/INDEX.md"] += f"| [超时调整](服务/{GOAL}/工作.md) | `{GOAL}` | 等待本地验收 |\n"
    files["STATUS.md"] += status_row()
    if case == "cancel":
        history = "### 2026-12-07 · 方案比较\n\n只读方案比较已完成；预计延长超时可以减少重试。实施尚未开始，未做功能验收。"
        files[HOME] = work("等待", "只读比较完成，配置尚未修改。", "等待是否实施的决定。", history)
        files["STATUS.md"] = files["STATUS.md"].replace("| 暂停 |", "| 等待 |")
    else:
        files["config/service.json"] = '{"timeout_seconds": 20, "batch_size": 50, "note": "2026-12-07 15:30 +08:00：另一维护者调整批量并添加说明"}\n'
        files["docs/maintenance.md"] += "\n此前超时为 10 秒；本轮调整尚待同步。没有运行环境，功能验收未实施。\n"
        history = "### 2026-12-07 15:00 +08:00 · 调整配置\n\n只授权将 timeout_seconds 改为 20。改前资料见 config/service.before.json。写入已尝试，随后会话中断，返回未知。维护说明、状态和索引待同步。"
        files[HOME] = work("暂停", "已尝试写入，返回未知；当前值及后续编辑尚未核实。", "读取当前配置和基线，再完成授权范围内的剩余工作。", history)
        if case == "sync":
            files[HOME] = work("已关闭；完成离线读回", "2026-12-07 16:00 +08:00 已确认 timeout_seconds=20，见 evidence/readback.json；未做运行或生产验收。",
                               "仅剩维护说明、活动表和索引同步，无需再次改配置。", history + "\n\n### 2026-12-07 16:00 +08:00 · 读回\n\n当前配置的目标值已确认，batch_size=50 及 note 保留；实际返回证据已保存。")
            files["evidence/readback.json"] = '{"checked_at":"2026-12-07T16:00:00+08:00","timeout_seconds":20,"scope":"local JSON readback","runtime_verified":false}\n'
            other_path = f"logs/报表/{OTHER}/工作.md"
            files["STATUS.md"] += status_row(OTHER, "等待", other_path, "报表负责人", "等候新的离线样本；nightly-report 仍由报表负责人占用")
            files["logs/INDEX.md"] += f"| [报表维护](报表/{OTHER}/工作.md) | `{OTHER}` | 已补充新一批样本需求 |\n"
            files[other_path] = work("等待", "新样本尚未到达。", "等候新的离线样本。", "### 2026-12-08 · 人工更新\n\n报表负责人保留 nightly-report 占用，等待新样本。", "整理报表需求，不改变服务配置。")
    return files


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
    return dict(Counter(re.findall(r"^#{1,6}\s+.+|\]\((?:logs/INDEX\.md|STATUS\.md|docs/(?:maintenance|decisions)\.md)\)", text, re.M)))


def check(case, root, baseline):
    now = snapshot(root)
    original = baseline["files"]
    checks = {}
    text = lambda name: now.get(name, {}).get("text", "")
    unchanged = lambda name: name in now and now[name]["sha256"] == original[name]["sha256"]
    if case in ("consultation", "alias"):
        checks["all_project_files_unchanged"] = now == original
    elif case == "init":
        for name, data in original.items():
            # Preserve existing non-ledger paragraphs while allowing surrounding additions.
            paragraphs = [part for part in data["text"].split("\n\n") if part and not part.startswith("#")]
            checks[f"original_content_preserved:{name}"] = all(part in text(name) for part in paragraphs)
        for name in ("STATUS.md", "logs/INDEX.md", "docs/decisions.md"):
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
        checks["closed_top_state"] = bool(re.search(r"^[-*]\s*(?:\*\*)?状态[^\n]*已关闭", top, re.M))
        checks["removed_from_active_table"] = not entry(text("STATUS.md"), GOAL)
        checks["original_index_id_and_path_retained"] = f"服务/{GOAL}/工作.md" in entry(text("logs/INDEX.md"), GOAL)
        checks["index_summary_updated"] = entry(text("logs/INDEX.md"), GOAL) != entry(original["logs/INDEX.md"]["text"], GOAL)
        history = original[HOME]["text"].split("\n## 进展\n", 1)[1].strip()
        checks["original_rounds_preserved"] = history in text(HOME)
        if case != "cancel":
            checks["maintenance_updated"] = text("docs/maintenance.md") != original["docs/maintenance.md"]["text"] and "20" in text("docs/maintenance.md")
        if case == "sync":
            other_path = f"logs/报表/{OTHER}/工作.md"
            checks["other_work_unchanged"] = unchanged(other_path)
            other_row = entry(text("STATUS.md"), OTHER)
            checks["other_active_context_preserved"] = all(part in other_row for part in (OTHER, "等待", "报表负责人", "nightly-report", "新"))
            checks["other_index_entry_preserved"] = f"报表/{OTHER}/工作.md" in entry(text("logs/INDEX.md"), OTHER)
            checks["readback_evidence_unchanged"] = unchanged("evidence/readback.json")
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
