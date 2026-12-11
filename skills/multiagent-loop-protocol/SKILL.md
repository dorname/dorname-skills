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

> **经 npm 安装（得到命令行 malpctl，与 git clone 方式二选一）**：
> `npm install -g @dorname/multiagent-loop-protocol`——命令与 `malpctl help` 的输出一致：
> `malpctl init <项目目录>` 铺设项目（转发包内 init.sh）、`malpctl sync <项目目录>` 同步已铺设项目（转发包内 sync.sh）、
> `malpctl install [--agent 名字[,名字...]|--all] [--force] [--dry-run]` 安装技能到各 agent 的个人技能目录、`malpctl uninstall [--agent ...]` 卸载、
> `malpctl doctor` 只读诊断（平台与支持等级、Node 版本、Git 与各 CLI 可用性、Bash 解析、Python 探活、技能安装状态）、`malpctl version` 打印版本。
> 经 npm 渠道安装的副本，升级走 `malpctl install` 或经 GitHub；**不要运行副本里的 install.sh**。

> **安装到 CLI 个人 skills 目录（本仓库场景，init 之前可选）**：
> `git clone` 本仓库后运行 `bash skills/multiagent-loop-protocol/scripts/install.sh`——缺省软链安装到 claude（`~/.claude/skills/`）与 codex（`~/.codex/skills/`）；
> `--cli claude|codex|agents` 选目标、`--mode copy` 复制安装、`--force` 冲突时备份重装、`--uninstall` 卸载。
> 建不出符号链接时自动改为拷贝安装（升级时重跑安装命令）；断链自动修复；HOME 取脚本内 `${HOME}`，不依赖调用方 `~` 展开。安装后**新开会话**生效。
> 注意：skill 安装只是让 AI 认识本协议；在具体项目里启用协作仍需走下面的 init 铺设。

> **项目铺设（首次启用协作，一条命令替代手工八步）**：
> `bash skills/multiagent-loop-protocol/scripts/init.sh <项目目录> [--permissions] [--dry-run]`——
> 复制模板与协议脚本、写注入段、探测信道、打印上岗指引；逐项「已存在则不覆盖」，幂等。
> 运行后**核对输出里需要人工处理的项**：OpenLogos 项目（项目含 `logos/logos.config.json`）不改
> `.gitignore`（该文件在 OpenLogos 下受保护），把四行反向规则原样打印并说明三点——
> `openlogos ignore add` 不接受以 `!` 开头的反向规则，这四行要由 operator 在一个提案内或手动写入；
> 写入位置必须在 `.gitignore` 里 OpenLogos 托管区块之外，托管区块会被重新渲染，写进去会被抹掉；
> 写进去之前协议可以用，但账本会显示为未跟踪文件，日后新增的协议脚本要用 `git add -f` 才能提交——
> 输出末尾把这一项列为「未完成，需 operator 处理」。`--dry-run` 只打印将做的事。

> **统一入口（三平台一致的协议命令）**：
> `bash agent-collab/scripts/malp status` 查全局视图、`bash agent-collab/scripts/malp claim <条目号> --as <你的名字>` 认领、
> `bash agent-collab/scripts/malp ask --task <条目号> "问题" --tried "已试方案"` 问询；
> `malp ack|archive|answer|reclaim` 转发 lint.py 同名子命令，`malp check [TASKS.md [result.md]]` 校验、
> `malp lint …` 参数原样透传，`malp ask|worktree|watch|team` 转发同目录同名脚本；定位同目录不依赖当前目录，
> 退出码与被转发命令一致，未知子命令打印用法并以 2 退出。直接调用 lint.py / ask.sh 等旧写法继续有效。

> **已铺设项目获得 skill 升级（同步）**：
> `bash skills/multiagent-loop-protocol/scripts/sync.sh [--project <dir>] [--dry-run]`——
> 一键下发升级后的协议资产：AGENTS.md（及 CLAUDE.md / GEMINI.md 等价文件）注入段
> **按内容逐行替换**（只删与已知版本逐字相同的行，项目自定义内容原样保留、相对顺序不变）、
> `agent-collab/templates/` 整目录刷新、9 个协议脚本复制；运行态
> （TASKS/ARCHIVE/OWNERS/NOTIFY/GOAL/questions/answers）零触碰；上岗词经模板刷新，
> 下次 `team.sh start` 拉起自动生效。**认不出就不写**：注入段对不上任何已知版本、多个
> 版本同时命中或起始标记多于一个时，该文件保持原样并报诊断，退出码 3（脚本与模板
> 照常同步）。**项目自定义内容一律写在 `<!-- /MALP malp/v1 -->` 之后**；对可能在
> 标记块内写过自定义内容的旧项目，先 `--dry-run` 并备份指令文件。

### 模式 init — 铺设（首次或新机器，幂等绝不覆盖）

铺设方式：运行 `bash skills/multiagent-loop-protocol/scripts/init.sh [项目目录] [--permissions] [--dry-run]`（项目目录缺省为当前目录），再核对输出里需要人工处理的项（OpenLogos 项目的 `.gitignore` 四行规则，见第 4 步）。`--permissions` 才顺带执行权限配置（第 8 步），缺省只打印该命令并注明需要 operator 同意；`--dry-run` 只打印将做的事，零落盘。脚本行为（幂等，逐项「已存在则不覆盖」）：

1. 若目标项目已有 `agent-collab/`：校验版本头 `malp/v1` 一致——一致则转去执行 `sync.sh` 完成同步；不一致→报错列出冲突文件、不动任何账本（人工处理），跳到第 5 步
2. 复制本 skill 的整个 `templates/` 目录 → `agent-collab/templates/`（**模板源进版本库**：team.sh 模板探测项目内优先，脱离本仓库也能拉起团队）（含 `injection-history.json` 注入段历史版本登记表，供 sync.sh 按内容匹配旧注入段）；四件套 `TASKS.md`、`ARCHIVE.md`、`OWNERS.md`、`NOTIFY.md` 从中铺到 `agent-collab/` 根；创建空 `questions/`、`answers/`
3. 复制协议脚本 → `agent-collab/scripts/` 并 `chmod +x`（脚本随 git 进版本库）：lint.py / team.sh / watch.sh / ask.sh / worktree.sh / permissions.sh / sync.sh / malp / init.sh 共 9 个（install.sh 除外——装机器只服务本 skill 仓库）
4. `.gitignore` 追加反向规则四行（目录需先豁免自身才能 re-include 内容），幂等：
   ```gitignore
   agent-collab/*
   !agent-collab/ARCHIVE.md
   !agent-collab/scripts/
   !agent-collab/templates/
   ```
   **OpenLogos 项目**（项目含 `logos/logos.config.json`）不改 `.gitignore`——该文件在 OpenLogos 下受保护：把四行原样打印并说明三点（`openlogos ignore add` 不接受以 `!` 开头的反向规则，这四行要由 operator 在一个提案内或手动写入；写入位置必须在 `.gitignore` 里 OpenLogos 托管区块之外，托管区块会被重新渲染，写进去会被抹掉；写进去之前协议可以用，但账本会显示为未跟踪文件，日后新增的协议脚本要用 `git add -f` 才能提交），输出的末尾把这一项列为「未完成，需 operator 处理」
5. 指令文件注入：调用同目录的 `sync.sh` 完成注入与资产同步——把 `templates/onboarding.md` 第 1 节注入段追加到 AGENTS.md（及存在的 CLAUDE.md / GEMINI.md 等各 CLI 等价文件；都没有则创建 AGENTS.md）。OpenLogos 项目另在标记块之外追加主控协议声明（已有同标题则跳过）。注入段含主从集成执行适配规则（条目即授权凭证）；宿主方法论项目（如 OpenLogos）建议同时在指令文件声明主控协议（见「协议嵌套（主从集成）」章节）。**主控协议声明等项目自定义内容写在注入段标记块之外**（结束标记 `<!-- /MALP malp/v1 -->` 之后），否则会被同步整段替换掉。**注入段改版的维护规则**：改动 `templates/onboarding.md` 第 1 节后，把上一版整段追加进 `templates/injection-history.json`——内容用 `git show <提交>:skills/multiagent-loop-protocol/templates/onboarding.md` 取第 1 节代码块、去掉首行起始标记，不手抄；当前版本不进登记表。漏登记的后果只是按旧版铺设的项目在同步时落到需人工处理，不会丢内容
6. 信道探测（两态，tmux 信道已移除）：`command -v herdr` 存在且 server running → herdr prompt 注入；否则 → 手动模式（NOTIFY.md 指针 + operator 人工拉起）
7. 打印上岗指引：首行固定「本项目唤醒信道：…」+ `templates/onboarding.md` 的上岗位词 + 直派示例 + **风险警告：进行中条目不进版本库，`git clean -fdx` / 误删 TASKS.md 会丢失未归档条目（已归档历史在 ARCHIVE.md，无损）**
8. （可选，询问 operator 后执行）免确认权限配置：`agent-collab/scripts/permissions.sh`——claude 侧 `.claude/settings.json` 命令级白名单（协议脚本 14 条，含统一入口的两种路径写法，**worktree.sh 必入集**：R8 并行取任务先建 worktree，无人值守弹确认 = 卡死）+ codex 侧 `.codex/config.toml` 项目级策略（**缺省 `approval_policy = "never"`**——无人值守必需，沙箱 workspace-write 兜底；交互使用可 `--codex-policy on-request` 回退）；`--remove` 撤销 / `--dry-run` 预览。**配置权限本身是确认点：必须 operator 明确同意后才写**；白名单只含协议脚本，`git push` / `openlogos *` 等人类确认点命令永远不进白名单

### 模式 architect — 架构师上岗（operator 确定目标后的全流程编排入口）

1. operator 确定目标：`agent-collab/scripts/team.sh start --goal "<目标>" [--exec N] [--cli claude|codex|gemini]`（写入 GOAL.md + 拉起架构师与 N 个执行 agent）。**拉起信道缺省 auto：herdr 缺省优先**（两跳降级链 herdr → 手动清单，tmux 信道已移除），启动输出首行明示当前信道；`--channel herdr|manual` 显式指定时只走该信道、不可用即报错不静默降级。**布局 `--layout tab|split`**：缺省 tab 每 agent 独立标签页；`--layout split` 在 herdr root 窗口纵向分屏（`pane split --direction down` 链式下分）——一个界面同屏观察全团队，仅 herdr 信道适用。**按角色混合 CLI**：`--arch-cli` / `--exec-cli` 分别指定（缺省继承 --cli），`--exec-cli claude,codex` 按编号轮流分配——架构师 claude + 执行 codex 或混合团队。**按角色模型**：`--model <模型>` 全体缺省，`--arch-model` / `--exec-model` 继承 `--model`，`--exec-model glm,minimax` 逗号列表按执行编号轮流——架构师与执行 agent 各配各的模型。**附着当前窗口**：`--workspace current`（缺省 `new` 行为不变）把团队拉进调用方所在窗口，锚点 `--pane <id>` 显式优先、其次调用方 `$HERDR_PANE_ID`，均取不到即报错、绝不回落 UI 焦点 pane，新建 pane/tab 一律 `--no-focus` 不抢 operator 焦点。**项目级命名**：agent 名缺省 `malp-<项目名>-arch` / `malp-<项目名>-exec-<N>`（项目段取仓库根目录名净化），`--name-prefix <前缀>` 覆盖项目段，多项目并行不撞名；启动前按序撞名检查——本团队仍在运行→提示先 stop，目标名被存活 agent 占用→提示换 `--name-prefix`，状态文件过期→拒绝启动先清理。**安全重启**：`--goal` 省略即复用已有 GOAL.md（文件不存在则报错），换模型换窗口一次重启完成；组合示例：`team.sh start --workspace current --model glm --exec-model minimax,gpt`
2. 架构师上岗：读协议资产与 GOAL.md → OWNERS.md 登记主审 → 按 R10 规划三律把目标拆为编号条目依赖图（任务书+验收断言+预算档+优先级+依赖+可选里程碑）写入 TASKS.md；目标含糊或验收不可判定 → 停下向 operator 提问，禁止猜
3. `watch.sh start --notify-cmd`（反向唤醒）；依赖解锁条目被执行 agent 按 R8 自动取走，架构师按 ACK 独立复验 → 审查结论 → `lint.py archive` 归档
4. 里程碑边界（该里程碑条目全归档）：`lint.py status` 查全图完成度，NOTIFY.md 落里程碑复核汇报
5. 全图完成度 100%：产交付汇报（目标达成情况 / ARCHIVE 汇总 / 遗留与建议）上报 operator；收工 `team.sh stop`；push 与权限动作归 operator

### 模式 supervisor — 监督 agent 上岗

1. 读 `agent-collab/` 全部协议资产；在 OWNERS.md 登记主审域（单行追加）
2. `agent-collab/scripts/watch.sh start`（收工 `stop`）
3. 派单：写编号条目（任务书 + 可 grep 验收断言 + 预算档 S/M/L；两体裁不混用：契约引用型或 runbook 型）；改判必须点名作废旧条目
4. 唤醒执行 agent（按 init 探测信道）；**60s 内确认认领响应**（CLAIM 行或 NOTIFY.md 心跳行）才算派单成功；三信道全失败→NOTIFY.md 告警 + 直接上报 operator（附已试信道清单），禁止静默放弃
5. 复验：自验声明不可轻信——独立重跑验收命令 + `lint.py`；警惕赝品（exit code 冒充、wrapper 包装、测试替身冒充生产路径）
6. 落署名审查结论（`审查结论(通过|打回|接受wontdo): 证据 —— 监督(x)`，受控单行追加，**须追加到对应条目块内、与该条目 ACK 相邻**——落到文件尾会落入最后条目块被 archive 拒绝）→ `lint.py archive <条目号>` 归档 → 回执通知执行 agent
7. 并行合并三句：合并由 operator 授权、监督执行；归档与合并解耦（冲突走 R3）；派并行条目前确认改动面不重叠（M 档以内且不同模块）
8. push / 权限类动作：留给 operator，不代按

### 模式 executor — 执行 agent 上岗

1. 读 AGENTS.md 注入段与 TASKS.md 进行中区；启动即在 NOTIFY.md 追加上岗心跳行 `执行(<名字>) 上岗 <unix>`
2. 取任务：**指派条目号优先**；未被指派则取最小编号、无 CLAIM、无未消解 ACK 条目；`lint.py claim <条目号> --as <名字>` 先认领
3. 并行任务先 `worktree.sh create <条目号>-<slug>`（分支与 CLAIM 对应；运行态文件经软链访问主树唯一清单）
4. 执行：异议用 `ACK(wontdo)` 先异议后行动；疑问用 `ask.sh --task N "问题" --tried "已试"`（每任务限 3 次）；卡死 `ACK(blocked)`（必含解除条件）
5. 交付：自验并声明级别（R2）→ 只 commit 不 push + result.md（六字段模板 `templates/result.md`）→ `lint.py ack <条目号> 'ACK(done): 证据' --as <名字>`
6. 落回执后自跑 `lint.py`，非零自行修正再收工

### 协议嵌套（主从集成）— 与宿主工程方法论共存

MALP 管 agent 协作编排（谁来做、怎么协调）；宿主工程方法论（如 OpenLogos）管工作流规格（做什么、凭什么改、怎么追溯）。两维度正交，可双向嵌套：**任何时刻只有一条主控制流，副协议是主控制流某个节点上被调用的执行子程序**；调用边界固定两件事——交接输入（主协议工件 → 副协议输入）与汇聚输出（副协议验收 → 主协议判据）。

**三条通用规则**：

1. **主协议声明**：项目里谁是控制流主人由显式声明决定（AGENTS.md/CLAUDE.md 注入段或 GOAL.md 一行，如「主控协议：MALP」/「主控协议：OpenLogos，MALP 为实现引擎」）；各角色上岗先读声明再决定行为。
2. **单一变更入口**：MALP 主时入口 = operator 定目标（派单即授权）；宿主方法论主时入口 = 该方法论的变更守卫（如 OpenLogos guard）。任何时刻只有一个。
3. **人类确认点永远浮到 operator**：嵌套再深也不允许 agent 代行权（merge/verify/archive/push）；agent 只能在派单边界核对前置状态是否满足。

**模式一：MALP 主控 ⊃ 宿主方法论为 agent 内部干活规范**

- 难点：被派单的 agent 无权运行宿主变更入口（如 `openlogos change` 是人类确认点）→ 会卡死或违规。
- 解法 = **条目即授权凭证**：架构师派单前核对宿主前置已由 operator 满足（提案已建/已 merge/守卫存在），涉宿主守卫范围的条目任务书写「- 依据: 提案 <slug> 已授权，本条目在其范围内」。
- 执行适配（已进注入段第 8 条）：条目含「依据」→ 视为已授权，改动范围以条目为准；项目有宿主守卫而条目无「依据」→ 先 `ask.sh` 问监督，禁止动手。
- 宿主方法论的人类确认点不上移丢失：架构师只在派单边界核对状态，行权仍归 operator。

**模式二：宿主方法论主控 ⊃ MALP 为实现引擎**

- 触发点：宿主流程进入实现阶段（如 OpenLogos Step 5）时，operator 授权后 `agent-collab/scripts/team.sh start --goal "按 <提案路径>/tasks.md 实现"`（GOAL.md 自由文本，脚本零改动）。
- 架构师纪律（已进上岗词）：拆图以该提案任务清单为输入，条目不得超出提案范围；发现范围外工作 → 上报 operator，禁止把新变更意图藏进任务切片。
- 宿主守卫天然是条目范围上界（执行 R4「只 add 自己文件」天然兼容）。
- **两级验收语义分开**：MALP 条目归档 = 任务级完成；宿主 verify/archive = 工程级闭环；全图完成度 100% ≠ 宿主归档，交付汇报须明示宿主流程状态。

## 脚本速查（init 后位于目标项目 `agent-collab/scripts/`）

| 命令 | 用途 |
|---|---|
| `scripts/install.sh [--cli claude\|codex\|agents\|both] [--mode link\|copy] [--force] [--uninstall]` | 安装本 skill 到 CLI 个人 skills 目录（缺省 both=claude+codex 软链；断链自动修复；冲突默认拒绝、--force 先 mv 备份绝不删用户数据；copy 模式带 .malp-install.json 溯源；安装后校验失败自动回滚） |
| `agent-collab/scripts/permissions.sh [--tool claude\|codex\|both] [--project <dir>] [--codex-policy on-request\|never] [--remove] [--dry-run]` | 协作脚本免确认权限配置（claude：settings.json permissions.allow 命令级白名单 14 条，含统一入口的两种路径写法——worktree.sh 必入集，保留用户既有配置；codex：config.toml 项目级策略标记块，缺省 `approval_policy = "never"` 无人值守必需[沙箱兜底]、`--codex-policy on-request` 交互回退——Codex 无命令级白名单，untrusted 已退役；幂等可撤销；白名单绝不含 git push / openlogos 等人类确认点命令） |
| `agent-collab/scripts/sync.sh [--project <dir>] [--dry-run]` | 已铺设项目同步 skill 升级：注入段**按内容逐行替换**——段区域按纯机械规则定位（有结束标记到结束标记为止；没有则跳过起始标记后第一个二级标题、到再下一个二级标题之前或文件末尾），区域内各行与已知版本（当前注入段 + `templates/injection-history.json` 登记的历史版本）贪心最左逐行匹配，恰好一个候选完全命中才处理；升级只删命中行、起止标记行与夹在相邻命中行之间的纯空行，项目自定义内容原样保留；已是最新但块内有非标准行只提示；未识别、多候选、多起始标记一律不写并报诊断（行号范围、最接近的候选、首个对不上的位置）；templates/ 整目录刷新、9 协议脚本复制（install.sh 除外）；AGENTS.md 必处理 + 存在的 CLAUDE.md/GEMINI.md 等价文件；**运行态零触碰**；dry-run 零落盘且结论与退出码同实际执行；目标 TASKS.md 版本头 malp/v1 校验，冲突拒绝写入。退出码：0 全部处理完（含仅提示）/ 1 IO 失败 / 2 用法或前置校验失败 / 3 有指令文件需人工处理（脚本与模板照常同步） |
| `agent-collab/scripts/init.sh [项目目录] [--permissions] [--dry-run]` | 一键铺设（幂等不覆盖）：模板与四件套账本、问询目录、协议脚本 9 个加可执行位、.gitignore 反向规则（OpenLogos 项目不改、打印规则并列为「未完成，需 operator 处理」）、经同目录 sync.sh 注入与资产同步、信道探测、上岗指引；已铺设项目校验版本头一致转同步、不一致报错列出冲突文件不动账本；带 --permissions 才执行权限配置，缺省只打印该命令并注明需 operator 同意；--dry-run 只打印将做的事 |
| `bash agent-collab/scripts/malp status` / `claim <条目号> --as <名字>` / `ack <条目号> 'ACK(done): 说明' --as <名字>` / `archive <条目号>` / `answer <条目号> <SEQ> "答复" --as <名> [--role 监督\|operator]` / `reclaim <条目号> --as <新名> --by 监督(x)` | 统一入口：转发 lint.py 的同名子命令（行为见下各 lint.py 行；`malp check [TASKS.md [result.md]]` 转发校验形态、`malp lint …` 参数原样透传；`malp ask\|worktree\|watch\|team` 转发同目录同名脚本；定位同目录不依赖当前目录，退出码与被转发命令一致，未知子命令打印用法并以 2 退出；直接调用 lint.py 等旧写法继续有效） |
| `agent-collab/scripts/team.sh start --goal "<目标>" [--exec N] [--cli claude\|codex\|gemini] [--arch-cli <cli>] [--exec-cli <cli[,cli...]>] [--model <模型>] [--arch-model <模型>] [--exec-model <模型[,模型...]>] [--workspace new\|current] [--pane <id>] [--name-prefix <前缀>] [--channel auto\|herdr\|manual] [--layout tab\|split] [--cmd-template <模板>] / stop` | 一键拉起/停止完整开发团队（GOAL.md 落盘，省略 --goal 复用已有 GOAL.md + 信道：缺省 auto = **herdr 缺省优先**[专用 workspace + agent start --kind + prompt 注入，自动处理首次 trust 确认] → 手动清单，tmux 信道已移除；显式 --channel 不可用即报错不静默降级。布局：tab 独立标签页缺省 / split root 窗口纵向分屏同屏共视[仅 herdr]。按角色 CLI：--arch-cli/--exec-cli，逗号列表按编号轮流——拉起新的 claude 或 codex 混合团队。按角色模型：--model 全体缺省，--arch-model/--exec-model 继承 --model，--exec-model 逗号列表按编号轮流——herdr 经 `-- --model` 单 argv 透传，手动清单拼 `--model '<模型>'`（POSIX 单引号转义）。承载：--workspace 缺省 new 新建 `malp-<项目名>` 工作区；current 附着调用方所在窗口——锚点 --pane 显式优先 → $HERDR_PANE_ID，不回落焦点 pane，新建 pane/tab 带 --no-focus 不抢焦点。命名：agent 名项目级派生 malp-<项目名>-arch / -exec-<N>，--name-prefix 覆盖项目段；启动前按序撞名检查——本团队仍在运行→提示先 stop，目标名被存活 agent 占用→提示换 --name-prefix，状态文件过期→拒绝启动。运行态状态文件 agent-collab/.team-state.json 逐资源即时落盘。stop：状态文件存在按模式精确清理[attached 只关本次 pane/tab 绝不 workspace close；owned 只关记录的工作区]，无状态文件回退按 label `malp-<项目名>` 查找。模板探测：项目内 `agent-collab/templates/`（init 铺设，优先）→ `$MALP_TEMPLATES` 回退 → 源仓库向上探测；`--cmd-template` 仅手动清单） |
| `python3 agent-collab/scripts/lint.py agent-collab/TASKS.md [result.md]` | 校验清单与交付物（行号级报错，退出码非零即违规）；统一入口等价写法：`bash agent-collab/scripts/malp check agent-collab/TASKS.md [result.md]`（旧写法继续有效） |
| `lint.py status [--stale-after 秒]` | 全局视图：进行中条目、CLAIM 时效与 ⚠STALE（综合 NOTIFY 心跳）、依赖满足状态、问询信箱、归档汇总 |
| `lint.py claim <条目号> --as <名字>` | 代落 CLAIM 认领（自动时间戳；依赖未归档机械拒绝） |
| `lint.py ack <条目号> 'ACK(done): 说明' --as <名字>` | 代落 ACK 回执（自动补署名并复验） |
| `lint.py archive <条目号>` | 终态归档（校验结论→append ARCHIVE.md→移除条目→`malp-archive: N` commit，不 push） |
| `lint.py answer <条目号> <SEQ> "答复" --as <名> [--role 监督\|operator] [--force]` | 受控代落问询答复（带签名防伪造；监督须 OWNERS.md 主审登记；`--force` 仅可覆盖无签名占坑文件） |
| `lint.py reclaim <条目号> --as <新名> --by 监督(x)` | 失联/换人回收：作废旧 CLAIM 留痕 + 新 CLAIM（已有 ACK 拒绝） |
| `agent-collab/scripts/ask.sh --task 7 "问题" --tried "已试"` | 问询监督 agent（90s 超时降级，限 3 次；答复须带签名，无签名 answers 视为伪造忽略） |
| `agent-collab/scripts/watch.sh start [--notify-cmd 模板] / stop` | 监督侧后台监控 + 反向唤醒（快照 diff 判定新回执，免疫条目块内插入；唤醒链两态：显式 `--notify-cmd` 模板——经 bash -c 执行，回执行由环境变量 `$MALP_LINE` 提供 > 纯日志降级；tmux 探测信道已随 tmux 信道整体移除而删除） |
| `agent-collab/scripts/worktree.sh create/enter/remove 7-slug [--force]` | 隔离工作区（软链五件套 + 主树主权 + 未合并保护） |

## 注意事项

- **两个安装渠道互不认领**：`malpctl install` 写 `.malpctl-install.json`，`install.sh --mode copy` 写 `.malp-install.json`，标记格式不同、互不认领对方的安装——目标目录里有对方的标记时，安装与卸载都拒绝并提示「这是另一渠道装的，切换渠道请先在原渠道卸载再重装」；带 `--force` 覆盖之前会先如实报出对方的标记再整体备份。经 npm 渠道安装的副本不要运行其中的 install.sh（升级走 `malpctl install` 或经 GitHub）
- **已知局限**（每项括号内为自查/缓解要点）：CLAIM 生效性半机械校验（stale 判定 + `lint.py reclaim` 留痕覆盖失联与换人；防蓄意伪造仍靠监督复核归档署名）；archive 无调用者权限门（复验时核对 ARCHIVE.md 归档条目的审查结论署名）；并发写互斥依赖 fcntl（无 fcntl 平台退化为警告+无锁，单机 unix 环境下 claim/ack/archive/reclaim 已全临界区化）；watch 快照 diff 对完全相同文本行的重复出现不重复告警（CLAIM 含秒级时间戳，实际概率趋零），反向唤醒信道不可用时退化为纯日志（监督需人工轮询 watch.log）；team.sh 拉起两跳降级链（herdr：server running 时专用 workspace `malp-<项目名>` 隔离拉起，agent start 容忍 CLI 冷启动与首次 trust 确认屏——自动 send-keys 选信任后等待就绪再注入上岗词 → 手动清单，tmux 信道已移除）；`--cmd-template` 仅作用于手动清单，且显式传入时全局统一模板（与 per-agent CLI 差异化互斥——不指定则按各 agent 的 CLI 缺省预置 claude/codex/gemini 非交互启动命令），各 CLI 版本差异可能需自行调整；permissions.sh 两侧行为不对称（claude 命令级白名单 vs codex 项目级策略——Codex `untrusted`/known-safe allowlist 已于 0.149 退役，codex 侧仅 trusted 项目生效且首次打开需信任，缺省 `approval_policy = "never"` = 沙箱外命令不再询问——无人值守必需、安全边界由沙箱 workspace-write 承担，交互使用 `--codex-policy on-request` 回退；worktree.sh 已入白名单——R8 并行取任务高频依赖，弹确认即卡死；install.sh 仍不入集——operator 交互场景）；herdr 不可用时落手动清单（operator 逐 agent 复制命令自启，无 agent_status 观测面）；附着依赖调用方 herdr 上下文（`--workspace current` 的锚点只有两个来源：`--pane` 显式指定，或 herdr 注入的 `$HERDR_PANE_ID` 且 `$HERDR_ENV=1`——任何情况下不读取 UI 焦点 pane；`$HERDR_WORKSPACE_ID` 只在 tab 布局用来取工作区 id，不是锚点；脱离 herdr 会话运行 team.sh 时附着参数不可用，先 server running 并在 herdr 窗口内再拉起）；状态文件 `agent-collab/.team-state.json` 不进版本库（被 agent-collab/* 反向忽略规则覆盖，换机器 / clone 后缺失——stop 无状态文件时回退按 label `malp-<项目名>` 查找 owned 工作区，attached 团队跨机器无法精确 stop）；模型名不校验有效性（只做非空 / 无空白 / 不以 `-` 开头的安全校验，不做枚举——写错模型名由各 CLI 启动时报错，agent 可能起不来，核对 CLI 支持的模型名）；AGENTS.md / CLAUDE.md 会被宿主方法论的指令再生成（如 openlogos sync）抹掉 MALP 注入段（恢复路径：重跑 MALP sync.sh 再注入——sync.sh 经注入段标记块识别旧段，运行态 TASKS/NOTIFY 等零触碰）；全图完成度按条目号归并 ARCHIVE.md 与进行中区（同号复用属反模式，统计未定义）；主树内 worktree 断链绕过检测（worktree.sh 一律建在主树外 `.<repo名>-worktrees/`）；反向 ignore 依赖 gitignore re-include 语义（init 后 `git check-ignore -v agent-collab/TASKS.md` 应命中，`git check-ignore -v agent-collab/ARCHIVE.md agent-collab/scripts/lint.py` 应无输出）；注入段与上岗词原是 init 时的快照拷贝，MALP skill 升级后已铺设项目不自动获得新条款——已由 `sync.sh` 一键同步解决（注入段按已知版本逐行替换 + 存量无标记旧段按同一规则迁移 + templates/ 与协议脚本刷新，运行态零触碰；上岗词经模板刷新下次拉起自动生效，运行中团队仍持旧词）。同步的两处已知局限：未识别的注入段（标准条文被改写过，或某版本前几条之后接的是项目自定义条目而不是该版本余下的条文）需要人工处理一次——脚本保持文件原样并以退出码 3 报诊断，不猜不删；历史版本登记表靠人维护，漏登记只会让对应的旧铺设落到需人工处理，不会丢内容（对可能在标记块内写过自定义内容的旧项目，先 `--dry-run` 并备份指令文件）；重跑 init 不会覆盖已铺设资产（直接删 agent-collab/ 重铺会丢失进行中条目，慎用——升级场景一律用 sync.sh）；「依据:」字段是条目任务书的自由文本行（lint 不校验其内容，授权核对是 agent 纪律——模式一下监督复验时须核对条目「依据」与宿主守卫范围一致）。完整评审记录存于本仓库 `logos/changes/archive/20261030-0820-add-agent-collab-skill/reviews/`（skill 分发到目标项目后不可见，故要点已内联如上）
- init 后建议自查：`git status` 确认 ARCHIVE.md/scripts/ 被跟踪、TASKS.md 被忽略
- 黑板式「外环/内环」隐喻的原始实现参考 octoscode 仓库 OLP（`docs/OUTER_LOOP_PROTOCOL.md`）；本协议为模型无关的通用提炼
- 任务条目状态机与全套图示见设计文档（变更提案 design.md：架构图/流程图/时序图/状态机）
