
# S02: team.sh 拉起能力 — 测试用例

> 执行命令：`python3 scripts/test_team_launch.py`（与 `python3 scripts/lint_skills.py` 串联为 `openlogos verify` 的预跑命令，先 lint 后回归）
>
> 结果输出：`logos/resources/verify/test-results.jsonl`（按用例 ID 合并写入，保留其他脚本的结果；`scenario` 字段为 `S02`）
>
> 被测对象：`skills/multiagent-loop-protocol/scripts/team.sh`；规格来源：变更提案 `add-team-model-attach-restart` 的「变更概述」与「详细设计」，合并后以本文档为验收口径

## 零、测试夹具与约定

**夹具**（由 `scripts/test_team_launch.py` 在系统临时目录内搭建，每个用例独立一份，仓库内只写结果文件）：

- 假项目：目录名缺省 `proj`；内含 `agent-collab/templates/onboarding.md`（取仓库模板原文件）与 `agent-collab/scripts/team.sh`（被测脚本副本）。
- fake herdr 桩：位于假项目之外的 `<临时目录>/bin/herdr`（可执行的 Python 脚本），PATH 前置该目录；经环境变量 `FAKEHERDR_LOG`（调用日志路径）与 `FAKEHERDR_CFG`（配置文件路径）定位输入输出。
- 环境卫生：传给被测脚本的子进程环境一律剔除全部 `HERDR_*`；「附着环境」指用例显式注入 `HERDR_ENV=1`、`HERDR_WORKSPACE_ID=wR`、`HERDR_PANE_ID=wR:p1`。

**桩配置**（JSON）：

| 字段 | 含义 | 缺省 |
|----|------|------|
| `server` | `status server` 的返回：`running` 或 `stopped` | `running` |
| `live_agents` | `agent list` 返回的存活 agent：`[{"name": …, "pane": …}]` 或名字字符串数组 | `[]` |
| `next_workspace_no` / `next_pane_no` / `next_tab_no` | 新建工作区、pane、标签页的起始编号，每创建一个加 1 | 1 / 1 / 1 |
| `fail` | 故障注入：`{"<子命令>": <第几次调用>}`，命中的调用向标准错误输出 JSON 错误并 exit 1 | `{}` |
| `pane_workspace` | `pane get` 的返回映射：`{"<pane id>": "<workspace id>"}`；未命中的 pane 视为不存在（exit 1） | `{}` |
| `workspaces` | `workspace list` 中预置的工作区：`[{"workspace_id": …, "label": …}]` | `[]` |

**桩行为**：

- 调用日志：每次调用追加一行 `{"argv": ["herdr", …]}`，子命令与全部参数逐字保序。
- `status server` → 标准输出 `status: running`（exit 0）或 `status: stopped`（exit 1）。
- `workspace create` → `{"result":{"workspace":{"workspace_id":"w<N>"},"root_pane":{"pane_id":"w<N>:p<M>"}}}`；`workspace list` → 返回预置与本次创建的工作区（含 `label`）；`workspace close <id>` → exit 0，id 未知则 exit 1。
- `pane split <pane> …` → `{"result":{"pane":{"pane_id":"<与目标同前缀的新 pane>"}}}`；`pane get <id>` → `{"result":{"pane":{"pane_id":"<id>","workspace_id":"<映射值>"}}}`；`pane close <id>` → exit 0，id 未知则 exit 1。
- `tab create --workspace <id> …` → `{"result":{"tab":{"tab_id":"<id>:t<N>"},"root_pane":{"pane_id":"<id>:p<M>"}}}`；`tab close <id>` → exit 0。
- `agent list` → `{"result":{"agents":[{"name": …, "pane_id": …, "workspace_id": …}]}}`，含 `live_agents` 与本次 `agent start` 过的名字；`agent start` → 登记名字，exit 0；`agent get <name>` → `interactive_ready` 为 `true`、`agent_status` 为 `idle`；`agent read`、`agent prompt`、`agent send-keys` → exit 0。
- 未列举的子命令或参数不全 → 标准错误输出 JSON 错误、exit 1，照常记入日志，不得抛出异常栈。

**约定**：

- `T` 指在假项目根目录执行 `bash agent-collab/scripts/team.sh`。
- 「创建类调用」指桩日志中的 `workspace create`、`pane split`、`tab create`、`agent start` 四类。
- 「状态文件」指假项目的 `agent-collab/.team-state.json`。
- 命名净化以提案「详细设计」第 6 节为准，补充一条：项目段截断到 18 字符后若以 `-` 结尾则去掉结尾的 `-`。
- 断言桩日志时按 argv 的子命令序列逐项比对；错误类用例额外断言输出关键词。实现必须保证以下关键词逐字出现在标准错误（错误）或标准输出（提示）中：`--pane`、`--workspace new`、`--name-prefix`、`team.sh stop`、`复用已有 GOAL.md`、`附着参数在手动清单下不生效`、`手动启动命令清单`、`模型参数未生效`。

## 一、单元测试用例

### 1.1 模型参数（来源：详细设计第 1 节参数与校验、第 2 节模型透传）

| ID | 描述 | 来源 | 前置条件 | 输入 | 预期输出 |
|----|------|------|---------|------|---------|
| UT-S02-01 | 按角色模型透传到 herdr | 详细设计第 2 节 | 假项目 `proj`；桩 `server` 为 `running` | `T start --goal G --channel herdr --arch-model A --exec-model B,C --exec 3` | exit 0；桩日志恰 4 条 `agent start`：架构师（`malp-proj-arch`）argv 末尾三项为 `--`、`--model`、`A`；执行 1～3（`malp-proj-exec-1` 至 `malp-proj-exec-3`）末尾三项依次为 `--`、`--model`、`B`，`--`、`--model`、`C`，`--`、`--model`、`B`；每条均含 `--kind claude`；`--pane` 取各自的承载 pane id |
| UT-S02-02 | 全体缺省与按角色继承 | 详细设计第 1 节 | 同上 | ① `T start --goal G --channel herdr --model X --exec 2`；② 另起夹具 `T start --goal G --channel herdr --model X --arch-model Y --exec 1`；③ 另起夹具 `T start --goal G --channel herdr --exec 1`（不传任何模型参数） | ① 架构师与 2 个执行的 `agent start` 末尾三项均为 `--`、`--model`、`X`；② 架构师末尾为 `--`、`--model`、`Y`，执行为 `--`、`--model`、`X`；③ 任何 `agent start` 的 argv 都不含 `--` 段（现状回归） |
| UT-S02-03 | 含特殊字符的模型名单参数透传 | 详细设计第 2 节 | 同上 | `T start --goal G --channel herdr --arch-model "ccs-x--m[1M]" --exec-model "it's" --exec 1` | exit 0；两条 `agent start` 的 argv 中 `--model` 之后恰为一项，逐字等于 `ccs-x--m[1M]` 与 `it's`（未被拆分、未被二次转义） |
| UT-S02-04 | 模型取值校验先于副作用 | 详细设计第 1 节 | 预置 `agent-collab/GOAL.md`（内容 `GOAL-OLD`）；桩 `server` 为 `running` | 逐个执行（其余参数均为 `start --goal G --channel herdr --exec 1`）：`--model ""`、`--model "a b"`、`--model "-x"`、`--exec-model "A,,B"`、`--exec-model "A,-B"` | 五次均 exit 2；GOAL.md 内容仍为 `GOAL-OLD`；状态文件不存在；桩日志无创建类调用 |
| UT-S02-05 | 手动清单拼接模型参数 | 详细设计第 2 节 | 显式 `--channel manual` | ① `T start --goal G --channel manual --arch-model "glm-5.4[1M]" --exec-model "it's" --exec 1`；② `T start --goal G --channel manual --exec 1` | ① 输出的架构师命令含 `claude --model 'glm-5.4[1M]' `，执行命令含 `--model 'it'\''s'`；② 输出不含 `--model`（现状回归）；两次均无桩调用 |
| UT-S02-06 | `--cmd-template` 的模型占位 | 详细设计第 2 节 | 显式 `--channel manual` | ① 模板 `claude {model} "{prompt}"` 加 `--arch-model A`；② 同模板、不传模型；③ 模板 `claude "{prompt}"` 加 `--arch-model A` | ① 输出含 `claude --model 'A' "`；② `{model}` 展开为空串，输出含 `claude "`；③ 标准输出或标准错误含「模型参数未生效」 |

### 1.2 附着当前窗口（来源：详细设计第 1 节参数与校验、第 3 节附着当前窗口）

| ID | 描述 | 来源 | 前置条件 | 输入 | 预期输出 |
|----|------|------|---------|------|---------|
| UT-S02-07 | 附着加分屏的调用序列与锚点保护 | 详细设计第 3 节 | 附着环境；桩 `next_pane_no` 为 2 | `T start --goal G --channel herdr --workspace current --layout split --exec 2` | exit 0；无 `workspace create`；`pane split` 恰 3 次（架构师 1 格加执行 2 格）：第 1 次目标 `wR:p1`，第 2 次目标为第 1 次返回的 `wR:p2`，第 3 次目标为第 2 次返回的 `wR:p3`；三次均含 `--direction down` 与 `--no-focus`；架构师 `--pane wR:p2`，执行依次 `wR:p3`、`wR:p4`；`wR:p1` 从未出现在任何 `--pane` |
| UT-S02-08 | 附着加标签页布局 | 详细设计第 3 节 | 附着环境；桩 `next_pane_no` 为 2、`next_tab_no` 为 2 | `T start --goal G --channel herdr --workspace current --layout tab --exec 1` | exit 0；无 `workspace create`、无 `pane split`；`tab create` 恰 2 次且均含 `--workspace wR` 与 `--no-focus`；架构师与执行的 `--pane` 分别为两次返回的 root pane `wR:p2`、`wR:p3`；状态文件 `tabs` 依次为 `wR:t2`、`wR:t3` |
| UT-S02-09 | 锚点解析顺序与拒绝回落 | 详细设计第 1 节、第 3 节 | 桩 `server` 为 `running` | ① 无 `HERDR_*`、无 `--pane`：`T start --goal G --channel herdr --workspace current --layout split --exec 1`；② 另起夹具：仅 `HERDR_PANE_ID=wR:p1`（无 `HERDR_ENV`），同命令；③ 另起夹具：无 `HERDR_*`，加 `--pane wX:p9` | ① 与 ② 均 exit 2，标准错误含 `--pane` 或 `--workspace new`，桩日志无创建类调用；③ exit 0，第 1 次 `pane split` 的目标为 `wX:p9` |
| UT-S02-10 | 附着加标签页的工作区解析 | 详细设计第 1 节、第 3 节 | 仅注入 `HERDR_ENV=1`、`HERDR_PANE_ID=wQ:p3`（无 `HERDR_WORKSPACE_ID`）；桩 `pane_workspace` 为 `{"wQ:p3": "wQ"}` | ① `T start --goal G --channel herdr --workspace current --layout tab --exec 1`；② 另起夹具，桩 `fail` 为 `{"pane get": 1}`，同命令 | ① exit 0；日志中 `pane get wQ:p3` 先于 `tab create --workspace wQ`；② exit 2，无 `tab create`、无 `agent start` |

### 1.3 命名与撞名检查（来源：详细设计第 6 节）

| ID | 描述 | 来源 | 前置条件 | 输入 | 预期输出 |
|----|------|------|---------|------|---------|
| UT-S02-11 | 项目级命名派生与净化 | 详细设计第 6 节 | 桩 `server` 为 `running` | 在三个假项目目录中各执行 `T start --goal G --channel herdr --exec 2`：① `Dorname.Skills`；② `2026proj`；③ `abcdefghijklmnopqrstuvwxyz0123` | ① `agent start` 的名字为 `malp-dorname-skills-arch`、`malp-dorname-skills-exec-1`、`malp-dorname-skills-exec-2`；② 为 `malp-p2026proj-arch` 等；③ 项目段截断为 `abcdefghijklmnopqr`；全部名字匹配 `^[a-z][a-z0-9_-]{0,31}$` |
| UT-S02-12 | `--name-prefix` 覆盖与校验 | 详细设计第 6 节 | 同上 | ① `T start --goal G --channel herdr --name-prefix My_Team --exec 1`；② `--name-prefix "***"`；③ `--name-prefix "9x"` | ① 名字为 `malp-my_team-arch`、`malp-my_team-exec-1`，工作区 label 仍为 `malp-proj`；② 净化后为空，exit 2，无创建类调用；③ 名字为 `malp-p9x-arch` |
| UT-S02-13 | 目标名被其他团队占用 | 详细设计第 6 节规则 2 | 无状态文件；桩 `live_agents` 为 `[{"name": "malp-proj-arch", "pane": "wT:p1"}]` | `T start --goal G --channel herdr --exec 1` | exit 非 0；标准错误含 `malp-proj-arch`、`wT:p1` 与 `--name-prefix`；桩日志无创建类调用 |
| UT-S02-14 | 本仓库团队仍在运行（换前缀重启） | 详细设计第 6 节规则 1 | 预置状态文件：`mode` 为 `attached`、`agents` 含 `malp-proj-arch`（pane `wR:p2`）；桩 `live_agents` 含 `malp-proj-arch` | `T start --goal G --channel herdr --name-prefix other --exec 1` | exit 非 0；标准错误含 `malp-proj-arch`、`wR:p2` 与 `team.sh stop`；桩日志无创建类调用；状态文件字节不变 |
| UT-S02-15 | 过期状态拒绝启动 | 详细设计第 6 节规则 3 | 预置状态文件：`mode` 为 `attached`、`agents` 含 `malp-proj-arch`（pane `wR:p2`）与 `malp-proj-exec-1`（pane `wR:p3`）；桩 `live_agents` 为 `[]` | `T start --goal G --channel herdr --exec 1` | exit 非 0；标准错误列出 `wR:p2`、`wR:p3` 并含 `team.sh stop`；桩日志无创建类调用、无 `pane close`；状态文件字节不变 |
| UT-S02-16 | 撞名检查失败时保守退出 | 详细设计第 6 节规则 4 | 桩 `fail` 为 `{"agent list": 1}` | `T start --goal G --channel herdr --exec 1` | exit 非 0；桩日志无创建类调用 |

### 1.4 stop 与失败回滚（来源：详细设计第 4 节状态文件、第 5 节安全边界）

| ID | 描述 | 来源 | 前置条件 | 输入 | 预期输出 |
|----|------|------|---------|------|---------|
| UT-S02-17 | attached 模式 stop 只关自建 pane | 详细设计第 5 节 | 附着环境；桩 `next_pane_no` 为 2；已执行 UT-S02-07 的启动命令 | `T stop` | `pane close` 恰 3 次，目标依次为 `wR:p4`、`wR:p3`、`wR:p2`（逆序）；无 `workspace close`；无任何以 `wR:p1` 为目标的关闭；状态文件已删除 |
| UT-S02-18 | attached 加标签页模式 stop | 详细设计第 5 节 | 附着环境；已执行 UT-S02-08 的启动命令 | `T stop` | `tab close` 恰 2 次，目标依次为 `wR:t3`、`wR:t2`；无 `workspace close`、无 `pane close`；状态文件已删除 |
| UT-S02-19 | owned 模式启动与 stop（现状回归） | 详细设计第 3 节、第 5 节 | 桩 `server` 为 `running`；无附着参数 | ① `T start --goal G --channel herdr --exec 1`；② `T stop` | ① `workspace create` 恰 1 次且含 `--label malp-proj`；状态文件 `mode` 为 `owned`、`workspace_id` 等于返回值、`anchor_pane` 缺省或为空、`agents` 含 2 项；② `workspace close` 恰 1 次且目标为该 `workspace_id`；状态文件已删除 |
| UT-S02-20 | stop 对已失效 pane 的容错 | 详细设计第 5 节 | 附着环境；桩 `next_pane_no` 为 2；完成一次 attached 分屏启动（`--exec 2`）后，桩 `fail` 为 `{"pane close": 1}` | `T stop` | exit 0；`pane close` 共 3 次（首个失败后其余 pane 仍逐个尝试关闭）；标准输出或标准错误含跳过提示；状态文件已删除 |
| UT-S02-21 | 无状态文件时 stop 回退按 label 查找 | 详细设计第 5 节 | 无状态文件 | ① 桩 `workspaces` 为 `[{"workspace_id": "w9", "label": "malp-proj"}]`，`T stop`；② 另起夹具，桩无匹配工作区，`T stop` | ① `workspace close w9` 恰 1 次；② 无 `workspace close`，exit 0 |
| UT-S02-22 | attached 模式失败回滚 | 详细设计第 5 节 | 附着环境；桩 `next_pane_no` 为 2、`fail` 为 `{"agent start": 2}` | `T start --goal G --channel herdr --workspace current --layout split --exec 2` | exit 非 0；失败前已创建的 pane 均被 `pane close`（至少含 `wR:p2`）；无 `workspace close`；无以 `wR:p1` 为目标的关闭；状态文件已删除 |
| UT-S02-23 | owned 模式失败回滚（现状回归） | 详细设计第 5 节 | 桩 `fail` 为 `{"agent prompt": 2}` | `T start --goal G --channel herdr --exec 1` | exit 非 0；`workspace close` 恰 1 次且目标为本次创建的工作区；状态文件已删除 |

### 1.5 GOAL 复用与参数互斥（来源：详细设计第 1 节参数与校验、第 7 节 GOAL 复用）

| ID | 描述 | 来源 | 前置条件 | 输入 | 预期输出 |
|----|------|------|---------|------|---------|
| UT-S02-24 | GOAL 复用不改写 | 详细设计第 7 节 | 预置 `agent-collab/GOAL.md`（含自定义「# 约束」段，内容 `GOAL-CUSTOM`） | ① `T start --channel manual --exec 1`；② 另起夹具，删除 GOAL.md 后同命令；③ 另起夹具，`T start --goal NEW --channel manual --exec 1` | ① exit 0，标准输出含「复用已有 GOAL.md」，GOAL.md 字节不变；② exit 2；③ GOAL.md 被覆盖且含 `NEW` |
| UT-S02-25 | 参数互斥与非法取值 | 详细设计第 1 节 | 桩 `server` 为 `running` | 逐个执行（其余参数均为 `start --goal G --channel herdr --exec 1`）：`--pane wR:p1 --workspace new`；`--workspace current --channel manual`；`--workspace foo` | 三次均 exit 2；桩日志无创建类调用；状态文件不存在 |
| UT-S02-26 | auto 信道降级时的附着提示 | 详细设计第 1 节 | 无 `HERDR_*`；桩 `server` 为 `stopped` | `T start --goal G --channel auto --workspace current --exec 1` | exit 0；标准输出含「手动启动命令清单」与「附着参数在手动清单下不生效」；无创建类调用 |

### 1.6 AI 代理 team 管理（来源：详细设计第 8 节）

| ID | 描述 | 来源 | 前置条件 | 输入 | 预期输出 |
|----|------|------|---------|------|---------|
| UT-S02-27 | AI 可查询团队状态 | 详细设计第 8 节 | 已用 `T start --goal G --channel herdr --exec 1` 拉起团队 | `malp team status` | exit 0；输出为机器可解析的 JSON/YAML，含 `mode`、`anchor_pane`、`workspace_id`、`agents` 列表（角色、cli、model、pane）；各字段与状态文件一致 |
| UT-S02-28 | AI 可停止当前团队 | 详细设计第 8 节 | 同上 | `malp team stop` | exit 0；调用 `team.sh stop` 并关闭本次创建的资源；状态文件已删除；输出含已关闭的 agent 名列表 |
| UT-S02-29 | AI 可重启当前团队 | 详细设计第 8 节 | 已拉起团队并 stop；状态文件已删除但 `.team-state.json.last` 保留上次参数 | `malp team restart` | exit 0；复用上一次 `start` 参数（含模型、布局、workspace 模式）重新拉起；GOAL.md 若已存在则复用不写；状态文件重建且字段与上次一致 |

## 二、场景测试用例

### 2.1 主路径：当前窗口分屏拉起与换模型重启

| ID | 描述 | 覆盖 Steps | 前置条件 | 操作序列 | 预期结果 |
|----|------|-----------|---------|---------|---------|
| ST-S02-01 | 当前窗口分屏加按角色模型端到端 | 详细设计第 2～7 节 | 附着环境；桩 `next_pane_no` 为 2；预置 GOAL.md（`GOAL-CUSTOM`） | `T start --channel herdr --workspace current --layout split --arch-model A --exec-model B,C --exec 2`，随后 `T stop` | 启动 exit 0；桩日志顺序为 `agent list` → `pane split`（目标 `wR:p1`）→ `agent start`（架构师，`--pane wR:p2`，末尾 `--`、`--model`、`A`）→ `agent get` → `agent prompt` → `pane split`（目标 `wR:p2`）→ `agent start`（执行 1，`--pane wR:p3`，末尾 `--model B`）→ `agent get` → `agent prompt` → `pane split`（目标 `wR:p3`）→ `agent start`（执行 2，`--pane wR:p4`，末尾 `--model C`）→ `agent get` → `agent prompt`；全程无 `workspace create`；标准输出含 `（claude · A）`；状态文件 `mode` 为 `attached`、`anchor_pane` 为 `wR:p1`、`panes` 依次为 `wR:p2`、`wR:p3`、`wR:p4`、`agents` 3 项且 `role`、`cli`、`model`、`pane` 齐全；GOAL.md 字节不变；`stop` 后 `pane close` 恰 3 次（`wR:p4`、`wR:p3`、`wR:p2`），无 `workspace close`，状态文件删除 |
| ST-S02-02 | 独立工作区启动后换模型附着重启 | 详细设计第 2 节、第 7 节 | 附着环境；桩 `next_pane_no` 为 2 | ① `T start --goal G --channel herdr --arch-model A1 --exec 1`；② `T stop`；③ `T start --channel herdr --workspace current --layout split --arch-model A2 --exec-model B --exec 1` | ① 架构师 `agent start` 末尾为 `--`、`--model`、`A1`；③ exit 0，无撞名报错，架构师末尾为 `--model A2`、执行末尾为 `--model B`；状态文件 `mode` 为 `attached`；GOAL.md 字节不变 |

### 2.2 异常路径

| ID | 描述 | 覆盖 EX | 前置条件 | 触发条件 | 预期结果 |
|----|------|--------|---------|---------|---------|
| ST-S02-03 | 换前缀重启被拦截，stop 后可重启 | 详细设计第 5 节、第 6 节规则 1 | 桩 `server` 为 `running` | ① `T start --goal G --channel herdr --name-prefix a --exec 1`；② 不 stop，直接 `T start --name-prefix b --channel herdr --exec 1`；③ `T stop`；④ 再次执行 ② 的命令 | ① exit 0；② exit 非 0，标准错误含 `team.sh stop`，`agent list` 之后的创建类调用为 0；③ `workspace close` 恰 1 次；④ exit 0，`agent start` 名字为 `malp-b-arch`、`malp-b-exec-1`，工作区 label 仍为 `malp-proj` |

### 2.3 人工验证用例（[manual]）

> 以下用例需要真实 herdr 服务与真实 CLI 会话，无法由 fake 桩自动断言，标记为 [manual]。`openlogos verify` 不将其计入覆盖率，也不会报告为未覆盖。

| ID | 描述 | 覆盖 Steps | 验证方式 |
|----|------|-----------|---------|
| ST-S02-04 [manual] | 真 herdr 冒烟：当前窗口分屏拉起且模型到达 CLI | 详细设计第 2 节、第 3 节、第 5 节 | 人工在真实 herdr 会话观察：在已铺设新协议资产的项目里执行 `bash agent-collab/scripts/team.sh start --workspace current --layout split --arch-model <架构师模型> --exec-model <执行模型> --exec 1`，随后 `stop`；核对 `herdr agent list` 中 agent 以 `malp-<项目名>-arch` 与 `malp-<项目名>-exec-1` 注册，新格子出现在执行命令的格子下方且原格子未被占用，各 agent 会话内实际模型与指定一致（gemini 的 `--model` 在此确认），`stop` 后两个新格子关闭而原格子与工作区存活 |

### 2.4 AI 代理端到端

| ID | 描述 | 覆盖 Steps | 前置条件 | 操作序列 | 预期结果 |
|----|------|-----------|---------|---------|---------|
| ST-S02-05 | AI 代理拉起后停止并释放格子 | 详细设计第 8 节 | 附着环境；桩 `server` 为 `running` | ① `malp team start --goal G --channel herdr --workspace current --layout split --exec 1`；② `malp team status`；③ `malp team stop`；④ 再次 `malp team status` | ① exit 0，与直接调用 `team.sh start` 行为一致；② 状态 JSON 含 2 个 agent（架构师 + 执行 1）；③ exit 0，桩日志中 `pane close` 恰 2 次，状态文件删除；④ exit 0 但输出 `agents` 为空、提示无运行中团队 |

## 三、覆盖度校验

- [x] 模型参数（透传、继承、特殊字符、校验、手动清单、模板占位）：UT-S02-01、UT-S02-02、UT-S02-03、UT-S02-04、UT-S02-05、UT-S02-06
- [x] 附着当前窗口（分屏、标签页、锚点解析、工作区解析、降级提示）：UT-S02-07、UT-S02-08、UT-S02-09、UT-S02-10、UT-S02-26
- [x] 命名与撞名（派生净化、前缀覆盖、他人占用、本仓库在运行、过期状态、检查失败）：UT-S02-11、UT-S02-12、UT-S02-13、UT-S02-14、UT-S02-15、UT-S02-16
- [x] stop 与失败回滚（attached、标签页、owned、容错、回退、两种模式回滚）：UT-S02-17、UT-S02-18、UT-S02-19、UT-S02-20、UT-S02-21、UT-S02-22、UT-S02-23
- [x] GOAL 复用与参数互斥：UT-S02-24、UT-S02-25
- [x] AI 代理 team 管理（status / stop / restart）：UT-S02-27、UT-S02-28、UT-S02-29、ST-S02-05
- [x] 端到端主路径与异常路径：ST-S02-01、ST-S02-02、ST-S02-03
- [x] 仅能在真实环境验证的：ST-S02-04
- [x] 既有行为回归（不传新参数时的 herdr 调用形态、owned 启停）：UT-S02-02、UT-S02-05、UT-S02-19、UT-S02-21、UT-S02-23

## 四、验收条件追溯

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
