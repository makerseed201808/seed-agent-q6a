"""真的去云端画一张（会花额度！）：假摄像头 + 真接口，把「AI 画」和「涂鸦变插画」整条路走一遍。
  python tests/ai_image.py 输出目录 人像图片 主题 [--doodle 涂鸦图片]        主题：ship dino sea cloud robot xmas
只用虚构的人像测试，不要用真人照片。
"""
import argparse
import os
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
os.environ["QT_QPA_PLATFORM"] = "offscreen"
os.environ["QT_QUICK_BACKEND"] = "software"
import cv2  # noqa: E402
from PySide6.QtCore import QTimer  # noqa: E402

import booth  # noqa: E402
import main  # noqa: E402
from brain import load_config  # noqa: E402
from state import S  # noqa: E402

ap = argparse.ArgumentParser()
ap.add_argument("out")
ap.add_argument("face")
ap.add_argument("theme", nargs="?", default="dino")
ap.add_argument("--doodle", default="")
a = ap.parse_args()
Path(a.out).mkdir(parents=True, exist_ok=True)
im = cv2.imread(a.doodle or a.face)
app = main.App(source=lambda: im, light=True)
app.win.setProperty("width", 1920)
app.win.setProperty("height", 1080)
app.core.cfg = load_config()
b = app.booth
S.put(booted=True, phase="idle", online=True, aiPhotos=True, hasKey=True)
t0 = time.time()


def grab(name, then=lambda: None):
    app.grab(f"{a.out}/{name}.jpg", then)


def done():
    if S.get("error") or time.time() - t0 > 100:
        print("失败：", S.get("error"), S.get("busy"), flush=True)
        grab("ai_error", lambda: os._exit(1))
        return
    if S.get("shot") and not S.get("busy"):
        QTimer.singleShot(900, lambda: (print(f"成功，整条路 {time.time() - t0:.1f} 秒", flush=True), grab("doodle_ai" if a.doodle else f"ai_{a.theme}", lambda: os._exit(0))))
        return
    QTimer.singleShot(300, done)


def wait_ask():
    if S.get("ask") == ("doodle" if a.doodle else "photo"):
        grab("ai_consent")
        b.agree()
        done()
    elif S.get("error"):
        done()
    else:
        QTimer.singleShot(200, wait_ask)


def go():
    if a.doodle:
        b.open("doodle")
        QTimer.singleShot(1500, b.shoot)

        def choose():
            if S.get("stage") == "choose":
                b.askDoodle()
                wait_ask()
            else:
                QTimer.singleShot(200, choose)
        QTimer.singleShot(3000, choose)
    else:
        b.open("studio")
        b.setTab("ai")
        b.pick([t[0] for t in booth.THEMES].index(a.theme))
        QTimer.singleShot(2500, b.shoot)
        QTimer.singleShot(4500, wait_ask)


QTimer.singleShot(1500, go)
app.app.exec()
