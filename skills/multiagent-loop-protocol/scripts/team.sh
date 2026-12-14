#!/usr/bin/env bash
# MALP（malp/v1）团队编排：operator 确定目标后一键拉起含架构师的完整开发团队（add-architect-team-orchestration）。
# 用法：team.sh start --goal "<目标文本>" [--exec N] [--cli claude|codex|gemini]
#                [--arch-cli <cli>] [--exec-cli <cli[,cli...]>] [--channel auto|herdr|manual]
#                [--layout tab|split] [--architect <名>] [--cmd-template <模板>] | stop
# 拉起信道（fix-e2e-findings：tmux 信道已整体移除）：缺省 auto = 两跳降级链
#   herdr（command -v herdr 且 server running，专用 workspace malp-<项目名> 隔离，
#   agent start + prompt 注入上岗词，自动处理首次 trust 确认屏）→ 手动清单（逐 agent
#   一行可复制命令）。--channel 显式指定时只走该信道，不可用即报错退出，不静默降级。
# 布局：--layout tab（缺省，每 agent 独立标签页）| split（herdr root 窗口内纵向分屏
#   pane split --direction down——一个界面同屏观察全团队；仅 herdr 信道适用）。
# 按角色 CLI：--arch-cli / --exec-cli 指定各角色 agent 的 CLI（缺省继承 --cli）；--exec-cli 支持
#   逗号列表按编号轮流分配（#1=列表[1]、#2=列表[2]…循环）——拉起新的 claude 或 codex 混合团队。
#   --cmd-template 仅作用于手动清单（{prompt} 占位）；herdr 信道用 --kind 启动、prompt 注入。
# 模板探测：项目内 agent-collab/templates/（init 铺设，优先）→ $MALP_TEMPLATES → 源仓库向上探测（回退）。
# 行为：
#   start —— ① 目标写入 agent-collab/GOAL.md（架构师规划唯一输入）② 按信道拉起团队
#   stop  —— 关闭 herdr malp-<项目名> 工作区 + watch.sh stop
# 纪律：不自动 push、不做权限动作——operator 终审点不变；执行 agent 的 R1-R9 不变。
set -euo pipefail

DIR="$PWD"
while [ ! -d "$DIR/agent-collab" ]; do
  [ "$DIR" = "/" ] && { echo "team.sh: 未找到 agent-collab/（请在协议项目内运行）" >&2; exit 2; }
  DIR="$(dirname "$DIR")"
done
COLLAB="$DIR/agent-collab"
SKILL_TPL="${MALP_TEMPLATES:-}"   # 模板目录回退通道：环境变量 > 源仓库向上探测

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

find_templates() {
  if [ -d "$COLLAB/templates" ] && [ -f "$COLLAB/templates/onboarding.md" ]; then echo "$COLLAB/templates"; return; fi
  if [ -n "$SKILL_TPL" ] && [ -d "$SKILL_TPL" ]; then echo "$SKILL_TPL"; return; fi
  local d="$COLLAB"
  for _ in 1 2 3 4 5 6; do
    d="$(dirname "$d")"
    [ -d "$d/templates" ] && [ -f "$d/templates/onboarding.md" ] && { echo "$d/templates"; return; }
  done
  echo ""
}

# 上岗词提取：从 onboarding.md 取标题含指定关键字的章节代码块（如 "## 4. 架构师上岗词"）
section_prompt() {
  local tpl="$1" sec="$2"
  awk -v sec="$2" '
    /^## / && index($0, sec) { f=1; next }
    f && /^## / { exit }
    f && /^```/ { if (incode) exit; incode=1; next }
    incode { print }
  ' "$tpl/onboarding.md"
}

# GOAL 复用（add-team-model-attach-restart，提案第 7 节）：提取「# 目标」段首行用于回显
goal_first_line() {
  awk '/^# 目标/{f=1;next} f && NF {print;exit}' "$COLLAB/GOAL.md"
}

CLI="claude"; EXEC_N=1; GOAL=""; ARCH_CLI=""; EXEC_CLI=""; CHANNEL="auto"; LAYOUT="tab"
MODEL=""; ARCH_MODEL=""; EXEC_MODEL=""; WS_MODE="new"; PANE=""; NAME_PREFIX=""; GOAL_EXPLICIT=0; ANCHOR=""   # WS_MODE 缺省 new：未传时与显式 new 完全等价；ANCHOR 为附着锚点（current 模式解析）
valid_cli() { case "$1" in claude|codex|gemini) return 0 ;; *) return 1 ;; esac; }
# 模型取值校验（add-team-model-attach-restart）：非空、不含空白字符、不以 - 开头；不做模型名枚举
valid_model() {
  [ -n "$1" ] || return 1
  case "$1" in *[[:space:]]*|-*) return 1 ;; esac
  return 0
}
# 项目段净化前半（add-team-model-attach-restart）：转小写 → 非 [a-z0-9_-] 替换为 - →
# 合并连续 - → 去首尾 -；本条目仅用于 --name-prefix 净化后判空校验（按字符替换，python3 处理 UTF-8）
sanitize_seg() {
  printf '%s' "$1" | malp_python -c 'import re,sys
s = sys.stdin.read().lower()
s = re.sub(r"[^a-z0-9_-]", "-", s)
s = re.sub(r"-+", "-", s).strip("-")
print(s, end="")'
}
# 项目段派生（add-team-model-attach-restart）：净化 → 空串取回退值（仅目录名场景取 proj；
# --name-prefix 净化后为空已在参数校验阶段 exit 2）→ 首字符非字母前置 p → 截断 18 字符 →
# 截断后以 - 结尾则去掉（测试规格「零」节约定补充）
derive_seg() {  # $1=原始名  $2=空串回退值 → 输出项目段
  local s
  s="$(sanitize_seg "$1")"
  [ -n "$s" ] || s="$2"
  case "$s" in [a-z]*) ;; *) s="p$s" ;; esac
  s="${s:0:18}"
  printf '%s' "${s%-}"
}
# 启动前撞名检查（add-team-model-attach-restart，提案第 6 节规则 1～4）：herdr 信道专用，
# 先于 owned 工作区创建与任何 pane / tab 创建，命中即止 exit 非 0，不留下任何新建资源、
# 不改写状态文件。规则 4：取存活名单失败或无法解析 → 保守报错退出；规则 1：状态文件记录的
# 任一 agent 仍在存活名单 → 提示先 team.sh stop（不比较目标名，换前缀的重启同样命中）；
# 规则 2：任一目标名在存活名单 → 列出占用者并提示换前缀；规则 3：状态文件存在但记录的
# agent 均已不存活 → 列出残留 pane / tab 并提示先 stop 清理，不自动关闭、不覆盖状态文件。
preflight_check() {  # $1=SEG（项目段）  $2=EXEC_N
  local list_json targets i
  list_json=$(herdr agent list 2>/dev/null) \
    || { echo "[team] 无法读取 herdr 存活名单，保守退出（不盲目启动）" >&2; return 1; }
  targets="malp-$1-arch"
  i=1
  while [ "$i" -le "$2" ]; do
    targets="$targets malp-$1-exec-$i"
    i=$((i + 1))
  done
  LIST_JSON="$list_json" TARGETS="$targets" STATE_FILE="$COLLAB/.team-state.json" malp_python -c '
import json, os, sys

def die(msg):
    print(msg, file=sys.stderr)
    sys.exit(1)

try:
    live_rows = [(str(a.get("name", "")), str(a.get("pane_id", "")))
                 for a in json.loads(os.environ["LIST_JSON"])["result"]["agents"]]
except Exception:
    die("[team] herdr 存活名单无法解析，保守退出（不盲目启动）")   # 规则 4
live_names = {n for n, _ in live_rows}
pane_of = {n: p for n, p in live_rows}

state = None
if os.path.isfile(os.environ["STATE_FILE"]):
    try:
        with open(os.environ["STATE_FILE"], encoding="utf-8") as f:
            state = json.load(f)
    except Exception:
        state = {}
    if not isinstance(state, dict):
        state = {}

if state is not None:
    rec = [(str(a.get("name", "")), str(a.get("pane", ""))) for a in (state.get("agents") or [])]
    alive = [(n, p) for n, p in rec if n in live_names]
    if alive:   # 规则 1：列出状态文件记录的存活 agent 名与 pane；owned 另附工作区 id
        detail = "、".join("%s（pane %s）" % (n, p) for n, p in alive)
        extra = "，工作区 %s" % state.get("workspace_id") if state.get("mode") == "owned" else ""
        die("[team] 本仓库团队仍在运行：%s%s——请先 team.sh stop 再重启" % (detail, extra))

hit = [(t, pane_of[t]) for t in os.environ["TARGETS"].split() if t in pane_of]
if hit:   # 规则 2：目标名被其他存活 agent 占用
    detail = "、".join("%s（pane %s）" % (n, p) for n, p in hit)
    die("[team] 目标名已被其他存活 agent 占用：%s——请用 --name-prefix 换前缀后重试" % detail)

if state is not None:   # 规则 3：状态文件存在且记录的 agent 均已不存活 → 拒绝启动
    leftover = [str(x) for x in (state.get("panes") or []) + (state.get("tabs") or [])]
    detail = "、".join(leftover) if leftover else "无 pane / tab 记录"
    die("[team] 状态文件记录的团队均已不在线（残留：%s）——请先 team.sh stop 清理后再启动" % detail)
' || return 1
}
usage() {   # 纯 builtin echo——精简 PATH 下 cat 不可用时 usage 仍能正确 exit 2
  echo >&2 "用法：team.sh start [--goal \"<目标>\"] [--exec N] [--cli claude|codex|gemini]"
  echo >&2 "                    [--arch-cli <cli>] [--exec-cli <cli[,cli...]>]"
  echo >&2 "                    [--channel auto|herdr|manual] [--layout tab|split] [--cmd-template <模板>] | stop"
  echo >&2 "  --goal         目标文本，可省略：省略且已有 agent-collab/GOAL.md 则复用不改写；"
  echo >&2 "                 省略且 GOAL.md 不存在时用法错误退出"
  echo >&2 "  --cli          全体 agent 的 CLI 缺省（claude，可 codex/gemini）"
  echo >&2 "  --arch-cli     架构师 CLI（缺省继承 --cli）"
  echo >&2 "  --exec-cli     执行 agent CLI（缺省继承 --cli）；逗号列表按编号轮流（claude,codex…循环）"
  echo >&2 "  --model        全体 agent 的模型缺省（写法以各 CLI 为准，不校验有效性）"
  echo >&2 "  --arch-model   架构师模型（缺省继承 --model）"
  echo >&2 "  --exec-model   执行 agent 模型（缺省继承 --model）；逗号列表按编号轮流（glm,minimax…循环）"
  echo >&2 "  --workspace    new（缺省，新建 malp-<项目名> 专用工作区）| current（附着调用方所在窗口）"
  echo >&2 "  --pane         附着锚点 pane id（--workspace current 时使用：显式指定优先，其次 HERDR_PANE_ID）"
  echo >&2 "  --name-prefix  项目级命名前缀（覆盖从目录名派生的项目段，多项目并行不撞名）"
  echo >&2 "  --channel      拉起信道：auto（缺省，两跳降级链 herdr→手动清单）|"
  echo >&2 "                 herdr|manual（显式指定——该信道不可用即报错，不静默降级）"
  echo >&2 "  --layout       tab（缺省，每 agent 独立标签页）| split（root 窗口纵向分屏同屏共视，仅 herdr）"
  echo >&2 "  --cmd-template 手动清单启动命令模板（{prompt} 占位；仅 manual 信道使用）"
  exit 2
}

# —— herdr：专用 workspace 隔离 + agent start + prompt 注入。单步失败清理 workspace 后返回 1 由调用方降级。
json_get() { malp_python -c "import json,sys;d=json.load(sys.stdin);print(eval(sys.argv[1]))" "$2" <<<"$1"; }

# 把本次 start 的位置参数序列化成 JSON 数组，供 restart 复用（ai-manage-team-lifecycle）
start_args_json() {
  malp_find_python   # 保证 MALP_PY / MALP_PY_ARGS 已绑定，malp_python 在 set -u 下不报错
  malp_python -c 'import json,sys; print(json.dumps(sys.argv[1:], ensure_ascii=False))' "$@"
}

# 运行态状态文件（add-team-model-attach-restart，提案第 4 节）：start 在 owned 模式创建工作区后
# 立即写入初始状态，此后每创建一个 tab / pane、每注册一个 agent 都即时更新——保证任一时刻失败
# 回滚都能按记录清理，文件始终是合法 JSON；stop 成功后删除。attached 模式的锚点与 pane / tab
# 记录由后续条目实现。schema：malp / mode / project / workspace_id / anchor_pane（owned 为空）/
# panes / tabs / agents[{name, role, cli, model, pane}] / started_at。
STATE_FILE="$COLLAB/.team-state.json"

state_init() {  # $1=mode（owned|attached）  $2=workspace_id（attached split 布局为空串）  $3=anchor_pane（owned 空串）  $4=start_args JSON 字符串 → 初始状态
  STATE_FILE="$STATE_FILE" MODE="$1" WS_ID="$2" ANCHOR_PANE="$3" PROJECT="${DIR##*/}" START_ARGS="$4" malp_python -c '
import json, os
from datetime import datetime, timezone
args = []
try:
    args = json.loads(os.environ.get("START_ARGS") or "[]")
    if not isinstance(args, list):
        args = []
except Exception:
    args = []
d = {"malp": "malp/v1", "mode": os.environ["MODE"], "project": os.environ["PROJECT"],
     "workspace_id": os.environ["WS_ID"], "anchor_pane": os.environ["ANCHOR_PANE"],
     "panes": [], "tabs": [], "agents": [], "start_args": args,
     "started_at": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")}
p = os.environ["STATE_FILE"]
tmp = p + ".tmp"
try:
    with open(tmp, "w", encoding="utf-8", newline="\n") as f:   # 显式不转换换行：新建文件恒 LF，不依赖平台默认
        json.dump(d, f, ensure_ascii=False)
    os.replace(tmp, p)   # 原子覆盖：任一时刻失败不损坏既有状态文件（条目 #15 H1）
except Exception:
    try:
        os.unlink(tmp)
    except OSError:
        pass
    raise
' || { echo "[team] 状态文件初始写入失败" >&2; return 1; }
}

state_update() {  # $1=op: pane <id> | tab <tab_id> <root_pane> | agent <name> <role> <cli> <model> <pane>
  STATE_FILE="$STATE_FILE" malp_python -c '
import json, os, sys
p = os.environ["STATE_FILE"]
tmp = p + ".tmp"
try:
    with open(p, encoding="utf-8") as f:
        d = json.load(f)
except Exception:
    print("[team] 状态文件无法解析，跳过本次状态更新。", file=sys.stderr, flush=True)
    sys.exit(1)
a = sys.argv[1:]
if a[0] == "pane":
    d["panes"].append(a[1])
elif a[0] == "tab":
    d["tabs"].append(a[1])
    d["panes"].append(a[2])
elif a[0] == "agent":
    # model：该 agent 实际生效的模型，未指定为 null（提案第 4 节 schema）
    d["agents"].append({"name": a[1], "role": a[2], "cli": a[3],
                        "model": a[4] if a[4] != "" else None, "pane": a[5]})
try:
    with open(tmp, "w", encoding="utf-8", newline="\n") as f:   # 显式不转换换行：新建文件恒 LF，不依赖平台默认
        json.dump(d, f, ensure_ascii=False)
    os.replace(tmp, p)   # 原子覆盖：任一时刻失败不损坏既有状态文件（条目 #15 H1）
except Exception:
    try:
        os.unlink(tmp)
    except OSError:
        pass
    raise
' "$@" || { echo "[team] 状态文件更新失败" >&2; _herdr_fail; return 1; }
}

_state_owned_ws() {  # → 输出状态文件记录的工作区 id（mode 为 owned 时），否则空
  STATE_FILE="$STATE_FILE" malp_python -c '
import json, os
try:
    with open(os.environ["STATE_FILE"], encoding="utf-8") as f:
        d = json.load(f)
    if d.get("mode") == "owned":
        print(d.get("workspace_id") or "")
    else:
        print("")
except Exception:
    print("")
'
}

_rollback_attached() {  # attached 失败回滚（提案第 5 节）：逆序关记录的 tab；再逆序关不属于任何
                        # 已记录 tab 的 pane（split 布局全部记录 pane、tab 布局全部归属 tab 故零关）；
                        # 绝不 workspace close、绝不关闭锚点（锚点不在记录内）；只有解析状态文件失败
                        # 才报「状态文件无法解析」，资源关闭的其他异常另行说明——两条路径都不因异常
                        # 中断后续清理（条目 #15 H2、#20 区分异常提示）
  STATE_FILE="$STATE_FILE" LAYOUT="$LAYOUT" malp_python -c '
import json, os, shutil, subprocess
herdr_cmd = shutil.which("herdr") or "herdr"   # Windows 上按 PATHEXT 命中 herdr.cmd（内嵌 Windows Python 对无扩展名命令报 WinError 2）
def close(*args):
    subprocess.run([herdr_cmd] + list(args), stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
try:
    with open(os.environ["STATE_FILE"], encoding="utf-8") as f:
        d = json.load(f)
except Exception:
    print("[team] 状态文件无法解析，跳过 attached 资源清理。", flush=True)
else:
    try:
        for t in reversed(d.get("tabs") or []):
            close("tab", "close", t)
        if os.environ["LAYOUT"] != "tab":
            for p in reversed(d.get("panes") or []):
                close("pane", "close", p)
    except Exception as e:
        print("[team] attached 资源清理异常（%s：%s），跳过剩余资源。" % (type(e).__name__, e), flush=True)
' || return 1
}

_herdr_fail() {
  # 失败回滚（add-team-model-attach-restart，提案第 5 节）：状态文件已写入 → 按记录清理
  # （owned 关闭其记录的工作区；attached 逆序 tab/pane 清理，不动工作区与锚点）后删除状态文件；
  # 尚未写入时不做清理（与既有 ws_id 兜底一致）
  local rid=""
  if [ -f "$STATE_FILE" ]; then
    rid="$(_state_owned_ws)"
    if [ -n "$rid" ]; then
      herdr workspace close "$rid" >/dev/null 2>&1
    else
      _rollback_attached || true
    fi
    rm -f "$STATE_FILE"
  elif [ -n "${ws_id:-}" ]; then
    herdr workspace close "$ws_id" >/dev/null 2>&1
  fi
  echo "[team] herdr 拉起失败，降级下一信道" >&2
  return 1
}

_stop_attached() {  # attached 的 stop（提案第 5 节）：tabs 非空视为 tab 布局——逆序 herdr tab close
                    # 且不出现 pane close；tabs 空视为 split 布局——逆序 herdr pane close 且不出现
                    # tab close（记录的 pane 均为 pane split 创建，锚点不在记录内）；记录的 id 已
                    # 不存在（herdr 报错）→ 跳过提示、不中断；全程不 workspace close、不关锚点
                    # 与任何不在状态文件内的资源；只有解析状态文件失败才报「状态文件无法解析」，
                    # 资源关闭的其他异常另行说明——两条路径都不因异常中止（条目 #15 H2、#20）
  STATE_FILE="$STATE_FILE" malp_python -c '
import json, os, shutil, subprocess
try:
    with open(os.environ["STATE_FILE"], encoding="utf-8") as f:
        d = json.load(f)
except Exception:
    print("[team] 状态文件无法解析，跳过 attached 资源关闭。", flush=True)
else:
    try:
        def close(*args):
            r = subprocess.run([shutil.which("herdr") or "herdr"] + list(args), stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
            if r.returncode != 0:
                print("[team] herdr 记录的 %s 已不存在，跳过。" % " ".join(args), flush=True)
        tabs = d.get("tabs") or []
        if tabs:
            for t in reversed(tabs):
                close("tab", "close", t)
        else:
            for p in reversed(d.get("panes") or []):
                close("pane", "close", p)
    except Exception as e:
        print("[team] attached 资源关闭异常（%s：%s），跳过剩余资源。" % (type(e).__name__, e), flush=True)
'
}

_agent_start_probe() {  # $1=name：agent start 非零退出后立即探测一次——已注册（not_ready/冷启动/trust 屏）
                        # 返回 0 照旧进入就绪轮询；查询报错（未注册，硬失败）返回 1
  herdr agent get "$1" >/dev/null 2>&1
}

# 等待 herdr agent 就绪（interactive_ready 且 idle）：容忍 CLI 冷启动慢与首次 trust 确认屏
# （read 到 "trust this folder" 时自动 send-keys Down+Enter 选择信任），上限约 6 分钟
wait_herdr_ready() {
  local name="$1" out ready trust i=0
  while [ "$i" -lt 72 ]; do                    # 72×5s ≈ 6 分钟上限；纯 bash 计数，不依赖 seq
    i=$((i + 1))
    out=$(herdr agent get "$name" 2>/dev/null) || { sleep 5; continue; }
    ready=$(malp_python -c 'import json,sys
d=json.load(sys.stdin)
a=d.get("result",{}).get("agent",{})
print("yes" if a.get("interactive_ready") and a.get("agent_status") == "idle" else "no")' <<<"$out" 2>/dev/null) || ready=no
    [ "$ready" = "yes" ] && return 0
    trust=$(herdr agent read "$name" 2>/dev/null || true)
    case "$trust" in
      *"trust this folder"*) herdr agent send-keys "$name" Down Enter >/dev/null 2>&1 ;;
    esac
    sleep 5
  done
  echo "[team] herdr agent $name 启动超时（6 分钟未就绪）" >&2
  return 1
}

start_herdr_agent() {  # $1=name  $2=prompt  $3=pane(可选)  $4=该 agent 的 cli  $5=role  $6=实际生效模型（空=未指定）
  local name="$1" prompt="$2" cli="$4" model="${6:-}"
  if [ -n "$model" ]; then
    # 模型名恒为单个 argv（数组展开不经 shell 二次展开），位于命令行末尾（提案第 2 节）；
    # 非零退出时立即探测一次：已注册照旧轮询（冷启动容忍），未注册则快速回滚（提案第 3 节）
    herdr agent start "$name" --kind "$cli" --pane "${3:-}" --timeout 120000 -- --model "$model" >/dev/null 2>&1 \
      || { _agent_start_probe "$name" || { _herdr_fail; return 1; }; }
  else
    herdr agent start "$name" --kind "$cli" --pane "${3:-}" --timeout 120000 >/dev/null 2>&1 \
      || { _agent_start_probe "$name" || { _herdr_fail; return 1; }; }   # 未指定模型：不得出现 -- 段（现状回归）
  fi
  wait_herdr_ready "$name" || { _herdr_fail; return 1; }
  herdr agent prompt "$name" "$prompt" >/dev/null 2>&1 \
    || { echo "[team] herdr prompt 注入失败（${name}）" >&2; _herdr_fail; return 1; }
  state_update agent "$name" "${5:-}" "$cli" "$model" "${3:-}"   # 注册成功，即时更新状态文件（含实际生效模型）
  if [ -n "$model" ]; then
    echo "[team] ${name}（${cli} · ${model}）就绪并已注入上岗词。"
  else
    echo "[team] ${name}（${cli}）就绪并已注入上岗词。"   # 未指定模型：与现状逐字一致
  fi
}

exec_cli_at() {  # $1=执行编号(1-based)：--exec-cli 逗号列表按编号轮流，否则全体用 --cli
  if [ "${#EXEC_CLIS[@]}" -gt 0 ]; then
    printf '%s' "${EXEC_CLIS[$(( ($1 - 1) % ${#EXEC_CLIS[@]} ))]}"
  else
    printf '%s' "$CLI"
  fi
}

exec_model_at() {  # $1=执行编号(1-based)：--exec-model 列表按编号轮流（继承 --model 已并入列表）；空=未指定
  if [ "${#EXEC_MODELS[@]}" -gt 0 ]; then
    printf '%s' "${EXEC_MODELS[$(( ($1 - 1) % ${#EXEC_MODELS[@]} ))]}"
  fi
}

# 手动清单启动命令：--cmd-template 显式时统一模板，否则按该 agent 的 CLI 缺省；
# 上岗词内联替换 {prompt} 占位（双引号转义；不用 printf 当模板引擎——无 % 转换符会忽略参数）；
# 模型参数（提案第 2 节）：缺省模板拼 --model '<模型>'（POSIX 单引号包裹、内部 ' 替换为 '\''）；
# 显式模板经 {model} 占位展开（无模型为空串），模板不含 {model} 且指定了模型则提示未生效
build_cmd() {  # $1=cli  $2=prompt 原文  $3=该 agent 实际生效模型（空=未指定）
  local cli="$1" prompt="$2" model="${3:-}" tmpl esc em mrep
  if [ -n "$CMD_TEMPLATE" ]; then
    tmpl="$CMD_TEMPLATE"
    if [ -n "$model" ]; then
      mrep="'\\''"   # 单引号的 POSIX 转义值也先落变量，避免 Bash 3.2 保留替换段反斜杠
      em="${model//\'/$mrep}"   # 内部 ' 替换为 '\''
      mrep="--model '$em'"   # 先构造替换值：Bash 3.2 会把替换段里的 \' 留成字面反斜杠
      case "$tmpl" in
        *"{model} "*)
          # {model} 连同其后紧邻的一个空白整体替换（监督条目 11 问询 11-1 裁决 (a)）：
          # 有模型时展开为 --model '<模型>' 加一个空格，使模板自带空格不残留双空格
          tmpl="${tmpl//\{model\} /$mrep }" ;;
        *" {model}"*)
          tmpl="${tmpl// \{model\}/ $mrep}" ;;   # 后无空白则连同其前一个空白
        *"{model}"*)
          tmpl="${tmpl//\{model\}/$mrep}" ;;
        *)
          echo "[team] --cmd-template 未包含 {model} 占位，模型参数未生效" >&2 ;;
      esac
    else
      case "$tmpl" in
        *"{model} "*) tmpl="${tmpl//\{model\} /}" ;;      # 无模型：连同后继空白整体为空串
        *" {model}"*) tmpl="${tmpl// \{model\}/}" ;;
        *"{model}"*)  tmpl="${tmpl//\{model\}/}" ;;
      esac
    fi
  elif [ -n "$model" ]; then
    mrep="'\\''"
    em="${model//\'/$mrep}"
    tmpl="$cli --model '$em' \"{prompt}\""
  else
    tmpl="$cli \"{prompt}\""   # 不传模型：与现状逐字一致（不含 --model）
  fi
  esc="${prompt//\"/\\\"}"
  printf '%s' "${tmpl//\{prompt\}/$esc}"
}

# 执行 agent 的承载 pane：tab 布局新建标签页；split 布局在 root 窗口纵向分屏（同屏共视）
exec_pane() {  # $1=workspace_id  $2=承载 pane（tab 布局传 root_pane）  $3=执行编号 → 输出新 pane_id
  local pane_json tid
  if [ "$LAYOUT" = split ]; then
    pane_json=$(herdr pane split "$2" --direction down --ratio 0.5 --cwd "$DIR" 2>/dev/null) \
      || { echo "[team] herdr pane split 失败（执行 #$3）" >&2; _herdr_fail; return 1; }
    pane_id=$(json_get "$pane_json" 'd["result"]["pane"]["pane_id"]') || { _herdr_fail; return 1; }
    state_update pane "$pane_id"   # 即时更新状态文件（提案第 4 节）
    printf '%s' "$pane_id"
  else
    pane_json=$(herdr tab create --workspace "$1" --cwd "$DIR" --label "malp-exec-$3" 2>/dev/null) \
      || { echo "[team] herdr tab 创建失败（执行 #$3）" >&2; _herdr_fail; return 1; }
    tid=$(json_get "$pane_json" 'd["result"]["tab"]["tab_id"]') || { _herdr_fail; return 1; }
    pane_id=$(json_get "$pane_json" 'd["result"]["root_pane"]["pane_id"]') || { _herdr_fail; return 1; }
    state_update tab "$tid" "$pane_id"   # tab 布局：tabs 记 tab id、panes 记承载 root pane
    printf '%s' "$pane_id"
  fi
}

# 附着启动（add-team-model-attach-restart，提案第 3 节）：锚点 pane 永不被 agent 占用、永不关闭
launch_herdr_attach() {
  local ws_json ws_id="" pane_id carry i arch_pane tid
  # tab 布局的工作区 id 解析（撞名检查之前、先于任何 tab create 与 agent start）：HERDR_WORKSPACE_ID
  # 优先，缺失经 herdr pane get <锚点> 只读解析；仍取不到 exit 2（提案第 1 节）
  if [ "$LAYOUT" = tab ]; then
    ws_id="${HERDR_WORKSPACE_ID:-}"
    if [ -z "$ws_id" ]; then
      ws_json=$(herdr pane get "$ANCHOR" 2>/dev/null) || ws_json=""
      [ -n "$ws_json" ] && ws_id=$(json_get "$ws_json" 'd["result"]["pane"]["workspace_id"]') || ws_id=""
    fi
    [ -n "$ws_id" ] || { echo "[team] 无法解析附着工作区 id：--workspace current + --layout tab 需要 HERDR_WORKSPACE_ID，或锚点 pane 可经 herdr pane get 查询" >&2; exit 2; }
  else
    # split 布局：初始状态也记录 HERDR_WORKSPACE_ID（有则记，无则空串，不为此发起 pane get）
    ws_id="${HERDR_WORKSPACE_ID:-}"
  fi
  preflight_check "$SEG" "$EXEC_N" || return 1
  # 解析出锚点（附着前置确认）后立即写 attached 初始状态（提案第 4 节）：
  # split 布局无工作区 id 留空串且不为此发起 pane get
  state_init attached "$ws_id" "$ANCHOR" "$START_ARGS_JSON" || { echo "[team] 状态文件初始写入失败" >&2; return 1; }
  if [ "$LAYOUT" = split ]; then
    # split 布局：先从锚点分屏出架构师 pane，再链式向下分屏；锚点永不占用（--no-focus 不抢焦点）
    ws_json=$(herdr pane split "$ANCHOR" --direction down --ratio 0.5 --cwd "$DIR" --no-focus 2>/dev/null) \
      || { echo "[team] herdr pane split 失败（架构师）" >&2; _herdr_fail; return 1; }
    arch_pane=$(json_get "$ws_json" 'd["result"]["pane"]["pane_id"]') || { _herdr_fail; return 1; }
    state_update pane "$arch_pane" || return 1
    start_herdr_agent "malp-${SEG}-arch" "$ARCH_PROMPT" "$arch_pane" "$ARCH_CLI" "arch" "$ARCH_MODEL_F" || return 1
    i=1
    carry="$arch_pane"   # 每个执行 pane 从上一个新建 pane 下分（提案第 3 节）
    while [ "$i" -le "$EXEC_N" ]; do
      ws_json=$(herdr pane split "$carry" --direction down --ratio 0.5 --cwd "$DIR" --no-focus 2>/dev/null) \
        || { echo "[team] herdr pane split 失败（执行 #${i}）" >&2; _herdr_fail; return 1; }
      pane_id=$(json_get "$ws_json" 'd["result"]["pane"]["pane_id"]') || { _herdr_fail; return 1; }
      state_update pane "$pane_id" || return 1
      carry="$pane_id"
      start_herdr_agent "malp-${SEG}-exec-$i" "$EXEC_PROMPT" "$pane_id" "$(exec_cli_at "$i")" "exec" "$(exec_model_at "$i")" || return 1
      i=$((i + 1))
    done
  else
    # tab 布局：架构师与每个执行 agent 各一次 tab create（--no-focus）
    ws_json=$(herdr tab create --workspace "$ws_id" --cwd "$DIR" --label "malp-arch" --no-focus 2>/dev/null) \
      || { echo "[team] herdr tab 创建失败（架构师）" >&2; _herdr_fail; return 1; }
    tid=$(json_get "$ws_json" 'd["result"]["tab"]["tab_id"]') || { _herdr_fail; return 1; }
    arch_pane=$(json_get "$ws_json" 'd["result"]["root_pane"]["pane_id"]') || { _herdr_fail; return 1; }
    state_update tab "$tid" "$arch_pane" || return 1
    start_herdr_agent "malp-${SEG}-arch" "$ARCH_PROMPT" "$arch_pane" "$ARCH_CLI" "arch" "$ARCH_MODEL_F" || return 1
    i=1
    while [ "$i" -le "$EXEC_N" ]; do
      ws_json=$(herdr tab create --workspace "$ws_id" --cwd "$DIR" --label "malp-exec-$i" --no-focus 2>/dev/null) \
        || { echo "[team] herdr tab 创建失败（执行 #${i}）" >&2; _herdr_fail; return 1; }
      tid=$(json_get "$ws_json" 'd["result"]["tab"]["tab_id"]') || { _herdr_fail; return 1; }
      pane_id=$(json_get "$ws_json" 'd["result"]["root_pane"]["pane_id"]') || { _herdr_fail; return 1; }
      state_update tab "$tid" "$pane_id" || return 1
      start_herdr_agent "malp-${SEG}-exec-$i" "$EXEC_PROMPT" "$pane_id" "$(exec_cli_at "$i")" "exec" "$(exec_model_at "$i")" || return 1
      i=$((i + 1))
    done
  fi
  echo "[team] 团队就绪（attached，锚点 ${ANCHOR}）：架构师读 GOAL.md 规划依赖图 → 拆单派单；执行按 R8 自动取任务。收工 team.sh stop。"
}

launch_herdr() {
  if [ "$WS_MODE" = current ]; then
    launch_herdr_attach || return 1   # 附着当前窗口（提案第 3 节）
    return 0
  fi
  local ws_json ws_id="" root_pane pane_id carry i
  preflight_check "$SEG" "$EXEC_N" || return 1   # 撞名检查：先于工作区创建与任何 pane / tab 创建
  ws_json=$(herdr workspace create --label "malp-${DIR##*/}" --cwd "$DIR" --no-focus 2>/dev/null) || { echo "[team] herdr workspace 创建失败" >&2; return 1; }
  ws_id=$(json_get "$ws_json" 'd["result"]["workspace"]["workspace_id"]') || { _herdr_fail; return 1; }
  state_init owned "$ws_id" "" "$START_ARGS_JSON" || { _herdr_fail; return 1; }   # 创建工作区后立即写入初始状态（提案第 4 节）
  root_pane=$(json_get "$ws_json" 'd["result"]["root_pane"]["pane_id"]') || { _herdr_fail; return 1; }
  echo "[team] herdr 工作区已建：${ws_id}（label malp-${DIR##*/}，布局 ${LAYOUT}，隔离于现有工作区）"
  start_herdr_agent "malp-${SEG}-arch" "$ARCH_PROMPT" "$root_pane" "$ARCH_CLI" "arch" "$ARCH_MODEL_F" || return 1
  i=1
  carry="$root_pane"   # split 布局链式分屏：每个执行 pane 从上一个 pane 下分（高度均匀）；tab 布局不用
  while [ "$i" -le "$EXEC_N" ]; do
    pane_id=$(exec_pane "$ws_id" "$carry" "$i") || return 1
    carry="$pane_id"
    start_herdr_agent "malp-${SEG}-exec-$i" "$EXEC_PROMPT" "$pane_id" "$(exec_cli_at "$i")" "exec" "$(exec_model_at "$i")" || return 1
    i=$((i + 1))
  done
  echo "[team] 团队就绪（herdr 工作区 ${ws_id}）：架构师读 GOAL.md 规划依赖图 → 拆单派单；执行按 R8 自动取任务。收工 team.sh stop。"
}

launch_manual() {
  local i
  if [ "$WS_MODE" = current ]; then   # auto 信道降级落手动清单：附着参数无处生效，须明示
    echo "[team] 附着参数在手动清单下不生效"
  fi
  echo "[team] herdr 不可用——以下为手动启动命令清单（逐条执行）："
  echo "  1) 架构师（${ARCH_CLI}）："
  echo "     cd $DIR && $(build_cmd "$ARCH_CLI" "$ARCH_PROMPT" "$ARCH_MODEL_F")"
  i=1
  while [ "$i" -le "$EXEC_N" ]; do
    echo "  $((i + 1))) 执行 agent #${i}（$(exec_cli_at "$i")）："
    echo "     cd $DIR && $(build_cmd "$(exec_cli_at "$i")" "$EXEC_PROMPT" "$(exec_model_at "$i")")"
    i=$((i + 1))
  done
  echo "[team] 清单即交付（架构师规划 → 拆单派单 → 执行按 R8 自动取任务 → 复验归档 → 交付汇报）。"
}

case "${1:-}" in
  start)
    shift || true
    START_ARGS_JSON="$(start_args_json "$@")"   # 原始 start 参数（不含子命令名）序列化，供 restart 复用
    CMD_TEMPLATE=""
    while [ $# -gt 0 ]; do
      case "$1" in
        --goal) GOAL="${2:-}"; [ -n "$GOAL" ] || usage; GOAL_EXPLICIT=1; shift 2 ;;
        --exec) EXEC_N="${2:-}"; case "$EXEC_N" in ''|*[!0-9]*|0) usage;; esac; shift 2 ;;
        --architect) [ -n "${2:-}" ] || usage; shift 2 ;;   # 保留参数兼容，仅展示用
        --cli) CLI="${2:-}"; valid_cli "$CLI" || usage; shift 2 ;;
        --arch-cli) ARCH_CLI="${2:-}"; [ -n "$ARCH_CLI" ] || usage; valid_cli "$ARCH_CLI" || usage; shift 2 ;;
        --exec-cli) EXEC_CLI="${2:-}"; [ -n "$EXEC_CLI" ] || usage; shift 2 ;;
        --channel) CHANNEL="${2:-}"; case "$CHANNEL" in auto|herdr|manual) ;; *) usage;; esac; shift 2 ;;
        --layout) LAYOUT="${2:-}"; case "$LAYOUT" in tab|split) ;; *) usage;; esac; shift 2 ;;
        --cmd-template) CMD_TEMPLATE="${2:-}"; [ -n "$CMD_TEMPLATE" ] || usage; shift 2 ;;
        --model) MODEL="${2:-}"; [ -n "$MODEL" ] || usage; shift 2 ;;
        --arch-model) ARCH_MODEL="${2:-}"; [ -n "$ARCH_MODEL" ] || usage; shift 2 ;;
        --exec-model) EXEC_MODEL="${2:-}"; [ -n "$EXEC_MODEL" ] || usage; shift 2 ;;
        --workspace) WS_MODE="${2:-}"; case "$WS_MODE" in new|current) ;; *) usage;; esac; shift 2 ;;
        --pane) PANE="${2:-}"; [ -n "$PANE" ] || usage; shift 2 ;;
        --name-prefix) NAME_PREFIX="${2:-}"; [ -n "$NAME_PREFIX" ] || usage; shift 2 ;;
        *) usage ;;
      esac
    done
    malp_find_python   # 解释器发现（提案第 2 节）：参数解析后、任何校验与副作用之前；失败以 2 退出
    [ "$LAYOUT" = split ] && [ "$CHANNEL" = manual ] && { echo "[team] --layout split 仅 herdr 信道适用（manual 无窗口概念）" >&2; exit 2; }
    # —— 新参数校验（add-team-model-attach-restart）：全部先于写 GOAL.md、写状态文件
    #    与任何有副作用的 herdr 调用；校验失败一律走既有 usage（exit 2）。
    if [ -n "$MODEL" ]; then valid_model "$MODEL" || usage; fi            # 未传不校验；非空即须合法
    if [ -n "$ARCH_MODEL" ]; then valid_model "$ARCH_MODEL" || usage; fi
    if [ -n "$EXEC_MODEL" ]; then
      # 逗号列表空项非法：末尾空项会被 read -ra 丢弃（须在此判定），首项与中间空项保留在
      # 数组中、由下方 for 循环的 valid_model 空值校验兜住——故首逗号分支（,*）与相邻逗号
      # 分支（*,*,,*）不在此判定，仅保留末尾逗号分支（行为不变，条目 #20 去冗余）
      case "$EXEC_MODEL" in
        *,) usage ;;
      esac
      EXEC_MODELS=()
      IFS=',' read -r -a EXEC_MODELS <<< "$EXEC_MODEL"
      for m in "${EXEC_MODELS[@]}"; do
        valid_model "$m" || usage
      done
    fi
    if [ -n "$PANE" ] && [ "$WS_MODE" = new ]; then usage; fi                        # --pane 与 --workspace new 同时出现
    if [ "$WS_MODE" = current ] && [ "$CHANNEL" = manual ]; then usage; fi           # 附着与显式手动清单互斥（manual 只能显式传入）
    if [ -n "$NAME_PREFIX" ] && [ -z "$(sanitize_seg "$NAME_PREFIX")" ]; then usage; fi   # 净化后为空
    # 附着锚点解析（add-team-model-attach-restart，提案第 3 节；先于写 GOAL.md 与任何副作用）：
    # --pane 显式值优先，其次 HERDR_ENV=1 且 HERDR_PANE_ID 非空时取该值；都取不到则 exit 2 并
    # 提示改用 --pane 或 --workspace new；任何情况下不读取、不猜测 UI 焦点 pane。
    # 显式 herdr 信道不再探查 status server（该信道随后自会校验 herdr 可用性，条目 #15 H3）；
    # --channel auto 维持探查：herdr 服务不可用时锚点解析留待信道降级路径处理（auto 落手动
    # 清单并提示附着参数不生效，提案第 1 节）
    if [ "$WS_MODE" = current ]; then
      if [ -n "$PANE" ]; then
        ANCHOR="$PANE"
      elif [ "$CHANNEL" = herdr ] || { command -v herdr >/dev/null 2>&1 && herdr status server 2>/dev/null | grep -q "^status: running"; }; then
        if [ "${HERDR_ENV:-}" = "1" ] && [ -n "${HERDR_PANE_ID:-}" ]; then
          ANCHOR="$HERDR_PANE_ID"
        else
          echo "[team] 无法确定附着锚点：--workspace current 需要显式 --pane，或在 herdr 会话内（HERDR_PANE_ID）调用；也可改用 --workspace new" >&2
          exit 2
        fi
      fi
    fi
    # 项目级命名（add-team-model-attach-restart）：agent 名 malp-<项目段>-arch / malp-<项目段>-exec-<N>；
    # 项目段取 --name-prefix 或仓库根目录名净化派生；工作区 label 维持 malp-<原始目录名>，不随前缀变化
    if [ -n "$NAME_PREFIX" ]; then
      SEG="$(derive_seg "$NAME_PREFIX" "")"
    else
      SEG="$(derive_seg "${DIR##*/}" "proj")"
    fi
    # 模型继承与轮换（add-team-model-attach-restart，提案第 2 节）：--model 为全体缺省，
    # --arch-model 继承 --model；--exec-model 逗号列表按执行编号轮流（EXEC_MODELS 已在校验拆出），
    # 未显式 --exec-model 时执行全体继承 --model；轮换写法参照 exec_cli_at，不新建机制
    if [ -n "$ARCH_MODEL" ]; then ARCH_MODEL_F="$ARCH_MODEL"; else ARCH_MODEL_F="$MODEL"; fi
    if [ -z "$EXEC_MODEL" ] && [ -n "$MODEL" ]; then
      EXEC_MODELS=("$MODEL")
    elif [ -z "$EXEC_MODEL" ]; then
      EXEC_MODELS=()
    fi
    EXEC_CLIS=()
    if [ -n "$EXEC_CLI" ]; then
      IFS=',' read -r -a EXEC_CLIS <<< "$EXEC_CLI"
      for c in "${EXEC_CLIS[@]}"; do
        valid_cli "$c" || { echo "[team] --exec-cli 取值非法：${c}（允许 claude|codex|gemini）" >&2; exit 2; }
      done
    fi
    [ -n "$ARCH_CLI" ] || ARCH_CLI="$CLI"
    TPL="$(find_templates)"
    [ -n "$TPL" ] || { echo "team.sh: 未找到模板（项目内 agent-collab/templates/ 缺失；可设 MALP_TEMPLATES 指定或先跑 init 铺设）" >&2; exit 2; }
    ARCH_PROMPT="$(section_prompt "$TPL" "架构")"
    EXEC_PROMPT="$(section_prompt "$TPL" "执行")"
    [ -n "$ARCH_PROMPT" ] && [ -n "$EXEC_PROMPT" ] || { echo "team.sh: onboarding.md 缺架构/执行上岗词小节" >&2; exit 2; }

    # ① 目标落盘（add-team-model-attach-restart：--goal 可省略——显式 --goal 维持整文件覆盖写入；
    #    省略且已有 GOAL.md 则复用不改写，回显「# 目标」段首行并提示；省略且文件不存在则 usage）
    if [ "$GOAL_EXPLICIT" = 1 ]; then
      printf '# 目标\n\n%s\n\n# 约束\n\n无\n\n（%s 由 team.sh 写入）\n' "$GOAL" "$(date -u +%FT%TZ)" > "$COLLAB/GOAL.md"
      echo "[team] 目标已落盘：$COLLAB/GOAL.md"
    elif [ -f "$COLLAB/GOAL.md" ]; then
      echo "[team] 复用已有 GOAL.md（$(goal_first_line)）；修改目标请显式 --goal"
    else
      usage
    fi

    # ② 拉起信道：缺省 auto（两跳降级链）；显式 --channel 只走该信道，失败即报错不静默降级
    if [ "$CHANNEL" = "auto" ]; then
      echo "[team] 拉起信道：auto（herdr 缺省优先；降级链 herdr → 手动清单）"
      if command -v herdr >/dev/null 2>&1 && herdr status server 2>/dev/null | grep -q "^status: running" && launch_herdr; then
        :
      else
        launch_manual
      fi
    else
      echo "[team] 拉起信道：${CHANNEL}（显式指定——不可用即报错，不静默降级）"
      case "$CHANNEL" in
        herdr)
          # herdr 可用性由 launch_herdr 的首个 herdr 调用（preflight 存活名单）校验——不可用即
          # 规则 4 保守退出，不降级（条目 #15 H3：校验阶段与显式信道不再探查 status server）
          if command -v herdr >/dev/null 2>&1; then
            launch_herdr || { echo "[team] herdr 拉起失败（--channel herdr，不降级）" >&2; exit 1; }
          else
            echo "[team] herdr 不可用（未安装或 server 未 running）——--channel herdr 不降级" >&2
            exit 1
          fi ;;
        manual) launch_manual ;;
      esac
    fi
    ;;
  stop)
    # stop 路由（add-team-model-attach-restart，提案第 5 节）：状态文件存在且 mode 为 owned →
    # 只关闭其记录的工作区，不关闭其他工作区；记录的 id 已不存在 → 跳过提示、不中断；
    # 状态文件不存在 → 回退既有行为（按 label malp-<项目名> 查找并关闭）。
    # 两种情况都照旧执行 watch.sh stop 并清理状态文件。attached 模式 stop 由后续条目实现。
    # ai-manage-team-lifecycle：stop 前把状态文件备份为 .last，供 restart 复用参数；
    # 关闭后输出本次关闭的 agent 名列表。
    if command -v herdr >/dev/null 2>&1 && herdr status server 2>/dev/null | grep -q "^status: running"; then
      malp_find_python   # 解释器发现（提案第 2 节）：herdr 可用分支内、状态文件判定之前——stop 的
                         # owned/attached/回退三条路径都要经 malp_python 读状态文件或解析 herdr JSON
      if [ -f "$STATE_FILE" ]; then
        cp "$STATE_FILE" "$STATE_FILE.last"   # 备份上次参数供 restart 复用
        CLOSED_NAMES=$(STATE_FILE="$STATE_FILE" malp_python -c '
import json, os
try:
    with open(os.environ["STATE_FILE"], encoding="utf-8") as f:
        d = json.load(f)
    print("、".join(str(a.get("name", "")) for a in d.get("agents", []) if a.get("name")))
except Exception:
    print("")')
        WS_ID="$(_state_owned_ws)"
        if [ -n "${WS_ID:-}" ]; then
          if herdr workspace close "$WS_ID" >/dev/null 2>&1; then
            echo "[team] herdr 工作区 $WS_ID 已关闭。"
          else
            echo "[team] herdr 工作区 $WS_ID 已不存在，跳过。"
          fi
        else
          _stop_attached   # mode 为 attached：按记录逆序 tab / pane 清理（提案第 5 节）
        fi
        rm -f "$STATE_FILE"   # owned 与 attached 两种模式都照旧清理状态文件
      else
        WS_ID=$(herdr workspace list 2>/dev/null | malp_python -c '
import json,sys
try:
    d=json.load(sys.stdin)
    for w in d["result"].get("workspaces", []):
        if str(w.get("label","")) == "malp-" + sys.argv[1]:
            print(w["workspace_id"]); break
except Exception:
    pass' "${DIR##*/}") || WS_ID=""
        if [ -n "${WS_ID:-}" ]; then
          herdr workspace close "$WS_ID" >/dev/null 2>&1 && echo "[team] herdr 工作区 $WS_ID 已关闭。"
        fi
      fi
    else
      # herdr 不可用（未安装或 server 未 running）：工作区关闭跳过，仍须清理状态文件（提案第 5 节）
      if [ -f "$STATE_FILE" ]; then
        cp "$STATE_FILE" "$STATE_FILE.last"
        echo "[team] herdr 不可用，仅清理状态文件"
        rm -f "$STATE_FILE"
      fi
    fi
    bash "$COLLAB/scripts/watch.sh" stop >/dev/null 2>&1 || true
    if [ -n "${CLOSED_NAMES:-}" ]; then
      echo "[team] 已关闭 agents：${CLOSED_NAMES}"
    fi
    echo "[team] 已停止（工作区与 watch 已清理）。"
    ;;
  status)
    # 读取 .team-state.json 并以机器可解析 JSON 输出；无状态文件时给出空团队提示（ai-manage-team-lifecycle）
    if [ -f "$STATE_FILE" ]; then
      cat "$STATE_FILE"
    else
      echo '{"mode":null,"anchor_pane":null,"workspace_id":null,"panes":[],"tabs":[],"agents":[],"note":"无运行中团队"}'
    fi
    ;;
  restart)
    # 复用 .team-state.json.last 中保留的上一次 start 参数重新拉起（ai-manage-team-lifecycle）
    if [ ! -f "$STATE_FILE.last" ]; then
      echo "[team] 无 .team-state.json.last，无法重启——请先用 team.sh start 拉起团队" >&2
      exit 1
    fi
    malp_find_python
    tmpfile=$(mktemp)
    STATE_FILE="$STATE_FILE" COLLAB="$COLLAB" malp_python -c '
import json, os, sys
state_path = os.environ["STATE_FILE"] + ".last"
collab = os.environ["COLLAB"]
try:
    with open(state_path, encoding="utf-8") as f:
        d = json.load(f)
except Exception as e:
    print("[team] .team-state.json.last 无法解析：%s" % e, file=sys.stderr)
    sys.exit(1)
args = d.get("start_args") or []
if not isinstance(args, list) or not args:
    print("[team] .team-state.json.last 中无 start_args，无法重启", file=sys.stderr)
    sys.exit(1)
# 若 GOAL.md 已存在，过滤掉 --goal 及其取值以复用既有目标
goal_idx = None
for i, a in enumerate(args):
    if a == "--goal":
        goal_idx = i
        break
if goal_idx is not None and os.path.isfile(os.path.join(collab, "GOAL.md")):
    args = args[:goal_idx] + args[goal_idx + 2:]
for a in args:
    print(a)
' > "$tmpfile"
    rc=$?
    if [ "$rc" -ne 0 ]; then rm -f "$tmpfile"; exit "$rc"; fi
    args=()
    while IFS= read -r line; do args+=("$line"); done < "$tmpfile"
    rm -f "$tmpfile"
    bash "$0" start "${args[@]}"
    ;;
  *) usage ;;
esac
