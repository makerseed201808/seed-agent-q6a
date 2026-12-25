"""长时间运行测试：用图片代替摄像头，把每个应用反复玩一遍，看内存会不会越用越多。

  python tests/soak.py 分钟数 人像图片…       图片必须是 1280x720，请用虚构的人像
"""
import os
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
import cv2  # noqa: E402
import psutil  # noqa: E402
from PySide6.QtCore import QTimer  # noqa: E402

import main  # noqa: E402
from state import S, SHOTS, trim  # noqa: E402

minutes = float(sys.argv[1])
ims = [cv2.flip(cv2.imread(f), 1) for f in sys.argv[2:]]
app = main.App(source=lambda: ims[int(time.time() / 3) % len(ims)], light=True)
b = app.booth
b._sound = lambda *_: None
b.save = lambda: None  # 测试不留下作品
S.put(booted=True, phase="idle", online=False)
me, t0 = psutil.Process(), time.time()


def play():
    """一轮：每一步（等几秒，做什么）"""
    for i in range(6):
        yield 0.9, lambda i=i: (b.open("mirror") if i == 0 else None, S.put(pick=i))
    yield 5, b.shoot
    for i in range(7):
        yield 0.9, lambda i=i: (b.open("studio") if i == 0 else None, S.put(pick=i))
    yield 5, b.shoot
    yield 1, lambda: b.open("faces")
    yield 27, b.startFaces
    yield 1, lambda: b.open("comic")
    yield 14, lambda: b.startComic(0)
    yield 2, lambda: b.open("wall")
    yield 2, lambda: b.open("home")


rounds, gen = 0, play()


def step():
    global gen, rounds
    try:
        wait, act = next(gen)
    except StopIteration:
        rounds += 1
        before = me.memory_info().rss / 2**20
        trim()
        print(f"第 {rounds} 轮  {time.time() - t0:4.0f} 秒  内存 {before:5.0f} → 归还后 {me.memory_info().rss / 2**20:5.0f} MB  线程 {me.num_threads()}  打开的文件 {me.num_fds()}  缓存图片 {len(SHOTS.items)}", flush=True)
        if time.time() - t0 > minutes * 60:
            os._exit(0)
        gen = play()
        return step()
    app.core.touch()  # 当作有人在碰屏幕，不然摊位模式会自动回主页
    act()
    QTimer.singleShot(int(wait * 1000), step)


QTimer.singleShot(3500, step)
app.app.exec()
