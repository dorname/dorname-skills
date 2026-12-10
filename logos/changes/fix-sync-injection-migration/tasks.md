# 实现任务

## [delta] 规格变更

- [x] 产出 delta 文件到 `deltas/test/core-S03-test-cases.md` — 新增 S03「sync.sh 注入段同步」测试用例规格（文件名按 `<module>-SXX-test-cases.md` 规范）：无标记追加、纯幂等、已是最新但块内有非标准内容（不写、提示行号、退出码 0）、三种历史铺设形态的升级（历史版本无标记段后接二级标题、后接一级标题加导语、标记块内混有自定义行）、段内夹自定义内容的升级与保留、段外孤立结束标记、多个候选完全命中、标准条文被改写、多个起始标记、混合结果与退出码 3、`--dry-run` 零落盘、资产同步与注入段同步解耦、历史版本登记表缺失或损坏、多指令文件各自独立判定、共享 runner 自身行为，以及端到端与幂等重跑场景；写明回归脚本 `scripts/test_sync_injection.py` 的执行命令与共享 reporter 约定

### 说明（非 delta 任务，不设 checkbox）

merge 时同步校正 `logos/logos-project.yaml` 的 `scenario_counter.next_id`（S03 占号后置 4）。其余代码工作（`sync.sh`、历史版本登记表、回归脚本、共享 reporter、SKILL.md、verify 预跑接线）不在 plan 段规划。

## [code] 代码实现

- [x] 单切片：修复 sync.sh 注入段同步丢内容——注入段同步改为与已知版本逐行匹配（段区域按纯机械规则定位；候选为当前注入段与 templates/injection-history.json 登记的历史版本；贪心最左取唯一命中行号集合；恰好一个候选完全命中才处理；升级只删命中行、起止标记行与命中行之间的纯空行，其余行原样保留；未识别、多候选、多起始标记一律不写并报诊断；已是最新但块内有非标准行只提示），新增退出码 3（需人工处理时脚本与模板仍照常同步），dry-run 清单按常规文件计数；新增历史版本登记表 templates/injection-history.json（内容由 git 历史提取生成并记录来源提交）；抽出共享 runner 与 reporter scripts/openlogos_reporter.py（test_team_launch.py 改为引用，S02 行为不变）；新增回归 scripts/test_sync_injection.py（字节比较断言）；verify 预跑命令追加新脚本；同步 SKILL.md 与资源索引，同步 UT/ST + reporter（覆盖 UT-S03-01、UT-S03-02、UT-S03-03、UT-S03-04、UT-S03-05、UT-S03-06、UT-S03-07、UT-S03-08、UT-S03-09、UT-S03-10、UT-S03-11、UT-S03-12、UT-S03-13、UT-S03-14、UT-S03-15、UT-S03-16、UT-S03-17、UT-S03-18、UT-S03-19、UT-S03-20、UT-S03-21、UT-S03-22、UT-S03-23、UT-S03-24、ST-S03-01、ST-S03-02、ST-S03-03；ST-S03-04 为 [manual] 真实项目冒烟，不计入 verify）。删后续自检：六维评分 9 分（影响范围 2、行为复杂度 2、契约变化 1、测试规模 2、风险等级 1、不确定性 1）达大任务；可拆出的两片是「共享 runner 抽取」与「sync.sh 修复」，但两片共用同一个回归脚本与同一条预跑命令，任何一片单独做完都要重排预跑命令才能通过切片检查点，故显式单片——共享 runner 的行为由其自身用例（UT-S03-23、UT-S03-24）与 S02 的 29 条回归共同守护。