#!/usr/bin/env bash
# MALP 已铺设项目资产同步（add-agents-sync-tool；fix-sync-injection-migration 重写注入段同步）。
# 用法：sync.sh [--project <dir>] [--dry-run]
#   --project 目标项目目录（缺省从 $PWD 向上查找 agent-collab/，与 team.sh 同法）
#   --dry-run 只打印将做的变更，不落盘（判定结论与实际执行是同一套，退出码也相同）
# 三条同步轴 + 一条铁律（详见 SKILL.md 脚本速查）：
#   ① 注入段同步——源 templates/onboarding.md 第 1 节 → 目标 AGENTS.md（及存在的
#      CLAUDE.md / GEMINI.md 等 CLI 等价文件，与 init 第 5 步同集）。替换范围按「内容」
#      而不是按「位置」决定：段区域先按纯机械规则定位（有结束标记到结束标记为止；没有则
#      跳过起始标记后第一个二级标题、到再下一个二级标题之前或文件末尾），再把区域内各行与
#      已知版本（当前注入段 + templates/injection-history.json 登记的历史版本）逐行有序匹配
#      （贪心最左，命中行号集合唯一）。恰好一个候选完全命中才处理：升级只删除命中行、
#      起止标记行与夹在相邻命中行之间的纯空行，其余行（项目自定义内容）原样保留、相对顺序
#      不变；已是最新但块内有非标准行只提示不写。未识别、多于一个候选完全命中、多个起始
#      标记一律不写并报诊断——宁可让人处理一次，也不静默丢弃任何一行。
#   ② 静态资产刷新——源 templates/ 整目录 → agent-collab/templates/；协议脚本
#      （lint.py/team.sh/watch.sh/ask.sh/worktree.sh/permissions.sh/sync.sh）→
#      agent-collab/scripts/。install.sh 除外（装机器只服务本 skill 仓库）。
#   ③ 铁律：运行态零触碰——agent-collab/ 根 TASKS/ARCHIVE/OWNERS/NOTIFY/GOAL/
#      questions/ answers/ 与 watch 运行文件一概不写（本脚本只写上列白名单路径）。
# 上岗词语义：templates/ 刷新后下次 team.sh start 拉起自动用新词；运行中团队仍持旧词。
# 退出码：0 成功（含幂等无变化与仅提示）/ 1 IO 失败 / 2 用法或前置校验失败 /
#        3 指令文件同步结束但至少一个需人工处理（脚本与模板照常同步，摘要列出原因）
set -u

malp_find_python() {  # 发现可执行的 Python 3：MALP_PYTHON（非空时只试它）→ python3 → python → py -3
  # 以真实执行为准：候选连同前缀参数执行 -c "import sys"，标准输入接空，退出码为 0 才算可用（商店占位桩非 0，自然跳过）。
  # 结果：MALP_PY=可执行文件，MALP_PY_ARGS=可选前缀参数；全部不可用则报错并以 2 退出——调用点须在任何副作用之前。
  # 本函数体在 team.sh / sync.sh / permissions.sh / malp 四处逐字一致，改动须经架构师统一下发。
  local spec exe prefix tried
  local -a specs
  MALP_PY=""; MALP_PY_ARGS=""
  if [ -n "${MALP_PYTHON:-}" ]; then
    specs=("${MALP_PYTHON}|"); tried="$MALP_PYTHON"
  else
    specs=("python3|" "python|" "py|-3"); tried="python3、python、py -3"
  fi
  for spec in "${specs[@]}"; do
    exe="${spec%%|*}"; prefix="${spec#*|}"
    if "$exe" ${prefix:+"$prefix"} -c "import sys" </dev/null >/dev/null 2>&1; then
      MALP_PY="$exe"; MALP_PY_ARGS="$prefix"; return 0
    fi
  done
  echo "未找到可执行的 Python 3（已尝试 ${tried}）——请安装 Python 3.8 及以上，或用 MALP_PYTHON 指定" >&2
  exit 2
}
malp_python() {  # 以 UTF-8 运行内嵌 Python：环境变量与 -X utf8 同时设置，标准流恒为 UTF-8（不受 PYTHONIOENCODING=gbk 影响）；参数原样透传
  PYTHONIOENCODING=utf-8 "$MALP_PY" ${MALP_PY_ARGS:+"$MALP_PY_ARGS"} -X utf8 "$@"
}

SRC="$(cd "$(dirname "$0")/.." && pwd)"   # 本 skill 根（templates/ scripts/ 所在）
PROTOCOL_HEAD="<!-- protocol: malp/v1 -->"
BEGIN="<!-- MALP malp/v1 -->"
END="<!-- /MALP malp/v1 -->"
PROTO_SCRIPTS=(lint.py team.sh watch.sh ask.sh worktree.sh permissions.sh sync.sh malp init.sh)

PROJECT=""; DRY=0; NEED_MANUAL=0
usage() {
  echo >&2 "用法：sync.sh [--project <dir>] [--dry-run]（在 skill 仓库运行，同步目标已铺设项目）"
  exit 2
}
while [ $# -gt 0 ]; do
  case "$1" in
    --project) PROJECT="${2:-}"; [ -n "$PROJECT" ] || usage; shift 2 ;;
    --dry-run) DRY=1; shift ;;
    -h|--help) usage ;;
    *) echo "[sync] 未知参数：$1" >&2; usage ;;
  esac
done

if [ -z "$PROJECT" ]; then
  PROJECT="$PWD"
  while [ ! -d "$PROJECT/agent-collab" ]; do
    [ "$PROJECT" = "/" ] && { echo "[sync] 未找到 agent-collab/（在已铺设项目内运行或 --project 指定）" >&2; exit 2; }
    PROJECT="$(dirname "$PROJECT")"
  done
fi
[ -d "$PROJECT/agent-collab" ] || { echo "[sync] 目标无 agent-collab/：$PROJECT" >&2; exit 2; }
# 版本校验（对齐 init 第 1 步）：TASKS.md 首行协议头不一致即拒绝，防止跨版本误写
[ -f "$PROJECT/agent-collab/TASKS.md" ] || { echo "[sync] 目标缺 agent-collab/TASKS.md（未完成铺设？）" >&2; exit 2; }
head -1 "$PROJECT/agent-collab/TASKS.md" | grep -qF "$PROTOCOL_HEAD" \
  || { echo "[sync] 目标 TASKS.md 版本头非 ${PROTOCOL_HEAD}——版本冲突，人工处理" >&2; exit 2; }
[ -f "$SRC/templates/onboarding.md" ] || { echo "[sync] 源缺 templates/onboarding.md：$SRC" >&2; exit 1; }
DRYFLAG=""; [ "$DRY" = 1 ] && DRYFLAG="1"
echo "[sync] 源 skill：$SRC"
echo "[sync] 目标项目：${PROJECT}（malp/v1 ✓）"

# 解释器发现：版本校验之后、注入段同步之前（此前只有不落盘的输出；发现失败以 2 退出且无副作用）
malp_find_python

# —— ① 注入段同步（内嵌 Python：按已知版本逐行匹配，逐文件报告）——
# 需人工处理时 python 以 3 退出；调用方记下后继续做资产同步，最后再以 3 结束。
MALP_SRC="$SRC" MALP_HISTORY="$SRC/templates/injection-history.json" \
  MALP_BEGIN="$BEGIN" MALP_END="$END" MALP_DRY="$DRYFLAG" \
  malp_python - "$PROJECT" <<'PY'
import json, os, sys

proj, src = sys.argv[1], os.environ["MALP_SRC"]
BEGIN, END = os.environ["MALP_BEGIN"], os.environ["MALP_END"]
dry = os.environ.get("MALP_DRY") == "1"
manual = []   # 需人工处理的文件名


def fail(msg):
    print(f"[sync] {msg}", file=sys.stderr)
    sys.exit(1)


def eol_of(text):
    """目标文本的首个行尾风格（详细设计第 5 节）：混合换行按首个行尾归一；
    没有换行（空文件或单行无尾换行）按 LF（新建文件用 LF）。"""
    i = text.find("\n")
    if i == -1:
        return "\n"
    return "\r\n" if i > 0 and text[i - 1] == "\r" else "\n"


def current_segment():
    """源注入段：onboarding.md「## 1. 指令文件注入段」节内第一个 markdown 代码块。
    注意：注入段内部自带 H2 标题——incode 中不切节状态，否则标题行会重置状态机只收到 BEGIN 一行。
    源文件按缺省（universal newlines）读：无论检出形态如何，seg 的行都不带行尾符。"""
    lines = open(f"{src}/templates/onboarding.md", encoding="utf-8").read().splitlines()
    seg, insec, incode = [], False, False
    for ln in lines:
        if incode:
            if ln.startswith("```"):
                break
            seg.append(ln)
            continue
        if ln.startswith("## "):
            insec = "指令文件注入段" in ln
            continue
        if insec and ln.startswith("```markdown"):
            incode = True
    return seg


seg = current_segment()
if not seg or seg[0].strip() != BEGIN:
    fail("源注入段提取失败（首行非 BEGIN 标记）")
new_block = seg + [END]   # 新标记块 = 注入段（自带 BEGIN 首行）+ END 尾行


def significant(lines):
    return [l for l in lines if l.strip()]


# 候选：[(名称, 非空正文行)]。当前版本的正文 = 源注入段去掉首行 BEGIN；
# 历史版本来自登记表（缺失或损坏时只剩当前版本，其余形态一律落到需人工处理）。
candidates = [("当前版本", significant(seg[1:]))]
history_note = None
try:
    with open(os.environ["MALP_HISTORY"], encoding="utf-8") as f:
        versions = json.load(f)["versions"]
    if not isinstance(versions, list):
        raise ValueError("versions 不是数组")
    for v in versions:
        lines = v["lines"]
        if not isinstance(lines, list) or not all(isinstance(x, str) for x in lines):
            raise ValueError("lines 不是字符串数组")
        candidates.append((str(v.get("version", "?")), significant(lines)))
except FileNotFoundError:
    history_note = "历史版本登记表缺失，只按当前版本匹配"
except Exception as e:   # 登记表损坏不中断同步：退化成只认当前版本
    history_note = f"历史版本登记表无法解析（{type(e).__name__}），只按当前版本匹配"
if history_note:
    print(f"[sync] 警告：{history_note}。")


def region_of(lines, b):
    """段区域（纯机械规则，不看任何标题文本）：返回 (区域末行下标, 是否以结束标记结尾)。
    起始标记后有结束标记 → 到它为止；否则跳过其后第一个二级标题，到再下一个二级标题之前，没有则到文件末尾。"""
    for k in range(b + 1, len(lines)):
        if lines[k].strip() == END:
            return k, True
    h2, stop = 0, len(lines) - 1
    for k in range(b + 1, len(lines)):
        if lines[k].startswith("## "):
            h2 += 1
            if h2 == 2:
                return k - 1, False
    return stop, False


def match(cand, lines, b, e):
    """贪心最左：候选的非空行按先后顺序，每行取上一个命中行之后第一处逐字相同的行。
    返回 (命中下标列表, 是否完全命中, 首个未找到的候选行序号或 None)。"""
    hits, j = [], b
    for n, cl in enumerate(cand):
        k = j
        while k <= e and lines[k] != cl:
            k += 1
        if k > e:
            return hits, False, n
        hits.append(k)
        j = k + 1
    return hits, True, None


def plan(path):
    """判定一个指令文件该怎么处理。返回 (动作, 详情)：
    create / append / latest / hint / upgrade（版本, 保留行数, 新全文行列表, 行尾）/ manual（原因）。
    读入按 newline="" 不做换行转换并记下首个行尾；splitlines 把 \\r\\n 与 \\n 都切净，
    行级处理（定位、匹配、比较）不受行尾符干扰；写出由 sync_file 按记下的风格归一。"""
    if not os.path.exists(path):
        return "create", ("\n", None)   # 新建文件用 LF
    raw = open(path, encoding="utf-8", newline="").read()
    eol = eol_of(raw)
    lines = raw.splitlines()
    begins = [i for i, l in enumerate(lines) if l.strip() == BEGIN]
    if not begins:
        return "append", (eol, None)   # 沿用目标文件记下的首个行尾风格
    if len(begins) > 1:
        return "manual", f"存在 {len(begins)} 个起始标记，请只保留一处后重跑"
    b = begins[0]
    e, has_end = region_of(lines, b)

    def anchors_of(hits):   # 起止标记行在空行判定与「非标准行」统计中都视同命中行
        return set(hits) | {b} | ({e} if has_end else set())

    def extras(hits):
        return [i for i in range(b, e + 1) if lines[i].strip() and i not in anchors_of(hits)]

    results = [{"name": name, "cand": cand, "match": match(cand, lines, b, e)} for name, cand in candidates]
    full = [r for r in results if r["match"][1]]
    span = f"第 {b + 1}～{e + 1} 行"

    if len(full) == 1:
        hits = full[0]["match"][0]
        ex = extras(hits)
        if full[0]["name"] == "当前版本" and has_end:
            if not ex:
                return "latest", None
            return "hint", (len(ex), "、".join(f"第 {i + 1} 行" for i in ex))
        drop = anchors_of(hits)
        ordered = sorted(drop)
        for x, y in zip(ordered, ordered[1:]):
            # 只删夹在两个相邻命中行之间且全为空行的行；夹着自定义内容的空行一律保留
            if all(not lines[k].strip() for k in range(x + 1, y)):
                drop.update(range(x + 1, y))
        out = []
        for i, l in enumerate(lines):
            if i == b:
                out.extend(new_block)   # 在原起始标记行位置写入新标记块
            if i in drop:
                continue
            out.append(l)
        return "upgrade", (full[0]["name"], len(ex), out, eol)   # 新全文行列表由写侧按 eol 归一

    if len(full) > 1:
        return "manual", (f"{span}内多于一个候选完全命中（{'、'.join(r['name'] for r in full)}），"
                          "无法判断该算哪个版本，请人工合并后重跑")
    # 全不命中：报最接近的候选（同一贪心规则下命中行数最多者；并列全部列出）
    best = max(len(r["match"][0]) for r in results)
    closest = [r for r in results if len(r["match"][0]) == best]
    r = closest[0]
    hits, _, miss = r["match"]
    prev = f"上一个命中行为第 {hits[-1] + 1} 行" if hits else "起始标记之后即对不上"
    tied = "" if len(closest) == 1 else f"，并列候选 {'、'.join(c['name'] for c in closest[1:])}"
    text = r["cand"][miss]
    return "manual", (f"{span}存在无法识别的注入内容，请把自定义内容移到标记块之外或人工合并后重跑；"
                      f"最接近的候选 {r['name']}（命中 {best} 行{tied}，首个对不上的是其第 {miss + 1} 行正文"
                      f"「{text[:30]}」，{prev}）")


def sync_file(path, must=False):
    name = os.path.basename(path)
    if not os.path.exists(path) and not must:
        return
    action, detail = plan(path)

    def write(lines, eol):
        """写出不做换行转换（newline=""），行尾由 eol 显式给出：目标文件按记下的
        首个行尾风格归一，新建文件用 LF；末尾以换行结束的既有处理不变。"""
        if not dry:
            with open(path, "w", encoding="utf-8", newline="") as f:
                f.write(eol.join(lines) + eol)

    if action == "create":
        write(["", *new_block, ""], "\n")
        print(f"[sync] {name}：新建写入标记块")
    elif action == "append":
        old = open(path, encoding="utf-8", newline="").read().splitlines()
        out = old + ([""] if old and old[-1].strip() else []) + new_block + [""]
        write(out, detail[0])
        print(f"[sync] {name}：尾部追加标记块")
    elif action == "latest":
        print(f"[sync] {name}：已是最新（幂等）")
    elif action == "hint":
        print(f"[sync] {name}：已是最新，但块内有 {detail[0]} 行非标准内容（{detail[1]}），建议移到结束标记之后")
    elif action == "upgrade":
        write(detail[2], detail[3])
        print(f"[sync] {name}：注入段已升级（命中 {detail[0]}，保留 {detail[1]} 行非标准内容）")
    else:
        print(f"[sync] {name}：需人工处理：{detail}")
        manual.append(name)


sync_file(f"{proj}/AGENTS.md", must=True)
for name in ("CLAUDE.md", "GEMINI.md"):   # CLI 等价文件：存在才同步（与 init 第 5 步同集）
    sync_file(f"{proj}/{name}")
if manual:
    print(f"[sync] 需人工处理：{'、'.join(manual)}（以上文件未改写，处理后重跑）")
sys.exit(3 if manual else 0)
PY
INJ_RC=$?
case "$INJ_RC" in
  0) ;;
  3) NEED_MANUAL=1 ;;
  *) exit "$INJ_RC" ;;
esac

# —— ② 静态资产刷新（templates/ 整目录 + 协议脚本）——
# 计数与实际复制走同一个判定：模板只算源目录下的常规文件，脚本只算存在的协议脚本。
TPL_N=$(find "$SRC/templates" -maxdepth 1 -type f | wc -l)
TPL_N=$((TPL_N + 0))   # BSD/macOS wc 输出前导空格；算术归一化保持跨平台输出逐字一致
SCR_N=0
for s in "${PROTO_SCRIPTS[@]}"; do
  [ -f "$SRC/scripts/$s" ] && SCR_N=$((SCR_N + 1))
done
if [ "$DRY" = 1 ]; then
  echo "[sync] templates/：将刷新 $TPL_N 个模板文件"
  echo "[sync] scripts/：将复制 $SCR_N 个协议脚本（install.sh 除外）"
else
  mkdir -p "$PROJECT/agent-collab/templates" "$PROJECT/agent-collab/scripts"
  for f in "$SRC"/templates/*; do
    [ -f "$f" ] && cp "$f" "$PROJECT/agent-collab/templates/"
  done
  echo "[sync] templates/：$TPL_N 个模板文件已刷新"
  for s in "${PROTO_SCRIPTS[@]}"; do
    [ -f "$SRC/scripts/$s" ] && cp "$SRC/scripts/$s" "$PROJECT/agent-collab/scripts/$s" && chmod +x "$PROJECT/agent-collab/scripts/$s"
  done
  echo "[sync] scripts/：$SCR_N 个协议脚本已复制（install.sh 除外）"
fi
echo "[sync] 运行态零触碰：TASKS/ARCHIVE/OWNERS/NOTIFY/GOAL/questions/answers 未写入。"
echo "[sync] 提示：运行中团队仍持旧上岗词；下次 team.sh start 拉起自动用新词。"
[ "$DRY" = 1 ] && echo "[sync] dry-run：以上仅为计划，未落盘。"
if [ "$NEED_MANUAL" = 1 ]; then
  echo "[sync] 退出码 3：脚本与模板的同步不受影响，但有指令文件需人工处理（见上）。"
  exit 3
fi
exit 0
