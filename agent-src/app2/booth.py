"""互动应用：变身魔镜、魔法照相馆、表情模仿秀、四格漫画、涂鸦变变变、作品墙。

一个后台线程专门负责「看」：取画面 → 找脸 → 画特效 → 交给界面。拍照、倒数、AI 画图在别的线程里做，画面不会卡住。

隐私约定（请不要改掉）：
  · 照片只放在内存里，离开页面就清空；点了「保存」才会写进 works/ 文件夹。
  · 只有「AI 画」和「AI 变插画」会把照片发到云端，而且要老师先在设置里打开，同学每次再点「同意」。
  · 聊天里的「看一看」用云端大脑时也会发一张画面；摊位模式下，人脸先打码再发（brain.py）。
"""
import json
import random
import re
import threading
import time
import traceback
from pathlib import Path

import cv2
import numpy as np
from PySide6.QtCore import QBuffer, QByteArray, QIODevice, QObject, Signal, Slot
from PySide6.QtGui import QImage

import cloud_image
import effects as fx
import stories
from share import Share, qr_image
from state import HUB, S, SHOTS, toast, trim
from vision import Cutout, Faces, Gestures, pin

WORKS = Path.home() / "Desktop/agent/works"
KEEP_MINUTES = 30  # 摊位模式下，作品墙上的照片多久后自动删除
LIVE = ("mirror", "studio", "faces", "comic", "doodle")
FPS = 25
GUIDE = (460, 170, 1000, 730)  # 涂鸦取景框（1920x1080 坐标）

THEMES = [("ship", "太空船", "两个人一起坐在明亮的太空船驾驶舱里，大窗外是星球和闪亮的星星"),
          ("dino", "恐龙乐园", "两个人一起骑在一只友善的绿色大恐龙背上，周围是阳光明媚的热带丛林"),
          ("sea", "海底世界", "两个人各自待在一个透明的大气泡里漂在海底，身边是彩色珊瑚、小鱼和一只大海龟"),
          ("cloud", "云朵城堡", "两个人一起坐在软绵绵的云朵上，身后是彩虹和云朵做成的城堡"),
          ("robot", "机器人工坊", "两个人在温馨的机器人工坊里，一起组装一个圆滚滚的可爱小机器人，桌上有齿轮和零件"),
          ("xmas", "圣诞小镇", "两个人在飘着雪花的圣诞小镇里一起堆雪人，旁边是挂满彩灯的圣诞树和小木屋")]
PERSON = ("图1是{who}，图2是卡通角色「种子菌」。画一张皮克斯风格的 3D 动画电影画面：把{them}变成 3D 卡通人物，保留发型、脸型、五官特点、年龄感和笑容，"
          "衣服款式和颜色跟图1一样；种子菌保持图2的造型：高高的蓝色蘑菇帽上有白色的齿轮、加号、减号和白色弧线，米白色的身体，小小的黑眼睛，围着橙色围巾，头顶没有叶子。{scene}。两个人都开心地看着镜头，构图明亮温暖，适合儿童。画面里没有任何文字。")
LOOK = ("同学把这张图举到镜头前面，接下来要照着它画一张插画。请如实说出图里有什么，看不清的不写，不要猜，不要编。只输出 JSON，不要别的字：\n"
        '{"kind": "drawing 或 photo", "people": 0, "things": "", "short": ""}\n'
        "kind：主要内容是画在纸上或板子上的画，填 drawing；拍的是人、玩具、实物、印刷的图片或屏幕，填 photo。\n"
        "people：图里有几个真人。露出脸才算，只露出手不算，画在纸上的人也不算。\n"
        "things：逐个写出每样东西是什么、有几个、在画面的哪个位置、朝哪边、什么颜色、在做什么；写着字就把字抄下来。画在纸上的东西，如果只有黑色、灰色的线，那是没涂色的轮廓，不要写黑色或灰色；用彩色画的才写颜色。纸、桌子和拿纸的手不用写。边上只露出一小块、看不出是什么的也不用写，不要当成数字或文字。150 字以内。\n"
        "short：主要是什么，10 个字以内。")
SAME = "图1里的每一样东西都要画出来，种类、数量、形状、位置、大小、朝向、表情和动作都跟图1一样，不能漏掉，也不添加图1里没有的人物、动物和物品。"
DRAWING = ("图1是同学画在纸上的一幅画{things}。照着图1画一张皮克斯风格的3D动画电影画面，圆润立体，光影柔和，构图跟图1一样。" + SAME +
           "保留歪歪扭扭的可爱特点。只用黑线画的东西是还没涂色，请配上明亮鲜艳的颜色，不要画成黑色或灰色；用彩色笔画的，颜色不变。背景是跟内容相配的简单场景，铺满整个画面，"
           "不要出现纸张、桌面和拿纸的手。图1里写着字就照原样写，没有字就不要加字。适合儿童。")
PHOTO = ("图1是现场拍的一张照片{things}。把图1整张重新画成一张皮克斯风格的3D动画电影画面，圆润立体，光影柔和，构图跟图1一样。" + SAME +
         "真人变成3D卡通人物，保留发型、脸型、年龄感、表情和姿势，衣服的款式和颜色跟图1一样；手里举着画的话，画上的内容也照原样画出来，涂上鲜艳的颜色。"
         "背景照着图1画，可以更干净、更明亮。图1里写着字就照原样写，没有字就不要加字。适合儿童。")
REWRITE = ("同学想让 AI 把自己和好朋友「种子菌」画进一个场景，他说：「{want}」。请改写成一句 60 字以内的画面描述，以「两个人」开头，积极、安全、适合小学生的卡通幻想场景，"
           "不改变他们的衣服，不出现真实存在的人物、品牌、真实地点、武器、暴力、恐怖或任何不适合儿童的内容。如果想法本身不合适，只回答「换一个」。只输出这一句话。")

EXPR = [("laugh", "哈哈大笑"), ("surprised", "大吃一惊"), ("pout", "嘟嘟嘴"), ("wink", "眨一只眼"), ("tilt", "歪头杀"),
        ("sleepy", "闭眼睡觉"), ("angry", "皱眉生气"), ("sad", "委屈巴巴")]
INTRO = {"mirror": "欢迎来到变身魔镜！张开嘴巴，看看会喷出什么？", "studio": "选一个场景，把你的脸变进去吧！",
         "faces": "我做什么表情，你就学什么表情，看你能拿几颗星！", "comic": "挑一个故事，你来当主角！",
         "doodle": "把你的画举到镜头前面，我能让它活过来！", "wall": "这里都是大家的作品。"}
PK = ["蓝队赢啦！", "橙队赢啦！", "打成平手，太有默契啦！"]
CLOSER = "再靠近一点更清楚"  # 脸太小，放大以后会糊
SCAN = ["用手机相机扫一扫，先连上我的 WiFi。", "连上啦！再扫一次，照片就到手机里了。"]
SNAPPED = ["咔嚓！这张太好玩了！", "拍好啦，你看看！", "哈哈，好可爱！", "这张我喜欢！"]


def expression(name, f, calm=0.0):
    """这张脸做得像不像？0～1。calm：这个人平时的眉毛分数，先减掉，免得不做表情也得分"""
    up = lambda v, lo, hi: max(0.0, min(1.0, (v - lo) / (hi - lo)))  # noqa: E731
    g = lambda n: f.bs.get(n, 0.0)  # noqa: E731
    smile, bl, br = f.s("mouthSmileLeft", "mouthSmileRight"), g("eyeBlinkLeft"), g("eyeBlinkRight")
    brow = max(0.0, g("browInnerUp") - calm) / max(0.25, 1 - calm)
    if name == "laugh":
        return 0.55 * up(smile, 0.25, 0.8) + 0.45 * up(f.jaw, 0.08, 0.35)
    if name == "surprised":
        return (0.6 * up(f.jaw, 0.15, 0.5) + 0.4 * max(up(brow, 0.1, 0.45), up(f.s("eyeWideLeft", "eyeWideRight"), 0.05, 0.25))) * (1 - 0.6 * up(smile, 0.4, 0.8))
    if name == "pout":
        return up(g("mouthPucker"), 0.35, 0.9)
    if name == "wink":
        return up(abs(bl - br), 0.12, 0.40)
    if name == "tilt":
        return up(abs(f.roll), 5, 19)
    if name == "sleepy":
        return up(min(bl, br), 0.30, 0.60)
    if name == "angry":
        return up(f.s("browDownLeft", "browDownRight"), 0.15, 0.50)
    if name == "sad":
        return 0.6 * up(f.s("mouthFrownLeft", "mouthFrownRight"), 0.03, 0.28) + 0.4 * up(brow + 0.6 * g("mouthShrugLower"), 0.1, 0.5)
    return 0.0


def jpeg(q, quality=92):
    b = QByteArray()
    buf = QBuffer(b)
    buf.open(QIODevice.WriteOnly)
    q.convertToFormat(QImage.Format_RGB32).save(buf, "JPG", quality)
    return bytes(b)


class Booth(QObject):
    _shared = Signal(object)  # 后台线程 → 界面线程：扫码的消息

    def __init__(self, camera, core):
        super().__init__()
        self.cam, self.core = camera, core
        core.booth = self
        core.open_app.connect(self.open)
        self._shared.connect(self._on_share)
        self.turn, self.running = 0, True
        self.req, self.got = False, threading.Event()
        self.raw = self.face = self.result = None
        self.people = []       # AI 画：照片里要画进去的人（大人和孩子可以一起拍）
        self.mirror, self.scenes, self.cutout, self.light = fx.Mirror(), {}, None, fx.Light()
        self.game = None       # 表情模仿秀正在考的表情
        self.calm = [0.0, 0.0]  # 玩家平时的眉毛分数（两人 PK 时左、右各一个）
        self.panels = []       # 漫画已经画好的格子
        self.before = None     # 涂鸦原图 / AI 画用的照片
        self.sticker = None
        self.share = Share()
        self.sfx = None
        S.put(stickers=[{"id": n, "name": t} for n, t, _ in fx.STICKERS], scenes=[{"id": s[0], "name": s[1]} for s in fx.SCENES],
              themes=[{"id": t[0], "name": t[1]} for t in THEMES], stories=[s["title"] for s in stories.STORIES])
        self._ai_left()        # 设置页要显示今天还能画几张
        threading.Thread(target=self._loop, daemon=True).start()
        self.gest = Gestures(camera, self._gesture)
        self.gest.start()

    def lines(self):
        """所有固定台词，开机后先合成好"""
        out = list(INTRO.values()) + SNAPPED + ["我在！", "要不要把这张照片发给云端的画家？", "好嘞，我去找云端的画家，大概要十几秒哦。", "画好啦！快看看我们俩！",
                                               "选一个你想去的地方，拍张照，我把我们俩画进去！", "漫画完成啦！你就是大明星！", "画得真棒！想让它动起来，还是变成插画？",
                                               "哇，它活过来啦！跟着它一起跳吧！", "我去请云端的画家帮忙，大概要十秒哦。", "看，你的画变成插画啦！", "好主意！拍张照，我们就出发！"]
        out += SCAN + PK + ["两个人一左一右站好，准备开始！", "画好啦！快看看我们几个！"] + [n + "！" for _, n in EXPR] + [self._praise(n) for n in range(16)]
        for s in stories.STORIES:
            out += [f"第{'一二三四'[i]}格，{p['pose']}。" for i, p in enumerate(s["panels"])]
        return out

    @staticmethod
    def _praise(total):
        return f"你拿到了{total}颗星，" + ("表情大师！" if total >= 13 else "表情高手！" if total >= 9 else "潜力新星！")

    # ---------------------------------------------------------------- 小工具
    def _sound(self, name):
        if self.sfx is None:
            from voice import Sfx
            self.sfx = Sfx()
        try:
            self.sfx.play(name)
        except OSError as e:
            print("sfx", e, flush=True)

    def _go(self, fn, *a):
        threading.Thread(target=self._guard, args=(fn, self.turn, *a), daemon=True).start()

    def _guard(self, fn, turn, *a):
        try:
            fn(turn, *a)
        except Exception as ex:
            traceback.print_exc()
            if turn == self.turn:
                S.put(busy="", count=0, error="出了点小问题，再试一次吧")
                print(f"[booth-error] {ex!r}", flush=True)

    # ---------------------------------------------------------------- 进出页面
    @Slot(str)
    def open(self, page, quiet=False):
        self.turn += 1
        self.share.stop()
        self.game, self.panels, self.before, self.sticker, self.req, self.people = None, [], None, None, False, []
        if not quiet:
            self.core.interrupt()
        if page == "home":
            SHOTS.clear()  # 离开互动页面，没保存的照片就从内存里清掉
            self.raw = self.face = self.result = None
            self._expire()
            threading.Thread(target=trim, daemon=True).start()
        self._ai_left()
        HUB.frame = None
        self.cam.fps = FPS if page in LIVE else 6
        self.gest.active = page in ("mirror", "studio")
        S.put(page=page, tab="live", pick=0, count=0, shot="", shotTitle="", saved=False, busy="", error="", ask="", tip="", stage="",
              target="", targetName="", score=0.0, left=1.0, round=0, stars=[], pair=False, score2=0.0, stars2=[], story={}, panels=[], sticker="", share="", qr="", qrText="", custom="",
              attract=0, gate="", zoom="", logOpen=False)
        if page == "comic":
            S.put(stage="pick")
        elif page == "faces":
            S.put(stage="ready", target="laugh")
        elif page == "doodle":
            S.put(stage="aim")
        elif page == "wall":
            self._load_works()
        elif page == "settings":
            self.core.refreshInfo()
        if page == "home":
            self.core.feel("happy", 3)
        elif page in INTRO and not quiet:
            self.core.say(INTRO[page], keep=True)

    @Slot()
    def home(self):
        self.open("home")

    @Slot(int)
    def pick(self, i):
        S.put(pick=i, error="")
        self._sound("pop")
        if S.get("page") == "studio" and S.get("tab") == "ai" and i < len(THEMES):
            S.put(custom="")

    @Slot(str)
    def setTab(self, tab):
        S.put(tab=tab, pick=0, error="", custom="")
        self._sound("pop")
        if tab == "ai" and S.get("aiPhotos"):
            self.core.say("选一个你想去的地方，拍张照，我把我们俩画进去！", keep=True)

    @Slot()
    def again(self):
        """再来一次"""
        self.turn += 1
        self.share.stop()
        page = S.get("page")
        self.before, self.sticker, self.panels, self.game = None, None, [], None
        S.put(shot="", saved=False, busy="", error="", ask="", count=0, share="", qr="", qrText="", sticker="", panels=[], round=0, stars=[], score=0.0, left=1.0,
              stage={"comic": "pick", "faces": "ready", "doodle": "aim"}.get(page, ""))

    # ---------------------------------------------------------------- 画面线程
    def _loop(self):
        pin({7})  # 最快的那颗核
        one = many = None
        last, t_seen = 0, 0.0
        while self.running:
            seq, f = self.cam.wait(last)
            if seq == last or f is None:
                time.sleep(0.01)
                continue
            last = seq
            page = S.get("page")
            try:
                if one is None:
                    one = Faces(1)
                m = cv2.flip(f, 1)
                if page == "home":
                    fs = one(m)
                    if fs:
                        t_seen = time.monotonic()
                        self.core.seen((float(fs[0].center[0]) / m.shape[1] - 0.5) * 2, (float(fs[0].center[1]) / m.shape[0] - 0.5) * 2)
                    elif time.monotonic() - t_seen > 2:
                        S.put(gazeX=0.0, gazeY=0.0)
                    continue
                if page not in LIVE or S.get("shot") or S.get("stage") in ("alive", "choose"):
                    continue  # 正在看照片，不用算
                group = page == "mirror" or page == "faces" and S.get("pair") or page == "studio" and S.get("tab") == "ai"
                if group and many is None:
                    many = Faces(4)
                find = many if group else one
                if page == "mirror":
                    fs = find(m)
                    self._mirror(self.light(m, fs), fs)
                elif page == "studio":
                    fs = find(m)
                    self._studio(self.light(m, fs), fs)
                elif page == "faces":
                    fs = find(m)
                    self._faces(self.light(m, fs), fs)
                elif page == "comic":
                    fs = one(m)
                    self._plain(self.light(m, fs), fs)
                else:
                    fs = [None]  # 涂鸦页对着的是纸，不找脸
                    self._plain(m, [])
                if fs:
                    self.core.last_person = time.monotonic()
            except Exception:
                traceback.print_exc()
                time.sleep(0.5)

    def _done(self, raw, face, result=None, people=()):
        self.raw, self.face, self.result = raw, face, result
        self.people = [f for f in people if f.area > 0.3 * people[0].area][:3]  # 后面路过的人脸小，不算
        self.req = False
        self.got.set()

    def _mirror(self, m, fs):
        i = S.get("pick") % len(fx.STICKERS)
        if self.req:
            q = self.mirror.render(m, fs, i, 1.5, step=False)
            HUB.push(q.scaledToWidth(1280))
            self._done(m, fs[0] if fs else None, q)
            return
        HUB.push(self.mirror.render(m, fs, i))
        S.put(faces=len(fs), tip="" if fs else "把脸放到镜头前面")

    def _scene(self, i):
        s = fx.SCENES[i % len(fx.SCENES)]
        if s[0] not in self.scenes:
            self.scenes[s[0]] = fx.Scene(*s)
        return self.scenes[s[0]]

    def _studio(self, m, fs):
        face = fs[0] if fs else None
        if S.get("tab") == "ai":
            self._plain(m, fs)
            return
        sc = self._scene(S.get("pick"))
        if self.req:
            person = None
            if sc.mode in ("window", "crack") and face is not None:
                self.cutout = self.cutout or Cutout()
                person = self.cutout(m)
            q = fx.to_qimage(fx.put_face(m, face, sc, True, person))
            self._done(m, face, q)
            return
        HUB.push(fx.to_qimage(fx.put_face(m, face, sc)))
        near = 200 if S.get("tip") == CLOSER else 175  # 提示出现以后，要再靠近一些才消失，不会一闪一闪
        S.put(faces=len(fs), tip="把脸放到镜头前面" if face is None else CLOSER if face.height < near else "")

    def _plain(self, m, fs):
        HUB.push(fx.to_qimage(m))
        if self.req:
            self._done(m.copy(), fs[0] if fs else None, people=fs)
        S.put(faces=len(fs), tip="" if fs or S.get("page") == "doodle" else "把脸放到镜头前面")

    def _faces(self, m, fs):
        HUB.push(fx.to_qimage(m))
        pair, g = S.get("pair"), self.game
        two = self._sides(m, fs) if pair else fs[:1] or [None]
        S.put(faces=len(fs), tip="" if None not in two else "两个人一左一右站到镜头前面" if pair else "把脸放到镜头前面")
        for i, f in enumerate(two):
            if f is None:
                continue
            if not g:  # 没在考表情的时候，记住这张脸平时的样子
                b = min(0.8, f.bs.get("browInnerUp", 0.0))
                self.calm[i] += (b - self.calm[i]) * (0.08 if self.calm[i] else 1)
                continue
            g["score"][i] += (expression(g["name"], f, self.calm[i]) - g["score"][i]) * 0.5  # 平滑一下，分数条不会乱跳
            if g["on"] and g["score"][i] > g["best"][i]:
                g["best"][i], g["shot"][i] = g["score"][i], (m.copy(), f)
        if g:
            S.put(score=round(g["score"][0], 2), score2=round(g["score"][1], 2))
            if g["on"]:
                g["both"] = max(g["both"], min(1.0, min(g["score"]) / 0.95))  # 默契：两个人同时做到的程度

    @staticmethod
    def _sides(m, fs):
        """最大的两张脸 → [左边的人, 右边的人]"""
        fs = sorted(fs[:2], key=lambda f: f.center[0])
        if len(fs) == 1:
            return [fs[0], None] if fs[0].center[0] < m.shape[1] / 2 else [None, fs[0]]
        return fs or [None, None]

    # ---------------------------------------------------------------- 拍照
    def _gesture(self):
        """比 V 或竖大拇指"""
        if S.get("page") in ("mirror", "studio") and not S.get("shot") and not S.get("count") and not S.get("busy") and not S.get("ask"):
            if S.get("tab") == "ai" and not self._ai_ready():
                return
            self.shoot()

    def _count(self, turn, n=3):
        for i in range(n, 0, -1):
            if turn != self.turn:
                return False
            S.put(count=i)
            self._sound("tick")
            time.sleep(0.8)
        S.put(count=0)
        return turn == self.turn

    def _snap(self):
        self.got.clear()
        self.req = True
        ok = self.got.wait(4)
        self.req = False
        S.bump("flash")
        self._sound("shutter")
        if not ok:
            raise TimeoutError("摄像头没有画面")

    @Slot()
    def shoot(self):
        if S.get("count") or S.get("shot") or S.get("busy") or S.get("ask"):
            return
        page = S.get("page")
        if page == "studio" and S.get("tab") == "ai" and not self._ai_ready():
            return
        act = {"mirror": self._shoot_look, "studio": self._shoot_look, "comic": self._shoot_comic, "doodle": self._shoot_doodle}.get(page)
        if act:  # 按快门的瞬间可能刚好自动回了主页
            S.put(error="")
            self._go(act)

    def _shoot_look(self, turn):
        if not self._count(turn):
            return
        self._snap()
        if turn != self.turn:
            return
        if S.get("page") == "studio" and S.get("tab") == "ai":
            if self.face is None:
                S.put(error="没看到脸，对着镜头再拍一次吧")
                return
            self.before = cv2.flip(self.raw, 1)  # 翻回正常方向再给 AI 看
            S.put(ask="photo")
            self.core.say("要不要把这张照片发给云端的画家？", keep=True)
            return
        if S.get("page") == "mirror":
            title = f"变身魔镜 · {fx.STICKERS[S.get('pick')][1]}"
        else:
            title = f"魔法照相馆 · {fx.SCENES[S.get('pick')][1]}"
        self._show(self.result, title)
        self.core.say(random.choice(SNAPPED), keep=True)

    def _show(self, q, title):
        S.put(shot=SHOTS.add(fx.framed(q, title)), shotTitle=title, saved=False, busy="", stage="done")

    # ---------------------------------------------------------------- AI 画（照片会上传，所以要先过两关）
    def _ai_ready(self):
        if not S.get("aiPhotos"):
            S.put(error="locked")
        elif not S.get("hasKey"):
            S.put(error="AI 画需要通义千问的密钥，请老师先设置好")
        elif not S.get("online"):
            S.put(error="现在没有网络，先玩玩「现场变」吧")
        elif self._ai_left() <= 0:
            S.put(error="今天的画纸用完啦，明天再来吧")
        else:
            return True
        return False

    def _ai_left(self, used=0):
        """今天还能画几张（费用上限）。used=1 表示刚用掉一张"""
        if used:
            cloud_image.used_today(used)
        left = cloud_image.left_today(self.core.cfg)
        S.put(aiLeft=left, aiLimit=int(self.core.cfg.get("ai_daily_limit", 300)))
        return left

    def _image(self, prompt, images, size="1280*720"):
        c = self.core.cfg["cloud"]
        img, secs = cloud_image.generate(c["api_key"], c.get("image_model") or "wan2.7-image", prompt, images, size, timeout=60)
        print(f"[ai-image] {secs:.1f}s，今天还剩 {self._ai_left(1)} 张", flush=True)
        return img

    @Slot()
    def agree(self):
        """同学点了「同意，开始画」"""
        what = S.get("ask")
        S.put(ask="")
        if what == "photo":
            self._go(self._draw_photo)
        elif what == "doodle":
            self._go(self._draw_doodle)
        elif what == "delete":
            self._delete()
        elif what == "clear":
            n = 0
            for f in WORKS.glob("*.jpg") if WORKS.exists() else []:
                f.unlink(missing_ok=True)
                n += 1
            toast(f"清空了 {n} 件作品")
            self._load_works()

    @Slot()
    def refuse(self):
        what = S.get("ask")
        S.put(ask="")
        if what == "photo":
            self.before = None
            toast("好的，照片没有发出去，已经删掉了")

    def _draw_photo(self, turn):
        i, custom = S.get("pick"), S.get("custom")
        name, scene = ("我的点子", custom) if custom else THEMES[i % len(THEMES)][1:]
        n = max(1, len(self.people))
        S.put(busy="正在画我们俩…" if n == 1 else "正在画我们几个…", error="")
        self.core.say("好嘞，我去找云端的画家，大概要十几秒哦。", keep=True)
        h, w = self.before.shape[:2]
        xs = [w - f.center[0] for f in self.people] or [w / 2]
        x0 = int(np.clip(min(xs) - h * 0.6, 0, w - h * 1.2))
        x1 = int(np.clip(max(xs) + h * 0.6, x0 + h * 1.2, w))
        person = self.before[:, x0:x1]  # 只发人附近的一块，少拍进旁边的人
        self.before, self.people = None, []
        prompt = PERSON.format(scene=scene, who="一位真人的照片" if n == 1 else f"{'零一两三'[n]}位真人的合照", them="图1的人" if n == 1 else f"图1前面的{'零一两三'[n]}个人都")
        if n > 1:
            prompt = prompt.replace("两个人", f"{'一二三四'[n]}个人") + f"图1里的{'零一两三'[n]}个人一个都不能少，左右顺序和大人、孩子的样子不变。"
        try:
            img = self._image(prompt, [person, cv2.imread(str(fx.ASSETS / "mascot/ref.jpg"))])
        except cloud_image.Blocked:
            S.put(busy="", error="这个画面画不了，换一个好玩的吧")
            return
        except Exception as e:
            print(f"[ai-image-error] {e!r}", flush=True)
            if turn == self.turn:
                S.put(busy="", error="云端画家没有回应，等一下再试试")
            return
        if turn != self.turn:
            return
        self._sound("magic")
        self._show(fx.to_qimage(img), f"魔法照相馆 · {name}")
        self.core.say("画好啦！快看看我们俩！" if n == 1 else "画好啦！快看看我们几个！", keep=True)

    # ---------------------------------------------------------------- 表情模仿秀
    @Slot()
    def startFaces(self):
        self._go(self._play_faces, False)

    @Slot()
    def startPair(self):
        self._go(self._play_faces, True)

    def _play_faces(self, turn, pair):
        S.put(stage="play", pair=pair, stars=[], stars2=[], round=0, score=0.0, score2=0.0)
        self.calm = [0.0, 0.0]
        got, got2, both, items = [], [], [], []
        if pair:
            self.core.say("两个人一左一右站好，准备开始！", keep=True)
            t0 = time.monotonic()
            while turn == self.turn and time.monotonic() - t0 < 12 and (S.get("tip") or time.monotonic() - t0 < 2.5):
                time.sleep(0.1)
        first = ["laugh", "surprised", "pout"]  # 先来简单的
        rest = [n for n, _ in EXPR if n not in first]
        order = random.sample(first, 2) + random.sample(rest + [n for n in first][:1], 3)
        order = list(dict.fromkeys(order))
        order += [n for n in rest if n not in order][:5 - len(order)]
        names = dict(EXPR)
        for i, n in enumerate(order[:3 if pair else 5]):
            if turn != self.turn:
                return
            self.game = g = {"name": n, "score": [0.0, 0.0], "best": [-1.0, -1.0], "shot": [None, None], "both": 0.0, "on": False}
            S.put(round=i + 1, target=n, targetName=names[n], left=1.0, score=0.0, score2=0.0)
            self.core.say(names[n] + "！", keep=True)
            time.sleep(1.1)
            g["on"], t0, hold, LIMIT = True, time.monotonic(), 0, 6.5
            while turn == self.turn and time.monotonic() - t0 < LIMIT:
                time.sleep(0.05)
                S.put(left=round(1 - (time.monotonic() - t0) / LIMIT, 2))
                hold = hold + 1 if min(g["score"][:1 + pair]) > 0.86 else 0
                if hold >= 5:
                    break
            if turn != self.turn:
                return
            self.game = None
            stars = [3 if b > 0.86 else 2 if b > 0.6 else 1 if b > 0.3 else 0 for b in g["best"]]
            got.append(stars[0])
            got2.append(stars[1])
            both.append(g["both"])
            S.put(stars=list(got), stars2=list(got2))
            for j in range(1 + pair):
                if g["shot"][j] is None:  # 没人在镜头前
                    f = self.cam.latest()
                    g["shot"][j] = (cv2.flip(f, 1) if f is not None else np.full((720, 1280, 3), 200, np.uint8), None)
                items.append((*g["shot"][j], names[n], n, stars[j]))
            S.bump("flash")
            self._sound("good" if max(stars) >= 2 else "miss")
            time.sleep(1.2)
        if pair:
            a, b, match = sum(got), sum(got2), round(100 * sum(both) / len(both))
            title = PK[0] if a > b else PK[1] if b > a else PK[2]
            q = fx.pair_report(items, (a, b), match, title)
            if turn == self.turn:
                self._sound("win")
                self._show(q, f"表情模仿秀 · 默契度 {match}%")
                self.core.say(title, keep=True)
            return
        total = sum(got)
        title = self._praise(total).split("，")[1]
        q = fx.report(items, title)
        if turn != self.turn:
            return
        self._sound("win")
        self._show(q, f"表情模仿秀 · {total} 颗星")
        self.core.say(self._praise(total), keep=True)

    # ---------------------------------------------------------------- 四格漫画
    @Slot(int)
    def startComic(self, i):
        if i >= 0:
            self._begin_comic(stories.STORIES[i])
        else:
            self._go(self._write_comic)

    def _write_comic(self, turn, topic=""):
        S.put(busy="正在编一个新故事…")
        story = None
        if S.get("online") and hasattr(self.core.brain, "once"):
            try:
                story = stories.make(self.core.brain.once, topic)
            except Exception as e:
                print(f"[comic-story] {e!r}", flush=True)
        if turn != self.turn:
            return
        S.put(busy="")
        if story is None:
            toast("没连上云端，先演一个我记得的故事")
            story = random.choice(stories.STORIES)
        self._begin_comic(story)

    def _begin_comic(self, story):
        self.panels = []
        S.put(story=story, round=1, panels=[], error="", busy="", stage="shoot")
        self.core.say(f"第一格，{story['panels'][0]['pose']}。", keep=True)

    def _shoot_comic(self, turn):
        story, i = S.get("story"), S.get("round") - 1
        if not self._count(turn):
            return
        self._snap()
        S.put(busy="正在画成漫画…")
        q = fx.comic_panel(self.raw, self.face, story["panels"][i], i)
        if turn != self.turn:
            return
        self.panels = self.panels[:i] + [q]
        S.put(panels=[SHOTS.add(p) for p in self.panels], busy="")
        if i < 3:
            S.put(round=i + 2)
            self.core.say(f"第{'一二三四'[i + 1]}格，{story['panels'][i + 1]['pose']}。", keep=True)
            return
        self._sound("win")
        self._show(fx.comic_page(self.panels), f"四格漫画 · {story['title']}")
        self.core.say("漫画完成啦！你就是大明星！", keep=True)

    @Slot()
    def undoComic(self):
        """重拍上一格"""
        i = S.get("round")
        if S.get("busy") or S.get("count") or i < 2:
            return
        self.panels = self.panels[:i - 2]
        S.put(round=i - 1, panels=S.get("panels")[:i - 2])

    # ---------------------------------------------------------------- 涂鸦变变变
    def _sharpest(self, n=8):
        """连着看几帧，挑最清楚的一张（举着纸的手会抖，只拍一张常常是糊的）→ 虚线框里的画面，字是正的"""
        best, last = None, 0
        for _ in range(n):
            last, f = self.cam.wait(last)
            if f is None:
                continue
            x, y, w, h = (int(v * f.shape[1] / 1920) for v in GUIDE)  # 框在正中间，左右翻不翻转都是同一块
            g = f[y:y + h, x:x + w]
            s = cv2.Laplacian(cv2.cvtColor(g, cv2.COLOR_BGR2GRAY), cv2.CV_32F).var()
            if best is None or s > best[0]:
                best = s, g.copy()
        if best is None:
            raise TimeoutError("摄像头没有画面")
        return best[1]

    def _shoot_doodle(self, turn):
        if not self._count(turn):
            return
        pic = self._sharpest()
        S.bump("flash")
        self._sound("shutter")
        if turn != self.turn:
            return
        self.before = pic
        S.put(shot="", sticker=SHOTS.add(fx.to_qimage(pic)), stage="choose")
        self.core.say("画得真棒！想让它动起来，还是变成插画？", keep=True)

    @Slot()
    def alive(self):
        self._go(self._alive)

    def _alive(self, turn):
        S.put(busy="正在把画剪下来…")
        self.sticker = fx.cut_doodle(self.before)
        if turn != self.turn:
            return
        if self.sticker is None:
            S.put(busy="", stage="aim", error="没有找到画，用深一点的笔，再靠近一点试试")
            return
        S.put(busy="", sticker=SHOTS.add(self.sticker), stage="alive")
        self._sound("magic")
        self.core.say("哇，它活过来啦！跟着它一起跳吧！", keep=True)

    @Slot()
    def snapAlive(self):
        if self.sticker is not None:
            S.bump("flash")
            self._sound("shutter")
            self._show(fx.on_meadow(self.sticker), "涂鸦变变变 · 活过来啦")

    @Slot()
    def askDoodle(self):
        if self._ai_ready():
            S.put(ask="doodle")

    def _see(self, img):
        """先请视觉模型看清楚图里有什么，再写画图的要求：照着拍到的画，不让它自己编。→ (要求, 屏幕上的话)"""
        d = {}
        try:
            t = cloud_image.look(self.core.cfg["cloud"], img, LOOK)
            d = json.loads(t[t.index("{"):t.rindex("}") + 1])
        except Exception as e:  # 没看成也能画，只是少了一句说明
            print(f"[doodle-look] {e!r}", flush=True)
        things, short = (str(d.get(k) or "").strip(" 。\n") for k in ("things", "short"))
        people = int(d["people"]) if str(d.get("people", "")).isdigit() else 0
        paper = d["kind"] == "drawing" if d.get("kind") in ("drawing", "photo") else fx.cut_doodle(img) is not None
        print(f"[doodle] {'画' if paper else '照片'}，真人 {people} 个，说明 {len(things)} 字", flush=True)
        if paper and not people:
            return DRAWING.format(things=f"，画的是：{things[:300]}" if things else ""), f"我看到了{short}，正在上色…" if 0 < len(short) <= 12 else "正在给你的画上色…"
        return PHOTO.format(things=f"，拍到的是：{things[:300]}" if things else ""), "正在照着画…"

    def _draw_doodle(self, turn):
        S.put(busy="正在仔细看…", error="")
        self.core.say("我去请云端的画家帮忙，大概要十秒哦。", keep=True)
        src = self.before
        try:
            k = 1280 / src.shape[1]
            big = cv2.resize(src, None, fx=k, fy=k, interpolation=cv2.INTER_CUBIC) if k > 1 else src  # 框里只有 667x487，放大以后 AI 看得更清楚
            prompt, busy = self._see(big)
            if turn != self.turn:
                return
            S.put(busy=busy)
            img = self._image(prompt, [big], cloud_image.size_like(src))
        except cloud_image.Blocked:
            if turn == self.turn:
                S.put(busy="", error="这个画面画不了，换一个好玩的吧")
            return
        except Exception as e:
            print(f"[ai-image-error] {e!r}", flush=True)
            if turn == self.turn:
                S.put(busy="", error="这次没画出来，等一下再试试")
            return
        if turn != self.turn:
            return
        self._sound("magic")
        self._show(fx.before_after(src, img), "涂鸦变变变")
        self.core.say("看，你的画变成插画啦！", keep=True)

    # ---------------------------------------------------------------- 保存、作品墙、扫码带走
    @Slot()
    def save(self):
        q = SHOTS.of(S.get("shot"))
        if q is None or S.get("saved"):
            return
        WORKS.mkdir(parents=True, exist_ok=True)
        name = re.sub(r"[\\/:*?\"<>|\s]+", "", S.get("shotTitle").replace(" · ", "-"))
        ok = q.convertToFormat(QImage.Format_RGB32).save(str(WORKS / f"{time.strftime('%Y%m%d_%H%M%S')}_{name}.jpg"), "JPG", 92)
        S.put(saved=ok)
        self._sound("good" if ok else "miss")
        toast("已经放进作品墙" if ok else "保存失败，硬盘可能满了")

    @Slot()
    def savePicture(self):
        """保存种子菌在主页画的画"""
        q = SHOTS.of(S.get("picture"))
        if q is not None:
            S.put(shot=SHOTS.add(fx.framed(q, "种子菌画的")), shotTitle="种子菌画的", saved=False)
            self.save()
            S.put(shot="")

    def _expire(self):
        """摊位模式：别让陌生孩子的照片一直挂在墙上"""
        if not S.get("booth") or not WORKS.exists():
            return
        for f in WORKS.glob("*.jpg"):
            if time.time() - f.stat().st_mtime > KEEP_MINUTES * 60 and "种子菌画的" not in f.name:
                f.unlink(missing_ok=True)

    @Slot()
    def clearWorks(self):
        S.put(ask="clear")

    def _load_works(self):
        self._expire()
        fs = sorted(WORKS.glob("*.jpg"), reverse=True)[:120] if WORKS.exists() else []
        S.put(works=[{"url": f.as_uri(), "name": f.stem.split("_", 2)[-1].replace("-", " · "), "day": f"{int(f.name[4:6])}月{int(f.name[6:8])}日"} for f in fs if f.name[:8].isdigit()])

    @Slot(int)
    def openWork(self, i):
        w = S.get("works")[i]
        S.put(pick=i, shot=w["url"], shotTitle=w["name"], saved=True, stage="view", share="", qr="", qrText="")

    @Slot()
    def askDelete(self):
        S.put(ask="delete")

    def _delete(self):
        i = S.get("pick")
        f = self._work_path(i)
        if f:
            f.unlink(missing_ok=True)
            toast("删掉了")
        S.put(shot="", stage="")
        self._load_works()

    def _work_path(self, i):
        ws = S.get("works")
        if not 0 <= i < len(ws):
            return None
        from urllib.parse import unquote, urlparse
        f = Path(unquote(urlparse(ws[i]["url"]).path))
        return f if f.parent == WORKS else None

    @Slot()
    def shareShot(self):
        url = S.get("shot")
        if url.startswith("file:"):
            data = self._work_path(S.get("pick")).read_bytes()
        else:
            data = jpeg(SHOTS.of(url))
        no = self.share.begin()
        S.put(share="opening", qr="", qrText="", qrWifi="", wifiName="", wifiPass="", phones=0)
        threading.Thread(target=self._open_share, args=(no, data), daemon=True).start()

    def _open_share(self, no, data):
        try:
            m = self.share.start(no, data, self._shared.emit)
        except Exception as ex:  # noqa: BLE001  不管出什么错，窗口都不能一直转圈
            print(f"[share-error] {ex!r}", flush=True)
            m = {"no": no, "bad": "没有打开，再点一次扫码吧"}
        self._shared.emit(m)

    @Slot(object)
    def _on_share(self, m):
        """热点和照片网页的消息。share 的几种样子：opening 正在打开 → join 等手机连 WiFi → scan 连上了，等它打开照片 → done 照片打开了；
        lan 没有热点，手机要和板子连同一个 WiFi"""
        if m is None or m["no"] != self.share.no:
            return  # 窗口已经关掉了
        if "link" in m:
            S.put(qr=SHOTS.add(qr_image(m["link"], edge=2)), qrText=m["link"], wifiName=m.get("ssid") or m["wifi"])
            if "ssid" in m:
                p = m["password"]
                S.put(qrWifi=SHOTS.add(qr_image(f"WIFI:T:WPA;S:{m['ssid']};P:{p};;", edge=2)), wifiPass=f"{p[:4]} {p[4:]}", share="join")
                self.core.say(SCAN[0], keep=True)
            else:
                S.put(share="lan")
        elif "phones" in m:
            S.put(phones=m["phones"])
            if m["phones"] and S.get("share") == "join":
                S.put(share="scan")
                self.core.say(SCAN[1], keep=True)
        elif "got" in m:
            if S.get("share") != "done":
                S.put(share="done")
                self.core.touch()  # 从现在起再等一分钟，没人了就回主页
        elif "gone" in m:
            self.closeShare()
            toast("照片 WiFi 断开了，再点一次扫码吧")
        else:
            S.put(share="")
            toast(m.get("bad") or "没有连上网络，不能扫码")

    @Slot()
    def closeShare(self):
        self.share.stop()
        S.put(share="", qr="", qrText="", qrWifi="")

    # ---------------------------------------------------------------- 语音口令
    def voice(self, text):
        """互动页面里说的话：听懂了就照做并返回 True"""
        page = S.get("page")
        if page == "home":
            return False
        t = text.replace(" ", "")
        if any(w in t for w in ("返回", "回主页", "回到主页", "退出", "不玩了")):
            self.home()
        elif S.get("shot") and any(w in t for w in ("保存", "留下", "存下来")):
            self.save()
        elif S.get("shot") and any(w in t for w in ("再来", "再拍", "重来", "重新")):
            self.again()
        elif page in ("mirror", "studio", "comic", "doodle") and any(w in t for w in ("拍照", "拍吧", "拍一张", "开始拍", "咔嚓")):
            self.shoot()
        elif page == "faces" and any(w in t for w in ("两个人", "两人", "PK", "比赛", "比一比", "一起")):
            self.again()
            self.startPair()
        elif page == "faces" and any(w in t for w in ("开始", "再来")):
            self.again()
            self.startFaces()
        elif page == "studio" and S.get("tab") == "ai" and S.get("aiPhotos") and not S.get("shot"):
            i = next((i for i, x in enumerate(THEMES) if x[1] in t or x[1][:2] in t), None)
            if i is not None:
                self.pick(i)
            else:
                self._go(self._custom, text)
        elif page in ("mirror", "studio") and not S.get("shot"):
            names = [x[1] for x in (fx.STICKERS if page == "mirror" else fx.SCENES)]
            i = next((i for i, n in enumerate(names) if n in t or n.replace("小", "").replace("会说话的", "")[:2] in t), None)
            if i is None and any(w in t for w in ("换一个", "下一个", "换个")):
                i = (S.get("pick") + 1) % len(names)
            if i is None:
                return False
            self.pick(i)
        elif page == "comic" and S.get("stage") == "pick":
            self._go(self._write_comic, text)
        else:
            return False
        S.put(phase=self.core._idle())
        return True

    def _custom(self, turn, want):
        """自己说一个场景：先请大模型改写成适合小学生的卡通画面"""
        S.put(busy="正在想这个画面…")
        try:
            scene = self.core.brain.once(REWRITE.format(want=want[:80]), 160).strip(" 。\n「」\"")
        except Exception as e:
            print(f"[custom] {e!r}", flush=True)
            scene = ""
        if turn != self.turn:
            return
        if not scene.startswith("两个人") or len(scene) > 120:
            S.put(busy="", error="这个画面画不了，换一个好玩的吧")
            return
        S.put(busy="", custom=scene, pick=len(THEMES))
        self.core.say("好主意！拍张照，我们就出发！", keep=True)

    def close(self):
        self.running = self.gest.running = False
        self.share.stop()


__all__ = ["Booth"]
