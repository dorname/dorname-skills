---
slug: 0-example-task
outcome: done
updated_unix: 1790000000
turn: 1
verified: verified
protocol: malp/v1
---

<!-- MALP 执行 agent 交付物模板：随代码一起 commit（每个条目一份，放在分支工作区根目录或条目约定的位置）。
     六字段枚举（lint.py 校验，未知字段忽略）：
     slug         — 与条目号对应，格式 <条目号>-<短横线标识>，如 7-fix-login-timeout
     outcome      — done | wontdo | blocked（与 ACK 回执对齐）
     updated_unix — 执行 agent 每次更新本文件时自盖的 Unix 秒级时间戳，收工时为终值
     turn         — 从接单（CLAIM）到落 ACK 的自身轮次计数；仅作预算对照，不作考核
     verified     — verified | partially-verified | unverified（R2 诚实验证声明）
     protocol     — malp/v1 -->

# 结果：<slug>

## 结果摘要

做了什么、关键决策、影响面（1-5 句）。

## 变更文件清单

- `path/to/file.rs` — 改了什么（供复验按图索骥）

## 验证记录

跑了什么命令、输出结论——必须与 frontmatter 的 verified 声明一致。
声称 verified 但复验不符，视为协议违例（R2），会被打回并留痕。
