# Project Continuity · 项目脉络

一个按项目启用的 Codex 插件。它帮助新会话找回上次的停点、用户确认的要求和当时的取舍。用户纠正一个前提时，能沿记录找到需要重评的设计、工作和验收条件。

例如，上次讨论决定内部目录也必须隐藏编辑者姓名。下次换一个会话，你只问「给搜索结果加上最近由谁修改的提示，怎么设计？」。接手者应能指出冲突，保留修改时间和无障碍要求，给出可以继续评审的匿名样例，再确认是否真的要改变姓名可见范围。简单问「这个参数是什么意思？」时可以只看源码。

## 安装

需要 Git、Python 3.11+ 和支持插件市场的 Codex CLI。本机实测 CLI 0.165.0、桌面端内置 CLI 0.177.4。插件只依赖 Python 标准库。下面的命令从**已经提交插件版本的 Git 工作目录**运行。

```sh
python3 -B install.py
python3 -B install.py --write
```

第一条仅预览。第二条在用户配置中登记 Git 市场 `gnon-tools` 和关闭状态的 `project-continuity@gnon-tools`，通过原生市场刷新安装，最后安装一个仅显式调用的接入入口 `$project-continuity-init`。默认市场来源是当前本地仓库的 `HEAD`，需保留这个仓库，只有已提交的变化可以更新。若要跟随特定分支，首次安装时给两条命令都加 `--ref 分支名`。使用远端前先确认该分支已经包含插件市场，另加 `--source HTTPS仓库地址`。

- 配置位置为 `$CODEX_HOME/config.toml`，未设置时用 `~/.codex/config.toml`。接入入口位于 `~/.agents/skills/project-continuity-init/`。安装器遇到不同来源、全局已开启或接入入口有本地编辑时停止。刷新失败会保留已写的配置，核实后可原样重试。
- 不要再执行 `codex plugin add project-continuity@gnon-tools`。在测试的两个版本中，这会开启用户级插件。日常技能只随项目启用。若原来安装过同名独立 Skill，请核对选择器中的来源，避免同时使用两套方法。
- 支持 `[plugins."项目名@市场名"]` 的本地插件作用域见 [OpenAI 插件文档](https://developers.openai.com/plugins/build/plugins#enable-or-disable-a-plugin-for-a-repo)。初始化不会替你信任项目，也不配置 Hook、MCP 服务或后台任务。

## 首次接入一个项目

在目标项目打开新会话，明确调用一次接入入口。项目需要已受信任，非 Git 目录请直接从项目根打开。

> 用 $project-continuity-init 接入当前项目，项目名是协作书录，记录时区 Asia/Shanghai。保留现有规则和资料。

也可以在目标项目目录直接运行插件内的脚本。将 `PC` 设为已安装版本中 [continuity.py](plugins/project-continuity/skills/continuity/scripts/continuity.py) 的绝对路径。

```sh
python3 -B "$PC" init . --name 协作书录 --timezone Asia/Shanghai
python3 -B "$PC" init . --name 协作书录 --timezone Asia/Shanghai --write
python3 -B "$PC" probe .
python3 -B "$PC" check . --strict
```

项目接入只涉及以下五个文件。已存在的项目规则和其他 Codex 设置会保留。

| 文件 | 职责 |
| --- | --- |
| `.codex/config.toml` | 仅在该项目启用插件 |
| 生效的 `AGENTS.md` 或 `AGENTS.override.md` | 简短提示何时使用技能、什么内容需要隔离 |
| `PROJECT.md` | 当前定位、核心取舍、时区和专题导航 |
| `STATUS.md` | 未关闭的目标与恢复条件 |
| `logs/INDEX.md` | 按 ID 查找历史工作 |

有实际内容再建立工作页、专题、决策、维护说明或探索资料。日常方法、脚本和模板留在插件里。已使用 v1 格式的项目用 `connect .` 预览绑定。若仍有手写的旧版管理协议，先保留项目特有规则，核对并移除重复的管理段。插件不会自动改写这类段落或接管其他工具的台账。

## 日常使用

接入后重新打开项目会话。以下请求都不需要写技能名称。

- 「继续上次的工作，先核实中断前究竟做到了哪一步。」
- 「我刚刚说的例外只限这一次，原方案其他部分不变。」
- 「之后内部也不能显示姓名。只改设计文档，保留原来的决定。」
- 「现在交付的结果和最早的要求对得上吗？先别改文件。」

Codex 根据可用技能和当前请求选择是否加载。项目提示让重要变化更容易被识别，无法保证每次都选中。需要人工排查时，查看 `project-continuity:continuity` 是否在当前目录可用。脚本的 `probe` 只核对本地格式、开关、入口和脚本版本。

## 更新与停用

Codex 启动更新是异步的。若当前任务必须使用最新版本，在已登记市场的环境里运行以下命令，核实版本后新开项目会话。

```sh
codex plugin marketplace upgrade gnon-tools --json
codex plugin list --marketplace gnon-tools --json
```

市场更新整个插件，包含技能、参考资料和脚本。业务资料留在各项目中，旧会话已读到的内容不会自动重写。接入入口是独立的小文件，调用时从当前市场读取接入说明。遇到脚本路径变化应重新定位当前版本。离线刷新失败时可继续使用完整的原缓存。

在目标目录用 `$project-continuity-init` 要求停用，或运行 `python3 -B "$PC" disconnect .`，预览后加 `--write`。它会关闭本项目开关、撤下管理提示并保留资料。恢复用 `connect`。管理区有手改时会停止。不要靠删除 `PROJECT.md` 停用插件，Codex 的技能目录由插件开关决定。

## 维护与验证

- [技能入口](plugins/project-continuity/skills/continuity/SKILL.md) · [命令与故障处理](plugins/project-continuity/skills/continuity/references/cli.md) · [首次接入](plugins/project-continuity/skills/continuity/references/setup.md)
- [设计与取舍](docs/design.md) · [原生测试与独立会话结果](docs/verification.md) · [复测场景](tests/behavior.md)

```sh
python3 -B -m unittest discover -s tests -v
python3 -B tests/native_codex.py
```

第一条只需 Python。第二条还需要本机 Codex 和 Git，使用独立用户目录、临时 Git 市场与本地测试端点，检查首次请求组成和版本切换，不调用在线模型。
