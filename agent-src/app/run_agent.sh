#!/bin/bash
# 启动种子菌（conda 环境 agent）
cd "$HOME/Desktop/agent/app"
export QT_QPA_PLATFORM="${QT_QPA_PLATFORM:-wayland;xcb}"
SCALE=$(grep -o "<scale>[0-9.]*</scale>" "$HOME/.config/monitors.xml" 2>/dev/null | head -1 | grep -o "[0-9.]*")
if [ -n "$SCALE" ] && [ "$SCALE" != "1" ]; then   # 界面按 1920x1080 原始像素设计，抵消桌面缩放
  export QT_SCALE_FACTOR=$(awk "BEGIN{printf \"%.4f\", 1/$SCALE}")
  export QT_SCALE_FACTOR_ROUNDING_POLICY=PassThrough
fi
exec "$HOME/anaconda3/envs/agent/bin/python" seed_agent.py "$@" >> "$HOME/Desktop/agent/app/agent.log" 2>&1
