# 实现任务

## [code] 代码实现

- [x] 修复 `skills/multiagent-loop-protocol/scripts/lint.py` 署名正则 — `DISPATCH_RE / CLAIM_RE / ACK_RE / VERDICT_RE` 署名段 `[\w -]+` 放宽为 `[\w .-]+`，使含点号模型名（gemini-2.5-pro、gpt-5.1 等）署名合法（issue #1 发现 1）
- [x] 修复 `skills/multiagent-loop-protocol/scripts/lint.py` archive 提交范围 — `cmd_archive` 的 `git commit` 增加 ARCHIVE.md pathspec，归档 commit 不再卷入暂存区他人 staged 内容（issue #1 发现 2）
- [x] 修复 `skills/multiagent-loop-protocol/scripts/lint.py` 认领占位判定 — `cmd_claim` 仅将语法合法的 CLAIM 视为有效占位，非法 CLAIM 拒绝认领并提示监督清理，消除死锁陷阱；顺带消除函数内 3 次重复读盘解析（issue #1 发现 3、8）
- [x] 修复 `skills/multiagent-loop-protocol/scripts/lint.py` 错误输出 — `run_validators` 违规输出明确文件归属与分隔，消除「TASKS.md 路径与 result.md 消息」粘连（issue #1 发现 4）
- [x] 新增 `skills/multiagent-loop-protocol/templates/OWNERS.md` 与 `templates/NOTIFY.md` 模板 — 主审域登记行、心跳/告警行格式标准化，init 产出不再依赖执行 agent 即兴创作（issue #1 发现 5）
- [x] 更新 `skills/multiagent-loop-protocol/SKILL.md` — init 步骤 2 改为复制 OWNERS/NOTIFY 模板；「署名三种」补允许字符说明；`<unix>` 改 `<unix 秒级整数>`；「已知局限」悬空引用改为归档绝对路径并内联自查要点（issue #1 发现 1、5、6、7）
- [x] 更新 `skills/multiagent-loop-protocol/templates/onboarding.md` — 上岗心跳行 `<unix 时间戳>` 措辞与 SKILL.md 对齐（issue #1 发现 6）
- [x] 更新 `logos/logos-project.yaml` — `resource_index` 补登新增的 OWNERS.md / NOTIFY.md 模板条目
- [x] sandbox 回归验证（OpenLogos reporter 写入 `logos/resources/verify/test-results.jsonl`）— 按 issue #1 复现场景重跑：含点号署名派单通过 lint（UT-FIX-01）；stage 无关文件后 archive，malp-archive commit 仅含 ARCHIVE.md（UT-FIX-02）；非法 CLAIM 后 claim 报监督清理提示而非「已有 CLAIM」死锁（UT-FIX-03）；lint 错误输出含文件归属无粘连（UT-FIX-04）；OWNERS/NOTIFY 模板存在且 init 惯例可复制（UT-FIX-05）；claim → ack → 审查结论 → archive 与 worktree/watch 链路回归通过（UT-FIX-06）；运行 `python3 scripts/lint_skills.py` 通过（UT-FIX-07）
