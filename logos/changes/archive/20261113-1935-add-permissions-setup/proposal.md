# 变更提案：协作脚本免确认权限初始化（add-permissions-setup）

> module: core | created: 2026-11-13

## 变更原因

MALP 全流程「一句话唤起」的最后断点是**权限确认**：AI 执行 `team.sh` / `lint.py` / `watch.sh` 时，Claude Code 默认逐命令弹确认、Codex 逐操作审批——operator 每步都要按键，编排被打断。

1. **Claude 侧**：`.claude/settings.json` 支持 `permissions.allow` 命令级 glob 白名单，但目前无工具自动写入，手工编辑 JSON 易错且易覆盖既有配置。
2. **Codex 侧**：权限模型与 Claude 不对称——`untrusted` 策略（自带 known-safe allowlist）在 0.149+ 已退役，**无命令级白名单**；只能项目级 `.codex/config.toml`（仅 trusted 项目生效）设 `approval_policy` + sandbox 两轴。
3. **安全边界**：白名单绝不能包含人类确认点命令（`git push`、`openlogos merge/verify/archive`、部署/smoke）——需要工具固化这条纪律而非靠人记住。

目标：**一条命令为 claude 与 codex 配置好协议脚本免确认权限，幂等可撤销，绝不触碰人类确认点命令。**

## 变更类型

能力增强（skill 资产：新增 permissions.sh + SKILL.md 文档；其他脚本/模板零改动）

## 变更范围

- 影响的需求文档：无（core 模块 skip 需求链路）
- 影响的功能规格：无
- 影响的业务场景：无场景编号（模块 skip scenario）
- 影响的 API：无
- 影响的 DB 表：无
- 影响的编排测试：无
- 受影响资产：
  - `skills/multiagent-loop-protocol/scripts/permissions.sh`——**新增**
  - `skills/multiagent-loop-protocol/SKILL.md`——init 步骤加可选权限配置入口 + 脚本速查表加行 + 已知局限
  - 其他资产——**不改**

## 部署影响

- 是否需要部署：否
- 部署原因：skills 资产仓库（core 模块 deployment_required: false），git 提交即交付
- 影响环境：无
- 是否涉及数据迁移：否
- 是否需要回滚预案：否
- 是否需要 smoke：否

## 变更概述

**新增 `scripts/permissions.sh`**（bash + python3 json/toml 处理）：

```bash
permissions.sh [--tool claude|codex|both] [--project <dir>] [--remove] [--dry-run]
```

**1. 项目定位**：缺省向上查找 `agent-collab/`（与 team.sh 同法）；`--project` 显式指定。

**2. Claude 侧（`<项目>/.claude/settings.json`）**——命令级精确放行：

- `permissions.allow` 合并写入 8 条条目：`team.sh` / `lint.py` / `watch.sh` / `ask.sh` / `worktree.sh` / `install.sh` 各配「相对路径 + 绝对路径」两种 glob 模式（`Bash(bash agent-collab/scripts/team.sh*)` 与 `Bash(bash */agent-collab/scripts/team.sh*)`，另含 `python3 agent-collab/scripts/lint.py*` 变体）
- JSON 处理用 python3：读→合并去重→写回（缩进 2）；**保留用户既有键与条目**；文件不存在则创建骨架
- **白名单纪律（硬编码于脚本常量）**：条目集固定为上述协议脚本，绝不生成 `git push`、`openlogos *`、部署/smoke 类条目——脚本注释明示原因

**3. Codex 侧（`<项目>/.codex/config.toml`）**——项目级策略（语义与 Claude 不同，输出明示）：

- 追加 MALP 标记注释块（`# BEGIN MALP permissions` … `# END`）：`approval_policy = "on-request"` + `[sandbox_workspace_write]`（network_access=false 默认）——项目内 agent 少弹审批；输出提示「Codex 无命令级白名单（untrusted 已退役 0.149），此为项目级策略；仅 trusted 项目生效，首次打开需信任」
- TOML 处理：标记块整块替换（幂等）；块外内容字节不动

**4. `--remove`**：claude 侧只删与常量条目集完全相同的行（用户自加的同名条目若与常量不同则保留）；codex 侧删标记块。**`--dry-run`**：只打印将做的变更，不落盘。

**5. 退出码**：0 成功（含幂等无变化）/ 1 IO 或解析失败 / 2 用法错误。

**SKILL.md**：模式 init 追加第 8 步「（可选）免确认权限配置：`permissions.sh`——询问 operator 后执行」；脚本速查表加行；已知局限补「Codex 侧为项目级策略非命令白名单；allowlist 仅覆盖协议脚本，人类确认点命令永远弹确认」。

**回归（OpenLogos reporter）**：UT-PERM-01 claude 侧：写入 8 条 + 既有键/条目保留 + 幂等重跑无 diff；UT-PERM-02 --remove 只删常量集条目（伪造的相似条目保留）+ --dry-run 不落盘；UT-PERM-03 codex 侧：标记块写入/重跑块不重复/块外内容不变/--remove 清除干净；UT-PERM-04 lint_skills.py 通过 + 非法参数 exit 2。先跑 lint_skills.py 防 jsonl 覆盖。
