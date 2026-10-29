# 测试用例 — S01 skill 结构规范校验

> 执行命令：`python3 scripts/lint_skills.py`（即 `openlogos verify` 的预跑命令）
>
> 结果输出：`logos/resources/verify/test-results.jsonl`

| 用例 ID | 名称 | 前置条件 | 步骤 | 预期 |
|---|---|---|---|---|
| UT-S01-01 | SKILL.md 存在性 | skills/ 目录存在 | 遍历 skills/ 下所有 skill 目录（跳过 `_` 前缀） | 每个目录都包含 SKILL.md |
| UT-S01-02 | name 字段规范 | UT-S01-01 通过 | 解析各 SKILL.md 的 frontmatter | name 存在、kebab-case、与所在目录名一致 |
| UT-S01-03 | description 字段规范 | UT-S01-01 通过 | 解析各 SKILL.md 的 frontmatter | description 非空且不超过 1024 字符 |
| UT-S01-04 | name 全局唯一 | UT-S01-01 通过 | 汇总全部 name 值 | 无重复 |
