"""界面预览：用图片代替摄像头，把每个页面走一遍并截图，不加载语音模型，也不联网。

  python tests/preview.py 输出文件夹 人像图片… [--doodle 涂鸦图片] [--doodle-ai 插画] [--ai-photo AI 照片] [--only home,mirror]
图片必须是 1280x720。请用自己画的或虚构的人像，不要用同学的照片。
"""
import argparse
import os
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
ap = argparse.ArgumentParser()
ap.add_argument("out")
ap.add_argument("faces", nargs="+")
ap.add_argument("--doodle")
ap.add_argument("--doodle-ai", help="AI 画好的插画（没有就用原图代替）")
ap.add_argument("--ai-photo", help="AI 画好的照片")
ap.add_argument("--only", default="")
a = ap.parse_args()
os.makedirs(a.out, exist_ok=True)

import cv2  # noqa: E402
from PySide6.QtCore import QTimer  # noqa: E402

import booth  # noqa: E402
import effects as fx  # noqa: E402
import main  # noqa: E402
import vision  # noqa: E402
from share import qr_image  # noqa: E402
from state import S, SHOTS  # noqa: E402

booth.WORKS = Path(a.out).resolve() / "works"  # 不碰板子上真正的作品
ims = [cv2.flip(cv2.imread(f), 1) for f in a.faces]
doodle = cv2.imread(a.doodle) if a.doodle else None
now = {"i": 0}
app = main.App(source=lambda: ims[now["i"] % len(ims)], light=True)
b, core = app.booth, app.core
if app.app.platformName() == "offscreen":  # 没有屏幕也能跑：QT_QPA_PLATFORM=offscreen QT_QUICK_BACKEND=software（阴影不会画出来）
    app.win.setProperty("width", 1920)
    app.win.setProperty("height", 1080)
b._sound = lambda *_: None
S.put(windowed=False, booted=True, phase="idle", brain="cloud", brainName="qwen-plus", hasKey=True, online=True)


one = None
done, show = [], b._show


def keep(*args):
    """走过的成品留一份，最后挂到作品墙上"""
    show(*args)
    done.append((SHOTS.of(S.get("shot")).copy(), S.get("shotTitle")))


b._show = keep


def face(i):
    now["i"] = i


def still(i):
    """当前这张人像的脸（同步算）"""
    global one
    f = cv2.flip(ims[i % len(ims)], 1)
    one = one or vision.Faces(1, still=True)
    fs = one(f)
    return f, (fs[0] if fs else None)


def steps():
    yield "home", 0.1, lambda: core.show("你好呀，我是种子菌！点右边的小卡片来玩，或者按住下面的按钮跟我说话。", "happy")
    yield "home_think", 0.7, lambda: S.put(phase="thinking", heard="为什么天空是蓝色的？", reply="", tool="联网搜索：天空 蓝色 原因")
    yield "home_speak", 0.7, lambda: S.put(phase="speaking", level=0.8, reply="因为阳光里的蓝光波长短，碰到空气分子会向四面八方散开，所以我们抬头看到的都是蓝色。你猜，傍晚的天空为什么变红了呢？")
    yield "home_listen", 0.7, lambda: S.put(phase="listening", mic=0.7, level=0.0, note="我在听，说完松开手")
    yield "home_quit", 0.5, lambda: S.put(phase="idle", ask="quit", note="")
    S.put(ask="")
    face(1)
    yield "mirror", 1.6, lambda: (b.open("mirror"), S.put(pick=1))
    face(0)
    yield "mirror_astro", 1.8, lambda: S.put(pick=4)

    def shot():
        f, fc = still(1)
        m = fx.Mirror()
        b._show(m.render(f, [fc], 0, 1.5), "变身魔镜 · 种子菌帽")
    yield "review", 1.0, shot
    qr = lambda t: SHOTS.add(qr_image(t, edge=2))  # noqa: E731
    yield "share_open", 0.6, lambda: S.put(share="opening")
    yield "share_join", 0.6, lambda: S.put(share="join", qrWifi=qr("WIFI:T:WPA;S:ZhongZiJun-000;P:00000000;;"), qr=qr("http://10.77.7.1/example"), wifiName="ZhongZiJun-000", wifiPass="0000 0000")
    yield "share_scan", 0.6, lambda: S.put(share="scan", phones=1)
    yield "share_done", 0.6, lambda: S.put(share="done")
    yield "share_lan", 0.6, lambda: S.put(share="lan", qrWifi="", phones=0, wifiName="MyHome-5G")
    face(1)
    yield "studio", 1.8, lambda: (b.open("studio"), S.put(pick=1))
    yield "studio_seed", 1.5, lambda: S.put(pick=0)
    yield "studio_orange", 1.5, lambda: S.put(pick=2)
    yield "studio_locked", 0.8, lambda: (S.put(aiPhotos=False), b.setTab("ai"))
    yield "studio_ai", 0.8, lambda: (S.put(aiPhotos=True), b.setTab("ai"))
    yield "consent", 0.5, lambda: S.put(ask="photo")
    yield "drawing", 0.6, lambda: S.put(ask="", busy="正在画我们俩…")
    S.put(busy="")
    if a.ai_photo:
        yield "ai_photo", 1.0, lambda: b._show(fx.to_qimage(cv2.imread(a.ai_photo)), "魔法照相馆 · 太空船")
    yield "faces_ready", 0.8, lambda: b.open("faces")
    face(2)

    def play():
        b.game = {"name": "surprised", "score": [0.5, 0.5], "best": [-1.0, -1.0], "shot": [None, None], "both": 0.0, "on": True}
        S.put(stage="play", round=3, stars=[3, 2], target="surprised", targetName="大吃一惊", left=0.55)
    yield "faces_play", 1.2, play
    yield "faces_pair", 1.2, lambda: (face(7), S.put(pair=True, round=2, stars=[3], stars2=[2], target="laugh", targetName="哈哈大笑", score=0.92, score2=0.55, left=0.6))

    def report():
        it = []
        for k, (n, name, s) in enumerate([("laugh", "哈哈大笑", 3), ("surprised", "大吃一惊", 3), ("pout", "嘟嘟嘴", 2), ("sleepy", "闭眼睡觉", 3), ("tilt", "歪头杀", 2)]):
            f, fc = still([1, 2, 3, 4, 5][k])
            it.append((f, fc, name, n, s))
        b._show(fx.report(it, "表情大师！"), "表情模仿秀 · 13 颗星")
    yield "faces_done", 1.2, report
    yield "comic_pick", 1.0, lambda: b.open("comic")
    face(1)

    def comic():
        b.startComic(0)
        st = S.get("story")
        for k, i in enumerate([6, 2, 2]):
            f, fc = still(i)
            b.panels.append(fx.comic_panel(f, fc, st["panels"][k], k))
        S.put(round=4, panels=[SHOTS.add(q) for q in b.panels])
    yield "comic_shoot", 1.4, comic

    def comic_done():
        f, fc = still(1)
        b.panels.append(fx.comic_panel(f, fc, S.get("story")["panels"][3], 3))
        b._show(fx.comic_page(b.panels), "四格漫画 · 我的第一个机器人")
    yield "comic_done", 1.2, comic_done
    if doodle is not None:
        ims.append(cv2.resize(doodle, (1280, 720)))
        face(len(ims) - 1)
        yield "doodle_aim", 1.0, lambda: b.open("doodle")

        def choose():
            b.before = cv2.resize(doodle, (1280, 720))[40:690, 200:1080].copy()
            S.put(stage="choose", sticker=SHOTS.add(fx.to_qimage(b.before)))
        yield "doodle_choose", 0.9, choose
        yield "doodle_consent", 0.6, lambda: S.put(ask="doodle")
        S.put(ask="")
        yield "doodle_alive", 2.0, b.alive
        yield "doodle_meadow", 1.0, b.snapAlive
        yield "doodle_ai", 1.0, lambda: b._show(fx.before_after(b.before, cv2.imread(a.doodle_ai) if a.doodle_ai else b.before), "涂鸦变变变")
    yield "wall_empty", 0.9, lambda: b.open("wall")

    def wall():
        booth.WORKS.mkdir(parents=True, exist_ok=True)
        for k, (q, title) in enumerate(done):
            q.save(str(booth.WORKS / f"{time.strftime('%Y%m%d')}_{k:06d}_{title.replace(' · ', '-')}.jpg"), "JPG", 92)
        b.open("home")
        b.open("wall")
    yield "wall", 1.5, wall

    def settings():
        from voice import HybridMouth
        names = [f.read_text().split(":")[0].strip() for f in sorted(Path("/sys/class/video4linux").glob("video*/name"))]
        cam, core.mouth = core.cam.device, HybridMouth(None)  # 只取名字：不打开摄像头，也不加载语音模型
        core.mouth.configure(core.cfg)
        core.cam.device = next((n for n in names if "iris" not in n.lower()), cam)
        b.open("settings")
        core.cam.device, core.mouth = cam, None
    yield "settings", 0.9, settings
    yield "teacher", 0.6, lambda: S.put(aiPhotos=False, gate="ai")
    yield "attract", 1.0, lambda: (b.open("home"), S.put(booth=True), core.show("来和我比一比，谁的表情最夸张！", "wink"), S.put(attract=3))


only = set(filter(None, a.only.split(",")))
gen = steps()
last = [time.time()]


def step():
    try:
        name, wait, act = next(gen)
    except StopIteration:
        app.app.quit()
        return
    act()
    if only and name not in only:  # 不截图的页面不用等
        QTimer.singleShot(60, step)
        return

    def saved():
        print(f"{name} {time.time() - last[0]:.1f}s", flush=True)
        last[0] = time.time()
        step()

    def grab():
        app.grab(f"{a.out}/{name}.jpg", saved)
    QTimer.singleShot(int(wait * 1000), grab)


QTimer.singleShot(3600, step)
t0 = time.time()
app.app.exec()
print(f"完成，用时 {time.time() - t0:.0f} 秒", flush=True)
os._exit(0)
