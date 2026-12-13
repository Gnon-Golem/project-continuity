"""新版台账的标准布局与可重建导航。只修改带有内容校验值的生成区。"""

import os
import re
import stat
from dataclasses import dataclass
from datetime import date
from hashlib import sha256
from pathlib import Path
from tempfile import NamedTemporaryFile
from urllib.parse import quote

from check_worklog import (
    EXTRA_FIELDS,
    TOP_FIELDS,
    WORK_ID,
    has_unfilled_placeholder,
    known_state,
    read_rows,
    read_top,
)
from understanding import check_links, items, verify_refs

ASSETS = Path(__file__).resolve().parents[1] / "assets"
INDEX = Path("logs/INDEX.md")
STATUS = Path("STATUS.md")
VIEWS = {INDEX: "index", STATUS: "status"}


def template(name, **values):
    raw = (ASSETS / f"{name}.template.md").read_text(encoding="utf-8")
    return re.sub(r"{{([^{}]+)}}", lambda m: values[m[1]], raw)


def component(value):
    # 限制自动创建的名字。旧路径继续使用原检查器的兼容规则。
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


def target(root, relative):
    path = root
    for part in relative.parts:
        if part in ("..", ".") or Path(part).is_absolute():
            raise ValueError("仅支持项目内相对路径")
        path /= part
        if path.is_symlink() or not path.resolve().is_relative_to(root):
            raise ValueError(f"写入路径存在符号链接或越界 {relative}")
    if path.exists() and not path.is_file():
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
    return f"<!-- worklog:{kind} {digest} -->\n{body}<!-- /worklog:{kind} -->"


def replace_block(raw, kind, body):
    source = raw.decode("utf-8")
    start, end = f"<!-- worklog:{kind} ", f"<!-- /worklog:{kind} -->"
    if source.count(start) != 1 or source.count(end) != 1:
        raise ValueError(f"{kind} 没有唯一管理区，保留旧布局，请人工合并")
    left, rest = source.split(start)
    if end not in rest:
        raise ValueError(f"{kind} 管理区顺序错误")
    current, right = rest.split(end)
    newline = "\r\n" if "\r\n" in current else "\n"
    normalized = current.replace("\r\n", "\n")
    if block(kind, normalized.partition("\n")[2]) != start + normalized + end:
        raise ValueError(f"{kind} 管理区有外部编辑，请先按 ID 合并，未覆盖")
    return (left + block(kind, body).replace("\n", newline) + right).encode()


def managed(root):
    flags = []
    for rel, kind in VIEWS.items():
        path = target(root, rel)
        flags.append(path.is_file() and f"<!-- worklog:{kind} ".encode() in path.read_bytes())
    if any(flags) and not all(flags):
        raise ValueError("索引或状态管理区缺失，先恢复原文件")
    return all(flags)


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
    yield Path("AGENTS.md"), template(
        "AGENTS", **common, 项目规则=f"记录时区为 {text_line(zone)}。项目职责和操作边界沿用当前有效指令。",
        工作路径说明="按 `logs/<主题>/<工作ID>/工作.md` 保存。",
        同步说明="本项目使用 `$project-continuity`（项目脉络）维护导航。工作页顶部另写 `- 待核实：`、`- 关联约定：`、"
             "`- 执行者：`、`- 当前占用：`、`- 旧 ID：`，空项填「无」，负责人不明填「未知」。"
             "用已安装技能的 `scripts/continuity.py new` 建页，改工作页后执行 `sync` 预览，"
             "核对后 `sync --write`，再 `check --strict`。不要手改导航生成区。"
             "脚本不可用时保留原页和待同步项，先核对实际工作，不能以摘要判断已同步。")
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
    def ids(self):
        return (self.key,) + items(self.fields["旧 ID"])

    @property
    def state(self):
        return known_state(self.fields["状态"])

    def validate(self, root, rules):
        for name in TOP_FIELDS + EXTRA_FIELDS:
            text_line(self.fields.get(name, ""))
        text_line(self.title)
        component(self.topic)
        if self.topic in {"资料", "原记录"}:
            raise ValueError("保留目录名不能用作主题")
        for name in ("关联约定", "旧 ID"):
            value = self.fields[name]
            if value != "无" and not items(value):
                raise ValueError(f"{name} 列表为空，请写无")
        for key in self.ids:
            valid_id(key)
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
        else:
            verify_refs(rules, self.fields)
        check_links(root, root / self.rel, self.fields["停点与证据"])


def read_work(root, rel):
    path = target(root, rel)
    with path.open(encoding="utf-8-sig") as f:
        heading = f.readline().strip()
    if not heading.startswith("# "):
        raise ValueError(f"{rel} 缺少标题")
    fields, errors, reviews = read_top(path)
    if errors or reviews:
        raise ValueError(f"{rel} " + "、".join(errors + reviews))
    return Work(rel, heading[2:], fields)


def inventory(root):
    """只扫描日志命名约定，跳过附件、旧原文和目录链接。"""
    folder = root / "logs"
    if folder.is_symlink():
        raise ValueError("日志目录是符号链接")
    if not folder.exists():
        return
    for path, dirs, files in os.walk(folder, onerror=raise_walk_error):
        base = Path(path)
        dirs[:] = sorted(d for d in dirs if d not in {"原记录", "资料", ".git"}
                         and not (base / d).is_symlink())
        for name in sorted(files):
            if name == "工作.md" or (name.endswith(".md") and WORK_ID.fullmatch(name[:-3])):
                yield (base / name).relative_to(root)


def raise_walk_error(error):
    raise error


def collect(root, rules, extra=None):
    works = []
    seen = {}
    for rel in inventory(root):
        if len(rel.parts) != 4 or rel.name != "工作.md":
            raise ValueError(f"{rel} 非标准布局，不自动接管")
        works.append(read_work(root, rel))
    if extra:
        works.append(extra)
    for work in works:
        try:
            work.validate(root, rules)
        except ValueError as exc:
            raise ValueError(f"{work.rel}：{exc}") from exc
        for key in work.ids:
            if key in seen:
                raise ValueError(f"{key} 重复，请核对 {seen[key]} 和 {work.rel}")
            seen[key] = work.rel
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
        path = quote(w.rel.as_posix(), safe="/-._")
        f = w.fields
        if kind == "index":
            if topic != w.topic:
                if lines:
                    lines.append("")
                topic = w.topic
                lines += ["## " + topic, "", header.rstrip()]
            ids = " · ".join(f"`{key}`" for key in w.ids)
            lines.append(f"| [{cell(w.title)}]({path.removeprefix('logs/')}) | {ids} |")
        elif w.state != "已关闭":
            # 工作页内的相对链接不能原样搬进状态表。
            step = f["下一步"] if f["待核实"] == "无" else "先核实上轮动作，见工作页"
            step = re.sub(r"\[([^\]]*)\]\([^)]+\)", r"\1", step)
            lines.append(f"| `{w.key}` | {w.state} | {cell(f['执行者'])} | {cell(f['当前占用'])} "
                         f"| {cell(step)} | [工作页]({path}) |")
    return "\n".join(lines) + "\n"


def views(root, works):
    existing = {key for row in read_rows(target(root, INDEX)) for key in row.ids}
    missing = existing - {key for work in works for key in work.ids}
    if missing:
        raise ValueError("工作页或旧 ID 丢失，拒绝移除 " + "、".join(sorted(missing)))
    for rel, kind in VIEWS.items():
        raw = target(root, rel).read_bytes()
        yield rel, raw, replace_block(raw, kind, render(works, kind))


def create_work(args):
    if any(not re.fullmatch(r"R-[\w-]+", key) for key in args.rule):
        raise ValueError("每个 --rule 指定一个约定 ID")
    rel = Path("logs", component(args.topic), valid_id(args.id), "工作.md")
    fields = dict(zip(TOP_FIELDS + EXTRA_FIELDS, (
        text_line(args.goal), "进行中", "已登记，尚未执行", text_line(args.next),
        "无", "、".join(args.rule) or "无", text_line(args.owner), "无", "无")))
    work = Work(rel, text_line(args.title), fields)
    body = template("work-log", **{k.replace(" ", ""): v for k, v in fields.items()},
                    工作名称=work.title, 进展="目标已登记。")
    return work, body.encode()
