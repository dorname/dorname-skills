## MODIFIED — 使用步骤

> 在「统一入口（三平台一致的协议命令）」段落之后、在「已铺设项目获得 skill 升级（同步）」段落之前，新增一段「AI 代理执行 team 管理」，并保留原有统一入口说明。

> **统一入口（三平台一致的协议命令）**：
> `bash agent-collab/scripts/malp status` 查全局视图、`bash agent-collab/scripts/malp claim <条目号> --as <你的名字>` 认领、
> `bash agent-collab/scripts/malp ask --task <条目号> "问题" --tried "已试方案"` 问询；
> `malp ack|archive|answer|reclaim` 转发 lint.py 同名子命令，`malp check [TASKS.md [result.md]]` 校验、
> `malp lint …` 参数原样透传，`malp ask|worktree|watch|team` 转发同目录同名脚本；定位同目录不依赖当前目录，
> 退出码与被转发命令一致，未知子命令打印用法并以 2 退出。直接调用 lint.py / ask.sh 等旧写法继续有效。

> **AI 代理执行 team 管理（由 `/multiagent-loop-protocol` skill 直接调用）**：
> AI 可在当前 Claude Code 会话内通过统一入口代理执行 team 生命周期管理，无需 operator 手动复制命令到 herdr 窗口：
> `bash agent-collab/scripts/malp team status` —— 读取 `.team-state.json` 并输出机器可解析的 JSON，含 `mode`、`anchor_pane`、`workspace_id`、`agents` 等字段；
> `bash agent-collab/scripts/malp team stop` —— 调用 `team.sh stop` 关闭当前项目运行中的团队，不带 `--force`；
> `bash agent-collab/scripts/malp team restart` —— 复用最近一次 `team.sh start` 的参数（由 `.team-state.json.last` 保留）重新拉起团队，GOAL.md 已存在时复用不写；
> `bash agent-collab/scripts/malp team start …` —— 等价于 `team.sh start …`，供 AI 在需要时直接拉起。
> 安全边界：`status` 为只读查询，可无确认执行；`stop`/`restart` 影响用户本地 herdr 窗口，AI 仅在 operator 已明确授权（如「关闭团队」）或当前会话已拉起该团队时执行，且不带 `--force`；遇到无状态文件、状态过期或跨会话操作时报错并提示 operator 手动处理。

> **已铺设项目获得 skill 升级（同步）**：
> `bash skills/multiagent-loop-protocol/scripts/sync.sh [--project <dir>] [--dry-run]`——

## MODIFIED — 脚本速查（init 后位于目标项目 `agent-collab/scripts/`）

> 修改 `bash agent-collab/scripts/malp status` 所在行与 `agent-collab/scripts/team.sh start/stop` 所在行，增加 team 代理子命令说明。

| 命令 | 用途 |
|---|---|
| `bash agent-collab/scripts/malp status` / `claim <条目号> --as <你的名字>` / `ack <条目号> 'ACK(done): 说明' --as <你的名字>` / `archive <条目号>` / `answer <条目号> <SEQ> "答复" --as <名> [--role 监督\|operator]` / `reclaim <条目号> --as <新名> --by 监督(x)` / **`team status` / `team stop` / `team restart` / `team start …`** | 统一入口：转发 lint.py 的同名子命令（行为见下各 lint.py 行；`malp check [TASKS.md [result.md]]` 转发校验形态、`malp lint …` 参数原样透传；`malp ask\|worktree\|watch\|team` 转发同目录同名脚本；**`malp team status/stop/restart/start` 供 AI 通过 `/multiagent-loop-protocol` 代理执行 team 生命周期管理**；定位同目录不依赖当前目录，退出码与被转发命令一致，未知子命令打印用法并以 2 退出。直接调用 lint.py 等旧写法继续有效 |
| `agent-collab/scripts/team.sh start --goal "<目标>" [--exec N] [--cli claude\|codex\|gemini] [--arch-cli <cli>] [--exec-cli <cli[,cli...]>] [--model <模型>] [--arch-model <模型>] [--exec-model <模型[,模型...]>] [--workspace new\|current] [--pane <id>] [--name-prefix <前缀>] [--channel auto\|herdr\|manual] [--layout tab\|split] [--cmd-template <模板>] / stop / **status**` | 一键拉起/停止完整开发团队，**并新增 `status` 子命令输出机器可解析的当前团队状态**（GOAL.md 落盘，省略 --goal 复用已有 GOAL.md + 信道：缺省 auto = **herdr 缺省优先**[专用 workspace + agent start --kind + prompt 注入，自动处理首次 trust 确认] → 手动清单，tmux 信道已移除；显式 --channel 不可用即报错不静默降级。布局：tab 独立标签页缺省 / split root 窗口纵向分屏同屏共视[仅 herdr]。按角色 CLI：--arch-cli/--exec-cli，逗号列表按编号轮流——拉起新的 claude 或 codex 混合团队。按角色模型：--model 全体缺省，--arch-model/--exec-model 继承 --model，--exec-model 逗号列表按编号轮流——herdr 经 `-- --model` 单 argv 透传，手动清单拼 `--model '<模型>'`（POSIX 单引号转义）。承载：--workspace 缺省 new 新建 `malp-<项目名>` 工作区；current 附着调用方所在窗口——锚点 --pane 显式优先 → $HERDR_PANE_ID，不回落焦点 pane，新建 pane/tab 带 --no-focus 不抢焦点。命名：agent 名项目级派生 malp-<项目名>-arch / -exec-<N>，--name-prefix 覆盖项目段；启动前按序撞名检查——本团队仍在运行→提示先 stop，目标名被存活 agent 占用→提示换 --name-prefix，状态文件过期→拒绝启动。运行态状态文件 agent-collab/.team-state.json 逐资源即时落盘，stop 后备份为 .team-state.json.last 供 restart 复用。stop：状态文件存在按模式精确清理[attached 只关本次 pane/tab 绝不 workspace close；owned 只关记录的工作区]，无状态文件回退按 label `malp-<项目名>` 查找。模板探测：项目内 `agent-collab/templates/`（init 铺设，优先）→ `$MALP_TEMPLATES` 回退 → 源仓库向上探测；`--cmd-template` 仅手动清单） |

## ADDED — AI 代理执行边界（补充说明）

> 在「注意事项」章节之前新增本节，明确 AI 可代理执行的范围与人类确认点。

### AI 代理执行边界

`/multiagent-loop-protocol` skill 允许 AI 在以下范围内代理执行 team 管理命令：

1. **只读查询（status）**：AI 可无额外确认执行 `malp team status`，仅读取 `.team-state.json`，不写 herdr 状态。
2. **停止（stop）**：AI 仅在以下两种情形之一执行 `malp team stop`：
   - operator 在当前会话明确授权（例如「关闭团队」）；
   - 当前会话内 AI 自己通过 `malp team start` 拉起了该团队。
   stop 不带 `--force`，不关闭不属于本次团队的 pane/tab/workspace。
3. **重启（restart）**：复用 `.team-state.json.last` 中保留的上一次 `start` 参数重新拉起；若参数缺失或过期，报错并提示 operator 手动指定。
4. **拉起（start）**：AI 可直接执行 `malp team start …`，行为与 `team.sh start …` 完全一致；撞名检查、锚点解析等既有安全规则不变。

**始终保留的人类确认点**：删除工作区（`worktree remove --force`）、git push、openlogos merge/verify/archive、权限配置（`permissions.sh`）等仍由 operator 执行，AI 不代行。
