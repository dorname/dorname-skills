<!-- protocol: malp/v1 -->
<!-- MALP 归档历史：进 git（反向 ignore 的显式豁免项），append-only。
     只由 `lint.py archive <条目号>` 写入：条目全文（任务书+CLAIM+ACK+审查结论）追加到文件末尾，
     同时从 TASKS.md 移除该条目并做 `malp-archive: <条目号>` 小 commit（不 push）。
     禁止手改：历史事实一经归档永不重写；发现错误归档 → 新条目纠正，不回改本文件。 -->

# 归档历史

<!-- 归档条目按时间追加在文件末尾，格式与 TASKS.md 条目一致（含 CLAIM/ACK/审查结论全文）。 -->

### 6. SKILL.md 文档同步与 logos-project.yaml 资源索引同步
- 派单: 监督(malp-dorname-skills-arch) 2026-12-09
- 预算档: M
- 优先级: P1
- 里程碑: M3
- 依据: 提案 add-team-model-attach-restart 已授权，本条目在其范围内
- 改动文件: skills/multiagent-loop-protocol/SKILL.md（改）、logos/logos-project.yaml（改）
- 契约: ① 测试规格（唯一事实源；①与②冲突以①为准）/home/kyle/dorname-skills/logos/resources/test/core-S02-test-cases.md；② 设计契约 /home/kyle/dorname-skills/logos/changes/add-team-model-attach-restart/proposal.md 的「变更概述」与「详细设计」；③ reporter 先例 /home/kyle/dorname-skills/scripts/lint_skills.py、结果格式 /home/kyle/dorname-skills/logos/spec/test-results.md、交付物模板 /home/kyle/dorname-skills/agent-collab/templates/result.md。内容一律以契约为准，不发挥；发现契约无法满足或自相矛盾 → 用 ask.sh 问询，禁止改规格、禁止放宽断言。
- 任务书: 契约引用型。按 ② 详细设计第 9 节「文档」更新 skills/multiagent-loop-protocol/SKILL.md，改动严格限于三项：① 「模式 architect」第 1 步补 --arch-model / --exec-model / --workspace current / --name-prefix / 省略 --goal 的用法与示例（语义以 ②「变更概述」与详细设计第 1、2、3、6、7 节为准：--model 为全体缺省，--arch-model 与 --exec-model 继承 --model，--exec-model 逗号列表按编号轮流；--workspace 缺省 new，current 附着调用方所在窗口，锚点取 --pane 显式优先、其次调用方 $HERDR_PANE_ID，不回落焦点 pane；--name-prefix 缺省取仓库根目录名；--goal 省略即复用已有 GOAL.md）；② 「脚本速查」表中 team.sh 一行同步新参数与 stop 语义；③ 「已知局限」补四条——附着依赖调用方 herdr 上下文；状态文件 agent-collab/.team-state.json 不进版本库，换机器后 stop 回退按 label 查找；模型名不校验有效性由 CLI 报错；AGENTS.md / CLAUDE.md 会被宿主方法论的指令再生成（如 openlogos sync）抹掉 MALP 注入段，恢复路径是重跑 MALP sync.sh 再注入。四条局限须各自原样包含以下字样以便验收：「调用方 herdr 上下文」「.team-state.json」「模型名不校验」「抹掉」「注入段」「sync.sh」。不改 SKILL.md frontmatter 的 name；description 若有改动须 ≤1024 字符。同步 logos/logos-project.yaml：scenario_counter.next_id 保持 3；resource_index 新增一行 path: scripts/test_team_launch.py（desc 说明其为 S02 team.sh 拉起能力回归脚本、执行命令 python3 scripts/test_team_launch.py、含 fake herdr 桩与 OpenLogos reporter）；skills/multiagent-loop-protocol/SKILL.md 一行的 desc 补入新能力概要（含「按角色模型」「附着当前窗口」字样）；其余条目不动。文档语言为中文。
- 验收: 在仓库根目录执行并全部满足：① nice -n 19 python3 scripts/lint_skills.py 退出码 0；② 在 skills/multiagent-loop-protocol/SKILL.md 中下列 grep 均有结果：grep -n -- '^1\. operator 确定目标.*--workspace current'、grep -n -- '^| .agent-collab/scripts/team.sh start.*--arch-model'、grep -n -- '--name-prefix'、grep -n -- '--exec-model'、grep -n -- '--goal'、以及 grep -n '调用方 herdr 上下文'、grep -n -F '.team-state.json'、grep -n '模型名不校验'、grep -n '抹掉'、grep -n '注入段'、grep -n 'sync.sh'（每条命令各自至少一行命中）；③ grep -c 'path: scripts/test_team_launch.py' logos/logos-project.yaml 输出 1，grep -c 'next_id: 3' logos/logos-project.yaml 输出 1，grep -c '按角色模型' logos/logos-project.yaml 输出 ≥1，grep -c '附着当前窗口' logos/logos-project.yaml 输出 ≥1；④ cd /home/kyle/dorname-skills && openlogos next 退出码 0（YAML 可被 CLI 解析）。
- 流程: ① CLAIM 后先通读 ② 「变更概述」与详细设计第 9 节，再读 SKILL.md 全文与 logos/logos-project.yaml 全文；② 按任务书三项改 SKILL.md；③ 同步 logos-project.yaml；④ 逐条执行本条目验收命令并记录输出；⑤ 按「交付」提交与回执。
- 安全: 测试与自证命令一律加 nice -n 19；不得打印、记录或提交任何环境变量的值；只运行 openlogos next 做只读自查，不运行 openlogos verify / merge / archive，不 git push；不改 SKILL.md frontmatter 的 name；文档语言为中文。
- 并行: 本条目与 #1～#5 文件不重叠，可并行（GOAL 约束 5 策略 b），不建 worktree。
- 交付: 只 git add skills/multiagent-loop-protocol/SKILL.md 与 logos/logos-project.yaml 并 commit（不 push；禁止 git add -A；不提交 logos/resources/verify/test-results.jsonl 与 logos/.openlogos-guard；遇 git index.lock 冲突稍后重试）；提交信息格式 docs(add-team-model-attach-restart): <简述> [malp #6]；result.md 写到 agent-collab/results/6-docs-and-resource-index.md（运行态位置、被 .gitignore 忽略、不提交；六字段见 agent-collab/templates/result.md；「验证记录」逐条列出本条目验收命令的实际输出）；随后 python3 agent-collab/scripts/lint.py ack 6 'ACK(done): 做了什么+证据（commit 短哈希）' --as <你的名字>，并自跑 python3 agent-collab/scripts/lint.py agent-collab/TASKS.md agent-collab/results/6-docs-and-resource-index.md 确认 0 违规。
CLAIM(执行(claude-exec)): 1796824264
ACK(done): SKILL.md 三处文档同步（architect 第 1 步新参数用法与示例、脚本速查 team.sh 行新参数与 stop 语义、已知局限补四条）+ logos-project.yaml 新增 scripts/test_team_launch.py 索引行并补 SKILL.md 行 desc 能力概要，next_id 保持 3。验收①②③④全部通过（lint_skills 退出码 0、SKILL.md/yaml 全部 grep 命中、openlogos next 退出码 0）。commit 36ae7d4 —— 执行(claude-exec) —— 执行(claude-exec)
审查结论(通过): 独立复验属实——临时副本重跑 lint_skills 退出 0；SKILL.md 11 项 grep 与 yaml 4 项 grep 逐条命中；openlogos next 退出 0；frontmatter name 未改、description 300 字符；commit 36ae7d4 仅含两个约定文件、未 push；diff 对照提案详细设计第 9 节三项齐备且语义相符。两处措辞瑕疵不阻断、记入收口条目的文档终校：①已知局限第一条括注把 $HERDR_WORKSPACE_ID 并列为锚点来源（锚点只有 --pane 与 $HERDR_PANE_ID，前者仅供 tab 布局取工作区 id）；②yaml 新行 desc「覆盖 UT-S02/ST-S02 用例」略夸（ST-S02-04 为 manual）。回执署名重复一次（lint 仍通过），下次 ACK 说明勿自带署名 —— 监督(malp-dorname-skills-arch) 2026-12-09
