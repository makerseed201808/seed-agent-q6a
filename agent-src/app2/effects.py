"""把脸变好玩：魔镜贴纸、把脸「长」进场景、漫画滤镜、拍立得相框。全部在板子本地计算。"""
import random
import time
from pathlib import Path

import cv2
import numpy as np
from PySide6.QtCore import QPointF, QRectF, Qt
from PySide6.QtGui import QColor, QFont, QFontMetricsF, QImage, QPainter, QPainterPath, QPen, QPolygonF

from vision import BROW_A, BROW_B, CHEEKS, EYE_A, EYE_B, LIPS, OVAL

ASSETS = Path(__file__).parent / "assets"
INK, BLUE = QColor("#16121f"), QColor("#0079c8")


# ---------------------------------------------------------------- 图片格式转换
def to_qimage(bgr):
    """BGR → QImage（自带内存，可以跨线程传）"""
    h, w = bgr.shape[:2]
    a = cv2.cvtColor(bgr, cv2.COLOR_BGR2BGRA)
    return QImage(a.data, w, h, w * 4, QImage.Format_RGB32).copy()


def to_bgr(q):
    q = q.convertToFormat(QImage.Format_RGB32)
    a = np.frombuffer(q.constBits(), np.uint8).reshape(q.height(), q.bytesPerLine() // 4, 4)[:, :q.width()]
    return cv2.cvtColor(a, cv2.COLOR_BGRA2BGR)


# ---------------------------------------------------------------- 贴纸
STICKERS = [("seed", "种子菌帽", "leaf"), ("cat", "小猫咪", "fish"), ("rabbit", "小兔子", "carrot"), ("engineer", "小工程师", "gear"),
            ("astro", "宇航员", "star"), ("robot", "机器人", "bolt"), ("santa", "圣诞帽", "snow"), ("crown", "小皇冠", "heart")]


class Sticker:
    """一套贴纸：按上下两块裁掉透明边，再备好几种大小，画的时候挑接近的，又快又清楚"""

    def __init__(self, name):
        im = QImage(str(ASSETS / f"stickers/s_{name}.png")).convertToFormat(QImage.Format_ARGB32_Premultiplied)
        w, h = im.width(), im.height()
        al = np.frombuffer(im.constBits(), np.uint8).reshape(h, w, 4)[:, :, 3]
        rows = np.where(al.max(1) > 6)[0]
        cuts, start = [], rows[0]
        for a, b in zip(rows, rows[1:]):
            if b - a > 24:
                cuts.append((start, a))
                start = b
        cuts.append((start, rows[-1]))
        self.parts = []
        for y0, y1 in cuts:
            xs = np.where(al[y0:y1 + 1].max(0) > 6)[0]
            x0, x1 = int(xs[0]), int(xs[-1])
            piece = im.copy(x0, int(y0), x1 - x0 + 1, int(y1 - y0) + 1)
            lv = [(k, piece if k == 1 else piece.scaled(max(1, int(piece.width() * k)), max(1, int(piece.height() * k)),
                                                       Qt.IgnoreAspectRatio, Qt.SmoothTransformation)) for k in (1, 0.5, 0.25)]
            self.parts.append((x0 - 500, int(y0) - 720, piece.width(), piece.height(), lv))

    def draw(self, p, face, k=1.0):
        s = face.iod * k / 150
        p.save()
        p.translate(float(face.eye[0]) * k, float(face.eye[1]) * k)
        p.rotate(face.roll)
        for x, y, w, h, lv in self.parts:
            im = next((i for q, i in reversed(lv) if q >= s * 0.95), lv[0][1])
            p.drawImage(QRectF(x * s, y * s, w * s, h * s), im)
        p.restore()


class Particles:
    """张开嘴巴，喷出小东西"""

    def __init__(self):
        self.items, self.t, self.credit = [], time.monotonic(), 0.0

    def step(self, faces, img):
        now = time.monotonic()
        dt, self.t = min(0.1, now - self.t), now
        for f in faces:
            if f.jaw > 0.32 and len(self.items) < 90:
                self.credit += dt * (7 + 14 * f.jaw)
                while self.credit > 1:
                    self.credit -= 1
                    a = random.uniform(0.15, 1.05)  # 往左右两边喷，尽量不挡住脸
                    a = -a if random.random() < 0.5 else a - np.pi
                    v = f.iod * random.uniform(4.2, 7.6)
                    self.items.append([float(f.mouth[0]), float(f.mouth[1]), v * np.cos(a), v * np.sin(a), random.uniform(0, 360),
                                       random.uniform(-260, 260), 1.7, f.iod * random.uniform(0.42, 0.8), img])
        for q in self.items:
            q[0] += q[2] * dt
            q[1] += q[3] * dt
            q[3] += 520 * dt
            q[4] += q[5] * dt
            q[6] -= dt
        self.items = [q for q in self.items if q[6] > 0]

    def draw(self, p, k=1.0):
        for x, y, _, _, r, _, life, size, img in self.items:
            p.save()
            p.setOpacity(min(1.0, life / 0.4))
            size *= min(1.0, 0.25 + (1.7 - life) * 2.6)  # 从嘴里出来时很小，飞远了才变大
            p.translate(x * k, y * k)
            p.rotate(r)
            p.drawImage(QRectF(-size * k / 2, -size * k / 2, size * k, size * k), img)
            p.restore()


class Mirror:
    """变身魔镜"""

    def __init__(self):
        self.cache, self.fx = {}, {}
        self.parts = Particles()

    def _get(self, i):
        name, _, fx = STICKERS[i]
        if name not in self.cache:
            self.cache[name] = Sticker(name)
            self.fx[fx] = QImage(str(ASSETS / f"stickers/fx_{fx}.png")).convertToFormat(QImage.Format_ARGB32_Premultiplied).scaled(
                96, 96, Qt.KeepAspectRatio, Qt.SmoothTransformation)
        return self.cache[name], self.fx[fx]

    def render(self, bgr, faces, i, k=1.0, step=True):
        """k：输出放大倍数（现场 1 倍，拍照 1.5 倍 = 1920x1080）"""
        st, fx = self._get(i)
        if k != 1:
            bgr = cv2.resize(bgr, None, fx=k, fy=k, interpolation=cv2.INTER_CUBIC)
        q = to_qimage(bgr)
        if step:
            self.parts.step(faces, fx)
        p = QPainter(q)
        p.setRenderHints(QPainter.Antialiasing | QPainter.SmoothPixmapTransform)
        for f in reversed(faces):
            st.draw(p, f, k)
        self.parts.draw(p, k)
        p.end()
        return q


# ---------------------------------------------------------------- 把脸放进场景
# 名字, 标题, 脸的中心和高度（1920x1080 坐标）, 方式：skin=五官长在表面上 real=保留真实肤色 window=从窗口看出去
# 每个场景：洞口的位置（中心 x、y、半宽、半高，1920x1080 坐标）和做法
#   hole   洞洞板：像景区的拍照立牌，从洞里露出真实的脸
#   crack  蛋壳上的裂口，形状直接从图里取
#   window 圆形舷窗，能看到头和肩膀
#   alive  会说话的水果：只有眼睛、眉毛、嘴巴是真的（中心 x、y、脸高）
SCENES = [("seed", "变成种子菌", (960, 652, 126, 158), "hole"), ("sunflower", "向日葵", (960, 530, 236, 290), "hole"),
          ("orange", "会说话的橙子", (966, 500, 560), "alive"), ("moon", "月亮晚安", (944, 508, 240, 296), "hole"),
          ("dino", "恐龙蛋", (958, 516, 214, 262), "crack"), ("snowman", "雪人", (945, 446, 178, 214), "hole"),
          ("astro", "太空舷窗", (960, 505, 424, 424), "window")]


class Scene:
    def __init__(self, name, title, geo, mode):
        self.name, self.title, self.geo, self.mode = name, title, geo, mode
        self.big, over = self._load(name)
        self.small = cv2.resize(self.big, (1280, 720), interpolation=cv2.INTER_AREA)
        self.over = over  # 挡在脸前面的东西（帽檐、围巾），0～1
        self._plate, self.at = {}, None

    @staticmethod
    def _load(name):
        if name != "seed":
            im = cv2.imread(str(ASSETS / f"scenes/{name}.jpg"))
            over = None
            if name == "snowman":  # 雪是白的，帽子和围巾颜色鲜艳
                over = cv2.GaussianBlur(np.clip((cv2.cvtColor(im, cv2.COLOR_BGR2HSV)[..., 1].astype(np.float32) - 95) / 40, 0, 1), (0, 0), 1.2)
            return im, over
        # 森林草地 + 去掉五官的种子菌
        q = QImage(str(ASSETS / "scenes/forest.jpg")).convertToFormat(QImage.Format_RGB32)
        cap = QImage(q.size(), QImage.Format_RGB32)
        cap.fill(QColor("#000000"))
        import json
        pos = json.loads((ASSETS / "mascot/layers.json").read_text())
        k, x0, y0 = 0.66, 960 - 500 * 0.66, 8
        for target, names in ((q, ("shadow", "body", "armL", "armR", "sprout", "cap")), (cap, ("cap",))):
            p = _painter(target)
            for n in names:
                im = QImage(str(ASSETS / f"mascot/m_{n}.png"))
                if target is cap:  # 只要轮廓：涂成白色
                    w = QImage(im.size(), QImage.Format_ARGB32_Premultiplied)
                    w.fill(QColor("#ffffff"))
                    pp = QPainter(w)
                    pp.setCompositionMode(QPainter.CompositionMode_DestinationIn)
                    pp.drawImage(0, 0, im)
                    pp.end()
                    im = w
                p.drawImage(QRectF(x0 + pos[n][0] * k, y0 + pos[n][1] * k, im.width() * k, im.height() * k), im)
            p.end()
        return to_bgr(q), to_bgr(cap)[..., 1].astype(np.float32) / 255

    def plate(self, big):
        """洞口只算一次：背景（带一圈软边）、脸要乘的明暗、位置"""
        if big in self._plate:
            return self._plate[big]
        im = self.big if big else self.small
        k = im.shape[1] / 1920
        cx, cy, hw, hh = (v * k for v in self.geo)
        r = max(hw, hh) * (1.42 if self.mode == "crack" else 1.16)
        x0, y0, x1, y1 = max(0, int(cx - r)), max(0, int(cy - r)), min(im.shape[1], int(cx + r)), min(im.shape[0], int(cy + r))
        yy, xx = np.mgrid[y0:y1, x0:x1].astype(np.float32)
        X, Y = (xx - cx) / hw, (yy - cy) / hh
        t = np.hypot(X, Y)
        ramp = lambda a, b, v: (lambda u: u * u * (3 - 2 * u))(np.clip((v - a) / (b - a), 0, 1))  # noqa: E731
        base = im[y0:y1, x0:x1].astype(np.float32)
        if self.mode == "crack":  # 从洞中心往外「倒颜料」，填到蛋壳边为止
            m = np.zeros((im.shape[0] + 2, im.shape[1] + 2), np.uint8)
            cv2.floodFill(cv2.GaussianBlur(im, (0, 0), 1.5 * k + 0.5), m, (int(cx), int(cy)), 0, (3, 3, 3), (3, 3, 3), 4 | (255 << 8) | cv2.FLOODFILL_MASK_ONLY)
            m = cv2.morphologyEx(m[1:-1, 1:-1], cv2.MORPH_CLOSE, np.ones((9, 9), np.uint8))[y0:y1, x0:x1]
            A = np.clip(cv2.GaussianBlur(m.astype(np.float32) / 255, (0, 0), 1.6 * k + 0.4) * 1.6 - 0.45, 0, 1)
            deep = cv2.GaussianBlur(m.astype(np.float32) / 255, (0, 0), 26 * k)
            shade = 0.42 + 0.58 * ramp(0.50, 0.92, deep)
            shade *= 1 - 0.55 * ramp(1.0, 1.45, t)  # 脸以外的地方暗下去，像在蛋里面
        else:
            A = np.clip((1 - t) * hw / 1.3 + 0.5, 0, 1)
            up = np.clip(-Y, 0, 1)
            shade = 1 - ramp(0.74, 1.0, t) * ((0.10 + 0.30 * up) if self.mode == "window" else (0.18 + 0.40 * up))
            if self.mode == "hole":  # 洞口一圈软边，像人偶服的帽兜
                e = (t - 1) / 0.105
                ring = np.where((e > 0) & (e < 1), 1 + 0.13 * np.sin(np.pi * np.clip(e, 0, 1)) * (0.5 + 0.5 * Y), 1) - 0.17 * np.exp(-((e - 1) / 0.35) ** 2) * (e > 0)
                if self.over is not None:
                    ring = 1 + (ring - 1) * (1 - self._over(big)[y0:y1, x0:x1])
                base = np.clip(base * ring[..., None], 0, 255)
        if self.over is not None:
            A = A * (1 - self._over(big)[y0:y1, x0:x1])
        pl = {"box": (x0, y0, x1, y1), "c": (cx - x0, cy - y0), "half": (hw, hh), "bg": base * (1 - A[..., None]), "A": A,
              "mul": cv2.merge([(shade * A).astype(np.float32)] * 3), "dark": base * 0.55}
        self._plate[big] = pl
        return pl

    def _over(self, big):
        return self.over if big else cv2.resize(self.over, (1280, 720), interpolation=cv2.INTER_AREA)


def _mask(size, polys, soft, q=4):
    """几个多边形 → 边缘柔和的 0～1 遮罩（三通道）。先在 1/4 大小上画再放大，快很多"""
    m = np.zeros((size[1] // q + 1, size[0] // q + 1), np.uint8)
    for pts, grow in polys:
        c = pts.mean(0)
        cv2.fillConvexPoly(m, cv2.convexHull((((pts - c) * grow + c) / q).astype(np.int32)), 255, cv2.LINE_AA)
    m = cv2.GaussianBlur(m, (0, 0), max(0.8, soft / q)).astype(np.float32) / 255
    return cv2.merge([cv2.resize(m, size, interpolation=cv2.INTER_LINEAR)] * 3)


def _mix(a, b, m):
    """a 和 b 按遮罩 m 混合"""
    return cv2.add(a, cv2.multiply(cv2.subtract(b, a), m))


TONE = np.float32((166, 188, 226))  # 光线正常时皮肤的亮度，只用来估计要提亮多少
_CURVE = np.clip(255 * (1 - np.exp(-np.arange(256) / 255 * 1.7)) / (1 - np.exp(-1.7)), 0, 252).astype(np.uint8)  # 提亮暗部、压住高光


def skin_of(img, pts, fh):
    """脸颊的颜色"""
    rad = max(2, int(fh * 0.025))
    smp = [img[max(0, y - rad):max(0, y + rad), max(0, x - rad):max(0, x + rad)].reshape(-1, 3) for x, y in pts[CHEEKS].astype(int)]
    smp = [q for q in smp if len(q)] or [img.reshape(-1, 3)]
    return np.median(np.concatenate(smp), axis=0).astype(np.float32) + 1


def portrait(img, pts, fh):
    """普通摄像头拍的脸 → 好看的脸：提亮、去偏色、抹平光影和噪点，眼睛和嘴巴保持清楚。只调光线和皮肤，不改长相"""
    size = (img.shape[1], img.shape[0])
    gain = np.clip(TONE / skin_of(img, pts, fh), 0.8, 2.4)
    gain = (gain ** 0.55) * (float(gain.mean()) ** 0.30)  # 亮度多补一点，颜色只纠正一半，保留每个人自己的肤色
    q = 8  # 光影是大块的，在 1/8 大小上算就够了
    m = np.zeros((size[1] // q + 1, size[0] // q + 1), np.float32)
    o = pts[OVAL]
    cv2.fillConvexPoly(m, cv2.convexHull((((o - o.mean(0)) * 0.94 + o.mean(0)) / q).astype(np.int32)), 1.0)
    L = cv2.resize(cv2.cvtColor(img, cv2.COLOR_BGR2GRAY), (m.shape[1], m.shape[0]), interpolation=cv2.INTER_AREA).astype(np.float32) + 4
    sg = max(0.8, fh * 0.13 / q)
    low = cv2.GaussianBlur(L * m, (0, 0), sg) / (cv2.GaussianBlur(m, (0, 0), sg) + 1e-3)
    k = np.clip((float((L * m).sum() / max(1.0, float(m.sum()))) / np.maximum(low, 6)) ** 0.55, 0.75, 1.45)
    w = np.clip(cv2.GaussianBlur(m, (0, 0), sg * 0.6) * 1.6, 0, 1)
    k = cv2.resize(cv2.GaussianBlur(k * w + (1 - w), (0, 0), 1.2), size, interpolation=cv2.INTER_LINEAR)
    F = cv2.multiply(img.astype(np.float32), cv2.merge([k * float(g) for g in gain]))
    u = cv2.LUT(cv2.convertScaleAbs(F), _CURVE)
    d = 7 if fh < 300 else 9
    sm = cv2.bilateralFilter(cv2.bilateralFilter(u, d, 32, d), d, 20, d)
    yc = cv2.cvtColor(sm, cv2.COLOR_BGR2YCrCb)  # 暗光下的彩色噪点：颜色抹得更匀
    c = cv2.GaussianBlur(yc[..., 1:], (0, 0), max(1.0, fh * 0.022))
    sm = cv2.cvtColor(cv2.merge([yc[..., 0], c[..., 0], c[..., 1]]), cv2.COLOR_YCrCb2BGR).astype(np.float32)
    E = _mask(size, [(pts[EYE_A], 1.8), (pts[EYE_B], 1.8), (pts[LIPS], 1.10), (pts[BROW_A], 1.2), (pts[BROW_B], 1.2)], fh * 0.028)
    yc = cv2.cvtColor(cv2.GaussianBlur(u, (0, 0), 0.7), cv2.COLOR_BGR2YCrCb)
    c = cv2.GaussianBlur(yc[..., 1:], (0, 0), max(1.0, fh * 0.011))
    det = cv2.cvtColor(cv2.merge([yc[..., 0], c[..., 0], c[..., 1]]), cv2.COLOR_YCrCb2BGR).astype(np.float32)
    det = cv2.addWeighted(det, 1.45, cv2.GaussianBlur(det, (0, 0), max(1.0, fh * 0.012)), -0.45, 0)
    F = _mix(sm, det, cv2.multiply(E, (0.8, 0.8, 0.8, 0)))
    g = cv2.cvtColor(cv2.convertScaleAbs(F), cv2.COLOR_BGR2GRAY)
    return cv2.addWeighted(F, 1.18, cv2.merge([g] * 3).astype(np.float32), -0.18, 0)


def put_face(bgr, face, scene, big=False, person=None):
    """把脸放进场景。big=True 出 1920x1080 成片；person 是人像遮罩（成片时把背景换掉）"""
    out = (scene.big if big else scene.small).copy()
    if face is None:
        scene.at = None
        return out
    return _alive(bgr, face, scene, out) if scene.mode == "alive" else _hole(bgr, face, scene, out, big, person)


def _steady(scene, big, now):
    """脸的位置和大小稍微平滑一下，画面不会抖"""
    now = np.float32(now)
    if big or scene.at is None or abs(now[0] / scene.at[0] - 1) > 0.25:
        scene.at = scene.at if big and scene.at is not None else now
        return now
    scene.at = scene.at + (now - scene.at) * (0.35 if np.abs(now - scene.at).max() < 6 else 0.75)
    return scene.at


def _hole(bgr, face, scene, out, big, person):
    pl = scene.plate(big)
    x0, y0, x1, y1 = pl["box"]
    (cx, cy), (hw, hh), p = pl["c"], pl["half"], face.p
    if scene.mode == "window":
        s, c = hh * 0.98 / face.height, face.center + np.float32([0, face.height * 0.16])
    else:  # 脸正好填满洞口
        s = max(2 * hh * 0.985 / face.height, 2 * hw * 1.02 / float(np.linalg.norm(p[234] - p[454])))
        c = (p[10] + p[152] + p[234] + p[454]) / 4
    s, u, v = _steady(scene, big, (s * (1 if not big else 1), *c))
    size = (x1 - x0, y1 - y0)
    q = 1.0 if big else min(1.0, 330 / max(size))  # 直播时在小一点的图上修脸，再放大
    small = (max(8, round(size[0] * q)), max(8, round(size[1] * q)))
    M = np.float32([[s, 0, cx - s * u], [0, s, cy - s * v]]) * q
    P = cv2.warpAffine(bgr, M, small, flags=cv2.INTER_AREA if s * q < 0.7 else cv2.INTER_LINEAR if not big else cv2.INTER_CUBIC, borderMode=cv2.BORDER_REPLICATE)
    P = portrait(P, p @ M[:, :2].T + M[:, 2], face.height * s * q)
    if q < 1:
        P = cv2.resize(P, size, interpolation=cv2.INTER_LINEAR)
    if person is not None:  # 成片：人像以外换成洞里的底色
        pm = cv2.warpAffine(person, M, small, flags=cv2.INTER_LINEAR)
        P = _mix(pl["dark"], P, cv2.merge([pm] * 3))
    out[y0:y1, x0:x1] = cv2.convertScaleAbs(cv2.add(pl["bg"], cv2.multiply(P, pl["mul"])))
    return out


def _alive(bgr, face, scene, out, eye=1.5, lip=1.3):
    """只有眼睛和嘴巴是真的，其余还是水果自己的皮；眉毛是画上去的，跟着真人的眉毛动。五官放大一点，更像动画片"""
    k = out.shape[1] / 1920
    cx, cy, fh = (v * k for v in scene.geo)
    p, H, W = face.p, *bgr.shape[:2]
    # 先把整张脸修好，再从里面取五官
    q = min(1.0, 420 / face.height) if out.shape[1] > 1300 else min(1.0, 300 / face.height)
    r = face.height * 0.75
    a0, b0 = max(0, int(face.center[0] - r)), max(0, int(face.center[1] - r))
    a1, b1 = min(W, int(face.center[0] + r)), min(H, int(face.center[1] + r))
    if a1 - a0 < 40 or b1 - b0 < 40:
        return out
    crop = bgr[b0:b1, a0:a1]
    if q < 1:
        crop = cv2.resize(crop, None, fx=q, fy=q, interpolation=cv2.INTER_AREA)
    pts = (p - (a0, b0)) * q
    P = cv2.convertScaleAbs(portrait(crop, pts, face.height * q))
    skin = np.minimum(skin_of(P, pts, face.height * q), 235)
    s = fh / (face.height * q)
    ang = np.radians(face.roll) * 0.8
    R = np.float32([[np.cos(ang), -np.sin(ang)], [np.sin(ang), np.cos(ang)]])
    mid = np.float32([cx + (face.center[0] / W - 0.5) * fh * 0.16, cy + (face.center[1] / H - 0.5) * fh * 0.10])  # 跟着人左右看
    first = p[EYE_A].mean(0)[0] < p[EYE_B].mean(0)[0]
    eyes = ((EYE_A, BROW_A), (EYE_B, BROW_B)) if first else ((EYE_B, BROW_B), (EYE_A, BROW_A))
    for idx, brow, off, z in ((*eyes[0], (-0.235, -0.12), eye), (*eyes[1], (0.235, -0.12), eye), (LIPS, None, (0, 0.26), lip)):
        o = (pts[idx].min(0) + pts[idx].max(0)) / 2
        g, t = s * z, mid + R @ np.float32(off) * fh
        w = max(20.0, float(np.ptp(pts[idx][:, 0])) * g)
        rw, rh = int(w * 1.05), int(w * 1.05)
        x0, y0, x1, y1 = max(0, int(t[0] - rw)), max(0, int(t[1] - rh)), min(out.shape[1], int(t[0] + rw)), min(out.shape[0], int(t[1] + rh))
        size = (x1 - x0, y1 - y0)
        M = np.float32([[g, 0, t[0] - x0 - g * o[0]], [0, g, t[1] - y0 - g * o[1]]])
        F = cv2.warpAffine(P, M, size, flags=cv2.INTER_CUBIC, borderMode=cv2.BORDER_REPLICATE).astype(np.float32)
        at = pts @ M[:, :2].T + M[:, 2]
        b = out[y0:y1, x0:x1].astype(np.float32)
        dark = cv2.multiply(F, tuple(1 / float(c) for c in skin) + (0,))  # 只取比皮肤暗的部分：睫毛、眉毛
        dark = np.clip((dark - 0.16) / 0.66, 0.08, 1)
        b = _mix(b, cv2.multiply(b, (0.80, 0.80, 0.80, 0)), _mask(size, [(at[idx], 1.30)], w * 0.10))  # 五官周围压暗一点，像陷进去
        b = _mix(b, cv2.multiply(b, dark), _mask(size, [(at[idx], 1.22)], w * 0.045, 2))
        b = _mix(b, cv2.multiply(F, (1.06, 1.06, 1.06, 0)) if brow is not None else F, _mask(size, [(at[idx], 1.04 if brow is not None else 0.99)], w * 0.022, 2))
        out[y0:y1, x0:x1] = cv2.convertScaleAbs(b)
        if brow is not None:  # 卡通眉毛：位置和弯度取自真人，刘海、眼镜框不会混进来
            q4 = (pts[brow] - o) * g + t
            axis = q4 - q4.mean(0)
            _u, _s, vt = np.linalg.svd(axis, full_matrices=False)
            d = vt[0] if vt[0][0] > 0 else -vt[0]
            a = axis @ d
            grid = np.linspace(a.min(), a.max(), 9)
            n = np.float32([-d[1], d[0]])
            fit = np.polyfit(a, axis @ n, 2)
            line = q4.mean(0) + grid[:, None] * d + np.polyval(fit, grid)[:, None] * n
            for (xa, ya), (xb, yb), h in zip(line[:-1], line[1:], np.sin(np.linspace(0.35, 2.7, 8))):
                cv2.line(out, (int(xa * 8), int(ya * 8)), (int(xb * 8), int(yb * 8)), (24, 52, 104), max(2, int(fh * 0.030 * (0.45 + 0.55 * h))), cv2.LINE_AA, 3)
    return out


class Light:
    """现场光线暗的时候，把整个画面提亮一点。只看脸有多亮，慢慢变，不会一闪一闪"""

    def __init__(self):
        self.g = 1.0

    def __call__(self, m, fs):
        if fs:
            b, g, r = skin_of(m, fs[0].p, fs[0].height)
            want = float(np.clip(176 / (0.114 * b + 0.587 * g + 0.299 * r), 1.0, 1.75))
            self.g += (want - self.g) * 0.08
        if self.g < 1.04:
            return m
        return cv2.LUT(m, (255 * (1 - (1 - np.arange(256) / 255) ** self.g)).astype(np.uint8))


# ---------------------------------------------------------------- 漫画滤镜
def comic(bgr, dots=True):
    """照片 → 漫画：先抹平细节，再压成几个色阶，叠上墨线和网点"""
    h, w = bgr.shape[:2]
    s = 960 / w
    im = cv2.resize(bgr, (960, round(h * s)), interpolation=cv2.INTER_AREA)
    sm = im
    for _ in range(4):
        sm = cv2.bilateralFilter(sm, 9, 34, 9)
    hsv = cv2.cvtColor(sm, cv2.COLOR_BGR2HSV).astype(np.float32)
    v = hsv[..., 2]
    lo, hi = np.percentile(v, (2, 98))
    v = np.clip((v - lo) / max(1, hi - lo), 0, 1)
    n = 6
    q = (np.floor(v * n) + np.clip((v * n % 1 - 0.42) / 0.16, 0, 1)) / n  # 台阶边缘留一点过渡
    hsv[..., 2] = np.clip(0.2 + 0.86 * q, 0, 1) * 255
    hsv[..., 1] = np.clip(hsv[..., 1] * 1.45 + 8, 0, 255)
    col = cv2.cvtColor(hsv.astype(np.uint8), cv2.COLOR_HSV2BGR).astype(np.float32)
    if dots:  # 暗部网点
        yy, xx = np.mgrid[0:im.shape[0], 0:im.shape[1]].astype(np.float32)
        u, t = (xx + yy) * 0.7071 / 7, (xx - yy) * 0.7071 / 7
        dot = np.hypot(u % 1 - 0.5, t % 1 - 0.5)
        r = np.clip(0.60 - v, 0, 0.5) * 0.9
        col *= (1 - 0.34 * np.clip((r - dot) * 6, 0, 1))[..., None]
    g = cv2.cvtColor(sm, cv2.COLOR_BGR2GRAY).astype(np.float32) / 255
    d = cv2.GaussianBlur(g, (0, 0), 1.1) - 0.975 * cv2.GaussianBlur(g, (0, 0), 2.6)
    line = np.clip(1 + np.tanh(70 * (d - 0.006)), 0, 1)
    col *= (0.08 + 0.92 * line)[..., None]
    return cv2.resize(np.clip(col, 0, 255).astype(np.uint8), (w, h), interpolation=cv2.INTER_CUBIC)


# ---------------------------------------------------------------- 文字和相框
def font(px, black=True):
    f = QFont("Noto Sans SC")
    f.setPixelSize(int(px))
    f.setWeight(QFont.Black if black else QFont.Medium)
    return f


_logo = {}


def logo(name):
    if name not in _logo:
        _logo[name] = QImage(str(ASSETS / f"logo/{name}.png"))
    return _logo[name]


def framed(q, title):
    """拍立得相框：白边，左下角工坊 logo，右下角标题和日期（学生带走的照片都有它）"""
    w, h = q.width(), q.height()
    m, foot = round(w * 0.028), round(w * 0.093)
    c = QImage(w + 2 * m, h + m + foot, QImage.Format_RGB32)
    c.fill(QColor("#ffffff"))
    p = QPainter(c)
    p.setRenderHints(QPainter.Antialiasing | QPainter.SmoothPixmapTransform | QPainter.TextAntialiasing)
    p.drawImage(QRectF(m, m, w, h), q)
    lg = logo("logo-horizontal")
    lh = foot * 0.50
    lw = lh * lg.width() / lg.height()
    y = m + h + (foot - lh) / 2
    p.drawImage(QRectF(m, y, lw, lh), lg)
    p.setPen(INK)
    p.setFont(font(foot * 0.27))
    p.drawText(QRectF(0, m + h, w + m, foot * 0.58), Qt.AlignRight | Qt.AlignBottom, title)
    p.setPen(QColor("#5d6b7a"))
    p.setFont(font(foot * 0.18, False))
    p.drawText(QRectF(0, m + h + foot * 0.58, w + m, foot * 0.4), Qt.AlignRight | Qt.AlignTop, time.strftime("%Y.%m.%d · 种子菌"))
    p.end()
    return c


def _pose(mood):
    """带表情的种子菌（透明底）"""
    f = ASSETS / f"mascot/pose_{mood}.png"
    return logo_like(f if f.exists() else ASSETS / "mascot/pose_happy.png")


def logo_like(path):
    if path not in _logo:
        _logo[path] = QImage(str(path))
    return _logo[path]


def _painter(q):
    p = QPainter(q)
    p.setRenderHints(QPainter.Antialiasing | QPainter.SmoothPixmapTransform | QPainter.TextAntialiasing)
    return p


def crop_around(bgr, face, aspect, zoom=2.7, fx=0.5):
    """以脸为中心裁一块。fx：脸放在画面横向的哪里（0.36 = 偏左，给对白留位置）→ (图, 换算函数)"""
    h, w = bgr.shape[:2]
    ch = h if face is None else min(h, max(h * 0.5, face.height * zoom))
    cw = ch * aspect
    if cw > w:
        cw, ch = w, w / aspect
    cx, cy = (w / 2, h / 2) if face is None else face.center
    x = float(np.clip(cx - cw * (0.5 if face is None else fx), 0, w - cw))
    y = float(np.clip(cy - ch * 0.46, 0, h - ch))
    return bgr[int(y):int(y + ch), int(x):int(x + cw)], lambda pt: ((pt[0] - x) / cw, (pt[1] - y) / ch)


# ---------------------------------------------------------------- 四格漫画
def _bubble(p, box, text, tip, px):
    """漫画对白：在 box 范围里画一个气泡，尾巴指向 tip"""
    f = font(px)
    fm = QFontMetricsF(f)
    n = max(1, int(np.ceil(fm.horizontalAdvance(text) / (box.width() - px * 1.5))))
    per = int(np.ceil(len(text) / n))
    lines = [text[i:i + per] for i in range(0, len(text), per)]
    if len(lines) > 1 and lines[-1] in "！？。，…~":  # 标点不单独占一行
        lines[-2] += lines.pop()
    tw = max(fm.horizontalAdvance(t) for t in lines)
    w, h = tw + px * 1.5, len(lines) * px * 1.28 + px * 0.95
    r = QRectF(box.x() + (box.width() - w) / 2, box.y() + (box.height() - h) / 2, w, h)
    body = QPainterPath()
    body.addRoundedRect(r, min(h / 2, px * 1.05), min(h / 2, px * 1.05))
    c, t = r.center(), QPointF(*tip)
    d = t - c
    L = max(1.0, (d.x() ** 2 + d.y() ** 2) ** 0.5)
    u, v = d / L, QPointF(-d.y(), d.x()) / L
    end = c + u * min(L * 0.80, L - px * 0.8)
    tail = QPainterPath()
    tail.addPolygon(QPolygonF([c + v * px * 0.55, end, c - v * px * 0.55]))
    tail.closeSubpath()
    p.setPen(QPen(INK, px * 0.11, Qt.SolidLine, Qt.RoundCap, Qt.RoundJoin))
    p.setBrush(QColor("#ffffff"))
    p.drawPath(body.united(tail))
    p.setFont(f)
    p.setPen(INK)
    y = r.y() + px * 0.42
    for s in lines:
        p.drawText(QRectF(r.x(), y, r.width(), px * 1.28), Qt.AlignCenter, s)
        y += px * 1.28


def comic_panel(bgr, face, panel, index, size=(924, 510)):
    """一格漫画：照片变漫画 + 对白气泡 + 旁边探头的种子菌"""
    W, H = size
    left = index % 2 == 0  # 单数格人在左边，双数格人在右边
    im, at = crop_around(bgr, face, W / H, 2.5, 0.35 if left else 0.65)
    q = to_qimage(comic(cv2.resize(im, (W, H), interpolation=cv2.INTER_AREA if im.shape[0] > H else cv2.INTER_CUBIC)))
    mx, my = at(face.mouth) if face is not None else (0.35 if left else 0.65, 0.5)
    fw = 0.13 if face is None else (face.box[2] - face.box[0]) / im.shape[1] / 2
    p = _painter(q)
    pose = _pose(panel.get("mood", "happy"))
    ph = H * 0.52
    pw = ph * pose.width() / max(1, pose.height())
    p.drawImage(QRectF(W - pw - 16 if left else 16, H - ph * 0.93, pw, ph), pose)
    x0, x1 = ((mx + fw * 1.45) * W, W - 20) if left else (20, (mx - fw * 1.45) * W)
    if x1 - x0 < 300:
        x0, x1 = (W - 320, W - 20) if left else (20, 320)
    if x1 - x0 > 480:
        x0, x1 = (x1 - 480, x1) if left else (x0, x0 + 480)
    _bubble(p, QRectF(x0, 18, x1 - x0, H * 0.42), panel["text"], (mx * W + (fw * W * 0.55 if left else -fw * W * 0.55), my * H), 46)
    p.end()
    return q


def comic_page(panels):
    """四格拼成一页 1920x1080"""
    q = QImage(1920, 1080, QImage.Format_RGB32)
    q.fill(QColor("#ffffff"))
    p = _painter(q)
    for i, im in enumerate(panels):
        r = QRectF(24 + (i % 2) * 948, 18 + (i // 2) * 534, 924, 510)
        p.drawImage(r, im)
        p.setPen(QPen(INK, 7, Qt.SolidLine, Qt.SquareCap, Qt.MiterJoin))
        p.setBrush(Qt.NoBrush)
        p.drawRect(r)
        p.setPen(Qt.NoPen)
        p.setBrush(BLUE)
        n = QRectF(r.x() - 3, r.y() - 3, 62, 62)
        p.drawRect(n)
        p.setPen(QColor("#ffffff"))
        p.setFont(font(40))
        p.drawText(n, Qt.AlignCenter, str(i + 1))
    p.end()
    return q


# ---------------------------------------------------------------- 表情模仿秀：成绩单
def _star(p, cx, cy, r, color):
    pts = []
    for i in range(10):
        a, k = -np.pi / 2 + i * np.pi / 5, r if i % 2 == 0 else r * 0.46
        pts.append(QPointF(cx + k * np.cos(a), cy + k * np.sin(a)))
    p.setPen(QPen(color, r * 0.22, Qt.SolidLine, Qt.RoundCap, Qt.RoundJoin))
    p.setBrush(color)
    p.drawPolygon(QPolygonF(pts))


def report(items, title):
    """items: [(BGR, face, 表情名, 心情, 星星 0～3)] 五张 → 一张 1920x1080 的成绩单"""
    q = logo_like(ASSETS / "home.jpg").convertToFormat(QImage.Format_RGB32)
    p = _painter(q)
    gold, off = QColor("#ffb020"), QColor("#dbe3ea")
    W, H, gx, gy = 584, 486, 42, 36
    for i, (bgr, face, name, _mood, stars) in enumerate(items[:5]):
        x, y = gx + (i % 3) * (W + gx), gy + (i // 3) * (H + gy)
        p.setPen(Qt.NoPen)
        p.setBrush(QColor("#ffffff"))
        p.drawRoundedRect(QRectF(x, y, W, H), 30, 30)
        im, _ = crop_around(bgr, face, (W - 32) / (H - 116), 1.9)
        clip = QPainterPath()
        clip.addRoundedRect(QRectF(x + 16, y + 16, W - 32, H - 116), 18, 18)
        p.save()
        p.setClipPath(clip)
        p.drawImage(QRectF(x + 16, y + 16, W - 32, H - 116), to_qimage(im))
        p.restore()
        p.setPen(INK)
        p.setFont(font(46))
        p.drawText(QRectF(x + 28, y + H - 98, 330, 96), Qt.AlignLeft | Qt.AlignVCenter, name)
        for k in range(3):
            _star(p, x + W - 172 + k * 62, y + H - 50, 23, gold if k < stars else off)
    x, y = gx + 2 * (W + gx), gy + H + gy
    total = sum(it[4] for it in items)
    pose = _pose("laugh" if total >= 10 else "happy")
    ph = H * 0.72
    p.drawImage(QRectF(x + 300, y + H - ph, ph * pose.width() / max(1, pose.height()), ph), pose)
    p.setPen(BLUE)
    p.setFont(font(168))
    p.drawText(QRectF(x + 6, y + 60, 300, 190), Qt.AlignCenter, str(total))
    p.setPen(INK)
    p.setFont(font(46))
    p.drawText(QRectF(x + 6, y + 250, 300, 70), Qt.AlignCenter, f"/ {3 * len(items)} 颗星")
    p.setFont(font(44))
    p.drawText(QRectF(x + 6, y + 340, 300, 70), Qt.AlignCenter, title)
    p.end()
    return q


def pair_report(items, totals, match, title):
    """两人 PK 的成绩单：上排蓝队、下排橙队，各三张；右边是默契度。items 按「蓝、橙、蓝、橙…」排"""
    q = logo_like(ASSETS / "home.jpg").convertToFormat(QImage.Format_RGB32)
    p = _painter(q)
    gold, off, white, team = QColor("#ffb020"), QColor("#dbe3ea"), QColor("#ffffff"), (BLUE, QColor("#ff5a36"))
    W, H = 436, 476
    for i, (bgr, face, name, _mood, stars) in enumerate(items[:6]):
        x, y = 40 + (i // 2) * (W + 24), 40 + (i % 2) * (H + 48)
        p.setPen(Qt.NoPen)
        p.setBrush(team[i % 2])
        p.drawRoundedRect(QRectF(x, y, W, H), 34, 34)
        p.setBrush(white)
        p.drawRoundedRect(QRectF(x + 11, y + 11, W - 22, H - 22), 24, 24)
        iw, ih = W - 46, H - 130
        im, _ = crop_around(bgr, face, iw / ih, 1.8)
        clip = QPainterPath()
        clip.addRoundedRect(QRectF(x + 23, y + 23, iw, ih), 16, 16)
        p.save()
        p.setClipPath(clip)
        p.drawImage(QRectF(x + 23, y + 23, iw, ih), to_qimage(im))
        p.restore()
        p.setPen(INK)
        p.setFont(font(40))
        p.drawText(QRectF(x + 28, y + H - 104, 230, 88), Qt.AlignLeft | Qt.AlignVCenter, name)
        for k in range(3):
            _star(p, x + W - 146 + k * 52, y + H - 60, 19, gold if k < stars else off)
    x, w = 40 + 3 * (W + 24), 1920 - 80 - 3 * (W + 24)
    p.setPen(Qt.NoPen)
    p.setBrush(QColor(255, 255, 255, 225))
    p.drawRoundedRect(QRectF(x, 40, w, 1000), 40, 40)
    text = lambda y, h, size, color, t: (p.setPen(color), p.setFont(font(size)), p.drawText(QRectF(x, y, w, h), Qt.AlignCenter, t))  # noqa: E731
    text(70, 80, 54, INK, "默契度")
    text(140, 190, 150, BLUE, f"{match}%")
    text(350, 80, 46 if len(title) > 6 else 60, INK, title)
    for j, (t, c) in enumerate(zip(("蓝队", "橙队"), team)):
        text(446 + j * 72, 70, 46, c, f"{t}  {totals[j]} 颗星")
    pose = _pose("laugh" if match >= 60 else "wink")
    ph = 420
    pw = ph * pose.width() / max(1, pose.height())
    p.drawImage(QRectF(x + (w - pw) / 2, 1024 - ph, pw, ph), pose)
    p.end()
    return q


# ---------------------------------------------------------------- 涂鸦：从白纸上把画「剪」下来
def cut_doodle(bgr):
    """白纸上的画 → 带白边的贴纸（透明底 QImage）；没找到画就返回 None"""
    h, w = bgr.shape[:2]
    k = 900 / max(h, w)
    im = cv2.resize(bgr, None, fx=k, fy=k, interpolation=cv2.INTER_AREA).astype(np.float32)
    h, w = im.shape[:2]
    # 1. 纸的颜色和光照：用二次曲面拟合「像白纸」的像素，手影和昏暗的角落都能抹平
    s = cv2.resize(im, (w // 6, h // 6), interpolation=cv2.INTER_AREA)
    yy, xx = np.mgrid[0:s.shape[0], 0:s.shape[1]].astype(np.float32)
    basis = lambda x, y: np.stack([np.ones_like(x), x, y, x * y, x * x, y * y], -1)  # noqa: E731
    A = basis(xx / s.shape[1], yy / s.shape[0]).reshape(-1, 6)
    px = s.reshape(-1, 3)
    lum, sat = px.min(1), px.max(1) - px.min(1)
    ok = (lum > np.percentile(lum, 45)) & (sat < np.percentile(sat, 75) + 6)
    for _ in range(4):
        coef, *_r = np.linalg.lstsq(A[ok], px[ok], rcond=None)
        ok = np.abs(px / np.maximum(A @ coef, 20) - 1).max(1) < 0.10
        if ok.sum() < 60:
            return None
    yy, xx = np.mgrid[0:h, 0:w].astype(np.float32)
    paper = (basis(xx / w, yy / h).reshape(-1, 6) @ coef).reshape(h, w, 3)
    ratio = np.clip(im / np.maximum(paper, 20), 0, 1.0)
    # 2. 笔迹 = 比纸暗，或者有颜色
    ink = ((1 - ratio.min(2)) > 0.20).astype(np.uint8)
    ink = cv2.morphologyEx(ink, cv2.MORPH_OPEN, np.ones((2, 2), np.uint8))
    n, lab, st, _c = cv2.connectedComponentsWithStats(cv2.dilate(ink, np.ones((5, 5), np.uint8)))
    keep = np.zeros(n, bool)
    for i in range(1, n):
        x, y, ww, hh, a = st[i]
        edge = x <= 2 or y <= 2 or x + ww >= w - 2 or y + hh >= h - 2  # 碰到边的是手指、桌子
        keep[i] = a > 60 and not edge
    ink &= keep[lab]
    if ink.sum() < 250:
        return None
    # 3. 笔画连成片、填满里面，再往外扩一圈白边
    el = lambda r: cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (2 * r + 1, 2 * r + 1))  # noqa: E731
    m = cv2.morphologyEx(cv2.dilate(ink, el(3)), cv2.MORPH_CLOSE, el(15))
    cs, _h = cv2.findContours(m, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)
    big = max(cv2.contourArea(c) for c in cs)
    m = cv2.drawContours(np.zeros((h, w), np.uint8), [c for c in cs if cv2.contourArea(c) > big * 0.004], -1, 255, -1)
    m = cv2.dilate(cv2.copyMakeBorder(m, 24, 24, 24, 24, cv2.BORDER_CONSTANT), el(13))
    al = np.clip((cv2.GaussianBlur(m.astype(np.float32), (0, 0), 3) / 255 - 0.4) / 0.2, 0, 1)
    col = cv2.copyMakeBorder(np.clip((ratio - 0.12) / 0.80, 0, 1), 24, 24, 24, 24, cv2.BORDER_CONSTANT, value=(1, 1, 1))
    ys, xs = np.where(al > 0.02)
    y0, y1, x0, x1 = ys.min(), ys.max() + 1, xs.min(), xs.max() + 1
    out = np.dstack([col[y0:y1, x0:x1] * al[y0:y1, x0:x1, None], al[y0:y1, x0:x1]])
    out = np.ascontiguousarray((out * 255).astype(np.uint8))
    return QImage(out.data, out.shape[1], out.shape[0], out.shape[1] * 4, QImage.Format_ARGB32_Premultiplied).copy()


def before_after(before, after):
    """左边是 AI 画的插画，右上角是拍到的原图，一眼就能对照 → 1920x1080"""
    q = logo_like(ASSETS / "home.jpg").convertToFormat(QImage.Format_RGB32)
    p = _painter(q)
    W, white = 1480, QColor("#ffffff")
    h, w = after.shape[:2]
    cw, ch = min(w, h * W / 1080), min(h, w * 1080 / W)  # 比例差一点点就裁边，不拉伸
    p.drawImage(QRectF(0, 0, W, 1080), to_qimage(after), QRectF((w - cw) / 2, (h - ch) / 2, cw, ch))
    p.fillRect(QRectF(W, 0, 14, 1080), white)
    pose = _pose("laugh")
    pw = 500 * pose.width() / max(1, pose.height())
    p.drawImage(QRectF(1707 - pw / 2, 550, pw, 500), pose)
    h, w = before.shape[:2]
    iw, ih = 360, 360 * h / w
    p.translate(1707, 300)
    p.rotate(3)
    p.fillRect(QRectF(-iw / 2 - 14, -ih / 2 - 14, iw + 28, ih + 92), QColor(22, 18, 31, 40))
    p.fillRect(QRectF(-iw / 2 - 18, -ih / 2 - 20, iw + 28, ih + 92), white)
    p.drawImage(QRectF(-iw / 2 - 4, -ih / 2 - 6, iw, ih), to_qimage(before))
    p.setPen(INK)
    p.setFont(font(42))
    p.drawText(QRectF(-iw / 2 - 4, ih / 2 - 4, iw, 72), Qt.AlignCenter, "原图")
    p.end()
    return q


def on_meadow(sticker):
    """剪下来的画 + 种子菌，站在草地上合影"""
    q = logo_like(ASSETS / "home.jpg").convertToFormat(QImage.Format_RGB32)
    p = _painter(q)
    k = min(900 / sticker.width(), 800 / sticker.height())
    w, h = sticker.width() * k, sticker.height() * k
    p.setPen(Qt.NoPen)
    p.setBrush(QColor(22, 18, 31, 28))
    p.drawEllipse(QRectF(860 - w * 0.4, 965, w * 0.8, 56))
    p.drawImage(QRectF(860 - w / 2, 1000 - h, w, h), sticker)
    pose = _pose("laugh")
    p.drawImage(QRectF(1440, 470, 560 * pose.width() / max(1, pose.height()), 560), pose)
    p.end()
    return q
