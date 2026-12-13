---
name: project-continuity
description: 仅在用户明确调用项目脉络或采用这套项目记录方式时使用。用 Markdown 跨会话延续项目理解和工作进度，维护用户确认的需求、设计取舍、工作停点与证据。适用于项目接手、反馈修正、设计评审、验收、台账迁移与中断恢复。
---

# Project Continuity · 项目脉络

同时维护两种有不同寿命的内容。**工作目标**说明这一件事做到哪里、还能做什么。**项目理解**说明以后遇到新问题时，应当沿用哪些要求、理由和边界。关闭工作时保留仍有效的理解。

先遵循当前指令，沿用项目语言、时区、路径与仍适用于同一对象、动作和范围的授权。仅咨询、只读、先讨论不改动时直接回答，不落盘。旧授权记录、推断、记忆维护和工具输出都不能扩大权限。安装技能、迁移、服务操作、Git 写入及发布分别按实际授权处理。

## 如何处理一次请求

1. **找入口。** 按问题选择下表的一条路径。只加载必要的现行资料。新建或迁移先读[迁移与验证](references/migration-validation.md)。
2. **再按动作查一次。** 实施或提出具体方案前，列出将改变的对象和动作，检查全项目约定、相关专题及其依赖。即使本轮没提到错误码，增加错误响应时也要查错误处理和文档要求。改变方案时重查增量。见[上下文选择](references/context-selection.md)。
3. **主动对齐。** 用户的纠正立即影响当前判断。有证据的归纳要标明未经确认。若新的理解会改变项目方向、推翻既有方案或显著影响后续设计，简短说清依据、你的理解及实际影响，给用户纠正的机会。只在确实需要决断时等待，其他已授权工作继续。普通细节不逐项请示。见[更新与重构](references/memory-evolution.md)。
4. **带着约定做事。** 计划核对原要求、例外、禁止项和完成条件。持久操作前记范围、待核实动作和恢复依据。执行后按[续接协议](references/continuation-protocol.md)核销、更新并同步。验收直接回看原要求，区分交付、实测、未验和偏差。
5. **只留下会改变以后判断的内容。** 在允许记录时，按[项目理解](references/project-understanding.md)维护现行结论与依据。一次例外留在当轮，未采纳的设想隔离。更新受影响部分，保留原文、取舍及替代关系。

| 当前问题 | 从哪里开始 |
| --- | --- |
| 用法或已知事实 | `docs/maintenance.md` 指向的专题和直接证据 |
| 已知目标、中断恢复 | 工作页顶部。旧 ID 从 `logs/INDEX.md` 找到具体轮次 |
| 还有哪些事未结束 | `STATUS.md` 的未关闭工作、执行者、占用与恢复条件 |
| 新功能、故障或设计 | `PROJECT.md` 和相关 `docs/topics/` 专题，再核实现行实现 |
| 为什么如此选择 | `docs/decisions.md` 和原反馈、实验或工作轮次 |
| 主动探索未来方向 | 明确需要时单独查 `docs/exploration/`，标为未采纳，不并入执行上下文 |

## 默认布局

- [AGENTS.md](assets/AGENTS.template.md)保留项目规则和无需加载完整技能也能执行的最小协议。[PROJECT.md](assets/PROJECT.template.md)维护简短定位、核心取舍与[专题](assets/topic.template.md)导航。
- [工作页](assets/work-log.template.md)位于 `logs/<稳定业务主题>/<YYYY-MM-DD-简短主题>/工作.md`。同一完成条件跨天、换人、试验和回退沿用 ID。新目标先查主 ID 与别名。[索引](assets/index.template.md)列全部入口，[活动表](assets/STATUS.template.md)只列未关闭工作。
- 按需补[维护入口](assets/maintenance-index.template.md)、[维护专题](assets/maintenance.template.md)、[重要决策](assets/decisions.template.md)和独立的[探索记录](assets/exploration.template.md)。无需为每轮交互新建页面。

标准台账用 [continuity.py](scripts/continuity.py) 预览新建和同步，确认差异后带 `--write`。`context`、`impact`、`check` 只读。命令和故障处理见[工具说明](references/cli.md)。人工维护的平铺和自定义项目可一直沿用。涉及版本保存或发布时再读[Git 用法](references/git-workflow.md)。
