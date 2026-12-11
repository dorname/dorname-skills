# 实现任务

## [delta] 规格变更

- [x] 产出 delta 文件到 `deltas/test/core-S04-test-cases.md` — 新增 S04「跨平台运行层与 npm 分发」测试用例规格（文件名按 `<module>-SXX-test-cases.md` 规范）：解释器发现（对内嵌发现函数的四个脚本逐个设用例：`python3` 为占位桩时跳过、`MALP_PYTHON` 显式指定钉死、全链不可用以 2 退出且无副作用；四份函数逐字一致）、标准流 UTF-8 与子进程解码、换行保持（指令文件、账本、新建文件、`.gitattributes` 规则）、worktree 符号链接完整性（失败即回滚、`enter` 不覆盖、正常路径回归）、安装器链接回退为拷贝、账本互斥锁（`msvcrt` 路径与四个写账本子命令）、统一入口 `malp` 的转发、`init.sh` 铺设（新项目、OpenLogos 项目、已铺设项目且版本头一致与不一致、`--dry-run`、不带 `--permissions` 时不写权限）、权限白名单、注入段升级与历史登记、两个安装渠道互不认领、`malpctl` 命令行（安装、卸载、诊断、转发）、打包检查、持续集成工作流、并入的小瑕疵，以及三平台一致性与人工冒烟场景
- [x] 产出 delta 文件到 `deltas/test/core-S03-test-cases.md` — 修订 1.4 节：协议脚本由 7 个增至 9 个（新增 `malp` 与 `init.sh`），UT-S03-19 的预期随之更新

### 说明（非 delta 任务，不设 checkbox）

merge 时同步校正 `logos/logos-project.yaml` 的 `scenario_counter.next_id`（S04 占号后置 5）。其余代码工作（协议脚本、模板、npm 包与命令行、测试、文档、许可证、CI）不在 plan 段规划。

## [code] 代码实现

（本段在 plan 段留空：本提案需要代码实现，但 `[code]` 切片由 merge 后的 `slice-planner` 基于已合并规格和真实 UT/ST ID 统一规划。此处仅保留 `[code]` 标题，勿提前填写切片项。）
