# 实现任务

## [delta] 规格变更

- [x] 产出 delta 文件到 `deltas/test/core-S02-test-cases.md` — 新增 S02「team.sh 拉起能力」测试用例规格（文件名按 `<module>-SXX-test-cases.md` 规范）：按角色模型透传与校验、手动清单模型拼接、附着当前窗口（分屏 / 标签页）、锚点解析与拒绝回落、attached 模式 stop 安全边界、owned 模式 stop 回归、项目级命名与净化、GOAL 复用、撞名检测与过期状态拒绝启动、失败回滚、端到端场景（含 1 条 `[manual]` 真 herdr 冒烟）；写明回归脚本 `scripts/test_team_launch.py` 的执行命令与 OpenLogos reporter 约定

### 说明（非 delta 任务，不设 checkbox）

merge 时同步校正 `logos/logos-project.yaml` 的 `scenario_counter.next_id`：存量计数器停在 1（S01 建档时未推进，属历史偏差），本次 S02 占号后直接置 3。其余代码工作（team.sh、回归脚本、SKILL.md、verify 预跑接线、MALP 实现引擎铺设）不在 plan 段规划。

## [code] 代码实现

- [ ] 单切片：实现 team.sh 三项拉起能力——按角色模型透传与校验（--model / --arch-model / --exec-model，herdr 经 `-- --model` 单 argv 透传，手动清单与 --cmd-template 的 {model} 占位）、附着当前窗口（--workspace new|current、--pane，锚点解析不回落焦点 pane，运行态状态文件 agent-collab/.team-state.json 逐资源即时落盘，attached 模式下 stop 与失败回滚只关本次创建的 pane / tab）、安全重启（--goal 可省略复用、项目级命名 malp-<项目名>-arch / -exec-<N> 与 --name-prefix、启动前按序撞名检查四条规则、过期状态拒绝启动）——并新增回归脚本 scripts/test_team_launch.py（纯标准库；系统临时目录内 fake 项目 + fake herdr 桩，桩记录 argv 并支持存活名单与故障注入；OpenLogos reporter 按用例 ID 合并写入 test-results.jsonl），把 logos/logos.config.json 的 verify.pre_run_command 串联为先 lint_skills 后回归（沙箱不兼容则按提案回退规则处理），同步更新 SKILL.md 与 logos-project.yaml 资源索引，同步 UT/ST + reporter（覆盖 UT-S02-01、UT-S02-02、UT-S02-03、UT-S02-04、UT-S02-05、UT-S02-06、UT-S02-07、UT-S02-08、UT-S02-09、UT-S02-10、UT-S02-11、UT-S02-12、UT-S02-13、UT-S02-14、UT-S02-15、UT-S02-16、UT-S02-17、UT-S02-18、UT-S02-19、UT-S02-20、UT-S02-21、UT-S02-22、UT-S02-23、UT-S02-24、UT-S02-25、UT-S02-26、ST-S02-01、ST-S02-02、ST-S02-03；ST-S02-04 为 [manual] 真 herdr 冒烟，不计入 verify）。删后续自检：六维评分 9 分（影响范围 2、行为复杂度 2、契约变化 1、测试规模 2、风险等级 1、不确定性 1）达大任务，但三项能力共用同一个 team.sh（单文件的参数解析、拉起与 stop 路径）与同一套桩和 reporter 骨架，状态文件与命名净化是模型、附着、重启三条能力线的公共横切面，S02 端到端场景用例横跨全部能力；按能力垂直切出的任何一片，都要额外引入「runner 按切片过滤上报」的契约才能独立通过切片检查点，故显式单片——实现期的并行由 MALP 条目图按「文件不重叠」承担，不靠切片粒度。