"""看门狗测试：故意让界面线程卡死（拿着 Python 的锁不放），程序应该在 25 秒左右自己退出，日志里写着卡在哪一行，退出码是 142，run.sh 看到就会重新启动。

  python tests/hang.py; echo $?
"""
import ctypes
import faulthandler
import os
import signal
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
import numpy as np  # noqa: E402
from PySide6.QtCore import QTimer  # noqa: E402

import main  # noqa: E402
from state import S  # noqa: E402

app = main.App(source=lambda: np.zeros((720, 1280, 3), np.uint8), light=True)
S.put(windowed=True, booted=True)
faulthandler.register(signal.SIGALRM, chain=True)  # 和 main.main() 里一样


def hang():
    print(f"{time.strftime('%T')} 开始卡死", flush=True)
    ctypes.PyDLL(None).sleep(60)  # PyDLL 不会放开 Python 的锁，和真的死锁一样
    print("没有被看门狗叫停，测试失败", flush=True)
    os._exit(9)


QTimer.singleShot(4000, hang)
app.app.exec()
