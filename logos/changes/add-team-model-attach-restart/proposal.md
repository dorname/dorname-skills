# 变更提案：team.sh 三项拉起能力增强——按角色模型 / 附着当前窗口 / 安全重启（add-team-model-attach-restart）

> module: core | created: 2026-12-09

## 变更原因
2026-12-09 operator 在 learnharness 项目重启 MALP 团队时提出「架构师用 GLM5.4、执行用 MiniMax-M3.1、跑在当前分屏里」。现场 agent 查 `team.sh` 后发现三项诉求都没有参数支撑，又遵守「不魔改协议脚本」的纪律，只能读 herdr 帮助、手拼 `herdr agent start` 命令、再手动从 onboarding.md 抽取上岗词做等价拉起。对照 `skills/multiagent-loop-protocol/scripts/team.sh` 源码逐行核对，定位出三处能力缺口，其中第三处当日已经真实发生：

1. **无法按角色指定模型**：`start_herdr_agent` 写死 `herdr agent start <名> --kind <cli> --pane <pane>`（team.sh:101），没有 `--` 透传；手动清单的 `build_cmd` 模板同样不带模型。MALP 的分工初衷是「强模型监督派单 + 执行模型干活」，而 `--cli` 系列只区分 CLI、不区分模型——同一种 CLI 下给架构师和执行 agent 配不同模型这个最常用的组合做不到。
2. **只能在新建的孤立工作区里拉起**：`launch_herdr` 写死 `herdr workspace create --label malp-<项目名>`（team.sh:141）。`--layout split` 虽能同屏，分的是新工作区的窗口，operator 当前盯着的工作区（实测本会话所在 `wR` 只有 1 个 pane）看不到团队；`stop` 只按 label 找工作区并整体关闭，没有运行态记录，无从判断「本仓库的团队是否还在跑」，也无法保证只关自己创建的资源。
3. **重启必填目标、agent 名全局撞车**：`--goal` 每次必填（GOAL.md 里明明已有目标）；agent 名写死 `malp-arch` / `malp-exec-N`（team.sh:145、151）。herdr 规定 agent 名在**全部存活 agent 间全局唯一**，实测 `herdr agent list` 显示 learnharness 团队正占用 `malp-arch` 与 `malp-exec-1`——在第二个项目并行开团队必然撞名。

## 最小实现论证

> S35/S09：本段**不进 canonical 必填章节**——缺段、未填、占位残留三者均不触发任何检查。
> 它是自律提示，作用在设计发生**之前**；事后的规模信号由 change-lint 的观测 warning 承担。

- 先检索既有机制：
  - `--cli` / `--arch-cli` / `--exec-cli`（按角色 CLI，逗号列表按执行编号轮流，见 `exec_cli_at`）——模型参数沿用同一套继承与轮换语法（`--model` / `--arch-model` / `--exec-model`），轮换逻辑照 `exec_cli_at` 的写法复用，不新建机制。
  - herdr 原生调用方上下文：`$HERDR_WORKSPACE_ID` / `$HERDR_PANE_ID` 注入 + `herdr pane split <pane>` / `herdr tab create --workspace <id>`——「当前窗口」直接取调用方上下文，不自造探测；现有 `exec_pane` 的分屏与建标签页调用原样复用，只是承载起点从「新建工作区的 root pane」换成「锚点 pane」。
  - 工作区 label 已按 `malp-<项目名>` 做项目级区分——agent 命名沿用同一项目名派生规则，撞名自然消解；`herdr agent list` 已能列出全部存活 agent 名，前置检查不需要新通道。
  - 回归测试：仓库已有 OpenLogos reporter 先例（`scripts/lint_skills.py`）与用例表结构（`S01-test-cases.md`），新回归脚本沿用同一形态；既往提案的回归靠 /tmp 临时脚本（如 `/tmp/malp-team-regress.sh`），不可复现、不入库，这次改为入库。
- 为什么不能更小：
  - 三项各自独立可用，但撞名是**当下的阻断项**——不解决，本仓库就无法与正在运行的 learnharness 团队并行开团队；只做模型或只做附着，重启换配置时仍要手拼命令，operator 的原始诉求（换模型 + 换窗口一次重启完成）落不了地。
  - 回归脚本必须入库：team.sh 已 3 次演进（`git log -- skills/multiagent-loop-protocol/scripts/team.sh`），仓库里却没有一行入库的 team.sh 测试——既往回归靠 /tmp 临时脚本（`.claude/settings.local.json` 仍留有 `/tmp/malp-team-regress.sh` 的放行记录），不可复现；verify 门禁当前只覆盖 SKILL.md 结构（S01），不入库则「独立复验」只能靠人读 diff。
- 本提案主动砍掉的：
  - 不给手动清单信道做「附着」——manual 没有窗口概念，维持逐条命令。
  - 不引入 `restart` 子命令——`stop` 后重跑 `start` 即重启，`--goal` 可省略已覆盖该场景。
  - 不做模型名白名单——模型别名随代理与 CLI 版本变化（本机即有 `ccs-claude-zhipu--glm-5.4[1M]` 这类带括号的代理名），原样单 argv 透传最稳。
  - 不改 `watch.sh` / `lint.py` / 模板上岗词——已检索确认 agent 名仅 team.sh 引用（`grep -rn "malp-" skills/multiagent-loop-protocol`），其他脚本不依赖命名。
  - 不用 `herdr agent wait` 替换现有就绪轮询——现有逻辑含首次 trust 确认屏处理，替换属于另一项独立改造。
  - 不改 `sync.sh` / `permissions.sh`——协议脚本清单仍是 7 个，白名单用 `team.sh*` 通配，天然兼容新参数。

## 变更类型
代码级（能力增强：team.sh 拉起逻辑、回归测试脚本与验收配置，不涉及需求、设计或接口变更）

## 变更范围
- 影响的需求文档：无（core 模块 skip 需求链路）
- 影响的功能规格：无
- 影响的业务场景：无既有场景编号；新增测试规格 `logos/resources/test/core-S02-test-cases.md`（team.sh 拉起能力，经 delta 产出；文件名按 `<module>-SXX-test-cases.md` 规范，存量 `S01-test-cases.md` 缺模块前缀属历史偏差，本提案不改名）
- 影响的部署方案：无
- 影响的 API：无
- 影响的 DB 表：无
- 影响的编排测试：无
- 影响的 smoke 测试：无
- 受影响资产（skill 源）：
  - `skills/multiagent-loop-protocol/scripts/team.sh`——新参数（模型 / 附着 / 命名前缀 / GOAL 复用）+ 运行态状态文件 + `stop` 与失败回滚的安全语义
  - `skills/multiagent-loop-protocol/SKILL.md`——模式 architect 第 1 步参数示例、脚本速查 `team.sh` 行、已知局限
- 受影响资产（测试与验收）：
  - `scripts/test_team_launch.py`——新增：fake herdr 桩回归脚本（含 OpenLogos reporter，用例 ID 对齐 S02）
  - `logos/logos.config.json`——`verify.pre_run_command` 串联 `lint_skills.py` 与回归脚本
  - `logos/logos-project.yaml`——`scenario_counter.next_id` 随 S02 占号同步推进
- 过程性资产（MALP 作为实现引擎在本仓库铺设，operator 已确认）：
  - `agent-collab/`——`ARCHIVE.md`、`scripts/`、`templates/` 进版本库；运行态账本被 `.gitignore` 反向规则忽略
  - `.gitignore`——新建（仓库当前没有该文件），写入 `agent-collab/*` 反向规则四行
  - `AGENTS.md` / `CLAUDE.md`——追加 MALP 注入段与主控协议声明
  - `.claude/settings.json`——`permissions.sh` 写入的 12 条协议脚本免确认白名单（operator 已授权；不含 `git push` / `openlogos *`）
- 其他资产——不改（`watch.sh` / `lint.py` / `ask.sh` / `worktree.sh` / `permissions.sh` / `sync.sh` / `install.sh` / 模板文件本体）

## 部署影响
- 是否需要部署：否
- 部署原因：skills 资产仓库（core 模块 deployment_required: false），git 提交即交付
- 影响环境：无
- 是否涉及数据迁移：否
- 是否需要回滚预案：否（git revert 即回滚）
- 是否需要 smoke：否

## UI/UX 变更声明

```yaml
ui_impact: false            # 本次是否触及界面（GUI 项目才有意义）
design_system_mode: generated   # generated | fallback（fallback 时须填 design_system_fallback_reason）
design_system_fallback_reason: ""
pages: []                   # 每项 {id, prototype: core-NN-<slug>.html, description}
```

## 决策澄清

```yaml
schema: openlogos/clarification@1
mode: adaptive
status: complete
impacts:
  data:
    status: none
    reason: "不涉及数据存储与迁移；唯一新增的运行态文件 agent-collab/.team-state.json 被 agent-collab/* 反向忽略规则覆盖，不进版本库。"
  compatibility:
    status: none
    reason: "缺省参数下产出与关闭语义不变（--workspace 缺省 new；不传模型即 CLI 默认模型；无模型时回显逐字不变）。可见差异有三处：agent 缺省命名由 malp-arch / malp-exec-N 改为项目级派生（已检索确认命名仅 team.sh 自身引用，无其他脚本或外部消费者依赖）；start 新增运行态状态文件；start 前新增 herdr agent list 撞名检查。均为可逆实现细节，记入 defaults。"
  security_privacy:
    status: none
    reason: "模型名恒为单个 argv 透传并拒绝以 - 开头的取值（防 flag 注入），手动清单做 shell 单引号转义；permissions.sh 白名单只含 12 条协议脚本命令，git push / openlogos * 等人类确认点命令不进白名单。写入项目 .claude/settings.json 已获 operator 明确授权（2026-12-09）。"
  public_release:
    status: none
    reason: "个人 skills 管理仓库，无对外发布动作；已铺设项目经 sync.sh 按需同步，不自动下发。"
  external_commitment:
    status: none
    reason: "无外部承诺，无对外接口变更。"
decisions:
  - id: C01
    category: acceptance
    question: "三项能力的回归测试如何落地"
    choice: "回归脚本入库（scripts/test_team_launch.py）并纳入 openlogos verify 预跑命令"
    reason: "既往回归脚本都放在 /tmp 不入库，team.sh 每次演进都要重写；入库后可重复执行，架构师才能独立复验。"
    rejected: "/tmp 临时脚本（不可追溯）；入库但不纳入 verify（用例已登记却不计入覆盖率，口径不一致）。"
    source: user
    decided_at: 2026-12-09
unresolved: []
defaults:
  - "--workspace 缺省 new（向后兼容；附着当前窗口须显式 --workspace current）"
  - "锚点解析优先级：--pane 显式 > 调用方 $HERDR_PANE_ID；均取不到即报错，不回落 UI 焦点 pane"
  - "agent 缺省命名改为项目级派生 malp-<项目名>-arch / malp-<项目名>-exec-<N>，--name-prefix 可覆盖；否决项：维持 malp-arch 并在撞名时静默改名（名字不可预测，stop 与 herdr agent read 都对不上）"
  - "--goal 省略时复用已有 GOAL.md；不引入 restart 子命令"
  - "attached 模式下 stop 与失败回滚只关闭本次创建的 pane / tab，绝不关闭工作区"
  - "缺省参数下的可见差异仅三处：agent 命名项目级派生、运行态状态文件、启动前撞名检查"
```

## 变更概述
**一、按角色指定模型**：新增 `--model <模型>`（全体缺省）、`--arch-model <模型>`、`--exec-model <模型[,模型...]>`，继承与轮换语义和 `--cli` 系列完全对称；不传则维持 CLI 默认模型。herdr 信道经 `herdr agent start … -- --model <模型>` 透传（模型名恒为单个 argv），手动清单自动拼入 shell 安全转义后的 `--model '<模型>'`。取值只做安全校验（非空、无空白、不以 `-` 开头），不枚举模型名。

**二、附着当前窗口**：新增 `--workspace new|current`（缺省 `new`，行为不变）与 `--pane <id>`。`current` 以调用方所在 pane 为锚点（`--pane` 显式优先，其次 `$HERDR_PANE_ID`；都取不到即报错，绝不回落到 UI 焦点 pane），`split` 布局从锚点向下链式分屏，`tab` 布局在锚点所在工作区新建标签页；锚点 pane 永不占用、永不关闭。`start` 把本次创建的工作区 / pane / tab / agent 写入 `agent-collab/.team-state.json`；`stop` 与失败回滚在 `attached` 模式下只关闭本次创建的 pane / tab，绝不执行 `workspace close`。

**三、安全重启**：`--goal` 可省略（已有 GOAL.md 则复用且不改写，没有则报错）；agent 名改为项目级派生 `malp-<项目名>-arch` / `malp-<项目名>-exec-<N>`（按 herdr 命名规则净化并截断到 32 字符以内，`--name-prefix` 可覆盖）；`start` 前经 `herdr agent list` 做撞名检查——本仓库团队仍在运行则提示先 `stop`，名字被其他存活 agent 占用则列出占用者并提示换前缀，均不静默改名；状态文件过期（记录的 agent 均已不存活）则拒绝启动并提示先 `team.sh stop` 清理，不自动关闭残留 pane。

**四、测试入库**：新增 `scripts/test_team_launch.py`（纯标准库；在系统临时目录搭 fake 项目与 fake `herdr` 桩，桩记录完整 argv 并按子命令返回固定 JSON；仓库内只写 `logos/resources/verify/test-results.jsonl`，按用例 ID 合并、不清空其他脚本的结果），用例登记到新增的 `logos/resources/test/core-S02-test-cases.md`；`verify.pre_run_command` 改为先跑 `lint_skills.py` 再跑回归脚本。若 verify 沙箱与回归脚本不兼容，回退为「脚本入库但 `pre_run_command` 恢复原值、S02 用例不纳入 verify 口径」，并在提案内记录原因。

## 详细设计

> 本节是 S02 用例与 `[code]` 切片的契约来源。herdr 事实均以本机 herdr 0.8.2（protocol 21）的 `herdr --help`、`herdr agent start --help`、`herdr --skill` 实测为准。

### 1. 参数与校验（全部在产生任何副作用之前完成）

| 参数 | 语义 | 缺省 |
|---|---|---|
| `--model <模型>` | 全体 agent 的缺省模型 | 不传 = CLI 默认模型 |
| `--arch-model <模型>` | 架构师模型 | 继承 `--model` |
| `--exec-model <模型[,模型...]>` | 执行 agent 模型，逗号列表按执行编号轮流 | 继承 `--model` |
| `--workspace new\|current` | 承载位置：新建隔离工作区 / 附着调用方所在窗口 | `new` |
| `--pane <pane_id>` | `current` 下的附着锚点，显式指定 | 无 |
| `--name-prefix <前缀>` | agent 名的项目段 | 仓库根目录名（净化后） |
| `--goal <目标>` | 团队目标 | 省略 = 复用已有 GOAL.md |

- 模型取值校验：非空、不含空白字符、不以 `-` 开头；不做模型名枚举。`--exec-model` 的逗号列表拆分后**逐项**套用同一校验（空项同样非法）。非法值 `exit 2`。
- `--pane` 与 `--workspace new` 同时出现 → `exit 2`。
- `--workspace current` 与显式 `--channel manual` 同时出现 → `exit 2`（手动清单无窗口概念，与 `--layout split` 既有规则一致）；`--channel auto` 因 herdr 不可用落手动清单时，输出一行「附着参数在手动清单下不生效」。
- `--name-prefix` 净化后仍不满足 herdr 命名规则 → `exit 2`。
- `--workspace current` + `--layout tab`：工作区 id 取 `HERDR_WORKSPACE_ID`，缺失时经 `herdr pane get <锚点>` 的 `.result.pane.workspace_id` 解析（只读调用，无副作用）；仍取不到 → `exit 2`，不在首个 `tab create` 处才失败。该校验在 herdr 服务可用时执行；herdr 服务不可用时由信道降级路径处理（`auto` 落手动清单并提示附着参数不生效，与上一条一致）。
- 校验失败时不写 GOAL.md、不写状态文件、不调用任何有副作用的 herdr 子命令。

### 2. 模型透传

- herdr 信道：`herdr agent start <名> --kind <cli> --pane <pane> --timeout <ms> -- --model <模型>`。模型名恒为**单个 argv**，不经 shell 二次展开；未指定模型时命令行不得出现 `--` 段（既有行为逐字不变）。原生参数固定为 `--model`——claude 与 codex 已实测接受该写法；gemini 本机未安装，待 `[manual]` 冒烟用例确认。
- 手动清单：缺省模板为 `<cli> --model '<模型>' "<上岗词>"`，转义规则为 POSIX 单引号包裹、内部 `'` 替换为 `'\''`。显式 `--cmd-template` 时提供 `{model}` 占位：展开为 `--model '<模型>'`，无模型时为空串；模板不含 `{model}` 且指定了模型 → 输出一行提示「--cmd-template 未包含 {model} 占位，模型参数未生效」。
- 就绪回显：指定模型时为 `[team] <名>（<cli> · <模型>）就绪并已注入上岗词。`；未指定模型时与现状逐字一致（`[team] <名>（<cli>）就绪并已注入上岗词。`）。

### 3. 附着当前窗口

- 锚点解析顺序：`--pane` 显式指定 → 环境变量 `HERDR_PANE_ID`（须同时满足 `HERDR_ENV=1`）→ 均取不到则报错退出，提示改用 `--workspace new` 或显式 `--pane`。**任何情况下不读取、不猜测 UI 焦点 pane。**
- `--layout split`：从锚点 pane 起链式向下分屏，第 i 个执行 pane 从上一个新建 pane 下分（沿用现有 `exec_pane` 调用，仅承载起点不同）；`--layout tab`：`herdr tab create --workspace <工作区 id>`，工作区 id 取 `HERDR_WORKSPACE_ID`，缺失时经 `herdr pane get <锚点>` 的 `.result.pane.workspace_id` 解析（仍取不到按「1. 参数与校验」在校验阶段 `exit 2`）。附着模式下所有 `pane split` / `tab create` 一律带 `--no-focus`，不抢 operator 的输入焦点。
- 锚点 pane 永不被 agent 占用、永不被关闭；架构师与执行 agent 均落在新建 pane 上。
- `owned` 模式（缺省）行为逐字不变：新建 `malp-<项目名>` 工作区并在其内布局。

### 4. 运行态状态文件 `agent-collab/.team-state.json`

`start` 在创建工作区（owned）或解析出锚点（attached）后立即写入初始状态，此后**每创建一个 pane / tab、每注册一个 agent 都即时更新**——保证任一时刻失败，回滚都能按记录清理；`stop` 成功后删除。文件被 `agent-collab/*` 反向忽略规则覆盖，不进版本库。

```json
{
  "malp": "malp/v1",
  "mode": "owned",
  "project": "<仓库根目录名>",
  "workspace_id": "<herdr 工作区 id>",
  "anchor_pane": "<附着锚点 pane id，仅 attached>",
  "panes": ["<本次创建的 pane id>"],
  "tabs": ["<本次创建的 tab id>"],
  "agents": [{"name": "<agent 名>", "role": "arch", "cli": "claude", "model": "<模型，未指定为 null>", "pane": "<pane id>"}],
  "started_at": "<ISO 8601>"
}
```

### 5. `stop` 与失败回滚的安全边界

| 模式 | `stop` 关闭对象 | 禁止动作 |
|---|---|---|
| `attached` | 状态文件记录的 pane（逆序 `herdr pane close`）与 tab（`herdr tab close`） | `herdr workspace close`；关闭锚点 pane；关闭任何不在状态文件内的资源 |
| `owned` | 状态文件记录的工作区（`herdr workspace close`） | 关闭其他工作区 |

- 记录的 id 已不存在（herdr 报错）→ 跳过并提示，不中断 `stop`。
- 状态文件不存在 → 回退到既有行为：按 label `malp-<项目名>` 查找并关闭 owned 工作区。
- 两种模式下 `stop` 均照旧执行 `watch.sh stop` 并清理状态文件。
- 失败回滚（`_herdr_fail`）遵循同一张表：按已写入状态文件的记录逐项关闭，再删除状态文件；`attached` 模式回滚后锚点 pane 与工作区必须原样存活。

### 6. 命名与撞名检查

- 缺省命名：`malp-<项目名>-arch`、`malp-<项目名>-exec-<N>`。项目名取仓库根目录名（`team.sh` 定位到的 `agent-collab/` 的父目录名），净化规则：转小写 → 非 `[a-z0-9_-]` 字符替换为 `-` → 合并连续 `-` → 去首尾 `-` → 空串取 `proj` → 首字符非字母则前置 `p` → 项目段截断到 18 字符（保证 `malp-` + 项目段 + `-exec-<两位数>` 不超过 herdr 的 32 字符上限）。
- `--name-prefix` 取代项目名进入同一净化流程；最终每个 agent 名必须匹配 `^[a-z][a-z0-9_-]{0,31}$`。
- 工作区 label `malp-<项目名>` 维持现状，不随 `--name-prefix` 变化（下述规则 1 保证旧团队仍存活时不会二次 `start`，故不会出现同 label 双工作区）。
- `start` 前置检查（herdr 信道；先于 owned 工作区创建与 attached 的任何 pane / tab 创建，命中即止不留下空工作区）：读取 `herdr agent list` 的 `.result.agents[].name` 得存活名单，按顺序判定，命中即止：
  1. 状态文件存在，且其记录的任一 agent 仍在存活名单 → 报错退出：「本仓库团队仍在运行（agent 名 …，pane …），请先 `team.sh stop` 再重启」——列出状态文件记录的存活 agent 名与其 pane，两种模式通用；owned 模式另附工作区 id（attached 模式没有本团队的工作区，不引用）。**不比较目标名是否相同**——换过 `--name-prefix` 的重启同样命中，旧团队资源不得脱管。
  2. 任一目标名在存活名单中（此时必不属于本仓库状态文件）→ 报错退出，列出占用者与其 pane，提示用 `--name-prefix` 换前缀。
  3. 状态文件存在但其记录的 agent 均已不存活 → 视为上次未正常收工，**拒绝启动**：报错退出并列出状态文件记录的残留 pane / tab，提示先 `team.sh stop` 清理后再启动。不自动关闭残留 pane（operator 可能已 repurpose 该格子），也不覆盖状态文件——清理只经 `stop` 发生，`stop` 对已不存在的 id 跳过并提示。
  4. 取存活名单失败（herdr 报错或输出无法解析）→ 无法确认，保守报错退出，不盲目启动。
- 四条规则按序判定、命中即止；均未命中即表示无历史团队且目标名可用，正常启动。不存在「状态文件有存活 agent 而目标名不冲突」的未定义路径。
- 不做静默改名、不复用他人占用的名字。

### 7. GOAL 复用

- `--goal` 省略且 `agent-collab/GOAL.md` 存在 → 不改写文件，回显其「# 目标」段首行并提示「复用已有 GOAL.md；修改目标请显式 --goal」。
- `--goal` 省略且文件不存在 → `exit 2`（usage）。
- 显式 `--goal` → 维持现状（整文件覆盖写入）。

### 8. 回归测试 `scripts/test_team_launch.py` 与验收接线

- 纯 Python 标准库，零第三方依赖；`python3 scripts/test_team_launch.py` 直接运行，任一用例失败退出码非零。
- 测试环境：在系统临时目录（`tempfile.mkdtemp`）内搭建 fake 项目（`agent-collab/templates/onboarding.md` 取自仓库模板，`agent-collab/scripts/team.sh` 为被测副本）；PATH 前置一个 fake `herdr` 可执行桩，桩把每次调用的完整 argv 逐行写入日志文件，并按子命令返回固定 JSON（`status server`、`workspace create/list/close`、`pane split/close/get`、`tab create/close`、`agent start/get/read/prompt/send-keys/list`）；存活 agent 列表与故障注入点由用例通过桩配置文件指定；桩对未列举的子命令返回非零退出码并照常记录该次调用，不得崩溃。
- 环境卫生：传给 `team.sh` 子进程的环境变量必须由用例显式构造——默认剔除全部 `HERDR_*`，附着类用例再显式注入；不得继承 verify 调用方的环境。
- 仓库内只写 `logos/resources/verify/test-results.jsonl`；reporter 按**用例 ID 合并**（只替换自身 ID 的既有记录，保留其他脚本写入的记录），用例 ID 与 `core-S02-test-cases.md` 逐字一致。
- `logos/logos.config.json` 的 `verify.pre_run_command` 改为 `python3 scripts/lint_skills.py && python3 scripts/test_team_launch.py`（`lint_skills.py` 不改，保持先清空写 S01；回归脚本随后合并写 S02）。
- **回退规则**：若 `openlogos verify` 的沙箱使回归脚本无法执行（如 bwrap 下无法启动 bash 或写系统临时目录），则恢复 `pre_run_command` 原值，并把 S02 用例改标为不纳入 verify 口径；回退原因与证据记入提案实测记录。
- 真 herdr 冒烟用例标 `[manual]`：在隔离的命名会话（`herdr --session <名>`）或 operator 指定的已铺设项目里，用新 `team.sh` 以 `--workspace current` + 按角色模型真实拉起，核对 agent 以项目级命名注册、模型参数到达 CLI、`stop` 后宿主 pane 存活。

### 9. 文档

- `SKILL.md`：模式 architect 第 1 步补 `--arch-model` / `--exec-model` / `--workspace current` / `--name-prefix` / 省略 `--goal` 的用法与示例；脚本速查 `team.sh` 行同步；已知局限补四条（附着依赖调用方 herdr 上下文、状态文件不进版本库导致换机器后 `stop` 回退按 label 查找、模型名不校验有效性由 CLI 报错、`AGENTS.md` / `CLAUDE.md` 会被宿主方法论的指令再生成（如 `openlogos sync`）抹掉 MALP 注入段——恢复路径是重跑 MALP `sync.sh` 再注入）。
- `logos/logos-project.yaml`：`scenario_counter.next_id` 随 S02 占号推进（merge 时同步）。

### 10. 实现引擎铺设（过程性，非交付物）

本提案的 `[code]` 切片由 MALP 团队实现（模式二：OpenLogos 主控，MALP 为实现引擎）。为此在本仓库铺设 `agent-collab/`（init 幂等铺设，协议脚本与模板经 `sync.sh` 刷新），在 `AGENTS.md` / `CLAUDE.md` 声明「主控协议：OpenLogos，MALP 为实现引擎」，并经 `permissions.sh` 写入协议脚本免确认白名单。团队拉起沿用 herdr 信道；merge / verify / archive / push 人类确认点仍归 operator。
