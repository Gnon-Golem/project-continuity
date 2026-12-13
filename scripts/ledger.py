"""项目脉络的工作页与可重建导航。只修改带有内容校验值的生成区。"""

import os
import re
import stat
from dataclasses import dataclass
from datetime import date
from hashlib import sha256
from pathlib import Path
from tempfile import NamedTemporaryFile
from urllib.parse import quote

from records import FIELDS, WORK_ID, has_unfilled_placeholder, known_state, read_top
from understanding import check_links, items, verify_refs

ASSETS = Path(__file__).resolve().parents[1] / "assets"
INDEX = Path("logs/INDEX.md")
STATUS = Path("STATUS.md")
VIEWS = {INDEX: "index", STATUS: "status"}


def template(name, **values):
    raw = (ASSETS / f"{name}.template.md").read_text(encoding="utf-8")
    return re.sub(r"{{([^{}]+)}}", lambda m: values[m[1]], raw)


def component(value):
    if (not re.fullmatch(r"[\w\u3400-\u9fff][\w .+()（）-]*", value)
            or value.endswith((".", " "))
            or re.fullmatch(r"CON|PRN|AUX|NUL|COM[1-9]|LPT[1-9]", value.split(".")[0].rstrip(), re.IGNORECASE)):
        raise ValueError(f"不支持的路径成分 {value!r}")
    return value


def valid_id(key):
    if not WORK_ID.fullmatch(key):
        raise ValueError(f"工作 ID 格式错误 {key}")
    date.fromisoformat(key[:10])
    component(key)
    return key


def guard_path(root, path):
    if path.is_symlink() or (os.name == "nt" and not path.resolve().is_relative_to(root)):
        raise ValueError(f"不支持符号链接或越界路径 {path.relative_to(root)}")


def target(root, relative):
    path = root
    for part in relative.parts:
        if part in ("..", ".") or Path(part).is_absolute():
            raise ValueError("仅支持项目内相对路径")
        path /= part
        guard_path(root, path)
    if not path.is_file() and path.exists():
        raise ValueError(f"目标不是普通文件 {relative}")
    return path


def text_line(value):
    if not value.strip() or value.splitlines() != [value] or has_unfilled_placeholder(value):
        raise ValueError("请提供已填写的非空单行内容")
    if "<!--" in value or "-->" in value:
        raise ValueError("输入不能包含注释边界")
    return value.strip()


def block(kind, body):
    digest = sha256(body.encode()).hexdigest()
    return f"<!-- project-continuity:v1:{kind} {digest} -->\n{body}<!-- /project-continuity:v1:{kind} -->"


def split_block(raw, kind):
    source = raw.decode("utf-8")
    start, end = f"<!-- project-continuity:v1:{kind} ", f"<!-- /project-continuity:v1:{kind} -->"
    if source.count(start) != 1 or source.count(end) != 1:
        raise ValueError(f"{kind} 没有唯一管理区，请核对导航来源")
    left, rest = source.split(start)
    if end not in rest:
        raise ValueError(f"{kind} 管理区顺序错误")
    current, right = rest.split(end)
    newline = "\r\n" if "\r\n" in current else "\n"
    normalized = current.replace("\r\n", "\n")
    body = normalized.partition("\n")[2]
    if block(kind, body) != start + normalized + end:
        raise ValueError(f"{kind} 管理区有外部编辑，请先按 ID 合并，未覆盖")
    return left, body, right, newline


def apply_changes(root, changes, write):
    """预检所有目标，逐文件替换。多写者须在外部串行，跨文件失败可重跑 sync。"""
    changes = [(rel, old, new) for rel, old, new in changes if old != new]
    for rel, old, new in changes:
        dest = target(root, rel)
        if (dest.read_bytes() if dest.exists() else None) != old:
            raise ValueError(f"{rel} 已有其他内容，请先合并")
    if not changes:
        print("已同步，无需写入。")
    for rel, old, new in changes:
        print("写入" if write else "预览", rel.as_posix())
        if not write:
            continue
        dest = target(root, rel)
        dest.parent.mkdir(parents=True, exist_ok=True)
        if old is None:
            with dest.open("xb") as stream:
                stream.write(new)
            continue
        pending = None
        try:
            with NamedTemporaryFile(dir=dest.parent, delete=False) as tmp:
                pending = Path(tmp.name)
                tmp.write(new)
            os.chmod(pending, stat.S_IMODE(dest.stat().st_mode))
            if target(root, rel).read_bytes() != old:
                raise ValueError(f"{rel} 同步期间已变化，停止并重读")
            os.replace(pending, dest)
        finally:
            if pending:
                pending.unlink(missing_ok=True)


def empty_assets(name, zone):
    common = {"项目名称": text_line(name)}
    yield Path("AGENTS.md"), template("AGENTS", **common, 时区=text_line(zone))
    yield Path("PROJECT.md"), template("PROJECT", **common, 项目定位="待对齐", 核心取舍="待对齐")
    yield Path("docs/maintenance.md"), template("maintenance-index", **common)
    yield Path("docs/decisions.md"), template("decisions", **common)
    for rel, kind in VIEWS.items():
        intro, table = view_template(kind, name)
        yield rel, intro + block(kind, table) + "\n"


def view_template(kind, name=""):
    header = template("STATUS" if kind == "status" else "index", 项目名称=name)
    intro, table = header.rsplit("\n\n", 1)
    return intro + "\n\n", table


@dataclass
class Work:
    rel: Path
    title: str
    fields: dict

    @property
    def key(self):
        return self.rel.parent.name

    @property
    def topic(self):
        return self.rel.parent.parent.name

    @property
    def state(self):
        return known_state(self.fields["状态"])

    def validate(self, root, rules):
        for name in FIELDS:
            text_line(self.fields.get(name, ""))
        text_line(self.title)
        component(self.topic)
        if self.fields["关联约定"] != "无" and not items(self.fields["关联约定"]):
            raise ValueError("关联约定列表为空，请写无")
        valid_id(self.key)
        if not self.state:
            raise ValueError("状态无法识别")
        if self.state == "已关闭":
            if self.fields["状态"].strip("`*_。 ") == "已关闭":
                raise ValueError("缺少关闭结果")
            if self.fields["待核实"] != "无" or self.fields["当前占用"] != "无":
                raise ValueError("仍有待核实动作或未释放的占用")
            # 已关闭工作的原始引用允许指向退役约定。
            for key in items(self.fields["关联约定"]):
                if key not in rules:
                    raise ValueError(f"缺失历史约定 {key}")
        check_links(root, root / self.rel, self.fields["停点与证据"])
        return () if self.state == "已关闭" else verify_refs(rules, self.fields)


def read_work(root, rel):
    # rel 仅来自 inventory，目录和工作页已逐级排除符号链接。
    path = root / rel
    try:
        title, fields = read_top(path)
    except ValueError as exc:
        raise ValueError(f"{rel}：{exc}") from exc
    return Work(rel, title, fields)


def inventory(root, selected=None):
    """只查主题和目标两层。已知 ID 时按主题直接找该工作页。"""
    logs = root / "logs"
    guard_path(root, logs)
    if not logs.exists():
        return
    if selected is not None:
        valid_id(selected)
    for topic in logs.iterdir():
        if not topic.is_dir() or topic.name.startswith("."):
            continue
        guard_path(root, topic)
        goals = [topic / selected] if selected else topic.iterdir()
        for goal in goals:
            if not goal.is_dir():
                continue
            guard_path(root, goal)
            path = goal / "工作.md"
            if path.is_symlink():
                raise ValueError(f"工作页不能使用符号链接 {path.relative_to(root)}")
            if path.is_file():
                yield path.relative_to(root)
            elif WORK_ID.fullmatch(goal.name):
                raise ValueError(f"缺少工作页 {path.relative_to(root)}")


def collect(root, rules, extra=None):
    works = [read_work(root, rel) for rel in inventory(root)]
    if extra:
        works.append(extra)
    seen = {}
    for work in works:
        try:
            work.validate(root, rules)
        except ValueError as exc:
            raise ValueError(f"{work.rel}：{exc}") from exc
        if work.key in seen:
            raise ValueError(f"{work.key} 重复，请核对 {seen[work.key]} 和 {work.rel}")
        seen[work.key] = work.rel
    return sorted(works, key=lambda w: w.rel.as_posix())


def cell(text):
    return text.replace("|", "&#124;").replace("[", "&#91;").replace("]", "&#93;")


def render(works, kind):
    _, header = view_template(kind)
    lines = []
    topic = None
    if kind == "status" or not works:
        lines.append(header.rstrip())
    for w in works:
        if kind == "status" and w.state == "已关闭":
            continue
        path = quote(w.rel.as_posix(), safe="/-._")
        f = w.fields
        if kind == "index":
            if topic != w.topic:
                if lines:
                    lines.append("")
                topic = w.topic
                lines += ["## " + topic, "", header.rstrip()]
            lines.append(f"| [{cell(w.title)}]({path.removeprefix('logs/')}) | `{w.key}` |")
        else:
            # 工作页内的相对链接不能原样搬进状态表。
            step = f["下一步"] if f["待核实"] == "无" else "先核实上轮动作，见工作页"
            step = re.sub(r"\[([^\]]*)\]\([^)]+\)", r"\1", step)
            lines.append(f"| `{w.key}` | {w.state} | {cell(f['执行者'])} | {cell(f['当前占用'])} "
                         f"| {cell(step)} | [工作页]({path}) |")
    return "\n".join(lines) + "\n"


def views(root, works, new_key=None):
    """每张导航只读取一次。由原始字节生成差异，写入前另行比对。"""
    for rel, kind in VIEWS.items():
        raw = target(root, rel).read_bytes()
        left, previous, right, newline = split_block(raw, kind)
        if rel == INDEX:
            tracked = set(re.findall(r"^.*\| `([^`]+)` \|$", previous, re.MULTILINE))
            if new_key in tracked:
                raise ValueError(f"{new_key} 已在索引中，请先核实现有目标")
            missing = tracked.difference(w.key for w in works)
            if missing:
                raise ValueError("工作页丢失，拒绝移除 " + "、".join(sorted(missing)))
        content = render(works, kind)
        updated = left + block(kind, content).replace("\n", newline) + right
        yield rel, raw, updated.encode()


def create_work(args):
    if any(not re.fullmatch(r"R-[\w-]+", key) for key in args.rule):
        raise ValueError("每个 --rule 指定一个约定 ID")
    rel = Path("logs", component(args.topic), valid_id(args.id), "工作.md")
    fields = {
        "目标与授权": text_line(args.goal), "状态": "进行中", "停点与证据": "已登记，尚未执行",
        "下一步": text_line(args.next), "待核实": "无", "关联约定": "、".join(args.rule) or "无",
        "执行者": text_line(args.owner), "当前占用": "无",
    }
    work = Work(rel, text_line(args.title), fields)
    body = template("work-log", **fields, 工作名称=work.title, 进展="目标已登记。")
    return work, body.encode()
