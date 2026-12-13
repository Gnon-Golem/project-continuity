"""Project Continuity · 项目脉络。仅 init、new、sync 支持显式 --write。"""

import argparse
import re
import sys
from pathlib import Path

from check_worklog import (
    EXTRA_FIELDS,
    TOP_FIELDS,
    check,
    home_path,
    known_state,
    read_rows,
    read_top,
    visible_lines,
)
from ledger import (
    INDEX,
    STATUS,
    apply_changes,
    collect,
    create_work,
    empty_assets,
    inventory,
    managed,
    read_work,
    target,
    views,
)
from understanding import (
    check_links,
    items,
    load_rules,
    related,
    selection,
    verify_refs,
)


def init(args):
    root = args.root
    files = list(empty_assets(args.name, args.timezone))
    if managed(root):
        for rel, _ in files:
            if not target(root, rel).is_file():
                raise ValueError(f"缺少 {rel}，请核对既有入口后恢复")
        list(views(root, collect(root, load_rules(root))))
        print("已初始化，保留现有内容。请用 check 检查同步情况。")
        return
    if any(inventory(root)):
        raise ValueError("检测到已有工作页，先核对旧布局，不自动初始化")
    apply_changes(root, [(rel, None, body.encode()) for rel, body in files], args.write)


def synchronize(args):
    root = args.root
    if not managed(root):
        raise ValueError("没有受管理的导航，沿用现有入口手工登记")
    changes = []
    extra = None
    if args.command == "new":
        extra, data = create_work(args)
        if any(extra.key in row.ids for row in read_rows(target(root, INDEX))):
            raise ValueError(f"{extra.key} 已在索引中，请先核实现有目标")
        changes.append((extra.rel, None, data))
    works = collect(root, load_rules(root), extra)
    changes.extend(views(root, works))
    apply_changes(root, changes, args.write)


def project_summary(root):
    page = target(root, Path("PROJECT.md"))
    if not page.is_file():
        if managed(root):
            raise ValueError("缺少 PROJECT.md")
        return []
    summary = {}
    with page.open(encoding="utf-8-sig") as stream:
        for n, line in visible_lines(stream):
            if line.startswith("## "):
                break
            match = re.fullmatch(r"- (项目定位|核心取舍)[：:]\s*(.+)", line)
            if match:
                if match[1] in summary:
                    raise ValueError(f"PROJECT.md:{n} 重复字段 {match[1]}")
                summary[match[1]] = line
    if managed(root) and len(summary) != 2:
        raise ValueError("PROJECT.md 缺少项目定位或核心取舍")
    return list(summary.values())


def entry(root, row):
    path = home_path(root, root / INDEX, row.link)
    if tuple(x.casefold() for x in path.relative_to(root).parts[:2]) == ("docs", "exploration"):
        raise ValueError("探索资料不能充当工作页")
    fields, errors, reviews = read_top(path)
    if errors or reviews:
        raise ValueError(f"{path.relative_to(root)} " + "、".join(errors + reviews))
    return path, fields


def context(args):
    root = args.root
    if not (args.work or args.rule or args.topic or args.action):
        raise ValueError("请指定 --work、--rule、--topic 或 --action")
    rules = load_rules(root)
    keys = list(args.rule)
    topics = set(args.topic)
    result = project_summary(root)
    if args.work:
        matches = [row for row in read_rows(target(root, INDEX)) if args.work in row.ids]
        if len(matches) != 1:
            raise ValueError(f"{args.work} 在索引中缺失或重复")
        row = matches[0]
        path, fields = entry(root, row)
        rel = path.relative_to(root)
        if managed(root):
            work = read_work(root, rel)
            if len(rel.parts) != 4 or rel.parts[0] != "logs" or rel.name != "工作.md" or work.ids != row.ids:
                raise ValueError("索引与工作页不符，请检查同步状态")
            work.validate(root, rules)
        if rel.name == "工作.md":
            topics.add(path.parent.parent.name)
        result.append(f"{row.ids[0]} → {rel.as_posix()}")
        state = known_state(fields.get("状态", ""))
        if state != "已关闭":
            keys.extend(verify_refs(rules, fields))
        else:
            result.append("已关闭，仅供追溯。历史引用不代表现行约定。")
        pending = fields.get("待核实", "无") != "无"
        if pending:
            result.append("上轮结果未知。先核实实际状态及后续编辑，禁止重放。")
        for field in TOP_FIELDS + EXTRA_FIELDS:
            if field == "下一步" and (pending or state == "已关闭"):
                continue
            if field in fields or field in TOP_FIELDS:
                result.append(f"- {field}：{fields.get(field) or '未知，回查原文'}")
    selected = list(selection(rules, keys, topics, args.action, args.discuss))
    result.extend(selected or ["未匹配到可用条目，请核对专题导航及动作词。"])
    result.append("候选资料不授予执行权限。按对象、范围和时点核实适用性。")
    print("\n".join(result))


def impact(args):
    root = args.root
    rules = load_rules(root, for_impact=True)
    affected = related(rules, [args.id], reverse=True)
    for key in sorted(affected):
        rule = rules[key]
        print(f"{key} [{rule.kind}] {rule.location}")
    for row in read_rows(target(root, INDEX)):
        path, fields = entry(root, row)
        if affected.intersection(items(fields.get("关联约定", ""))):
            print(*row.ids, fields.get("状态", "状态未知"), path.relative_to(root))
    print("仅列显式依赖及已索引工作。请另查未登记的方案、用法、实现和验收。")


def audit(args):
    root = args.root
    index = target(root, INDEX)
    errors, reviews, count = check(root, index, target(root, STATUS), None)
    try:
        rules = load_rules(root)
        for r in rules.values():
            if r.kind in {"待复核", "待决"}:
                reviews.append(f"{r.key} {r.kind} {r.location}")
        if managed(root):
            project_summary(root)
            for rel in ("AGENTS.md", "docs/maintenance.md", "docs/decisions.md"):
                if not target(root, Path(rel)).is_file():
                    errors.append("缺少 " + rel)
            works = collect(root, rules)
            for rel, old, new in views(root, works):
                if old != new:
                    errors.append(f"{rel} 未同步，核对后运行 sync")
        elif not errors:
            paths = set()
            for row in read_rows(index):
                path, fields = entry(root, row)
                paths.add(path)
                if known_state(fields.get("状态", "")) != "已关闭":
                    verify_refs(rules, fields)
            if args.inventory:
                for rel in inventory(root):
                    if (root / rel).resolve() not in paths:
                        reviews.append(f"疑似未收录工作页 {rel}")
        if rules:
            page = target(root, Path("PROJECT.md"))
            content = page.read_text(encoding="utf-8-sig") if page.is_file() else ""
            linked = check_links(root, page, content)
            for topic in sorted({rule.topic for rule in rules.values()}):
                if root / "docs/topics" / f"{topic}.md" not in linked:
                    reviews.append(f"请检查 PROJECT.md 是否收录专题 {topic}")
    except (OSError, ValueError, RuntimeError) as exc:
        errors.append(str(exc))
    for message in errors:
        print("错误", message, file=sys.stderr)
    for message in reviews:
        print("人工复核", message)
    print(f"核对 {count} 个目标，{len(errors)} 个错误，{len(reviews)} 项需人工复核。")
    return int(bool(errors or (args.strict and reviews)))


def main():
    parser = argparse.ArgumentParser(description=__doc__, allow_abbrev=False)
    subs = parser.add_subparsers(required=True, dest="command")

    def command(name, fn, help_text, write=False):
        sub = subs.add_parser(name, help=help_text, allow_abbrev=False)
        sub.add_argument("root", type=Path, help="已有项目根目录")
        if write:
            sub.add_argument("--write", action="store_true", help="实际写入，默认只预览")
        sub.set_defaults(fn=fn)
        return sub

    p = command("init", init, "在新项目建立入口", True)
    p.add_argument("--name", required=True)
    p.add_argument("--timezone", required=True)
    p = command("new", synchronize, "新建工作页并同步导航", True)
    p.add_argument("id")
    for option in ("topic", "title", "goal", "next"):
        p.add_argument("--" + option, required=True)
    p.add_argument("--owner", default="未知")
    p.add_argument("--rule", action="append", default=[])
    command("sync", synchronize, "按工作页重建导航管理区", True)
    p = command("context", context, "选择适用资料")
    p.add_argument("--work")
    for option in ("topic", "rule", "action"):
        p.add_argument("--" + option, action="append", default=[])
    p.add_argument("--discuss", action="store_true", help="允许相关、未确认的推断")
    p = command("impact", impact, "反查判断及工作页引用")
    p.add_argument("id")
    p = command("check", audit, "检查台账、专题和导航")
    p.add_argument("--strict", action="store_true", help="有人工复核项也返回 1")
    p.add_argument("--inventory", action="store_true", help="另查旧布局内未收录的标准文件名")
    args = parser.parse_args()
    try:
        args.root = args.root.resolve(strict=True)
        if not args.root.is_dir():
            raise ValueError("需要已有项目目录")
        return args.fn(args) or 0
    except (OSError, ValueError, RuntimeError) as exc:
        print("错误", exc, file=sys.stderr)
        return 1


if __name__ == "__main__":
    sys.exit(main())
