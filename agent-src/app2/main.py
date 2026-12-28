"""种子菌 2.0 —— 科创课堂上的屏幕交互机器人（Radxa Dragon Q6A）

界面用 Qt Quick（qml/ 文件夹，GPU 渲染），对话在 core.py，互动应用在 booth.py。
"""
import faulthandler
import json
import os
import signal
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent
sys.path.insert(0, str(ROOT))
os.environ.setdefault("QT_QPA_PLATFORM", "wayland;xcb")
os.environ.setdefault("QT_SCALE_FACTOR_ROUNDING_POLICY", "PassThrough")
os.environ.setdefault("GLOG_minloglevel", "2")

from PySide6.QtCore import QEvent, QObject, QTimer, QUrl  # noqa: E402
from PySide6.QtGui import QFont, QFontDatabase, QGuiApplication  # noqa: E402
from PySide6.QtQml import QQmlApplicationEngine, qmlRegisterType  # noqa: E402

from booth import Booth  # noqa: E402
from core import Core  # noqa: E402
from state import SHOTS, LiveView, S  # noqa: E402
from tools import NPU_LOCK  # noqa: E402
from vision import Camera  # noqa: E402


class Touches(QObject):
    """记住最后一次有人碰屏幕是什么时候"""

    def __init__(self, core):
        super().__init__()
        self.core = core

    def eventFilter(self, _o, e):
        if e.type() in (QEvent.MouseButtonPress, QEvent.TouchBegin):
            self.core.touch()
        return False


class App:
    def __init__(self, source=None, light=False):
        self.app = QGuiApplication.instance() or QGuiApplication(sys.argv)
        self.app.setApplicationName("种子菌")
        self.app.setDesktopFileName("seed-agent")
        for f in sorted((ROOT / "assets/fonts").glob("*.ttf")):
            QFontDatabase.addApplicationFont(str(f))
        font = QFont("Noto Sans SC")
        font.setWeight(QFont.Medium)
        self.app.setFont(font)
        self.cam = Camera(source)
        self.core = Core(self.cam, light)
        self.booth = Booth(self.cam, self.core)
        self.cam.start()
        qmlRegisterType(LiveView, "Seed", 1, 0, "LiveView")
        self.engine = QQmlApplicationEngine()
        self.engine.addImageProvider("shots", SHOTS)
        ctx = self.engine.rootContext()
        for name, obj in (("st", S.map), ("core", self.core), ("booth", self.booth)):
            ctx.setContextProperty(name, obj)
        self.engine.load(QUrl.fromLocalFile(str(ROOT / "qml/Main.qml")))
        if not self.engine.rootObjects():
            sys.exit("界面没有加载成功")
        self.win = self.engine.rootObjects()[0]
        self.touches = Touches(self.core)
        self.win.installEventFilter(self.touches)
        self.app.aboutToQuit.connect(self.close)

    def grab(self, path, done=lambda: None):
        """截图存成文件，存好以后调用 done()"""
        self.win.setProperty("grabTo", str(path))
        t = QTimer(self.app, interval=60)
        t.timeout.connect(lambda: self.win.property("grabTo") or (t.stop(), done()))
        t.start()

    def close(self):
        self.booth.close()
        self.core.close()

    def poll(self):
        """远程调试：touch snap.request 截图到 screen.png；echo 文字 > ask.request 模拟提问；echo mirror > open.request 打开应用；
        touch state.request 把运行状态写到 state.json（不含照片和聊天内容）"""
        for name in ("snap", "ask", "open", "state"):
            f = ROOT / f"{name}.request"
            if not f.exists():
                continue
            text = f.read_text(encoding="utf-8").strip()
            f.unlink()
            if name == "snap":
                self.win.setProperty("grabTo", str(ROOT / "screen.png"))
            elif name == "state":
                now = time.monotonic()
                d = {k: S.get(k) for k in ("page", "stage", "phase", "busy", "error", "ask", "tip", "faces", "brain", "online", "booth", "aiPhotos", "aiLeft", "aiLimit", "cameraText", "round", "stars", "stars2", "share", "phones", "wifiName")}
                d |= {"touch_ago": round(now - self.core.last_touch), "person_ago": round(now - self.core.last_person), "talk_ago": round(now - self.core.last_talk), "shots": len(SHOTS.items)}
                (ROOT / "state.json").write_text(json.dumps(d, ensure_ascii=False), encoding="utf-8")
            elif name == "ask":
                self.core.ask(text)
            else:
                self.booth.open(text or "home")


def main():
    signal.signal(signal.SIGINT, signal.SIG_DFL)
    faulthandler.register(signal.SIGALRM, chain=True)  # 看门狗的闹钟响了：写下每个线程卡在哪一行，然后结束程序（见 core._tick）
    a = App()
    signal.signal(signal.SIGTERM, lambda *_: a.core.quit())
    t = QTimer(a.app, interval=500)
    t.timeout.connect(a.poll)
    t.start()
    code = a.app.exec()
    signal.alarm(0)  # 正常退出，关掉看门狗
    NPU_LOCK.acquire(timeout=25)  # 等 NPU 把这次回答跑完再走：中途断开会弄坏模型引擎，本地大脑就再也起不来，只能重启板子
    os._exit(code)  # 后台线程都是守护线程，直接退出最干净


if __name__ == "__main__":
    main()
