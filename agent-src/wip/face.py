"""种子菌的屏幕形象：参照 Reachy Mini 风格的小机器人（白色圆头、黑色面罩、两只大眼睛、两根天线）。

全部用 QPainter 代码绘制，不依赖图片素材，方便以后换形象。
状态 state:   idle 待机 / listening 在听 / thinking 思考 / speaking 说话 / sleep 休眠
情绪 emotion: neutral 平静 / happy 开心 / sad 难过 / surprised 惊讶 / curious 好奇 / sleepy 困
"""
import math
import random
import time

from PySide6.QtCore import QPointF, QRectF, Qt, QTimer, Signal
from PySide6.QtGui import QBrush, QColor, QLinearGradient, QPainter, QPainterPath, QPen, QRadialGradient
from PySide6.QtWidgets import QWidget

STATE_COLOR = {
    "idle": "#58a6ff",
    "listening": "#3fb950",
    "thinking": "#e3b341",
    "speaking": "#bc8cff",
    "sleep": "#30363d",
}
EMOTIONS = ("neutral", "happy", "sad", "surprised", "curious", "sleepy")


class RobotFace(QWidget):
    tapped = Signal()

    def __init__(self, parent=None):
        super().__init__(parent)
        self.state = "idle"
        self.emotion, self.emotion_until = "neutral", 0.0
        self.gaze, self.gaze_target, self.gaze_set_t = [0.0, 0.0], [0.0, 0.0], 0.0
        self.level = 0.0  # 说话音量 0..1，驱动嘴巴灯条和天线
        self.t0 = time.time()
        self.blink_start, self.next_blink = -9.0, time.time() + 2
        self.idle_look_t = 0.0
        self.dance_until = 0.0
        self.tilt = 0.0
        self.timer = QTimer(self, timeout=self.tick, interval=33)
        self.timer.start()

    # ---- 外部接口
    def set_state(self, s):
        self.state = s

    def set_emotion(self, e, secs=5.0):
        if e in EMOTIONS:
            self.emotion, self.emotion_until = e, time.time() + secs

    def look_at(self, x, y):
        """x, y ∈ [-1, 1]，画面中人的位置（已按镜像处理）。"""
        self.gaze_target = [max(-1, min(1, x)), max(-1, min(1, y))]
        self.gaze_set_t = time.time()

    def dance(self, secs=6.0):
        self.dance_until = time.time() + secs
        self.set_emotion("happy", secs)

    def mousePressEvent(self, e):
        self.tapped.emit()

    # ---- 动画
    def tick(self):
        now = time.time()
        if now >= self.next_blink:
            self.blink_start, self.next_blink = now, now + random.uniform(2.5, 6.0)
        if self.emotion != "neutral" and now > self.emotion_until:
            self.emotion = "neutral"
        if self.state == "thinking":
            tgt = [0.55, -0.7]
        elif now - self.gaze_set_t < 1.5:
            tgt = self.gaze_target
        else:  # 没看到人：自己东张西望
            if now > self.idle_look_t:
                self.idle_look = [random.uniform(-0.6, 0.6), random.uniform(-0.3, 0.3)]
                self.idle_look_t = now + random.uniform(1.5, 4.0)
            tgt = getattr(self, "idle_look", [0, 0])
        for i in (0, 1):
            self.gaze[i] += (tgt[i] - self.gaze[i]) * 0.18
        want_tilt = 0.0
        if now < self.dance_until:
            want_tilt = 16 * math.sin(now * 6)
        elif self.emotion == "curious":
            want_tilt = 11
        elif self.emotion == "sad":
            want_tilt = -5
        elif self.state == "listening":
            want_tilt = 6 * self.gaze[0]
        self.tilt += (want_tilt - self.tilt) * 0.2
        self.update()

    def _blink(self):
        b = time.time() - self.blink_start
        return max(0.0, 1 - abs(b - 0.08) / 0.08) if b < 0.16 else 0.0

    # ---- 绘制
    def paintEvent(self, ev):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        w, h = self.width(), self.height()
        bg = QLinearGradient(0, 0, 0, h)
        bg.setColorAt(0, QColor("#1c2635"))
        bg.setColorAt(1, QColor("#0d1117"))
        p.fillRect(self.rect(), bg)

        now = time.time()
        t = now - self.t0
        s = min(w / 900, h / 820)
        cx, cy = w / 2, h * 0.47
        accent = QColor(STATE_COLOR.get(self.state, "#58a6ff"))
        dancing = now < self.dance_until
        bob = (18 * abs(math.sin(t * 6)) if dancing else 5 * math.sin(t * 1.6)) * s

        # 底座（身体）
        body = QRectF(cx - 190 * s, cy + 170 * s, 380 * s, 230 * s)
        g = QLinearGradient(body.topLeft(), body.bottomLeft())
        g.setColorAt(0, QColor("#e9edf2"))
        g.setColorAt(1, QColor("#9aa4b1"))
        p.setPen(Qt.NoPen)
        p.setBrush(g)
        p.drawRoundedRect(body, 70 * s, 70 * s)
        p.setBrush(QColor("#2d333b"))  # 脖子
        p.drawRoundedRect(QRectF(cx - 60 * s, cy + 140 * s + bob, 120 * s, 50 * s), 20 * s, 20 * s)
        # 胸口状态灯
        p.setBrush(accent)
        p.drawEllipse(QPointF(cx, cy + 290 * s), 14 * s, 14 * s)

        # 状态光圈（在听时一圈圈扩散）
        if self.state == "listening":
            for k in range(2):
                ph = (t * 0.9 + k * 0.5) % 1.0
                c = QColor(accent)
                c.setAlphaF(0.45 * (1 - ph))
                p.setPen(QPen(c, 6 * s))
                p.setBrush(Qt.NoBrush)
                r = (330 + 120 * ph) * s
                p.drawEllipse(QPointF(cx, cy + bob), r, r * 0.78)

        p.save()
        p.translate(cx, cy + bob)
        p.rotate(self.tilt)
        self._antennas(p, s, t, accent, dancing)
        self._head(p, s)
        self._eyes(p, s, t, accent)
        self._mouth(p, s, t, accent)
        p.restore()

        if self.state == "thinking":  # 头顶转圈的小点
            for k in range(3):
                a = t * 3 + k * 2.1
                x = cx + 70 * s * math.cos(a)
                y = cy - 330 * s + bob + 18 * s * math.sin(a)
                c = QColor(accent)
                c.setAlphaF(0.5 + 0.5 * math.sin(a))
                p.setPen(Qt.NoPen)
                p.setBrush(c)
                p.drawEllipse(QPointF(x, y), 11 * s, 11 * s)
        if self.state == "sleep":
            p.setPen(QColor("#8b949e"))
            f = p.font()
            f.setPixelSize(int(46 * s))
            p.setFont(f)
            p.drawText(QPointF(cx + 230 * s, cy - 230 * s + 10 * math.sin(t * 2) * s), "Z z z")

    def _antennas(self, p, s, t, accent, dancing):
        for side in (-1, 1):
            if dancing:
                ang = 25 * math.sin(t * 7 + side)
            elif self.state == "listening":
                ang = 4 * math.sin(t * 2)
            elif self.state == "speaking":
                ang = 8 + 22 * self.level * side * math.sin(t * 12)
            elif self.emotion == "sad" or self.state == "sleep":
                ang = 38
            elif self.emotion == "happy":
                ang = 14 * math.sin(t * 9 + side)
            else:
                ang = 10 + 5 * math.sin(t * 1.3 + side)
            base = QPointF(side * 95 * s, -175 * s)
            L = 175 * s
            rad = math.radians(ang * side)
            tip = QPointF(base.x() + math.sin(rad) * L, base.y() - math.cos(rad) * L)
            ctrl = QPointF(base.x() + math.sin(rad) * L * 0.2, base.y() - L * 0.6)
            path = QPainterPath(base)
            path.quadTo(ctrl, tip)
            p.setPen(QPen(QColor("#2d333b"), 9 * s, Qt.SolidLine, Qt.RoundCap))
            p.setBrush(Qt.NoBrush)
            p.drawPath(path)
            p.setPen(Qt.NoPen)
            glow = QRadialGradient(tip, 26 * s)
            c = QColor(accent)
            c.setAlphaF(0.55)
            glow.setColorAt(0, c)
            glow.setColorAt(1, QColor(0, 0, 0, 0))
            p.setBrush(glow)
            p.drawEllipse(tip, 26 * s, 26 * s)
            p.setBrush(accent)
            p.drawEllipse(tip, 13 * s, 13 * s)

    def _head(self, p, s):
        shell = QRectF(-300 * s, -215 * s, 600 * s, 400 * s)
        g = QLinearGradient(shell.topLeft(), shell.bottomLeft())
        g.setColorAt(0, QColor("#ffffff"))
        g.setColorAt(1, QColor("#c9d1d9"))
        p.setPen(Qt.NoPen)
        p.setBrush(g)
        p.drawRoundedRect(shell, 200 * s, 190 * s)
        plate = QRectF(-255 * s, -115 * s, 510 * s, 215 * s)
        g2 = QLinearGradient(plate.topLeft(), plate.bottomLeft())
        g2.setColorAt(0, QColor("#1f2733"))
        g2.setColorAt(1, QColor("#0b0f14"))
        p.setBrush(g2)
        p.drawRoundedRect(plate, 105 * s, 105 * s)
        self._plate_color = QColor("#141b24")

    def _eyes(self, p, s, t, accent):
        R = 70 * s
        blink = self._blink()
        e = self.emotion
        for i, side in enumerate((-1, 1)):
            c = QPointF(side * 118 * s, -8 * s)
            # 镜头外圈
            p.setPen(QPen(QColor("#3b4452"), 7 * s))
            p.setBrush(QColor("#0a0d12"))
            p.drawEllipse(c, R, R)
            # 虹膜（发光，跟随视线）
            iris_r = R * (0.58 if e == "surprised" else 0.46)
            off = QPointF(self.gaze[0] * R * 0.33, self.gaze[1] * R * 0.30)
            ic = c + off
            glow = QRadialGradient(ic, iris_r * 1.6)
            gc = QColor(accent)
            gc.setAlphaF(0.35)
            glow.setColorAt(0, gc)
            glow.setColorAt(1, QColor(0, 0, 0, 0))
            p.setPen(Qt.NoPen)
            p.setBrush(glow)
            p.drawEllipse(ic, iris_r * 1.6, iris_r * 1.6)
            ig = QRadialGradient(ic, iris_r)
            ig.setColorAt(0, accent.lighter(150))
            ig.setColorAt(1, accent.darker(130))
            p.setBrush(ig)
            p.drawEllipse(ic, iris_r, iris_r)
            p.setBrush(QColor("#05070a"))
            p.drawEllipse(ic, iris_r * 0.45, iris_r * 0.45)
            p.setBrush(QColor(255, 255, 255, 220))
            p.drawEllipse(ic + QPointF(-iris_r * 0.35, -iris_r * 0.4), iris_r * 0.2, iris_r * 0.2)

            # 眼皮（遮挡）——用面罩颜色盖住一部分眼睛
            clip = QPainterPath()
            clip.addEllipse(c, R - 3 * s, R - 3 * s)
            p.save()
            p.setClipPath(clip)
            p.setBrush(self._plate_color)
            top = 0.06
            if e == "sleepy" or self.state == "sleep":
                top = 0.55 if self.state != "sleep" else 0.92
            elif e == "curious":
                top = 0.3 if side < 0 else 0.0
            elif e == "surprised":
                top = 0.0
            top = max(top, blink)
            if e == "sad":
                inner = -side  # 内眼角
                poly = [QPointF(c.x() - R, c.y() - R), QPointF(c.x() + R, c.y() - R),
                        QPointF(c.x() + R, c.y() - R + (0.55 if inner > 0 else 0.15) * 2 * R),
                        QPointF(c.x() - R, c.y() - R + (0.15 if inner > 0 else 0.55) * 2 * R)]
                p.drawPolygon(poly)
            if top > 0:
                p.drawRect(QRectF(c.x() - R, c.y() - R, 2 * R, 2 * R * top))
            if e == "happy":  # 笑眼：下面被一个大圆遮住 → ^ ^
                p.drawEllipse(QPointF(c.x(), c.y() + R * 1.05), R * 1.15, R * 0.95)
            p.restore()

    def _mouth(self, p, s, t, accent):
        y = 72 * s
        if self.state == "speaking":
            n = 9
            for k in range(n):
                hgt = (6 + 34 * self.level * (0.55 + 0.45 * math.sin(t * 18 + k * 1.3))) * s
                x = (k - (n - 1) / 2) * 17 * s
                p.setPen(Qt.NoPen)
                p.setBrush(accent)
                p.drawRoundedRect(QRectF(x - 5 * s, y - hgt / 2, 10 * s, hgt), 5 * s, 5 * s)
            return
        pen = QPen(accent, 7 * s, Qt.SolidLine, Qt.RoundCap)
        p.setPen(pen)
        p.setBrush(Qt.NoBrush)
        path = QPainterPath(QPointF(-38 * s, y))
        curve = {"happy": 26, "sad": -18, "surprised": 0}.get(self.emotion, 8)
        if self.emotion == "surprised":
            p.drawEllipse(QPointF(0, y + 4 * s), 13 * s, 16 * s)
            return
        path.quadTo(QPointF(0, y + curve * s), QPointF(38 * s, y))
        p.drawPath(path)
