# 实现任务

## [code] 代码实现
- [x] 创建 `skills/multiagent-loop-protocol/SKILL.md` — 三模式（init 铺设含信道探测与版本校验 / supervisor 监督上岗 / executor 执行上岗）skill 主体：角色模型、三级唤醒信道降级链、R1-R9 协议规则、平级共存规则、实战纪律、脚本速查
- [x] 创建 `skills/multiagent-loop-protocol/templates/TASKS.md` — 协作任务清单模板：进行中单区、编号条目（任务书+验收断言+预算档 S/M/L）、CLAIM/ACK 定式、审查结论与三种署名格式
- [x] 创建 `skills/multiagent-loop-protocol/templates/ARCHIVE.md` — 归档历史模板（append-only，条目全文格式：任务书+CLAIM+ACK+审查结论）
- [x] 创建 `skills/multiagent-loop-protocol/templates/onboarding.md` — 监督/执行上岗词（含上岗心跳行、watch start/stop、落回执经 lint.py、落回执后自跑 lint）+ 各 CLI 指令文件注入段模板 + operator 直派轻量路径示例
- [x] 创建 `skills/multiagent-loop-protocol/templates/result.md` — 执行 agent 交付物模板（六字段 frontmatter 及枚举：outcome ∈ done|wontdo|blocked、verified 三级等）
- [x] 创建 `skills/multiagent-loop-protocol/scripts/lint.py` — 校验：ACK 语法按类型分派（done 必归档 / blocked 留区含原因+解除条件 / wontdo 留区含证据）、编号唯一递增、CLAIM 一条目一生效、预算档枚举、三种署名、六字段 schema；`ack`/`claim` 子命令 OS 级 append 代落回执；启动自检唯一主清单（向上查找，发现第二份即报错）
- [x] 创建 `skills/multiagent-loop-protocol/scripts/ask.sh` — 执行 agent 问询信箱：questions/answers 轮询、90s 超时降级、按 questions/ 文件计数限 3 次（超次退出非零提示转 ACK(blocked)）、tried 必填
- [x] 创建 `skills/multiagent-loop-protocol/scripts/watch.sh` — 监督 agent 后台监控：start/stop 子命令（nohup + watch.pid + watch.log）、事件驱动基线行数+子串匹配监控任务清单新增回执行
- [x] 创建 `skills/multiagent-loop-protocol/scripts/worktree.sh` — 隔离工作区：create/enter/remove peer/<条目号>-<slug> worktree、主树 agent-collab 绝对路径软链锚点、主树主权检查
- [x] 更新 `logos/logos-project.yaml` — `resource_index` 增补 multiagent-loop-protocol 条目
- [x] 运行 `python3 scripts/lint_skills.py` 自检 — 覆盖 UT-S01-01 ~ UT-S01-04 并写入 test-results.jsonl；另对四个脚本做本地冒烟（lint.py 对模板跑一遍应通过；ack/claim 子命令落回执后再跑校验应通过）
