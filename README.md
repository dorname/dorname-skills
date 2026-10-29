# dorname-skills

个人 agent skills 仓库：集中存放、复用和管理我自己开发的 skills。

## 目录结构

```
skills/                  # 我的 skills（每个 skill 一个目录，含 SKILL.md）
  _template/             # 新 skill 模板（`_` 前缀目录不参与校验）
scripts/
  lint_skills.py         # skill 结构规范校验（openlogos verify 预跑命令）
logos/                   # OpenLogos 管理层（变更提案、验收报告、specs）
.claude/ .opencode/ .codex* .cursor/ .agents/   # 各 AI 工具接入（由 openlogos sync 生成）
```

## 新增一个 skill

1. 复制模板：`cp -r skills/_template skills/my-skill`，目录名即 skill 名（kebab-case）
2. 编写 `SKILL.md`：frontmatter 必须含 `name`（与目录名一致）和 `description`（非空，≤1024 字符）
3. 走 OpenLogos 变更流程：创建变更提案（`openlogos change add-my-skill` 或直接对 AI 说）
4. 本地自检：`python3 scripts/lint_skills.py`，通过后 `openlogos verify` 验收

## 复用到其他项目

手动复制 `skills/<name>/` 到目标项目的 skills 目录，或全局 `~/.claude/skills/`。
（暂未做自动同步机制，后续需要时可加 link/sync 脚本）

## Skill 清单

| Skill | 说明 | 状态 |
|---|---|---|
| （暂无） | | |
