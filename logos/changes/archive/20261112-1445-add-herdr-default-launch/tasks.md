# 实现任务

## [code] 代码实现

- [x] team.sh 参数扩展 — --arch-cli / --exec-cli（支持逗号列表轮流分配执行 agent）/ --channel auto|herdr|tmux|manual（缺省 auto 降级链不变，显式指定失败即报错不静默降级）；启动输出首行明示当前信道
- [x] team.sh 拉起逻辑 — template_for <cli> 按 CLI 生成缺省启动模板（--cmd-template 显式时仍全局作用于 L2/L3，兼容不变）；start_herdr_agent / launch_tmux / launch_manual 按 per-agent CLI 启动（herdr 传 --kind 该 agent 的 cli）
  - 实现记录：模板生成落地为 build_cmd（bash 字面替换 {prompt} 占位）——顺带修正既有缺陷：原缺省模板经 printf 展开时格式串无 % 转换符会忽略参数，L2/L3 信道的上岗词实际未注入（herdr L1 走 prompt API 未暴露）；另按 seq/basename 先例把 usage 从 cat heredoc 改为 builtin echo（精简 PATH 下 cat 缺失导致 usage 退化 exit 127，回归 UT-TEAM-04 暴露）。UT 断言已覆盖两处修复（UT-TEAM-03 L2/L3 内联断言、UT-TEAM-04 exit 2 断言）
- [x] SKILL.md — 模式 architect 第 1 步补混合 CLI 与信道参数示例；脚本速查 team.sh 行更新；已知局限补 --cmd-template 与 per-agent CLI 差异化互斥说明

## [test] 回归验证

- [x] 回归验证（OpenLogos reporter 写入 test-results.jsonl）— UT-TEAM-01 缺省 auto：fake herdr running 时走 herdr 且 --kind 为缺省 claude；UT-TEAM-02 混合 CLI：--exec-cli codex 断言架构 --kind claude / 执行 --kind codex；--exec-cli claude,codex 断言执行按编号轮流；UT-TEAM-03 信道控制：--channel herdr 且 herdr 不可用报错退出不降级；--channel tmux 强制走 L2（TMUXBIN PATH 构造）；UT-TEAM-04 非法 --arch-cli/--exec-cli/--channel exit 2 + GOAL.md 落盘不受影响。先跑 lint_skills.py 防 jsonl 覆盖。
  - 实测记录（2026-11-09）：4/4 PASS（含 SKILL.md 更新后全量重跑）。排查记录：① 首轮 L3 断言 fail 根因是回归环境 PATH 含 /usr/bin 真实 tmux 致场景误走 L2（调试还误建了真 tmux 会话，已 kill 清理）——回归工具箱改为软链 bash/awk/date/dirname/grep/python3 纯净 PATH 后解决；② exit 127 根因是 EMPTYBIN 无 bash 及 usage 依赖 cat——前者补软链、后者修 team.sh（见上）。jsonl 历史 fail 由 verify 取最后一次结果语义覆盖。

## 实现顺序约定

team.sh → 回归 → SKILL.md → 全量回归重跑。
