## ADDED — logos/resources/test/core-S04-test-cases.md（新文件，整文件）


# S04: 跨平台运行层与 npm 分发 — 测试用例

> 执行命令：`python3 scripts/test_xplat.py`（预跑命令的第四段，排在 lint_skills、test_team_launch、test_sync_injection 之后）
>
> 结果输出：`logos/resources/verify/test-results.jsonl`（按用例 ID 合并写入，保留其他脚本的结果；`scenario` 字段为 `S04`）
>
> 被测对象：`skills/multiagent-loop-protocol/scripts/` 下的协议脚本、仓库根的 `bin/malpctl.js` 与 `scripts/pack-check.js`；规格来源：变更提案 `add-cross-platform-npm` 的「变更概述」与「详细设计」，合并后以本文档为验收口径

## 零、测试夹具与约定

**夹具**（由 `scripts/test_xplat.py` 在系统临时目录内搭建，每个用例独立一份，仓库内只写结果文件）：

- 假项目：含带协议头的 `agent-collab/TASKS.md`、旧版占位的 `agent-collab/scripts/` 与 `agent-collab/templates/`；指令文件由用例构造。
- 解释器桩目录：`python3` 是一个桩，打印微软商店的提示文本并以 9009 退出；`python` 指向运行本用例的解释器；没有 `py`。使用时把它放在 PATH 首位。
- 链接桩目录：`ln` 是一个桩，遇到 `-s` 时改为拷贝，其余情况调用真正的 `ln`。
- 精简 PATH：只含指定工具的符号链接与用例给的桩目录，用于「PATH 上没有任何 Python」的用例。
- 假 Bash：把收到的参数逐行写入日志文件。
- 临时 HOME：安装类用例把 HOME 指向它。
- 假 herdr 桩：行为同 S02 的桩，可让返回的 JSON 带非 ASCII 字段。

**约定**：

- 「字节不变」「逐字一致」都按字节比较。
- 输出断言只比对关键词子串：`未找到可执行的 Python 3`、`MALP_PYTHON`、`无法创建符号链接`、`已回滚`、`不是符号链接`、`已改为拷贝安装`、`未完成`、`未加互斥锁`、`需人工处理`、`已是最新`。
- 「GBK 环境」指给被测进程设 `PYTHONIOENCODING=gbk`；「合法 UTF-8」指把标准输出与标准错误的字节按 UTF-8 严格解码成功。
- 退出码：`0` 成功；`1` 一般失败；`2` 用法或前置校验失败；`3` 指令文件需人工处理（与 S03 一致）。
- 「环境感知跳过」只允许出现在 UT-S04-17：用例须先在系统临时目录做一次真实符号链接探活，探活成功就执行全部断言。探活失败且平台是 Windows 时才允许上报 `skip`，原因字段必须写明「环境不具备原生符号链接特权（Windows 未开开发者模式）」，并照常断言 `worktree.sh create` 以 1 退出且已回滚。其他任何平台、任何情况下上报 `skip` 一律视为失败。

## 一、单元测试用例

### 1.1 解释器发现（来源：详细设计第 2 节）

| ID | 描述 | 来源 | 前置条件 | 输入 | 预期输出 |
|----|------|------|---------|------|---------|
| UT-S04-01 | 占位桩被跳过 | 详细设计第 2 节 | PATH 首位是解释器桩目录 | 在假项目执行 sync，再执行 `team.sh start --goal G --channel manual --exec 1` | 两者退出码均为 0；指令文件含标记块；手动清单含启动命令；输出不含商店提示文本 |
| UT-S04-02 | 四个脚本逐个在占位桩下工作 | 详细设计第 2 节 | 同上 | 依次执行 `team.sh`（手动清单启动）、`sync.sh`、`permissions.sh`、`malp claim 1 --as x` | 四个都以 0 退出，产出与正常环境下逐字一致 |
| UT-S04-03 | `MALP_PYTHON` 指定生效 | 详细设计第 2 节 | 精简 PATH，上面没有任何 Python | 设 `MALP_PYTHON` 为真实解释器的绝对路径后执行 sync | 退出码 0，注入完成 |
| UT-S04-04 | `MALP_PYTHON` 指向不可执行的值 | 详细设计第 2 节 | 同上 | 设 `MALP_PYTHON` 为不存在的路径，分别执行 sync 与 `team.sh start` | 两者退出码均为 2；输出含「未找到可执行的 Python 3」与「MALP_PYTHON」；指令文件与账本字节不变 |
| UT-S04-05 | 全链不可用时无副作用 | 详细设计第 2 节 | 精简 PATH，没有设置 `MALP_PYTHON` | 依次执行 sync、`team.sh start`、`permissions.sh`、`malp status` | 四个都退出码 2，输出含「未找到可执行的 Python 3」；假项目内没有文件被创建或改写 |
| UT-S04-06 | 四份发现函数逐字一致 | 详细设计第 2 节 | 无 | 读取 `team.sh`、`sync.sh`、`permissions.sh`、`malp` | 四个文件里 `malp_find_python` 的函数体逐字相同 |

### 1.2 标准流编码（来源：详细设计第 4 节）

| ID | 描述 | 来源 | 前置条件 | 输入 | 预期输出 |
|----|------|------|---------|------|---------|
| UT-S04-07 | 独立脚本的标准流 | 详细设计第 4 节 | GBK 环境 | 在假项目执行 `lint.py status`、`lint.py claim 1 --as x`、`lint_skills.py`，再用共享 runner 输出一条带 ✓ 的结果 | 标准输出与标准错误均为合法 UTF-8 且含中文或 ✓；退出码与正常环境一致 |
| UT-S04-08 | Bash 内嵌脚本的标准流 | 详细设计第 4 节 | GBK 环境 | 执行 sync（含一个需人工处理的指令文件）与 `permissions.sh` | 结论行为合法 UTF-8；退出码与正常环境一致 |
| UT-S04-09 | 子进程输出按 UTF-8 解码 | 详细设计第 4 节 | GBK 环境；herdr 桩返回的 JSON 带非 ASCII 字段（如终端标题「架构师✓」） | `team.sh start --goal G --channel herdr --exec 1` | 30 秒内以 0 结束；桩日志里有 `agent start` 与 `agent prompt` 调用 |

### 1.3 换行（来源：详细设计第 5 节）

| ID | 描述 | 来源 | 前置条件 | 输入 | 预期输出 |
|----|------|------|---------|------|---------|
| UT-S04-10 | 指令文件保持原有换行 | 详细设计第 5 节 | 两份 CRLF 的 `AGENTS.md`：一份无标记，一份是登记表里最新历史版本的块；另有两份对应的 LF 文件 | 各执行一次 sync | CRLF 文件处理后仍为 CRLF，全文每个换行都是 `\r\n`；LF 文件处理后仍为 LF，不含 `\r` |
| UT-S04-11 | 新建文件为 LF | 详细设计第 5 节 | 假项目没有 `AGENTS.md` | 依次执行 sync（新建 `AGENTS.md`）、`team.sh start`（写状态文件）、`lint.py answer 1 1 "答复" --as y --role 监督` | 三个写出的文件都不含 `\r` |
| UT-S04-12 | 账本保持原有换行 | 详细设计第 5 节 | 一份 CRLF 账本与一份 LF 账本，各含一条可认领条目 | 各执行认领、回执、落审查结论、归档，每一步之后跑一次 `lint.py` 校验 | 每一步之后校验都通过；CRLF 账本及其归档追加段仍为 CRLF；LF 账本保持 LF |
| UT-S04-13 | 混合换行按首个行尾归一 | 详细设计第 5 节 | 账本首行以 CRLF 结尾，其后混有 LF 行 | 执行认领 | 写回后全文统一为 CRLF |
| UT-S04-14 | 仓库换行规则 | 详细设计第 5 节 | 无 | 读仓库的 `.gitattributes`，并执行 `git ls-files --eol` | 自有区块存在，覆盖 `*.sh`、`*.py`、`bin/**`、协议技能目录、`agent-collab/scripts/**`、`agent-collab/templates/**`；协议脚本、Python 脚本与命令行的索引与工作区换行均为 LF |

### 1.4 符号链接完整性（来源：详细设计第 6 节、第 7 节、第 12 节）

| ID | 描述 | 来源 | 前置条件 | 输入 | 预期输出 |
|----|------|------|---------|------|---------|
| UT-S04-15 | worktree 建不出链接即回滚 | 详细设计第 6 节 | 链接桩在 PATH 首位；假项目是 git 仓库且已铺设 | `worktree.sh create 7-demo` | 退出码 1；输出含「无法创建符号链接」与「已回滚」；隔离区目录与分支都不存在；主树账本字节不变 |
| UT-S04-16 | enter 不覆盖副本 | 详细设计第 6 节 | 正常创建隔离区后，把其中一个链接换成含内容的普通文件 | `worktree.sh enter 7-demo` | 退出码 1；该文件内容不变；输出含「不是符号链接」 |
| UT-S04-17 | 正常路径回归（环境感知） | 详细设计第 6 节 | 无；用例先做真实符号链接探活 | 依次执行 create、enter、remove | 探活成功时：五项都是指向主树的真符号链接；输出与现行一致；remove 后隔离区与分支被清理。探活失败且平台是 Windows 时：上报 `skip`，原因写明环境不具备原生符号链接特权，并断言 `worktree.sh create` 以 1 退出、已回滚（同 UT-S04-15）。其余情况一律失败 |
| UT-S04-18 | 安装器回退为拷贝 | 详细设计第 7 节 | 链接桩在 PATH 首位；临时 HOME | `install.sh --cli claude`，再运行一次，再 `--uninstall` | 首次退出码 0，目标是带溯源标记的目录且标记含回退原因，输出含「已改为拷贝安装」；第二次退出码 0 且没有产生新的备份目录；卸载成功 |
| UT-S04-19 | 安装器拷贝幂等 | 详细设计第 7 节 | 临时 HOME；已用 `--mode copy` 安装 | 再运行 `--mode copy`；改动目标里的一个文件后再运行 | 第一次输出含「已是最新」且没有备份；第二次产生备份并把该文件恢复为源内容 |
| UT-S04-20 | 两个安装渠道互不认领 | 详细设计第 12 节 | 临时 HOME | 先用 `malpctl install --agent claude-code`，再 `install.sh --cli claude --uninstall`；反向再做一遍（先 `install.sh --mode copy`，再 `malpctl uninstall`） | 两种反向操作都拒绝并提示先在原渠道卸载；目录与标记字节不变 |
| UT-S04-46 | 已安装副本里的安装器拒绝运行 | 详细设计第 7 节 | 临时目录里的一份技能副本，根目录带溯源标记，`scripts/install.sh` 在其中；临时 HOME | `bash <副本>/scripts/install.sh --cli claude` | 非 0 退出；输出含「malpctl install」与在源仓库运行的指引；临时 HOME 下没有创建任何链接或目录；副本字节不变 |

### 1.5 账本互斥锁（来源：详细设计第 8 节）

| ID | 描述 | 来源 | 前置条件 | 输入 | 预期输出 |
|----|------|------|---------|------|---------|
| UT-S04-21 | msvcrt 路径的四个写子命令 | 详细设计第 8 节 | 导入 `lint.py` 之前把 `fcntl` 置空、把 `msvcrt` 换成记录调用的桩 | 依次执行认领、回执、归档、改派各一次 | 四次都写入成功；桩的加锁与解锁各调用一次；输出不含「未加互斥锁」 |
| UT-S04-22 | 两种锁都不可用时降级 | 详细设计第 8 节 | `fcntl` 与 `msvcrt` 都置空 | 执行认领 | 输出含「未加互斥锁」；认领照常写入 |
| UT-S04-23 | 拿不到锁时超时报错 | 详细设计第 8 节 | `msvcrt` 桩的加锁恒失败；等待上限设为 1 秒 | 执行认领 | 重试到上限后以非 0 退出，错误信息含「锁」；账本字节不变 |

### 1.6 统一入口与铺设脚本（来源：详细设计第 3 节、第 9 节、第 11 节）

| ID | 描述 | 来源 | 前置条件 | 输入 | 预期输出 |
|----|------|------|---------|------|---------|
| UT-S04-24 | malp 的转发与参数透传 | 详细设计第 3 节 | 已铺设的假项目 | `malp --help`；`malp status` 与 `lint.py status`；`malp lint status`；`malp check agent-collab/TASKS.md`；`malp claim 1 --as x`；`malp worktree`（缺参数） | 帮助退出码 0 并列出全部子命令；两种查状态的输出与直接调用 `lint.py` 一致；`check` 与 `claim` 的效果与直接调用一致；缺参数时退出码与被转发脚本一致 |
| UT-S04-25 | malp 未知子命令 | 详细设计第 3 节 | 同上 | `malp nosuch` | 退出码 2，输出用法 |
| UT-S04-26 | init.sh 铺设新项目 | 详细设计第 9 节 | 一个空项目，已有 `CLAUDE.md` | `init.sh <项目>` | 模板目录文件齐备；四件套在 `agent-collab/` 根；问询目录存在；9 个脚本可执行；`AGENTS.md` 与 `CLAUDE.md` 都含标记块；`.gitignore` 含四行反向规则且各只出现一次；铺出的文件不含 `\r`；输出含上岗词、风险警告、`permissions.sh` 的命令，且 `.claude/settings.json` 没有被创建或改写 |
| UT-S04-27 | init.sh 幂等与 dry-run | 详细设计第 9 节 | 已用 `init.sh` 铺设的项目 | 再运行一次；另对一个空项目用 `--dry-run` | 再运行后项目内文件字节不变、退出码 0；`--dry-run` 后空项目内没有文件被创建 |
| UT-S04-28 | init.sh 对 OpenLogos 项目 | 详细设计第 9 节 | 项目含 `logos/logos.config.json`，`.gitignore` 含 OpenLogos 托管区块 | `init.sh <项目>` | `.gitignore` 与 `logos/logos.config.json` 字节不变；输出含四行规则、须写在托管区块之外的说明、「未完成」；主控协议声明追加在标记块之外 |
| UT-S04-29 | init.sh 对已铺设项目 | 详细设计第 9 节 | 两份已铺设的项目：协议头正确；协议头被改 | 各执行一次 `init.sh` | 第一份账本字节不变且完成了同步；第二份非 0 退出、列出冲突文件、账本字节不变 |
| UT-S04-30 | init.sh 带 `--permissions` | 详细设计第 9 节 | 已铺设的假项目 | `init.sh <项目> --permissions` | 白名单写入的结果与直接运行 `permissions.sh` 一致 |
| UT-S04-31 | 白名单 14 条 | 详细设计第 11 节 | 临时项目 | 执行 `permissions.sh --tool claude` 两次 | 白名单含 `Bash(bash agent-collab/scripts/malp *)` 与 `Bash(bash */agent-collab/scripts/malp *)`，原有 12 条仍在；第二次运行不产生改动 |

### 1.7 注入段升级（来源：详细设计第 10 节）

| ID | 描述 | 来源 | 前置条件 | 输入 | 预期输出 |
|----|------|------|---------|------|---------|
| UT-S04-32 | 历史版本块升级 | 详细设计第 10 节 | 两份 `AGENTS.md`：一份是登记表里最新历史版本的块；一份同版本且标题后夹两行自定义内容 | 各执行一次 sync | 第一份等于新块；第二份是新块加保留下来的两行，顺序不变 |
| UT-S04-33 | 前几条加自定义条目仍需人工处理 | 详细设计第 10 节 | `AGENTS.md` 是「最新历史版本的前 7 条、3 行自定义条目、后续章节」 | 执行 sync | 文件字节不变；输出含「需人工处理」；退出码 3 |

### 1.8 npm 命令行与打包（来源：详细设计第 12 节、第 13 节）

| ID | 描述 | 来源 | 前置条件 | 输入 | 预期输出 |
|----|------|------|---------|------|---------|
| UT-S04-34 | malpctl install | 详细设计第 12 节 | 临时 HOME | `malpctl install --agent claude-code,codex,agents` | `~/.claude/skills/<技能名>/` 与 `~/.agents/skills/<技能名>/` 各一份；都带溯源标记（包名、版本、文件哈希清单）；文件与包内字节一致、脚本可执行、不含 `\r`；`codex` 与 `agents` 指向同一目录只装一份 |
| UT-S04-35 | install 幂等与更新 | 详细设计第 12 节 | 已安装且与包内一致 | 再运行一次；改动一个已装文件后再运行 | 第一次输出含「已是最新」且文件字节不变；第二次把该文件恢复为包内内容 |
| UT-S04-36 | install 对无标记目录拒绝 | 详细设计第 12 节 | 目标目录已存在且没有溯源标记 | 不带 `--force` 运行；再带 `--force` 运行 | 第一次拒绝，目录字节不变；第二次先把原目录整体备份再覆盖 |
| UT-S04-37 | install 的 dry-run 与缺省推断 | 详细设计第 12 节 | 三个临时 HOME：只有 `.claude`；没有任何技能目录；任意一个 | `--dry-run`；不带 `--agent` 分别在三个 HOME 下运行 | `--dry-run` 零落盘；只有 `.claude` 时只装 claude-code；什么都没有时装 claude-code 与 codex |
| UT-S04-38 | malpctl uninstall | 详细设计第 12 节 | 一个带标记的目录与一个不带标记的目录 | `malpctl uninstall --agent claude-code` | 带标记的被删除；不带标记的保留 |
| UT-S04-39 | malpctl doctor | 详细设计第 12 节 | PATH 首位是解释器桩目录；临时 HOME | `malpctl doctor` | 输出含平台与支持等级、Node 版本、每个 Python 候选的探活结果（`python3` 标为不可用、真实解释器标为可用）、Bash 解析结果、技能安装状态；退出码 0；没有文件被写入 |
| UT-S04-40 | init 与 sync 的转发与 Bash 定位 | 详细设计第 12 节 | 三个假 Bash 路径：记录参数的；名为 `System32/bash.exe` 的；不存在的 | 分别设 `MALP_BASH` 后执行 `malpctl init <项目>` 与 `malpctl sync <项目>` | 第一种下假 Bash 收到 `init.sh` 或 `sync.sh` 与对应参数；第二种被拒绝；第三种退出码 1 且输出含 `CLAUDE_CODE_GIT_BASH_PATH` |
| UT-S04-41 | 无参数只打印帮助 | 详细设计第 12 节 | 临时 HOME | `malpctl` | 退出码 0，输出用法；HOME 下没有文件被创建 |
| UT-S04-42 | pack-check | 详细设计第 12 节 | 无 | `npm run pack:check` | 退出码 0 |
| UT-S04-43 | pack-check 的自检 | 详细设计第 12 节 | 无 | `node scripts/pack-check.js --self-test` | 逐个制造以下违规，每一种都被查出：多出的文件、CRLF、丢失可执行位、超长的 `compatibility`、本机绝对路径、疑似凭据、缺 `LICENSE`、`bin` 映射的目标缺失；自检自身退出码 0 |
| UT-S04-44 | 持续集成工作流 | 详细设计第 13 节 | 无 | 读 `.github/workflows/ci.yml` | 文件存在；矩阵含 `ubuntu-latest`、`macos-latest`、`windows-latest`；四个预跑脚本都出现在步骤里 |

### 1.9 并入的小瑕疵（来源：详细设计第 15 节）

| ID | 描述 | 来源 | 前置条件 | 输入 | 预期输出 |
|----|------|------|---------|------|---------|
| UT-S04-45 | 用法说明与承载位置互斥 | 详细设计第 15 节 | 已铺设的假项目 | `team.sh`（无参数）；`team.sh start --goal G --pane wR:p1 --workspace current --channel manual --exec 1` | 用法文本列出 `--model`、`--arch-model`、`--exec-model`、`--workspace`、`--pane`、`--name-prefix`，并注明 `--goal` 可省略；第二条命令退出码 2 且没有副作用 |

## 二、场景测试用例

### 2.1 主路径：铺设到归档的端到端

| ID | 描述 | 覆盖 Steps | 前置条件 | 操作序列 | 预期结果 |
|----|------|-----------|---------|---------|---------|
| ST-S04-01 | 统一入口跑通全流程 | 详细设计第 3 节、第 9 节 | 一个空 git 项目 | `init.sh` 铺设；向账本贴一条可认领条目；`malp claim 1 --as x`；`malp ack 1 'ACK(done): 证据' --as x`；落审查结论；`malp archive 1` | 铺设完整；认领与回执落在条目块内；归档条目出现在 `ARCHIVE.md`，账本里该条目被移除；账本与归档不含 `\r`；产生一条 `malp-archive: 1` 提交 |

### 2.2 人工验证用例（[manual]）

> 以下用例依赖真实 herdr 或真实发布环境，标记为 [manual]。`openlogos verify` 不将其计入覆盖率，也不会报告为未覆盖。

| ID | 描述 | 覆盖 Steps | 验证方式 |
|----|------|-----------|---------|
| ST-S04-02 [manual] | Windows 上真实 herdr 信道冒烟 | 详细设计第 1 节 | 在装有 herdr 的 Windows 上用 Git Bash 执行 `team.sh start --workspace current --layout split --exec 1`，随后 `stop`；人工核对团队是否被拉起、`stop` 后宿主格子是否存活。不承诺通过，只要求如实记录结果 |
| ST-S04-03 [manual] | npm 发布演练核对 | 详细设计第 12 节 | operator 执行 `npm publish --access public --dry-run`，人工核对文件清单与版本号 |

## 三、覆盖度校验

- [x] 解释器发现：UT-S04-01、UT-S04-02、UT-S04-03、UT-S04-04、UT-S04-05、UT-S04-06
- [x] 标准流编码：UT-S04-07、UT-S04-08、UT-S04-09
- [x] 换行：UT-S04-10、UT-S04-11、UT-S04-12、UT-S04-13、UT-S04-14
- [x] 符号链接完整性与安装器：UT-S04-15、UT-S04-16、UT-S04-17、UT-S04-18、UT-S04-19、UT-S04-20、UT-S04-46
- [x] 账本互斥锁：UT-S04-21、UT-S04-22、UT-S04-23
- [x] 统一入口与铺设脚本：UT-S04-24、UT-S04-25、UT-S04-26、UT-S04-27、UT-S04-28、UT-S04-29、UT-S04-30、UT-S04-31
- [x] 注入段升级：UT-S04-32、UT-S04-33
- [x] npm 命令行与打包：UT-S04-34、UT-S04-35、UT-S04-36、UT-S04-37、UT-S04-38、UT-S04-39、UT-S04-40、UT-S04-41、UT-S04-42、UT-S04-43、UT-S04-44
- [x] 并入的小瑕疵：UT-S04-45
- [x] 端到端：ST-S04-01
- [x] 仅能在真实环境验证的：ST-S04-02、ST-S04-03

## 四、验收条件追溯

| AC ID | 验收条件 | 覆盖用例 |
|-------|---------|---------|
| S04-AC-01 | 协议脚本不依赖 `python3` 这个名字 | UT-S04-01、UT-S04-02、UT-S04-03、UT-S04-04、UT-S04-05、UT-S04-06 |
| S04-AC-02 | 输出始终是 UTF-8 | UT-S04-07、UT-S04-08、UT-S04-09 |
| S04-AC-03 | 不翻转已有文件的换行，新文件为 LF | UT-S04-10、UT-S04-11、UT-S04-12、UT-S04-13、UT-S04-14 |
| S04-AC-04 | 建不出真符号链接时不丢数据、不谎报 | UT-S04-15、UT-S04-16、UT-S04-17、UT-S04-18、UT-S04-19、UT-S04-46 |
| S04-AC-05 | 两个安装渠道互不破坏对方的安装 | UT-S04-20 |
| S04-AC-06 | 账本写入在支持的平台上都有互斥锁 | UT-S04-21、UT-S04-22、UT-S04-23 |
| S04-AC-07 | 有一条三平台一致的协议命令入口 | UT-S04-24、UT-S04-25、ST-S04-01 |
| S04-AC-08 | 铺设可脚本化完成，需人工处理项被明确列出 | UT-S04-26、UT-S04-27、UT-S04-28、UT-S04-29、UT-S04-30、UT-S04-31 |
| S04-AC-09 | 已铺设项目的注入段可安全升级 | UT-S04-32、UT-S04-33 |
| S04-AC-10 | npm 包可安装、可卸载、可诊断，发布内容受机器检查 | UT-S04-34、UT-S04-35、UT-S04-36、UT-S04-37、UT-S04-38、UT-S04-39、UT-S04-40、UT-S04-41、UT-S04-42、UT-S04-43、ST-S04-03 |
| S04-AC-11 | 三个平台上有持续集成证据 | UT-S04-44 |
| S04-AC-12 | 并入的小瑕疵已修 | UT-S04-45 |
