"""只读解析项目当前判断。候选资料只来自 docs/topics 的直接子文件。"""

import re
from dataclasses import dataclass
from graphlib import CycleError, TopologicalSorter
from urllib.parse import unquote

from records import LINK, has_unfilled_placeholder, local_path, visible_lines

KEY = r"R-[\w-]+"
HEADER = re.compile(r"### (" + KEY + r")\s+(.+)")
REQUIRED = ("性质", "适用", "结论", "来源", "依据")
CURRENT = {"约定", "事实"}
RETIRED = {"已替代", "已撤回"}
KINDS = CURRENT | RETIRED | {"推断", "待决", "待复核"}
SOURCES = {"用户提出", "用户采纳", "实测", "资料", "Agent归纳"}


def items(value):
    if value in ("无", ""):
        return ()
    return tuple(x.strip() for x in re.split(r"[、,，]", value) if x.strip())


def check_links(root, page, value):
    """只核实项目内相对链接的文件存在，不取回外部材料或附件。"""
    paths = set()
    for link in LINK.finditer(value):
        name = link.group(1) or link.group(2)
        if name.startswith(("https://", "http://", "#")):
            continue
        path = local_path(root, page.parent, unquote(re.split("[?#]", name, 1)[0]))
        if tuple(x.casefold() for x in path.relative_to(root).parts[:2]) == ("docs", "exploration"):
            raise ValueError(f"{page.relative_to(root)}：探索材料不能作为执行依据 {name}")
        if not path.is_file():
            raise ValueError(f"{page.relative_to(root)}：依据链接缺失 {name}")
        paths.add(path)
    return paths


@dataclass
class Rule:
    key: str
    title: str
    topic: str
    location: str
    data: dict

    @property
    def kind(self):
        return self.data["性质"]

    @property
    def depends(self):
        return items(self.data.get("依赖", ""))

    def applies(self, topics, actions):
        tags = items(self.data["适用"])
        return ("全项目" in tags or self.topic in topics or
                any(tag.casefold() in action.casefold() for action in actions for tag in tags))

    def validate(self):
        def require(ok, msg):
            if not ok:
                raise ValueError(f"{self.location} {self.key}：{msg}")

        for name in REQUIRED:
            require(self.data.get(name), f"缺少{name}")
        require(items(self.data["适用"]), "适用范围为空")
        require(self.kind in KINDS, "未知性质")
        source = self.data["来源"]
        require(source in SOURCES, "未知来源")
        if self.kind == "约定":
            require(source in ("用户提出", "用户采纳"), "约定须有用户提出或采纳的依据")
            require(self.data.get("验收"), "缺少验收条件")
        if self.kind == "事实":
            require(source in ("实测", "资料"), "事实须引用实测或资料")
        if self.kind == "推断":
            require(source == "Agent归纳" and self.data.get("重评"), "推断须标为 Agent归纳 并写重评条件")
        require((self.kind == "已替代") == bool(self.data.get("替代为")), "已替代项须且仅可指定一个后继")
        for field in ("依赖", "替代为"):
            if field in self.data:
                refs = items(self.data[field])
                require(refs and all(re.fullmatch(KEY, ref) for ref in refs), f"{field}须列出有效 ID")
                if field == "替代为":
                    require(len(refs) == 1, "替代为须唯一")


def topic_files(root):
    directory = root / "docs/topics"
    if directory.is_symlink() or directory.parent.is_symlink():
        raise ValueError("专题目录不能是符号链接")
    if directory.exists() and not directory.is_dir():
        raise ValueError("docs/topics 不是目录")
    if directory.is_dir():
        for page in sorted(directory.glob("*.md")):
            if page.is_symlink() or not page.is_file():
                raise ValueError("专题页必须是普通文件")
            yield page


def parse_page(root, page):
    rule = None
    with page.open(encoding="utf-8-sig") as stream:
        for number, text in visible_lines(stream):
            text = text.strip()
            where = f"{page.relative_to(root)}:{number}"
            if re.match(r"^#{1,6}\s", text):
                if rule:
                    yield rule
                rule = None
                match = HEADER.fullmatch(text)
                if match:
                    rule = Rule(*match.groups(), page.stem, where, {})
                elif re.match(r"^#+\s+R-", text):
                    raise ValueError(f"{where}：请用三级标题、R-ID 和标题")
            elif rule and text.startswith("- "):
                entry = re.fullmatch(r"- ([^：:]+)[：:]\s*(.+)", text)
                if not entry or entry[1] in rule.data:
                    raise ValueError(f"{where}：重复或无效字段")
                if not entry[2].strip():
                    raise ValueError(f"{where}：字段为空")
                rule.data[entry[1]] = entry[2].strip()
            if rule and has_unfilled_placeholder(text):
                raise ValueError(f"{where}：未填占位符")
    if rule:
        yield rule


def load_rules(root, *, for_impact=False):
    rules = {}
    for page in topic_files(root):
        for rule in parse_page(root, page):
            rule.validate()
            if rule.key in rules:
                raise ValueError(f"{rule.location}：重复 ID {rule.key}")
            check_links(root, page, rule.data["依据"])
            rules[rule.key] = rule

    # 依赖及替代关系都必须无环。影响查询只沿依赖，不把后继误当作前提。
    order = TopologicalSorter()
    for key, rule in rules.items():
        refs = rule.depends + items(rule.data.get("替代为", ""))
        for ref in refs:
            if ref not in rules:
                raise ValueError(f"{key} 引用了不存在的 {ref}")
            if not for_impact and rule.kind in CURRENT | {"推断"} and rules[ref].kind not in CURRENT:
                raise ValueError(f"{key} 依赖未确认或失效的 {ref}，须重新评估")
        order.add(key, *refs)
    try:
        order.prepare()
    except CycleError as exc:
        raise ValueError("约定循环引用 " + " → ".join(exc.args[1])) from exc
    return rules


def related(rules, keys, reverse=False):
    """只访问可达依赖，反查时一次构建反向关系。"""
    found = set(keys)
    missing = found.difference(rules)
    if missing:
        raise ValueError("未知约定 " + "、".join(sorted(missing)))
    dependents = {}
    if reverse:
        for rule in rules.values():
            for ref in rule.depends:
                dependents.setdefault(ref, []).append(rule.key)
    pending = list(found)
    while pending:
        current = pending.pop()
        for ref in dependents.get(current, ()) if reverse else rules[current].depends:
            if ref not in found:
                found.add(ref)
                pending.append(ref)
    return found


def verify_refs(rules, fields):
    refs = items(fields.get("关联约定", "无"))
    for key in refs:
        if key not in rules or rules[key].kind != "约定":
            raise ValueError(f"关联约定 {key} 缺失、已失效或未经确认，请先复核")
    return refs


def selection(rules, keys, topics, actions, discuss):
    """先限制资格，再匹配场景。显式的失效引用不能被悄悄跳过。"""
    allowed = CURRENT | ({"推断"} if discuss else set())
    for key in keys:
        if key not in rules or rules[key].kind not in allowed:
            raise ValueError(f"{key} 不在当前读取范围")
    eligible = allowed | {"待决", "待复核"}
    chosen = set(keys) | {r.key for r in rules.values()
                          if r.kind in eligible and r.applies(topics, actions)}
    expand = {k for k in chosen if rules[k].kind in allowed}
    chosen.update(related(rules, expand))
    for key in sorted(chosen):
        r = rules[key]
        if r.kind in {"待决", "待复核"}:
            yield f"[{r.kind}，先核实，不能据此执行] {key} {r.location}"
        elif r.kind in allowed:
            label = "推断，未确认" if r.kind == "推断" else r.kind
            record = [f"[{label} · {r.data['来源']}] {key} {r.title} ({r.location})"]
            for name in ("适用", "结论", "依据", "理由", "验收", "重评"):
                if name in r.data:
                    record.append(f"  {name}：{r.data[name]}")
            yield "\n".join(record)
