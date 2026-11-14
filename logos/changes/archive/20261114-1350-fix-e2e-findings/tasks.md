# 实现任务

## [code] 代码实现

- [x] team.sh 模板探测修复 — find_templates 探测链头部插入 $COLLAB/templates（项目内模板目录优先；MALP_TEMPLATES 与向上探测保留作回退）
- [x] team.sh --layout tab|split — 缺省 tab 行为不变；split：herdr 用 pane split --direction down --ratio 0.5 --cwd 在 root 窗口纵向分屏（弃 tab create）；手动清单不适用 split 维持逐条命令
- [x] team.sh 移除 tmux 信道 — 删 launch_tmux 函数与全部 tmux 引用；降级链 auto 变两跳 herdr → 手动清单；--channel 取值改 auto|herdr|manual（tmux 值 exit 2）；--cmd-template 语义简化为仅手动清单
- [x] watch.sh 移除 tmux 探测 — 删 malp-sup-* 会话探测与 tmux send-keys 信道；唤醒链两态：显式 --notify-cmd 模板 > 纯日志
- [x] permissions.sh 白名单补全 — worktree.sh 4 条 glob（相对/绝对路径）入常量集（8→12 条）；install.sh 仍不入集（operator 交互场景）
- [x] permissions.sh codex 策略 — approval_policy 默认改 "never"（sandbox workspace-write 兜底）；新增 --codex-policy on-request|never（缺省 never）显式回退；写入输出风险明示；用户自配跳过不覆盖不变
- [x] SKILL.md — init 第 2 步（复制整个 templates/ → agent-collab/templates/）+ 第 4 步（gitignore 补 !agent-collab/templates/）+ 第 6 步信道探测去 tmux；模式 architect 补 --layout split 示例与两跳降级链；脚本速查 team.sh/permissions.sh/watch.sh 行更新；已知局限更新（tmux 移除、MALP_TEMPLATES 改述回退通道、codex never 风险说明）

## [test] 回归验证

- [x] 回归验证（OpenLogos reporter 写入 test-results.jsonl）— UT-FIX-01：fake 项目带 agent-collab/templates/onboarding.md，无 MALP_TEMPLATES 时 team.sh start --channel manual 提取到上岗词；UT-FIX-02：白名单 12 条含 worktree.sh 四变体 + codex 默认 never + --codex-policy on-request 回退 + 用户自配跳过；UT-FIX-03：--layout split 的 fake herdr 调用序列（pane split --direction down ×N、无 tab create）+ 缺省 tab 序列不变；UT-FIX-04：tmux 移除断言（--channel tmux exit 2、无 herdr 环境直接落手动清单、watch.sh 源码无 tmux 调用）+ lint_skills.py 通过。先跑 lint_skills.py 防 jsonl 覆盖。

## 实现顺序约定

team.sh（探测 + layout + tmux 移除）→ watch.sh（tmux 移除）→ permissions.sh（白名单 + 策略）→ 回归 → SKILL.md → 全量回归重跑。
