#!/bin/bash
# 把通义千问 API Key 写进种子菌配置（输入时不显示，Key 不会出现在命令行和日志里）
cd "$(dirname "$0")" && [ -f local.env ] && . ./local.env
[ -z "$Q6A_HOST" ] && { echo "先把 local.env.example 复制成 local.env，填上开发板地址"; exit 1; }
read -rsp "粘贴通义千问 API Key 后回车: " KEY; echo
[ -z "$KEY" ] && { echo "没有输入"; exit 1; }
printf '%s' "$KEY" | ssh "$Q6A_HOST" '~/anaconda3/envs/agent/bin/python -c "
import sys, json, os
sys.path.insert(0, os.path.expanduser(\"~/Desktop/agent/app\"))
import brain
cfg = brain.load_config()
cfg[\"brain\"] = \"cloud\"
cfg[\"cloud\"].update(base_url=\"https://dashscope.aliyuncs.com/compatible-mode/v1\", model=\"qwen-plus\", api_key=sys.stdin.read().strip())
brain.save_config(cfg)
try:
    print(\"测试：\", brain.test_cloud(cfg[\"cloud\"][\"base_url\"], cfg[\"cloud\"][\"api_key\"], cfg[\"cloud\"][\"model\"]))
except Exception as e:
    print(\"已保存，但测试失败：\", e)
"'
