# 实现任务

## [code] 代码实现

- [x] lint.py 并发安全改造 — `TASKS.md.lock` flock 临界区覆盖 claim/ack/archive 全写路径（无 fcntl 平台退化警告）、临时文件改 `TASKS.md.tmp.<pid>`、写路径 OSError 优雅化（issue #2）
- [x] lint.py 新增 status 命令 — 进行中条目表（CLAIM 持有时长/stale 标记/ACK 状态）、问询信箱统计、归档汇总；stale 综合 CLAIM 时间戳与 NOTIFY.md 心跳（issue #3、#4）
- [x] lint.py 新增 reclaim 命令 — 监督/operator 署名的「作废CLAIM 留痕 + 新 CLAIM」代落；已有 ACK 拒绝；validate_tasks 补「作废CLAIM」行语法（issue #3）
- [x] lint.py 新增 answer 命令 — 受控代落 answers 文件并带签名；监督角色校验 OWNERS.md 主审登记（issue #5）
- [x] lint.py 优先级/依赖字段校验 — `- 优先级: P0-P3` 可选（缺省 P2）、`- 依赖: #N` 指向更小编号；claim 机械校验依赖编号已归档（issue #6）
- [x] ask.sh 答复签名校验 — answers 文件须含 `答复(监督/operator(x)): ... —— 署名` 才消费，否则继续等待（issue #5）
- [x] watch.sh 反向唤醒 — start 支持 `--notify-cmd` 模板（`{line}` 占位），缺省探测 tmux `malp-sup-*` send-keys，不可用维持纯日志（issue #4）
- [x] 模板与文档 — TASKS.md 条目格式补可选字段与答复签名说明；onboarding.md 补执行期心跳纪律；SKILL.md R8 取任务规则升级、R9 补 questions/answers 条款、脚本速查补 status/answer/reclaim、已知局限更新（issue #3~#6）
- [x] 回归验证（OpenLogos reporter 写入 test-results.jsonl）— UT-ARCH-01 四进程并发 claim 全落盘无异常；UT-ARCH-02 status 输出与 stale 判定；UT-ARCH-03 reclaim 作废留痕与非法署名拒绝；UT-ARCH-04 answer 签名代落与 ask 消费/无签名忽略；UT-ARCH-05 优先级/依赖字段校验与 claim 依赖拦截；UT-ARCH-06 原 UT-FIX-01~07 全部不回归；UT-ARCH-07 lint_skills.py 通过

## 实现顺序约定

lint.py 并发锁（其余命令依赖临界区）→ status/answer/reclaim/字段校验（同一文件顺次）→ ask.sh → watch.sh → 模板/文档 → 回归。
