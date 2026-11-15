# 实现任务

## [code] 代码实现

- [x] sync.sh 新脚本 — 三条同步轴：①注入段同步（python3 状态机：标记块整段替换 / 无标记旧段迁移[BEGIN 行起、跳过段内首个 H2、至下一 H2 前] / 无段追加；目标文件集 = AGENTS.md + 存在的 CLAUDE.md/GEMINI.md 等 CLI 等价文件，与 init 第 5 步同集）②agent-collab/templates/ 整目录刷新 + 协议脚本（lint.py/team.sh/watch.sh/ask.sh/worktree.sh/permissions.sh/sync.sh 共 7 个，install.sh 除外）复制到 agent-collab/scripts/ ③运行态零触碰（agent-collab/ 根 TASKS/ARCHIVE/OWNERS/NOTIFY/GOAL/questions/answers/watch 文件绝不写）；--project（缺省向上找 agent-collab/）与 --dry-run；输出逐文件动作 + 「运行中团队仍持旧上岗词」提示
- [x] SKILL.md — init 第 3 步脚本清单准确化（7 协议脚本，install 除外）；使用步骤安装段后补 sync 用法；脚本速查表加 sync.sh 行；已知局限「注入段与上岗词是 init 时的快照拷贝……需手动同步」改述为 sync.sh 一键同步

## [test] 回归验证

- [x] 回归验证（OpenLogos reporter 写入 test-results.jsonl）— UT-SYNC-01：标记块替换（fake 项目 AGENTS.md 含 BEGIN/END 标记旧块，sync 后块内 = 最新注入段、块外前后文逐字不动、标记保留）；UT-SYNC-02：无标记旧段迁移（AGENTS.md 含仅 BEGIN 行的旧段 + 段后其他 H2 章节，sync 后替换为带 END 新段、后续章节逐字保留）；UT-SYNC-03：静态资产刷新 + 运行态零触碰（目标 templates/ 与 scripts/ 为旧版文件 sync 后与源一致；agent-collab/ 根四件套 + questions/answers 内容 byte 级不变）；UT-SYNC-04：CLAUDE.md 等价文件同法 + 无注入段文件追加 + --dry-run 零落盘 + lint_skills.py 通过。先跑 lint_skills.py 防 jsonl 覆盖。

## 实现顺序约定

sync.sh → 回归 → SKILL.md → 全量回归重跑。
