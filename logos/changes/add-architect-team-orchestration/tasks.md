# 实现任务

## [code] 代码实现

- [x] team.sh 新增 — start（GOAL.md 落盘 + 信道降级链 L1 herdr[专用 workspace + agent start + 就绪轮询 + trust 自动处理 + prompt 注入] → L2 tmux → L3 手动清单）/ stop（herdr workspace / tmux 会话清理 + watch stop）；--cmd-template 仅作用于 L2/L3
- [x] templates/GOAL.md 新增 — operator 目标落盘模板（目标/约束/时间戳）
- [x] lint.py 里程碑字段 — `- 里程碑: M<N>` 可选语法校验；status 按里程碑分组 + 全图完成度（已归档/总数、各里程碑 x/y）
- [x] templates/onboarding.md — 架构师上岗词模板（规划三律/编排/收官/降级纪律）
- [x] templates/TASKS.md — 可选里程碑字段说明
- [x] SKILL.md — 模式 architect 章节、R10 编排规则、协议速览与脚本速查更新、已知局限更新（tmux 依赖与降级）

## [test] 回归验证

- [x] 回归验证（OpenLogos reporter 写入 test-results.jsonl）— UT-ARCH-11 里程碑字段校验与 status 分组/完成度；UT-ARCH-12 team.sh 信道降级链（herdr 优先 fake 冒烟 / 无 tmux 降级清单 / GOAL.md 落盘）；UT-ARCH-13 全流程模拟（拆图→按依赖顺序归档→完成度 100%）；先跑 lint_skills.py 防 jsonl 覆盖。herdr L1 真链路另行真实验证（真实 claude 拉起→working→stop 清理）

## 实现顺序约定

GOAL.md 模板 → team.sh → lint.py 里程碑/status → onboarding/TASKS 模板 → SKILL.md → 回归。
