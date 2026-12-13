# Project Continuity 离线工具

在技能目录运行 Python 3.9+，仅使用标准库。把下列 `./demo` 换成已存在的项目目录，在项目内调用则把脚本路径换成实际安装路径。所有路径相对项目根计算，文件使用 UTF-8。可用 `-h` 查看参数。命令不会访问网络、调用模型或启动服务。

首选入口为 `scripts/continuity.py`。本技能目录下的 `scripts/worklog.py` 兼容原命令参数。已有文档若写了旧安装的绝对路径，切换时需改用新安装目录。导航沿用 `worklog:index` 和 `worklog:status` 标记，无需改写已登记的 ID 或重新生成历史记录。

## 新建与同步

```sh
python -B scripts/continuity.py init ./demo --name 示例 --timezone Asia/Shanghai
python -B scripts/continuity.py init ./demo --name 示例 --timezone Asia/Shanghai --write
python -B scripts/continuity.py new ./demo 2026-05-12-校验 --topic 订单 --title 数量校验 --goal "只做离线校验方案，交付正反例" --next "核对现有规则"
python -B scripts/continuity.py new ./demo 2026-05-12-校验 --topic 订单 --title 数量校验 --goal "只做离线校验方案，交付正反例" --next "核对现有规则" --write
python -B scripts/continuity.py sync ./demo
python -B scripts/continuity.py sync ./demo --write
python -B scripts/continuity.py check ./demo --strict
```

- `init` 创建 AGENTS、PROJECT、STATUS、历史索引、维护与决策入口。只在授权建立的新台账使用。遇已有同名内容或工作页会停下。完整初始化后重复执行保留现状。填入真实规则、定位和取舍，未知的保留待对齐。
- `new` 在标准台账创建工作并同步。日期按项目所在时区填写。可用 `--owner` 指定执行者，重复 `--rule R-标识` 关联已有的现行约定。主题与 ID 使用简单文件名，避免系统保留名、路径分隔符、「原记录」和「资料」。每个字段一行。工作状态为进行中，尚未执行。按真实情况及时修正。
- `sync` 从标准布局的工作页重算索引、活动表。首页标题和九个字段按[工作页模板](../assets/work-log.template.md)填写，首个正文二级标题用「进展」。关闭时状态写「已关闭，完成离线方案」等具体结果。执行者未知填「未知」，无占用、无旧 ID、无待核实或无关联约定的字段填「无」，多个 ID 用顿号分隔。

三个命令默认仅列拟变化的路径。加 `--write` 才写入，完成后核对文件差异。`new` 会写一个新页和两处导航。没有生成标记的台账只走[人工维护路径](migration-validation.md)。

## 选择上下文、评估影响和检查

```sh
python -B scripts/continuity.py context ./demo --work 2026-05-12-校验
python -B scripts/continuity.py context ./demo --topic 订单 --action 新增错误响应
python -B scripts/continuity.py context ./demo --topic 订单 --discuss
python -B scripts/continuity.py context ./demo --rule R-errors
python -B scripts/continuity.py impact ./demo R-errors
python -B scripts/continuity.py check ./demo --strict --inventory
```

最后两条涉及 R-errors 的查询需要项目已定义该 ID。`context` 至少给一个范围，可重复指定专题名、动作或条目。它只解析 `docs/topics/*.md` 的直接子文件，不读取其链接指向的正文。没有语义检索。工作查询会解析索引并读取所选首页。待核实动作遮蔽下一步，关闭工作仅作历史。默认隐藏推断和退役条目，待复核和待决只显示提醒。具体读法见[上下文选择](context-selection.md)。

`impact` 反查依赖和已索引工作页顶部的关联约定，包括已关闭工作。变更前先运行。变更后若前提已退役仍可反查，保证能找到需要复核的下游。它不推断替代关系、同义词、代码引用或旧台账未登记的关系。

`check` 核对索引、活动表、工作页、条目来源类型、必填字段、项目内的依据链接、依赖循环和现行引用。在标准台账还比较两份导航与工作页，发现漏收录或摘要漂移。`--inventory` 额外在旧台账查漏收的标准名称。`--strict` 让存在人工复核项也返回 1。退出码 0 表示本次未发现阻断项，1 表示检查失败或操作未完成，2 表示命令参数有误。破损的专题或链接可能阻止整次读取，先修复对应依据，不能以空结果替代。检查无法证明语义正确、外部链接可读、锚点有效、用户真的确认或业务已验收。

## 同步失败怎么办

- 自动写入仅限带配对管理标记的导航和新建文件。管理区内的表格由工具生成，保留区外手写文字。区内校验值不匹配时，先保存差异，把合法编辑并入工作页或区外，恢复最后一份可信管理区后再同步。不能靠重算校验值掩盖修改。遗失旧 ID 时先找回原页或在接替页补旧 ID。
- 项目已有锁或协调方式时沿用。共享写入串行处理。写前预检目标，替换已有文件前再比较原始字节，无法防住所有并发竞争。中断可能只写完部分文件。先核实实际文件和他人编辑。新工作页已存在时只补 `sync`，不重复 `new`。首次初始化中断按模板补齐缺项，严禁删除已有规则重来。
- 未知旧结构可继续使用 [check_worklog.py](../scripts/check_worklog.py) 按项目约定检查。自动工具不代办迁移、重构专题、授权判断和业务动作。
