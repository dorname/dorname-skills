#!/usr/bin/env bash
# MALP 协作脚本免确认权限配置（add-permissions-setup）：为 claude / codex 一键配置协议脚本权限。
# 用法：permissions.sh [--tool claude|codex|both] [--project <dir>] [--remove] [--dry-run]
#   --tool    配置对象：claude / codex / both（缺省 both）
#   --project 目标项目目录（缺省从 $PWD 向上查找 agent-collab/，与 team.sh 同法）
#   --remove  撤销本脚本写入的配置（只删与常量集完全相同的条目 / managed 标记块）
#   --dry-run 只打印将做的变更，不落盘
# 两侧机制（语义不对称，输出均明示）：
#   claude → <项目>/.claude/settings.json 的 permissions.allow——命令级 glob 白名单
#   codex  → <项目>/.codex/config.toml——项目级策略（无命令级白名单：untrusted 已于 0.149 退役），
#            managed 标记：approval_policy 裸键插在首个 [table] 之前（TOML 顶层键不可落 table 后），
#            [sandbox_workspace_write] 块追加文件尾；仅 trusted 项目生效
# ⛔ 白名单纪律（硬编码常量）：条目集只含 MALP 协议脚本。绝不生成 git push / openlogos *
#    / 部署 / smoke 类条目——人类确认点必须永远弹确认，这是本脚本存在的前提而非副作用。
# 退出码：0 成功（含幂等无变化）/ 1 IO 或解析失败 / 2 用法错误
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

ALLOW_ENTRIES=(
  'Bash(bash agent-collab/scripts/team.sh*)'
  'Bash(bash */agent-collab/scripts/team.sh*)'
  'Bash(python3 agent-collab/scripts/lint.py*)'
  'Bash(python3 */agent-collab/scripts/lint.py*)'
  'Bash(bash agent-collab/scripts/watch.sh*)'
  'Bash(bash */agent-collab/scripts/watch.sh*)'
  'Bash(bash agent-collab/scripts/ask.sh*)'
  'Bash(bash */agent-collab/scripts/ask.sh*)'
  'Bash(bash agent-collab/scripts/worktree.sh*)'
  'Bash(bash */agent-collab/scripts/worktree.sh*)'
  'Bash(python3 agent-collab/scripts/worktree.sh*)'
  'Bash(python3 */agent-collab/scripts/worktree.sh*)'
  'Bash(bash agent-collab/scripts/malp *)'
  'Bash(bash */agent-collab/scripts/malp *)'
)
# worktree.sh 必入集（fix-e2e-findings 实证教训）：R8 要求并行任务先建 worktree——协议命令
# 在无人值守 agent 下弹确认 = 永久卡死（演练中 Codex 卡死 2 次）。
# install.sh 仍不入集：装机是 operator 交互场景，非无人值守 agent 命令。

TOOL="both"; PROJECT=""; REMOVE=0; DRY=0; CODEX_POLICY="never"
usage() {
  echo >&2 "用法：permissions.sh [--tool claude|codex|both] [--project <dir>] [--codex-policy on-request|never] [--remove] [--dry-run]"
  echo >&2 "  --codex-policy  codex 侧 approval_policy（缺省 never——无人值守 agent 必需，沙箱兜底；"
  echo >&2 "                  on-request 会对沙箱外命令弹确认，无人值守场景即死锁，仅交互使用时回退）"
  exit 2
}
while [ $# -gt 0 ]; do
  case "$1" in
    --tool) TOOL="${2:-}"; case "$TOOL" in claude|codex|both) ;; *) echo "[perm] --tool 取值非法：$TOOL" >&2; exit 2 ;; esac; shift 2 ;;
    --project) PROJECT="${2:-}"; [ -n "$PROJECT" ] || usage; shift 2 ;;
    --codex-policy) CODEX_POLICY="${2:-}"; case "$CODEX_POLICY" in on-request|never) ;; *) echo "[perm] --codex-policy 取值非法：$CODEX_POLICY" >&2; exit 2 ;; esac; shift 2 ;;
    --remove) REMOVE=1; shift ;;
    --dry-run) DRY=1; shift ;;
    -h|--help) usage ;;
    *) echo "[perm] 未知参数：$1" >&2; usage ;;
  esac
done

if [ -z "$PROJECT" ]; then
  PROJECT="$PWD"
  while [ ! -d "$PROJECT/agent-collab" ]; do
    [ "$PROJECT" = "/" ] && { echo "[perm] 未找到 agent-collab/（在协议项目内运行或 --project 指定）" >&2; exit 2; }
    PROJECT="$(dirname "$PROJECT")"
  done
fi
[ -d "$PROJECT" ] || { echo "[perm] 项目目录不存在：$PROJECT" >&2; exit 1; }
MODE="add"; [ "$REMOVE" = 1 ] && MODE="remove"
ACTION="写入"; [ "$REMOVE" = 1 ] && ACTION="移除"
DRYFLAG=""; [ "$DRY" = 1 ] && DRYFLAG="1"
malp_find_python   # 解释器发现（提案第 2 节）：参数解析与项目定位之后、写任何文件之前；失败以 2 退出

# —— claude 侧：settings.json permissions.allow 合并/移除（内嵌 Python JSON 保序处理）——
claude_side() {
  MALP_ENTRIES="$(printf '%s\n' "${ALLOW_ENTRIES[@]}")" MALP_MODE="$MODE" MALP_DRY="$DRYFLAG" \
  malp_python - "$PROJECT/.claude/settings.json" <<'PY'
import json, os, sys
path, mode, dry = sys.argv[1], os.environ["MALP_MODE"], os.environ.get("MALP_DRY") == "1"
entries = [l for l in os.environ["MALP_ENTRIES"].splitlines() if l]
eol = "\n"
data = {}
if os.path.exists(path):
    try:
        with open(path, encoding="utf-8", newline="") as f:   # 不转换读入：保留原行尾供判定
            raw = f.read()
        i = raw.find("\n")
        if i > 0 and raw[i - 1] == "\r":
            eol = "\r\n"   # 首个行尾为 CRLF → 写出按 CRLF（混合换行按首个行尾归一）
        data = json.loads(raw)
    except (json.JSONDecodeError, OSError) as e:
        print(f"[perm] settings.json 解析失败：{e}", file=sys.stderr); sys.exit(1)
if not isinstance(data, dict):
    print("[perm] settings.json 顶层不是对象，拒绝写入", file=sys.stderr); sys.exit(1)
perm = data.setdefault("permissions", {})
allow = perm.setdefault("allow", [])
if not isinstance(allow, list):
    print("[perm] permissions.allow 不是数组，拒绝写入", file=sys.stderr); sys.exit(1)
if mode == "add":
    changed = [e for e in entries if e not in allow]
    plan = [("加入", e) for e in changed]
    allow.extend(changed)
else:
    kept, removed = [], []
    for e in allow:
        (removed if e in entries else kept).append(e)
    allow[:] = kept
    plan = [("移除", e) for e in removed]
    if not perm.get("allow"):
        del perm["allow"]
    if not data.get("permissions"):
        del data["permissions"]
if not plan:
    print("[perm] claude：无需变更（幂等）")
else:
    for op, e in plan:
        print(f"[perm] claude {op}：{e}")
    if not dry:
        os.makedirs(os.path.dirname(path), exist_ok=True)
        with open(path, "w", encoding="utf-8", newline=eol) as f:   # 既有文件保持原换行风格，新建 LF
            json.dump(data, f, ensure_ascii=False, indent=2)
            f.write("\n")
        print(f"[perm] claude 已写入 {path}")
PY
}

# —— codex 侧：config.toml managed 标记（裸键插首个 [table] 前 + table 块追加尾部）——
codex_side() {
  MALP_MODE="$MODE" MALP_DRY="$DRYFLAG" MALP_POLICY="$CODEX_POLICY" \
  malp_python - "$PROJECT/.codex/config.toml" <<'PY'
import os, sys
path, mode, dry = sys.argv[1], os.environ["MALP_MODE"], os.environ.get("MALP_DRY") == "1"
policy = os.environ.get("MALP_POLICY", "never")
KEY, MARK = "approval_policy", "managed-by-malp"
TABLE = "[sandbox_workspace_write]"
BEGIN, END = "# BEGIN MALP permissions（permissions.sh --remove 撤销）", "# END MALP permissions"
KEY_LINE = f'{KEY} = "{policy}"  # {MARK}'
TBL_LINE = f"{TABLE}  # {MARK}"
BLOCK = ["", BEGIN, TBL_LINE, "network_access = false", END]

eol = "\n"
if os.path.exists(path):
    raw = open(path, encoding="utf-8", newline="").read()   # 不转换读入：保留原行尾供判定
    i = raw.find("\n")
    if i > 0 and raw[i - 1] == "\r":
        eol = "\r\n"   # 首个行尾为 CRLF → 写出按 CRLF（混合换行按首个行尾归一）
    original = raw.splitlines()
else:
    print("[perm] codex：config.toml 不存在——将创建（仅 trusted 项目生效）")
    original = []

# 幂等基线：剥离既有 managed 内容（managed 键行带 MARK；块由 BEGIN/END 界定整段删除）
base, in_block = [], False
for ln in original:
    s = ln.strip()
    if s == BEGIN:
        in_block = True
        continue
    if s == END:
        in_block = False
        continue
    if in_block:
        continue
    if MARK in ln:
        # 保留用户自己的键值：仅当整行是我们生成的 KEY_LINE 时丢弃；其他 MARK 行（用户误标）原样保留
        if s == KEY_LINE:
            continue
    base.append(ln)
while base and base[-1] == "":
    base.pop()

if mode == "add":
    has_key = any(l.strip().startswith(KEY + " ") and MARK not in l for l in base)
    has_table = any(l.strip() == TABLE for l in base)
    if has_key:
        print(f"[perm] codex 跳过 {KEY}（已存在用户自配值，请自行合并）")
    if has_table:
        print(f"[perm] codex 跳过 {TABLE}（已存在同名 table，请自行合并）")
    new = []
    key_done = False
    for ln in base:
        if not key_done and not has_key and ln.strip().startswith("["):
            new.append(KEY_LINE)
            key_done = True
        new.append(ln)
    if not has_key and not key_done:
        new.append(KEY_LINE)
    if not has_table:
        new += BLOCK
    if new == original:
        print("[perm] codex：无需变更（幂等）")
    else:
        if not dry:
            os.makedirs(os.path.dirname(path), exist_ok=True)
            with open(path, "w", encoding="utf-8", newline=eol) as f:   # 既有文件保持原换行风格，新建 LF
                f.write("\n".join(new) + "\n")
            print(f"[perm] codex 已写入 {path}")
        print("[perm] codex 提示：Codex 无命令级白名单（untrusted 已于 0.149 退役），"
              "此为项目级策略；仅 trusted 项目生效，首次打开需信任")
        if policy == "never":
            print("[perm] codex 风险明示：approval_policy=never = 沙箱外命令不再询问——无人值守必需；"
                  "安全边界由 [sandbox_workspace_write] 承担（网络禁用、写入限工作区）")
        else:
            print("[perm] codex 提示：on-request 保守策略——无人值守 agent 场景会因确认屏死锁，仅交互使用")
else:
    if base == original:
        print("[perm] codex：无需变更（幂等）")
    else:
        if not dry:
            os.makedirs(os.path.dirname(path), exist_ok=True)
            with open(path, "w", encoding="utf-8", newline=eol) as f:   # 既有文件保持原换行风格，新建 LF
                text = "\n".join(base)
                f.write(text + "\n" if text else "")
            print(f"[perm] codex 已写入 {path}")
        else:
            print("[perm] codex 移除 managed 标记块")
PY
}

RC=0
case "$TOOL" in
  claude|both) claude_side || RC=1 ;;
esac
case "$TOOL" in
  codex|both) codex_side || RC=1 ;;
esac
[ "$DRY" = 1 ] && echo "[perm] dry-run：以上仅为计划，未落盘。"
echo "[perm] 提示：Windows 上须用 Bash 工具（Git Bash）执行协议命令。"
exit "$RC"
