# 实现任务

## [delta] 规格变更

- [x] 产出 delta 文件到 `deltas/test/core-S02-test-cases.md` — 新增 S02「team.sh 拉起能力」测试用例规格（文件名按 `<module>-SXX-test-cases.md` 规范）：按角色模型透传与校验、手动清单模型拼接、附着当前窗口（分屏 / 标签页）、锚点解析与拒绝回落、attached 模式 stop 安全边界、owned 模式 stop 回归、项目级命名与净化、GOAL 复用、撞名检测与过期状态拒绝启动、失败回滚、端到端场景（含 1 条 `[manual]` 真 herdr 冒烟）；写明回归脚本 `scripts/test_team_launch.py` 的执行命令与 OpenLogos reporter 约定

### 说明（非 delta 任务，不设 checkbox）

merge 时同步校正 `logos/logos-project.yaml` 的 `scenario_counter.next_id`：存量计数器停在 1（S01 建档时未推进，属历史偏差），本次 S02 占号后直接置 3。其余代码工作（team.sh、回归脚本、SKILL.md、verify 预跑接线、MALP 实现引擎铺设）不在 plan 段规划。

## [code] 代码实现

（本段在 plan 段留空：本提案需要代码实现，但 `[code]` 切片由 merge 后的 `slice-planner` 基于已合并规格和真实 UT/ST ID 统一规划。此处仅保留 `[code]` 标题，勿提前填写切片项。）
