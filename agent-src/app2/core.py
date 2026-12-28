"""种子菌的对话核心：听(麦克风→语音识别) → 想(云端/本地大脑，可调用工具) → 说(语音合成) + 做表情。

界面不直接碰这里的线程，只看黑板 state.S；界面上的按钮调用下面带 @Slot 的函数。
"""
import json
import random
import signal
import socket
import subprocess
import threading
import time
from pathlib import Path

import cv2
import numpy as np
import psutil
from PySide6.QtCore import QCoreApplication, QObject, QTimer, Signal, Slot

from brain import load_config, make_brain, save_config
from cloud_image import left_today
from effects import to_qimage
from state import S, SHOTS, toast
from tools import APPS, Toolbox, cpu_temp, ensure_vlm, vlm_state
from vision import hide_faces

REST_MB = 2600  # 平时约 1300～1700 MB
CHIPS = ["你能做什么？", "讲一个机器人的笑话", "看看我手里是什么", "给我讲个科学小知识", "画一只会飞的机器人", "跳个舞吧", "我要做四格漫画",
         "3D 打印机怎么工作？", "为什么天空是蓝色的？", "打开变身魔镜", "你现在热不热？", "今天有什么科技新闻？", "帮我想一个小发明", "数一数画面里有什么"]
SLEEP_AFTER = 150  # 多久没人就打瞌睡（秒）
GREET = [("你好呀！\n想不想变成\n一只小猫咪？", "mirror"), ("快来快来！\n张开嘴巴，\n会喷出星星哦！", "mirror"),
         ("你好！我能把\n你的脸变成\n一朵向日葵！", "studio"), ("来比一比，\n谁的表情\n最夸张！", "faces"),
         ("嗨！要不要\n来当漫画的\n主角？", "comic"), ("你会画画吗？\n我能让你的画\n活过来！", "doodle")]
SPOKEN = lambda t: t.replace("\n", "")  # noqa: E731
AUTOSTART = Path.home() / ".config/autostart/seed-agent.desktop"
RUN = Path(__file__).resolve().parent / "run.sh"


class Core(QObject):
    open_app = Signal(str)  # 对话里说「打开漫画」→ 交给 booth

    def __init__(self, camera, light=False):
        """light=True：只做界面预览，不加载语音模型（测试用）"""
        super().__init__()
        self.cfg = load_config()
        self.cam = camera
        self.turn = 0
        self.last_talk = self.last_person = self.last_touch = time.monotonic()
        self.person_since = self.last_greet = self.last_show = 0.0
        self.beat = self.last_check = time.monotonic()
        self.mood_until = 0.0
        self.ears = self.mic = self.speaker = self.brain = self.mouth = None
        self.booth = None
        self.log = []
        self.tb = Toolbox(camera, self.act)
        self._status()
        S.put(chips=random.sample(CHIPS, 3), volume=self._get_volume())
        self.timer = QTimer(self, interval=150)
        self.timer.timeout.connect(self._tick)
        self.timer.start()
        if not light:
            threading.Thread(target=self._boot, daemon=True).start()
            threading.Thread(target=self._watch_net, daemon=True).start()
            threading.Thread(target=self._diary, daemon=True).start()

    # ---------------------------------------------------------------- 启动
    def _boot(self):
        from voice import Ears, HybridMouth, Microphone, Mouth, Speaker
        S.put(bootText="正在打开耳朵…")
        self.ears = Ears()
        S.put(bootText="正在清清嗓子…")
        self.mouth = HybridMouth(Mouth())
        self.mouth.configure(self.cfg)
        self.speaker = Speaker(self.mouth, self._on_speaking, lambda v: S.put(level=round(v, 2)))
        self.speaker.start()
        self.mic = Microphone(self.ears, self._on_speech, self._on_mic)
        self.mic.mode = "ptt"
        self.mic.start()
        self.brain = make_brain(self.cfg, self.tb)
        threading.Thread(target=self._wake_local, daemon=True).start()
        self._status()
        S.put(phase="idle", booted=True)
        hello = "你好呀，我是种子菌！点右边的小卡片来玩，或者按住下面的按钮跟我说话。"
        self.show(hello, "happy")
        self.say(hello, keep=True)
        time.sleep(12)
        self._warm()

    def _wake_local(self):
        """叫醒 NPU 上的本地大脑（大约 40 秒）。在后台慢慢来，不挡住大家玩"""
        ok = ensure_vlm()
        S.put(localBad=not ok)
        if not ok:
            print(f"[local] 本地大脑没有醒来：{vlm_state()}", flush=True)
            if self.cfg["brain"] == "local":
                toast("本地大脑没有醒来，重启板子可以恢复")

    def _warm(self):
        """有网的时候，把所有固定台词先合成好存起来：之后张口就来，现场断网也是同样的声音"""
        if self.cfg.get("booth_mode"):  # 打码用的模型也先加载好，「看一看」就不用等
            hide_faces(np.zeros((360, 640, 3), np.uint8))
        lines = [SPOKEN(t) for t, _ in GREET] + self.booth.lines() if self.booth else []
        n = 0
        for t in lines:
            while S.get("phase") not in ("idle", "sleep") or not S.get("online"):
                time.sleep(2)
            if self.mouth.cloud and not self.mouth.cached(t):
                try:
                    self.mouth.synth(t, keep=True)
                    n += 1
                except Exception as e:
                    print(f"[warm] {e!r}", flush=True)
                time.sleep(0.4)
        print(f"[warm] 新合成 {n} 句，共 {len(lines)} 句", flush=True)

    def _watch_net(self):
        """看着网络：一断就让大脑和嗓子直接用本地的，不让大家干等超时；一恢复就马上换回云端"""
        was = True
        while True:
            try:
                socket.create_connection(("dashscope.aliyuncs.com", 443), 3).close()
                up = True
            except OSError:
                up = False
            S.put(online=up)
            if not (up and was):
                for it in (self.brain, getattr(self.brain, "rescue", None), self.mouth):
                    if hasattr(it, "offline_until"):
                        it.offline_until = 0.0 if up else time.monotonic() + 40
            was = up
            time.sleep(20 if up else 6)

    def _diary(self):
        """每 10 分钟在日志里记一笔温度和内存：摆摊一整天，回来能看出热不热、内存涨没涨"""
        while True:
            time.sleep(600)
            print(f"[stat] {time.strftime('%T')} CPU {cpu_temp():.0f} ℃  内存 {psutil.Process().memory_info().rss / 2**20:.0f} MB  今天还能画 {left_today(self.cfg)} 张", flush=True)

    def _status(self):
        c = self.cfg["cloud"]
        S.put(brain=self.cfg["brain"], hasKey=bool(c.get("api_key")), aiPhotos=bool(self.cfg.get("ai_photos")), booth=bool(self.cfg.get("booth_mode")),
              brainName=(c["model"] if self.cfg["brain"] == "cloud" and c.get("api_key") else "Qwen3.5-0.8B · NPU"))

    # ---------------------------------------------------------------- 说话和表情
    def say(self, text, keep=False):
        if self.speaker:
            self.speaker.say(text, keep)

    def show(self, text, mood=None):
        S.put(reply=text, tool="", picture="", heard="")
        if mood:
            self.feel(mood)

    def feel(self, mood, secs=6):
        S.put(mood=mood)
        self.mood_until = time.monotonic() + secs

    def act(self, kind, data):
        """工具箱的动作 → 界面"""
        if kind == "emotion":
            self.feel(data)
        elif kind == "dance":
            S.bump("dance")
            self.feel("laugh", 7)
        elif kind == "seen":  # 种子菌「看了一眼」：把看到的画面给同学看
            S.put(picture=SHOTS.add(to_qimage(cv2.resize(data, (640, 360), interpolation=cv2.INTER_AREA))))
        elif kind == "picture":
            S.put(picture=SHOTS.add(to_qimage(data)))
        elif kind == "open":
            self.open_app.emit(data)

    def _idle(self):
        return "listening" if self.mic and self.mic.mode == "handsfree" else "idle"

    def _on_speaking(self, on):
        if self.mic:
            self.mic.muted = on
        if S.get("phase") != "listening" or on or self.mic.mode == "handsfree":
            S.put(phase="speaking" if on else self._idle())
        if not on:
            self.last_talk = time.monotonic()

    def _on_mic(self, v):
        if S.get("phase") == "listening":
            S.put(mic=round(min(1.0, v * 9), 2))

    # ---------------------------------------------------------------- 输入
    @Slot()
    def pttDown(self):
        if not self.mic:
            return
        self.interrupt()
        S.put(phase="listening", note="我在听，说完松开手")
        self.mic.ptt_start()

    @Slot()
    def pttUp(self):
        if not self.mic:
            return
        if self.mic.ptt_stop():
            S.put(phase="thinking", note="", mic=0.0)
        else:
            S.put(phase=self._idle(), note="太快啦，按住按钮再说一次", mic=0.0)

    @Slot(bool)
    def handsfree(self, on):
        if not self.mic:
            return
        self.mic.mode = "handsfree" if on else "ptt"
        S.put(handsfree=on, phase=self._idle(), note="先叫一声「种子菌」，再说问题" if on else "", mic=0.0)

    def _on_speech(self, audio, ptt):
        """麦克风线程：一段声音 → 文字 → 大脑。按住说话不需要叫名字，免提要先叫「种子菌」"""
        text, emo, _ = self.ears.transcribe(audio)
        text = text.strip(" 。，,.!?！？")
        if not text:
            if ptt:
                S.put(phase=self._idle(), note="没听清，再说一次吧")
            return
        if not ptt:
            ww = self.cfg["wake_words"]
            hit = next((w for w in ww if w in text), None)
            awake = time.monotonic() - self.last_talk < self.cfg["awake_seconds"]
            if not hit and (not awake or len(text) < 3):
                return
            if hit:
                text = text.split(hit, 1)[1].strip(" ，,。.！!")
                if not text:
                    self.last_talk = time.monotonic()
                    S.put(note="")
                    self.show("我在！", "happy")
                    self.say("我在！", keep=True)
                    return
        emo = (emo or "").strip("<|>").lower()
        if emo in ("happy", "sad", "surprised"):
            self.feel(emo)
        self.ask(text)

    @Slot(str)
    def ask(self, text):
        if self.brain is None or not text:
            return
        self.interrupt()
        self.last_talk = time.monotonic()
        if self.booth and self.booth.voice(text):  # 互动页面里的口令：「换成小兔子」「拍照」「返回」
            return
        if S.get("page") != "home":
            self.booth.open("home", quiet=True)
        self.turn += 1
        S.put(heard=text, reply="", tool="", picture="", note="", chips=random.sample([c for c in CHIPS if c != text], 3))
        self._log("user", text)
        threading.Thread(target=self._think, args=(text, self.turn), daemon=True).start()

    # ---------------------------------------------------------------- 想
    def _think(self, text, turn):
        from voice import SentenceSplitter
        cancel = lambda: turn != self.turn  # noqa: E731
        S.put(phase="thinking")
        split = SentenceSplitter(self.say)
        t0, reply, tools, first = time.monotonic(), "", [], None
        try:
            for kind, val in self.brain.respond(text, cancel):
                if cancel():
                    return
                if kind == "text":
                    reply += val
                    first = first or time.monotonic() - t0
                    S.put(reply=reply)
                    split.feed(val)
                elif kind == "tool":
                    tools.append(val)
                    S.put(tool=val)
                elif kind == "emotion":
                    self.feel(val)
            split.flush()
            print(f"[turn] 工具={tools} 首字 {first or 0:.1f}s 共 {time.monotonic() - t0:.1f}s", flush=True)
        except Exception as e:
            print(f"[turn-error] {e!r}", flush=True)
            reply = reply or "哎呀，我的大脑卡了一下，再问我一次好吗？"
            S.put(reply=reply)
            self.say(reply)
            self.feel("sad")
        finally:
            if not cancel():
                S.put(tool="")
                self._log("bot", reply)
                self.last_talk = time.monotonic()
                if not self.speaker.speaking():
                    S.put(phase=self._idle())

    def _log(self, who, text):
        self.log = (self.log + [{"who": who, "text": text}])[-40:]
        S.put(log=list(self.log))

    @Slot()
    def interrupt(self):
        """马上停下：不再想，也不再说"""
        self.turn += 1
        if self.speaker:
            self.speaker.stop()
        if S.get("booted"):
            S.put(phase=self._idle(), level=0.0, tool="")

    @Slot()
    def poke(self):
        """点一下种子菌：正在说话就停下，闲着就逗它一下"""
        if S.get("phase") in ("speaking", "thinking"):
            self.interrupt()
            return
        self.last_person = time.monotonic()
        if S.get("phase") == "sleep":
            S.put(phase="idle")
            self.feel("surprised", 2)
            return
        text, mood = random.choice([("嘿嘿，好痒！", "laugh"), ("你点到我的蘑菇帽啦！", "wink"), ("嗯？找我玩吗？", "curious"), ("今天想做点什么呢？", "happy")])
        self.show(text, mood)
        self.say(text, keep=True)

    # ---------------------------------------------------------------- 眼神、打瞌睡
    def seen(self, x, y):
        """画面线程告诉我：有人，在 (x, y) 方向（-1～1）"""
        now = time.monotonic()
        if now - self.last_person > 8:
            self.person_since = now
        self.last_person = now
        S.put(gazeX=round(x, 2), gazeY=round(y, 2))

    def touch(self):
        self.last_touch = time.monotonic()

    def _booth_tick(self, now):
        """摊位模式：有人走近就打招呼，没人时自己表演，走开了就回主页"""
        page, quiet = S.get("page"), S.get("phase") == "idle"
        idle = now - max(self.last_touch, self.last_talk)
        if page != "home":
            alone = now - self.last_person > 20
            # 还没有手机打开照片就不走：手机要先连 WiFi，一走链接就失效了。到期后 _tick 会把它关掉
            if S.get("busy") == "" and S.get("share") in ("", "done") and (idle > 60 and alone or idle > 150):
                self.booth.open("home", quiet=True)
            return
        if not quiet or S.get("ask") or S.get("gate") or S.get("logOpen") or S.get("zoom"):
            return
        here = now - self.last_person < 2
        if here and now - self.person_since > 1.2 and now - self.last_greet > 45 and idle > 15:
            self.last_greet = self.last_show = now
            text, app = random.choice(GREET)
            self.show(text, "happy")
            S.put(attract=1 + ["mirror", "studio", "faces", "comic", "doodle", "wall"].index(app))
            self.say(SPOKEN(text), keep=True)
        elif not here and now - self.last_show > 22:
            self.last_show = now
            text, app = random.choice(GREET)
            self.show(text, random.choice(["happy", "laugh", "wink"]))
            S.put(attract=1 + ["mirror", "studio", "faces", "comic", "doodle", "wall"].index(app))
            if random.random() < 0.4:
                S.bump("dance")
        elif idle < 5:
            S.put(attract=0)
        if idle > 120 and now - self.last_person > 45 and now - self.last_check > 60:
            self.last_check = now
            mb = psutil.Process().memory_info().rss / 2**20
            if mb > REST_MB:  # 连着玩了好几个小时，内存越攒越多：趁没人，自己重新启动一次（约 10 秒）
                print(f"[rest] 内存用了 {mb:.0f} MB，趁没人重新启动", flush=True)
                QCoreApplication.exit(3)  # 不是 0，run.sh 就会再叫醒我

    def _tick(self):
        now = time.monotonic()
        if S.get("booted") and now - self.beat > 2:
            # 看门狗：界面 25 秒没有动静，闹钟就会响。main.py 里登记过：先把每个线程卡在哪里写进日志，再结束程序，run.sh 会把我重新叫醒。
            # 闹钟在系统内核里，Python 的锁被卡住时也能响；开机后联网对时、时间突然往前跳，它也不会误响
            self.beat = now
            signal.alarm(25)
        if S.get("share") and self.booth and self.booth.share.expired():
            self.booth.closeShare()
        if S.get("booth") and S.get("booted") and self.booth:
            self._booth_tick(now)
        elif S.get("page") not in ("home", "settings") and self.booth and now - max(self.last_touch, self.last_talk, self.last_person) > 300:
            self.booth.open("home", quiet=True)  # 平时也别一直开着摄像头特效，省电
        if self.mood_until and now > self.mood_until:
            self.mood_until = 0.0
            S.put(mood="neutral")
        ph = S.get("phase")
        if ph == "sleep" and now - self.last_person < 1:
            S.put(phase="idle")
            self.show("你来啦！想玩点什么？", "surprised")
        elif ph == "idle" and not S.get("booth") and S.get("page") == "home" and now - max(self.last_person, self.last_talk) > SLEEP_AFTER:
            S.put(phase="sleep")
        S.put(cameraText=self.cam.status)

    # ---------------------------------------------------------------- 设置
    @Slot(str)
    def setBrain(self, which):
        self.cfg["brain"] = which
        save_config(self.cfg)
        self._remake()

    def _remake(self):
        if self.mouth:
            self.mouth.configure(self.cfg)
            self.brain = make_brain(self.cfg, self.tb)
        self._status()
        if self.cfg["brain"] == "local":
            threading.Thread(target=self._wake_local, daemon=True).start()

    @Slot(bool)
    def setAiPhotos(self, on):
        self.cfg["ai_photos"] = on
        save_config(self.cfg)
        self._status()

    @Slot(int)
    def changeAiLimit(self, d):
        """每天最多画几张 AI 照片（费用上限）"""
        self.cfg["ai_daily_limit"] = max(0, min(1000, int(self.cfg.get("ai_daily_limit", 300)) + d))
        save_config(self.cfg)
        self.booth._ai_left()

    @Slot(bool)
    def setBooth(self, on):
        """摊位模式。打开时顺便设成开机自动运行：现场断电重启后，不用人管就能恢复"""
        self.cfg["booth_mode"] = on
        save_config(self.cfg)
        self._status()
        try:
            if on:
                AUTOSTART.parent.mkdir(parents=True, exist_ok=True)
                AUTOSTART.write_text("[Desktop Entry]\nType=Application\nName=种子菌\n"
                                     f"Exec=/bin/bash {RUN}\nX-GNOME-Autostart-Delay=4\n", encoding="utf-8")
            else:
                AUTOSTART.unlink(missing_ok=True)
        except OSError as e:
            toast(f"开机自动运行没有设置成功：{e}")
            return
        toast("摊位模式打开了，开机会自动运行" if on else "摊位模式关掉了")

    @Slot(bool)
    def setCamera(self, on):
        self.cam.on = on
        S.put(camera=on)
        toast("摄像头打开了" if on else "摄像头关掉了")

    @staticmethod
    def _get_volume():
        try:
            out = subprocess.run(["wpctl", "get-volume", "@DEFAULT_AUDIO_SINK@"], capture_output=True, text=True, timeout=3).stdout
            return int(round(float(out.split()[1]) * 100))
        except (OSError, IndexError, ValueError, subprocess.TimeoutExpired):
            return 80

    @Slot(int)
    def setVolume(self, v):
        v = max(0, min(100, v))
        subprocess.Popen(["wpctl", "set-volume", "@DEFAULT_AUDIO_SINK@", f"{v / 100:.2f}"])
        S.put(volume=v)

    @Slot()
    def refreshInfo(self):
        vm = psutil.virtual_memory()
        S.put(info=json.dumps({"CPU 温度": f"{cpu_temp():.0f} ℃", "内存": f"{(vm.total - vm.available) / 2**30:.1f} / {vm.total / 2**30:.1f} GB",
                               "摄像头": self.cam.device or self.cam.status, "声音": self.mouth.name if self.mouth else "—"}, ensure_ascii=False))

    @Slot()
    def quit(self):
        """关掉种子菌：先收起窗口，main.py 再等 NPU 把正在说的话跑完"""
        self.interrupt()
        S.put(closing=True)
        QTimer.singleShot(4000, QCoreApplication.quit)  # 万一窗口没有收起来

    def close(self):
        self.turn += 1
        if self.speaker:
            self.speaker.stop()
        if self.mic:
            self.mic.running = False
        self.cam.running = False


__all__ = ["Core", "APPS"]
