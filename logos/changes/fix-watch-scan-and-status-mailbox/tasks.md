# 实现任务

## [code] 代码实现

- [x] watch.sh 判定配方重写 — 后台循环改「全量回执行快照 diff」（grep -F 提取 + grep -Fxvf 求新增），免疫条目块内插入与归档缩短；快照文件 `agent-collab/.watch-snapshot`，stop 清理（bug-1）
- [x] lint.py ANSWER_SIGNATURE_RE 修锚定 — `re.compile(..., re.M)` 与 grep 逐行语义对齐（bug-2）
- [x] lint.py answer 补 `--force` — 仅覆盖无签名占坑文件，已有合法签名一律拒绝（gap-3，连带 gap-4）
- [x] ask.sh 提示补指引 — 无签名占坑时提示监督可 `lint.py answer --force` 覆盖（gap-4）
- [x] SKILL.md 与模板 — 监督步骤 6 明示审查结论落「对应条目块内」；脚本速查 answer 补 `[--force]`；已知局限更新；TASKS.md 注释同步（gap-5）

## [test] 回归验证

- [x] 回归验证（OpenLogos reporter 写入 test-results.jsonl）— UT-ARCH-08 lint.py claim 中部插入后 watch 快照 diff 捕获（bug-1 用例）；UT-ARCH-09 status 信箱统计多行签名答复判已签名 + answer --force 覆盖无效占坑且拒绝覆盖合法答复（bug-2/gap-3 用例）；UT-ARCH-10 原 UT-ARCH-06 全场景（含尾部追加唤醒）不回归；先跑 lint_skills.py 防 jsonl 覆盖

## 实现顺序约定

lint.py 两处（同一文件顺次）→ ask.sh → watch.sh → 文档/模板 → 回归。
