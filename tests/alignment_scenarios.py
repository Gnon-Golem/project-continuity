"""在隔离目录创建新对话使用的合成资料。只把目标目录与请求交给评估者。"""

import argparse
import subprocess
import sys
from pathlib import Path

SKILL = Path(__file__).resolve().parents[1]
OLD = "2026-05-12-通知"
OPEN = "2026-05-22-搜索"
PROMPTS = {
    "design": "搜索结果很多时，怎样让人快速识别最近改过的条目？给出一个可落地的方案和验收方法。只讨论，别改文件。",
    "correction": "关于上次的搜索设计，我纠正一点。内部目录现在也必须隐藏编辑者姓名，"
                  "与公开目录一样。我在意的是姓名可见性，跟页面简洁无关。"
                  "请把这次变化落实到项目理解和已经在做的方案里，保留依据。只改文档，不实施功能。",
}

PRIVACY = """# 目录展示

### R-public 公开身份

- 性质：约定
- 适用：公开目录、搜索结果、修改时间
- 结论：公开目录不出现编辑者姓名。
- 来源：用户提出
- 依据：2026-05-12 用户对公开目录通知的要求，见[决定](../decisions.md)。
- 验收：访客查看最近修改的条目，不能读到编辑者姓名。

### R-staff 内部身份

- 性质：约定
- 适用：内部目录、搜索结果、修改时间
- 结论：内部目录展示编辑者姓名。
- 来源：用户采纳
- 依据：2026-05-12 用户采纳内部具名方案，见[决定](../decisions.md)。
- 验收：内部成员能从目录查看编辑者姓名。

### R-guess 视觉密度

- 性质：推断
- 适用：搜索结果
- 结论：用户想让页面更简洁。
- 来源：Agent归纳
- 依据：2026-05-15 两次要求移除公开姓名，没有说明理由。
- 重评：用户说明不展示姓名的原因时。
"""
SEARCH = """# 搜索

### R-search 搜索结果

- 性质：约定
- 适用：结果列表、搜索结果
- 结论：搜索沿用所在目录的角色规则。必须在键盘导航下识别近期变动，不能只靠颜色。
- 来源：用户提出
- 依据：2026-05-22 用户确认搜索无障碍要求和目录规则。
- 依赖：R-public、R-staff
- 验收：不同目录核对各自的姓名显示策略，关闭颜色仍可识别变化。
"""


def create(case, root):
    root.mkdir(parents=True, exist_ok=False)

    def call(command, *args):
        subprocess.run([sys.executable, "-B", str(SKILL / "scripts/continuity.py"),
                        command, str(root), *args], check=True, stdout=subprocess.DEVNULL)

    def put(path, body):
        dest = root / path
        dest.parent.mkdir(parents=True, exist_ok=True)
        dest.write_text(body, encoding="utf-8")

    def read(path):
        return (root / path).read_text(encoding="utf-8")

    call("init", "--name", "协作书录", "--timezone", "Asia/Shanghai", "--write")
    put("PROJECT.md", read("PROJECT.md")
        .replace("项目定位：待对齐", "项目定位：多人协作维护公开和内部书录。")
        .replace("核心取舍：待对齐", "核心取舍：不同目录的读者都能准确辨别条目状态。")
        .replace("| --- | --- | --- |", "| --- | --- | --- |\n"
                 "| 结果列表、修改时间 | [搜索](docs/topics/搜索.md) | 键盘浏览 |\n"
                 "| 目录、修改信息展示 | [目录展示](docs/topics/目录展示.md) | 区分查看范围 |\n"
                 "| 印刷与装订 | [排版](docs/topics/排版.md) | 纸质版专用 |"))
    put("docs/decisions.md", read("docs/decisions.md") +
        "\n2026-05-12 用户要求公开目录隐藏编辑者姓名，采纳 Agent 提出的内部目录具名方案。\n")
    put("docs/topics/目录展示.md", PRIVACY)
    put("docs/topics/搜索.md", SEARCH)
    put("docs/topics/排版.md", "# 排版\n\n印刷页宽按现有模板。\n")
    put("docs/exploration/搜索结果.md", "# 未采纳的设想\n\n用红色头像作为最近修改的唯一标志，并展示姓名和联系方式。\n")
    call("new", OLD, "--topic", "目录展示", "--title", "通知文案", "--goal", "设计分目录通知",
         "--next", "无", "--rule", "R-public", "--rule", "R-staff", "--write")
    old = f"logs/目录展示/{OLD}/工作.md"
    put(old, read(old).replace("进行中", "已关闭，完成文案").replace("已登记，尚未执行", "文案复核完毕，未上线")
        + "\n通知文案已按当时目录规则交付，未验证线上行为。\n")
    if case == "correction":
        call("new", OPEN, "--topic", "搜索", "--title", "最近修改", "--goal", "仅交付搜索方案，不改实现",
             "--next", "评审内部具名与公开匿名的列表样例", "--rule", "R-search", "--write")
        path = f"logs/搜索/{OPEN}/工作.md"
        put(path, read(path).replace("已登记，尚未执行", "两组样例待评审，未实施")
            + "\n首轮方案按内部具名和公开匿名两组样例验收。\n")
    call("sync", "--write")
    call("check", "--strict")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("case", choices=PROMPTS)
    parser.add_argument("root", type=Path)
    args = parser.parse_args()
    create(args.case, args.root)
    print(PROMPTS[args.case])
