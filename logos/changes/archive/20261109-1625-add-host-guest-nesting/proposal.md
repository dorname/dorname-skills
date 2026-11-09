# 变更提案：主从集成——MALP 与宿主工程方法论的双向嵌套规范（add-host-guest-nesting）

> module: core | created: 2026-11-09

## 变更原因

MALP 铺设到启用了工程方法论（如 OpenLogos）的项目时，两条控制流在同一项目内竞争，产生四个冲突点：

1. **变更入口不统一**：MALP 架构师拆条目直接映射「改代码的任务」，而 OpenLogos 要求任何代码变更先有 `openlogos change`（guard）——出现两个权威变更清单。
2. **guard 语义被架空**：MALP 执行 agent 按条目干活，不校验 guard 存在性与范围，方法论守卫失去强制力。
3. **责任边界模糊**：bug 归监督裁决（MALP R3）还是走新变更提案（OpenLogos），无规则可依。
4. **git 状态冲突**：MALP 的「只 commit 不 push」与方法论的 merge/verify/archive/push 流交错，历史难追溯。

operator 确定的目标关系模型（双向主从嵌套）：

- **模式一**：MALP 作为主协议调度 claude/codex 等 agent，agent 内部可以走其他工程方法论 spec 干活；
- **模式二**：其他方法论（如 OpenLogos）作为主协议，在实现阶段拉起 MALP 作为副协议执行。

本质判断：两系统维度不同（MALP = agent 协作编排层「谁来做、怎么协调」；工程方法论 = 工作流规格层「做什么、凭什么改、怎么追溯」），冲突不是本质性的，只发生在「变更入口」等少数交点上——需要的是嵌套集成规范，不是谁服从谁。

## 变更类型

能力增强（skill 资产：模板/文档层规范条款 + SKILL 指南章节；**脚本与 lint 零改动**）

## 变更范围

- 影响的需求文档：无（core 模块 skip 需求链路）
- 影响的功能规格：无
- 影响的业务场景：无场景编号（模块 skip scenario）
- 影响的 API：无
- 影响的 DB 表：无
- 影响的编排测试：无
- 受影响资产：
  - `skills/multiagent-loop-protocol/templates/onboarding.md`——节 1 注入段加执行适配规则；节 4 架构师上岗词加宿主提案规划纪律；新增节 6「主从集成」操作指南
  - `skills/multiagent-loop-protocol/templates/TASKS.md`——条目示例加可选「依据:」字段（模式一授权凭证）
  - `skills/multiagent-loop-protocol/SKILL.md`——新增「协议嵌套（主从集成）」章节；协议速览/使用步骤/注意事项更新
  - `skills/multiagent-loop-protocol/scripts/*`——**不改**（GOAL.md 自由文本已覆盖模式二；集成核对是 agent 纪律不是脚本逻辑）

## 部署影响

- 是否需要部署：否
- 部署原因：skills 资产仓库（core 模块 deployment_required: false），git 提交即交付
- 影响环境：无
- 是否涉及数据迁移：否
- 是否需要回滚预案：否
- 是否需要 smoke：否

## 变更概述

**统一抽象（控制流树 + 调用边界）**：任何时刻只有一条主控制流，副协议是主控制流某个节点上被调用的「执行子程序」；调用边界固定两件事——交接输入（主协议工件 → 副协议输入）与汇聚输出（副协议验收 → 主协议判据）。

**三条通用集成规则**（两模式共享，写入 SKILL.md 新章节与 onboarding 节 6）：

1. **主协议声明**：项目里谁是控制流主人由显式声明决定（AGENTS.md/CLAUDE.md 注入段或 GOAL.md 一行，如「主控协议：MALP」/「主控协议：OpenLogos，MALP 为实现引擎」）；各角色上岗先读声明再决定行为。
2. **单一变更入口**：MALP 主时入口 = operator 定目标（派单即授权）；宿主方法论主时入口 = 该方法论的变更守卫（如 OpenLogos guard）。任何时刻只有一个。
3. **人类确认点永远浮到 operator**：嵌套再深也不允许 agent 代行权（merge/verify/archive/push）；agent 只能在派单边界核对前置状态是否满足。

**模式一（MALP 主 ⊃ 方法论副）——唯一真难点：执行 agent 无权跑宿主变更入口**：

- 执行 agent 进入项目会读到宿主规则（如 OpenLogos「无 guard 禁止改代码」），但它无权限运行 `openlogos change`（人类确认点）→ 卡死或违规风险。
- 解法 = **条目即授权凭证**：架构师派单前核对宿主前置条件已由 operator 满足（提案已建/已 merge/守卫存在），条目任务书写明「- 依据: 提案 `<slug>` 已授权，本条目在其范围内」。
- 执行适配规则（进注入段）：条目含「依据」声明 → 视为已授权，改动范围以条目为准；项目存在宿主守卫而条目无「依据」声明 → 先 `ask.sh` 问监督，禁止动手。
- 宿主方法论的人类确认点不上移丢失：由架构师在派单边界核对状态，行权仍归 operator。

**模式二（方法论主 ⊃ MALP 副）——近乎零成本**：

- 触发点：宿主流程进入实现阶段（如 OpenLogos Step 5）时，operator 授权后 `team.sh start --goal "按 <提案路径>/tasks.md 实现"`——GOAL.md 自由文本，脚本不改。
- 架构师纪律（进上岗词）：目标引用宿主提案时，拆图以提案任务清单为输入，条目不得超出提案范围；发现范围外工作 → 上报 operator，禁止把新变更意图藏进任务切片。
- 宿主守卫天然是条目范围上界（执行 R4「只 add 自己文件」天然兼容）。
- 两级验收语义分开：MALP 条目归档 = 任务级完成；宿主 verify/archive = 工程级闭环；全图完成度 100% ≠ 宿主归档，交付汇报须明示。

**实现注意**：onboarding.md 新节标题不得含「架构/执行」字样（team.sh `section_prompt` 按标题关键字取节，前置命中会截断现有上岗词提取）；新节置于节 5 之后。

**回归（OpenLogos reporter）**：UT-NEST-01 onboarding 新增节后 `section_prompt` 提取架构/执行上岗词逐字节不变（fake 模板冒烟）；UT-NEST-02 含「依据:」字段条目 `lint.py` 零违规（lint 不改的兼容性证明）；UT-NEST-03 lint_skills.py 结构校验 + 文档断言（SKILL.md 新章节存在、注入段规则条数）。
