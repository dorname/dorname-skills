# 实现任务

## [code] 代码实现

- [x] scripts/permissions.sh 新增 — --tool claude|codex|both（缺省 both）/ --project <dir>（缺省向上找 agent-collab/）/ --remove / --dry-run；claude 侧 .claude/settings.json 的 permissions.allow 合并 8 条协议脚本 glob 条目（python3 json 读改写，保留既有键与条目，幂等去重）；codex 侧 .codex/config.toml 追加 MALP 标记块（approval_policy + [sandbox_workspace_write]，块整块替换幂等，块外字节不动）；常量条目集硬编码——绝不生成 git push / openlogos * / 部署类条目（注释明示）；--remove 只删与常量集完全相同的条目/标记块；--dry-run 只打印不落盘；退出码 0/1/2
  - 实现记录：codex 侧裸键（approval_policy）插入「首个 [table] 行之前」——TOML 顶层键追加在已有 table 后会落入错误 table；用户已有同名键/table 时跳过并提示自行合并；--remove 按 MARK 注释精确剥离（仅删本脚本生成的整行，用户误标行保留）
- [x] SKILL.md — 模式 init 追加第 8 步（可选权限配置，询问 operator 后执行 permissions.sh）；脚本速查表加行；已知局限补两侧语义差异与人类确认点说明

## [test] 回归验证

- [x] 回归验证（OpenLogos reporter 写入 test-results.jsonl）— UT-PERM-01：claude 侧写入 8 条 + 既有键/条目保留 + 幂等重跑无 diff；UT-PERM-02：--remove 只删常量集条目（相似但不同的伪造条目保留）+ --dry-run 不落盘；UT-PERM-03：codex 侧标记块写入/重跑不重复/块外内容不变/--remove 清除；UT-PERM-04：lint_skills.py 通过 + 非法 --tool exit 2。先跑 lint_skills.py 防 jsonl 覆盖。
  - 实测记录（2026-11-13）：4/4 PASS（含 SKILL.md 更新后全量重跑）+ 本仓库 dry-run 冒烟（8 条计划 + codex 提示，未落盘）。断言补充：UT-PERM-01 含「白名单无 git push/openlogos」负面断言；UT-PERM-03 补空文件场景（裸键仍写入）与「裸键行号 < 首个 table 行号」TOML 语义断言。首轮 3 次 fail 均为回归脚本自身笔误（预置目录缺失 / heredoc 结束符 / $ERR 未定义），产品脚本零回滚。
  - 真实项目实测（UT-PERM-05，2026-11-13）：临时协议项目 + 预置真实感配置（claude：model/allow 既有/deny/includeCoAuthoredBy；codex：model/model_provider 裸键 + [model_providers.openai] + [projects] table）→ both 写入 → **消费方视角语义校验**（json.load / tomli.load——Python 3.10 无 tomllib，用同 API 的 tomli）：approval_policy 解析为顶层 "on-request"、sandbox_workspace_write.network_access=False、用户全部键值无损（claude 侧 allow=10 条精确计数）；--remove 后两文件语义等价还原、managed 零残留；用户主权路径（预置 approval_policy="never"）正确跳过且值不被覆盖。PASS，reporter 已入 jsonl。

## 实现顺序约定

permissions.sh → 回归 → SKILL.md → 全量回归重跑。
