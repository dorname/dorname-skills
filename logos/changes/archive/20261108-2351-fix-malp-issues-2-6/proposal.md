# 变更提案：修复 issue #2~#6（并发安全 + CLAIM 租约 + 可观测性 + 信任模型 + 调度表达力）

> module: core | created: 2026-11-08

## 变更原因

第二轮开发者/架构师双视角验证产出 5 个 issue（#2~#6），用户已授权修复：

- **#2 正确性（P1）**：TASKS.md 并发写无互斥——4 进程并发 claim 实测出现丢失更新（成功回执但 CLAIM 行静默消失）与固定 `.tmp` 文件名互相消费导致的未捕获 `FileNotFoundError`。
- **#3 CLAIM 租约**：认领无时效，executor 失联后条目永久卡死，监督无机械信号判断「谁死了」。
- **#4 可观测性**：无全局视图命令；执行→监督方向无反向唤醒（watch.sh 只追加日志）。
- **#5 信任模型**：ask.sh 对 answers/ 无签名校验，任意 agent 可伪造监督答复（提示注入面）；R9 未覆盖 questions/answers 写权限。
- **#6 调度表达力**：条目无优先级与依赖字段，编号 FIFO 无法表达轻重缓急与先后约束。

## 变更类型

代码级修复 + 能力增强（skill 资产：脚本与模板直接修改，不涉及需求/设计/接口变更）

## 变更范围

- 影响的需求文档：无（core 模块 skip 需求链路）
- 影响的功能规格：无
- 影响的业务场景：无场景编号（模块 skip scenario）
- 影响的 API：无
- 影响的 DB 表：无
- 影响的编排测试：无
- 受影响资产：
  - `skills/multiagent-loop-protocol/scripts/lint.py`——并发锁、status/answer/reclaim 新命令、优先级/依赖校验
  - `skills/multiagent-loop-protocol/scripts/ask.sh`——答复签名校验
  - `skills/multiagent-loop-protocol/scripts/watch.sh`——反向唤醒通知
  - `skills/multiagent-loop-protocol/templates/TASKS.md`——条目格式补可选字段、答复签名格式
  - `skills/multiagent-loop-protocol/templates/onboarding.md`——心跳纪律、答复签名说明
  - `skills/multiagent-loop-protocol/SKILL.md`——R8 取任务规则升级、R9 补条款、脚本速查、已知局限更新

## 部署影响

- 是否需要部署：否
- 部署原因：skills 资产仓库（core 模块 deployment_required: false），git 提交即交付
- 影响环境：无
- 是否涉及数据迁移：否
- 是否需要回滚预案：否
- 是否需要 smoke：否

## 变更概述

**#2 并发安全（lint.py）**：① 新增 `TASKS.md.lock` 文件锁（fcntl.flock，无 fcntl 平台退化为警告+单写者提示），把 claim/ack/archive 的「读-改-写-复验」整段放入临界区；② `_atomic_write` 临时文件改为 `TASKS.md.tmp.<pid>`（进程唯一）并在 finally 清理；③ 写路径 `OSError` 捕获转 `die()` 优雅报错，保持退出码语义。

**#3 CLAIM 租约（lint.py status/reclaim + 心跳纪律）**：① 新增 `lint.py status [--stale-after N]`——列进行中条目（CLAIM 持有者+时长、stale 标记、ACK 状态）、问询信箱待答复/未签名数、归档总量；stale 判定综合 CLAIM 时间戳与 NOTIFY.md 最后心跳/上岗时间（有心跳不算死）。② 新增 `lint.py reclaim <条目号> --as <新名> --by <监督名>`——落「作废CLAIM」留痕行 + 新 CLAIM，仅监督/operator 可调用；条目已有 ACK 时拒绝。③ onboarding/SKILL.md 补执行期心跳纪律（长任务周期追加 `执行(x) 心跳 <unix>`）。validate_tasks 新增「作废CLAIM」行语法校验。

**#4 可观测性（status + watch.sh 反向唤醒）**：status 即 #4 全局视图（与 #3 共用实现）；watch.sh start 支持 `--notify-cmd <模板>`（占位符 `{line}`），未传时自动探测 tmux `malp-sup-*` 会话 send-keys 唤醒，均不可用则维持纯日志（现状兼容）。

**#5 信任模型（ask.sh + lint.py answer + R9 条款）**：① ask.sh 消费 answers 前校验签名行 `答复(监督(x)|operator(x)): ... —— 署名`，缺失视为无效继续等待；② 新增 `lint.py answer <条目号> <SEQ> "内容" --as <名> [--role 监督|operator]` 受控代落，监督角色要求 OWNERS.md 有主审登记；③ R9 明文补「questions/ 仅执行写、answers/ 仅监督或 operator 经 lint.py answer 写」；status 报告未签名答复文件数。

**#6 调度表达力（可选字段）**：条目头可选 `- 优先级: (P0|P1|P2|P3)`（缺省 P2）与 `- 依赖: #N[, #M]`（必须指向更小编号，编号递增特性天然防环）；lint 校验字段语法；claim 时机械校验依赖编号已归档（ARCHIVE.md）否则拒绝；R8 取任务规则升级为「最高优先级优先、同级最小编号、跳过依赖未归档条目」。

**回归**：新增 UT-ARCH-01~07（并发 claim 全落盘、status stale 判定、reclaim 作废留痕、answer 签名消费/无签名忽略、优先级与依赖校验、原 UT-FIX-01~07 不回归、lint_skills），全部写入 OpenLogos reporter。
