# MALP 多智能体循环协议（multiagent loop protocol）

**English (quick overview):** MALP lets multiple CLI coding agents (Claude Code / Codex / Gemini) collaborate on one project without stepping on each other: an operator sets the goal, an architect splits it into a dependency graph, supervisor agents dispatch, independently re-verify and archive, executor agents claim and deliver. All coordination lives in plain files (`agent-collab/`) plus git — no proprietary platform required. Runs on Linux / WSL / macOS, and on Windows with Git Bash.

## 是什么

MALP（malp/v1）是一套让多个 CLI agent 工具在同一项目协作开发的多智能体循环协议：

- **分工提效**：强模型监督派单 + 执行模型干活
- **交付质量**：独立复验、诚实验证声明、里程碑复核
- **并行防撞**：认领、署名、隔离工作区（worktree）
- **信道全部 = 文件 + git + CLI**，不依赖任何特定 harness / 引擎 / 服务；协议资产铺设进目标项目后，各 agent 从项目文件读协议上岗

## 安装

三种安装方式任选其一。

### 方式一：npm

```bash
npm install -g @dorname/multiagent-loop-protocol
```

安装后得到命令行 `malpctl`（子命令与 `malpctl help` 的输出一致）：

```bash
malpctl init <项目目录> [init.sh 参数...]       # 铺设项目（转发包内 init.sh）
malpctl sync <项目目录> [sync.sh 参数...]       # 同步已铺设项目（转发包内 sync.sh）
malpctl install [--agent ...] [--force] [--dry-run]   # 安装技能到各 agent 的个人技能目录
malpctl uninstall [--agent ...]                 # 卸载本渠道安装的技能目录
malpctl doctor                                  # 只读诊断（平台、Python 探活、安装状态）
malpctl version                                 # 打印版本
```

### 方式二：git clone 后运行 install.sh

```bash
git clone https://github.com/dorname/dorname-skills.git
cd dorname-skills
bash skills/multiagent-loop-protocol/scripts/install.sh
```

缺省软链安装到 claude 与 codex 的个人 skills 目录；`--cli claude|codex|agents|both` 选目标、`--mode copy` 复制安装（建不出符号链接时自动改为拷贝安装）、`--force` 冲突时先备份、`--uninstall` 卸载。安装后**新开会话**生效。

### 方式三：经 GitHub（npx skills）

```bash
npx skills add dorname/dorname-skills
```

## 平台支持矩阵

| 平台 | 等级 | 范围与限制 |
|---|---|---|
| Linux | 完整支持 | 已在本机验证 |
| WSL | 完整支持 | 已在本机验证 |
| macOS | 支持 | 静态核查通过；真实运行证据来自持续集成 |
| Windows 原生 + Git Bash | 有条件支持 | 账本、同步、安装、铺设、手动拉起可用；worktree 隔离区需要能创建原生符号链接；herdr 信道未验证，缺省落手动清单 |
| Windows 原生，无 Git for Windows | 不支持 | Claude Code 改用 PowerShell 工具，协议脚本依赖 POSIX shell |

前提：Git、Bash、Python 3.8 及以上；自动拉起团队另需 herdr 与受支持的 CLI（Claude Code、Codex、Gemini）。

## 快速开始

在目标项目根目录铺设协议资产（自动创建 `agent-collab/`，输出里会列出需要 operator 处理的项）：

```bash
malpctl init <项目目录>
# 或源仓库形态：bash skills/multiagent-loop-protocol/scripts/init.sh [项目目录]
```

operator 确定目标后一键拉起完整团队（架构师 + N 个执行 agent；herdr 不可用时自动落手动清单）：

```bash
agent-collab/scripts/team.sh start --goal "<目标文本>" [--exec N]
agent-collab/scripts/team.sh stop
```

日常协议命令（铺设后位于目标项目 `agent-collab/scripts/`）：

```bash
python3 agent-collab/scripts/lint.py status                     # 全局视图
python3 agent-collab/scripts/lint.py claim <条目号> --as <名字>   # 认领
python3 agent-collab/scripts/lint.py ack <条目号> 'ACK(done): 说明' --as <名字>   # 回执
agent-collab/scripts/ask.sh --task <条目号> "问题" --tried "已试方案"   # 问询监督
agent-collab/scripts/worktree.sh create <条目号>-<slug>          # 隔离工作区
```

## 开发与测试

四段回归（与 CI 一致，任一失败即红）：

```bash
python3 scripts/lint_skills.py && python3 scripts/test_team_launch.py && python3 scripts/test_sync_injection.py && python3 scripts/test_xplat.py
```

打包检查：

```bash
npm run pack:check
```

不安装任何第三方包：回归脚本纯 Python 标准库，命令行与打包检查只用 Node 内置模块。

## 发布（由 operator 执行）

```bash
npm run pack:check
# 打 tag
npm publish --access public --dry-run
npm publish --access public
```

经 npm 渠道安装的副本，升级走 `malpctl install` 或经 GitHub；**不要运行副本里的 install.sh**。

## 许可证

Apache-2.0，全文见 [LICENSE](LICENSE)。
