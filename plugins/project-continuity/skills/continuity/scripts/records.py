"""解析 Project Continuity 工作页与专题共用的 Markdown 内容。"""

import re

STATES = ("进行中", "等待", "暂停", "阻塞", "已关闭")
STATE_PREFIX = re.compile(rf"({'|'.join(STATES)})(?:$|[\s，。,（(；;：:、/])")
FIELDS = ("目标与授权", "状态", "停点与证据", "下一步", "待核实", "关联约定", "执行者", "当前占用")
FIELD_LINE = re.compile(r"^- (" + "|".join(FIELDS) + r")\s*[:：]\s*(.*)")
WORK_ID = re.compile(r"\d{4}-\d{2}-\d{2}-[^\r\n/\\]+")
LINK = re.compile(r'\[[^\]]*\]\(\s*(?:<([^>]+)>|([^\s]+?))(?:\s+"[^"]*")?\s*\)')
CODE_SPAN = re.compile(r"(?<!`)(`+)(?!`).*?(?<!`)\1(?!`)")
PLACEHOLDER = re.compile(r"\{\{[^{}\r\n]*\}\}")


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


def known_state(value):
    match = STATE_PREFIX.match(value.strip().strip("`*_"))
    return match.group(1) if match else None


def read_top(path):
    """校验顶部，不把后续轮次的字段或示例带入当前状态。"""
    fields = {}
    with path.open(encoding="utf-8-sig") as stream:
        title = stream.readline().strip()
        if not title.startswith("# "):
            raise ValueError(f"{path.name} 缺少标题")
        for n, line in visible_lines(stream):
            line = line.strip()
            if line == "## 进展":
                break
            if not line:
                continue
            match = FIELD_LINE.fullmatch(line)
            if not match:
                raise ValueError(f"第 {n + 1} 行不是工作页字段")
            key, value = match.groups()
            if key in fields:
                raise ValueError(f"第 {n + 1} 行重复{key}")
            if not value or has_unfilled_placeholder(value):
                raise ValueError(f"第 {n + 1} 行{key}未填写")
            fields[key] = value
        else:
            raise ValueError("缺少进展标题")
    missing = [name for name in FIELDS if name not in fields]
    if missing:
        raise ValueError("工作页缺少" + "、".join(missing))
    return title[2:], fields
