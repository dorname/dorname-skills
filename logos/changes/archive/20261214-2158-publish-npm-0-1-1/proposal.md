# 变更提案：publish-npm-0-1-1

> module: core | created: 2026-12-14

## 变更原因

`ai-manage-team-lifecycle` 提案已实现并归档（`main` 已推送），新增了 `team.sh status/restart`、`malpctl team` 等能力。当前 npm 包 `@dorname/multiagent-loop-protocol` 仍为 `0.1.0`，未包含这些变更。由于旧版本 `0.1.0` 无法通过 `unpublish` 撤回（granular token 受 npm 2FA 绕过策略限制，返回 `E403`），需要以新版本 `0.1.1` 重新发布 npm 包，使 npm 渠道用户可获得最新实现。

## 最小实现论证

> S35/S09：本段**不进 canonical 必填章节**——缺段、未填、占位残留三者均不触发任何检查。
> 它是自律提示，作用在设计发生**之前**；事后的规模信号由 change-lint 的观测 warning 承担。

- 先检索既有机制：npm 包已在 `add-cross-platform-npm` 提案中发布为 `0.1.0`，`package.json`、发布脚本 `pack:check`、CI 三平台验证均已就位；只需 bump 版本号并重新 `npm publish`。
- 为什么不能更小：无法通过覆盖同版本号发布（npm registry 禁止，且当前 token 无法 unpublish），因此必须提升 patch 版本。
- 本提案主动砍掉的：不做功能代码改动（已在 `ai-manage-team-lifecycle` 完成）；不做新的测试规格 delta；不做部署 smoke（npm 发布本身无法在本仓库 smoke 验证，发布成功即为交付证据）。

## 变更类型

代码级（仅修改 `package.json` 版本号并执行 npm 发布；无需求/设计/接口契约变更）

## 变更范围

- 影响的需求文档：无
- 影响的功能规格：无
- 影响的业务场景：无
- 影响的 API：无
- 影响的 DB 表：无
- 影响的编排测试：无

## 部署影响

- 是否需要部署：否
- 部署原因：npm 包发布是独立的 registry 发布动作，不属于应用部署流程
- 影响环境：npm registry（公开包）
- 是否涉及数据迁移：否
- 是否需要回滚预案：否
- 是否需要 smoke：否

## UI/UX 变更声明

```yaml
ui_impact: false
design_system_mode: generated
design_system_fallback_reason: ""
pages: []
```

## 决策澄清

```yaml
schema: openlogos/clarification@1
mode: adaptive
status: complete
impacts:
  data:
    status: none
    reason: 只改 package.json 版本号，无数据迁移或持久化变更。
  compatibility:
    status: required
    reason: 0.1.1 向后兼容 0.1.0，新增命令为纯新增，不删除或重命名现有命令。
  security_privacy:
    status: none
    reason: 不涉及权限、密钥或隐私数据变更。
  public_release:
    status: required
    reason: npm 包公开发布，版本号 0.1.1 进入公开 registry。
  external_commitment:
    status: none
    reason: 不新增对外服务承诺或第三方集成契约。
decisions:
  - id: C01
    category: public_release
    source: user
    choice: 将版本从 0.1.0 bump 到 0.1.1 后执行 npm publish
    reason: 用户明确要求覆盖发布，npm unpublish 因 token 策略失败，唯一可行路径是发新版本。
unresolved: []
defaults: []
```

## 复用测试 ID

- UT-S04-34 — malpctl install 安装到多 agent 目录并带溯源标记
- UT-S04-35 — install 幂等更新行为
- UT-S04-36 — install 对无标记目录拒绝与 --force 覆盖
- UT-S04-37 — install dry-run 与缺省推断
- UT-S04-38 — uninstall 只删带本渠道标记的目录
- UT-S04-40 — malpctl init/sync 转发与 Bash 定位
- UT-S04-41 — malpctl 无参数帮助
- UT-S04-42 — npm run pack:check
- UT-S04-43 — pack-check 自检
- ST-S04-01 — 统一入口端到端流程


## 变更概述

本次变更只改 `package.json` 的 `version` 字段（`0.1.0` → `0.1.1`），然后执行 `npm publish`，把 `ai-manage-team-lifecycle` 已实现并合并到 `main` 的最新能力发布到 npm。发布成功后该版本即对 `npx @dorname/multiagent-loop-protocol` 和 `npm install -g @dorname/multiagent-loop-protocol` 用户可见。
