<!-- protocol: malp/v1 -->
<!-- MALP 运行态文件：被 .gitignore 忽略（反向规则），仅存放「进行中」条目。
     已完结条目由监督 agent / operator 经 `lint.py archive <条目号>` 移入 ARCHIVE.md（进 git）。
     写权限（R9）：执行 agent 只允许经 `lint.py ack|claim` 单行追加，禁止整文件重写；
     结构变更（归档/改写/CLAIM 作废）为监督专属，动手前必须从文件头重读到末尾。 -->

# 协作任务清单

## 进行中

<!-- ═════ 条目格式示例（使用时去掉本块；真实条目顶格书写） ═════
  ### 7. 修复登录超时
  - 派单: 监督(claude) 2026-10-30
  - 预算档: M
  - 任务书: runbook：① 读 src/auth.rs:120 定位超时点 ② 修复并自测（不要发挥）
  - 验收: cargo test -p auth 全绿；grep -rn "timeout_ms = 0" src/ 无结果
  - 分支: peer/7-fix-login-timeout（并行任务才需要）
  - 优先级: P1（可选，缺省 P2；P0>P1>P2>P3，取任务先高后小编号）
  - 依赖: #5（可选；必须指向更小编号，依赖条目归档前本条目不可认领）
  - 里程碑: M1（可选；架构师按交付阶段分组，status 汇总全图完成度）
  - 依据: 提案 <slug> 已授权，本条目在其范围内（可选；宿主工程方法论集成「MALP 主控」
    模式时使用——agent 见「依据」视为已授权、改动范围以条目为准；缺省无此字段行为不变）

  CLAIM(执行(codex)): 1790000000
  ACK(done): 已修复。commit a1b2c3，cargo test -p auth 12 passed —— 执行(codex)
  审查结论(通过): 复验 cargo test -p auth 全绿属实 —— 监督(claude) 2026-10-30
  ═════ 说明 ═════
  预算档：S=单文件小改 / M=单模块内改动 / L=跨模块或需拆分为多条目
  任务书两体裁不混用：契约引用型（契约文件绝对路径+切片计划）或 runbook 型（编号步骤+「不要发挥」+末步自证报告）
  验收：写成可 grep / 可逐字重跑的断言
  operator 直派：派单写 operator(你的名字)，预算档可省（缺省 S），须加一行「复验: operator 自担」或「复验: 监督(claude)」
  回执定式（经 lint.py ack 落盘，勿手写整文件）：
    CLAIM(执行(名字)): <unix 秒级整数>
    ACK(done): 做了什么+证据（commit/测试结果） —— 执行(名字)
    ACK(blocked): 阻塞原因……；解除条件：…… —— 执行(名字)
    ACK(wontdo): 异议+证据 —— 执行(名字)
  认领换人（仅监督/operator 经 lint.py reclaim 落盘）：
    作废CLAIM(执行(旧名)): 原unix —— 监督(名) unix
    CLAIM(执行(新名)): <unix 秒级整数>
  长任务心跳（执行 agent 周期单行追加到 NOTIFY.md，防 CLAIM 被误判 stale）：
    执行(名字) 心跳 <unix 秒级整数>
  审查结论（终态，落此后条目必须归档；须追加到对应条目块内、与该条目 ACK 相邻，落到文件尾会归档失败）：
    审查结论(通过|打回|接受wontdo): 复验证据 —— 监督(名字)
  问询答复（仅监督/operator 经 lint.py answer 落盘，执行 agent 的 ask.sh 校验签名后消费）：
    答复(监督(名字)): 复验证据 —— 监督(名字)
════════════════════════════════════════ -->
