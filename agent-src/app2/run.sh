#!/bin/bash
# 启动种子菌。出错退出时自动重新叫醒；点「关掉」正常退出就不再启动。
cd "$(dirname "$0")" || exit 1
export QT_QPA_PLATFORM="wayland;xcb" QT_SCALE_FACTOR_ROUNDING_POLICY=PassThrough GLOG_minloglevel=2
SCALE=$(grep -o "<scale>[0-9.]*</scale>" "$HOME/.config/monitors.xml" 2>/dev/null | head -1 | grep -o "[0-9.]*")
if [ -n "$SCALE" ] && [ "$SCALE" != "1" ]; then          # 界面按 1920x1080 设计，抵消桌面缩放，画面才清楚
    export QT_SCALE_FACTOR=$(awk "BEGIN{printf \"%.4f\", 1/$SCALE}")
fi
PY="$HOME/anaconda3/envs/agent/bin/python"
LOG="$HOME/Desktop/agent/seed.log"
exec 9>"${XDG_RUNTIME_DIR:-/tmp}/seed-agent.lock"
flock -n 9 || exit 0                                   # 已经在运行，不重复启动
[ -f "$LOG" ] && [ "$(stat -c %s "$LOG")" -gt 2000000 ] && mv -f "$LOG" "$LOG.old"
INHIBIT=()
command -v gnome-session-inhibit >/dev/null && INHIBIT=(gnome-session-inhibit --inhibit idle:suspend --reason "种子菌正在运行")
for try in $(seq 1 200); do
    echo "=== $(date '+%F %T') 启动 第 $try 次" >>"$LOG"
    # 中间多套一层 bash：程序被强行结束时，gnome-session-inhibit 会返回 0，看起来像正常关闭，就不会重新启动了
    "${INHIBIT[@]}" bash -c '"$0" main.py; exit $?' "$PY" >>"$LOG" 2>&1 9>&-
    code=$?
    echo "=== $(date '+%F %T') 退出 $code" >>"$LOG"
    [ $code -eq 0 ] && break
    sleep 3
done
