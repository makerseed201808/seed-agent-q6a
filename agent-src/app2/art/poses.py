"""把种子菌的各种表情导出成透明 PNG（漫画、成绩单、合影里用）。在板子上运行：
   QT_QPA_PLATFORM=offscreen QT_QUICK_BACKEND=software python art/poses.py
"""
import sys
from pathlib import Path

from PySide6.QtCore import QEventLoop, QTimer, QUrl
from PySide6.QtGui import QGuiApplication, QImage, QPainter
from PySide6.QtQuick import QQuickView

ROOT = Path(__file__).resolve().parent.parent
app = QGuiApplication(sys.argv)
v = QQuickView()
v.setColor("transparent")
v.setSource(QUrl.fromLocalFile(str(ROOT / "qml/Mascot.qml")))
r = v.rootObject()
r.setProperty("still", True)
r.setHeight(1040)
v.resize(int(r.width()) + 2, 1040)
v.show()
for mood in "neutral happy laugh sad surprised curious sleepy angry pout wink".split():
    r.setProperty("mood", mood)
    loop = QEventLoop()
    QTimer.singleShot(700, loop.quit)
    loop.exec()
    g = v.grabWindow().convertToFormat(QImage.Format_ARGB32)
    g.save(str(ROOT / f"assets/mascot/pose_{mood}.png"))
    print(mood, g.width(), g.height(), "角落透明" if g.pixelColor(2, 2).alpha() == 0 else "背景不透明！")
