"""Project Continuity · 项目脉络。按项目启用，写入命令默认预览。"""

import argparse
import re
import sys
from pathlib import Path

from activation import (
    CONFIG,
    binding,
    check_entry,
    config_enabled,
    existing,
    require_enabled,
    version,
)
from ledger import (
    STATUS,
    apply_changes,
    collect,
    create_work,
    empty_assets,
    inventory,
    read_work,
    split_block,
    target,
    views,
)
from records import FIELDS, visible_lines
from understanding import (
    check_links,
    items,
    load_rules,
    related,
    selection,
)


def init(args):
    root = args.root
    if target(root, Path("PROJECT.md")).is_file():
        project_summary(root)
        require_enabled(root)
        check_entry(root)
        list(views(root, collect(root, load_rules(root))))
        print("已初始化，保留现有内容。请用 check 检查同步情况。")
        return
    if any(inventory(root)):
        raise ValueError("检测到已有工作页，请另选未占用的目录")
    if config_enabled(existing(root, CONFIG)) is False:
        raise ValueError("项目已明确禁用插件，请先核对项目配置")
    files = list(empty_assets(args.name, args.timezone))
    # Retry after interruption only when partial files still equal the initial templates.
    changes = []
    for rel, body in reversed(files):
        raw = existing(root, rel)
        if raw is not None and raw != body.encode():
            raise ValueError(f"{rel} 已有其他内容，请先合并")
        changes.append((rel, raw, body.encode()))
    apply_changes(root, changes + binding(root), args.write)


def bind(args):
    enable = args.command == "connect"
    if enable:
        list(views(args.root, collect(args.root, load_rules(args.root))))
    apply_changes(args.root, binding(args.root, enable), args.write)


def probe(args):
    print(f"Project Continuity {version()} · v1 · 项目开关已开启 · {args.root}")


def synchronize(args):
    root = args.root
    changes = []
    extra = None
    if args.command == "new":
        extra, data = create_work(args)
        changes.append((extra.rel, None, data))
    works = collect(root, load_rules(root), extra)
    changes.extend(views(root, works, extra.key if extra else None))
    apply_changes(root, changes, args.write)


def project_summary(root):
    page = target(root, Path("PROJECT.md"))
    if not page.is_file():
        raise ValueError("缺少 PROJECT.md")
    summary = {}
    with page.open(encoding="utf-8-sig") as stream:
        if stream.readline().strip() != "<!-- project-continuity:v1 -->":
            raise ValueError("PROJECT.md 未声明 Project Continuity v1，保留原项目内容")
        for n, line in visible_lines(stream):
            if line.startswith("## "):
                break
            match = re.fullmatch(r"- (项目定位|核心取舍)[：:]\s*(.+)", line)
            if match:
                if match[1] in summary:
                    raise ValueError(f"PROJECT.md:{n + 1} 重复字段 {match[1]}")
                summary[match[1]] = line
    if len(summary) != 2:
        raise ValueError("PROJECT.md 缺少项目定位或核心取舍")
    return list(summary.values())


def print_page(lines, args):
    """Restrict model-facing output, never silently omit further material."""
    if not 256 <= args.budget <= 12000 or args.page < 1:
        raise ValueError("每页正文 256 到 12000 字符，页码从 1 开始")
    pages = []
    current = ""
    for record in lines:
        if current and len(current) + 1 + len(record) > args.budget:
            pages.append(current)
            current = ""
        # Keep records together unless a single record exceeds the entire budget.
        if len(record) > args.budget:
            last = ((len(record) - 1) // args.budget) * args.budget
            pages.extend(record[i:i + args.budget] for i in range(0, last, args.budget))
            record = record[last:]
        current = f"{current}\n{record}" if current else record
    pages.append(current)
    if args.page > len(pages):
        raise ValueError("页码超出结果范围")
    if len(pages) > 1:
        print(f"部分资料，第 {args.page}/{len(pages)} 页。超长条目可能跨页，核实完整内容后再作判断。")
    print(pages[args.page - 1])
    if args.page < len(pages):
        print(f"仍有资料。按原条件接读 --page {args.page + 1}，或缩小范围。")


def context(args):
    if args.active:
        if args.work or args.topic or args.rule or args.action or args.discuss:
            raise ValueError("--active 单独使用")
        _, rows, _, _ = split_block(target(args.root, STATUS).read_bytes(), "status")
        print_page(["未关闭工作导航，执行前核对工作页和实际状态。", *rows.splitlines()], args)
        return
    root = args.root
    if not (args.work or args.rule or args.topic or args.action):
        raise ValueError("请指定 --work、--rule、--topic 或 --action")
    rules = load_rules(root)
    keys = list(args.rule)
    topics = set(args.topic)
    result = list(args.summary)
    if args.work:
        matches = list(inventory(root, args.work))
        if len(matches) != 1:
            raise ValueError(f"工作 ID {args.work} 缺失或重复")
        work = read_work(root, matches[0])
        keys.extend(work.validate(root, rules))
        fields = work.fields
        topics.add(work.topic)
        result.append(f"{work.key} → {work.rel.as_posix()}")
        state = work.state
        if state == "已关闭":
            result.append("已关闭，仅供追溯。历史引用不代表现行约定。")
        pending = fields.get("待核实", "无") != "无"
        if pending:
            result.append("上轮结果未知。先核实实际状态及后续编辑，禁止重放。")
        for field in FIELDS:
            if field == "下一步" and (pending or state == "已关闭"):
                continue
            result.append(f"- {field}：{fields[field]}")
    selected = list(selection(rules, keys, topics, args.action, args.discuss))
    result.extend(selected or ["未匹配到可用条目，请核对专题导航及动作词。"])
    result.append("候选资料不授予执行权限。按对象、范围和时点核实适用性。")
    print_page(result, args)


def impact(args):
    root = args.root
    rules = load_rules(root, for_impact=True)
    affected = related(rules, [args.id], reverse=True)
    result = []
    for key in sorted(affected):
        rule = rules[key]
        result.append(f"{key} [{rule.kind}] {rule.location}")
    for rel in sorted(inventory(root)):
        work = read_work(root, rel)
        if affected.intersection(items(work.fields["关联约定"])):
            result.append(f"{work.key} {work.state} {rel.as_posix()}")
    result.append("仅列显式依赖及关联工作。请另查未登记的方案、用法、实现和验收。")
    print_page(result, args)


def audit(args):
    root = args.root
    errors, reviews = [], []
    rules = load_rules(root)
    for r in rules.values():
        if r.kind in {"待复核", "待决"}:
            reviews.append(f"{r.key} {r.kind} {r.location}")
    works = collect(root, rules)
    for work in works:
        if work.fields["待核实"] != "无":
            reviews.append(f"{work.key} 先核实上轮动作，禁止直接重放")
    for rel, old, new in views(root, works):
        if old != new:
            errors.append(f"{rel} 未同步，核对后运行 sync")
    page = target(root, Path("PROJECT.md"))
    linked = check_links(root, page, page.read_text(encoding="utf-8-sig"))
    for topic in sorted({rule.topic for rule in rules.values()}):
        if root / "docs/topics" / f"{topic}.md" not in linked:
            reviews.append(f"请检查 PROJECT.md 是否收录专题 {topic}")
    for message in errors:
        print("错误", message, file=sys.stderr)
    for message in reviews:
        print("人工复核", message)
    print(f"核对 {len(works)} 个目标，{len(errors)} 个错误，{len(reviews)} 项需人工复核。")
    return int(bool(errors or (args.strict and reviews)))


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__, allow_abbrev=False)
    try:
        release = version()
    except (OSError, ValueError, KeyError, TypeError) as exc:
        print("错误 插件清单不可用，请重新确认当前技能路径", exc, file=sys.stderr)
        return 1
    parser.add_argument("--version", action="version", version=release)
    subs = parser.add_subparsers(required=True, dest="command")

    def command(name, fn, help_text, write=False):
        sub = subs.add_parser(name, help=help_text, allow_abbrev=False)
        sub.add_argument("root", type=Path, help="已有项目根目录")
        if name in ("context", "impact"):
            sub.add_argument("--budget", type=int, default=3200, help="每页正文字符上限")
            sub.add_argument("--page", type=int, default=1)
        if write:
            sub.add_argument("--write", action="store_true", help="实际写入，默认只预览")
        sub.set_defaults(fn=fn)
        return sub

    p = command("init", init, "在新项目建立入口", True)
    p.add_argument("--name", required=True)
    p.add_argument("--timezone", required=True)
    command("connect", bind, "为已有 v1 项目接入插件", True)
    command("disconnect", bind, "停用项目插件，保留项目资料", True)
    command("probe", probe, "只读核验本地项目入口及插件版本")
    p = command("new", synchronize, "新建工作页并同步导航", True)
    p.add_argument("id")
    for option in ("topic", "title", "goal", "next"):
        p.add_argument("--" + option, required=True)
    p.add_argument("--owner", default="未知")
    p.add_argument("--rule", action="append", default=[])
    command("sync", synchronize, "按工作页重建导航管理区", True)
    p = command("context", context, "选择适用资料")
    p.add_argument("--work")
    p.add_argument("--active", action="store_true", help="仅返回活动导航")
    for option in ("topic", "rule", "action"):
        p.add_argument("--" + option, action="append", default=[])
    p.add_argument("--discuss", action="store_true", help="允许相关、未确认的推断")
    p = command("impact", impact, "反查判断及工作页引用")
    p.add_argument("id")
    p = command("check", audit, "检查台账、专题和导航")
    p.add_argument("--strict", action="store_true", help="有人工复核项也返回 1")
    args = parser.parse_args(argv)
    try:
        args.root = args.root.resolve(strict=True)
        if not args.root.is_dir():
            raise ValueError("需要已有项目目录")
        if args.command != "init":
            if args.command not in ("connect", "disconnect"):
                require_enabled(args.root)
                check_entry(args.root)
            args.summary = project_summary(args.root)
        return args.fn(args) or 0
    except (OSError, ValueError, TypeError, RuntimeError) as exc:
        print("错误", exc, file=sys.stderr)
        return 1


if __name__ == "__main__":
    sys.exit(main())
