# 变更提案：CLI 个人 skills 目录一键安装脚本（add-cli-installer）

> module: core | created: 2026-11-09

## 变更原因

MALP skill 目前安装到 CLI 个人技能目录只能手动软链，已实际踩坑：

1. **~ 展开陷阱**：operator 手动执行 `ln -s ~/dorname-skills/... ~/.claude/skills/...` 时 ~ 由调用方 shell 展开，在错误的 HOME（如 root vs 普通用户）下产生断链，skill 加载失败且不易察觉。
2. **无幂等/修复能力**：断链、目标目录已存在、重复安装等状态无工具处理。
3. **Codex 支持缺失**：Codex CLI 自 2025-12 起支持 skills（全局目录 `~/.codex/skills/`，另有 agents 标准位置 `~/.agents/skills/`），目前无对应安装路径。

目标：**一条命令把 MALP skill 安装/修复/卸载到 claude 与 codex 的个人 skills 目录**。

## 变更类型

能力增强（skill 资产：新增一个独立脚本 install.sh + SKILL.md 文档更新；模板与其他脚本零改动）

## 变更范围

- 影响的需求文档：无（core 模块 skip 需求链路）
- 影响的功能规格：无
- 影响的业务场景：无场景编号（模块 skip scenario）
- 影响的 API：无
- 影响的 DB 表：无
- 影响的编排测试：无
- 受影响资产：
  - `skills/multiagent-loop-protocol/scripts/install.sh`——**新增**
  - `skills/multiagent-loop-protocol/SKILL.md`——脚本速查表加 install.sh 行 + 使用步骤补安装入口说明
  - 其他脚本/模板——**不改**

## 部署影响

- 是否需要部署：否
- 部署原因：skills 资产仓库（core 模块 deployment_required: false），git 提交即交付
- 影响环境：无
- 是否涉及数据迁移：否
- 是否需要回滚预案：否
- 是否需要 smoke：否

## 变更概述

**新增 `scripts/install.sh`**，纯 bash（无 python3 依赖，macOS/Linux 兼容），用法：

```bash
install.sh [--cli claude|codex|agents|both] [--mode link|copy] [--force] [--uninstall]
```

**行为设计**：

1. **源定位**：`${BASH_SOURCE[0]}` 定位脚本自身 → skill 根 = scripts/ 上级；校验根下 SKILL.md 存在，缺失即报错退出（防止脚本被复制到别处后误装空目录）。
2. **目标目录**：claude → `$HOME/.claude/skills/multiagent-loop-protocol`；codex → `$HOME/.codex/skills/…`；agents → `$HOME/.agents/skills/…`；`both` = claude + codex（缺省）。**HOME 一律取脚本内 `${HOME}` 变量，不依赖调用方 ~ 展开**（直接修复踩过的坑）。
3. **安装方式**：`link`（缺省）= 软链到仓库源目录，git pull 即更新；`copy` = `cp -R` 完整复制（隔离场景，目标写入 `.malp-install.json` 记录来源与安装时间，供卸载校验）。
4. **状态机（幂等）**：
   - 目标为指向本仓库源的软链 → 「已安装」跳过，exit 0；
   - 目标为**断链**（指向不存在路径）→ 自动修复重建（覆盖踩坑场景）；
   - 目标为软链但指向别处 → 默认拒绝并报告现指向（`--force` 重建）；
   - 目标为真实目录/文件 → 默认拒绝；`--force` 时先 `mv` 备份为 `<名>.bak.<时间戳>`（**不 rm -rf 用户数据**）再安装；
   - copy 模式重装：目标含我们的 `.malp-install.json` → 直接同步覆盖；否则按未知目录走拒绝/`--force` 备份路径。
5. **安装后校验**：经目标路径读 SKILL.md（frontmatter `name: multiagent-loop-protocol` 匹配）+ 可执行位检查（scripts/*.py）；失败即回滚本次安装并报错。成功打印各 CLI「新开会话生效」提示。
6. **`--uninstall`**：link 模式仅删「指向本仓库源」的软链（指向不符则拒绝，防误删）；copy 模式校验 `.malp-install.json` 属于本 skill 后删除目录。
7. 退出码：成功 0；用法错误 2；校验失败/拒绝覆盖 1。

**SKILL.md**：脚本速查表加 install.sh 行；使用步骤 init 之前补「个人 skills 安装」入口说明（`bash skills/multiagent-loop-protocol/scripts/install.sh`，或仓库任意位置 `bash <仓库>/skills/multiagent-loop-protocol/scripts/install.sh`）。

**回归（OpenLogos reporter）**：UT-INST-01 link 模式安装 claude+codex（HOME 指向临时目录）→ 软链建立、SKILL.md 经目标可读、幂等重跑已安装；UT-INST-02 断链自动修复 + 指向别处的软链默认拒绝、--force 重建；UT-INST-03 真实目录冲突默认拒绝、--force 备份保留原数据 + copy 模式安装/重装同步/--uninstall 清理干净；UT-INST-04 lint_skills.py 结构校验通过（先跑防 jsonl 覆盖）。
