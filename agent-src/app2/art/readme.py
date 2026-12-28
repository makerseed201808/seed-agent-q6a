"""README 的配图：把界面截图、工坊 logo 和吉祥物做成 docs/images 里的图。

  python art/readme.py 截图文件夹
截图先用 tests/preview.py 在板子的屏幕上截好（1920x1080）。要装 numpy、opencv-python、Pillow。
"""
import sys
from pathlib import Path

import cv2
import numpy as np
from PIL import Image, ImageDraw, ImageFilter, ImageFont

APP = Path(__file__).resolve().parent.parent
ROOT = APP.parent.parent
A, OUT = APP / "assets", ROOT / "docs/images"
BLUE, INK, GREY, SKY = "#0079c8", "#16121f", "#5d6b7a", (230, 242, 251)  # 和 qml/Theme.qml 一样
UI = {"home_speak": "ui-home", "mirror": "ui-mirror", "faces_pair": "ui-pk", "studio": "ui-studio", "studio_seed": "ui-seed", "studio_orange": "ui-orange", "ai_photo": "ui-ai-photo",
      "comic_done": "ui-comic", "doodle_alive": "ui-doodle", "doodle_ai": "ui-doodle-ai", "wall": "ui-wall", "settings": "ui-settings"}


def font(size, weight=900):
    return ImageFont.truetype(str(A / f"fonts/NotoSansSC-{weight}.ttf"), size)


def save(im, name, q=88):
    im.convert("RGB").save(OUT / f"{name}.jpg", quality=q, optimize=True, progressive=True)
    print(f"{name}.jpg {im.width}x{im.height} {(OUT / f'{name}.jpg').stat().st_size // 1024} KB")


def pil(a):
    return Image.fromarray(np.clip(a, 0, 255).astype(np.uint8))


def warp(screen, quad, size):
    """把界面贴到四个角上，返回画面和边缘平滑的遮罩"""
    h, w = screen.shape[:2]
    m = cv2.getPerspectiveTransform(np.float32([[0, 0], [w, 0], [w, h], [0, h]]), np.float32(quad))
    s = cv2.GaussianBlur(screen, (0, 0), 0.7)
    on = cv2.warpPerspective(np.full((h, w), 255, np.uint8), m, size, flags=cv2.INTER_LINEAR)
    return cv2.warpPerspective(s, m, size, flags=cv2.INTER_CUBIC, borderMode=cv2.BORDER_REPLICATE).astype(np.float32), cv2.GaussianBlur(on, (0, 0), 0.8).astype(np.float32)[..., None] / 255


def device(screen):
    """外壳效果图换成实物的黄色，屏幕里放上界面，背景透明"""
    im = np.array(Image.open(ROOT / "case/3D-Builder版/效果图/1-正面.png").convert("RGB"))
    h, w = im.shape[:2]
    pick = lambda at, tol: cv2.floodFill(im.copy(), (k := np.zeros((h + 2, w + 2), np.uint8)), at, 0, (tol,) * 3, (tol,) * 3, 4 | 255 << 8 | cv2.FLOODFILL_MASK_ONLY | cv2.FLOODFILL_FIXED_RANGE) and k[1:-1, 1:-1]
    back = pick((2, 2), 3)
    glass = cv2.morphologyEx(np.maximum(pick((600, 400), 6), pick((600, 685), 6)), cv2.MORPH_CLOSE, np.ones((5, 5)))
    light = cv2.morphologyEx(cv2.cvtColor(im, cv2.COLOR_RGB2GRAY), cv2.MORPH_CLOSE, np.ones((3, 3))).astype(np.float32) / 222  # 顺便擦掉细的轮廓线
    out = np.clip(light, 0, 1.05)[..., None] ** 0.75 * np.float32([252, 214, 12])
    out[glass > 0] = (13, 14, 18)
    k = 2
    out, back = cv2.resize(out, None, fx=k, fy=k, interpolation=cv2.INTER_LINEAR), cv2.resize(back, None, fx=k, fy=k, interpolation=cv2.INTER_LINEAR)
    s, on = warp(screen, np.float32([[216, 121], [1071, 191], [1016, 697], [161, 627]]) * k, (w * k, h * k))
    out = out * (1 - on) + s * on
    d = pil(out)
    d.putalpha(pil(255 - cv2.GaussianBlur(back, (0, 0), 1.2).astype(np.float32)))
    return d.crop(d.getchannel("A").point(lambda v: 255 * (v > 128)).getbbox())


def shadow(im, box, dark, blur):
    s = Image.new("L", im.size)
    ImageDraw.Draw(s).ellipse(box, fill=dark)
    im.paste((40, 70, 60), mask=s.filter(ImageFilter.GaussianBlur(blur)))


def fit(im, height):
    return im.resize((round(im.width * height / im.height), height), Image.LANCZOS)


def banner(screen):
    W, H = 1920, 720
    sky = np.array(Image.open(A / "home.jpg").convert("RGB")).astype(np.float32)
    t = np.clip((np.arange(H) - 400) / 90, 0, 1)[:, None, None]
    im = sky[:H] * (1 - t) + sky[330:330 + H] * t
    veil = np.clip(1.2 - np.arange(W) / 900, 0, 0.5)[None, :, None]  # 左边放字，云淡一点
    im = pil(im * (1 - veil) + 252 * veil)
    d = ImageDraw.Draw(im)
    logo = fit(Image.open(A / "logo/logo-horizontal.png"), 104)
    im.paste(logo, (92, 70), logo)
    d.text((84, 418), "种子菌", font=font(196), fill=INK, anchor="ls")
    d.text((690, 418), "2.0", font=font(104), fill=BLUE, anchor="ls")
    d.text((92, 512), "住在 7 寸触摸屏里的 AI 小伙伴", font=font(50), fill=INK, anchor="ls")
    x = 92
    for t in ("能聊天", "能看见", "能一起玩"):
        f = font(38, 500)
        w = f.getlength(t) + 60
        d.rounded_rectangle((x, 560, x + w, 632), 36, fill="white", outline="#9ccbeb", width=3)
        d.text((x + w / 2, 595), t, font=f, fill=BLUE, anchor="mm")
        x += w + 20
    dev = fit(device(screen), 640)
    shadow(im, (1150, 640, 1850, 712), 120, 16)
    im.paste(dev, (1100, 44), dev)
    who = fit(Image.open(A / "mascot/pose_laugh.png"), 410)
    im.paste(who, (850, 300), who)
    save(im, "banner", 90)


def photo(screen):
    """实物照片是 1.0 时拍的：外壳不动，只把屏幕里的画面换成现在的界面"""
    im = np.array(Image.open(OUT / "printed-front.jpg").convert("RGB")).astype(np.float32)
    s, on = warp(screen, [[233, 377], [1671, 394], [1604, 1230], [235, 1112]], (im.shape[1], im.shape[0]))
    s = (s / 255) ** 1.12 * np.float32([216, 226, 246])  # 照片里屏幕的白色偏蓝
    s += np.random.default_rng(1).normal(0, 2.2, s.shape[:2])[..., None]
    lit = s * on + im * (1 - on)
    glow = cv2.GaussianBlur(s * on, (0, 0), 40) * 0.10
    save(pil(lit + glow * (1 - on)).resize((1600, 1200), Image.LANCZOS), "device-front", 86)


def moods():
    W, H = 1920, 460
    im = Image.new("RGB", (W, H), SKY)
    d = ImageDraw.Draw(im)
    logo = fit(Image.open(A / "logo/logo-square.png").convert("RGB"), 300)
    im.paste(pil(np.array(logo).astype(np.float32) * np.float32(SKY) / 255), (76, 60))  # 白底换成浅蓝
    d.text((76 + logo.width / 2, 412), "工坊的 logo", font=font(34, 500), fill=GREY, anchor="mm")
    for i, (p, t) in enumerate([("happy", "高兴"), ("laugh", "大笑"), ("wink", "眨眼"), ("surprised", "惊讶"), ("pout", "嘟嘴")]):
        m = fit(Image.open(A / f"mascot/pose_{p}.png"), 346)
        x = 560 + i * 288
        im.paste(m, (x - m.width // 2, 24), m)
        d.text((x, 412), t, font=font(34, 500), fill=GREY, anchor="mm")
    d.line((392, 90, 392, 370), fill="#b9d9ee", width=3)
    save(im, "mascot")


def main(shots):
    pic = lambda n: Image.open(shots / f"{n}.jpg").convert("RGB")
    for n, out in UI.items():
        save(pic(n).resize((1280, 720), Image.LANCZOS), out)
    for i, n in enumerate(("share_join", "share_scan"), 1):  # 扫码窗口：只留中间的卡片
        card = pic(n).crop((200, 50, 1720, 1030))
        m = Image.new("L", card.size)
        ImageDraw.Draw(m).rounded_rectangle((1, 1, card.width - 2, card.height - 2), 50, fill=255)
        card = Image.composite(card, Image.new("RGB", card.size, "white"), m)
        ImageDraw.Draw(card).rounded_rectangle((1, 1, card.width - 2, card.height - 2), 50, outline="#c9d6e0", width=3)
        save(card.resize((1280, 825), Image.LANCZOS), f"ui-scan-{i}")
    banner(np.array(pic("attract")))
    photo(np.array(pic("home")))
    moods()


main(Path(sys.argv[1]))
