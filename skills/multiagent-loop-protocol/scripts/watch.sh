#!/usr/bin/env bash
# MALP（malp/v1）监督 agent 后台监控：事件驱动检测任务清单新回执行。
# 用法：watch.sh start | stop
# 生命周期：监督 agent 上岗时 start（nohup 后台，pid 落 agent-collab/watch.pid，
#           输出追加 agent-collab/watch.log），收工时 stop。
# 判定配方（实测教训定型）：基线行数 + 固定子串匹配（grep -F），
# 禁止手搓格式匹配；基线始终推进到当前总行数，行数漂移不影响正确性。
set -euo pipefail

DIR="$PWD"
while [ ! -d "$DIR/agent-collab" ]; do
  [ "$DIR" = "/" ] && { echo "watch.sh: 未找到 agent-collab/（请在协议项目内运行）" >&2; exit 2; }
  DIR="$(dirname "$DIR")"
done
COLLAB="$DIR/agent-collab"
TASKS="$COLLAB/TASKS.md"
PIDFILE="$COLLAB/watch.pid"
LOGFILE="$COLLAB/watch.log"

is_running() {
  [ -f "$PIDFILE" ] && kill -0 "$(cat "$PIDFILE")" 2>/dev/null
}

case "${1:-}" in
  start)
    is_running && { echo "[watch] 已在运行（pid $(cat "$PIDFILE")）"; exit 0; }
    [ -f "$TASKS" ] || { echo "watch.sh: 缺 $TASKS.md" >&2; exit 2; }
    nohup bash -c '
      TASKS="$1"; LOGFILE="$2"
      BASE=$(wc -l < "$TASKS")
      while true; do
        sleep 2
        TOTAL=$(wc -l < "$TASKS" 2>/dev/null || echo 0)
        if [ "$TOTAL" -gt "$BASE" ]; then
          sed -n "$((BASE + 1)),${TOTAL}p" "$TASKS" \
            | grep -F -e "ACK(" -e "CLAIM(" -e "审查结论(" \
            | while IFS= read -r L; do echo "[$(date +%FT%TZ)] 新回执：$L" >> "$LOGFILE"; done
          BASE=$TOTAL
        elif [ "$TOTAL" -lt "$BASE" ]; then
          BASE=$TOTAL   # 文件被重写/缩短（如归档移除条目），基线重置
        fi
      done
    ' _ "$TASKS" "$LOGFILE" >/dev/null 2>&1 &
    echo $! > "$PIDFILE"
    echo "[watch] 已启动（pid $(cat "$PIDFILE")，日志 $LOGFILE）。新 ACK/CLAIM/审查结论 将追加到日志。"
    ;;
  stop)
    if is_running; then
      kill "$(cat "$PIDFILE")" && rm -f "$PIDFILE"
      echo "[watch] 已停止。"
    else
      rm -f "$PIDFILE"
      echo "[watch] 未在运行。"
    fi
    ;;
  *)
    echo "用法：watch.sh start | stop" >&2; exit 2 ;;
esac
