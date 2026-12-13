---
name: project-continuity-init
description: 显式接入、停用或重新连接指定项目的 Project Continuity 插件。只处理接入，不参与日常工作。
---

# 项目脉络接入

只处理用户明确指定的操作和项目。用 `codex plugin marketplace list --json` 找到 `gnon-tools` 的根目录，核实来源是用户已选用的 Project Continuity 市场。用 `codex plugin list --marketplace gnon-tools --json` 确认 `project-continuity@gnon-tools` 已安装。来源或版本不明时停止并说明，绝不代改用户级配置或信任。

保持工作目录为目标项目根。用绝对路径从该市场的 `plugins/project-continuity/skills/continuity/` 读取 `references/setup.md`，核对 `python3 -B <技能绝对路径>/scripts/continuity.py --version` 与安装版本相同。遵照这份接入说明，传入已核实的项目绝对路径。先预览，获准后加 `--write`。不要把市场目录作为目标。
