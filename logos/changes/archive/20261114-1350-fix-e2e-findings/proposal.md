# 变更提案：端到端演练断点修复 + 移除 tmux 信道（fix-e2e-findings）

> module: core | created: 2026-11-14

## 变更原因

2026-11-14 真实项目端到端演练（/home/kyle/malp-e2e-demo，herdr 混合团队 claude+codex 全链路交付）验证协议本体零问题，但暴露 4 个工程接缝断点，其中 2 个 P0 直接阻断「一句话唤起无人值守」体验：

1. **P0——init 铺设不完整**：init 只复制 4 件账本模板，不含 `onboarding.md`（上岗词来源）与 `result.md`（交付物六字段模板）；`team.sh` 项目内找不到模板直接 exit 2（演练靠 `MALP_TEMPLATES` 环境变量逃生门绕过）；演练中 Codex 被迫从 skill 安装目录找 result 模板——未装 skill 的机器上即断链。
2. **P0——无人值守 agent 权限确认死锁**：Codex `approval_policy="on-request"` 对沙箱外命令（worktree.sh、python heredoc 等）一律弹确认屏，无人值守进程无人按键 = 永久卡死（演练人工解锁 2 次）；且 `permissions.sh` 白名单缺 `worktree.sh`（「低频不入集」决策在无人值守场景不成立——R8 要求并行任务必须建 worktree，协议命令必须免确认）。
3. **P1——拉起布局只有 tab 隔离**：每 agent 一个独立 tab，operator 无法同屏观察团队；herdr 原生支持 `pane split`，可低成本提供 split 同屏布局。
4. **P1——guard-check 误拦扩大化**：属 OpenLogos hook 资产（非本 skill），演练实证再 +3——**本提案不含**，留待办 3 单独处理。

**operator 补充决策（2026-11-14）**：MALP **整体移除 tmux 信道**——拉起只认 herdr（降级链变 herdr → 手动清单），watch 反向唤醒删 tmux send-keys 探测。理由：团队环境以 herdr 为准（herdr 底层即 tmux，无需裸 tmux 会话层）；tmux 信道历史上还引入过上岗词注入缺陷（printf 无 % 忽略参数，add-herdr-default-launch 顺带修复），移除即消除整类风险面。

## 变更类型

缺陷修复 + 能力增强 + 范围收缩（skill 资产：team.sh / watch.sh / permissions.sh / SKILL.md；模板与 lint 零改动）

## 变更范围

- 影响的需求文档：无（core 模块 skip 需求链路）
- 影响的功能规格：无
- 影响的业务场景：无场景编号（模块 skip scenario）
- 影响的 API：无
- 影响的 DB 表：无
- 影响的编排测试：无
- 受影响资产：
  - `skills/multiagent-loop-protocol/scripts/team.sh`——模板探测项目内优先 + `--layout tab|split` + **删除 launch_tmux / --channel tmux / 降级链改两跳**
  - `skills/multiagent-loop-protocol/scripts/watch.sh`——**删除 tmux malp-sup-* 探测与 send-keys 信道**（唤醒链：显式 --notify-cmd 模板 > 纯日志）
  - `skills/multiagent-loop-protocol/scripts/permissions.sh`——白名单补 worktree.sh + codex 策略默认改 never（可回退）
  - `skills/multiagent-loop-protocol/SKILL.md`——init 步骤（模板目录复制）、tmux 全部描述移除（速览/init 探测/架构师/速查/已知局限）、--layout 示例、已知局限更新
  - 其他资产——**不改**（lint/ask/worktree/install/模板文件本体）

## 部署影响

- 是否需要部署：否
- 部署原因：skills 资产仓库（core 模块 deployment_required: false），git 提交即交付
- 影响环境：无
- 是否涉及数据迁移：否
- 是否需要回滚预案：否
- 是否需要 smoke：否

## 变更概述

**1. init 铺设完整性（修 P0-1）**：

- SKILL.md init 第 2 步改为：复制 `templates/` **整个目录** → `agent-collab/templates/`（含 onboarding.md 上岗词、result.md 交付模板及未来新增模板），4 件账本模板位置不变；`.gitignore` 反向规则补 `!agent-collab/templates/`（模板进版本库，新机器 clone 即得）。
- `team.sh` 的 `find_templates` 探测链头部插入项目内路径：`$COLLAB/templates`（找到即用）；原 MALP_TEMPLATES 变量与向上探测保留作回退（skill 源仓库内开发场景）。

**2. 无人值守权限修复（修 P0-2）**：

- `permissions.sh` 白名单补 `worktree.sh` 4 条 glob（相对/绝对 × `worktree.sh*`），常量集 8→12 条；`install.sh` 仍不入集（装机是 operator 交互场景，非无人值守 agent 命令）。
- codex 侧 `approval_policy` 默认由 `"on-request"` 改 **`"never"`**（`[sandbox_workspace_write]` 兜底 = codex full-auto 等价组合——无人值守必需）；新增 `--codex-policy on-request|never`（缺省 never）显式回退；写入输出风险明示；已有用户自配跳过不覆盖不变。

**3. split 同屏布局（修 P1-3，仅 herdr 信道）**：

- `team.sh` 新参数 `--layout tab|split`（缺省 tab 行为不变）：split 模式下执行 agent 不再 `herdr tab create`，改 `herdr pane split --direction down --ratio 0.5 --cwd` 在 root 窗口纵向分屏——一个界面同屏观察全团队。L3 手动清单不适用 split（人工开窗），维持逐条命令。

**4. 移除 tmux 信道（operator 决策）**：

- `team.sh`：删 `launch_tmux` 函数；降级链 `auto` 变两跳 **herdr → 手动清单**；`--channel` 取值改 `auto|herdr|manual`（`tmux` 值删除，传入 exit 2）；`--cmd-template` 语义简化为「仅作用于手动清单的启动命令模板」。
- `watch.sh`：删 tmux `malp-sup-*` 会话探测与 `tmux send-keys` 信道；唤醒链两态：显式 `--notify-cmd` 模板 > 纯日志（watch.log）。
- SKILL.md：速览/使用步骤/脚本速查/已知局限中全部 L2/tmux 描述移除或改述。

**5. SKILL.md 文档**：init 第 2/4 步与打印指引更新（模板目录）、模式 architect 第 1 步补 `--layout split` 示例、脚本速查 team.sh/permissions.sh/watch.sh 行更新、已知局限更新（tmux 移除；MALP_TEMPLATES 改述为回退通道；codex never 策略风险说明）。

**回归（OpenLogos reporter）**：UT-FIX-01 模板探测（项目内 `agent-collab/templates/onboarding.md` 命中，无 MALP_TEMPLATES 时 manual 信道可输出上岗词清单）；UT-FIX-02 白名单 12 条（含 worktree.sh 四变体）+ codex 默认 never + `--codex-policy on-request` 回退 + 用户自配跳过不变；UT-FIX-03 `--layout split` herdr 调用序列（`pane split --direction down` ×N、无 `tab create`）+ 缺省 tab 不变；UT-FIX-04 tmux 移除断言（`--channel tmux` exit 2；auto 在无 herdr 环境直接落手动清单不建 tmux 会话；watch.sh 无 tmux 命令调用）+ lint_skills 通过。先跑 lint_skills.py 防 jsonl 覆盖。
