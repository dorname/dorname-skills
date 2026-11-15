# 变更提案：AGENTS.md 同步工具化（sync.sh）

## 变更原因

MALP skill 已知局限（SKILL.md 注意事项原文）：「注入段与上岗词是 init 时的快照拷贝，MALP skill 升级（如主从集成条款）后已铺设项目不会自动获得新条款——需手动同步 AGENTS.md 中的 MALP 注入段并重新下发各角色上岗词」。主从集成提案（add-host-guest-nesting）落地时此痛点已实际出现：所有已铺设项目的注入段缺第 8 条（条目即授权凭证），逐项目手工补齐不可扩展。用户待办清单第 ② 项（malp-followup-todos）指定工具化解决。

## 变更类型

代码级修复（skill 仓库工具增强；无 API / DB / 部署面）

## 变更范围

- 影响的需求文档：无（skills 仓库无 PRD 链）
- 影响的功能规格：无
- 影响的业务场景：无新场景编号
- 影响的部署方案：无
- 影响的 API：无
- 影响的 DB 表：无
- 影响的编排测试：无
- 影响的 smoke 测试：无
- 新增/修改代码：
  - `skills/multiagent-loop-protocol/scripts/sync.sh`（新增）
  - `skills/multiagent-loop-protocol/SKILL.md`（修改）

## 部署影响

- 是否需要部署：否
- 部署原因：skill 脚本仓库，无运行时环境
- 影响环境：无
- 是否涉及数据迁移：否
- 是否需要回滚预案：否（git revert 即回滚）
- 是否需要 smoke：否

## 变更概述

新增 `sync.sh`：已铺设 MALP 的项目一键获得 skill 升级后的协议资产。三条同步轴 + 一条铁律：

1. **注入段同步**（核心）：从源 `templates/onboarding.md` 第 1 节提取最新注入段，更新目标项目 AGENTS.md（及 CLAUDE.md / GEMINI.md 等 CLI 等价文件，与 init 第 5 步同集）。写入采用 `<!-- MALP malp/v1 -->` … `<!-- /MALP malp/v1 -->` BEGIN/END 标记块（沿 permissions.sh managed 标记模式）：已有标记块 → 块内整段替换；无标记旧段（存量项目，仅 BEGIN 行 `<!-- MALP malp/v1 -->` 存在）→ 以「BEGIN 行起、跳过段内首个 H2 标题行（`## 多智能体循环协议`）、至下一个 H2 前」状态机识别边界，迁移式替换为带 END 标记新段；全无 → 尾部追加。段外内容零触碰。
2. **静态资产刷新**：整目录覆盖 `agent-collab/templates/`（onboarding/result/四件套/GOAL 模板副本——纯模板源，fix-e2e-findings 起进版本库）+ 复制协议运行脚本到 `agent-collab/scripts/`（lint.py / team.sh / watch.sh / ask.sh / worktree.sh / permissions.sh / sync.sh 共 7 个；install.sh 除外——装机器只服务本仓库）。**铁律：绝不触碰运行态**——`agent-collab/` 根的 TASKS.md / ARCHIVE.md / OWNERS.md / NOTIFY.md / GOAL.md / questions/ / answers/ / watch 运行文件一概不动。
3. **上岗词语义**：templates/ 刷新后，下次 `team.sh start` 拉起自动用新上岗词；运行中团队以旧词继续工作（不可回溯），sync 输出明示此点。
4. **文档同步**（SKILL.md 四处）：init 第 3 步「五脚本」文案修正为准确清单（7 协议脚本，install 除外）；使用步骤安装段后补 sync 用法一行；脚本速查表加 sync.sh 行；已知局限「需手动同步」改述为「sync.sh 一键同步（含无标记旧段迁移）」。

参数与 permissions.sh 同模式：`--project <dir>`（缺省 $PWD 向上找 agent-collab/）、`--dry-run` 预览不落盘。输出含逐文件动作清单与「运行中团队仍持旧上岗词」提示。
