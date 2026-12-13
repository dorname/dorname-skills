#!/usr/bin/env bash
# MALP skill 安装器（add-cli-installer）：把本 skill 安装/修复/卸载到 CLI 个人 skills 目录。
# 用法：install.sh [--cli claude|codex|agents|both] [--mode link|copy] [--force] [--uninstall]
# 目标（HOME 一律取脚本内 ${HOME}，不依赖调用方 ~ 展开——规避 root/用户 HOME 错位断链）：
#   claude → ${HOME}/.claude/skills/multiagent-loop-protocol
#   codex  → ${HOME}/.codex/skills/multiagent-loop-protocol
#   agents → ${HOME}/.agents/skills/multiagent-loop-protocol（agents 标准位置，codex 亦读取）
#   both   = claude + codex（缺省）
# 行为：
#   link（缺省）——软链到仓库源目录，git pull 即更新；copy——cp -R 复制 + .malp-install.json 溯源标记
#   状态机幂等：已安装跳过 / 断链自动修复 / 软链指向别处或真实目录已存在默认拒绝（--force 先 mv 备份
#   为 <名>.bak.<时间戳>，绝不 rm -rf 用户数据）/ copy 重装（带本 skill 溯源标记）备份旧版后同步
#   安装后校验（经目标读 SKILL.md frontmatter）失败回滚本次安装并还原备份
#   --uninstall 仅删「指向本仓库源」的软链或带本 skill 溯源标记的 copy 目录，其余拒绝
# 退出码：0 成功（含幂等跳过）/ 1 校验失败或拒绝覆盖 / 2 用法错误
set -u

SKILL_NAME="multiagent-loop-protocol"
SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)" || exit 1
SKILL_ROOT="$(dirname "$SCRIPT_DIR")"

[ -f "$SKILL_ROOT/SKILL.md" ] || { echo "[install] 源定位失败：$SKILL_ROOT 下无 SKILL.md（脚本勿单独复制出仓库运行）" >&2; exit 1; }

# 自我保护（详细设计第 7/12 节）：带溯源标记的是已安装的技能副本——副本里的本脚本会把链接
# 指向刚被备份走的旧目录，把安装弄坏。两个渠道的标记都检测（.malp-install.json 是本脚本
# copy 安装的标记，.malpctl-install.json 是另一渠道 malpctl 写的——npm 渠道安装的副本同样
# 不能在副本内运行本脚本）。定位到技能根后、任何参数解析与动作之前拒绝运行：升级用
# malpctl install，或到源仓库里运行；任何参数（含 --uninstall、--help）都不产生副作用。
if [ -f "$SKILL_ROOT/.malp-install.json" ] || [ -f "$SKILL_ROOT/.malpctl-install.json" ]; then
  echo "[install] 这是已安装的技能副本（带溯源标记）——不能在副本内运行安装器；升级请用 malpctl install，或到源仓库里运行" >&2
  exit 1
fi

CLI="both"; MODE="link"; FORCE=0; UNINSTALL=0
usage() {
  cat <<'EOF'
用法：install.sh [--cli claude|codex|agents|both] [--mode link|copy] [--force] [--uninstall]
  --cli    目标 CLI 目录：claude / codex / agents / both（缺省 both = claude + codex）
  --mode   link（缺省，软链仓库源，git pull 即更新）| copy（完整复制 + 溯源标记）
  --force  目标已被占用（指向别处的软链/真实目录）时先备份为 <名>.bak.<时间戳> 再安装
  --uninstall  卸载（仅删本脚本建立的软链或带溯源标记的 copy 目录）
EOF
  exit 2
}

while [ $# -gt 0 ]; do
  case "$1" in
    --cli) CLI="${2:-}"; case "$CLI" in claude|codex|agents|both) ;; *) echo "[install] --cli 取值非法：$CLI" >&2; exit 2 ;; esac; shift 2 ;;
    --mode) MODE="${2:-}"; case "$MODE" in link|copy) ;; *) echo "[install] --mode 取值非法：$MODE" >&2; exit 2 ;; esac; shift 2 ;;
    --force) FORCE=1; shift ;;
    --uninstall) UNINSTALL=1; shift ;;
    -h|--help) usage ;;
    *) echo "[install] 未知参数：$1" >&2; usage ;;
  esac
done

case "$CLI" in
  claude) TARGETS=".claude" ;;
  codex) TARGETS=".codex" ;;
  agents) TARGETS=".agents" ;;
  both) TARGETS=".claude .codex" ;;
esac

TS="$(date +%Y%m%d%H%M%S)"

verify_one() {  # $1=目标路径：经目标读 SKILL.md 且 frontmatter name 匹配
  local t="$1"
  [ -e "$t" ] || { echo "[install] 校验失败：$t 不存在" >&2; return 1; }
  [ -r "$t/SKILL.md" ] || { echo "[install] 校验失败：经目标读不到 SKILL.md" >&2; return 1; }
  grep -q "^name: $SKILL_NAME" "$t/SKILL.md" \
    || { echo "[install] 校验失败：SKILL.md frontmatter name 不匹配" >&2; return 1; }
  return 0
}

copies_equal() {  # $1=源目录 $2=目标目录：逐文件字节一致（溯源标记文件不算在内）→ 0；否则 1
  local src="$1" dst="$2" rel a b
  a="$(cd "$src" && find . -type f ! -name '.malp-install.json' | LC_ALL=C sort)" || return 1
  b="$(cd "$dst" && find . -type f ! -name '.malp-install.json' | LC_ALL=C sort)" || return 1
  [ "$a" = "$b" ] || return 1   # 文件集合一致（溯源标记不算在内：目标恒有、源恒无）
  while IFS= read -r rel; do
    [ -n "$rel" ] || continue
    cmp -s "$src/${rel#./}" "$dst/${rel#./}" || return 1   # 逐文件字节比较
  done <<EOF
$a
EOF
  return 0
}

install_one() {  # $1=目录名（.claude/.codex/.agents）
  local sub="$1" mode="$MODE" fallback=""   # mode 为局部副本：回退为 copy 不污染全局 MODE（both 的下一个目标无需再试 ln）
  local base="${HOME}/${sub}/skills"
  local t="${base}/${SKILL_NAME}"
  local backup="" dest

  mkdir -p "$base" || { echo "[install] 无法创建目录：$base" >&2; return 1; }

  # 幂等：本模式下已是目标形态 → 跳过
  if [ "$mode" = link ] && [ -L "$t" ] && [ "$(readlink "$t")" = "$SKILL_ROOT" ]; then
    echo "[install] $t 已安装（link）——跳过"
    return 0
  fi

  # 占位处理：断链自动修复；其余默认拒绝，--force 备份后重装
  if [ -L "$t" ]; then
    if [ ! -e "$t" ]; then
      rm "$t" || return 1
      echo "[install] 发现断链（经链接访问不到目标）——已清理待重建：$t"
    elif [ "$FORCE" = 1 ]; then
      backup="${t}.bak.${TS}"
      mv "$t" "$backup" || return 1
      echo "[install] 既有软链已备份 → $backup"
    else
      echo "[install] 拒绝：$t 是指向 $(readlink "$t") 的软链（非本源）。确认后加 --force 重建" >&2
      return 1
    fi
  elif [ -f "$t/.malpctl-install.json" ]; then
    # 另一渠道（malpctl）写的有效溯源标记：互不认领对方的安装（详细设计第 12 节）——
    # 无 --force 拒绝（提示切换渠道）；--force 覆盖之前先把对方的标记如实报出来，再整体备份
    if [ "$FORCE" = 1 ]; then
      echo "[install] 检测到另一渠道（malpctl）的溯源标记，覆盖前如实报出："
      cat "$t/.malpctl-install.json"
      backup="${t}.bak.${TS}"
      mv "$t" "$backup" || return 1
      echo "[install] 既有目录已备份 → $backup"
    else
      echo "[install] 拒绝：$t 是另一渠道（malpctl）装的——这是另一渠道装的，切换渠道请先在原渠道卸载再重装" >&2
      return 1
    fi
  elif [ -f "$t/.malp-install.json" ] && grep -q "\"skill\": \"$SKILL_NAME\"" "$t/.malp-install.json"; then
    # 拷贝幂等（详细设计第 7 节）：目标与源逐文件一致（溯源标记不算在内）→ 已是最新跳过、不产生备份
    if copies_equal "$SKILL_ROOT" "$t"; then
      echo "[install] $t 已是最新——跳过"
      return 0
    fi
    backup="${t}.bak.${TS}"
    mv "$t" "$backup" || return 1
    echo "[install] 本脚本旧 copy 安装已备份 → $backup"
  elif [ -e "$t" ]; then
    if [ "$FORCE" = 1 ]; then
      backup="${t}.bak.${TS}"
      mv "$t" "$backup" || return 1
      echo "[install] 既有目录/文件已备份 → ${backup}（确认无用后可手动删除）"
    else
      echo "[install] 拒绝：$t 已存在（真实目录/文件）。确认后加 --force（会先备份）" >&2
      return 1
    fi
  fi

  # 安装动作：link 建链后校验真伪——不是真符号链接（如 ln 桩改拷贝）就删掉被拷贝的目录，
  # 改按拷贝模式安装，溯源标记记下回退原因（详细设计第 7 节）
  if [ "$mode" = link ]; then
    ln -s "$SKILL_ROOT" "$t" || { echo "[install] ln -s 失败：$t" >&2; return 1; }
    if [ ! -L "$t" ]; then
      rm -rf "$t"   # 删掉被拷贝出来的目录，改按拷贝模式安装
      mode="copy"
      fallback="无法创建符号链接，链接模式已回退为拷贝安装"
      echo "[install] 当前环境无法创建符号链接，已改为拷贝安装；升级时重跑安装命令"
    fi
  fi
  if [ "$mode" = copy ]; then
    cp -R "$SKILL_ROOT" "$t" || { echo "[install] cp -R 失败：$t" >&2; return 1; }
    {
      printf '{"skill": "%s", "mode": "copy", "source": "%s", "installed_at": "%s"' \
        "$SKILL_NAME" "$SKILL_ROOT" "$(date -u +%FT%TZ)"
      [ -n "$fallback" ] && printf ', "fallback": "%s"' "$fallback"
      printf '}\n'
    } > "${t}/.malp-install.json" \
      || { echo "[install] 溯源标记写入失败：$t" >&2; rm -rf "$t"; return 1; }
  fi

  # 校验失败回滚本次安装并还原备份
  if ! verify_one "$t"; then
    echo "[install] 安装后校验失败——回滚本次安装" >&2
    rm -rf "$t"
    if [ -n "$backup" ] && [ -e "$backup" ]; then mv "$backup" "$t" && echo "[install] 备份已还原：$t"; fi
    return 1
  fi

  [ -n "$backup" ] && echo "[install] 旧版备份保留在：$backup"
  echo "[install] ✔ $t 安装完成（${mode}）"
  return 0
}

uninstall_one() {  # $1=目录名
  local sub="$1"
  local t="${HOME}/${sub}/skills/${SKILL_NAME}"
  if [ -L "$t" ]; then
    if [ "$(readlink "$t")" = "$SKILL_ROOT" ]; then
      rm "$t" && echo "[install] ✔ 已卸载（link）：$t"
      return 0
    fi
    echo "[install] 拒绝卸载：$t 是指向 $(readlink "$t") 的软链，非本源建立" >&2
    return 1
  fi
  if [ -f "${t}/.malp-install.json" ] && grep -q "\"skill\": \"$SKILL_NAME\"" "${t}/.malp-install.json"; then
    rm -rf "$t" && echo "[install] ✔ 已卸载（copy）：$t"
    return 0
  fi
  if [ -e "$t" ]; then
    if [ -f "${t}/.malpctl-install.json" ]; then
      # 另一渠道（malpctl）写的有效标记：互不认领——卸载拒绝、目录与标记字节不变
      echo "[install] 拒绝卸载：$t 是另一渠道（malpctl）装的——这是另一渠道装的，切换渠道请先在原渠道卸载再重装" >&2
      return 1
    fi
    echo "[install] 拒绝卸载：$t 存在但无本 skill 溯源标记（非本脚本安装）" >&2
    return 1
  fi
  echo "[install] $t 未安装——跳过"
  return 0
}

RC=0
for sub in $TARGETS; do
  if [ "$UNINSTALL" = 1 ]; then
    uninstall_one "$sub" || RC=1
  else
    install_one "$sub" || RC=1
  fi
done

if [ "$RC" = 0 ] && [ "$UNINSTALL" = 0 ]; then
  echo "[install] 完成。提示：CLI 的 skills 列表在会话启动时快照——新开会话生效。"
fi
exit "$RC"
