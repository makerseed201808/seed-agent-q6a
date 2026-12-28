"""把吉祥物设计图（mascot-design.webp）拆成能动的图层，再做出贴纸帽子、「变成种子菌」场景、桌面图标和给 AI 看的参考图。

用法：python art/layers.py        需要 numpy、scipy、opencv，在电脑上跑就行
图层画布 718x910，和设计图里的大图一样大。五官从图上擦掉，由 qml/Mascot.qml 现画，所以能做表情、眨眼、对口型。
"""
import re
from pathlib import Path

import cv2
import numpy as np
from scipy.interpolate import splev, splprep
from scipy.sparse import csr_matrix
from scipy.sparse.linalg import spsolve

APP = Path(__file__).resolve().parent.parent
OUT = APP / "assets/mascot"
H, W = 910, 718
ART = cv2.imread(str(APP / "art/mascot-design.webp"))[:H, :697]
im = cv2.copyMakeBorder(ART, 0, 0, 0, W - 697, cv2.BORDER_REPLICATE).astype(np.float32)
yy, xx = np.mgrid[0:H, 0:W].astype(np.float32)


def el(r):
    return cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (2 * r + 1, 2 * r + 1))


def grow(m, r):
    return cv2.dilate(m.astype(np.uint8), el(r)) > 0


def shrink(m, r):
    return cv2.erode(m.astype(np.uint8), el(r)) > 0


def soft(m, s=1.0):
    return np.clip((cv2.GaussianBlur(m.astype(np.float32), (0, 0), s) - 0.5) * 1.8 + 0.5, 0, 1)


def spline(pts, n=240, closed=False):
    p = np.array(pts, np.float64)
    if closed:
        p = np.vstack([p, p[:1]])
    t, _ = splprep(p.T, s=0, per=closed)
    return np.stack(splev(np.linspace(0, 1, n), t), 1)


def poly(pts, k=4):
    """边缘平滑的多边形遮罩"""
    m = np.zeros((H * k, W * k), np.uint8)
    cv2.fillPoly(m, [np.round((np.array(pts) + 0.5) * k).astype(np.int32)], 255)
    return cv2.resize(m, (W, H), interpolation=cv2.INTER_AREA).astype(np.float32) / 255


def fill(img, hole, known):
    """补洞：洞里的颜色从四周平滑过渡过来"""
    ys, xs = np.nonzero(hole)
    idx = -np.ones((H, W), int)
    idx[ys, xs] = np.arange(len(ys))
    R, C, V, rhs, n = [], [], [], np.zeros((len(ys), 3)), np.zeros(len(ys))
    for dy, dx in ((0, 1), (0, -1), (1, 0), (-1, 0)):
        y2, x2 = np.clip(ys + dy, 0, H - 1), np.clip(xs + dx, 0, W - 1)
        inn, kn = hole[y2, x2], known[y2, x2] & ~hole[y2, x2]
        i = np.nonzero(inn)[0]
        R.append(i)
        C.append(idx[y2[i], x2[i]])
        V.append(-np.ones(len(i)))
        rhs[kn] += img[y2[kn], x2[kn]]
        n += inn | kn
    R.append(np.arange(len(ys)))
    C.append(np.arange(len(ys)))
    V.append(np.maximum(n, 1e-6))
    A = csr_matrix((np.concatenate(V), (np.concatenate(R), np.concatenate(C))), (len(ys),) * 2)
    out = img.copy()
    out[ys, xs] = np.stack([spsolve(A, rhs[:, c]) for c in range(3)], 1)
    return out


# ---------------------------------------------------------------- 轮廓
b, g, r = cv2.split(im)
m = (((r - b > 7) | (b - r > 48) | (im.max(2) < 110)) * 255).astype(np.uint8)
n, lab, st, _ = cv2.connectedComponentsWithStats(m)
m = np.where(lab == 1 + st[1:, 4].argmax(), 255, 0).astype(np.uint8)
m = cv2.morphologyEx(m, cv2.MORPH_CLOSE, el(4))
ff = m.copy()
cv2.floodFill(ff, None, (0, 0), 255)
sil = (m | cv2.bitwise_not(ff)).astype(np.float32) / 255  # 齿轮、加号是白色的，和背景一样，要填上
feet = np.maximum(poly(spline([(218, 842), (221, 862), (233, 875), (273, 880), (322, 877), (342, 867), (352, 846), (352, 815), (300, 790), (228, 800)], closed=True)),
                  poly(spline([(380.5, 832), (390, 861), (407, 868.5), (457, 872), (507, 869.5), (522, 855), (527, 832), (505, 797), (440, 800), (383, 815)], closed=True)))
sil[yy > 846] = feet[yy > 846]  # 脚底按看到的边线重画，不要影子和倒影
sil = cv2.GaussianBlur(cv2.resize(sil, None, fx=2, fy=2, interpolation=cv2.INTER_CUBIC), (0, 0), 2.6)
sil = cv2.resize(np.clip((sil - 0.5) * 2.2 + 0.40, 0, 1), (W, H), interpolation=cv2.INTER_AREA)
hard = sil > 0.5
orange = (r - b > 95) & (r > 140) & hard & (yy > 585) & (yy < 750)
orange = cv2.morphologyEx(orange.astype(np.uint8), cv2.MORPH_OPEN, el(2)) > 0
tail_h = orange & (yy > 659 - (xx - 443) * 17 / 62) & (xx > 438) & (xx < 545)
band_h = orange & ~tail_h

# ---------------------------------------------------------------- 帽子和头：擦掉五官，脖子往围巾里多留一截，歪头时不会露缝
face = np.zeros((H, W), np.uint8)
cv2.ellipse(face, ((333.5, 502), (57, 85), -3), 1, -1)
cv2.ellipse(face, ((476, 500.5), (51, 84), -3), 1, -1)
cv2.polylines(face, [np.array([(390, 526), (398, 536), (411, 540), (423, 536), (431, 525)], np.int32)], False, 1, 17)
clean = fill(im, face > 0, face == 0)
band_top = np.where(band_h.any(0), band_h.argmax(0), 604)[None, :]
top_h = hard & ~orange & (yy < band_top)
neck = poly(spline([(214, 585), (222, 622), (262, 645), (365, 652), (470, 645), (507, 620), (513, 585)])) > 0.5
edge = grow(orange, 3)
hole = (neck & (edge | ~top_h) & (yy > 588)) | (neck & grow(band_h, 4))
top_rgb = fill(clean, hole, top_h & ~edge)
top_a = np.where(hole | shrink(neck, 1) & (yy > 590), 1, np.where(top_h | (yy < 560), sil, 0)).astype(np.float32)
top_a[(yy >= 560) & ~top_h & ~hole] = 0

# ---------------------------------------------------------------- 身体：拿掉手臂和围巾，补成完整的肚子
left = spline([(246, 612), (224, 648), (211, 690), (205.5, 725), (207.5, 752), (214.5, 780), (228, 801)])
right = spline([(488, 612), (509, 648), (521, 690), (526, 725), (523.5, 748), (515.5, 780), (505, 797)])
torso = poly(np.vstack([left, right[::-1]]))
inner = spline([(250, 636), (257, 653), (253.5, 668), (243, 684), (253, 695), (259.5, 713), (257.5, 728), (249, 743), (237, 753), (220, 757.5), (206, 757)])
armL_h = (poly(np.vstack([inner, [(140, 760), (140, 620), (215, 620)]])) > 0.5) & hard & ~orange & (yy > 622)
body_h = (torso > 0.5) | (hard & (yy > 756) & ~armL_h)
known = body_h & hard & ~grow(orange, 4) & ~grow(armL_h, 20) & ~grow(tail_h, 15) & ~grow(band_h, 9) & ~((xx > 500) & (yy < 752))
src, rim = im.copy(), np.zeros((H, W), bool)
for line, box in ((left, im[764:776, 214:217]), (right, im[756:770, 515:519])):  # 边线的颜色照着没被挡住的那一段
    for x, y in line:
        if 630 < y < 757:
            src[round(y), round(x)] = np.median(box.reshape(-1, 3), 0)
            rim[round(y), round(x)] = True
body_rgb = fill(src, body_h & ~known & ~rim, known | rim)
body_a = np.where(yy > 757, sil, torso).astype(np.float32)


def part(mask, rgb, reach):
    """一个部件，加上它落在身体上的影子（用半透明的深色表示）"""
    a = soft(mask, 0.9) * np.where(body_h, 1, sil)
    tint = np.array([40, 62, 92], np.float32)
    near = grow(mask, reach) & body_h
    s = np.clip(((body_rgb - im) / np.maximum(body_rgb - tint, 20)).mean(2), 0, 0.6) * near
    s = cv2.GaussianBlur(s, (0, 0), 1.2) * near * ~grow(orange & ~mask, 2)
    al = a + s * (1 - a)
    return (rgb * a[..., None] + tint * (s * (1 - a))[..., None]) / np.maximum(al, 1e-4)[..., None], al


def extend(mask, whole, r):
    """mask 里面用原图，往外延伸到 whole 的部分补颜色"""
    core = shrink(mask, r)
    return np.where(core[..., None], im, fill(im, whole & ~core, core))


tail2 = tail_h | (poly([(446, 664), (447, 640), (500, 628), (508, 650)]) > 0.5)
armR_h = hard & ~orange & (xx > 500) & (yy > 624) & (yy < 752) & (torso < 0.5)
hidden = grow(armR_h, 14) & (torso > 0.3)


def tube(p0, p1, p2, r0, r1):
    """一条弯弯的圆管：每个像素离中心多远、表面朝哪边"""
    t = np.linspace(0, 1, 160)[:, None]
    c = (1 - t) ** 2 * np.array(p0) + 2 * t * (1 - t) * np.array(p1) + t ** 2 * np.array(p2)
    R = r0 + (r1 - r0) * t[:, 0]
    d = np.hypot(xx[..., None] - c[:, 0], yy[..., None] - c[:, 1]) / R
    k = d.argmin(2)
    nx, ny = (xx - c[k, 0]) / R[k], (yy - c[k, 1]) / R[k]
    nz = np.sqrt(np.clip(1 - nx ** 2 - ny ** 2, 0, 1))
    return np.take_along_axis(d, k[..., None], 2)[..., 0], np.stack([np.ones_like(nx), nx, ny, nz, nx * ny, ny * nz, nx * nz, nx * nx - ny * ny, nz * nz], -1)


d, basis = tube((245, 655), (146, 693), (222, 719), 37, 37)  # 从叉腰的手学明暗，再照着画举起来的手
fit = shrink(armL_h, 2) & (d < 0.97) & (xx < 235)
coef = np.linalg.lstsq(basis[fit], im[fit], rcond=None)[0]


def raised(p0, p1, p2):
    d, basis = tube(p0, p1, p2, 33, 37)
    return np.clip(np.einsum("ijk,kc->ijc", basis, coef), 0, 255), np.clip((1 - d) * 35 / 1.5 + 0.5, 0, 1)


ground = np.exp(-(((xx - 365) / 215) ** 2 + ((yy - 872) / 17) ** 2) ** 1.15) * 0.5
for cx, cy, w in ((280, 879, 66), (455, 872, 70)):
    ground += np.exp(-(((xx - cx) / w) ** 2 + ((yy - cy) / 7) ** 2)) * 0.35
PARTS = {  # 从后往前叠
    "shadow": (np.zeros((H, W, 3), np.float32) + np.array([150, 112, 84]), np.clip(ground, 0, 0.7)),
    "upL": raised((262, 668), (138, 712), (108, 620)),
    "upR": raised((468, 668), (592, 712), (622, 620)),
    "armR": (extend(armR_h, hidden | grow(armR_h, 2), 2), np.maximum(np.where(armR_h, sil, 0), hidden)),
    "body": (body_rgb, body_a),
    "armL": part(armL_h, extend(armL_h, grow(armL_h, 2), 2), 12),
    "top": (top_rgb, top_a),
    "tail": part(tail2, extend(tail_h, tail2, 3), 13),
    "band": part(band_h, extend(band_h, grow(band_h, 3), 1), 8),
}


def rgba(c, a):
    return np.dstack([np.clip(c, 0, 255), np.clip(a, 0, 1) * 255]).round().astype(np.uint8)


def over(dst, c, a):
    a = np.clip(a, 0, 1)[..., None]
    return dst * (1 - a) + c * a


# ---------------------------------------------------------------- 帽子（不要头）：贴纸和场景用
RIM = [(190.5, 530), (190.5, 512), (195, 494), (207, 484), (225, 474.5), (263, 458.5), (313, 445.5), (363, 439), (413, 438.5), (463, 444), (497, 453), (520, 463.5), (528.5, 471),
       (534, 488), (538.5, 515), (539.5, 532), (536, 552), (529, 571), (521, 585), (500, 600), (365, 612), (225, 602), (203, 580), (195, 562), (191.5, 545)]
head = poly(spline(RIM, 600, closed=True))
hat_a = top_a * (1 - soft(head > 0.5, 0.8)) * ~(neck & (yy > 575))
n, lab, st, _ = cv2.connectedComponentsWithStats((hat_a > 0.02).astype(np.uint8))
hat_a = np.where(lab == 1 + st[1:, 4].argmax(), hat_a, 0)  # 边上零星的碎点不要
hat_rgb = np.where(grow(head > 0.5, 2)[..., None], fill(top_rgb, grow(head > 0.5, 2), ~grow(head > 0.5, 2)), top_rgb)  # 开口边上不留头的颜色


def make_sticker(k=1.05):
    """贴纸画布 1000x1160：两眼中点在 (500, 720)，两眼相距 150。帽檐压在额头上"""
    d = cv2.distanceTransform((hat_a < 0.5).astype(np.uint8), cv2.DIST_L2, 5)
    shade = 0.34 * np.exp(-d / 10) * (head > 0.5) * np.clip((505 - yy) / 40, 0, 1) * (hat_a < 0.98)  # 帽檐落在额头上的影子
    al = hat_a + shade * (1 - hat_a)
    c = (hat_rgb * hat_a[..., None] + np.array([30, 40, 58]) * (shade * (1 - hat_a))[..., None]) / np.maximum(al, 1e-4)[..., None]
    M = np.float32([[k, 0, 500 - 365 * k], [0, k, 625 - 441 * k]])
    pm = cv2.warpAffine(np.dstack([c * al[..., None], al * 255]).astype(np.float32), M, (1000, 1160), flags=cv2.INTER_CUBIC)
    a = np.clip(pm[..., 3] / 255, 0, 1)
    s = rgba(pm[..., :3] / np.maximum(a, 1e-3)[..., None], a)
    cv2.imwrite(str(APP / "assets/stickers/s_seed.png"), s)
    ys, xs = np.nonzero(s[..., 3] > 8)
    c = s[ys.min():ys.max() + 1, xs.min():xs.max() + 1]
    side = max(c.shape[:2]) + 10
    t = np.zeros((side, side, 4), np.uint8)
    y, x = (side - c.shape[0]) // 2, (side - c.shape[1]) // 2
    t[y:y + c.shape[0], x:x + c.shape[1]] = c
    cv2.imwrite(str(APP / "assets/stickers/t_seed.png"), cv2.resize(t, (232, 232), interpolation=cv2.INTER_AREA))


def make_scene(k=1.1, longer=232):
    """「变成种子菌」：把头拉长，中间留出放真人脸的地方。洞的位置写在 effects.SCENES 里"""
    H2 = H + longer
    stretch = (595 - 441 + longer) / (595 - 441)
    hh = head > 0.5
    top_line = np.where(hh.any(0), hh.argmax(0), 595).astype(np.float32)  # 每一列从帽檐往下拉长
    core = shrink(hh, 3)
    head_rgb = fill(top_rgb, grow(hh, 8) & ~core, core)
    gy, gx = np.mgrid[0:H2, 0:W].astype(np.float32)
    sy = np.where(gy > top_line, top_line + (gy - top_line) / stretch, gy).astype(np.float32)
    headc = cv2.remap(head_rgb.astype(np.float32), gx, sy, cv2.INTER_CUBIC, borderMode=cv2.BORDER_REPLICATE)
    heada = cv2.remap(head, gx, sy, cv2.INTER_LINEAR) * (gy < band_top + longer + 24)  # 下巴藏进围巾里就够了
    down = lambda c: cv2.copyMakeBorder(np.asarray(c, np.float32), longer, 0, 0, 0, cv2.BORDER_CONSTANT, value=0)  # noqa: E731
    pad = lambda c: cv2.copyMakeBorder(np.asarray(c, np.float32), 0, longer, 0, 0, cv2.BORDER_CONSTANT, value=0)  # noqa: E731
    pm = np.zeros((H2, W, 4), np.float32)
    layers = [(down(PARTS[n][0]), down(PARTS[n][1])) for n in ("armR", "body", "armL")] + [(pad(hat_rgb), pad(hat_a)), (headc, heada)] + [(down(PARTS[n][0]), down(PARTS[n][1])) for n in ("tail", "band")]
    for c, a in layers:
        a = np.clip(a, 0, 1)[..., None]
        pm = pm * (1 - a) + np.dstack([c, np.full((H2, W), 255.0)]) * a
    bg = cv2.imread(str(APP / "assets/scenes/forest.jpg")).astype(np.float32)
    M = np.float32([[k, 0, 960 - 365 * k], [0, k, 472 - 441 * k]])
    pm = cv2.warpAffine(pm.astype(np.float32), M, (1920, 1080), flags=cv2.INTER_CUBIC)
    a = np.clip(pm[..., 3:] / 255, 0, 1)
    halo = cv2.GaussianBlur(a[..., 0], (0, 0), 26)[..., None] * 0.35 * (1 - a)  # 人偶和背景之间一圈淡淡的影子
    cv2.imwrite(str(APP / "assets/scenes/seed.jpg"), np.clip(bg * (1 - halo) * (1 - a) + pm[..., :3], 0, 255).astype(np.uint8), [1, 93])
    # 选场景时的小图：同一片森林，站着原来比例的种子菌
    k = 1.12
    pm = cv2.warpAffine(np.dstack([im * sil[..., None], sil * 255]).astype(np.float32), np.float32([[k, 0, 960 - 365 * k], [0, k, 26 - 31 * k]]), (1920, 1080), flags=cv2.INTER_CUBIC)
    a = np.clip(pm[..., 3:] / 255, 0, 1)
    halo = cv2.GaussianBlur(a[..., 0], (0, 0), 26)[..., None] * 0.35 * (1 - a)
    t = np.clip(bg * (1 - halo) * (1 - a) + pm[..., :3], 0, 255).astype(np.uint8)[:840, 360:1560]
    cv2.imwrite(str(APP / "assets/scenes/seed_thumb.jpg"), t, [1, 90])


def make_icon(side=256):
    """桌面图标：整个种子菌，透明底"""
    c = np.zeros((H + 20, H + 20, 4), np.float32)
    x = (H + 20 - 697) // 2
    c[10:10 + H, x:x + 697] = np.dstack([im * sil[..., None], sil * 255])[:, :697]
    s = cv2.resize(c, (side, side), interpolation=cv2.INTER_AREA)
    a = np.clip(s[..., 3] / 255, 0, 1)
    cv2.imwrite(str(APP / "assets/icon.png"), rgba(s[..., :3] / np.maximum(a, 1e-3)[..., None], a))


if __name__ == "__main__":
    qml = (APP / "qml/Mascot.qml").read_text(encoding="utf-8")
    for name, (c, a) in PARTS.items():
        p = rgba(c, a)
        ys, xs = np.nonzero(p[..., 3])
        x0, y0 = int(xs.min()), int(ys.min())
        cv2.imwrite(str(OUT / f"m_{name}.png"), p[y0:ys.max() + 1, x0:xs.max() + 1])
        found = re.search(rf'part: "{name}"; x: (\d+); y: (\d+)', qml)
        print(f"{name:7s} {x0:4d} {y0:4d}", "" if found and (int(found[1]), int(found[2])) == (x0, y0) else "← Mascot.qml 里的位置要改成这个")
    make_sticker()
    make_scene()
    make_icon()
    page = np.full((1240, 1000, 3), 255, np.uint8)  # 给 AI 看的参考图：设计图原样放在白底上
    page[165:165 + H, 150:150 + 697] = ART
    cv2.imwrite(str(OUT / "ref.jpg"), page, [1, 95])
    print("好了")
