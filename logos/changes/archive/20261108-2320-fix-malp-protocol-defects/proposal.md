# 变更提案：修复 MALP 协议实机验证发现的行为缺陷与易用性问题

> module: core | created: 2026-11-08

## 变更原因

以开发者视角对 `skills/multiagent-loop-protocol`（MALP malp/v1）做 sandbox 实机验证（全新 git 项目按 init 步骤铺设、走通 claim → ack → 归档 / worktree / watch 全链路），发现 8 项问题并已提交为 GitHub issue [#1](https://github.com/dorname/dorname-skills/issues/1)。其中 2 项为行为缺陷（署名正则拒绝含点号模型名、archive commit 卷入暂存区他人内容）、1 项为认领死锁陷阱（非法 CLAIM 锁死条目）、1 项输出缺陷（lint 错误消息路径粘连）、4 项易用性问题（模板缺失、占位符歧义、文档引用悬空、重复读盘）。本提案逐项修复并做回归验证。

## 变更类型

代码级修复（skill 资产：脚本逻辑修复 + 模板/文档补齐，不涉及需求/设计/接口变更）

## 变更范围

- 影响的需求文档：无（core 模块为 skills 资产管理，skip 需求链路）
- 影响的功能规格：无
- 影响的业务场景：无场景编号（模块 skip scenario）
- 影响的 API：无（模块 skip api）
- 影响的 DB 表：无（模块 skip database）
- 影响的编排测试：无（模块 skip scenario）
- 受影响资产：
  - `skills/multiagent-loop-protocol/scripts/lint.py`（4 处：署名正则 / archive 提交范围 / 认领占位判定 / 错误输出格式）
  - `skills/multiagent-loop-protocol/templates/OWNERS.md`（新增模板）
  - `skills/multiagent-loop-protocol/templates/NOTIFY.md`（新增模板）
  - `skills/multiagent-loop-protocol/templates/onboarding.md`（占位符措辞）
  - `skills/multiagent-loop-protocol/SKILL.md`（init 步骤 2 引用模板、署名字符说明、`<unix>` 措辞、已知局限引用修复）
  - `logos/logos-project.yaml`（resource_index 补登新增模板资产，保持索引完整）

## 部署影响

- 是否需要部署：否
- 部署原因：本仓库为个人 skills 资产仓库（core 模块 deployment_required: false），无运行时服务；修复以 git 提交交付
- 影响环境：无
- 是否涉及数据迁移：否
- 是否需要回滚预案：否
- 是否需要 smoke：否

## 变更概述

针对 issue #1 的 8 项发现，对 MALP skill 资产做代码级修复：

1. **署名正则放宽**：`lint.py` 的 `DISPATCH_RE / CLAIM_RE / ACK_RE / VERDICT_RE` 署名段 `[\w -]+` 放宽为 `[\w .-]+`，使 `监督(gemini-2.5-pro)`、`执行(gpt-5.1)` 等含点号模型名署名合法；SKILL.md「署名三种」处同步注明允许字符。
2. **archive 提交范围收口**：`cmd_archive` 的 `git commit` 增加 `-- <ARCHIVE.md 相对路径>` pathspec，归档 commit 只含 ARCHIVE.md，杜绝卷入暂存区中他人 staged 内容（实测曾卷入无关文件）。
3. **认领占位判定修正**：`cmd_claim` 仅将**语法合法**的 CLAIM 行视为有效占位；存在非法 CLAIM 时拒绝认领并提示监督清理，消除「claim 说已有 CLAIM、lint 说语法非法」的工具互斥死锁。同时消除该函数 3 次重复读盘解析。
4. **lint 错误输出修复**：`run_validators` 违规输出明确文件归属与分隔（result.md 的错误不再与 TASKS.md 路径粘连）。
5. **模板补齐**：新增 `templates/OWNERS.md`（主审域登记格式）与 `templates/NOTIFY.md`（心跳/告警行格式）模板，SKILL.md init 步骤 2 从「创建空文件（含一行说明）」改为「复制模板」，消除不同 agent 执行 init 的产出不一致。
6. **文档修正**：`<unix>` 统一为 `<unix 秒级整数>`（SKILL.md + onboarding.md）；SKILL.md「已知局限」的悬空引用（「详见变更提案 reviews/」）改为本仓库归档绝对路径并内联自查要点。

修复后按 issue #1 的复现场景做 sandbox 回归验证（含点署名派单、stage 无关文件后 archive、非法 CLAIM 后 claim、worktree/watch 链路），并运行 `python3 scripts/lint_skills.py` 自检、写入 OpenLogos reporter（test-results.jsonl）。
