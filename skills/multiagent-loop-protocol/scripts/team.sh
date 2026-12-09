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

CLI="claude"; EXEC_N=1; GOAL=""; ARCH_CLI=""; EXEC_CLI=""; CHANNEL="auto"; LAYOUT="tab"
MODEL=""; ARCH_MODEL=""; EXEC_MODEL=""; WS_MODE="new"; PANE=""; NAME_PREFIX=""   # WS_MODE 缺省 new：未传时与显式 new 完全等价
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
  printf '%s' "$1" | python3 -c 'import re,sys
s = sys.stdin.read().lower()
s = re.sub(r"[^a-z0-9_-]", "-", s)
s = re.sub(r"-+", "-", s).strip("-")
print(s, end="")'
}
usage() {   # 纯 builtin echo——精简 PATH 下 cat 不可用时 usage 仍能正确 exit 2
  echo >&2 "用法：team.sh start --goal \"<目标>\" [--exec N] [--cli claude|codex|gemini]"
  echo >&2 "                    [--arch-cli <cli>] [--exec-cli <cli[,cli...]>]"
  echo >&2 "                    [--channel auto|herdr|manual] [--layout tab|split] [--cmd-template <模板>] | stop"
  echo >&2 "  --cli          全体 agent 的 CLI 缺省（claude，可 codex/gemini）"
  echo >&2 "  --arch-cli     架构师 CLI（缺省继承 --cli）"
  echo >&2 "  --exec-cli     执行 agent CLI（缺省继承 --cli）；逗号列表按编号轮流（claude,codex…循环）"
  echo >&2 "  --channel      拉起信道：auto（缺省，两跳降级链 herdr→手动清单）|"
  echo >&2 "                 herdr|manual（显式指定——该信道不可用即报错，不静默降级）"
  echo >&2 "  --layout       tab（缺省，每 agent 独立标签页）| split（root 窗口纵向分屏同屏共视，仅 herdr）"
  echo >&2 "  --cmd-template 手动清单启动命令模板（{prompt} 占位；仅 manual 信道使用）"
  exit 2
}

# —— herdr：专用 workspace 隔离 + agent start + prompt 注入。单步失败清理 workspace 后返回 1 由调用方降级。
json_get() { python3 -c "import json,sys;d=json.load(sys.stdin);print(eval(sys.argv[1]))" "$2" <<<"$1"; }

_herdr_fail() {
  [ -n "${ws_id:-}" ] && herdr workspace close "$ws_id" >/dev/null 2>&1
  echo "[team] herdr 拉起失败，降级下一信道" >&2
  return 1
}

# 等待 herdr agent 就绪（interactive_ready 且 idle）：容忍 CLI 冷启动慢与首次 trust 确认屏
# （read 到 "trust this folder" 时自动 send-keys Down+Enter 选择信任），上限约 6 分钟
wait_herdr_ready() {
  local name="$1" out ready trust i=0
  while [ "$i" -lt 72 ]; do                    # 72×5s ≈ 6 分钟上限；纯 bash 计数，不依赖 seq
    i=$((i + 1))
    out=$(herdr agent get "$name" 2>/dev/null) || { sleep 5; continue; }
    ready=$(python3 -c 'import json,sys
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

start_herdr_agent() {  # $1=name  $2=prompt  $3=pane(可选；空则复用已注册 agent)  $4=该 agent 的 cli
  local name="$1" prompt="$2" cli="$4"
  herdr agent start "$name" --kind "$cli" --pane "${3:-}" --timeout 120000 >/dev/null 2>&1 || true   # 慢启动/trust 屏报 not_ready，agent 可能已注册，由 wait 兜底
  wait_herdr_ready "$name" || { _herdr_fail; return 1; }
  herdr agent prompt "$name" "$prompt" >/dev/null 2>&1 \
    || { echo "[team] herdr prompt 注入失败（$name）" >&2; _herdr_fail; return 1; }
  echo "[team] $name（$cli）就绪并已注入上岗词。"
}

exec_cli_at() {  # $1=执行编号(1-based)：--exec-cli 逗号列表按编号轮流，否则全体用 --cli
  if [ "${#EXEC_CLIS[@]}" -gt 0 ]; then
    printf '%s' "${EXEC_CLIS[$(( ($1 - 1) % ${#EXEC_CLIS[@]} ))]}"
  else
    printf '%s' "$CLI"
  fi
}

# 手动清单启动命令：--cmd-template 显式时统一模板，否则按该 agent 的 CLI 缺省；
# 上岗词内联替换 {prompt} 占位（双引号转义；不用 printf 当模板引擎——无 % 转换符会忽略参数）
build_cmd() {  # $1=cli  $2=prompt 原文
  local cli="$1" prompt="$2" tmpl esc
  if [ -n "$CMD_TEMPLATE" ]; then tmpl="$CMD_TEMPLATE"; else tmpl="$cli \"{prompt}\""; fi
  esc="${prompt//\"/\\\"}"
  printf '%s' "${tmpl//\{prompt\}/$esc}"
}

# 执行 agent 的承载 pane：tab 布局新建标签页；split 布局在 root 窗口纵向分屏（同屏共视）
exec_pane() {  # $1=workspace_id  $2=承载 pane（tab 布局传 root_pane）  $3=执行编号 → 输出新 pane_id
  local pane_json
  if [ "$LAYOUT" = split ]; then
    pane_json=$(herdr pane split "$2" --direction down --ratio 0.5 --cwd "$DIR" 2>/dev/null) \
      || { echo "[team] herdr pane split 失败（执行 #$3）" >&2; _herdr_fail; return 1; }
    json_get "$pane_json" 'd["result"]["pane"]["pane_id"]' || { _herdr_fail; return 1; }
  else
    pane_json=$(herdr tab create --workspace "$1" --cwd "$DIR" --label "malp-exec-$3" 2>/dev/null) \
      || { echo "[team] herdr tab 创建失败（执行 #$3）" >&2; _herdr_fail; return 1; }
    json_get "$pane_json" 'd["result"]["root_pane"]["pane_id"]' || { _herdr_fail; return 1; }
  fi
}

launch_herdr() {
  local ws_json ws_id="" root_pane pane_id carry i
  ws_json=$(herdr workspace create --label "malp-${DIR##*/}" --cwd "$DIR" --no-focus 2>/dev/null) || { echo "[team] herdr workspace 创建失败" >&2; return 1; }
  ws_id=$(json_get "$ws_json" 'd["result"]["workspace"]["workspace_id"]') || { _herdr_fail; return 1; }
  root_pane=$(json_get "$ws_json" 'd["result"]["root_pane"]["pane_id"]') || { _herdr_fail; return 1; }
  echo "[team] herdr 工作区已建：$ws_id（label malp-${DIR##*/}，布局 $LAYOUT，隔离于现有工作区）"
  start_herdr_agent malp-arch "$ARCH_PROMPT" "$root_pane" "$ARCH_CLI" || return 1
  i=1
  carry="$root_pane"   # split 布局链式分屏：每个执行 pane 从上一个 pane 下分（高度均匀）；tab 布局不用
  while [ "$i" -le "$EXEC_N" ]; do
    pane_id=$(exec_pane "$ws_id" "$carry" "$i") || return 1
    carry="$pane_id"
    start_herdr_agent "malp-exec-$i" "$EXEC_PROMPT" "$pane_id" "$(exec_cli_at "$i")" || return 1
    i=$((i + 1))
  done
  echo "[team] 团队就绪（herdr 工作区 $ws_id）：架构师读 GOAL.md 规划依赖图 → 拆单派单；执行按 R8 自动取任务。收工 team.sh stop。"
}

launch_manual() {
  local i
  if [ "$WS_MODE" = current ]; then   # auto 信道降级落手动清单：附着参数无处生效，须明示
    echo "[team] 附着参数在手动清单下不生效"
  fi
  echo "[team] herdr 不可用——以下为手动启动命令清单（逐条执行）："
  echo "  1) 架构师（$ARCH_CLI）："
  echo "     cd $DIR && $(build_cmd "$ARCH_CLI" "$ARCH_PROMPT")"
  i=1
  while [ "$i" -le "$EXEC_N" ]; do
    echo "  $((i + 1))) 执行 agent #$i（$(exec_cli_at "$i")）："
    echo "     cd $DIR && $(build_cmd "$(exec_cli_at "$i")" "$EXEC_PROMPT")"
    i=$((i + 1))
  done
  echo "[team] 清单即交付（架构师规划 → 拆单派单 → 执行按 R8 自动取任务 → 复验归档 → 交付汇报）。"
}

case "${1:-}" in
  start)
    shift || true
    CMD_TEMPLATE=""
    while [ $# -gt 0 ]; do
      case "$1" in
        --goal) GOAL="${2:-}"; [ -n "$GOAL" ] || usage; shift 2 ;;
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
    [ -n "$GOAL" ] || usage
    [ "$LAYOUT" = split ] && [ "$CHANNEL" = manual ] && { echo "[team] --layout split 仅 herdr 信道适用（manual 无窗口概念）" >&2; exit 2; }
    # —— 新参数校验（add-team-model-attach-restart）：全部先于写 GOAL.md、写状态文件
    #    与任何有副作用的 herdr 调用；校验失败一律走既有 usage（exit 2）。
    if [ -n "$MODEL" ]; then valid_model "$MODEL" || usage; fi            # 未传不校验；非空即须合法
    if [ -n "$ARCH_MODEL" ]; then valid_model "$ARCH_MODEL" || usage; fi
    if [ -n "$EXEC_MODEL" ]; then
      # 逗号列表空项非法：bash read -ra 会丢弃末尾空项，空项以「相邻逗号 / 首尾逗号」判定
      case "$EXEC_MODEL" in
        *,*,,*|,*|*,) usage ;;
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
    EXEC_CLIS=()
    if [ -n "$EXEC_CLI" ]; then
      IFS=',' read -r -a EXEC_CLIS <<< "$EXEC_CLI"
      for c in "${EXEC_CLIS[@]}"; do
        valid_cli "$c" || { echo "[team] --exec-cli 取值非法：$c（允许 claude|codex|gemini）" >&2; exit 2; }
      done
    fi
    [ -n "$ARCH_CLI" ] || ARCH_CLI="$CLI"
    TPL="$(find_templates)"
    [ -n "$TPL" ] || { echo "team.sh: 未找到模板（项目内 agent-collab/templates/ 缺失；可设 MALP_TEMPLATES 指定或先跑 init 铺设）" >&2; exit 2; }
    ARCH_PROMPT="$(section_prompt "$TPL" "架构")"
    EXEC_PROMPT="$(section_prompt "$TPL" "执行")"
    [ -n "$ARCH_PROMPT" ] && [ -n "$EXEC_PROMPT" ] || { echo "team.sh: onboarding.md 缺架构/执行上岗词小节" >&2; exit 2; }

    # ① 目标落盘（幂等覆盖——同一团队同一次 start 的唯一目标）
    printf '# 目标\n\n%s\n\n# 约束\n\n无\n\n（%s 由 team.sh 写入）\n' "$GOAL" "$(date -u +%FT%TZ)" > "$COLLAB/GOAL.md"
    echo "[team] 目标已落盘：$COLLAB/GOAL.md"

    # ② 拉起信道：缺省 auto（两跳降级链）；显式 --channel 只走该信道，失败即报错不静默降级
    if [ "$CHANNEL" = "auto" ]; then
      echo "[team] 拉起信道：auto（herdr 缺省优先；降级链 herdr → 手动清单）"
      if command -v herdr >/dev/null 2>&1 && herdr status server 2>/dev/null | grep -q "^status: running" && launch_herdr; then
        :
      else
        launch_manual
      fi
    else
      echo "[team] 拉起信道：$CHANNEL（显式指定——不可用即报错，不静默降级）"
      case "$CHANNEL" in
        herdr)
          if command -v herdr >/dev/null 2>&1 && herdr status server 2>/dev/null | grep -q "^status: running"; then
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
    if command -v herdr >/dev/null 2>&1 && herdr status server 2>/dev/null | grep -q "^status: running"; then
      WS_ID=$(herdr workspace list 2>/dev/null | python3 -c '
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
    bash "$COLLAB/scripts/watch.sh" stop >/dev/null 2>&1 || true
    echo "[team] 已停止（工作区与 watch 已清理）。"
    ;;
  *) usage ;;
esac
