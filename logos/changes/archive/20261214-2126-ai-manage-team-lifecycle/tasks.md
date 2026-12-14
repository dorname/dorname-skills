# 实现任务

## [delta] 规格变更
- [x] 产出 delta 文件到 `deltas/skills/multiagent-loop-protocol/SKILL.md` — 更新「使用步骤」与「脚本速查」中 AI 代理 team 管理的说明与安全边界
- [x] 产出 delta 文件到 `deltas/test/core-S02-test-cases.md` — 新增 UT-S02-27/28/29 与 ST-S02-05 的测试规格

## [code] 代码实现

- [x] 单切片：实现 AI 可通过 /multiagent-loop-protocol 代理执行 team 生命周期管理。team.sh 新增 status 子命令输出机器可解析 JSON；malp 统一入口新增 team status/stop/restart/start 转发；malpctl.js 新增 team 子命令以覆盖 npm 渠道；同步扩展 test_team_launch.py 用例与 OpenLogos reporter（覆盖 UT-S02-27、UT-S02-28、UT-S02-29、ST-S02-05）。