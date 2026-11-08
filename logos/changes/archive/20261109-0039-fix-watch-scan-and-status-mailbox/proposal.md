# 变更提案：修复 watch 扫描盲区与 status 信箱统计错报（真实验证发现）

> module: core | created: 2026-11-09

## 变更原因

fix-malp-issues-2-6 合入后，按用户要求在真实项目（/tmp 独立 git 项目，init 真实铺设 → 派单 5 条目 → 并发认领 → 交付 → 复验归档 → 问询答复 → stale/reclaim）端到端真实验证 issue #2~#6 修复。核心四项（#2 并发安全 / #3 stale+reclaim / #5 ask 防伪造 / #6 优先级依赖）验证通过；同时发现 2 个本轮修复自身引入的真 bug 与 3 个可用性缺口（均有现场实锤）：

- **[bug-1] watch.sh 丢回执（阻塞关 issue #4）**：现行「基线行数 + 尾部窗口」判定配方隐含假设「新行追加在文件尾」，而 `lint.py claim/ack` 经 `insert_receipt` 把回执**插入各条目块内（文件中部）**——文件总行数每次 +1，但窗口 `[BASE+1, TOTAL]` 读到的是尾部旧内容位移。真实场景实测：中部插入的 4 条 CLAIM 与 1 条 ACK 全部漏捕；仅插入点贴近文件尾的 1 条 CLAIM 与 echo 尾部追加被捕获。受控插桩实验复现实锤（debug 日志记录 BASE=58 TOTAL=62 窗口读到尾部字段行）。此前回归用例一律用尾部追加模拟回执，掩盖了该盲区。
- **[bug-2] status 信箱统计错报（阻塞关 issue #5）**：`ANSWER_SIGNATURE_RE.search` 的 `^` 锚在非 MULTILINE 模式下只匹配文本首行，而 `lint.py answer` 落盘的答复文件首行为「时间: ...」，答复行在第二行——合法签名答复永远被统计为「未签名」（实测 status 报「未签名答复 2（2-1.md, 2-2.md）」，其中 2-1.md 为刚落的合法签名答复）。ask.sh 用 grep 逐行匹配不受影响，消费路径正常。
- **[gap-3] answer 无覆盖路径**：伪造/半成品 answers 文件占坑后，合法 `lint.py answer` 被「一问一答」规则拒绝，监督只能手工 rm 后重落（R9 允许监督写 answers/ 但无工具支持）。
- **[gap-4] 占坑烧额度**：无效 answers 文件占坑会消耗「每任务限 3 次」问询额度中的序号（SEQ 跳号）。
- **[gap-5] 审查结论落位易误用**：SKILL.md 只说「受控单行追加」，实测监督（本验证中的操作者）首次即误用 `>>` 追加到文件尾（落入最后一个条目块），被 archive 正确拒绝后才纠正——协议语义是「追加到对应条目块内」，文档未明示。

## 变更类型

代码级缺陷修复 + 可用性补强（skill 资产：脚本与文档修改，不涉及需求/设计/接口变更）

## 变更范围

- 影响的需求文档：无（core 模块 skip 需求链路）
- 影响的功能规格：无
- 影响的业务场景：无场景编号（模块 skip scenario）
- 影响的 API：无
- 影响的 DB 表：无
- 影响的编排测试：无
- 受影响资产：
  - `skills/multiagent-loop-protocol/scripts/watch.sh`——后台判定配方重写（快照 diff）
  - `skills/multiagent-loop-protocol/scripts/lint.py`——ANSWER_SIGNATURE_RE 修锚定、answer 补 `--force`
  - `skills/multiagent-loop-protocol/scripts/ask.sh`——无效占坑提示补指引
  - `skills/multiagent-loop-protocol/SKILL.md`——审查结论落位明示、脚本速查补 `--force`、已知局限更新
  - `skills/multiagent-loop-protocol/templates/TASKS.md`——审查结论落位注释补一句

## 部署影响

- 是否需要部署：否
- 部署原因：skills 资产仓库（core 模块 deployment_required: false），git 提交即交付
- 影响环境：无
- 是否涉及数据迁移：否
- 是否需要回滚预案：否
- 是否需要 smoke：否

## 变更概述

**bug-1 watch.sh 判定配方重写**：放弃行数窗口，改为「全量回执行快照 diff」——每轮 `grep -F -e "ACK(" -e "CLAIM(" -e "审查结论(" -e "作废CLAIM(" "$TASKS"` 提取全部回执行写入本轮快照，与上轮快照 `grep -Fxvf` 求新增集（整行精确匹配），新增行逐条写日志并触发 notify/tmux 唤醒；每轮末以本轮快照覆盖上轮。天然免疫「条目块内插入」与「归档导致文件缩短」，不再依赖任何行号假设。快照文件落 `agent-collab/.watch-snapshot`（gitignore 已忽略 agent-collab/*，不进版本库）；启动时以当前现状建基线（不通知存量回执）；stop 时清理快照文件。同一文本行重复出现（CLAIM 含秒级时间戳，概率趋零）不重复告警，作为已知局限记录。

**bug-2 ANSWER_SIGNATURE_RE 修锚定**：`re.compile(..., re.M)`（多行模式，`^` 锚每行行首）——与 ask.sh 的 grep 逐行语义对齐，多行答复文件（「时间:」头 + 签名答复行）正确判定为已签名。

**gap-3 answer 补 `--force`**：`lint.py answer <条目号> <SEQ> "内容" --as <名> [--role ...] [--force]`——目标文件已存在且**不含合法签名**时允许覆盖（处置伪造/半成品占坑，gap-4 连带解决：同号覆盖不跳 SEQ）；已含合法签名则即便 `--force` 也拒绝（防误覆盖合法答复）。

**gap-4 ask.sh 提示补指引**：发现无签名占坑文件时，提示语追加「监督可经 lint.py answer --force 覆盖此无效文件」。

**gap-5 文档明示落位**：SKILL.md 监督步骤 6 明示「审查结论追加到对应条目块内（与该条目 ACK 相邻）」；脚本速查 answer 行补 `[--force]`；已知局限更新（watch 判定改为快照 diff 后重述、同文本行去重说明）；templates/TASKS.md 注释同步一句。

**回归**：新增 UT-ARCH-08（lint.py claim 中部插入后 watch 快照 diff 捕获——bug-1 回归用例）、UT-ARCH-09（status 信箱统计多行签名答复判已签名 + answer --force 覆盖无效占坑/拒绝覆盖合法答复——bug-2 + gap-3 用例）、UT-ARCH-10（原 UT-ARCH-06 场景含尾部追加唤醒不回归）；全部写入 OpenLogos reporter。
