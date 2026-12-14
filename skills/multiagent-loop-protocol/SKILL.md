---
name: multiagent-loop-protocol
description: MALP 多智能体循环协议（malp/v1）——让 Claude Code、Codex、Gemini 等 CLI agent 在同一项目按「架构师-监督-执行」协作：operator 定目标 → 架构师拆依赖图 + team.sh 一键拉起团队 → 派单、认领、ACK 回执、独立复验、里程碑复核、归档交付。触发词：多 agent 协作 / agent 协作协议 / multi-agent loop / MALP / 监督执行协作 / 架构师编排 / 团队拉起 / 全流程开发 / blackboard 协作替代 / agent collaboration protocol / dual-loop
license: Apache-2.0
compatibility: Git 与 Bash 必需；Python 3.8 及以上；自动拉起团队另需 herdr 与受支持的 CLI（Claude Code、Codex、Gemini）。Linux 与 WSL 完整支持，macOS 支持，Windows 原生需 Git Bash（有条件支持：worktree 需原生符号链接，herdr 信道未验证缺省落手动清单），无 Git for Windows 的 Windows 不支持。
metadata:
  version: 0.1.0
  protocol: malp/v1
---

# MALP 多智能体循环协议（multiagent loop protocol）

## 用途

- 在任意项目里让多个 CLI agent 工具（Claude Code / Codex / Gemini 等）协作开发而不互相踩踏
- 解决三个问题：**分工提效**（强模型监督派单 + 执行模型干活）、**交付质量**（独立复验、诚实声明）、**并行防撞**（认领、署名、隔离工作区）
- 信道全部 = 文件 + git + CLI，不依赖任何特定 harness / 引擎 / 服务；设计提炼自 OLP（octoscode 的 Outer-Loop Protocol）并全面直白化命名
- 本 skill 是**入口**：init 把协议资产铺进目标项目后，各 agent 从项目文件读协议上岗（Claude 的 skill 对 Codex 不可见，协议必须落成项目文件）

## 平台支持矩阵

| 平台 | 等级 | 范围与限制 |
|---|---|---|
| Linux | 完整支持 | 已在本机验证 |
| WSL | 完整支持 | 已在本机验证 |
| macOS | 支持 | 静态核查通过；真实运行证据来自持续集成 |
| Windows 原生 + Git Bash | 有条件支持 | 账本、同步、安装、铺设、手动拉起可用；worktree 隔离区需要能创建原生符号链接；herdr 信道未验证，缺省落手动清单 |
| Windows 原生，无 Git for Windows | 不支持 | Claude Code 改用 PowerShell 工具，协议脚本依赖 POSIX shell |

前提：Git、Bash、Python 3.8 及以上；自动拉起团队另需 herdr 与受支持的 CLI（Claude Code、Codex、Gemini）。

### Windows 注意事项

- 协议命令一律在 Git Bash 里执行，不支持 PowerShell。
- worktree 隔离区需要能创建原生符号链接；建不出时脚本会回滚并报错（刚建的隔离区与分支一并删除）。处置办法二选一：Windows 开启「开发者模式」并在 Git Bash 里设 `MSYS=winsymlinks:nativestrict`；或不用隔离区，在主树内串行协作。
- herdr 信道未在 Windows 上验证：team.sh 缺省落手动清单（operator 逐 agent 人工拉起）。
- 安装器建不出真链接时自动改为拷贝安装；升级时重跑安装命令。

## 协议速览（30 秒）

- **角色**：`operator`（人：定目标/终审/审批/可直派）→ `架构师`（architect：目标拆依赖图/拉起团队/里程碑复核/交付汇报——监督角色的规划形态，同受 R1-R9 约束）→ `监督 agent`（supervisor：拆单/唤醒/复验/裁决/归档）→ `执行 agent`（executor：认领/执行/ACK）
- **账本**：`agent-collab/TASKS.md`（进行中条目，唯一权威）+ `ARCHIVE.md`（归档历史，进 git）
- **回执定式**：`CLAIM(执行(x)): <unix 秒级整数>`（认领）与 `ACK(done|wontdo|blocked): 说明 —— 署名`（交付/异议/阻塞）——均经 `lint.py claim|ack` 代落
- **规则 R1-R10**（要点）：R1 ACK 定式与 wontdo 分歧规则（监督只能接受或升级 operator，不得重复打回）；R2 诚实验证声明（verified/partially/unverified，复验不符即违例）；R3 升级分级（执行自决→监督裁决→operator 裁决，权限动作永远归人）；R4 工作区共存（只 add 自己文件、禁 `git add -A`、运行态五件套永远经 `agent-collab/` 路径）；R5 指导幂等（编号条目、归档后不重放、改判显式作废旧条目——经 `lint.py reclaim` 落「作废CLAIM」留痕）；R6 版本协商（`malp/v1`，不一致报错人工处理）；R7 主审登记（OWNERS.md，单主审；问询答复经 `lint.py answer` 须匹配主审登记）；R8 认领与取任务（指派优先；兜底取**优先级最高、同级最小编号**、无 CLAIM、无未消解 ACK、**依赖已归档**条目；先 CLAIM 再动手；长任务周期心跳 NOTIFY.md 防 stale 误判）；R9 写权限三分（执行只追加回执/questions/、监督改结构且改前重读全文、answers/ 仅监督或 operator 经 `lint.py answer` 写、operator 无限制）；R10 编排与全流程闭环（架构师：目标读 GOAL.md → 拆图三律[依赖只指向更小编号天然无环、验收可机械判定、单条目 S/M 不跨模块] → `team.sh start` 拉起团队 → watch 反向唤醒驱动流转 → 复验归档 → 里程碑边界复核 → 全图完成度 100% 产交付汇报上报 operator；push/权限动作永远归人）
- **主从集成（协议嵌套）**：MALP 与宿主工程方法论（如 OpenLogos）双向嵌套——模式一 MALP 主控（**条目即授权凭证**：涉宿主守卫范围条目须写「- 依据: 提案 <slug> 已授权」，agent 无依据先问不动手）；模式二宿主主控（实现阶段 `team.sh --goal` 引用宿主提案，拆图不超提案范围）；三通用规则：主协议显式声明 / 单一变更入口 / 人类确认点永远浮到 operator（详见「协议嵌套（主从集成）」章节）
- **署名三种**：`监督(x)` / `执行(x)` / `operator(<名字>)`，无署名视为非法（名字可含字母数字下划线、空格、连字符、点号，模型名如 `gemini-2.5-pro`、`gpt-5.1` 可直接署名）

## 使用步骤

> 在「统一入口（三平台一致的协议命令）」段落之后、在「已铺设项目获得 skill 升级（同步）」段落之前，新增一段「AI 代理执行 team 管理」，并保留原有统一入口说明。

> **统一入口（三平台一致的协议命令）**：
> `bash agent-collab/scripts/malp status` 查全局视图、`bash agent-collab/scripts/malp claim <条目号> --as <你的名字>` 认领、
> `bash agent-collab/scripts/malp ask --task <条目号> "问题" --tried "已试方案"` 问询；
> `malp ack|archive|answer|reclaim` 转发 lint.py 同名子命令，`malp check [TASKS.md [result.md]]` 校验、
> `malp lint …` 参数原样透传，`malp ask|worktree|watch|team` 转发同目录同名脚本；定位同目录不依赖当前目录，
> 退出码与被转发命令一致，未知子命令打印用法并以 2 退出。直接调用 lint.py / ask.sh 等旧写法继续有效。

> **AI 代理执行 team 管理（由 `/multiagent-loop-protocol` skill 直接调用）**：
> AI 可在当前 Claude Code 会话内通过统一入口代理执行 team 生命周期管理，无需 operator 手动复制命令到 herdr 窗口：
> `bash agent-collab/scripts/malp team status` —— 读取 `.team-state.json` 并输出机器可解析的 JSON，含 `mode`、`anchor_pane`、`workspace_id`、`agents` 等字段；
> `bash agent-collab/scripts/malp team stop` —— 调用 `team.sh stop` 关闭当前项目运行中的团队，不带 `--force`；
> `bash agent-collab/scripts/malp team restart` —— 复用最近一次 `team.sh start` 的参数（由 `.team-state.json.last` 保留）重新拉起团队，GOAL.md 已存在时复用不写；
> `bash agent-collab/scripts/malp team start …` —— 等价于 `team.sh start …`，供 AI 在需要时直接拉起。
> 安全边界：`status` 为只读查询，可无确认执行；`stop`/`restart` 影响用户本地 herdr 窗口，AI 仅在 operator 已明确授权（如「关闭团队」）或当前会话已拉起该团队时执行，且不带 `--force`；遇到无状态文件、状态过期或跨会话操作时报错并提示 operator 手动处理。

> **已铺设项目获得 skill 升级（同步）**：
> `bash skills/multiagent-loop-protocol/scripts/sync.sh [--project <dir>] [--dry-run]`——

## 脚本速查（init 后位于目标项目 `agent-collab/scripts/`）

> 修改 `bash agent-collab/scripts/malp status` 所在行与 `agent-collab/scripts/team.sh start/stop` 所在行，增加 team 代理子命令说明。

| 命令 | 用途 |
|---|---|
| `bash agent-collab/scripts/malp status` / `claim <条目号> --as <你的名字>` / `ack <条目号> 'ACK(done): 说明' --as <你的名字>` / `archive <条目号>` / `answer <条目号> <SEQ> "答复" --as <名> [--role 监督\|operator]` / `reclaim <条目号> --as <新名> --by 监督(x)` / **`team status` / `team stop` / `team restart` / `team start …`** | 统一入口：转发 lint.py 的同名子命令（行为见下各 lint.py 行；`malp check [TASKS.md [result.md]]` 转发校验形态、`malp lint …` 参数原样透传；`malp ask\|worktree\|watch\|team` 转发同目录同名脚本；**`malp team status/stop/restart/start` 供 AI 通过 `/multiagent-loop-protocol` 代理执行 team 生命周期管理**；定位同目录不依赖当前目录，退出码与被转发命令一致，未知子命令打印用法并以 2 退出。直接调用 lint.py 等旧写法继续有效 |
| `agent-collab/scripts/team.sh start --goal "<目标>" [--exec N] [--cli claude\|codex\|gemini] [--arch-cli <cli>] [--exec-cli <cli[,cli...]>] [--model <模型>] [--arch-model <模型>] [--exec-model <模型[,模型...]>] [--workspace new\|current] [--pane <id>] [--name-prefix <前缀>] [--channel auto\|herdr\|manual] [--layout tab\|split] [--cmd-template <模板>] / stop / **status**` | 一键拉起/停止完整开发团队，**并新增 `status` 子命令输出机器可解析的当前团队状态**（GOAL.md 落盘，省略 --goal 复用已有 GOAL.md + 信道：缺省 auto = **herdr 缺省优先**[专用 workspace + agent start --kind + prompt 注入，自动处理首次 trust 确认] → 手动清单，tmux 信道已移除；显式 --channel 不可用即报错不静默降级。布局：tab 独立标签页缺省 / split root 窗口纵向分屏同屏共视[仅 herdr]。按角色 CLI：--arch-cli/--exec-cli，逗号列表按编号轮流——拉起新的 claude 或 codex 混合团队。按角色模型：--model 全体缺省，--arch-model/--exec-model 继承 --model，--exec-model 逗号列表按编号轮流——herdr 经 `-- --model` 单 argv 透传，手动清单拼 `--model '<模型>'`（POSIX 单引号转义）。承载：--workspace 缺省 new 新建 `malp-<项目名>` 工作区；current 附着调用方所在窗口——锚点 --pane 显式优先 → $HERDR_PANE_ID，不回落焦点 pane，新建 pane/tab 带 --no-focus 不抢焦点。命名：agent 名项目级派生 malp-<项目名>-arch / -exec-<N>，--name-prefix 覆盖项目段；启动前按序撞名检查——本团队仍在运行→提示先 stop，目标名被存活 agent 占用→提示换 --name-prefix，状态文件过期→拒绝启动。运行态状态文件 agent-collab/.team-state.json 逐资源即时落盘，stop 后备份为 .team-state.json.last 供 restart 复用。stop：状态文件存在按模式精确清理[attached 只关本次 pane/tab 绝不 workspace close；owned 只关记录的工作区]，无状态文件回退按 label `malp-<项目名>` 查找。模板探测：项目内 `agent-collab/templates/`（init 铺设，优先）→ `$MALP_TEMPLATES` 回退 → 源仓库向上探测；`--cmd-template` 仅手动清单） |

## 注意事项

- **两个安装渠道互不认领**：`malpctl install` 写 `.malpctl-install.json`，`install.sh --mode copy` 写 `.malp-install.json`，标记格式不同、互不认领对方的安装——目标目录里有对方的标记时，安装与卸载都拒绝并提示「这是另一渠道装的，切换渠道请先在原渠道卸载再重装」；带 `--force` 覆盖之前会先如实报出对方的标记再整体备份。经 npm 渠道安装的副本不要运行其中的 install.sh（升级走 `malpctl install` 或经 GitHub）
- **已知局限**（每项括号内为自查/缓解要点）：CLAIM 生效性半机械校验（stale 判定 + `lint.py reclaim` 留痕覆盖失联与换人；防蓄意伪造仍靠监督复核归档署名）；archive 无调用者权限门（复验时核对 ARCHIVE.md 归档条目的审查结论署名）；并发写互斥依赖 fcntl（无 fcntl 平台退化为警告+无锁，单机 unix 环境下 claim/ack/archive/reclaim 已全临界区化）；watch 快照 diff 对完全相同文本行的重复出现不重复告警（CLAIM 含秒级时间戳，实际概率趋零），反向唤醒信道不可用时退化为纯日志（监督需人工轮询 watch.log）；team.sh 拉起两跳降级链（herdr：server running 时专用 workspace `malp-<项目名>` 隔离拉起，agent start 容忍 CLI 冷启动与首次 trust 确认屏——自动 send-keys 选信任后等待就绪再注入上岗词 → 手动清单，tmux 信道已移除）；`--cmd-template` 仅作用于手动清单，且显式传入时全局统一模板（与 per-agent CLI 差异化互斥——不指定则按各 agent 的 CLI 缺省预置 claude/codex/gemini 非交互启动命令），各 CLI 版本差异可能需自行调整；permissions.sh 两侧行为不对称（claude 命令级白名单 vs codex 项目级策略——Codex `untrusted`/known-safe allowlist 已于 0.149 退役，codex 侧仅 trusted 项目生效且首次打开需信任，缺省 `approval_policy = "never"` = 沙箱外命令不再询问——无人值守必需、安全边界由沙箱 workspace-write 承担，交互使用 `--codex-policy on-request` 回退；worktree.sh 已入白名单——R8 并行取任务高频依赖，弹确认即卡死；install.sh 仍不入集——operator 交互场景）；herdr 不可用时落手动清单（operator 逐 agent 复制命令自启，无 agent_status 观测面）；附着依赖调用方 herdr 上下文（`--workspace current` 的锚点只有两个来源：`--pane` 显式指定，或 herdr 注入的 `$HERDR_PANE_ID` 且 `$HERDR_ENV=1`——任何情况下不读取 UI 焦点 pane；`$HERDR_WORKSPACE_ID` 只在 tab 布局用来取工作区 id，不是锚点；脱离 herdr 会话运行 team.sh 时附着参数不可用，先 server running 并在 herdr 窗口内再拉起）；状态文件 `agent-collab/.team-state.json` 不进版本库（被 agent-collab/* 反向忽略规则覆盖，换机器 / clone 后缺失——stop 无状态文件时回退按 label `malp-<项目名>` 查找 owned 工作区，attached 团队跨机器无法精确 stop）；模型名不校验有效性（只做非空 / 无空白 / 不以 `-` 开头的安全校验，不做枚举——写错模型名由各 CLI 启动时报错，agent 可能起不来，核对 CLI 支持的模型名）；AGENTS.md / CLAUDE.md 会被宿主方法论的指令再生成（如 openlogos sync）抹掉 MALP 注入段（恢复路径：重跑 MALP sync.sh 再注入——sync.sh 经注入段标记块识别旧段，运行态 TASKS/NOTIFY 等零触碰）；全图完成度按条目号归并 ARCHIVE.md 与进行中区（同号复用属反模式，统计未定义）；主树内 worktree 断链绕过检测（worktree.sh 一律建在主树外 `.<repo名>-worktrees/`）；反向 ignore 依赖 gitignore re-include 语义（init 后 `git check-ignore -v agent-collab/TASKS.md` 应命中，`git check-ignore -v agent-collab/ARCHIVE.md agent-collab/scripts/lint.py` 应无输出）；注入段与上岗词原是 init 时的快照拷贝，MALP skill 升级后已铺设项目不自动获得新条款——已由 `sync.sh` 一键同步解决（注入段按已知版本逐行替换 + 存量无标记旧段按同一规则迁移 + templates/ 与协议脚本刷新，运行态零触碰；上岗词经模板刷新下次拉起自动生效，运行中团队仍持旧词）。同步的两处已知局限：未识别的注入段（标准条文被改写过，或某版本前几条之后接的是项目自定义条目而不是该版本余下的条文）需要人工处理一次——脚本保持文件原样并以退出码 3 报诊断，不猜不删；历史版本登记表靠人维护，漏登记只会让对应的旧铺设落到需人工处理，不会丢内容（对可能在标记块内写过自定义内容的旧项目，先 `--dry-run` 并备份指令文件）；重跑 init 不会覆盖已铺设资产（直接删 agent-collab/ 重铺会丢失进行中条目，慎用——升级场景一律用 sync.sh）；「依据:」字段是条目任务书的自由文本行（lint 不校验其内容，授权核对是 agent 纪律——模式一下监督复验时须核对条目「依据」与宿主守卫范围一致）。完整评审记录存于本仓库 `logos/changes/archive/20261030-0820-add-agent-collab-skill/reviews/`（skill 分发到目标项目后不可见，故要点已内联如上）
- init 后建议自查：`git status` 确认 ARCHIVE.md/scripts/ 被跟踪、TASKS.md 被忽略
- 黑板式「外环/内环」隐喻的原始实现参考 octoscode 仓库 OLP（`docs/OUTER_LOOP_PROTOCOL.md`）；本协议为模型无关的通用提炼
- 任务条目状态机与全套图示见设计文档（变更提案 design.md：架构图/流程图/时序图/状态机）

## AI 代理执行边界（补充说明）

> 在「注意事项」章节之前新增本节，明确 AI 可代理执行的范围与人类确认点。

### AI 代理执行边界

`/multiagent-loop-protocol` skill 允许 AI 在以下范围内代理执行 team 管理命令：

1. **只读查询（status）**：AI 可无额外确认执行 `malp team status`，仅读取 `.team-state.json`，不写 herdr 状态。
2. **停止（stop）**：AI 仅在以下两种情形之一执行 `malp team stop`：
   - operator 在当前会话明确授权（例如「关闭团队」）；
   - 当前会话内 AI 自己通过 `malp team start` 拉起了该团队。
   stop 不带 `--force`，不关闭不属于本次团队的 pane/tab/workspace。
3. **重启（restart）**：复用 `.team-state.json.last` 中保留的上一次 `start` 参数重新拉起；若参数缺失或过期，报错并提示 operator 手动指定。
4. **拉起（start）**：AI 可直接执行 `malp team start …`，行为与 `team.sh start …` 完全一致；撞名检查、锚点解析等既有安全规则不变。

**始终保留的人类确认点**：删除工作区（`worktree remove --force`）、git push、openlogos merge/verify/archive、权限配置（`permissions.sh`）等仍由 operator 执行，AI 不代行。
