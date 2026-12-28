"""界面和后台之间的「黑板」。

后台线程用 S.put(名字=值) 往上写，QML 界面里用 st.名字 读，值一变界面自动刷新。
另外还有两样共用的东西：HUB 传实时画面，SHOTS 存内存里的照片（没点保存就不会写到硬盘）。
"""
import ctypes
import itertools
import threading

from PySide6.QtCore import QObject, QSize, Qt, Signal, Slot
from PySide6.QtGui import QColor, QImage
from PySide6.QtQml import QQmlPropertyMap
from PySide6.QtQuick import QQuickImageProvider, QQuickPaintedItem

_NONE = object()


class Store(QObject):
    _put = Signal(str, object)

    def __init__(self, **kv):
        super().__init__()
        self.map, self._v, self._lock = QQmlPropertyMap(self), {}, threading.Lock()
        self._put.connect(self._apply)
        self.map.valueChanged.connect(self._from_qml)
        self.put(**kv)

    @Slot(str, object)
    def _apply(self, k, v):
        self.map.insert(k, v)

    def _from_qml(self, k, v):
        """界面自己改了值（例如 st.ask = "quit"），后台也要知道"""
        with self._lock:
            self._v[k] = v

    def put(self, **kv):
        """任何线程都可以调用；值没变就不打扰界面"""
        for k, v in kv.items():
            with self._lock:
                old = self._v.get(k, _NONE)
                if old is not _NONE and type(old) is type(v) and old == v:
                    continue
                self._v[k] = v
            self._put.emit(k, v)

    def get(self, k):
        return self._v[k]

    def bump(self, k):
        """计数 +1，用来触发一次性的动画（闪光、跳舞……）"""
        self.put(**{k: self._v.get(k, 0) + 1})


S = Store(
    page="home", booted=False, bootText="正在醒来…",
    # 对话
    phase="boot", mood="happy", level=0.0, mic=0.0, gazeX=0.0, gazeY=0.0, dance=0, heard="", reply="", tool="", note="", picture="",
    handsfree=False, chips=[], log=[],
    # 状态
    brain="cloud", online=True, brainName="", hasKey=False, camera=True, cameraText="", aiPhotos=False, volume=80, info="", version="2.0", booth=False, attract=0, pair=False, score2=0.0, stars2=[], aiLeft=0, aiLimit=300, closing=False, localBad=False,
    # 互动应用
    tab="live", pick=0, faces=0, tip="", count=0, flash=0, shot="", shotTitle="", saved=False, busy="", error="", ask="",
    stage="", target="", targetName="", score=0.0, left=1.0, round=0, stars=[], story={}, panels=[], sticker="", stories=[],
    works=[], share="", qr="", qrText="", qrWifi="", wifiName="", wifiPass="", phones=0, toast="", toastTick=0, themes=[], scenes=[], stickers=[], custom="",
    logOpen=False, zoom="", gate="", windowed=False)


class _Hub(QObject):
    ready = Signal()

    def __init__(self):
        super().__init__()
        self.frame = None

    def push(self, q):
        self.frame = q
        self.ready.emit()


HUB = _Hub()


class LiveView(QQuickPaintedItem):
    """实时画面。固定 1280x720 的纹理，放大交给 GPU。"""

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setTextureSize(QSize(1280, 720))
        self.setOpaquePainting(True)
        self.setRenderTarget(QQuickPaintedItem.Image)
        HUB.ready.connect(self._go)

    @Slot()
    def _go(self):
        if self.isVisible():
            self.update()

    def paint(self, p):
        q = HUB.frame
        p.resetTransform()
        if q is None:
            p.fillRect(0, 0, 1280, 720, QColor("#dfeaf3"))
        else:
            p.drawImage(0, 0, q)


class _Shots(QQuickImageProvider):
    """image://shots/编号 → 内存里的图片，只留最近 24 张"""

    def __init__(self):
        super().__init__(QQuickImageProvider.Image)
        self.items, self.ids = {}, itertools.count(1)

    def add(self, q):
        i = str(next(self.ids))
        self.items[i] = q
        for old in list(self.items)[:-24]:
            del self.items[old]
        return f"image://shots/{i}"

    def of(self, url):
        return self.items.get(url.rsplit("/", 1)[-1])

    def clear(self):
        self.items.clear()

    def requestImage(self, i, size, req):
        q = self.items.get(i) or QImage(2, 2, QImage.Format_ARGB32)
        if req.width() > 0 and req.width() < q.width():
            q = q.scaledToWidth(req.width(), Qt.SmoothTransformation)
        return q


SHOTS = _Shots()


def trim():
    """把用完的内存还给系统。画面都是大图，C 库会把空出来的内存一直攒着，玩久了就越占越多"""
    ctypes.CDLL("libc.so.6").malloc_trim(0)


def toast(text):
    S.put(toast=text)
    S.bump("toastTick")
