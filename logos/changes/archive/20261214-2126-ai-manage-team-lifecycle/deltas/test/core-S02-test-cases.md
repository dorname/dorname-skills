## ADDED — 一、单元测试用例 > 1.6 AI 代理 team 管理（来源：详细设计第 8 节）

| ID | 描述 | 来源 | 前置条件 | 输入 | 预期输出 |
|----|------|------|---------|------|---------|
| UT-S02-27 | AI 可查询团队状态 | 详细设计第 8 节 | 已用 `T start --goal G --channel herdr --exec 1` 拉起团队 | `malp team status` | exit 0；输出为机器可解析的 JSON/YAML，含 `mode`、`anchor_pane`、`workspace_id`、`agents` 列表（角色、cli、model、pane）；各字段与状态文件一致 |
| UT-S02-28 | AI 可停止当前团队 | 详细设计第 8 节 | 同上 | `malp team stop` | exit 0；调用 `team.sh stop` 并关闭本次创建的资源；状态文件已删除；输出含已关闭的 agent 名列表 |
| UT-S02-29 | AI 可重启当前团队 | 详细设计第 8 节 | 已拉起团队并 stop；状态文件已删除但 `.team-state.json.last` 保留上次参数 | `malp team restart` | exit 0；复用上一次 `start` 参数（含模型、布局、workspace 模式）重新拉起；GOAL.md 若已存在则复用不写；状态文件重建且字段与上次一致 |

## ADDED — 二、场景测试用例 > 2.4 AI 代理端到端

| ID | 描述 | 覆盖 Steps | 前置条件 | 操作序列 | 预期结果 |
|----|------|-----------|---------|---------|---------|
| ST-S02-05 | AI 代理拉起后停止并释放格子 | 详细设计第 8 节 | 附着环境；桩 `server` 为 `running` | ① `malp team start --goal G --channel herdr --workspace current --layout split --exec 1`；② `malp team status`；③ `malp team stop`；④ 再次 `malp team status` | ① exit 0，与直接调用 `team.sh start` 行为一致；② 状态 JSON 含 2 个 agent（架构师 + 执行 1）；③ exit 0，桩日志中 `pane close` 恰 2 次，状态文件删除；④ exit 0 但输出 `agents` 为空、提示无运行中团队 |

## MODIFIED — 三、覆盖度校验

- [x] 模型参数（透传、继承、特殊字符、校验、手动清单、模板占位）：UT-S02-01、UT-S02-02、UT-S02-03、UT-S02-04、UT-S02-05、UT-S02-06
- [x] 附着当前窗口（分屏、标签页、锚点解析、工作区解析、降级提示）：UT-S02-07、UT-S02-08、UT-S02-09、UT-S02-10、UT-S02-26
- [x] 命名与撞名（派生净化、前缀覆盖、他人占用、本仓库在运行、过期状态、检查失败）：UT-S02-11、UT-S02-12、UT-S02-13、UT-S02-14、UT-S02-15、UT-S02-16
- [x] stop 与失败回滚（attached、标签页、owned、容错、回退、两种模式回滚）：UT-S02-17、UT-S02-18、UT-S02-19、UT-S02-20、UT-S02-21、UT-S02-22、UT-S02-23
- [x] GOAL 复用与参数互斥：UT-S02-24、UT-S02-25
- [x] AI 代理 team 管理（status / stop / restart）：UT-S02-27、UT-S02-28、UT-S02-29、ST-S02-05
- [x] 端到端主路径与异常路径：ST-S02-01、ST-S02-02、ST-S02-03
- [x] 仅能在真实环境验证的：ST-S02-04
- [x] 既有行为回归（不传新参数时的 herdr 调用形态、owned 启停）：UT-S02-02、UT-S02-05、UT-S02-19、UT-S02-21、UT-S02-23

## MODIFIED — 四、验收条件追溯

| AC ID | 验收条件 | 覆盖用例 |
|-------|---------|---------|
| S02-AC-01 | 模型可按角色指定并安全透传 | UT-S02-01、UT-S02-02、UT-S02-03、ST-S02-01、ST-S02-02、ST-S02-04 |
| S02-AC-02 | 模型取值与参数互斥在校验阶段拦截且无副作用 | UT-S02-04、UT-S02-25 |
| S02-AC-03 | 手动清单与自定义模板正确携带模型 | UT-S02-05、UT-S02-06 |
| S02-AC-04 | 可附着调用方所在窗口，锚点不被占用或关闭 | UT-S02-07、UT-S02-08、UT-S02-09、UT-S02-10、UT-S02-17、UT-S02-22、ST-S02-01、ST-S02-05 |
| S02-AC-05 | agent 命名项目级派生且符合 herdr 命名规则 | UT-S02-11、UT-S02-12 |
| S02-AC-06 | 撞名与在运行团队在创建任何资源之前被拦截 | UT-S02-13、UT-S02-14、UT-S02-15、UT-S02-16、ST-S02-03 |
| S02-AC-07 | stop 与失败回滚只关闭本次创建的资源 | UT-S02-17、UT-S02-18、UT-S02-19、UT-S02-20、UT-S02-21、UT-S02-22、UT-S02-23、UT-S02-28、ST-S02-05 |
| S02-AC-08 | GOAL 可复用且不被改写 | UT-S02-24、UT-S02-29、ST-S02-01、ST-S02-02、ST-S02-05 |
| S02-AC-09 | 缺省行为向后兼容 | UT-S02-02、UT-S02-05、UT-S02-19、UT-S02-21、UT-S02-23 |
| S02-AC-10 | AI 可通过 /multiagent-loop-protocol 代理执行 team 管理 | UT-S02-27、UT-S02-28、UT-S02-29、ST-S02-05 |
