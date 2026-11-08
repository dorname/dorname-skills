# 变更提案：架构师角色与团队编排——目标驱动的全流程多智能体开发（add-architect-team-orchestration）

> module: core | created: 2026-11-09

## 变更原因

MALP 现有「监督-执行」两层覆盖单轮任务循环（派单→认领→交付→复验→归档），但 operator 想完成一个完整开发流程时仍需全程手工协调：

1. **缺规划层**：无人把「目标」拆解为带依赖关系的任务图；监督是应答式的（等条目出现），不主动规划。
2. **缺团队拉起**：init/上岗全靠 operator 逐个手工拉起 agent 会话、逐个发上岗词——多角色协作的启动成本高，「丝滑」无从谈起。
3. **缺全流程视角**：status 只有单条目状态，没有「目标 → 里程碑 → 全图完成度」的进度表达；operator 无法一眼看到「整个开发流程走到哪了」。

目标（operator 确定）：**一条命令拉起含架构师的完整开发团队，架构师把目标拆成依赖图任务，指挥监督+执行走完整个开发流程并交付汇报。**

## 变更类型

能力增强（skill 资产：新增脚本 + 模板/文档 + lint 增强，不涉及需求/设计/接口变更）

## 变更范围

- 影响的需求文档：无（core 模块 skip 需求链路）
- 影响的功能规格：无
- 影响的业务场景：无场景编号（模块 skip scenario）
- 影响的 API：无
- 影响的 DB 表：无
- 影响的编排测试：无
- 受影响资产：
  - `skills/multiagent-loop-protocol/scripts/team.sh`——**新增**，一键拉起/停止团队
  - `skills/multiagent-loop-protocol/scripts/lint.py`——里程碑字段校验、status 里程碑分组与全图完成度
  - `skills/multiagent-loop-protocol/SKILL.md`——新增「模式 architect」、R10 编排规则、脚本速查、协议速览更新
  - `skills/multiagent-loop-protocol/templates/onboarding.md`——架构师上岗词模板
  - `skills/multiagent-loop-protocol/templates/TASKS.md`——可选 `- 里程碑:` 字段说明
  - `skills/multiagent-loop-protocol/templates/GOAL.md`——**新增**，operator 目标落盘模板

## 部署影响

- 是否需要部署：否
- 部署原因：skills 资产仓库（core 模块 deployment_required: false），git 提交即交付
- 影响环境：无
- 是否涉及数据迁移：否
- 是否需要回滚预案：否
- 是否需要 smoke：否

## 变更概述

**设计原则（保持 MALP 直白哲学）**：架构师不引入第三协议层——它是**监督角色的规划形态**（同一主审域，同 R1-R9 约束），新增专属上岗模式与编排职责（R10）；文件信道零新增机制，全部复用 TASKS.md 条目依赖图（issue #6 已落地的优先级/依赖字段）与 watch 反向唤醒（issue #4 已落地的快照 diff）。

**1. 模式 architect（SKILL.md 新增 + onboarding 上岗词）**：
1. 上岗：读协议资产 → OWNERS.md 登记主审（架构师即主审）→ 读 `agent-collab/GOAL.md`（operator 目标）
2. 规划：把目标拆为编号条目**依赖图**（任务书 + 可 grep 验收断言 + 预算档 + 优先级 + 依赖 + 可选 `- 里程碑: M<N>`），写入 TASKS.md 进行中区；图自检三律——依赖只指向更小编号（天然无环）、每条目验收可机械判定、单条目预算 S/M 不跨模块
3. 编排：`team.sh start` 拉起执行 agent → `watch.sh start --notify-cmd` 反向唤醒 → 依赖解锁条目被 R8 自动取走 → 按 ACK 触发独立复验 → 归档；里程碑边界（该里程碑全部条目归档）落里程碑复核汇报
4. 收官：全图归档后（`lint.py status` 完成度 100%）产出交付汇报（目标达成情况 / ARCHIVE 汇总 / 遗留与建议），上报 operator；push 与权限动作仍归 operator
5. 降级纪律：三信道拉起失败 → NOTIFY.md 告警 + 上报 operator（不静默放弃）；规划不确定（目标含糊/验收不可判定）→ 停下向 operator 提问，禁止猜

**2. team.sh（新增）**：
- `team.sh start --goal "目标文本" [--exec N] [--architect <名>] [--cli claude|codex|gemini] [--cmd-template <模板>]`
  - 先把目标写入 `agent-collab/GOAL.md`（时间戳 + 目标文本；gitignore 已忽略）
  - tmux 可用：新建 `malp-arch` 会话（架构师上岗词）+ N 个 `malp-exec-<i>` 会话（执行上岗词）；各 CLI 启动命令经 `--cmd-template`（缺省按 --cli 预置：claude → `claude "<上岗词>"`，codex/gemini 同构）
  - tmux 不可用：**降级输出逐条手动启动命令清单**（每 agent 一行完整可复制命令），退出码 0（清单即交付，不算失败）
- `team.sh stop`：kill 本协议会话 + `watch.sh stop`
- 不自动 push、不做权限动作——operator 终审点不变

**3. GOAL.md 模板（新增）**：`# 目标`（operator 原文）+ `# 约束`（可选）+ 时间戳；架构师规划的唯一输入，避免上岗词内嵌长文本。

**4. 里程碑字段（lint.py + TASKS.md 模板）**：条目头可选 `- 里程碑: M<N>`（N 为正整数）；validate 校验语法；`status` 输出补「按里程碑分组」与**全图完成度**（已归档/总条目数、各里程碑完成 x/y）——operator 与架构师的全流程进度一眼可见。

**5. R10 编排规则（SKILL.md）**：架构师职责与全流程闭环定义——目标→规划→拉起→流转（R8 自动取任务）→复验归档→里程碑复核→交付汇报；明确「架构师可兼监督主审；执行 agent 的 R1-R9 不变」。

**回归（OpenLogos reporter）**：UT-ARCH-11 里程碑字段校验（合法/非法/缺省）+ status 里程碑分组与完成度；UT-ARCH-12 team.sh 无 tmux 降级清单确定性输出 + GOAL.md 落盘；UT-ARCH-13 全流程模拟——目标拆图后按依赖顺序全图归档，status 完成度 100%。
