# MALP 设计文档 — 架构图 / 系统处理流程图 / 时序图

> 协议：多智能体循环协议（MALP，Multi-Agent Loop Protocol）`protocol: malp/v1`
>
> 设计输入：本目录 `proposal.md`（需求决策记录 1-9）。本文件是可视化设计基线，
> 供用户角色易用性审计与架构师角色优化迭代。
>
> 修订：r1（2026-10-30）——按第 1 轮审计裁决修订（B1/M1-M8/m1-m5）；r2（2026-10-30）——按第 2 轮审计裁决修订·收敛轮（R2-1/R2-m1~m8，见 `reviews/round2-*.md`）。

## 1. 架构图（组件视图）

三层角色 + 目标项目内两组资产（协议运行态 `agent-collab/`、git 交付物），全部信道 = 文件 + git + CLI。**herdr 等具体工具非 MALP 组成部分**，仅为示例环境的可选增强：协议不绑定任何具体 agent 工具。

```mermaid
graph TB
    subgraph H["人类"]
        OP["operator<br/>宏观指令 · 终审 · 审批 · 可直派条目<br/>（权限动作专属，agent 不得代按）"]
    end

    subgraph SL["监督层：强模型 agent（如 Claude Code）"]
        SUP["监督 agent（supervisor）<br/>计划 · 派单 · 唤醒确认 · 独立复验 · 裁决 · 归档"]
    end

    subgraph EL["执行层：执行型 agent（如 Codex / Claude / Gemini，可多个）"]
        EXE["执行 agent（executor）<br/>认领 CLAIM · 执行 · 交付 · ACK 回执"]
    end

    subgraph PA["目标项目 · agent-collab/（反向 ignore：全部忽略，显式豁免 ARCHIVE.md 与 scripts/）"]
        TASKS["TASKS.md<br/>协作任务清单（进行中单区，<br/>唯一权威协调账本）"]
        ARCHIVE["ARCHIVE.md<br/>归档历史（append-only，进 git）"]
        OWNERS["OWNERS.md<br/>主审登记（谁主审哪个范围）"]
        NOTIFY["NOTIFY.md<br/>唤醒通知（只放指针不承载内容）"]
        QA["questions/ · answers/<br/>问询信箱"]
        SCR["scripts/<br/>lint.py（校验+ack/claim/archive 代落）· ask.sh<br/>watch.sh（start/stop）· worktree.sh"]
    end

    subgraph REPO["目标项目 · git 仓库（进版本控制）"]
        INJ["AGENTS.md 及各 CLI 等价指令文件<br/>（CLAUDE.md / GEMINI.md 等）"]
        GIT["commits + result.md<br/>（交付物）"]
    end

    OP -- "需求 / 授权 / 终审 / 直派条目" --> SUP
    SUP -- "唤醒：L1 agent prompt 注入（如 herdr，若存在）<br/>L2 tmux send-keys（会话 malp-exec-*）<br/>L3 手动模式（NOTIFY.md 指针 + 人工拉起）" --> EXE
    SUP -- "追加编号条目 · 审查结论" --> TASKS
    SUP -- "复验通过后归档条目<br/>（append + malp-archive commit）" --> ARCHIVE
    SUP -- "登记主审域" --> OWNERS
    SUP -- "独立复验 · 代推（需 operator 授权）" --> GIT
    EXE -- "CLAIM 认领 / ACK 回执<br/>（done/wontdo/blocked，经 lint.py 代落）" --> TASKS
    EXE -- "commit + result.md（六字段）" --> GIT
    EXE -- "ask.sh 写问题（tried 必填）" --> QA
    SUP -- "读问题 · 写答复（90s 内）" --> QA
    EXE -. "读协议上岗（含上岗心跳行）" .-> INJ
    SUP -. "使用" .-> SCR
    EXE -. "使用" .-> SCR
```

## 2. 系统处理流程图

### 2.1 init 铺设流程（幂等，绝不覆盖已有文件）

```mermaid
flowchart TD
    A["skill 触发 init 模式"] --> B{"agent-collab/ 已存在？"}
    B -- "否" --> D["创建 agent-collab/ 目录结构"]
    D --> E["从 templates/ 生成<br/>TASKS.md / ARCHIVE.md / OWNERS.md / NOTIFY.md"]
    E --> F["复制 scripts/ 四脚本（进 git）<br/>赋予执行权限"]
    F --> G{"AGENTS.md / CLAUDE.md<br/>等指令文件存在？"}
    G -- "是" --> H["追加协议注入段"]
    G -- "否" --> I["创建并写入注入段<br/>（任何读取 AGENTS.md 的 CLI 可直接上岗；<br/>否则手工贴入该 CLI 的指令文件）"]
    H --> J[".gitignore 反向规则（三行）：<br/>agent-collab/* 全部忽略，<br/>显式豁免 ARCHIVE.md 与 scripts/"]
    I --> J
    J --> W{"唤醒信道探测：依次 L1→L2→L3"}
    W -- "command -v herdr 存在" --> X1["L1：agent prompt 注入（herdr）"]
    W -- "tmux 会话 malp-exec-* 存在" --> X2["L2：tmux send-keys"]
    W -- "都没有" --> X3["L3：手动模式<br/>（NOTIFY.md 指针 + operator 人工拉起）"]
    X1 --> K
    X2 --> K
    X3 --> K
    K["打印上岗指引（首行固定：<br/>本项目唤醒信道：herdr | tmux(会话 malp-exec-*) | 手动）<br/>+ 轻量直派路径示例<br/>+ 风险警告：进行中条目不进版本库，<br/>git clean -fdx / 误删 TASKS.md 会丢失未归档条目<br/>（已归档历史在 ARCHIVE.md，无损）"]
    B -- "是" --> C{"版本头 malp/v1 一致？"}
    C -- "一致" --> K
    C -- "不一致" --> C2["报错退出：列出冲突资产清单<br/>（文件 + 头部实际值），人工处理<br/>（不自动升级、不自动并存）"]
```

### 2.2 任务闭环主流程（派单 → 认领 → 执行 → ACK → 复验 → 归档）

```mermaid
flowchart TD
    A["operator 提出需求"] --> B{"小任务直派？"}
    B -- "是：operator 直接贴条目" --> B1["operator(名字) 署名条目<br/>（默认 S 档可省；须写明复验承担者：<br/>operator 自担 或 监督(claude)）"]
    B -- "否" --> B2["监督 agent 拆解任务<br/>写编号条目：任务书 + 验收标准 + 预算档<br/>（S=单文件小改 / M=单模块内 / L=跨模块或需拆分）"]
    B1 --> C
    B2 --> C["唤醒执行 agent<br/>（按 init 探测结果选定信道）"]
    C --> C2{"60s 内观察到认领响应？<br/>（CLAIM 行 / 上岗心跳行）"}
    C2 -- "否" --> C3["按降级链重试 L1→L2→L3"]
    C3 --> C4{"三信道全失败？"}
    C4 -- "是" --> C5["写 NOTIFY.md 告警行 +<br/>直接上报 operator（附已试信道清单）<br/>禁止静默放弃、禁止汇报已派单"]
    C2 -- "是" --> D["执行 agent 读 TASKS.md 进行中区<br/>指派条目优先；未被指派则兜底取<br/>最小编号、无 CLAIM、无未消解 ACK 的条目"]
    D --> D2["落 CLAIM(执行(x)): unix 时间戳<br/>（经 lint.py claim，单行 append）"]
    D2 --> E{"多任务并行？"}
    E -- "是" --> F["worktree.sh create peer/N-slug<br/>开隔离工作区（实体 agent-collab/ 内<br/>五运行态条目软链锚点）"]
    E -- "否" --> G["主树执行（R4：只 add 自己的文件）"]
    F --> G
    G --> H{"执行中受阻？"}
    H -- "有疑问" --> I["ask.sh 问询监督 agent<br/>90s 超时降级，每任务限 3 次<br/>（ask.sh 按 questions/ 文件计数）"]
    H -- "无法推进" --> L2["ACK(blocked)：写阻塞原因 + 解除条件<br/>（条目留进行中区，等裁决）"]
    H -- "不认同指令" --> L3["ACK(wontdo)：写异议 + 证据<br/>（条目留进行中区，先异议后行动）"]
    H -- "正常" --> J["自验并声明验证级别（R2）<br/>verified / partially / unverified"]
    I --> J
    J --> K["commit + result.md（六字段 frontmatter）"]
    K --> L["条目下落 ACK 回执<br/>（经 lint.py ack，单行 append）"]
    L --> L4["执行 agent 自跑 lint.py 自检<br/>退出码非零则自行修正再收工"]
    L4 --> M["监督 agent：watch.sh 事件驱动<br/>检测到新回执即打印并推进"]
    M --> N["独立复验：lint.py + 逐字复跑验收命令<br/>（自验声明不可轻信）"]
    N --> O{"复验结果"}
    O -- "通过" --> P["审查结论：通过（署名）"]
    O -- "不通过" --> Q["新条目附证据打回<br/>（不改写旧条目，旧条目同步归档留痕）"]
    P --> P2["归档双动作：条目全文 append 进 ARCHIVE.md<br/>+ 从 TASKS.md 删除条目<br/>+ malp-archive: N 小 commit（不 push）"]
    P2 --> R{"需要 push？"}
    R -- "是" --> S["operator 授权后代推"]
    R -- "否" --> T["闭环完成 + 回执通知执行 agent"]
    Q --> C
    L2 --> U["监督 agent 裁决：解除阻塞 / 升级 operator<br/>（operator 缺席则保持 blocked，不得代决）"]
```

### 2.3 升级与问询流程（R3 三级）

```mermaid
flowchart TD
    A["执行 agent 遇到问题"] --> B{"自己能解决？"}
    B -- "能：重试 / 换法" --> C["自决处理，结果写 ACK 说明"]
    B -- "技术取舍 / 方案存疑" --> D["ask.sh 问询 或 ACK(blocked)<br/>上报监督 agent"]
    B -- "权限审批 / 范围变更 / 对外动作" --> E["升级 operator（监督 agent 转达）"]
    D --> F{"监督 agent 能裁决？"}
    F -- "能" --> G["裁决：答复 answers/ 或追加指导条目"]
    F -- "不能 / 超边界" --> E
    E --> H["operator 裁决<br/>（缺席则条目保持 blocked 等待，不得代决）"]
    V["唤醒三信道全失败"] --> W["监督 agent 写 NOTIFY.md 告警行<br/>+ 直接上报 operator（附已试信道清单）<br/>operator 以 L3 手动模式兜底拉起"]
```

## 3. 时序图

### 3.1 标准任务闭环

```mermaid
sequenceDiagram
    actor OP as operator
    participant S as 监督 agent
    participant E as 执行 agent
    participant T as TASKS.md
    participant AR as ARCHIVE.md
    participant G as git

    OP->>S: 需求（一句话或文档）
    S->>T: 追加编号条目 N（任务书+验收标准+预算档 S/M/L，署名）
    S->>E: 唤醒「执行条目 N」（按 init 探测信道：L1/L2/L3）
    alt 60s 内无认领响应
        S->>S: 按降级链重试 L1→L2→L3
        S->>OP: 全失败→NOTIFY.md 告警 + 上报（禁止静默放弃）
    else 认领成功
        E->>T: 读进行中区（指派优先；兜底取最小编号可执行条目）
        E->>T: CLAIM(执行(codex)): unix（经 lint.py claim）
        E->>E: （并行时）worktree.sh 开隔离区（分支 peer/N-slug）
        E->>E: 执行 + 自验（声明 R2 验证级别）
        E->>G: commit（只 add 自己文件）+ result.md（六字段）
        E->>T: ACK(done): 做了什么+证据（经 lint.py ack）
        E->>E: 自跑 lint.py 自检，非零自行修正再收工
        Note over S: watch.sh（上岗时 start / 收工时 stop）<br/>事件驱动检测新回执
        S->>G: 独立复验（lint.py + 逐字复跑验收命令）
        alt 复验通过
            S->>T: 审查结论：通过（署名）
            S->>AR: 归档双动作：条目全文 append + TASKS.md 删除
            S->>G: malp-archive: N 小 commit（不 push）
            S->>OP: 汇报；如需 push 等 operator 授权
            S->>E: 回执通知（闭环）
        else 复验不通过
            S->>T: 新条目 N+1 附证据打回（旧条目同样归档留痕）
            S->>E: 回执通知，循环继续
        end
    end
```

### 3.2 wontdo 分歧处理（R1 分歧规则）

```mermaid
sequenceDiagram
    participant E as 执行 agent
    participant T as TASKS.md
    participant S as 监督 agent
    actor OP as operator

    E->>T: ACK(wontdo): 异议 + 证据（先异议后行动）
    Note over T: 条目留在进行中区，直到裁决完成
    S->>T: 读 wontdo 回执，复核证据
    alt 证据成立
        S->>T: 审查结论：接受 wontdo（署名）→ 归档 ARCHIVE.md
    else 证据不成立但存疑
        S->>OP: 升级 operator 裁决
        OP-->>S: 裁决结果（异议成立→归档；不成立→须执行）
        S->>T: 异议成立：接受 wontdo 归档
        S->>E: 异议不成立：通知回已认领继续执行（不得再次打回）
    end
    Note over S,T: 分歧规则：监督 agent 对同一 wontdo<br/>只能「接受」或「升级 operator」<br/>不得对同一条目再次打回
```

### 3.3 ask.sh 同步问询（90s 超时降级）

```mermaid
sequenceDiagram
    participant E as 执行 agent
    participant Q as questions/
    participant S as 监督 agent
    participant A as answers/

    Note over E: turn 内遇分歧，先自证已试（tried 必填）
    E->>Q: ask.sh --task N「问题」--tried「已试方案」
    Note over Q: --task 必填（落盘前校验条目在进行中区）；<br/>问题/答复文件名定式 N-序号.md；<br/>限次按 questions/ 下该条目号前缀计数，<br/>每任务限 3 次；超次拒绝执行、退出非零<br/>并提示转 ACK(blocked)
    loop 轮询最长 90 秒
        E->>A: 检查 answers/<id>.md
    end
    S->>Q: watch/巡检发现问题
    S->>A: 90s 内写答复
    alt 拿到答复
        E->>E: 按答复继续 turn
    else 超时
        E->>E: 降级：按已知信息自决或 ACK(blocked)<br/>不阻塞 turn
    end
```

### 3.4 多执行 agent 并行（隔离工作区 + 软链锚点 + 主树主权）

```mermaid
sequenceDiagram
    participant S as 监督 agent
    participant T as TASKS.md
    participant E1 as 执行 agent A
    participant E2 as 执行 agent B
    participant W as git worktrees

    S->>T: 条目 N（模块 A）+ 条目 N+1（模块 B）
    S->>E1: 唤醒「执行条目 N」
    S->>E2: 唤醒「执行条目 N+1」
    E1->>T: CLAIM(条目 N)
    E2->>T: CLAIM(条目 N+1)
    E1->>W: worktree.sh create peer/N-slugA<br/>（分支名与 CLAIM 对应，从命名即还原认领关系）
    E2->>W: worktree.sh create peer/N+1-slugB
    Note over W: create：隔离区保留 checkout 出的实体 agent-collab/<br/>（ARCHIVE.md、scripts/ 为 tracked 天然可用），在其内为五个<br/>运行态条目（TASKS/OWNERS/NOTIFY/questions/answers）分别建<br/>指向主树的绝对路径软链（建链前 mkdir -p 主树 questions/answers）<br/>enter：幂等校验五软链，断裂即重建（断链自愈）
    Note over W: 主树单一 owner 规则：主树只属一个任务；<br/>非 owner 会话在主树跨分支 checkout 被 worktree.sh 拒绝并提示开隔离区
    E1->>T: ACK(done) + commit（隔离分支，经软链访问主清单）
    E2->>T: ACK(done) + commit（隔离分支，经软链访问主清单）
    S->>W: 分别独立复验，通过后归档（统一经 lint.py archive）
    Note over S,W: 并行合并三句：合并由 operator 授权、监督 agent 执行；<br/>归档与合并解耦（合并冲突走 R3）；监督派并行条目前确认<br/>改动面不重叠（M 档以内且不同模块）；remove 有未合并 commit<br/>保护（peer 分支含主树未含 commit 即拒绝删除，--force 越过）
```

## 4. 任务条目状态机（TASKS.md 进行中区内条目生命周期）

```mermaid
stateDiagram-v2
    [*] --> 待执行: 监督 agent 或 operator 派单<br/>（编号+任务书+验收标准）
    待执行 --> 已认领: CLAIM(执行(x))<br/>（同一时刻至多一个生效 CLAIM）
    已认领 --> 已交付: ACK(done)
    已认领 --> 分歧中: ACK(wontdo)（留进行中区）
    已认领 --> 被阻塞: ACK(blocked)（留进行中区）
    已交付 --> 已归档: 复验通过+审查结论（署名）<br/>= 移入 ARCHIVE.md
    已交付 --> 已归档: 复验打回（旧条目归档留痕）<br/>→ 新条目接续
    分歧中 --> 已归档: 监督接受 / operator 裁决
    分歧中 --> 已认领: 裁决异议不成立<br/>（operator 裁决须执行，回认领继续）
    被阻塞 --> 已认领: 阻塞解除（条件满足）
    已归档 --> [*]
```

注（r2）：「已归档」的判定 = 条目已移入 `ARCHIVE.md`，**终态归档统一规则**——条目一旦落有署名审查结论（通过/打回/接受 wontdo），不得残留进行中区（lint 机械校验）；blocked/wontdo 条目必须留在进行中区直至裁决/解除（blocked 说明含原因+解除条件、wontdo 说明含证据）；**有 ACK 必有 CLAIM**（先认领再动手，wontdo/blocked 只能从「已认领」进入）。归档统一经 `lint.py archive <条目号>` 收口。

## 5. 设计要点速览（供审计对照）

| 维度 | 设计 |
|---|---|
| 上手动作 | init 一次（幂等 + 版本校验 + 信道探测）→ 复制上岗词给监督/执行 agent |
| 日常动作 | operator 一句需求（或直派贴条目，默认 S 档须写复验者）；监督写条目+唤醒+确认认领；执行 CLAIM+ACK；监督复验+归档 |
| 记忆负担 | 角色三个（operator/监督/执行）、文件六个（TASKS/ARCHIVE/OWNERS/NOTIFY/questions/answers）、定式两个（ACK、CLAIM）；TASKS.md 单区 |
| 出错兜底 | lint 终态归档统一规则（署名结论 通过/打回/接受 wontdo → 不得残留进行中区）+ blocked 含原因与解除条件 + wontdo 含证据 + 有 ACK 必有 CLAIM；落回执后自跑 lint；唤醒需认领确认、三信道全失败显式上报；归档统一经 lint.py archive；lint 启动自检唯一主清单（软链断裂报错；worktree 内实体 TASKS.md 报疑似私建副本） |
| 并发安全 | CLAIM 单认领（一时刻一条目一生效）+ 署名制三种（监督(x)/执行(x)/operator(名字)）+ 单主审 + 隔离工作区（五条目级软链锚点 peer/N-slug）+ 写权限三分（执行只追加/监督改结构——改前必须从文件头重读到末尾/operator 无限制） |
| 版本协商 | 版本头 `protocol: malp/v1`；不一致 = init 报错列冲突清单，人工处理 |

## 6. 脚本速查表

| 脚本 | 调用示例 | 说明与退出码 |
|---|---|---|
| lint.py | `python3 agent-collab/scripts/lint.py agent-collab/TASKS.md [result.md 路径]` | 校验清单+交付物；启动自检当前目录向上找唯一 `agent-collab/TASKS.md`，解析失败或发现第二份即报错退出；发现违规输出行号级清单，退出码非零 |
| lint.py（代落回执） | `lint.py ack <条目号> 'ACK(done): 说明…'`<br>`lint.py claim <条目号>` | 以 OS 级 append 把单行回执落到指定条目下（执行 agent 禁止整文件重写 TASKS.md 的机械承载）；错位/语法非法拒绝落盘 |
| lint.py（归档收口） | `lint.py archive <条目号>` | 终态校验（进行中条目拒绝归档）→ 条目全文 append 进 ARCHIVE.md → 从 TASKS.md 移除 → `malp-archive: <条目号>` 小 commit（不 push）；监督常规归档与 operator 自担收口统一走它 |
| ask.sh | `ask.sh --task 7 "问题" --tried "已试方案"` | `--task <条目号>` 必填（落盘前校验条目在进行中区）；问题/答复文件名定式 `<条目号>-<序号>.md`；写 questions/、轮询 answers/ 最长 90s；限次按 questions/ 下该条目号前缀计数，每任务限 3 次，超次退出非零并提示转 `ACK(blocked)`；超时打印降级指引退出 |
| watch.sh | `watch.sh start` / `watch.sh stop` | 监督 agent 上岗时 start（nohup 后台，pid 落 watch.pid，输出 watch.log），收工时 stop；事件驱动：检测到新回执行即打印事件行并推进基线，不做全文件 diff |
| worktree.sh | `worktree.sh create <N>-<slug>` / `enter` / `remove` | create：开分支 `peer/<条目号>-<slug>` 的隔离 worktree（主树外目录），在其 checkout 出的实体 agent-collab/ 内为五个运行态条目建指向主树的绝对路径软链（建链前 mkdir -p 主树 questions/answers）；enter：幂等校验并重建软链后打印进入路径；remove：peer 分支存在未合并 commit 即拒绝（`--force` 越过），已合并则清理 worktree 与分支；主树主权检查（主树 HEAD 已在 peer/* 分支时拒绝并提示开隔离区） |
