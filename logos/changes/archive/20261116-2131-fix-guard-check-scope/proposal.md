# 变更提案：guard-check 拦截范围修复（项目外放行 + 目标解析 + stderr 透出）

## 变更原因

待办清单第 ③ 项（malp-followup-todos）。guard-check 在无 guard 状态下的拦截范围超出项目源码，演练与会话中持续累积实证：拦 `/tmp` 清理（rm/cp）、拦 Claude memory 目录（`/root/.claude/projects/...`）的 Write/Edit、拦 `python3 -` heredoc 写项目外文件——每次都迫使 AI 绕道（`python3 -c` 单行等），既降低效率也削弱了拦截的公信力（真该拦的和不该拦的长一个样）。读源码定位四个根因（见「变更概述」）。原则：OpenLogos 变更管理只管辖**项目内**资产；项目外路径（/tmp、/root、HOME 其他目录）不属其管辖范围。

## 变更类型

代码级修复（OpenLogos hook 工具脚本；无 API / DB / 部署面）

## 变更范围

- 影响的需求文档：无
- 影响的功能规格：无
- 影响的业务场景：无新场景编号
- 影响的部署方案：无
- 影响的 API：无
- 影响的 DB 表：无
- 影响的编排测试：无
- 影响的 smoke 测试：无
- 修改代码：`.claude/openlogos/bin/guard-check`（单文件；该路径在自身白名单前缀 `.claude/` 内）

## 部署影响

- 是否需要部署：否
- 部署原因：本地 hook 脚本，改完即生效
- 影响环境：无
- 是否涉及数据迁移：否
- 是否需要回滚预案：否（git revert 即回滚）
- 是否需要 smoke：否

## 变更概述

四个根因四条修复，外加两处一致性收口（均在 `.claude/openlogos/bin/guard-check` 单文件内）：

1. **项目外路径放行（Edit/Write）**：relpath 以 `../` 开头（即目标在项目外，含 /tmp、/root、HOME 其他目录）→ 放行。OpenLogos 变更管理不管辖项目外文件。修复 memory 目录与任意项目外编辑被拦。
2. **Bash 写模式目标解析**：WRITE_PATTERNS 命中后不再只看重定向目标——按命令语义提取全部写入目标（`rm`/`mkdir`/`touch`/`chmod`/`chown`：所有非 flag 参数；`cp`/`mv`/`ln`：最后参数；`>`/`>>`/`tee`/`sed -i`：各自的目标 token），**全部目标均在项目外 → 放行**；任一目标在项目内且非白名单 → 拦；提取不到目标 → 保守拦。修复 /tmp 清理被拦，同时保持 `rm src/x`、`cp /tmp/a src/b` 等项目内写仍被拦。
3. **解释器命令信任级一致化**：`python3 -`/`python3` 的 stdin heredoc（`<<`）与既有 SAFE 的 `python3 -c` 同级放行（现状 `-c` 已是放行状态，heredoc 被误拦只是不一致）；node `-e/-p` 同理覆盖 heredoc 变体。
4. **block 消息走 stderr**：`block()` 改为把人类可读理由写 stderr（exit 2 语义下 Claude Code 展示 stderr），修复「No stderr output」导致拦截原因不透明的问题；stdout JSON 保留。
5. **一致性收口 A**：`ln` 显式加入 WRITE_PATTERNS（目标=最后参数，项目外放行规则同上）。
6. **一致性收口 B**：SAFE 前缀放行仅对**单命令**生效——命令含 `&&`/`;`/`||` 复合时先拆分，任一子命令命中 WRITE_PATTERNS 即进入目标解析流程（修复现状 `cd x && rm y` 因 `^cd ` 整条放行的漏洞；子命令全部安全模式才整条放行）。

不改变的部分：launched + 无 guard 才启用拦截；guard 文件存在即全放行；白名单路径前缀集不变；非 Bash/Edit/Write 工具恒放行。

回归以「/tmp 最小骨架项目（launched + 无 guard）直接管道喂 JSON」方式测试 hook 本体，不动真实 guard 文件。
