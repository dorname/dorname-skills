# 变更提案：herdr 缺省拉起信道与按角色混合 CLI（add-herdr-default-launch）

> module: core | created: 2026-11-09

## 变更原因

operator 期望：**协作拉起角色时默认通过 herdr 拉起新的 claude 或 codex**。现状 `team.sh start` 的拉起信道降级链（herdr → tmux → 手动清单）虽然 herdr 已排首位，但存在两个差距：

1. **「默认 herdr」是隐式行为**：无显式信道参数（想强制 herdr 或强制 tmux 时做不到）；启动输出也未明示当前用了哪条信道与降级链语义——operator 无法一眼确认「这次是 herdr 拉起的」。
2. **CLI 单一**：`--cli` 是全局值，架构师与全部执行 agent 只能同一种 CLI；operator 装好 codex skill 后，无法「架构师用 claude、执行用 codex」，也无法让执行团队混合用 claude/codex。

## 变更类型

能力增强（skill 资产：team.sh 拉起逻辑增强 + SKILL.md 文档；模板/lint/其他脚本零改动）

## 变更范围

- 影响的需求文档：无（core 模块 skip 需求链路）
- 影响的功能规格：无
- 影响的业务场景：无场景编号（模块 skip scenario）
- 影响的 API：无
- 影响的 DB 表：无
- 影响的编排测试：无
- 受影响资产：
  - `skills/multiagent-loop-protocol/scripts/team.sh`——参数扩展 + 三信道按 per-agent CLI 启动
  - `skills/multiagent-loop-protocol/SKILL.md`——模式 architect 使用说明、脚本速查 team.sh 行、已知局限
  - 其他资产——**不改**（上岗词与 CLI 无关；herdr L1 机制与 trust 处理已有，本提案只改调用参数）

## 部署影响

- 是否需要部署：否
- 部署原因：skills 资产仓库（core 模块 deployment_required: false），git 提交即交付
- 影响环境：无
- 是否涉及数据迁移：否
- 是否需要回滚预案：否
- 是否需要 smoke：否

## 变更概述

**1. 新参数**：

- `--arch-cli <claude|codex|gemini>` / `--exec-cli <同|[逗号分隔列表]>`——按角色指定 CLI；缺省继承 `--cli`（保持 `--cli claude` 兼容，缺省 claude 不变）。`--exec-cli claude,codex` 时执行 agent **按编号轮流分配**（#1=claude、#2=codex、#3=claude…），实现混合团队。
- `--channel auto|herdr|tmux|manual`——缺省 `auto` = 现有降级链语义不变（**herdr 缺省优先**）；显式指定时只走该信道（如 `--channel herdr` 而 herdr 不可用 → 直接报错退出，不再静默降级 tmux）。
- 启动输出首行明示：`[team] 拉起信道：herdr（缺省优先；降级链 herdr → tmux → 手动清单）`，让 operator 一眼确认「默认通过 herdr 拉起」。

**2. team.sh 内部改造**：

- `template_for <cli>` 函数：缺省启动命令模板按 CLI 生成（`claude "{prompt}"` / `codex ...` / `gemini ...`）；`--cmd-template` 显式传入时仍作用于 L2/L3 全部 agent（兼容不变）。
- `start_herdr_agent` / `launch_tmux` / `launch_manual` 改为**按 agent 取自己的 CLI**（架构师用 ARCH_CLI，执行 #i 用 EXEC_CLIS[i]），herdr 信道传 `--kind <该 agent 的 cli>`。
- 校验：`--arch-cli`/`--exec-cli` 取值与 `--cli` 同集（claude|codex|gemini）；非法值 exit 2。

**3. SKILL.md**：模式 architect 第 1 步补参数示例（`--exec-cli codex` / `--exec-cli claude,codex` / `--channel herdr`）；脚本速查 team.sh 行更新；已知局限补「`--cmd-template` 显式指定时不支持 per-agent CLI 差异化（单一模板作用于全部 L2/L3 agent）」。

**回归（OpenLogos reporter）**：UT-TEAM-01 缺省 auto 降级链不变（fake herdr running → 走 herdr，--kind 为缺省 claude）；UT-TEAM-02 `--exec-cli codex` 混合（架构 --kind claude、执行 --kind codex）与 `--exec-cli claude,codex` 轮流分配断言（fake herdr 调用序列）；UT-TEAM-03 `--channel herdr` 且 herdr 不可用 → 报错退出（不静默降级）；`--channel tmux` 强制走 L2（TMUXBIN PATH 构造）；UT-TEAM-04 非法 CLI/信道值 exit 2 + GOAL.md 落盘不受影响；先跑 lint_skills.py 防 jsonl 覆盖。
