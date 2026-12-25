#!/bin/bash
# 种子菌 agent 环境：独立 conda 环境 agent
set -e
cd ~/Desktop/agent
source ~/anaconda3/etc/profile.d/conda.sh
[ -d ~/anaconda3/envs/agent ] || conda create -y -n agent python=3.12 >/dev/null
conda activate agent
printf "[global]\nindex-url = https://pypi.tuna.tsinghua.edu.cn/simple\n" > $CONDA_PREFIX/pip.conf
echo "== models"
R=csukuangfj/sherpa-onnx-sense-voice-zh-en-ja-ko-yue-2024-07-17
for f in model.int8.onnx tokens.txt test_wavs/zh.wav test_wavs/en.wav; do mkdir -p models/sensevoice/$(dirname $f); [ -s models/sensevoice/$f ] || curl -sSL --retry 3 -o models/sensevoice/$f https://hf-mirror.com/$R/resolve/main/$f; done
[ -s models/silero_vad.onnx ] || curl -sSL --retry 3 -o models/silero_vad.onnx https://github.com/k2-fsa/sherpa-onnx/releases/download/asr-models/silero_vad.onnx
ls -la models models/sensevoice
echo "== pip"
pip install -q PySide6-Essentials sherpa-onnx numpy opencv-python-headless psutil piper-tts ncnn
pip install -q torch torchvision --index-url https://download.pytorch.org/whl/cpu || pip install -q torch torchvision
pip install -q ultralytics
pip list 2>/dev/null | grep -iE "^(pyside6|sherpa|numpy|opencv|psutil|piper|ncnn|torch|ultralytics)"
echo SETUP_DONE
