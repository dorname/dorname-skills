# MALP 第 1 轮审计裁决(架构师角色)

- 裁决人:架构师角色
- 输入:`reviews/round1-user.md`(BLOCKER 1 / MAJOR 8 / MINOR 5)、`proposal.md`、`design.md`
- 日期:2026-10-30

## 0. 裁决标尺

所有调整在下述硬约束内进行,任何一条不得为堵某个问题而突破:

1. 直白命名,不引入隐喻;
2. 信道 = 文件 + git + CLI,无引擎/服务/守护进程依赖;
3. 版本头 `malp/v1`;
4. 运行态目录 `agent-collab/`;
5. **轻量底线**:新增机制必须是「同构原语的复用」(如 CLAIM 复用 ACK 的单行回执形态)或「已有脚本的新子命令」,不新增组件、不新增进程常驻要求。

结论先行:**14 条中 13 条采纳、1 条部分采纳(M7)、0 条驳回**。其中 B1/M1/M2/M8 属实为正确性阻断,全部采纳;M3 选用「条目级归档文件进 git」而非「全文快照」或「取消 gitignore」,理由见该条。

---

## 1. BLOCKER

### B1 唤醒主信道 herdr 零文档、复用环境大概率没有

- **裁决:采纳。**
- **理由**:审计员判断准确。herdr 是发起本变更的用户环境里的私有工具,把「用户环境主信道」直接写成了「协议主信道」,等于让协议在新环境不可用。这违背 skill「沉淀到复用仓库供任意项目使用」的定位,是可用性阻断。
- **调整方案**:
  1. **信道模型重定义**(proposal.md 决策 3 重写):唤醒信道抽象为「能力探测 + 降级链」,herdr 降级为示例环境的可选增强,不再是协议名词。三级信道:
     - L1 `agent prompt 注入`(如 herdr,若环境存在;一句话定义:「向已运行的 agent 会话即时注入 prompt 的用户侧工具,以 `command -v herdr` 探测」);
     - L2 `tmux send-keys`(前置:执行 agent 已按会话命名约定预启动,见 M5);
     - L3 `手动模式`(监督写 NOTIFY.md 指针 + operator 复制上岗词人工拉起执行 agent——人肉信道,永远可用,作为兜底而非失败)。
  2. **init 增加信道探测节点**(design.md 2.1 流程图,在「打印上岗指引」之前新增判定):依次探测 L1→L2→L3,把选定结果写入上岗指引首行,格式固定为「本项目唤醒信道:herdr | tmux(会话 malp-exec-*) | 手动」。
  3. **时序图 3.1/3.4 措辞修正**:`S->>E: herdr prompt「执行条目 N」` 改为 `S->>E: 唤醒(按 init 探测结果选定信道)「执行条目 N」`,时序图注记 L2 的会话名前置与 L3 的人工兜底。
  4. **proposal.md 变更概述**「角色模型-监督 agent」与命名映射表各加一句:herdr 非 MALP 组成部分,协议不绑定任何具体 agent 工具。

## 2. MAJOR

### M1 lint「已 ACK 必须归档」与状态机直接矛盾

- **裁决:采纳。**
- **理由**:这是设计自相矛盾,状态机是对的(blocked/wontdo 语义就是「留在进行中区等裁决/解除」),lint 规则写粗了。机械校验的公信力一旦因假阳性崩掉,决策 4「防纪律漂移」的支柱就塌了。必须按 ACK 类型分派。
- **调整方案**:
  1. **lint.py 归档规则改写**(proposal.md lint.py 职责段、design.md 5 节速览表「出错兜底」行):
     - `ACK(done)` 且已存在署名审查结论(通过)→ 该条目必须已归档,残留进行中区即报错;
     - `ACK(blocked)` → 必须留在进行中区,且说明须同时含「阻塞原因」与「解除条件」两要素,缺一报错;
     - `ACK(wontdo)` → 裁决完成前必须留在进行中区,说明须含异议证据;监督接受或 operator 裁决后才归档。
  2. design.md 第 4 节状态机不动(它是正确基线),仅在「已归档」状态注记与 M3 的 ARCHIVE.md 方案对齐(见 M3)。

### M2 「自取最小编号」与「唤醒指派」并存,且无认领原语

- **裁决:采纳。**
- **理由**:两条取任务规则在没有消解优先级时就是随机行为;「两个 agent 各自认为自己在做条目 3」是并行协作最伤信任的失败模式,且事后无法从 TASKS.md 还原。认领缺失是真空白。
- **调整方案**:
  1. **取任务优先级确立**(proposal.md 执行 agent 角色定义、R 系列新增 R8):唤醒 prompt 指派的条目号**优先**;「取最小编号未 ACK」仅作为未被指派的常驻执行 agent 的**兜底**,且兜底取任务时必须「先落 CLAIM 再动手」。
  2. **新增认领定式**(与 ACK 同构的单行回执,不引入新机制类别):`CLAIM(执行(codex)): <unix 时间戳>`,追加在目标条目下。lint 校验:同一时刻一条目至多一个生效 CLAIM(条目归档或换人须由监督显式作废旧 CLAIM 并留痕)。
  3. **worktree 绑定**(worktree.sh 职责补一句):并行任务开隔离区时分支名固定 `peer/<条目号>-<slug>`,与 CLAIM 对应,从命名即可还原认领关系。
  4. **上岗词修订**(templates/onboarding.md 的执行上岗段):被指派 → 直接执行指派条目并立即落 CLAIM;未被指派 → 取最小编号、无 CLAIM、无未消解 ACK 的条目,落 CLAIM 后执行。
  5. design.md 时序图 3.1 在「读进行中区」与「执行」之间插入「落 CLAIM」一步;3.4 中 E1/E2 各插「CLAIM(条目 N/N+1)」。

### M3 唯一权威账本被 gitignore、零备份,一次 clean 即全灭

- **裁决:采纳(选方案 a 的条目级改良版:归档文件 ARCHIVE.md 进 git,而非 TASKS.md 全文快照,也非取消 gitignore)。**
- **理由与权衡**:三个候选中,(c) 纯警告太弱——是告知风险不是消除风险;(b) 手动 export 依赖记忆,恰是会忘的场景;(a) 全文快照进 git 则会把**进行中区**也带进版本库,别的分支会看到过期的进行中条目,破坏「分支无关防裂脑」这一 ignore 的初衷。**条目级归档**两全:进行中条目(协调态,各分支独立、防裂脑)留在 ignore 的 TASKS.md;已完成条目(历史事实,append-only、无协调语义)进 git 跟踪的 `agent-collab/ARCHIVE.md`,git clean / 误删 / 换机都无损。历史进 git 不引发裂脑——归档条目不再参与分支间协调,合并时自然汇合。
- **调整方案**:
  1. **TASKS.md 单区化**(proposal.md 命名映射表「黑板→协作任务清单」行、init 铺设产物图):`## 进行中` / `## 已归档` 两区改为 TASKS.md 仅保留 `## 进行中` 单区;新增 `agent-collab/ARCHIVE.md`(进 git,append-only)承接全部归档条目(任务书 + ACK + 审查结论全文留痕)。
  2. **归档动作重定义**(design.md 2.2 流程图「条目移入已归档区」节点、3.1 时序图对应消息):监督 agent 复验通过后,把条目全文 append 到 ARCHIVE.md、从 TASKS.md 删除该条目,随后做一个仅含 ARCHIVE.md 的小 commit(消息定式 `malp-archive: <条目号>`,遵守 R4 只 add 自己的文件;commit 不 push,与「代推需授权」一致)。
  3. **ignore 清单同步**(init 流程图 .gitignore 节点、proposal.md 铺设产物注释):ignore 的运行态五项不变(TASKS/OWNERS/NOTIFY/questions/answers),**ARCHIVE.md 与 scripts/ 进 git**(脚本进 git 的理由:worktree 内可用 + 团队共享协议工具版本一致;这也顺带澄清了 proposal 与 design 架构图「agent-collab/ 整体 ignore」标注的不一致)。
  4. **design.md 架构图**:PA 子图标注改为「运行态 agent-collab/(运行态文件 ignore;ARCHIVE.md、scripts/ 进 git)」,TASKS 节点描述改「协作任务清单(进行中区,唯一权威协调账本)」,新增 ARCHIVE 节点「ARCHIVE.md(归档历史,进 git)」。
  5. **lint 规则联动**(与 M1 合并):「已归档」判定改为「已移入 ARCHIVE.md」;进行中区不得残留「ACK(done)+ 审查结论(通过)」条目。

### M4 TASKS.md 并发写无保护,条目悄悄消失

- **裁决:采纳。**
- **理由**:agent 编辑工具的写粒度不可控是现实,单写者 + 追加式写是唯一不依赖工具行为的纪律;而纯提示词纪律会漂(决策 4 自己的论据),所以必须由脚本承载。
- **调整方案**:
  1. **写权限三分**(proposal.md R 系列新增 R9,design.md 5 节速览表「并发安全」行):
     - 执行 agent:对 TASKS.md **只允许条目下单行追加**(ACK/CLAIM),禁止整文件重写与结构变更;
     - 监督 agent:条目结构变更(归档移除、改写、CLAIM 作废)为监督专属,且须先读尽全部未读回执再动手;
     - operator:无限制(人类终审权)。
  2. **脚本代落回执**(lint.py 职责扩充):lint.py 新增 `ack` / `claim` 子命令,以操作系统级 append(非编辑器重写)把单行回执落到指定条目下;执行上岗词规定「落回执必须经 `lint.py ack|claim` 或等价 append 方式」。
  3. **lint 结构校验兜底**:校验每条回执行紧跟其所属条目(缩进/归属可判定),错位即报错——间接捕获覆盖事故。
  4. **watch.sh 基线策略**(与 m5 合并处理):改为事件驱动输出(检测到新回执即打印事件行并推进基线),不做全文件 diff,行数漂移不再影响正确性。

### M5 唤醒链路全失败无兜底、无可见性

- **裁决:采纳。**
- **理由**:「以为在跑其实没跑」是对协作协议信任伤害最大的静默失败;三信道降级链没有终点语义等于没有降级链。
- **调整方案**:
  1. **tmux 会话命名约定**(proposal.md 决策 3、上岗指引):执行 agent 预启动会话名固定 `malp-exec-<name>`(如 `malp-exec-codex`),send-keys 目标由此派生;写进上岗指引与 init 探测输出。
  2. **响应确认闭环**(design.md 2.2 流程图,「唤醒执行 agent」后新增判定节点):监督唤醒后必须观察到执行侧**认领响应**(CLAIM 行,或执行 agent 启动即写 NOTIFY.md 的上岗心跳行「执行(codex) 上岗 <unix>」)才算派单成功;未确认前不得向 operator 汇报「已派单」。
  3. **全失败显式上报**(R3 升级规则补一条):三信道全部失败 = 监督 agent 立即写 NOTIFY.md 告警行并直接告知 operator「唤醒失败,已试信道清单」,禁止静默放弃、禁止汇报已派单;operator 以 L3 手动模式兜底拉起。
  4. design.md 3.1 时序图在唤醒消息后加 alt 片段:「未观察到认领响应(60s)→ 按降级链重试 → 全失败上报 operator」。

### M6 预算档必填但无定义、无枚举、lint 不校验

- **裁决:采纳(枚举定死,且选「交付规模」口径,不选 turn 数/时间)。**
- **理由**:turn 数执行 agent 自计口径不一,时间对 agent 更是无意义量纲;派单时监督 agent 最能稳定判断的是改动规模。单字符枚举填写成本趋近于零,「必填却未定义」的字段要么定死要么删掉,定死是正解。
- **调整方案**:
  1. **枚举定义**(proposal.md 任务条目三要素处、templates/TASKS.md 模板):`S = 单文件小改` / `M = 单模块内改动` / `L = 跨模块或需拆分为多条目`;条目格式示例随模板给出。
  2. **lint 校验**:预算档取值 ∈ {S, M, L},非法即报错。
  3. **唯一豁免**(与 M7 联动):operator 直派条目可省预算档,缺省视为 S;监督 agent 派单必填。

### M7 小任务被迫走全流程;operator 直派无合法路径

- **裁决:部分采纳。**采纳 operator 署名合法化与直派路径;不采纳「监督派单可省预算档」的最小仪式豁免。
- **理由**:审计员指出的问题成立——`operator(<名字>)` 署名处于「未被禁止也未被允许」的灰色状态必须澄清,人类直派是真实高频需求,堵不如疏。但「单监督场景小任务省预算档」不采纳:M6 已把预算档压缩为单字符枚举,填写成本近零;再开豁免口子,lint 就得记住「谁可豁免」,规则复杂度不降反升,而且监督派单是协议主路径,主路径字段完整性是防漂移的锚,不该为省一个字符松动。
- **调整方案**:
  1. **operator 署名合法化**(proposal.md 署名制段):署名集合扩为 `监督(x)` / `执行(x)` / `operator(<名字>)` 三种;operator 可直接在 TASKS.md 贴条目并唤醒执行 agent。
  2. **直派条目规则**:operator 直派默认 S 档(可省预算档,与 M6 豁免一致);条目须写明复验承担者(「复验:operator 自担」或「复验:监督(claude)」),复验责任不悬空。
  3. **上岗指引补轻量路径示例**:「一行任务:operator 在 TASKS.md 进行中区贴 `operator(kyle): 修 README typo。验收:grep 无该错字。` → 唤醒执行 agent → ACK → 按条目写的复验者收口」。
  4. lint 署名校验同步扩为三种合法署名。

### M8 worktree 中读不到被 gitignore 的 TASKS.md,并行主路径自断

- **裁决:采纳(软链为主 + lint 唯一性校验兜底 + 禁止副本化三件套)。**
- **理由**:审计员完全正确,`git worktree add` 只含已跟踪文件,这是第一次并行就会撞上的硬伤;自建副本则制造双账本裂脑,恰是设计要防的。必须由 worktree.sh 机械保证而非依赖纪律。
- **调整方案**:
  1. **worktree.sh create 增加锚点建立步骤**(proposal.md worktree.sh 职责、design.md 3.4 时序图注记):创建隔离区后在其中建立指向主树 `agent-collab/` 的**绝对路径软链** `agent-collab`;选软链而非 `MALP_HOME` 环境变量的理由:环境变量依赖各 CLI agent 会话启动时注入,跨厂牌不可控,软链对文件系统层透明、零配合成本。
  2. **路径规则写死**(R4 工作区共存规则补一条):TASKS/questions/answers/NOTIFY 等运行态文件**永远经 `agent-collab/` 路径访问**(主树直用,隔离区经软链),禁止在隔离区副本化或自建运行态文件。
  3. **lint 唯一性兜底**(lint.py 新增启动自检):校验当前工作目录能解析到**存在且唯一**的主清单(向上查找 `agent-collab/TASKS.md`),解析失败或发现第二份运行态清单即报错退出——捕获软链断裂与私建副本两种事故。
  4. 3.4 时序图 E1/E2 的「读 TASKS.md」加注「经 worktree 内 agent-collab 软链访问主树唯一清单」。

## 3. MINOR

### m1 四个脚本无 usage 示例

- **裁决:采纳。**
- **调整方案**:design.md 新增「6. 脚本速查表」——每脚本一行调用示例 + 关键参数 + 退出码含义,init 打印的快速开始原样收录。同步补齐:`lint.py <TASKS.md 路径> [result.md 路径]`、`lint.py ack <条目号> 'ACK(done): ...'`(M4)、`lint.py claim <条目号>`;`watch.sh start|stop`(pid 文件 `watch.pid`,输出 `watch.log`);`worktree.sh create|enter|remove <slug>`;ask.sh 限次计数主体 = ask.sh 自身按 questions/ 下本任务问题文件计数,超次拒绝执行、退出非零并提示转 `ACK(blocked)`。

### m2 第三厂牌(如 gemini)接入路径未说明

- **裁决:采纳。**
- **调整方案**:proposal.md init 铺设产物段注入目标改为「AGENTS.md 及各 CLI 等价指令文件(CLAUDE.md / GEMINI.md 等)」,并补一句:「任何读取 AGENTS.md 的 CLI 可直接上岗;否则将注入段手工贴入该 CLI 的指令文件」。herdr 模型无关性并入 B1 说明(herdr 与具体 agent 解耦,且本就不是协议依赖)。

### m3 result.md 六字段缺枚举定义

- **裁决:采纳。**
- **调整方案**:templates/result.md 模板给全枚举与生成规则:`outcome ∈ done|wontdo|blocked`(与 ACK 对齐);`turn` = 执行 agent 从接单到落 ACK 的自身轮次计数(自计口径,声明值仅作预算对照不作考核);`updated_unix` = 执行 agent 每次更新 result.md 时自盖,收工时为终值;`slug` 与条目号对应;`verified ∈ verified|partially-verified|unverified`(R2);`protocol: malp/v1`。lint 校验六字段存在且 outcome 取值合法。

### m4 init 版本协商「校验一致」之后的行为未定义

- **裁决:采纳。**
- **调整方案**:R6 版本协商补一句(v1 阶段定死):版本头不一致 = init **明确报错并列出冲突资产清单**(文件 + 头部实际值),提示人工处理;不自动升级、不自动并存。design.md 2.1 流程图「校验版本头一致」节点补「不一致 → 报错退出并列冲突清单」分支。

### m5 watch.sh 生命周期与 ACK 落盘自检缺操作细节

- **裁决:采纳。**
- **调整方案**:
  1. watch.sh 生命周期:监督 agent 上岗时 `watch.sh start` 启动(nohup 后台,pid 落 `agent-collab/watch.pid`,输出 `watch.log`,两者均 ignore),监督会话收工时 `watch.sh stop`;监督上岗词写入这两个动作。
  2. ACK 落盘自检:执行 agent 上岗词加一条「落 ACK/CLAIM 后立即自跑 `lint.py`,退出码非零则自行修正再收工」——坏语法当场暴露,不等复验。

---

## 4. 设计变更汇总表

| # | 裁决 | proposal.md 修订点 | design.md 修订点 |
|---|---|---|---|
| B1 | 采纳 | 决策 3 重写为三级信道探测降级链,herdr 降级为示例环境可选增强;变更概述补「herdr 非 MALP 组成部分」 | 2.1 增加信道探测节点;3.1/3.4 唤醒消息改「按探测结果选定信道」并注记 L2/L3 前置 |
| M1 | 采纳 | lint.py 职责:归档规则按 ACK 类型分派(done 必归档 / blocked 留区含原因+解除条件 / wontdo 留区含证据) | 4 状态机注记与归档判定对齐 ARCHIVE.md;5 速览表「出错兜底」行同步 |
| M2 | 采纳 | 执行 agent 角色与新增 R8:指派优先、兜底先 CLAIM;CLAIM 单行回执定式;worktree 分支名 `peer/<条目号>-<slug>` | 3.1 插「落 CLAIM」步;3.4 E1/E2 各插 CLAIM;R 系列段落更新 |
| M3 | 采纳(条目级归档进 git) | TASKS.md 单区化;新增 ARCHIVE.md(进 git,append-only,归档定式 `malp-archive: <N>` commit);ignore 清单澄清(五项运行态 ignore,ARCHIVE.md 与 scripts/ 进 git) | 1 架构图 PA 子图与新增 ARCHIVE 节点;2.2「移入已归档区」节点改双动作(append ARCHIVE.md + 删条目 + 小 commit);4 状态机「已归档」注记 |
| M4 | 采纳 | 新增 R9 写权限三分(执行只追加、监督改结构、operator 无限制);lint.py 新增 ack/claim 子命令(append 代落) | 2.2 ACK 节点注「经 lint.py ack 落盘」;5 速览表「并发安全」行 |
| M5 | 采纳 | 决策 3 补 tmux 会话命名约定 `malp-exec-<name>`;R3 补「三信道全失败 = 显式上报 operator」;上岗指引补响应确认 | 2.2 唤醒后增「确认认领响应」判定;3.1 增未响应 alt 片段(重试→上报) |
| M6 | 采纳 | 条目三要素处定枚举 S/M/L(交付规模口径);lint 校验取值;operator 直派豁免默认 S | templates/TASKS.md 示例条目带预算档;5 速览表 |
| M7 | 部分采纳 | 署名制扩为三种(含 `operator(<名字>)`);直派条目规则(默认 S、复验承担者必写);上岗指引轻量路径示例;lint 署名校验扩容 | 2.2 增 operator 直派入口分支注记;5 速览表「日常动作」行 |
| M8 | 采纳 | worktree.sh 职责补「软链锚点建立」;R4 补「运行态文件永远经 agent-collab/ 路径,禁止副本化」;lint.py 补唯一主清单自检 | 3.4 注记软链访问主清单;1 架构图 SCR 节点职责更新 |
| m1 | 采纳 | (速查表内容随脚本职责段落更新) | 新增「6. 脚本速查表」章节 |
| m2 | 采纳 | 铺设产物段:注入目标扩为各 CLI 等价指令文件;补接入一句话 | 1 架构图 INJ 节点措辞 |
| m3 | 采纳 | 变更概述 result.md 处:六字段枚举与生成规则 | (模板层落实,design 不变) |
| m4 | 采纳 | R6 补「不一致 = 报错列冲突清单,人工处理」 | 2.1 版本校验节点补失败分支 |
| m5 | 采纳 | watch.sh 职责补 start/stop/pid/log;执行上岗词补「落回执后自跑 lint」 | 3.1 Note 更新 watch 生命周期 |

## 5. 机制负担自查(轻量底线核对)

本轮全部调整过后,新增机制清单:

- CLAIM 回执:与 ACK 同构的单行定式(原语复用,非新类别);
- ARCHIVE.md:一个 append-only 纯文本文件,换来「两区结构简化为单区 + 历史零容错风险消除」,文件总数净增 1;
- lint.py ack/claim 子命令、唯一主清单自检:已有脚本的新子命令;
- 软链、会话命名约定、上岗心跳行、响应确认:纯约定,无新组件;
- 删除的机制:TASKS.md 双区结构(简化)。

无新引擎、无服务、无常驻进程(watch.sh 生命周期反而被显式收敛)、无新依赖;信道仍为文件 + git + CLI。版本头、目录名、直白命名约束全部保持。记忆负担变化:文件 5→6(+ARCHIVE.md),定式 1→2(+CLAIM),但 TASKS.md 结构由两区变单区、取任务规则由两条冲突变一条优先级——净负担可接受,换掉的是「重复执行」「账本全灭」「并行断链」三类事故。
