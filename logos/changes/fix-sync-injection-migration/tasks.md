# 实现任务

## [delta] 规格变更

- [x] 产出 delta 文件到 `deltas/test/core-S03-test-cases.md` — 新增 S03「sync.sh 注入段同步」测试用例规格（文件名按 `<module>-SXX-test-cases.md` 规范）：无标记追加、纯幂等、已是最新但块内有非标准内容（不写、提示行号、退出码 0）、三种历史铺设形态的升级（历史版本无标记段后接二级标题、后接一级标题加导语、标记块内混有自定义行）、段内夹自定义内容的升级与保留、段外孤立结束标记、多个候选完全命中、标准条文被改写、多个起始标记、混合结果与退出码 3、`--dry-run` 零落盘、资产同步与注入段同步解耦、历史版本登记表缺失或损坏、多指令文件各自独立判定、共享 runner 自身行为，以及端到端与幂等重跑场景；写明回归脚本 `scripts/test_sync_injection.py` 的执行命令与共享 reporter 约定

### 说明（非 delta 任务，不设 checkbox）

merge 时同步校正 `logos/logos-project.yaml` 的 `scenario_counter.next_id`（S03 占号后置 4）。其余代码工作（`sync.sh`、历史版本登记表、回归脚本、共享 reporter、SKILL.md、verify 预跑接线）不在 plan 段规划。

## [code] 代码实现

（本段在 plan 段留空：本提案需要代码实现，但 `[code]` 切片由 merge 后的 `slice-planner` 基于已合并规格和真实 UT/ST ID 统一规划。此处仅保留 `[code]` 标题，勿提前填写切片项。）
