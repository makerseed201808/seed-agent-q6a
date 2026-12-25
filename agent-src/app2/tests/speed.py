"""测速：每个页面跑 5 秒，看界面帧率、画面线程帧率、本程序占多少 CPU（100% = 一个核）。
  python tests/speed.py 人像图片 [页面…]        不给页面就测全部
"""
import os
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
import cv2  # noqa: E402
import psutil  # noqa: E402
from PySide6.QtCore import Qt, QTimer  # noqa: E402

import main  # noqa: E402
from state import HUB, S  # noqa: E402

im = cv2.flip(cv2.imread(sys.argv[1]), 1)
pages = sys.argv[2:] or ["home", "mirror", "studio", "faces", "wall"]
app = main.App(source=lambda: im, light=True)
S.put(booted=True, phase="idle", reply="你好呀，我是种子菌！")
n = {"ui": 0, "cam": 0}
app.win.frameSwapped.connect(lambda: n.__setitem__("ui", n["ui"] + 1), Qt.DirectConnection)
HUB.ready.connect(lambda: n.__setitem__("cam", n["cam"] + 1), Qt.DirectConnection)
me = psutil.Process()
todo = iter(pages)


def go():
    p = next(todo, None)
    if p is None:
        os._exit(0)
    app.booth.open(p)

    def start():
        me.cpu_percent()
        n.update(ui=0, cam=0)
        t = time.time()

        def end():
            d = time.time() - t
            print(f"{p:8s} 界面 {n['ui'] / d:5.1f} 帧/秒   画面 {n['cam'] / d:5.1f} 帧/秒   CPU {me.cpu_percent():4.0f}%   内存 {me.memory_info().rss / 2**20:.0f} MB", flush=True)
            go()
        QTimer.singleShot(5000, end)
    QTimer.singleShot(2500, start)


QTimer.singleShot(3500, go)
app.app.exec()
