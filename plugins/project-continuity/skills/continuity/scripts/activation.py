"""项目内接入。只管理自己的配置尾块和提示段，不改信任、全局开关或其他插件。"""

import json
import tomllib
from pathlib import Path

from ledger import block, split_block, target, template

PLUGIN = "project-continuity@gnon-tools"
CONFIG = Path(".codex/config.toml")
ENTRY = "entry"
MANIFEST = Path(__file__).resolve().parents[3] / ".codex-plugin/plugin.json"


def version():
    manifest = json.loads(MANIFEST.read_text(encoding="utf-8"))
    if manifest["name"] != PLUGIN.split("@")[0]:
        raise ValueError("插件清单与项目开关不匹配")
    return manifest["version"]


def existing(root, rel):
    path = target(root, rel)
    return path.read_bytes() if path.is_file() else None


def instructions_path(root):
    override = Path("AGENTS.override.md")
    if (existing(root, override) or b"").strip():
        return override
    return Path("AGENTS.md")


def config_enabled(raw):
    config = tomllib.loads((raw or b"").decode("utf-8"))
    plugins = config.get("plugins", {})
    if not isinstance(plugins, dict) or not isinstance(plugins.get(PLUGIN, {}), dict):
        raise TypeError(f"{CONFIG} 中插件表格式不正确")
    state = plugins.get(PLUGIN, {}).get("enabled")
    if state is not None and not isinstance(state, bool):
        raise ValueError(f"{CONFIG} 中 enabled 必须为布尔值")
    return state


def require_enabled(root):
    """Only the nearest project may supply memory. Never follow an explicit foreign root."""
    current = Path.cwd().resolve(strict=True)
    if not current.is_relative_to(root):
        raise ValueError("当前工作目录不属于指定项目")
    while current != root:
        for marker in (current / ".git", current / "PROJECT.md"):
            if marker.is_symlink() or marker.exists():
                raise ValueError("不可跨越嵌套仓库或项目边界")
        if config_enabled(existing(current, CONFIG)) is not None:
            raise ValueError("子目录有独立插件开关，请核对项目边界")
        current = current.parent
    if config_enabled(existing(root, CONFIG)) is not True:
        raise ValueError(f"当前目录未启用 {PLUGIN}，请核对项目根目录及 {CONFIG}")


def config_change(root, enable):
    raw = existing(root, CONFIG)
    current = config_enabled(raw)
    if current is enable:
        return CONFIG, raw, raw
    data = raw or b""
    nl = b"\r\n" if b"\r\n" in data else b"\n"
    header = f'[plugins."{PLUGIN}"]'.encode() + nl

    def section(on):
        return header + (b"enabled = true" if on else b"enabled = false") + nl

    if current is None and enable:
        changed = data + (nl if data else b"") + section(True)
    elif current is not None and data.count(section(current)) == 1:
        changed = data.replace(section(current), section(enable))
    elif current is None:
        return CONFIG, raw, raw
    else:
        raise ValueError(f"{CONFIG} 存在自定义开关，请核对后手动设置 enabled = {str(enable).lower()}")
    # Reparse before writing. Never let a second table declaration or a string
    # resembling our block silently change other settings.
    before = tomllib.loads(data.decode())
    after = tomllib.loads(changed.decode())
    before.setdefault("plugins", {}).setdefault(PLUGIN, {})["enabled"] = enable
    if before != after:
        raise ValueError(f"{CONFIG} 存在冲突，未写入")
    return CONFIG, raw, changed


def entry_change(root, rel, enable):
    raw = existing(root, rel)
    data = raw or b""
    if b"<!-- project-continuity:v1:entry " in data:
        left, _, right, nl = split_block(data, ENTRY)
        if enable:
            return rel, raw, raw
        if left.strip():
            left = left.removesuffix(nl * 2)
        return rel, raw, (left + right.removeprefix(nl)).encode()
    if not enable:
        return rel, raw, raw
    if "## 项目脉络" in data.decode("utf-8") or b"$project-continuity" in data:
        raise ValueError(f"{rel} 已有手写项目脉络规则，请先核对，避免重复注入")
    newline = "\r\n" if b"\r\n" in data else "\n"
    body = block(ENTRY, template("AGENTS")).replace("\n", newline)
    sep = newline * 2 if data.strip() else ""
    return rel, raw, data + (sep + body + newline).encode()


def binding(root, enable=True):
    """启用开关最后写，停用开关最先写。所有目标先预检。"""
    active = instructions_path(root)
    entries = [entry_change(root, rel, enable and rel == active)
               for rel in (Path("AGENTS.md"), Path("AGENTS.override.md"))]
    config = config_change(root, enable)
    return entries + [config] if enable else [config] + entries


def check_entry(root):
    rel = instructions_path(root)
    raw = existing(root, rel)
    if not raw:
        raise ValueError(f"缺少 {rel} 中的项目脉络入口")
    try:
        split_block(raw, ENTRY)
    except ValueError as exc:
        raise ValueError(f"{rel} 入口异常：{exc}") from exc
