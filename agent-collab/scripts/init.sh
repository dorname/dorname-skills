#!/usr/bin/env bash
# init.sh — MALP 协议铺设脚本（add-cross-platform-npm）：把协议资产铺进目标项目。
# 用法：init.sh [项目目录] [--permissions] [--dry-run]
#   [项目目录]    目标项目根（缺省 ${PWD}；须已存在；脚本相对定位不依赖当前目录）
#   --permissions 铺设后调用同目录 permissions.sh 配置免确认权限——该旗标即 operator 同意的
#                 显式形态；缺省只打印这条命令并注明需要 operator 同意
#   --dry-run     只打印将做的事，不落盘
# 八步（详细设计第 9 节）：
#   ① 新项目复制模板目录与四件套（TASKS/ARCHIVE/OWNERS/NOTIFY.md），建空的问询目录，
#     复制协议脚本（9 个，含本脚本）并加可执行位——逐项「已存在则不覆盖」
#   ② 普通项目向 .gitignore 幂等追加四行反向规则；OpenLogos 项目（有 logos/logos.config.json）
#     不改 .gitignore——打印四行规则、三点说明，并列出「未完成，需 operator 处理」
#   ③ 调用同目录 sync.sh 完成注入与资产同步；OpenLogos 项目另在标记块之外追加主控协议声明
#     （已有同标题则跳过）
#   ④+⑤ 信道探测并打印上岗指引：首行「本项目唤醒信道：…」（herdr prompt 注入 / 手动模式），
#     其后是上岗词与直派示例（onboarding.md 第 2～5 节）与风险警告
#   ⑥ 带 --permissions 才调用 permissions.sh，缺省只打印这条命令
#   ⑦ 已铺设项目（有 agent-collab/TASKS.md）：校验四件套协议版本头——一致转去执行 sync.sh，
#     不一致报错并列出冲突文件（不动任何账本），以 2 退出
#   ⑧ --dry-run 只打印将做的事，零落盘
# 退出码：0 成功（含幂等跳过与已铺设转同步）/ 1 IO 失败 / 2 用法或前置校验失败（项目目录
#   不存在、版本头冲突）；sync.sh 或 permissions.sh 的非零退出码原样透传（sync 的 3 =
#   有指令文件需人工处理）
set -u

DO_PERMS=0; DRY=0; DIR=""
usage() {
  cat <<'EOF'
用法：init.sh [项目目录] [--permissions] [--dry-run]
  [项目目录]    目标项目根（缺省 ${PWD}）
  --permissions 铺设后调用 permissions.sh 配置免确认权限（需要 operator 同意）
  --dry-run     只打印将做的事，不落盘
EOF
  exit 2
}

while [ $# -gt 0 ]; do
  case "$1" in
    --permissions) DO_PERMS=1; shift ;;
    --dry-run) DRY=1; shift ;;
    -h|--help) usage ;;
    --*) echo "[init] 未知参数：$1" >&2; usage ;;
    *) [ -z "$DIR" ] || { echo "[init] 项目目录只给一个：$DIR 与 $1" >&2; exit 2; }; DIR="$1"; shift ;;
  esac
done
[ -n "$DIR" ] || DIR="$PWD"
[ -d "$DIR" ] || { echo "[init] 项目目录不存在：$DIR" >&2; exit 2; }
DIR="$(cd "$DIR" && pwd)" || exit 1

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)" || exit 1
SKILL_ROOT="$(dirname "$SCRIPT_DIR")"
[ -f "$SKILL_ROOT/templates/onboarding.md" ] \
  || { echo "[init] 模板定位失败：$SKILL_ROOT/templates 下无 onboarding.md" >&2; exit 1; }

# 协议脚本清单（9 个；install.sh 除外——装机只服务本 skill 仓库；本脚本自身也在清单里）
PROTO_SCRIPTS=(lint.py team.sh watch.sh ask.sh worktree.sh permissions.sh sync.sh malp init.sh)

COLLAB="$DIR/agent-collab"
TASKS="$COLLAB/TASKS.md"
RC=0
OPENLOGOS=0
[ -f "$DIR/logos/logos.config.json" ] && OPENLOGOS=1

run_sync() {  # 步骤 3：调用同目录 sync.sh；非零退出码记入 RC（原样透传，3 = 需人工处理）
  local rc=0
  bash "$SCRIPT_DIR/sync.sh" --project "$DIR" || rc=$?
  if [ "$rc" -eq 0 ]; then
    echo "[init] 指令文件注入与资产同步完成（sync.sh）"
  elif [ "$rc" -eq 3 ]; then
    echo "[init] sync.sh 报告有指令文件需人工处理（见上方诊断；协议资产已照常同步）"
    RC=3
  else
    RC="$rc"
  fi
}

run_perms() {  # 步骤 6：带 --permissions 才调用 permissions.sh
  if [ "$DO_PERMS" = 1 ]; then
    local rc=0
    bash "$SCRIPT_DIR/permissions.sh" --project "$DIR" || rc=$?
    [ "$rc" -eq 0 ] || RC="$rc"
  else
    echo "[init] 可选免确认权限配置（需要 operator 同意后再执行）：bash $SCRIPT_DIR/permissions.sh --project $DIR"
  fi
}

# ⑦ 已铺设项目：校验版本头 → 一致转 sync（只读检查；冲突不动任何账本）
if [ -f "$TASKS" ]; then
  CONFLICTS=""
  for f in TASKS.md OWNERS.md NOTIFY.md ARCHIVE.md; do
    ff="$COLLAB/$f"
    if [ -f "$ff" ] && [ "$(head -n 1 "$ff" 2>/dev/null)" != "<!-- protocol: malp/v1 -->" ]; then
      CONFLICTS="$CONFLICTS agent-collab/$f"
    fi
  done
  if [ -n "$CONFLICTS" ]; then
    echo "[init] 协议版本头冲突，拒绝铺设（不动任何账本）。冲突文件：$CONFLICTS" >&2
    echo "[init] 请人工核对后处理——不要直接重铺（删 agent-collab/ 会丢失进行中条目）" >&2
    exit 2
  fi
  echo "[init] 已铺设项目（版本头 malp/v1 一致）——转去执行 sync.sh 完成资产同步"
  if [ "$DRY" = 1 ]; then
    echo "[init] dry-run：将执行 bash $SCRIPT_DIR/sync.sh --project $DIR"
    [ "$DO_PERMS" = 1 ] && echo "[init] dry-run：随后将执行 bash $SCRIPT_DIR/permissions.sh --project $DIR"
    exit 0
  fi
  run_sync
  run_perms
  [ "$RC" -eq 0 ] && echo "[init] 已铺设项目同步完成。"
  exit "$RC"
fi

# ⑧ dry-run：只打印将做的事，零落盘
if [ "$DRY" = 1 ]; then
  echo "[init] dry-run：只打印将做的事，不落盘（项目：${DIR}）"
  echo "  1) 铺设 agent-collab/：模板目录、四件套（TASKS/ARCHIVE/OWNERS/NOTIFY.md）、questions/、answers/、9 个协议脚本（可执行位）"
  if [ "$OPENLOGOS" = 1 ]; then
    echo "  2) OpenLogos 项目：不改 .gitignore——打印四行反向规则与 operator 处理说明（列为未完成项）"
    echo "  3) 调用 sync.sh 同步后，在 AGENTS.md 标记块之外追加主控协议声明"
  else
    echo "  2) .gitignore 幂等追加四行反向规则"
    echo "  3) 调用 sync.sh 完成指令文件注入与资产同步"
  fi
  echo "  4) 信道探测并打印上岗指引（上岗词、直派示例、风险警告）"
  if [ "$DO_PERMS" = 1 ]; then
    echo "  6) 调用 permissions.sh 配置免确认权限"
  else
    echo "  6) 打印 permissions.sh 命令（需 operator 同意后手动执行）"
  fi
  exit 0
fi

# ① 新项目铺设：四件套、问询目录、模板目录、协议脚本——逐项「已存在则不覆盖」
mkdir -p "$COLLAB/questions" "$COLLAB/answers" \
  || { echo "[init] 无法创建目录：$COLLAB" >&2; exit 1; }
for f in TASKS.md ARCHIVE.md OWNERS.md NOTIFY.md; do
  if [ ! -e "$COLLAB/$f" ]; then
    cp "$SKILL_ROOT/templates/$f" "$COLLAB/$f" \
      || { echo "[init] 复制失败：agent-collab/$f" >&2; exit 1; }
    echo "[init] 铺设 agent-collab/$f"
  else
    echo "[init] 已存在，不覆盖：agent-collab/$f"
  fi
done
if [ ! -d "$COLLAB/templates" ]; then
  cp -R "$SKILL_ROOT/templates" "$COLLAB/templates" \
    || { echo "[init] 复制失败：agent-collab/templates/" >&2; exit 1; }
  echo "[init] 铺设 agent-collab/templates/"
else
  echo "[init] 已存在，不覆盖：agent-collab/templates/"
fi
mkdir -p "$COLLAB/scripts" || { echo "[init] 无法创建目录：$COLLAB/scripts" >&2; exit 1; }
for s in "${PROTO_SCRIPTS[@]}"; do
  if [ ! -e "$COLLAB/scripts/$s" ]; then
    cp "$SCRIPT_DIR/$s" "$COLLAB/scripts/$s" && chmod +x "$COLLAB/scripts/$s" \
      || { echo "[init] 复制脚本失败：$s" >&2; exit 1; }
    echo "[init] 铺设 agent-collab/scripts/${s}（可执行）"
  else
    echo "[init] 已存在，不覆盖：agent-collab/scripts/$s"
  fi
done

# ② 忽略规则：普通项目幂等追加四行；OpenLogos 项目不改、打印并列为未完成项
if [ "$OPENLOGOS" = 1 ]; then
  echo "[init] 检测到 OpenLogos 项目（logos/logos.config.json）：.gitignore 受宿主保护，本脚本不改。"
  echo "[init] 以下四行反向规则需由 operator 写入 .gitignore（须在 OpenLogos 托管区块之外；一个提案内或手动写入）："
  printf 'agent-collab/*\n!agent-collab/ARCHIVE.md\n!agent-collab/scripts/\n!agent-collab/templates/\n'
  echo "[init] 说明：① openlogos ignore add 不接受以 ! 开头的反向规则，这四行要由 operator 在一个提案内或手动写入；"
  echo "[init]       ② 写入位置必须在 .gitignore 的 OpenLogos 托管区块之外——托管区块会被重新渲染，写进去会被抹掉；"
  echo "[init]       ③ 写进去之前协议可以用，但账本会显示为未跟踪文件，日后新增的协议脚本要用 git add -f 才能提交。"
  echo "[init] 未完成，需 operator 处理：.gitignore 的四行反向规则"
else
  GI="$DIR/.gitignore"
  if [ ! -f "$GI" ] || ! grep -qF '!agent-collab/ARCHIVE.md' "$GI"; then
    # 追加前保证既有内容以换行结尾：末行无换行时先补一个（原有内容逐字节保留）——
    # 否则末条规则会与 agent-collab/* 拼成一行，用户规则与本协议规则双双失效
    if [ -f "$GI" ] && [ -s "$GI" ] && [ "$(tail -c 1 "$GI" | wc -l)" -eq 0 ]; then
      printf '\n' >> "$GI"
    fi
    printf 'agent-collab/*\n!agent-collab/ARCHIVE.md\n!agent-collab/scripts/\n!agent-collab/templates/\n' >> "$GI" \
      || { echo "[init] 写 .gitignore 失败：$GI" >&2; exit 1; }
    echo "[init] .gitignore 已追加反向规则（四行）"
  else
    echo "[init] .gitignore 反向规则已存在——跳过（幂等）"
  fi
fi

# ③ 指令文件：调用同目录 sync.sh；OpenLogos 项目另在标记块之外追加主控协议声明
run_sync
if [ "$OPENLOGOS" = 1 ]; then
  AG="$DIR/AGENTS.md"
  DECL_TITLE="## 主控协议声明（MALP × OpenLogos）"
  if [ ! -f "$AG" ]; then
    echo "[init] AGENTS.md 不存在（sync 未创建）——主控协议声明追加跳过" >&2
  elif grep -qF "$DECL_TITLE" "$AG"; then
    echo "[init] 主控协议声明已存在——跳过"
  else
    printf '%s\n\n主控协议：OpenLogos，MALP 为实现引擎（模式二）。单一变更入口是 OpenLogos 变更守卫（openlogos change）；MALP 团队只在已合并规格与已批准切片范围内实现，条目不得超出提案范围；merge / verify / archive / push 等人类确认点由 operator 执行。本段写在 MALP 注入段标记块之外，同步时不会被替换。\n' \
      "$DECL_TITLE" >> "$AG" \
      || { echo "[init] 主控协议声明追加失败：$AG" >&2; exit 1; }
    echo "[init] 主控协议声明已追加到 AGENTS.md 标记块之外"
  fi
fi

# ④+⑤ 信道探测 + 上岗指引：首行唤醒信道，其后上岗词、直派示例（onboarding 第 2～5 节）与风险警告
CHANNEL="手动模式（operator 逐 agent 复制命令自启，NOTIFY.md 指针）"
if command -v herdr >/dev/null 2>&1 && herdr status server 2>/dev/null | grep -q "^status: running"; then
  CHANNEL="herdr prompt 注入"
fi
echo "本项目唤醒信道：$CHANNEL"
echo "[init] —— 上岗词与直派示例（摘自 templates/onboarding.md 第 2～5 节）——"
awk '/^## 2\./{f=1} /^## 6\./{f=0} f' "$SKILL_ROOT/templates/onboarding.md"
echo ""
echo "风险警告：进行中条目不进版本库，git clean -fdx / 误删 TASKS.md 会丢失未归档条目（已归档历史在 ARCHIVE.md，无损）。"

# ⑥ 权限配置
run_perms

# 收尾（详细设计第 9 节第 2 步）：OpenLogos 项目的未完成项按契约列在输出末尾——
# 第 2 步处的说明原样保留，此处再列一次以免被上岗指引盖住；无未完成项不打印
if [ "$OPENLOGOS" = 1 ]; then
  echo "[init] 未完成，需 operator 处理：.gitignore 的四行反向规则（内容与「托管区块之外」的写入位置见上方第 ② 步说明）"
fi
[ "$RC" -eq 0 ] && echo "[init] 铺设完成。核对输出里需要人工处理的项。"
exit "$RC"
