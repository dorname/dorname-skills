# 变更提案：协议跨平台支持（Windows / macOS）与 npm 发布（add-cross-platform-npm）

> module: core | created: 2026-12-11

## 变更原因
2026-12-11 对协议做了跨平台验证。Windows 的结论来自宿主 Windows 上的真实运行（经 WSL 互联调用 Git Bash 5.2.37 与 Python 3.13.7），不是推测：

- **Windows 原生环境跑不起来**。现有回归在 Windows 上 S02 通过 1/29、S03 通过 3/27。逐项复现的缺口：`python3` 解析到微软商店占位桩，真解释器叫 `python` 或 `py -3`；Python 标准流编码是 GBK，`print('✓')` 直接崩溃、回执输出是乱码；Python 写文件自带 CRLF，`sync.sh` 只是在尾部追加却把整个文件的换行翻转；`ln -s` 返回成功但实际只做了拷贝，导致 worktree 隔离区里写的回执被 `enter` 覆盖、主树看不到，安装器则谎报链接安装成功且重跑即拒绝；Windows 上 `bash` 解析到 WSL 启动器而不是 Git Bash；没有 `fcntl`，账本写入没有互斥锁。
- **macOS 未见不兼容，但未在真机运行**。静态核查：协议脚本没有用到 bash 4 以上的特性，也没有用到 macOS 默认缺失的 GNU 工具；`lint.py` 依赖的 `fcntl` 在 macOS 存在。缺的是真实运行证据。
- **没有分发渠道**。仓库没有 npm 包、没有许可证，README 仍是初始内容；别人只能手动复制技能目录。

operator 据此决定补齐缺口并把协议发布到 npm，方便其他人下载，并拍板四项：许可证用 Apache-2.0；包名用 `@dorname/multiagent-loop-protocol`；仓库在 GitHub 公开托管，可以用 GitHub Actions 在三个平台上跑回归（macOS 的真机验证由此获得）；实现由 MALP 团队完成，`npm publish` 由 operator 执行。

## 最小实现论证

> S35/S09：本段**不进 canonical 必填章节**——缺段、未填、占位残留三者均不触发任何检查。
> 它是自律提示，作用在设计发生**之前**；事后的规模信号由 change-lint 的观测 warning 承担。

- 先检索既有机制：
  - `lint.py` 对缺失 `fcntl` 已有「警告并降级」的分支——在同一处补 Windows 的 `msvcrt` 锁即可，不另造锁。
  - `team.sh` 在 herdr 不可用时已落手动清单——Windows 上 herdr 缺席就走这条既有降级链。
  - `install.sh` 已有 `--mode copy` 与溯源标记——符号链接建不出来时自动落到它。
  - `sync.sh` 的注入段同步已按内容匹配——铺设脚本要做注入时直接调用它，不写第二份匹配逻辑。
  - 社区分发已有惯例：Vercel 的 `npx skills` 支持 npm 包附带技能，Agent Skills 开放规范定义了 `license` 与 `compatibility` 字段，各 agent 的个人技能目录也有公开对照表。全部沿用，不发明新的分发格式。
  - 修复手段都在宿主 Windows 上验证过可行：`python -X utf8` 得到 UTF-8，`msvcrt.locking` 可用，显式指定不转换换行即可保持 LF，Git Bash 会自动把 POSIX 路径参数转成 Windows 路径。
- 为什么不能更小：
  - 只在文档里写「Windows 请把 python3 换成 python」不够：agent 按注入段里的字面命令执行，权限白名单也按字面匹配，换了名字之后无人值守的 agent 会卡在确认屏上。给一条三平台一致的命令才是根治。
  - 只发 npm 不修运行层，等于把一个在 Windows 上跑不起来的包发出去。
  - `malp` 调度器与 `init.sh` 是让「执行协议命令」和「铺设协议资产」在三平台一致的最小改动；替代方案是让每个 agent 自行判断解释器名字和复制步骤。
- 本提案主动砍掉的：
  - 不做 PowerShell 原生支持。协议的 worktree、watch、ask 依赖 POSIX shell，Claude Code 官方也建议 Windows 装 Git for Windows；用 PowerShell 工具执行协议命令不在支持范围内。
  - 不把协议改写成纯 Python 或纯 Node。两套实现必然漂移，刚修完的注入段匹配就是例子；Node 命令行只做跨平台的安装、诊断与转发。
  - 不在 Windows 上给 worktree 另造无特权的账本共享机制。硬链接在原子替换后失效；指针文件会改变归档提交的落点，对直接读文件的 agent 也不透明。改为校验并明确失败，需要时由 operator 开启开发者模式。
  - 不做自动发布工作流。发布是人工确认点，由 operator 执行 `npm publish`。
  - 不适配 herdr 在 Windows 上的信道。文档说它已正式支持但「可用性比 Unix 窄」，`team.sh` 用到的命令面没有逐项确认；缺省落手动清单。
  - 不把其他 skill（如 ui-ux-pro-max）打进 npm 包。
  - 不移除旧的 `python3 agent-collab/scripts/lint.py …` 写法，保持兼容。

## 变更类型
代码级（能力增强与缺陷修复：协议脚本的跨平台运行层、统一入口与铺设脚本、npm 包与命令行、持续集成；不涉及需求、设计或接口变更）

## 变更范围
- 影响的需求文档：无（core 模块 skip 需求链路）
- 影响的功能规格：无
- 影响的业务场景：无既有场景编号；新增测试规格 `logos/resources/test/core-S04-test-cases.md`，并修订 `core-S03-test-cases.md` 的 1.4 节（协议脚本由 7 个增至 9 个）
- 影响的部署方案：无
- 影响的 API：无
- 影响的 DB 表：无
- 影响的编排测试：无
- 影响的 smoke 测试：无
- 受影响资产（协议脚本）：
  - `team.sh`、`sync.sh`、`permissions.sh`——解释器发现、标准流 UTF-8、换行保持；`team.sh` 另并入三处小瑕疵
  - `worktree.sh`——符号链接完整性校验，失败即回滚，`enter` 不覆盖
  - `install.sh`——链接建不出来时回退为拷贝，拷贝安装幂等
  - `lint.py`——UTF-8 标准流、换行保持、`msvcrt` 互斥锁
  - 新增 `malp`（统一入口，bash）与 `init.sh`（脚本化铺设）
- 受影响资产（模板）：`onboarding.md`（注入段升到新版本，上岗词改用统一入口）、`TASKS.md`（注释里的命令）、`injection-history.json`（登记当前版本）
- 受影响资产（npm 与文档）：仓库根新增 `package.json`、`bin/malpctl.js`、`scripts/pack-check.js`、`LICENSE`；`README.md` 重写；`SKILL.md` 大幅更新（元数据、安装方式、铺设方式、平台支持矩阵）
- 受影响资产（测试与配置）：新增 `scripts/test_xplat.py`；`lint_skills.py` 与既有两套回归做 UTF-8 处理；`logos/logos.config.json` 预跑命令追加第四段；`logos/logos-project.yaml` 推进场景号并补索引；`.gitattributes` 增加自有换行区块；新增 `.github/workflows/ci.yml`
- 其他资产——不改（`watch.sh`、`ask.sh` 已在 Windows 上实测可用；其余 skill 不动）

## 部署影响
- 是否需要部署：否
- 部署原因：skills 资产仓库（core 模块 deployment_required: false），git 提交与 npm 发布即交付
- 影响环境：无
- 是否涉及数据迁移：否
- 是否需要回滚预案：否（git revert 即回滚；npm 撤回受 registry 规则限制，发布版本号不可复用）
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
    reason: "不涉及数据存储与迁移。新增的安装溯源标记、技能目录副本都是本机静态文件；账本运行态文件的格式不变。"
  compatibility:
    status: none
    reason: "旧命令 python3 agent-collab/scripts/lint.py 继续有效；已铺设项目同步时旧注入块会自动升级到新版本，块内若有项目自定义内容则保留在新块之后；账本文件格式与协议版本 malp/v1 不变。"
  security_privacy:
    status: none
    reason: "npm 包只含协议技能目录、命令行、许可证与 README，打包前经机器检查不含本机绝对路径与疑似凭据；Windows 上的 Codex 沙箱有三种实现且隔离强度不同，文档如实说明 approval_policy=never 的前提。"
  public_release:
    status: required
    reason: "把协议公开发布到 npm 并把仓库公开在 GitHub，属于对外发布，须由 operator 拍板许可证、包名与托管方式。"
  external_commitment:
    status: none
    reason: "无对外接口承诺与第三方依赖；npm 包零运行时依赖。"
decisions:
  - id: C01
    category: release
    question: "公开发布用哪种许可证"
    choice: "Apache-2.0"
    reason: "仓库此前没有许可证，默认保留所有权利，别人下载了也不能合法使用与修改。"
    rejected: "MIT（更短，但缺少明确的专利授权条款）；暂不加许可证（公开发布失去意义）。"
    source: user
    decided_at: 2026-12-11
  - id: C02
    category: release
    question: "npm 包名"
    choice: "@dorname/multiagent-loop-protocol"
    reason: "归属 operator 自己的 npm 账号的作用域，不会被他人抢注或与别的包混淆。"
    rejected: "multiagent-loop-protocol（未占用，但属全局命名空间）；malp（已被他人占用，且该包自己占用了 malp 命令名）；malp-skills（与技能名不一致）。"
    source: user
    decided_at: 2026-12-11
  - id: C03
    category: release
    question: "仓库托管方式与 macOS 的验证途径"
    choice: "GitHub 公开仓库，用 GitHub Actions 在 Ubuntu、macOS、Windows 上跑回归"
    reason: "macOS 没有真机，持续集成是获得真实运行证据的唯一途径；公开仓库也让别人可以直接安装。"
    rejected: "私有仓库（npx skills 走不通）；自建 Git 服务（没有 macOS 构建机）。"
    source: user
    decided_at: 2026-12-11
  - id: C04
    category: acceptance
    question: "实现方式与发布执行人"
    choice: "MALP 团队实现，验收归档后由 operator 执行 npm publish"
    reason: "改动面大（协议脚本、Node 命令行、新测试、文档），适合团队并行；发布不可撤回，留在人手里。"
    rejected: "主会话实现（串行且占主会话）；授权 AI 发布（不可撤回的一步不由 AI 执行）。"
    source: user
    decided_at: 2026-12-11
unresolved: []
defaults:
  - "npm 命令行叫 malpctl；项目内的统一入口叫 agent-collab/scripts/malp（文件名，不与 npm 的全局命令冲突）"
  - "首个发布版本 0.1.0；版权署名写 git 用户名 dorname"
  - "解释器发现顺序 MALP_PYTHON → python3 → python → py -3，以真实执行为准"
  - "文本写入保留目标文件原有的换行风格，新建文件用 LF；仓库内协议文件由 .gitattributes 统一成 LF"
  - "Windows 上 worktree 不另造共享机制，建不出真符号链接就回滚并报错"
  - "malpctl 无参数时只打印帮助，不隐式安装"
```

## 变更概述
**一、跨平台运行层**：所有调用 Python 的协议脚本不再写死 `python3`，改为探测真实可执行的解释器；Python 入口强制 UTF-8 标准流；写文本文件保留原有换行风格，仓库内的协议文件由 `.gitattributes` 统一成 LF；`lint.py` 在没有 `fcntl` 的平台改用 `msvcrt` 加锁；`worktree.sh` 建链后校验真伪，建不出真符号链接就回滚并报错，`enter` 不再覆盖既有副本；`install.sh` 建不出链接时自动回退为带溯源标记的拷贝。

**二、统一入口与脚本化铺设**：新增 `malp`（Bash 调度器）作为三平台一致的协议命令入口，上岗词与注入段改用它；新增 `init.sh`，把原本靠 AI 逐步执行的铺设变成脚本，注入直接复用 `sync.sh`。注入段升到新版本，当前版本登记进历史版本表，已铺设项目同步时自动升级。

**三、npm 包与持续集成**：仓库成为 npm 包 `@dorname/multiagent-loop-protocol`，提供零依赖的 Node 命令行 `malpctl`，负责跨平台安装技能、卸载、环境诊断、转发铺设与同步；新增 Apache-2.0 许可证，重写 README；GitHub Actions 在 Ubuntu、macOS、Windows 上跑全部回归。

**四、并入的小瑕疵**：`team.sh` 的用法说明补全新参数、去掉一处冗余判定、异常提示区分原因；补一条让互斥规则有自己断言的用例。

## 详细设计

> 本节是 S04 用例与 `[code]` 切片的契约来源。

### 1. 平台支持等级

| 平台 | 等级 | 范围与限制 |
|---|---|---|
| Linux | 完整支持 | 已在本机验证 |
| WSL | 完整支持 | 已在本机验证 |
| macOS | 支持 | 静态核查通过；真实运行证据来自持续集成 |
| Windows 原生 + Git Bash | 有条件支持 | 账本、同步、安装、铺设、手动拉起可用；worktree 隔离区需要能创建原生符号链接；herdr 信道未验证，缺省落手动清单 |
| Windows 原生，无 Git for Windows | 不支持 | Claude Code 改用 PowerShell 工具，协议脚本依赖 POSIX shell |

前提：Git、Bash、Python 3.8 及以上；自动拉起团队另需 herdr 与受支持的 CLI（Claude Code、Codex、Gemini）。这张表写进 `SKILL.md` 的 `compatibility` 字段与「平台支持矩阵」章节。

### 2. 解释器发现

- 每个用到 Python 的脚本（`team.sh`、`sync.sh`、`permissions.sh`、`malp`）各放一份相同的发现函数，脚本保持自包含。四份必须逐字一致，由一条用例断言，防止各自演化。
- 顺序：环境变量 `MALP_PYTHON`（非空时只试它）→ `python3` → `python` → `py -3`。
- 探活：候选加 `-c "import sys"`，标准输入接空，退出码为 0 才算可用。微软商店的占位桩退出码非 0，自然被跳过。
- 结果拆成「可执行文件」与「可选前缀参数」保存，调用时展开；Bash 内嵌的 Python 一律按第 4 节的方式以 UTF-8 启动。
- 全部不可用：输出「未找到可执行的 Python 3（已尝试 …）——请安装 Python 3.8 及以上，或用 MALP_PYTHON 指定」，退出码 2；此前的步骤不产生任何副作用。
- 文档里凡出现 `python3 …` 的命令，旁边都给出统一入口的等价写法。

### 3. 统一入口 `malp`

| 子命令 | 行为 |
|---|---|
| `status`、`claim`、`ack`、`archive`、`answer`、`reclaim` | 转发 `lint.py` 的同名子命令 |
| `check [TASKS.md [result.md]]` | 转发 `lint.py` 的校验形态 |
| `lint …` | 参数原样透传给 `lint.py` |
| `ask`、`worktree`、`watch`、`team` | 转发同目录的同名脚本 |
| `--help` | 打印用法 |

- 定位同目录的脚本，不依赖当前目录；退出码与被转发命令一致；未知子命令打印用法并以 2 退出。
- 注入段与上岗词里的三处命令（查状态、认领、问询）改为 `bash agent-collab/scripts/malp …`，并新增一条：协议命令一律在 Bash 里执行（Windows 为 Git Bash），不要用 PowerShell。旧写法继续有效。
- 协议脚本清单由 7 个增至 9 个（加 `malp`、`init.sh`），`sync.sh` 与 `init.sh` 的复制清单同步。

### 4. 标准流编码

- 独立的 Python 脚本（`lint.py`、`lint_skills.py`、`openlogos_reporter.py`、各回归脚本）在入口把标准输出与标准错误重新配置为 UTF-8。
- Bash 内嵌的 Python 在调用时同时设环境变量 `PYTHONIOENCODING=utf-8` 并加 `-X utf8`。实测只加 `-X utf8` 不够：环境里显式设了 `PYTHONIOENCODING=gbk` 时标准流仍是 GBK。
- Python 读取子进程的文本输出时显式按 UTF-8 解码，不再用系统区域设置。
- 验收口径：把 `PYTHONIOENCODING` 设成 `gbk` 后，`lint.py status`、`sync.sh` 的结论输出与回归脚本仍输出合法的 UTF-8 字节，退出码不变。

### 5. 换行

- 仓库内：`.gitattributes` 在 OpenLogos 托管区块之后增加自有区块，把 `*.sh`、`*.py`、`bin/**`、协议技能目录、模板目录、`agent-collab/scripts/**`、`agent-collab/templates/**`、工作流文件统一为 LF。
- 协议写文本文件（账本、回执、答案、状态文件、注入段、`settings.json`、`config.toml`）时保留目标文件原有的换行风格；新建文件用 LF；文件里出现混合换行时按首个行尾的风格归一。
- 实现方式：读入时判定首个行尾，写出时不做换行转换。
- 多个写入方混用不会制造混合换行：账本是运行态文件，不进版本库，由铺设脚本从 LF 模板复制而来，之后 Bash 的追加写 LF、Python 保持 LF；指令文件可能被检出成 CRLF，但它只有 `sync.sh` 一个写入方。

### 6. worktree 的符号链接完整性

- `create`：建链后逐项校验「是符号链接」且指向主树。任一项不满足，就删除刚建的隔离区与分支，输出「当前环境无法创建符号链接，已回滚，未创建隔离区」与处置办法，退出码 1。处置办法二选一：Windows 开启「开发者模式」并在 Git Bash 里设 `MSYS=winsymlinks:nativestrict`；或不用隔离区，在主树内串行协作。
- `enter`：条目缺失或是断链才重建。条目存在但不是符号链接时不做任何改动，退出码 1，提示人工核对后删除该副本再重跑。
- 成功路径的输出不变。

### 7. 安装器的链接回退

- 链接模式建链后校验真伪。不是真链接，就删掉被拷贝的目录，改按拷贝模式安装，溯源标记里记下回退原因，并提示「当前环境无法创建符号链接，已改为拷贝安装；升级时重跑安装命令」。
- 拷贝安装幂等：目标与源逐文件一致则跳过；不一致则备份旧目录后重装。
- 自我保护：`install.sh` 发现自己位于一份已安装的技能副本内（脚本所在的技能根目录带溯源标记）时拒绝运行，提示用 `malpctl install` 升级，或到源仓库里运行。否则副本里的脚本会把链接指向刚被备份走的旧目录，把安装弄坏。

### 8. 账本互斥锁

- `lint.py` 的加锁顺序：有 `fcntl` 就用它；否则有 `msvcrt` 就用它锁住锁文件的首字节，拿不到锁时每 0.2 秒重试，最多等 120 秒，超时报错退出；两者都没有才警告并降级为无锁。
- 等待上限是有意的取舍：`fcntl` 是无限等待，这里改成 120 秒后报错，是为了让持锁方出问题时错误可见，而不是让 agent 永久挂起。临界区只是毫秒级的文件改写，120 秒远超正常需要。上限可用环境变量 `MALP_LOCK_WAIT`（秒）覆盖，仅供测试缩短等待。
- 加锁结构不变：由主流程的分发处统一加锁，临界区内不得调用任何会再次加锁的路径。`fcntl` 下重复加锁会立刻死锁、容易发现；`msvcrt` 下重复加锁表现为「拿不到锁而重试」，会被误报成等待超时，所以这条约束必须写进注释。
- 四个写账本的子命令（认领、回执、归档、改派）在两种锁下的行为一致，各有一条用例。
- 锁文件本身不读写内容。

### 9. 铺设脚本 `init.sh`

用法：`init.sh [项目目录] [--permissions] [--dry-run]`。

1. 新项目：复制模板目录与四件套账本，建空的问询目录，复制协议脚本并加可执行位。逐项「已存在则不覆盖」。
2. 忽略规则：普通项目在 `.gitignore` 追加四行反向规则，幂等。项目里有 `logos/logos.config.json`（OpenLogos 项目）时不改 `.gitignore`，因为该文件在 OpenLogos 下受保护。此时把四行原样打印出来，并说明三点：`openlogos ignore add` 不接受以 `!` 开头的反向规则，所以这四行要由 operator 在一个提案内或手动写入；写入位置必须在 `.gitignore` 里 OpenLogos 托管区块之外，托管区块会被重新渲染，写进去会被抹掉；在写进去之前协议可以用，但账本会显示为未跟踪文件，而且日后新增的协议脚本要用 `git add -f` 才能提交。输出的末尾把这一项列为「未完成，需 operator 处理」。
3. 指令文件：调用同目录的 `sync.sh` 完成注入与资产同步。OpenLogos 项目另在标记块之外追加主控协议声明，已有同标题则跳过。
4. 信道探测：herdr 可用报「herdr prompt 注入」，否则报手动模式。
5. 打印上岗指引：上岗词、直派示例、风险警告。
6. 带 `--permissions` 才调用 `permissions.sh`。缺省只打印这条命令，并注明需要 operator 同意。
7. 已铺设的项目：校验协议版本头。一致则转去执行 `sync.sh`；不一致则报错并列出冲突文件，不动任何账本。
8. `--dry-run` 只打印将做的事。

`SKILL.md` 的铺设模式改为「运行 `init.sh`，再核对输出里需要人工处理的项」。

### 10. 注入段升级与历史登记

- `onboarding.md` 第 1 节的注入段成为新版本：三处命令（查状态、认领、问询）改为统一入口，新增平台说明一条。第 2 到 4 节的上岗词同步改命令。
- 当前版本（9 条）按既有维护规则登记进 `injection-history.json`，来源提交写 `a0d3c03`（9 条版本的引入提交），与既有两条登记的写法一致；内容仍从该提交的 `onboarding.md` 提取，提取命令与结果写进实现记录。
- 效果：已铺设项目同步时，9 条的旧块命中历史版本并升级，块内若有项目自定义内容则保留在新块之后。「9 条的前 7 条加项目自定义条目」的形态仍然对不上任何版本，继续判需人工处理。

### 11. 权限白名单

- `permissions.sh` 的常量集由 12 条增至 14 条，新增统一入口的两种路径写法。既有条目保留。
- 输出文案补一句：Windows 上须用 Bash 工具（Git Bash）执行协议命令。

### 12. npm 包与命令行 `malpctl`

- 仓库根新增 `package.json`：包名 `@dorname/multiagent-loop-protocol`，版本 `0.1.0`，许可证 Apache-2.0；`files` 只列命令行目录、协议技能目录、许可证与 README；`engines.node` 为 18 及以上。`npx skills` 的随包技能声明在实现时以官方文档核实字段约定后再加；核实不到就不加，并在 README 写明经 GitHub 安装的方式。
- `bin/malpctl.js`（Node，零依赖）：
  - `install [--agent …|--all] [--force] [--dry-run]`：把包内技能拷贝到各 agent 的个人技能目录，并写入溯源标记（包名、版本、安装时间、文件哈希清单）。目标与取值：`claude-code`、`codex` 与 `agents`（同一目录）、`gemini-cli`、`cursor`、`opencode`。缺省按本机已有的目录推断。目标目录已存在但没有溯源标记时拒绝，带 `--force` 才先整体备份再覆盖。同版本且文件一致则跳过。拷贝不改变字节与可执行位。
  - `uninstall [--agent …]`：只删除带溯源标记的目录。
  - `doctor`：只读诊断。输出平台与支持等级、Node 版本、Git 与各 CLI 是否可用、Bash 的解析结果（Windows 上不是 Git Bash 时给出设置建议）、逐个真实执行的 Python 探活（标出占位桩）、各技能目录的安装状态。恒以 0 退出。
  - `init`、`sync`：转发给包内的 `init.sh`、`sync.sh`。Bash 的定位顺序：`MALP_BASH` → `CLAUDE_CODE_GIT_BASH_PATH` → `EXEPATH` → 由 PATH 上的 Git 推导 → 常见安装位置，并排除 WSL 启动器。找不到时退出码 1 并给出指引。
  - `version`、`help`；无参数只打印帮助。
- 两个安装渠道的关系：`malpctl install` 与技能目录里的 `install.sh` 写的溯源标记格式不同，互不认领对方的安装。目标目录里有对方的标记时，卸载与安装都拒绝，并提示「这是另一渠道装的，切换渠道请先在原渠道卸载再重装」。带 `--force` 覆盖之前先把对方的标记如实报出来，再整体备份。这条规则同时写进 `SKILL.md` 的注意事项。
- `scripts/pack-check.js`（`npm run pack:check`）：取打包清单，断言只含白名单路径、全部为 LF、脚本与命令行保留可执行位、`SKILL.md` 元数据符合 Agent Skills 规范、不含本机绝对路径与疑似凭据。另加三条不依赖 npm 隐式规则的断言：`bin` 映射的目标文件存在且可执行；清单实际覆盖命令行文件与 `LICENSE`；包内协议脚本目录完整（9 个脚本与全部模板）。带 `--self-test`，在临时副本里逐个制造违规，断言每一种都被查出来。
- 发布步骤写进 README，由 operator 执行：`npm run pack:check` → 打 tag → `npm publish --access public --dry-run` → `npm publish --access public`。README 同时写明：经 npm 渠道安装的副本，升级走 `malpctl install` 或经 GitHub，不要运行副本里的 `install.sh`。

### 13. 持续集成

- `.github/workflows/ci.yml`：矩阵为 `ubuntu-latest`、`macos-latest`、`windows-latest`。Windows 步骤用 Git Bash。四个预跑脚本逐个执行，任一失败即红。
- 持续集成改写的验收结果文件不提交。

### 14. 文档与许可证

- `LICENSE`：Apache-2.0 全文，版权行写 `Copyright 2026 dorname`。
- `README.md`：重写为面向公众的说明，包括是什么、三种安装方式、平台支持矩阵、快速开始、开发与测试、许可证。中文为主，文首加英文速览。
- `SKILL.md`：元数据增加 `license`、`compatibility`、`metadata`；安装方式、铺设方式、统一入口、诊断命令、平台支持矩阵、Windows 注意事项、已知局限。
- `logos/logos.config.json`：预跑命令追加第四段 `python3 scripts/test_xplat.py`。

### 15. 并入的小瑕疵

- `team.sh` 的用法说明补全模型、承载位置、锚点、命名前缀各参数，并注明目标可省略。
- `--exec-model` 空项判定去掉冗余分支，行为不变。
- 回滚与停止路径的异常提示区分「状态文件无法解析」与其他异常。
- 补一条用例：锚点已给且显式指定手动信道时以 2 退出，让承载位置与信道的互斥规则有自己的断言。这条用例的被测对象是 `team.sh`，归入 S04 的理由是本提案统一收口新增用例，不为此修订 S02 规格。

### 16. 验收证据

- Linux：`openlogos verify`，四段预跑全绿。
- Windows：由 operator 侧的主会话经 WSL 互联调用 Git Bash 来执行，机制与验证时相同，在宿主 Windows 的临时目录里放仓库副本，用真正的解释器跑四套回归。交付汇报之前若没取得，就如实标注「Windows 证据未取得」，由主会话补跑后再更新汇报，不拿静态推断充数。
- macOS：持续集成在 macOS 上的首次运行结果。它要等 operator 推送之后才能取得，交付汇报里如实标注是否已取得。
- 人工用例：Windows 上真实 herdr 信道的冒烟。不承诺通过，只要求如实记录。
