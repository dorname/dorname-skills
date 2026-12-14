# 变更提案：ai-manage-team-lifecycle

> module: core | created: 2026-12-14

## 变更原因
`/multiagent-loop-protocol` skill 的设计目标是「让 AI 通过指令协议管理 MALP 团队」，但实际使用时 AI 只能输出命令文本（如 `bash agent-collab/scripts/team.sh stop`），无法在当前会话内直接执行 team 生命周期操作（拉起、停止、状态查询、换模型重启等）。当用户说「关闭团队」时，AI 无法完成闭环，必须依赖 operator 手动复制命令到 herdr 环境执行，偏离了 skill 的「AI 可管理 team 所有行为」的目标。

根因是：team.sh 等脚本依赖 herdr CLI 与项目级状态文件，而 AI 没有 herdr 调用通道，也缺少一个由 skill 暴露的、AI 可直接调用的标准化管理接口。本次变更要把 `/multiagent-loop-protocol` 扩展为能代理执行 team 管理命令，同时保留 operator 人类确认点于关键操作（如删除工作区、覆盖状态）。

## 最小实现论证

> S35/S09：本段**不进 canonical 必填章节**——缺段、未填、占位残留三者均不触发任何检查。
> 它是自律提示，作用在设计发生**之前**；事后的规模信号由 change-lint 的观测 warning 承担。

- 先检索既有机制：现有 `agent-collab/scripts/team.sh` 已支持 `start/stop` 子命令；`malp` 统一入口已能转发 `team` 子命令；`malpctl` 经 npm 分发后也有 `init/sync/install/uninstall/doctor/version/help`，但没有 `team` 管理子命令；SKILL.md 的「脚本速查」表把 `team.sh` 列为手动 CLI 工具。这些机制都假设 operator 在目标项目的 shell 里执行，而不是由 AI 在当前 Claude Code 会话中调用。
- 为什么不能更小：只做文档补充（让 AI 继续「给命令文本」）不能改变 AI 无法执行的事实；只给 `malpctl` 加一个 `team stop` 转发只能解决 npm 场景，不能解决 git clone / 本地 skill 场景；必须同时扩展 `malp` 统一入口、skill 调用约定和测试规格，才能让 `/multiagent-loop-protocol` 在两种安装方式下都闭环。另外，AI 执行 herdr 操作需要明确授权边界，不能只改脚本不加确认门。
- 本提案主动砍掉的：不新增独立的 herdr RPC/MCP 适配层（超出当前仓库范围，依赖 herdr 暴露接口）；不让 AI 无确认执行 `worktree remove --force` 等破坏性操作；不改动 R1-R10 核心协作规则；不改变 `openlogos` 等宿主方法论的人类确认点；不修改 npm 包的公开命令集合之外的新命令（只增加 `team` 代理子命令）。

## 变更类型
设计级（改变 skill 的公开行为契约：AI 通过 `/multiagent-loop-protocol` 可直接代理执行 team 生命周期管理；涉及 SKILL.md 功能规格、S02 场景测试用例、`malp` 与 `malpctl` 命令接口、测试夹具与验收口径，但不涉及产品需求重定义或数据模型变更）

## 变更范围
- 影响的需求文档：无；S02 场景目标不变，只扩展 AI 代理执行能力。
- 影响的功能规格：`skills/multiagent-loop-protocol/SKILL.md` 的「使用步骤」「脚本速查」章节——新增 `/multiagent-loop-protocol` AI 指令可代理执行的 team 管理行为说明与安全边界。
- 影响的业务场景：S02（team.sh 拉起能力）——新增 AI 代理 stop/status/restart 子场景；不新增场景编号，扩展既有 S02 的验收口径。
- 影响的 API：无 REST/API；CLI 命令接口扩展：
  - `agent-collab/scripts/malp` 增加 `team status` / `team stop` / `team restart` 代理子命令；
  - `bin/malpctl.js` 增加 `team` 子命令转发（npm 渠道）。
- 影响的 DB 表：无。
- 影响的编排测试：无。
- 影响的测试规格：`logos/resources/test/core-S02-test-cases.md`——新增 UT-S02-27/28/29 覆盖 AI 代理 stop/status/restart；新增 ST-S02-05 覆盖 AI 端到端 stop 后团队格子释放。
- 影响的代码：
  - `skills/multiagent-loop-protocol/scripts/malp`：增加 `team` 代理逻辑；
  - `skills/multiagent-loop-protocol/scripts/team.sh`：增加 `status` 子命令，输出机器可解析的当前团队状态；
  - `bin/malpctl.js`：增加 `team` 子命令转发；
  - `scripts/test_team_launch.py`：扩展假 herdr 桩与用例覆盖新增 UT/ST；
  - `agent-collab/scripts/` 下对应副本由 sync 机制同步。
- 验收证据：本地全量回归、三平台 CI、最终 `openlogos verify`；结果仍写入既有 `logos/resources/verify/test-results.jsonl`。

## 部署影响
- 是否需要部署：否
- 部署原因：仅修改 skill 文档、CLI 脚本与测试夹具；npm 包发布是独立 release 动作，不在本提案执行范围。
- 影响环境：无
- 是否涉及数据迁移：否
- 是否需要回滚预案：否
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
    reason: 只新增状态查询与代理 stop/restart，不迁移或持久化新业务数据。
  compatibility:
    status: required
    reason: 新增 malp team 子命令与 team.sh status 子命令，须保证旧版 `team.sh start/stop` 行为不变；需要决定新增命令是否进 npm 包公开契约。
  security_privacy:
    status: required
    reason: AI 代理执行 herdr 操作须设置明确授权边界；stop/restart 涉及关闭/重建用户格子，必须经 operator 确认或限于当前会话已拉起的团队。
  public_release:
    status: none
    reason: npm 发布动作不在本提案范围；版本号与发布授权维持独立决策。
  external_commitment:
    status: none
    reason: 不新增对外服务承诺或第三方集成契约。
decisions:
  - id: C01
    category: compatibility
    source: user
    choice: 扩展 malp 与 malpctl 的 team 子命令，不删除或重命名现有 start/stop。
    reason: 用户明确要求 AI 通过 /multiagent-loop-protocol 管理 team 所有行为；保持既有命令向后兼容。
  - id: C02
    category: security_privacy
    source: user
    choice: AI 可直接执行 team status 查询；stop/restart 仅在 operator 已明确授权（如本对话中「关闭团队」）或当前会话已拉起团队时执行，破坏性操作不带 --force 自动降级为提示。
    reason: 用户认为所有操作都该可由 AI 执行，但 herdr 操作影响用户本地窗口，须保留最小安全门。
defaults:
  - id: D01
    category: product
    source: repository_fact
    choice: 优先实现 status / stop / restart 三个最常用管理行为，不扩展 team 配置修改等低频操作。
    reason: 覆盖用户当前提出的「关闭团队」及配套查询、重启需求；其余管理行为待后续提案。
unresolved: []
```

## 变更概述
把 `/multiagent-loop-protocol` skill 从「只给命令文本」升级为「AI 可直接代理执行 team 生命周期管理」。具体包括：

在 `agent-collab/scripts/malp` 统一入口中新增 `team` 代理子命令：`malp team status` 输出机器可解析的当前团队状态（成员、模式、anchor、workspace_id），`malp team stop` 调用 `team.sh stop` 关闭当前项目团队，`malp team restart` 按最近一次 `team.sh start` 的参数重新拉起（换模型/窗口时复用 GOAL.md）。在 `bin/malpctl.js` 中增加对应 `team` 子命令，使 npm 渠道也能走同一代理路径。`team.sh` 增加 `status` 子命令读取 `.team-state.json` 并输出稳定格式，stop/restart 保持现有行为不变。

SKILL.md 更新「脚本速查」与「使用步骤」，明确 AI 可通过 `/multiagent-loop-protocol` 执行 team 管理，并说明安全边界：status 可无确认执行；stop/restart 需 operator 在当前会话明确授权，或仅作用于当前会话已拉起的团队；破坏性操作不带 `--force`。`core-S02-test-cases.md` 补充 UT-S02-27/28/29 与 ST-S02-05，确保 AI 代理行为有验收口径。
