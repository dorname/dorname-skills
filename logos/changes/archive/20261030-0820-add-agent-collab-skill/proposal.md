# 变更提案：add-agent-collab-skill

> module: core | created: 2026-10-29 | 修订：r1（2026-10-30，第 1 轮审计迭代）；r2（2026-10-30，第 2 轮审计迭代·收敛轮：R2-1 + m1-m8 + M7 理由修正，见 `reviews/round2-*.md`）

## 变更原因

用户需要让多个 CLI agent 工具（Claude Code、Codex 等）在同一项目里协作开发，但缺少一套可复用的协作协议。参考实现为 octoscode 仓库的 OLP（Outer-Loop Protocol，`docs/OUTER_LOOP_PROTOCOL.md`，`protocol: olp/v2`）及其 skill 化封装 OctoLoop（`.claude/skills/octoloop/SKILL.md`，三模式入口 init/outer/inner）。OLP 的核心洞察是「协议本身模型无关——全部信道 = 文件 + git + CLI」，因此剥离 octos runtime 依赖（serve/goal ledger/peer/预算 checkpoint/fallback 车道等引擎能力）后，可将协议提炼成适用于任意 CLI agent 工具组合的通用 skill，沉淀到本复用仓库。

## 变更类型

代码级（新增 skill 资产；根目录 `skills/` 不属于 delta 映射范围，无规格主文档需要变更）

## 变更范围
- 影响的需求文档：无（本仓库无 PRD 文档基线，skill 资产即产品）
- 影响的功能规格：无
- 影响的业务场景：无（S01 skill 结构规范校验为泛化用例，自动覆盖新增 skill，无需新增测试用例）
- 影响的 API：无
- 影响的 DB 表：无
- 影响的编排测试：无

## 部署影响
- 是否需要部署：否
- 部署原因：纯文档型 skill 资产新增，无运行环境
- 影响环境：无
- 是否涉及数据迁移：否
- 是否需要回滚预案：否
- 是否需要 smoke：否

## 需求决策记录（2026-10-29 与用户确认；9 为迭代机制）

1. **目标形态**：skill 入口 + 项目协议文件——skill 触发后把协议资产铺进目标项目（`agent-collab/` 目录 + AGENTS.md/CLAUDE.md 等指令文件注入段），Claude/Codex 均从项目文件读协议上岗。
2. **协作拓扑**：监督-执行两层制为主 + 平级共存规则（多 agent 并行防撞）。
3. **唤醒信道（r1 重写）**：能力探测 + 三级降级链——L1 `agent prompt 注入`（如 herdr，以 `command -v herdr` 探测，**可选增强，非协议组成部分**）；L2 `tmux send-keys`（前置：执行 agent 预启动会话命名 `malp-exec-<name>`）；L3 `手动模式`（监督写 NOTIFY.md 指针 + operator 复制上岗词人工拉起，永远可用的兜底而非失败）。init 探测并把选定结果写入上岗指引首行。协作任务清单为权威拉模型。
4. **强制性**：配套轻量校验脚本（纯提示词纪律会漂，OLP 以契约测试钉住协议即为此因）。
5. **揉入的可移植 octos 能力**：ask_outer 问询（脚本化）、任务清单监控哨兵（watch.sh start/stop）、隔离工作区；主审独占收为纪律层（主审登记 + 单主审 + 接管归 operator），不做 OS 锁。
6. **执行 agent 交付物**：commit + 任务清单 ACK 回执 + result.md（frontmatter 六字段 schema）。
7. **命名原则**：语义直白，不使用隐喻名。OLP 的「黑板/外环/内环/门铃/围栏/判词/值班簿」等隐喻一律替换为职责直译名（见下表），任何读者无需解码即可理解。
8. **协议命名**：MALP（Multi-Agent Loop Protocol，多智能体循环协议），版本头 `protocol: malp/v1`；skill 目录名 `multiagent-loop-protocol`；目标项目运行时目录保持语义直白的 `agent-collab/`（不依赖缩写解码）。
9. **迭代审计机制（2026-10-30 用户 /goal 授权）**：补三图（design.md）→ 用户角色审计易用性、架构师角色裁决与优化，最多 3 轮必须收敛 → 收敛后全权推进实现。第 1 轮结果见 `reviews/round1-user.md`（B1/M8+m1-m5）与 `reviews/round1-architect.md`（13 采纳 / 1 部分采纳 / 0 驳回），r1 修订已并入本文件与 design.md；第 2 轮结果见 `reviews/round2-user.md`（B0/M1+m8，第 1 轮 14 条全部核实修复）与 `reviews/round2-architect.md`（R2-1+R2-m1~m8 全采纳 + M7 驳回理由修正，收敛轮），r2 修订已并入；第 3 轮终审（`reviews/round3-user.md`）：P1-P8/D1-D8 共 16 项全部落地无偏差、组合一致性通过、**收敛判定达成**（BLOCKER 0 / MAJOR 0 / MINOR 2 属一句话级文档顺修，随实现批次处理），按本条授权进入实现。

### 命名映射（OLP 隐喻 → 本协议直白名）

| OLP 隐喻 | 本协议命名 |
|---|---|
| 黑板 `BOARD.md` | 协作任务清单 `agent-collab/TASKS.md`（**单区：仅进行中**） |
| 历史区（Historical record） | 归档历史 `agent-collab/ARCHIVE.md`（append-only，**进 git**） |
| 外环（outer agent） | 监督 agent（supervisor） |
| 内环（inner agent / runtime） | 执行 agent（executor） |
| 判词 | 审查结论（通过 / 打回） |
| 门铃（inbox notes） | 唤醒通知 `NOTIFY.md` |
| 值班簿 `DUTY.md` | 主审登记 `OWNERS.md` |
| 围栏 / fence | 隔离工作区（worktree） |
| 主审权锁 outer-duty | 主审登记纪律（R7，无 OS 锁） |
| task 认领（OLP 无此原语，r1 新增） | `CLAIM(执行(x)): <unix>` 单行回执定式 |

保留的 OLP 原语：`ACK(done|wontdo|blocked)` 回执定式（ACK 为标准确认语义）、`result.md` 交付物；版本头使用本协议标识 `protocol: malp/v1`。

## 变更概述

新增 skill `skills/multiagent-loop-protocol/`——**多智能体循环协议（MALP，Multi-Agent Loop Protocol）**，监督-执行两层模型，协议标识 `malp/v1`，设计提炼自 OLP 的模型无关层，命名全部直白化：

**角色模型**：
- `operator`（人）：宏观指令、终审、审批、可直派条目（默认 S 档、须写明复验承担者）；权限类动作永远留给人类
- `监督 agent`（supervisor，强模型如 Claude Code）：计划、派单、唤醒与认领确认、独立复验、裁决、归档，产出署名审查结论
- `执行 agent`（executor，执行型模型如 Codex）：读任务清单、CLAIM 认领、执行、只 commit 不 push、落 ACK 回执

**协议规则**（R 系列）：
- **R1 ACK 义务**：`ACK(done|wontdo|blocked): <说明>` 单行定式。done 附证据（commit/测试结果）；blocked 须含「阻塞原因+解除条件」两要素；wontdo 须含异议证据，**分歧规则：监督 agent 只能接受或升级 operator，不得对同一条目再次打回**。blocked/wontdo 条目留在进行中区直至裁决/解除。
- **R2 诚实验证声明**：verified / partially-verified / unverified；声称 verified 但复验不符视为协议违例，打回并留痕。
- **R3 升级分级**：执行 agent 自决（重试/换法）→ 监督 agent 裁决（技术取舍）→ operator 裁决（权限/范围/对外动作）。operator 缺席时 blocked 保持等待，不得代决。**唤醒三信道全失败 = 写 NOTIFY.md 告警行并直接上报 operator（附已试信道清单），禁止静默放弃。**
- **R4 工作区共存**：只 add 自己改的文件、禁 `git add -A`、原子 commit、来源不明 dirty 文件保留并报告。**运行态五件套（TASKS/OWNERS/NOTIFY/questions/answers）永远经 `agent-collab/` 路径访问（主树直用，隔离区经软链），禁止副本化或自建运行态文件。**
- **R5 指导幂等**：编号条目、日期+署名；归档（ARCHIVE.md）后永不重放；重复投递以 ACK 为去重依据；改判必须点名作废旧条目。
- **R6 版本协商**：版本头 `protocol: malp/v1`（注入段与 TASKS.md 头部携带）；不一致 = init 报错列出冲突资产清单（文件+头部实际值），人工处理，不自动升级、不自动并存。
- **R7 主审登记**：OWNERS.md 登记主审域；每条目单一主审，非主审只可署名批注；活锁接管只归 operator。
- **R8 认领与取任务（r1 新增）**：唤醒指派的条目号优先；未被指派的常驻执行 agent 兜底取「最小编号、无生效 CLAIM、无未消解 ACK」条目，且**先落 CLAIM 再动手**。CLAIM 定式 `CLAIM(执行(x)): <unix 时间戳>`；同一时刻一条目至多一个生效 CLAIM，换人须由监督显式作废旧 CLAIM 并留痕。并行隔离区分支名 `peer/<条目号>-<slug>` 与 CLAIM 对应。
- **R9 写权限三分（r1 新增，r2 措辞收紧）**：执行 agent 对 TASKS.md 只允许条目下单行追加（ACK/CLAIM，经 `lint.py ack|claim` 代落，OS 级 append），禁止整文件重写与结构变更；条目结构变更（归档移除、改写、CLAIM 作废）为监督专属（归档统一经 `lint.py archive`），**结构变更前必须从文件头重读 TASKS.md 至末尾，不得凭记忆中的旧快照动手**；operator 无限制。

**平级共存规则**（多 agent 并行防撞）：署名制三种——`监督(x)` / `执行(x)` / `operator(<名字>)`（无署名视为非法）、单主审分域、隔离工作区（多任务并行时 `worktree.sh create peer/N-slug` 开独立 worktree + 软链锚点 + 主树单一 owner）、冲突升级 operator。**并行合并三句（r2）**：合并由 operator 授权、监督 agent 执行；归档 = 复验通过的历史事实，合并是独立后续动作，两者解耦，合并冲突走 R3 升级链；监督派并行条目前确认改动面不重叠（M 档以内且不同模块）。

**配套脚本**（init 时复制进目标项目 `agent-collab/scripts/`，**脚本随 git 进版本库**）：
- `lint.py` — 校验任务清单（**终态归档统一规则：条目一旦落有署名审查结论（通过/打回/接受 wontdo），不得残留进行中区**；blocked 留区且含原因+解除条件；wontdo 裁决前留区且含证据；条目编号唯一递增；CLAIM 一条目一生效；**有 ACK 必有 CLAIM**；预算档 ∈ {S,M,L}；署名三种合法）与 result.md 六字段（slug/outcome/updated_unix/turn/verified/protocol，outcome ∈ done|wontdo|blocked）；**子命令 `ack`/`claim` 以 OS 级 append 代落单行回执**（执行 agent 禁整文件重写的机械承载）；**子命令 `archive <条目号>` 统一归档收口**（r2 定稿）：终态校验（进行中条目拒绝归档）→ 条目全文 append 进 ARCHIVE.md → 从 TASKS.md 移除 → `malp-archive: <条目号>` 小 commit（不 push、只 add 自己文件）——监督常规归档与 operator 自担直派收口均走它；**启动自检**：当前目录向上解析唯一 `agent-collab/TASKS.md`，解析失败或发现第二份运行态清单即报错退出；TASKS.md 为符号链接时校验目标存在（断裂即报错）；当前目录位于 worktree 内（`.git` 为文件）而解析到的 TASKS.md 为实体文件时，报「疑似私建副本」退出。退出码非零 + 行号级报错，供监督 agent 复验调用
- `ask.sh` — 执行 agent turn 内同步问询监督 agent：**`--task <条目号>` 必填**（落盘前校验该条目存在于进行中区，grep 级判定，不存在退出非零）；问题/答复文件名定式 `<条目号>-<序号>.md`（答复同名对应）；写问题到 `questions/`、轮询 `answers/` 最长 90s、超时降级；**限次按 questions/ 下该条目号前缀计数，每任务限 3 次**，超次拒绝执行退出非零并提示转 `ACK(blocked)`；`tried` 必填（防思考外包）
- `watch.sh` — 监督 agent 后台监控：`start`/`stop` 子命令（nohup 后台，pid 落 `watch.pid`，输出 `watch.log`）；事件驱动：检测到新回执行即打印事件行并推进基线（基线行数+子串匹配，禁止手搓格式匹配，OLP 实测四起误报/漏报的教训）
- `worktree.sh` — 隔离工作区：`create|enter|remove <N>-<slug>`；create 开 `peer/<条目号>-<slug>` 分支 worktree——**隔离区保留 checkout 出的实体 `agent-collab/`**（ARCHIVE.md 与 scripts/ 为 tracked，天然可用），在其内为**五个运行态条目（TASKS/OWNERS/NOTIFY/questions/answers）分别建立指向主树对应路径的绝对路径软链**（建链前 `mkdir -p` 主树 questions/answers 防悬空；五项均被 ignore 覆盖，隔离区内软链零 git 噪音）；enter 幂等校验五个软链完好，断裂或缺失即重建后再进入（断链自愈）；remove 增未合并 commit 保护（peer 分支相对主树当前分支存在未合并 commit 即拒绝删除并提示先合并，`--force` 显式越过——防「已归档、未合并、被误清」）；主树主权检查（非 owner 会话主树跨分支 checkout 拒绝并提示开隔离区）

**条目格式**：编号 + 任务书 + 验收标准（写成可 grep 断言）+ 预算档（**S=单文件小改 / M=单模块内改动 / L=跨模块或需拆分为多条目**，交付规模口径；operator 直派可省缺省 S）；operator 直派条目须写明复验承担者（operator 自担 / 监督(x)）。

**实战纪律**（精选自 OLP 实战沉淀）：任务按迭代预算切片、任务书两体裁（契约引用型 / runbook 型）不混用、指导给到行号级定位+证据链、异议先行、改判显式作废旧指令、破坏性操作审批前先验保险、验收条款写成可 grep 断言、双签终审（异厂牌对抗复审）、**唤醒后必须观察到认领响应（CLAIM 行或执行 agent 上岗心跳行「执行(x) 上岗 <unix>」写入 NOTIFY.md）才算派单成功**、执行 agent 落回执后自跑 lint 非零自行修正。

**归档机制（r1 新增，r2 收口工具化）**：复验通过后**统一经 `lint.py archive <条目号>` 收口**（终态校验 → 条目全文含任务书/CLAIM/ACK/审查结论 append 进 `ARCHIVE.md` → 从 TASKS.md 移除条目 → 仅含 ARCHIVE.md 的小 commit，消息定式 `malp-archive: <条目号>`，不 push）。监督常规归档与 operator 自担直派收口走同一路径；operator 自担收口两步：条目下落署名结论行 → `lint.py archive <条目号>`。进行中条目（协调态）留在 ignore 的 TASKS.md 防跨分支裂脑；已归档条目（历史事实，append-only）进 git——git clean / 误删 / 换机均无损。

**init 铺设产物**（目标项目内）：
```
agent-collab/
├── TASKS.md        # 协作任务清单（仅进行中区）— 运行态，被 ignore
├── OWNERS.md       # 主审登记 — 运行态，被 ignore
├── NOTIFY.md       # 唤醒通知 — 运行态，被 ignore
├── questions/      # 问询信箱 — 运行态，被 ignore
├── answers/        # — 运行态，被 ignore
├── ARCHIVE.md      # 归档历史（append-only）— 进 git
└── scripts/        # 四脚本（lint.py 含 ack/claim/archive 子命令）— 进 git
```

ignore 采用**反向规则**（.gitignore 三行形态）：`agent-collab/*` 全部忽略，显式豁免 `!agent-collab/ARCHIVE.md` 与 `!agent-collab/scripts/`（gitignore 对被排除目录的 re-include 语义：目录需先豁免自身才能豁免内容，实现时注意）——未来新增运行态文件（如 watch.pid/log、journal 增强）自动被覆盖，不依赖逐项枚举。**风险警告（init 上岗指引同步展示）：进行中条目不进版本库，`git clean -fdx` / 误删 `agent-collab/TASKS.md` 会丢失未归档条目（已归档历史在 ARCHIVE.md，无损）。**

另：目标项目 AGENTS.md 及各 CLI 等价指令文件（CLAUDE.md / GEMINI.md 等）追加协议注入段（进 git）；任何读取 AGENTS.md 的 CLI 可直接上岗，否则将注入段手工贴入该 CLI 的指令文件；result.md 为交付物随代码 commit。

**明确不移植**（octos 引擎能力，无通用载体）：goal ledger / peer / serve 事件流 / 预算 checkpoint / fallback 车道 / Parked 孤儿恢复——其审计与切片价值已由任务清单 + ACK/CLAIM + ARCHIVE.md + result.md + 实战纪律承接；journal 运行日志暂不做（用户未选），未来可作增强。

**skill 文件结构**：
```
skills/multiagent-loop-protocol/
├── SKILL.md              # 三模式主体（init 铺设 / supervisor 监督上岗 / executor 执行上岗）
├── templates/
│   ├── TASKS.md          # 协作任务清单模板（单区、编号条目、CLAIM/ACK 定式、审查结论与署名格式）
│   ├── ARCHIVE.md        # 归档历史模板（append-only 条目全文格式）
│   ├── onboarding.md     # 监督/执行上岗词 + 各 CLI 指令文件注入段模板
│   └── result.md         # 执行 agent 交付物模板（六字段 frontmatter 及枚举）
└── scripts/
    ├── lint.py
    ├── ask.sh
    ├── watch.sh
    └── worktree.sh
```

同时更新 `logos/logos-project.yaml` 的 `resource_index` 增补 `multiagent-loop-protocol` 条目。

**已知局限（r2 定稿，随 SKILL.md 注意事项落地，各附用户自查建议）**：
1. CLAIM「生效性」不机械校验——lint 只查「有 ACK 必有 CLAIM」，换人时旧 CLAIM 作废靠监督结构性改写留痕；自查：换人场景人工核一眼该条目的旧 CLAIM 是否被标注作废。
2. `lint.py archive` 无调用者权限门——脚本无法机械判别调用者身份；自查：复验时核对 ARCHIVE.md 新增条目的归档来源署名，越权调用属协议违例。
3. worktree 建在主树内部 ignore 子目录时，软链断裂后 lint 自检向上会落到主树清单——读到的是正确清单但绕过断链检测；自查：并行 worktree 建议放主树外，enter 幂等重建已把断链概率压到需人为删软链。
4. 反向 ignore 规则依赖 gitignore re-include 语义正确实现；自查：init 后跑 `git status` + `git check-ignore -v agent-collab/TASKS.md agent-collab/ARCHIVE.md`，确认前者被忽略、后者被跟踪。
