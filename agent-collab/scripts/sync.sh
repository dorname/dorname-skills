#!/usr/bin/env bash
# MALP 已铺设项目资产同步（add-agents-sync-tool）：skill 升级后一键下发新协议资产。
# 用法：sync.sh [--project <dir>] [--dry-run]
#   --project 目标项目目录（缺省从 $PWD 向上查找 agent-collab/，与 team.sh 同法）
#   --dry-run 只打印将做的变更，不落盘
# 三条同步轴 + 一条铁律（详见 SKILL.md 脚本速查）：
#   ① 注入段同步——源 templates/onboarding.md 第 1 节 → 目标 AGENTS.md（及存在的
#      CLAUDE.md / GEMINI.md 等 CLI 等价文件，与 init 第 5 步同集）。
#      标记块 <!-- MALP malp/v1 --> … <!-- /MALP malp/v1 -->：已有标记块 → 块内整段
#      替换；无 END 标记的存量旧段 → 状态机识别边界（BEGIN 行起、跳过段内首个 H2
#      段标题、至下一个 H2 前）迁移式替换；全无 → 尾部追加。段外内容零触碰。
#   ② 静态资产刷新——源 templates/ 整目录 → agent-collab/templates/；协议脚本
#      （lint.py/team.sh/watch.sh/ask.sh/worktree.sh/permissions.sh/sync.sh）→
#      agent-collab/scripts/。install.sh 除外（装机器只服务本 skill 仓库）。
#   ③ 铁律：运行态零触碰——agent-collab/ 根 TASKS/ARCHIVE/OWNERS/NOTIFY/GOAL/
#      questions/ answers/ 与 watch 运行文件一概不写（本脚本只写上列白名单路径）。
# 上岗词语义：templates/ 刷新后下次 team.sh start 拉起自动用新词；运行中团队仍持旧词。
# 退出码：0 成功（含幂等无变化）/ 1 IO 失败 / 2 用法或前置校验失败
set -u

SRC="$(cd "$(dirname "$0")/.." && pwd)"   # 本 skill 根（templates/ scripts/ 所在）
PROTOCOL_HEAD="<!-- protocol: malp/v1 -->"
BEGIN="<!-- MALP malp/v1 -->"
END="<!-- /MALP malp/v1 -->"
PROTO_SCRIPTS=(lint.py team.sh watch.sh ask.sh worktree.sh permissions.sh sync.sh)

PROJECT=""; DRY=0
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
  || { echo "[sync] 目标 TASKS.md 版本头非 $PROTOCOL_HEAD——版本冲突，人工处理" >&2; exit 2; }
[ -f "$SRC/templates/onboarding.md" ] || { echo "[sync] 源缺 templates/onboarding.md：$SRC" >&2; exit 1; }
DRYFLAG=""; [ "$DRY" = 1 ] && DRYFLAG="1"
echo "[sync] 源 skill：$SRC"
echo "[sync] 目标项目：$PROJECT（malp/v1 ✓）"

# —— ① 注入段同步（python3：源提取 + 目标状态机重写；逐文件报告）——
MALP_SRC="$SRC" MALP_BEGIN="$BEGIN" MALP_END="$END" MALP_DRY="$DRYFLAG" \
python3 - "$PROJECT" <<'PY'
import os, sys
proj, src = sys.argv[1], os.environ["MALP_SRC"]
BEGIN, END = os.environ["MALP_BEGIN"], os.environ["MALP_END"]
dry = os.environ.get("MALP_DRY") == "1"

# 源注入段：onboarding.md「## 1. 指令文件注入段」节内第一个 ```markdown 代码块
# （注意：注入段内部自带 H2 标题「## 多智能体循环协议」——incode 中不切节状态，否则标题行会重置状态机只收到 BEGIN 一行）
text = open(f"{src}/templates/onboarding.md", encoding="utf-8").read()
lines = text.splitlines()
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
if not seg or seg[0].strip() != BEGIN:
    print("[sync] 源注入段提取失败（首行非 BEGIN 标记）", file=sys.stderr); sys.exit(1)
new_block = seg + [END]   # 新标记块 = 注入段（自带 BEGIN 首行）+ END 尾行

def sync_file(path, must=False):
    if not os.path.exists(path):
        if not must:
            return
        body = ["", *new_block, ""]   # 新建文件：空行 + 标记块
        if not dry:
            with open(path, "w", encoding="utf-8") as f:
                f.write("\n".join(body) + "\n")
        print(f"[sync] {os.path.basename(path)}：新建写入标记块")
        return
    old = open(path, encoding="utf-8").read().splitlines()
    out, i, hits = [], 0, 0
    while i < len(old):
        if old[i].strip() == BEGIN:
            hits += 1
            if hits == 1:
                # 段终点：优先 END 行（新格式）；否则跳过段内首个 H2（段标题）至下一个 H2 前（旧格式迁移）
                k, h2 = i + 1, 0
                stop = len(old)
                while k < len(old):
                    if old[k].strip() == END:
                        stop = k + 1; break
                    if old[k].startswith("## "):
                        h2 += 1
                        if h2 == 2:
                            stop = k; break
                    k += 1
                out.extend(new_block)
                i = stop
                continue
        out.append(old[i]); i += 1
    if hits == 0:
        if out and out[-1].strip() != "":
            out.append("")
        out.extend(new_block); out.append("")
        action = "尾部追加标记块"
    elif out == old:
        action = "已是最新（幂等）"
    else:
        action = "注入段已更新" + ("（无标记旧段 → 迁移为标记块）" if END not in [l.strip() for l in old] else "")
    if hits > 1:
        print(f"[sync] 警告：{os.path.basename(path)} 有 {hits} 个 BEGIN 标记，仅替换首段，请手工清理后重跑", file=sys.stderr)
    if out != old:
        if not dry:
            with open(path, "w", encoding="utf-8") as f:
                f.write("\n".join(out) + "\n")
    print(f"[sync] {os.path.basename(path)}：{action}")

sync_file(f"{proj}/AGENTS.md", must=True)
for name in ("CLAUDE.md", "GEMINI.md"):   # CLI 等价文件：存在才同步（与 init 第 5 步同集）
    sync_file(f"{proj}/{name}")
PY
RC=$?
[ "$RC" -ne 0 ] && exit "$RC"

# —— ② 静态资产刷新（templates/ 整目录 + 协议脚本；--dry-run 只列清单）——
if [ "$DRY" = 1 ]; then
  echo "[sync] templates/：将刷新 $(ls "$SRC/templates" | wc -l) 个模板文件"
  echo "[sync] scripts/：将复制 ${#PROTO_SCRIPTS[@]} 个协议脚本（install.sh 除外）"
else
  mkdir -p "$PROJECT/agent-collab/templates" "$PROJECT/agent-collab/scripts"
  for f in "$SRC"/templates/*; do
    [ -f "$f" ] && cp "$f" "$PROJECT/agent-collab/templates/"
  done
  echo "[sync] templates/：$(ls "$SRC/templates" | wc -l) 个模板文件已刷新"
  for s in "${PROTO_SCRIPTS[@]}"; do
    [ -f "$SRC/scripts/$s" ] && cp "$SRC/scripts/$s" "$PROJECT/agent-collab/scripts/" && chmod +x "$PROJECT/agent-collab/scripts/$s"
  done
  echo "[sync] scripts/：${#PROTO_SCRIPTS[@]} 个协议脚本已复制（install.sh 除外）"
fi
echo "[sync] 运行态零触碰：TASKS/ARCHIVE/OWNERS/NOTIFY/GOAL/questions/answers 未写入。"
echo "[sync] 提示：运行中团队仍持旧上岗词；下次 team.sh start 拉起自动用新词。"
[ "$DRY" = 1 ] && echo "[sync] dry-run：以上仅为计划，未落盘。"
exit 0
