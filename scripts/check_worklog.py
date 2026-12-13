"""只读核对 Markdown 台账的索引、活动表和任务首页。"""

import argparse
import re
import sys
from collections import Counter, defaultdict
from dataclasses import dataclass
from pathlib import Path
from urllib.parse import unquote

STATES = ("进行中", "等待", "暂停", "阻塞", "已关闭")
STATE_PREFIX = re.compile(rf"({'|'.join(STATES)})(?:$|[\s，。,（(；;：:、/])")
TOP_FIELDS = ("目标与授权", "状态", "停点与证据", "下一步")
EXTRA_FIELDS = ("待核实", "关联约定", "执行者", "当前占用", "旧 ID")
FIELD_LINE = re.compile(r"^[-*]\s*(" + "|".join(
    ("状态与最后确认停点",) + TOP_FIELDS + EXTRA_FIELDS
) + r")\s*(?:[:：]|为)\s*(.*)")
LINK_COLUMNS = ("工作页", "日志", "原日志", "工作记录", "目标")
WORK_ID = re.compile(r"\d{4}-\d{2}-\d{2}-[^\r\n/\\]+")
LINK = re.compile(r'\[[^\]]*\]\(\s*(?:<([^>]+)>|([^\s]+?))(?:\s+"[^"]*")?\s*\)')
SEPARATOR = re.compile(r":?-{3,}:?")
CODE_SPAN = re.compile(r"(?<!`)(`+)(?!`).*?(?<!`)\1(?!`)")
PLACEHOLDER = re.compile(r"\{\{[^{}\r\n]*\}\}")


@dataclass(frozen=True)
class Row:
    line: int
    ids: tuple[str, ...]
    link: str
    state: str
    unfilled: bool = False
    empty: tuple[str, ...] = ()


def local_path(root, base, name):
    if not name or re.match(r"(?:[A-Za-z][\w+.-]*:|[/\\])", name):
        raise ValueError(f"需要项目内的相对路径：{name!r}")
    try:
        path = (base / name).resolve()
    except RuntimeError as exc:
        raise ValueError(f"无法解析路径（可能存在循环符号链接）：{name}") from exc
    if not path.is_relative_to(root):
        raise ValueError(f"路径越出项目：{name}")
    return path


def home_path(root, source, cell):
    match = LINK.fullmatch(cell)
    if not match:
        raise ValueError(f"工作页列需要一个 Markdown 链接：{cell!r}")
    target = unquote(re.split(r"[?#]", match.group(1) or match.group(2), maxsplit=1)[0])
    path = local_path(root, source.parent, target)
    if path.suffix.lower() != ".md" or not path.is_file():
        raise ValueError(f"找不到 Markdown 工作页：{target}")
    return path


def table_cells(line):
    if "|" not in line:
        return []
    body = line.strip().removeprefix("|").removesuffix("|")
    return [part.strip() for part in re.split(r"(?<!\\)\|", body)]


def visible_lines(lines):
    """忽略围栏和 HTML 注释，保留行号；行内代码中的注释标记按原文处理。"""
    fence = ""
    comment = False
    for number, raw in enumerate(lines, 1):
        line = raw.rstrip("\r\n")
        if fence:
            if re.fullmatch(r" {0,3}" + re.escape(fence[0]) +
                            "{" + str(len(fence)) + r",}[ \t]*", line):
                fence = ""
            yield number, ""
            continue
        marker = re.match(r" {0,3}(`{3,}|~{3,})(.*)", line) if not comment else None
        if marker and not (marker[1][0] == "`" and "`" in marker[2]):
            fence = marker[1]
            yield number, ""
            continue
        parts = []
        pos = 0
        while pos < len(line):
            if comment:
                end = line.find("-->", pos)
                if end < 0:
                    break
                comment = False
                pos = end + 3
                continue
            token = re.search(r"<!--|`+", line[pos:])
            if not token:
                parts.append(line[pos:])
                break
            start = pos + token.start()
            parts.append(line[pos:start])
            pos += token.end()
            if token.group() == "<!--":
                comment = True
            else:
                closing = re.search(r"(?<!`)" + token.group() + r"(?!`)", line[pos:])
                end = pos + closing.end() if closing else pos
                parts.append(line[start:end])
                pos = end
        yield number, "".join(parts)


def has_unfilled_placeholder(value):
    # 只忽略成对、等长反引号包围的示例，保留同一字段其余文字的检查。
    return "{{" in value and PLACEHOLDER.search(CODE_SPAN.sub(" ", value)) is not None


def read_rows(path, active=False):
    lines = list(visible_lines(path.read_text(encoding="utf-8-sig").splitlines()))
    rows = []
    columns = None
    found = False
    for n, (number, line) in enumerate(lines):
        cells = table_cells(line)
        if not cells:
            columns = None
            continue
        divider = table_cells(lines[n + 1][1]) if n + 1 < len(lines) else []
        if len(divider) == len(cells) and all(SEPARATOR.fullmatch(c) for c in divider):
            columns = None
            names = [re.sub(r"[\s`*]", "", c).lower() for c in cells]
            id_col = next((i for i, c in enumerate(names) if c in ("id", "工作id", "主工作id")), None)
            link_col = next((names.index(c) for c in LINK_COLUMNS if c in names), None)
            if id_col is not None and link_col is not None and (not active or "状态" in names):
                coordination = {name: names.index(name) for name in
                                ("执行者", "负责人", "当前占用", "下一步或恢复条件", "下一步")
                                if active and name in names}
                columns = (id_col, link_col, names.index("状态") if active else None, coordination)
                found = True
            continue
        if columns is None or all(SEPARATOR.fullmatch(c) for c in cells):
            continue
        id_col, link_col, state_col, coordination = columns
        # 补齐缺失的末列，后续诊断仍能指向原表格行。
        cells.extend([""] * (max(id_col, link_col, state_col or 0) + 1 - len(cells)))
        tokens = re.findall(r"`([^`]+)`|([^`·、,，;；]+)", cells[id_col])
        ids = tuple(value for quoted, plain in tokens if (value := (quoted or plain).strip()))
        empty = tuple(name for name, col in coordination.items() if col >= len(cells) or not cells[col])
        rows.append(Row(number, ids, cells[link_col], cells[state_col] if active else "",
                        any(has_unfilled_placeholder(cell) for cell in cells), empty))
    if not found:
        required = "工作 ID、状态和工作页" if active else "工作 ID 和工作页"
        raise ValueError(f"找不到含{required}列的 Markdown 表格")
    return rows


def known_state(value):
    match = STATE_PREFIX.match(value.strip().strip("`*_"))
    return match.group(1) if match else None


def read_top(path):
    fields = {}
    positions = {}
    errors = []
    reviews = []
    with path.open(encoding="utf-8-sig") as stream:
        for number, line in visible_lines(stream):
            line = line.strip().replace("**", "")
            if re.match(r"^#{1,6}\s", line):
                if line.startswith("# ") or line in ("## 最小续接资料", "## 续接摘要", "## 当前续接资料"):
                    continue
                break
            field = FIELD_LINE.match(line)
            if field:
                key, value = field.groups()
                key = "状态" if key.startswith("状态") else key
                if key in EXTRA_FIELDS and not value:
                    errors.append(f"第 {number} 行 {key} 为空")
                if has_unfilled_placeholder(value):
                    errors.append(f"第 {number} 行 {key} 含未填写的模板占位符")
                if key in fields:
                    message = f"第 {number} 行重复{key}（首次在第 {positions[key]} 行）"
                    (reviews if value == fields[key] else errors).append(message)
                else:
                    fields[key] = value
                    positions[key] = number
    return fields, errors, reviews


def check(root, index, status, selected):
    errors = []
    reviews = []
    tables = []
    for source, active in ((index, False), (status, True)):
        try:
            tables.append(read_rows(source, active))
        except (OSError, UnicodeError, ValueError) as exc:
            errors.append(f"{source.relative_to(root)}：{exc}")
    if errors:
        return errors, reviews, 0
    catalog, activity = tables
    goals = [r for r in catalog if selected is None or selected in r.ids]
    if selected and not goals:
        errors.append(f"{index.relative_to(root)}：找不到工作 ID {selected}")
    scope = {key for row in goals for key in row.ids}
    occurrences = Counter(key for row in catalog for key in row.ids)
    paths = {}
    path_errors = {}
    owners = defaultdict(list)
    # 只解析全索引的链接；局部检查也能发现路径冲突，不读取无关首页。
    for row in catalog:
        try:
            path = home_path(root, index, row.link)
            paths[row.line] = path
            owners[path].append(row)
        except (OSError, UnicodeError, ValueError) as exc:
            path_errors[row.line] = str(exc)
    home_states = {}
    working = set()
    for row in goals:
        at = f"{index.relative_to(root)}:{row.line}"
        if row.unfilled:
            errors.append(f"{at} 含未填写的模板占位符")
        if not row.ids:
            errors.append(f"{at} 缺少工作 ID")
            continue
        key = row.ids[0]
        for alias in row.ids:
            if not WORK_ID.fullmatch(alias):
                errors.append(f"{at} 工作 ID 格式错误：{alias}")
            if occurrences[alias] > 1:
                errors.append(f"{at} 重复 ID {alias}")
        try:
            if row.line in path_errors:
                raise ValueError(path_errors[row.line])
            path = paths[row.line]
            for file_id in dict.fromkeys((path.stem, path.parent.name)):
                if WORK_ID.fullmatch(file_id) and file_id not in row.ids:
                    errors.append(f"{at} 工作页的 ID {file_id} 与索引不一致")
            others = [str(other.line) for other in owners[path] if other.line != row.line]
            if others:
                errors.append(f"{at} 与索引第 {', '.join(others)} 行共用工作页，应核对是否为同一目标")
            fields, top_errors, top_reviews = read_top(path)
            where = path.relative_to(root)
            errors.extend(f"{where}：{message}" for message in top_errors)
            reviews.extend(f"{where}：{message}" for message in top_reviews)
            if selected:
                print(f"{key} → {where.as_posix()}")
            canonical = path.name == "工作.md" or "目标与授权" in fields
            missing = [name for name in TOP_FIELDS if not fields.get(name)]
            if canonical:
                errors.extend(f"{where}：顶部缺少{name}" for name in missing)
            elif missing:
                reviews.append(f"{where}：旧格式未完整检查续接资料，缺少{'、'.join(missing)}")
            state = known_state(fields.get("状态", ""))
            if fields.get("状态", "").strip("`*_。 ") == "已关闭":
                reviews.append(f"{where}：请注明关闭结果（完成、取消、被替代等）")
            if fields.get("待核实", "无") != "无":
                if state == "已关闭":
                    errors.append(f"{where}：仍有待核实动作，不能关闭")
                else:
                    reviews.append(f"{where}：先核实上轮动作，禁止直接重放")
            if state is None:
                reviews.append(f"{where}：请人工核对顶部状态和活动登记")
            home_states[key] = (path, state)
        except (OSError, UnicodeError, ValueError) as exc:
            errors.append(f"{at} {key}：{exc}")

    for row in activity:
        if selected and not scope.intersection(row.ids):
            continue
        at = f"{status.relative_to(root)}:{row.line}"
        if row.empty:
            errors.append(f"{at} 活动表缺少{'、'.join(row.empty)}")
        if row.unfilled:
            errors.append(f"{at} 含未填写的模板占位符")
        if len(row.ids) != 1:
            errors.append(f"{at} 活动项应登记一个主工作 ID")
            continue
        key = row.ids[0]
        if key not in home_states:
            errors.append(f"{at} {key} 没有对应主 ID 的有效索引入口")
            continue
        if key in working:
            errors.append(f"{at} 重复活动项 {key}")
        working.add(key)
        path, state = home_states[key]
        try:
            if home_path(root, status, row.link) != path:
                errors.append(f"{at} {key} 的工作页与索引不一致")
        except (OSError, UnicodeError, ValueError) as exc:
            errors.append(f"{at} {key}：{exc}")
        current = known_state(row.state)
        if "已关闭" in (state, current):
            errors.append(f"{at} 已关闭的 {key} 仍在活动表")
        elif current is None:
            reviews.append(f"{at} {key}：请人工核对活动状态 {row.state!r}")
        elif state and state != current:
            errors.append(f"{at} {key} 活动状态 {current} 与工作页 {state} 不一致")
    for key, (path, state) in home_states.items():
        if state and state != "已关闭" and key not in working:
            errors.append(f"{path.relative_to(root)}：{key} 为{state}，活动表缺少该目标")
    return errors, reviews, len(goals)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("project", type=Path, help="项目根目录")
    parser.add_argument("--work", help="仅检查指定的主 ID 或旧 ID")
    parser.add_argument("--index", default="logs/INDEX.md", help="项目内的历史索引")
    parser.add_argument("--status", default="STATUS.md", help="项目内的活动表")
    parser.add_argument("--strict", action="store_true", help="有人工复核项时也返回 1")
    args = parser.parse_args()
    try:
        root = args.project.resolve()
        errors, reviews, count = check(root, local_path(root, root, args.index),
                                      local_path(root, root, args.status), args.work)
    except (OSError, ValueError, RuntimeError) as exc:
        errors, reviews, count = [str(exc)], [], 0
    for message in errors:
        print("错误", message, file=sys.stderr)
    for message in reviews:
        print("人工复核", message)
    if args.work:
        print("范围：仅检查选中目标及其全索引 ID/路径冲突，未读取其他目标正文。")
    print(f"核对 {count} 个目标，{len(errors)} 个错误，{len(reviews)} 项需人工复核。")
    return 1 if errors or (args.strict and reviews) else 0


if __name__ == "__main__":
    sys.exit(main())
