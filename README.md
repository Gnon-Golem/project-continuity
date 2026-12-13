# Project Continuity · 项目脉络

一个面向 Codex 的中文 Skill。用 Markdown 把用户确认的需求、设计取舍和工作进度留在项目中。换一次对话，接手者仍能判断为什么这样做、哪些要求继续生效、哪些方案需要因新反馈而调整。

例如，用户曾要求公开目录隐藏编辑者姓名。几个月后只说「让最近修改的搜索结果更显眼」。接手者会从搜索结果定位到修改信息展示，再检查角色边界，给出文字标记与时间提示。后来用户把匿名范围扩大到内部目录，相关专题、进行中的方案与验收样例随之调整。已关闭的旧工作仍保留当时依据。

[使用协议](SKILL.md) · [设计缘由与取舍](docs/design.md) · [命令行参考](references/cli.md) · [独立接手评估](tests/behavior.md)

## 安装与调用

首次个人安装可以直接克隆到新的技能目录。

```sh
git clone https://github.com/Gnon-Golem/project-continuity.git ~/.agents/skills/project-continuity
```

也可以仅复制 `SKILL.md`、`agents/`、`assets/`、`references/` 和 `scripts/`，保持它们在同一个 `project-continuity` 目录内。项目共享安装可放在 `<项目根目录>/.agents/skills/project-continuity/`。已有同名安装时先核对本地改动。

通过选择器或 `$project-continuity` 显式调用。项目采用台账后，`AGENTS.md` 提供最小接手规则。它需要客户端读取并遵循项目指令。没有后台监听或自动保存聊天的服务。

下面是几种常见请求。

- “用 $project-continuity 为这个项目建立台账。复用已有规则和维护说明，未知信息留空待对齐。”
- “用 $project-continuity 接手这个旧 ID，先核实上轮动作有没有执行，再完成获准部分。”
- “用 $project-continuity 重新看这条反馈影响哪些需求、设计和验收。先讨论，不改文件。”
- “用 $project-continuity 将这次纠正更新到项目理解和相关方案里，保留历史。只改文档。”

## 工作结束后，理解仍可演进

| 需要了解 | 阅读入口 |
| --- | --- |
| 项目定位、当前取舍与业务边界 | `PROJECT.md` 和 `docs/topics/` |
| 目标、授权、停点、证据与恢复条件 | `logs/<主题>/<工作ID>/工作.md` 顶部 |
| 未关闭目标与全部历史入口 | `STATUS.md` 与 `logs/INDEX.md` |
| 用法、重要决定和被替代的原因 | `docs/maintenance.md` 与 `docs/decisions.md` |
| 未采纳的未来思路 | 单独保存在 `docs/exploration/`，普通任务不读取 |

同一完成条件沿用 ID。面对新需求，先按业务对象定位，再按准备做的动作补查约定。实测结果、用户要求、用户采纳的建议和 Agent 推断各自保留来源。重要推断会说清依据与影响，给用户纠正的机会。未经确认的归纳不能变成验收条件。仅咨询时不改文件。

## 在空目录体验工具

在技能目录下使用 Python 3.9+，只需标准库。以下示例会在新建的 `demo` 目录中写入模拟项目资料。去掉 `--write` 可先看拟变更路径。

```sh
mkdir demo
python -B scripts/continuity.py init ./demo --name 示例 --timezone Asia/Shanghai --write
python -B scripts/continuity.py new ./demo 2026-05-12-校验 --topic 订单 --title 数量校验 --goal "只交付校验方案" --next "核对现有规则" --write
python -B scripts/continuity.py context ./demo --work 2026-05-12-校验 --action 新增错误响应
python -B scripts/continuity.py check ./demo --strict
```

新项目还没有约定。按[专题示例](references/project-understanding.md)补入有依据的条目，在 `PROJECT.md` 加相对链接。用 `impact` 反查影响。改完工作页，用 `sync` 预览、`sync --write` 同步两处导航。生成区里的手改内容会触发保护，区外手写内容保留。工具只核对结构、引用与同步情况，业务是否合格需要回看原约定和直接证据。

## 旧项目和开发验证

本项目从 [project-worklog 的跨会话重构版本](https://github.com/Gnon-Golem/project-worklog/commit/e7916c3cee0e45f7a1e60061f71c5926d27bd42f) 独立发展。旧技能可以保留在原目录。需要本项目时显式调用 `$project-continuity`。同一台账一次只用一套技能写入。

平铺、自定义路径、历史别名和人工维护的表格可继续使用。升级 Skill 不自动迁移文件。可以先加项目理解与专题导航，以后再决定是否采用自动同步。见[迁移与验证](references/migration-validation.md)和[版本保存边界](references/git-workflow.md)。

开发者在仓库根运行 `python -B -m unittest discover -s tests -v`。长期行为需要额外做[独立场景评估](tests/behavior.md)。维护者可从[设计记录](docs/design.md)了解主要选择、已知局限及下一轮实验。
