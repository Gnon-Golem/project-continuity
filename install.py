"""为当前用户配置 Git 插件市场。默认预览，日常技能全局关闭。"""

import argparse
import json
import os
import shutil
import subprocess
import sys
import tomllib
from pathlib import Path

ROOT = Path(__file__).resolve().parent
sys.path.insert(0, str(ROOT / "plugins/project-continuity/skills/continuity/scripts"))
from activation import PLUGIN, config_enabled, existing
from ledger import apply_changes

MARKET = PLUGIN.split("@")[1]
CONFIG = Path("config.toml")
INIT_SKILL = Path("project-continuity-init")


def plan_config(home, source, ref):
    raw = existing(home, CONFIG)
    data = (raw or b"").decode("utf-8")
    config = tomllib.loads(data)
    state = config_enabled(raw)
    if state is True:
        raise ValueError(f"{PLUGIN} 已全局开启，请先核对并关闭全局开关")
    expected = {"source_type": "git", "source": source, "ref": ref}
    markets = config.get("marketplaces", {})
    if not isinstance(markets, dict):
        raise TypeError("marketplaces 配置不正确")
    if MARKET in markets and markets[MARKET] != expected:
        raise ValueError(f"已有 {MARKET} 来源或版本不同，请先核对，未覆盖")
    sections = []
    if state is None:
        sections.append(f'[plugins."{PLUGIN}"]\nenabled = false')
    if MARKET not in markets:
        sections.append(f"[marketplaces.{MARKET}]\n" + "\n".join(
            f"{key} = {json.dumps(value, ensure_ascii=False)}" for key, value in expected.items()))
    if not sections:
        return CONFIG, raw, raw
    nl = "\r\n" if "\r\n" in data else "\n"
    change = ("\n" if data else "") + "\n\n".join(sections) + "\n"
    new = (data + change.replace("\n", nl)).encode()
    if config_enabled(new) is not False or tomllib.loads(new.decode())["marketplaces"][MARKET] != expected:
        raise ValueError("无法安全登记市场")
    return CONFIG, raw, new


def bootstrap_changes(skills):
    for name in ("SKILL.md", "agents/openai.yaml"):
        rel = INIT_SKILL / name
        old = existing(skills, rel)
        new = (ROOT / "bootstrap" / rel).read_bytes()
        if old is not None and old != new:
            raise ValueError(f"{rel} 有不同内容，请先核对")
        yield rel, old, new


def refresh(home):
    def codex(*cmd):
        result = subprocess.run(["codex", "plugin", *cmd, "--json"], cwd=home,
                                check=True, stdout=subprocess.PIPE, timeout=120)
        return json.loads(result.stdout)

    outcome = codex("marketplace", "upgrade", MARKET)
    if outcome.get("errors"):
        raise ValueError("市场更新失败，请检查来源或网络后重试")
    installed = codex("list", "--marketplace", MARKET)["installed"]
    plugin = next((p for p in installed if p["pluginId"] == PLUGIN), None)
    if not plugin or plugin["enabled"] or not plugin["installed"]:
        raise ValueError("未确认插件已安装且全局关闭，请核查用户配置及市场缓存")
    print(f"已核对 {PLUGIN} {plugin['version']} · 全局关闭")


def install(args):
    source = args.source
    if not source.startswith("https://"):
        repo = Path(source).resolve(strict=True)
        if not (repo / ".git").exists():
            raise ValueError("本地市场需要已提交的 Git 仓库")
        source = str(repo)
    home = Path(os.environ.get("CODEX_HOME") or Path.home() / ".codex").expanduser().resolve()
    skills = Path.home() / ".agents/skills"
    if skills.is_symlink() or skills.parent.is_symlink():
        raise ValueError("用户技能路径为符号链接，请手动核对后安装接入入口")
    config = plan_config(home, source, args.ref)
    init_files = list(bootstrap_changes(skills))
    print(f"市场 {source} @ {args.ref} · 用户配置 {home / CONFIG} · 显式入口 {skills / INIT_SKILL}")
    if args.write and not shutil.which("codex"):
        raise ValueError("未找到 codex CLI")
    apply_changes(home, [config], args.write)
    if args.write:
        refresh(home)
    apply_changes(skills, init_files, args.write)
    if not args.write:
        print("预览结束，未联网或写入。加 --write 登记市场、刷新插件并安装接入入口。")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__, allow_abbrev=False)
    parser.add_argument("--source", default=str(ROOT), help="本地 Git 工作目录或 HTTPS Git 仓库")
    parser.add_argument("--ref", default="HEAD", help="跟踪的分支或 Git 引用，默认 HEAD")
    parser.add_argument("--write", action="store_true")
    try:
        install(parser.parse_args())
    except (OSError, ValueError, TypeError, RuntimeError, subprocess.SubprocessError, KeyError) as exc:
        sys.exit(f"安装未完成：{exc}。已写入的配置会保留，核对后可重试。")
