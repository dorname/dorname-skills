# 实现任务

## [code] 代码实现

- [x] 单切片（六维评分 6；无后续片可删，全量 verify 可独立执行且端到端可观察）：修复协议 Shell 脚本的 Bash 3.2 非 ASCII 相邻变量展开并同步 agent-collab 副本；修复 Windows 含空格 Git 路径下的 /bin/sh 测试包装桩；让 malpctl doctor 支持 .cmd 探活并从 ProgramFiles 环境推导 Git 安装目录；隔离 UT-S04-40 的系统 Git 兜底；同步对应 UT/ST 与既有 OpenLogos reporter（覆盖 UT-S02-01、ST-S02-01、UT-S04-02、UT-S04-09、UT-S04-11、UT-S04-39、UT-S04-40、UT-S04-44）