# 变更提案：fix-three-platform-ci

> module: core | created: 2026-12-13

## 变更原因
2026-12-13 推送 `add-cross-platform-npm` 验收结果后，GitHub Actions run `49060107067` 的三平台矩阵中 Ubuntu 通过、macOS 与 Windows 失败，阻断 npm 发布。

- macOS 的系统 Bash 3.2 把 `$CHANNEL（`、`$ARCH_CLI）` 等变量名后紧邻非 ASCII 字符的展开误解析为变量名的一部分，报 `unbound variable`；同类写法还存在于 `sync.sh`、`install.sh`、`watch.sh`、`worktree.sh`、`team.sh` 等协议脚本。
- Windows CI 的 Git 安装在含空格的 `C:\Program Files\Git` 下，测试生成的 herdr/python 包装脚本直接使用该路径作 shebang，导致 UT-S04-09、UT-S04-11 的桩预检失败。
- Windows 原生 Node `spawnSync` 不按 Git Bash 的无扩展名脚本规则解析命令，UT-S04-39 的 python 桩未被 doctor 采用；UT-S04-40 又未隔离系统级 Git 安装兜底，使预期“无 Bash”的负向场景执行了真实 `init.sh`。

本变更只修复上述已复现的跨平台实现与测试夹具缺陷，不改变 MALP 协议行为、npm 包公开命令或发布版本。

## 最小实现论证

> S35/S09：本段**不进 canonical 必填章节**——缺段、未填、占位残留三者均不触发任何检查。
> 它是自律提示，作用在设计发生**之前**；事后的规模信号由 change-lint 的观测 warning 承担。

- 先检索既有机制：复用现有 `${VAR}` Shell 展开语法消除 Bash 3.2 歧义，不引入新的字符串输出层；复用 Git Bash 必带的 `/bin/sh` 执行测试包装脚本，避免含空格的 Bash 绝对路径进入 shebang；复用 `probeCmd` 作为 doctor 的唯一探活入口，仅在 Windows 增加 `.cmd` 的显式 `cmd.exe /d /s /c` 调用适配；复用 `locateBash` 的顺序查找与 `usable()` 过滤，仅把硬编码常见安装目录改为可由 `ProgramFiles` / `ProgramFiles(x86)` 环境变量隔离推导。测试继续复用现有 S02/S04 runner、临时目录夹具和 OpenLogos reporter。
- 为什么不能更小：macOS 与 Windows 是独立根因，只修任一平台仍不能恢复三平台 CI；Windows 的四条失败分别涉及包装解释器、`.cmd` 探活和系统 Git 隔离，缺一会保留红灯或让测试依赖 CI 机器状态。显式 `MALP_BASH` 当前按详细设计只是优先候选而非“一票否决”，因此不能靠改优先级掩盖夹具未隔离的问题。
- 本提案主动砍掉的：不重写 Shell 输出或引入 Shell 框架；不把 doctor 改成 Shell 脚本；不删除正常 Windows 机器的 Git 安装目录兜底；不改变 `MALP_BASH` 的既有查找契约；不新增 CI 工作流或平台矩阵；不在本提案中执行 npm 发布、版本升级或人工 herdr 冒烟。

## 变更类型
代码级（不改变用户可观察的协议语义、公开 CLI 参数、测试用例集合或部署拓扑，只修复三平台兼容实现及其测试夹具）

## 变更范围
- 影响的需求文档：无；S02、S04 的目标与验收条件不变。
- 影响的功能规格：无；不改变 team.sh、malpctl init/sync/doctor 的公开契约。
- 影响的业务场景：S02（team.sh 拉起能力）、S04（跨平台运行层与 npm 分发）的既有实现，无新增或修改场景文档。
- 影响的 API：无。
- 影响的 DB 表：无。
- 影响的编排测试：无。
- 影响的测试规格：无；复用 `logos/resources/test/core-S02-test-cases.md` 与 `logos/resources/test/core-S04-test-cases.md` 中现有用例。
- 影响的代码：`skills/multiagent-loop-protocol/scripts/` 中含“变量名后紧邻非 ASCII 字符”展开的 Shell 脚本，以及经既有同步机制更新的 `agent-collab/scripts/` 对应副本；`bin/malpctl.js` 的 `locateBash()` 与 `probeCmd()`；`scripts/test_xplat.py` 的包装桩、UT-S04-39、UT-S04-40 夹具。
- 验收证据：四套本地回归与 lint、三平台 GitHub Actions run、最终 `openlogos verify`；测试仍写入既有 `logos/resources/verify/test-results.jsonl`，不新增 reporter。

## 部署影响
- 是否需要部署：否
- 部署原因：仅修改仓库内技能脚本、CLI 源码和测试夹具；三平台 CI 属于验收证据，不是目标环境部署。
- 影响环境：无
- 是否涉及数据迁移：否
- 是否需要回滚预案：否
- 是否需要 smoke：否

## UI/UX 变更声明

```yaml
ui_impact: false            # 本次是否触及界面（GUI 项目才有意义）
design_system_mode: generated   # generated | fallback（fallback 时须填 design_system_fallback_reason）
design_system_fallback_reason: ""
pages: []                   # 每项 {id, prototype: core-NN-<slug>.html, description}
```

## 决策澄清

```yaml
schema: openlogos/clarification@1
mode: adaptive
status: complete
impacts:
  data:
    status: none
    reason: 仅修改脚本、CLI 探活与临时目录测试夹具，不迁移或改写业务数据。
  compatibility:
    status: none
    reason: 保持既有命令、参数、查找顺序与输出语义；修复是恢复已声明的三平台兼容行为。
  security_privacy:
    status: none
    reason: 不新增网络访问、凭据处理、权限提升或外发数据；doctor 仍为只读诊断。
  public_release:
    status: none
    reason: 本提案只恢复发布前 CI；npm 发布与版本决定不在范围内，沿用独立发布授权。
  external_commitment:
    status: none
    reason: 不新增服务承诺、外部集成、版本或依赖承诺。
decisions: []
unresolved: []
defaults:
  - id: D01
    category: product
    choice: 采用最小兼容修复并复用现有测试 ID，不扩展协议功能。
    reason: 三处根因均可由现有实现和测试机制局部修正。
    source: repository_fact
  - id: D02
    category: acceptance
    choice: 以现有自动回归、三平台 CI 全绿及 final verify 作为完成证据。
    reason: 与 S02/S04 已合并验收口径一致；人工 herdr 与 npm 演练不由本提案伪造或替代。
    source: policy
```

## 变更概述
将协议 Shell 脚本中变量名后紧邻中文全角标点等非 ASCII 字符的 `$VAR` 统一改为语义等价的 `${VAR}`，并同步仓库内对应副本，消除 macOS Bash 3.2 的误解析。修改 `scripts/test_xplat.py` 的包装桩，使 Windows 下使用 Git Bash 自带的 `/bin/sh`，不再把含空格的 Git 安装路径写进 shebang。

在 `bin/malpctl.js` 中让 doctor 的 Windows 探活显式支持 `.cmd`，并从 `ProgramFiles` 环境变量推导常见 Git 安装目录；相应补齐 python `.cmd` 测试桩及 UT-S04-40 的系统 Git 隔离。保持 `MALP_BASH` 等既有定位优先级、正常机器兜底能力与 doctor 只读性质不变。

完成后先跑本地全量回归，再经三平台 GitHub Actions 验证 macOS 与 Windows 红灯消失，最后执行 final verify。CI 未全绿前不发布 npm。

## 复用测试 ID
- UT-S02-01 — macOS CI 上以 herdr 信道覆盖 team.sh 启动及 `$CHANNEL` 展开回归。
- ST-S02-01 — macOS CI 上覆盖架构师拉起与 `$ARCH_CLI` 等输出路径。
- UT-S04-02 — 回归 team.sh、sync.sh、permissions.sh、malp 的解释器与 Shell 兼容行为。
- UT-S04-09 — Windows 含空格 Git 路径下 herdr 包装桩与子进程 UTF-8 解码。
- UT-S04-11 — Windows 包装桩下新建文件保持 LF。
- UT-S04-39 — Windows `.cmd` python 桩的 doctor 探活与只读诊断。
- UT-S04-40 — Windows 系统 Git 安装目录被隔离时的 init/sync 转发与负向定位。
- UT-S04-44 — 三平台 CI 工作流持续提供 Ubuntu、macOS、Windows 验收证据。
