"""种子菌 —— 科创课堂上的屏幕交互机器人（Radxa Dragon Q6A）

  左边：种子菌形象（眼睛会跟着人转、有表情、说话时嘴巴灯条跳动）
  右边：对话记录 + 快捷按钮 + 「按住说话」

一次对话的流程（Agent 循环）：
  听(麦克风→VAD→SenseVoice) → 想(大脑：本地 NPU 小模型 或 云端大模型，可调用工具) → 说(Matcha TTS) + 做(表情/动作)
"""
import html
import os
import sys
import threading
import time

import cv2
from PySide6.QtCore import QObject, Qt, QTimer, Signal
from PySide6.QtGui import QFont, QImage, QPixmap
from PySide6.QtWidgets import (QApplication, QButtonGroup, QComboBox, QDialog, QFrame, QGridLayout, QHBoxLayout, QLabel,
                               QLineEdit, QPushButton, QRadioButton, QTextBrowser, QVBoxLayout, QWidget)

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from brain import CLOUD_PRESETS, load_config, make_brain, save_config, test_cloud  # noqa: E402
from face import RobotFace  # noqa: E402
from tools import Eyes, Toolbox, ensure_vlm, vlm_ready  # noqa: E402

STYLE = """
QWidget { background: #0d1117; color: #e6edf3; font-size: 22px; }
QFrame#panel { background: #161b22; border-left: 2px solid #30363d; }
QFrame#panel QLabel { background: transparent; }
QLabel#title { font-size: 38px; font-weight: bold; color: #7ee787; }
QLabel#brain { font-size: 19px; color: #8b949e; }
QLabel#status { font-size: 19px; color: #e3b341; }
QTextBrowser { background: #0d1117; border: 1px solid #30363d; border-radius: 12px; padding: 8px; font-size: 24px; }
QPushButton { background: #21262d; border: 2px solid #30363d; border-radius: 14px; padding: 8px; font-size: 25px; min-height: 64px; }
QPushButton:pressed { background: #30363d; }
QPushButton:checked { background: #1f6feb; border-color: #58a6ff; }
QPushButton#small { font-size: 21px; min-height: 48px; padding: 4px 14px; }
QPushButton#ptt { background: #238636; border-color: #3fb950; font-size: 34px; font-weight: bold; min-height: 110px; }
QPushButton#ptt:pressed { background: #2ea043; }
QPushButton#ptt:disabled { background: #30363d; color: #8b949e; }
QLineEdit, QComboBox { background: #0d1117; border: 2px solid #30363d; border-radius: 10px; padding: 8px; font-size: 24px; min-height: 48px; }
QRadioButton { font-size: 26px; spacing: 12px; }
"""

QUICK = [("你看到了什么", "你看到了什么？"), ("数一数有什么", "帮我数一数画面里有什么东西"),
         ("拍张照片", "帮我拍张照片"), ("科学小知识", "给我讲一个有趣的科学小知识"),
         ("跳个舞", "跳个舞吧"), ("你热不热", "你现在热不热？")]


class Bus(QObject):
    """后台线程 → 界面线程 的信号"""
    user = Signal(str)
    bot = Signal(str)          # 流式文字片段
    bot_end = Signal()
    tool = Signal(str)
    act = Signal(str, object)  # emotion / dance / photo / photo_preview
    status = Signal(str)
    state = Signal(str)
    ready = Signal()


class Settings(QDialog):
    def __init__(self, cfg, parent):
        super().__init__(parent)
        self.cfg = cfg
        self.setWindowTitle("种子菌设置")
        self.setStyleSheet(STYLE)
        self.resize(1100, 760)
        v = QVBoxLayout(self)
        v.setSpacing(14)
        v.addWidget(QLabel("大脑", objectName="title"))
        self.r_local = QRadioButton("本地（NPU 上的 Qwen3.5-0.8B，完全离线，较慢）")
        self.r_cloud = QRadioButton("云端大模型（填写 API 后使用，更快更聪明，断网自动退回本地）")
        g = QButtonGroup(self)
        g.addButton(self.r_local)
        g.addButton(self.r_cloud)
        (self.r_cloud if cfg["brain"] == "cloud" else self.r_local).setChecked(True)
        v.addWidget(self.r_local)
        v.addWidget(self.r_cloud)
        grid = QGridLayout()
        self.preset = QComboBox()
        self.preset.addItems(["自定义"] + list(CLOUD_PRESETS))
        self.preset.currentTextChanged.connect(self.apply_preset)
        self.url = QLineEdit(cfg["cloud"]["base_url"])
        self.key = QLineEdit(cfg["cloud"]["api_key"])
        self.key.setEchoMode(QLineEdit.Password)
        self.key.setPlaceholderText("sk-...")
        self.model = QLineEdit(cfg["cloud"]["model"])
        for name, (u, *_m) in CLOUD_PRESETS.items():  # 已填的地址对应哪个服务商就选中它
            if cfg["cloud"]["base_url"].rstrip("/") == u:
                self.preset.blockSignals(True)
                self.preset.setCurrentText(name)
                self.preset.blockSignals(False)
        for i, (k, w) in enumerate([("服务商", self.preset), ("API 地址", self.url), ("API Key", self.key), ("模型名", self.model)]):
            grid.addWidget(QLabel(k), i, 0)
            grid.addWidget(w, i, 1)
        v.addLayout(grid)
        self.msg = QLabel("")
        self.msg.setWordWrap(True)
        v.addWidget(self.msg, 1)
        h = QHBoxLayout()
        for text, fn in [("粘贴 Key", lambda: self.key.setText(QApplication.clipboard().text().strip())), ("测试连接", self.test), ("保存", self.save), ("取消", self.reject)]:
            b = QPushButton(text)
            b.clicked.connect(fn)
            h.addWidget(b)
        v.addLayout(h)

    def apply_preset(self, name):
        if name in CLOUD_PRESETS:
            u, m, *_v = CLOUD_PRESETS[name]
            self.url.setText(u)
            self.model.setText(m)

    def test(self):
        self.msg.setText("连接中…")
        QApplication.processEvents()
        try:
            self.msg.setText("连接成功：" + test_cloud(self.url.text(), self.key.text(), self.model.text()))
        except Exception as e:
            self.msg.setText(f"连接失败：{e}")

    def save(self):
        self.cfg["brain"] = "cloud" if self.r_cloud.isChecked() else "local"
        preset = CLOUD_PRESETS.get(self.preset.currentText(), ())
        self.cfg["cloud"].update(base_url=self.url.text().strip(), api_key=self.key.text().strip(), model=self.model.text().strip(),
                                 vision_model=preset[2] if len(preset) > 2 else self.cfg["cloud"].get("vision_model", ""))
        save_config(self.cfg)
        self.accept()


class Main(QWidget):
    def __init__(self):
        super().__init__()
        self.setWindowTitle("种子菌")
        self.setStyleSheet(STYLE)
        self.cfg = load_config()
        self.bus = Bus()
        self.msgs = []  # 对话记录 [(角色, 内容)]
        self.turn = 0  # 每次新输入 +1，用于打断旧回答
        self.last_talk = 0.0
        self.last_person = time.time()
        self.ears = self.mouth = self.mic = self.speaker = self.brain = None

        # ---- 左：形象
        self.face = RobotFace()
        self.face.tapped.connect(self.interrupt)
        self.cam = QLabel(self.face)
        self.cam.setFixedSize(384, 216)
        self.cam.setStyleSheet("border: 2px solid #30363d; border-radius: 8px; background: #000;")
        self.cam.move(20, 20)

        # ---- 右：面板
        panel = QFrame(objectName="panel")
        panel.setFixedWidth(700)
        side = QVBoxLayout(panel)
        side.setContentsMargins(20, 16, 20, 16)
        side.setSpacing(12)
        head = QHBoxLayout()
        head.addWidget(QLabel("种子菌", objectName="title"))
        self.brain_lbl = QLabel("", objectName="brain")
        head.addWidget(self.brain_lbl, 1)
        for text, fn in [("设置", self.open_settings), ("退出", self.close)]:
            b = QPushButton(text, objectName="small")
            b.clicked.connect(fn)
            head.addWidget(b)
        side.addLayout(head)
        self.chat = QTextBrowser()
        self.chat.setOpenLinks(False)
        side.addWidget(self.chat, 1)
        self.status_lbl = QLabel("启动中…", objectName="status")
        self.status_lbl.setWordWrap(True)
        side.addWidget(self.status_lbl)
        grid = QGridLayout()
        grid.setSpacing(10)
        for i, (label, prompt) in enumerate(QUICK):
            b = QPushButton(label)
            b.clicked.connect(lambda _=False, p=prompt: self.ask(p, "按钮"))
            grid.addWidget(b, i // 2, i % 2)
        side.addLayout(grid)
        row = QHBoxLayout()
        self.b_hands = QPushButton("免提：关")
        self.b_hands.setCheckable(True)
        self.b_hands.toggled.connect(self.toggle_handsfree)
        row.addWidget(self.b_hands)
        b = QPushButton("停下")
        b.clicked.connect(self.interrupt)
        row.addWidget(b)
        side.addLayout(row)
        self.ptt = QPushButton("按住说话", objectName="ptt")
        self.ptt.setEnabled(False)
        self.ptt.pressed.connect(self.ptt_down)
        self.ptt.released.connect(self.ptt_up)
        side.addWidget(self.ptt)

        root = QHBoxLayout(self)
        root.setContentsMargins(0, 0, 0, 0)
        root.setSpacing(0)
        root.addWidget(self.face, 1)
        root.addWidget(panel)

        b = self.bus
        b.user.connect(lambda t: self.add("user", t))
        b.bot.connect(self.on_bot)
        b.bot_end.connect(self.on_bot_end)
        b.tool.connect(lambda n: self.add("tool", n))
        b.act.connect(self.on_act)
        b.status.connect(self.status_lbl.setText)
        b.state.connect(self.face.set_state)
        b.ready.connect(self.on_ready)

        self.eyes = Eyes()
        self.eyes.start()
        self.tb = Toolbox(self.eyes, lambda kind, data: self.bus.act.emit(kind, data))
        QTimer(self, timeout=self.track, interval=120).start()
        QTimer(self, timeout=self.update_cam, interval=100).start()
        self.add("bot", "我正在醒来，稍等一下哦……")
        threading.Thread(target=self.boot, daemon=True).start()

    # ---------------------------------------------------------------- 启动
    def boot(self):
        from voice import Ears, Microphone, Mouth, Speaker
        st = self.bus.status.emit
        st("加载语音识别（SenseVoice）…")
        self.ears = Ears()
        st("加载语音合成（Matcha 中英文）…")
        self.mouth = Mouth()
        self.speaker = Speaker(self.mouth, self.on_speaking, self.on_level)
        self.speaker.start()
        self.mic = Microphone(self.ears, self.on_speech)
        self.mic.mode = "ptt"
        self.mic.start()
        if not vlm_ready():
            st("启动本地大脑（NPU 模型，约 40 秒）…")
            if not ensure_vlm():
                st("本地大脑启动失败，详见 app/vlm_server.log")
        self.brain = make_brain(self.cfg, self.tb)
        self.bus.ready.emit()

    def on_ready(self):
        self.brain_lbl.setText(self.brain.name)
        self.ptt.setEnabled(True)
        self.status_lbl.setText("")
        self.msgs = [m for m in self.msgs if m[1] != "我正在醒来，稍等一下哦……"]
        hello = "大家好，我是种子菌！按住下面的绿色按钮跟我说话，或者点上面的按钮试试看。"
        self.add("bot", hello)
        self.face.set_emotion("happy", 4)
        self.speaker.say(hello)

    # ---------------------------------------------------------------- 输入
    def ptt_down(self):
        self.interrupt()
        self.face.set_state("listening")
        self.status_lbl.setText("我在听…（说完松开）")
        self.mic.ptt_start()

    def ptt_up(self):
        if not self.mic.ptt_stop():
            self.face.set_state("idle")
            self.status_lbl.setText("说话时间太短啦，按住按钮再说一次")
        else:
            self.status_lbl.setText("识别中…")
            self.face.set_state("thinking")

    def toggle_handsfree(self, on):
        if self.mic is None:
            self.b_hands.setChecked(False)
            return
        self.mic.mode = "handsfree" if on else "ptt"
        self.b_hands.setText("免提：开" if on else "免提：关")
        self.face.set_state("listening" if on else "idle")
        ww = self.cfg["wake_words"][0]
        self.status_lbl.setText(f"免提模式：先叫「{ww}」，再说问题（{self.cfg['awake_seconds']} 秒内可以连续聊）" if on else "")

    def on_speech(self, audio, ptt):
        """麦克风线程：一段语音 → 文字 → 交给大脑。ptt=按住说话（不需要唤醒词）"""
        text, emo, lang = self.ears.transcribe(audio)
        text = text.strip(" 。，,.!?！？")
        handsfree = not ptt
        if not text:
            if not handsfree:
                self.bus.status.emit("没听清，再说一次吧")
                self.bus.state.emit("idle")
            return
        if handsfree:
            if len(text) < 3 and not any(w in text for w in self.cfg["wake_words"]):
                return  # 免提时忽略「早」「对呀」这类很短的片段（多半是周围的杂音）
            hit = next((w for w in self.cfg["wake_words"] if w in text), None)
            awake = time.time() - self.last_talk < self.cfg["awake_seconds"]
            if not hit and not awake:
                return  # 没叫名字，不理会
            if hit:
                text = text.split(hit, 1)[1].strip(" ，,。.！!") or ""
                if not text:
                    self.last_talk = time.time()
                    self.bus.user.emit(hit)
                    self.bus.bot.emit("我在！")
                    self.bus.bot_end.emit()
                    self.speaker.say("我在！")
                    return
        emo = (emo or "").strip("<|>").lower()
        if emo in ("happy", "sad", "surprised"):
            self.bus.act.emit("emotion", emo)
        self.ask(text, "语音")

    def ask(self, text, source):
        if self.brain is None:
            return
        self.interrupt()
        self.turn += 1
        self.last_talk = time.time()
        self.bus.user.emit(text)
        threading.Thread(target=self.think, args=(text, self.turn), daemon=True).start()

    # ---------------------------------------------------------------- Agent 循环
    def think(self, text, turn):
        from voice import SentenceSplitter
        cancel = lambda: turn != self.turn  # noqa: E731
        self.bus.state.emit("thinking")
        self.bus.status.emit("思考中…")
        split = SentenceSplitter(self.speaker.say)
        started = False
        t0, reply, tools, first = time.time(), "", [], None
        try:
            for kind, val in self.brain.respond(text, cancel):
                if cancel():
                    return
                if kind == "text":
                    if not started:
                        self.bus.status.emit("")
                        started = True
                    self.bus.bot.emit(val)
                    split.feed(val)
                    reply += val
                    first = first or time.time() - t0
                elif kind == "tool":
                    tools.append(val)
                    self.bus.tool.emit(val)
                elif kind == "emotion":
                    self.bus.act.emit("emotion", val)
            split.flush()
            print(f"[turn] {text} | 工具={tools} | 首字 {first or 0:.1f}s 共 {time.time() - t0:.1f}s | {reply}", flush=True)
        except Exception as e:
            print(f"[turn-error] {text} | {e!r}", flush=True)
            msg = "哎呀，我的大脑卡了一下，再问我一次好吗？"
            self.bus.bot.emit(msg)
            self.speaker.say(msg)
            self.bus.status.emit(f"出错：{type(e).__name__}: {e}"[:150])
            self.bus.act.emit("emotion", "sad")
        finally:
            if turn == self.turn:
                self.bus.bot_end.emit()
                self.last_talk = time.time()
                if not self.speaker.speaking():
                    self.bus.state.emit("listening" if self.mic.mode == "handsfree" else "idle")

    def interrupt(self):
        self.turn += 1
        if self.speaker:
            self.speaker.stop()
        self.face.set_state("listening" if self.mic and self.mic.mode == "handsfree" else "idle")

    def on_speaking(self, on):  # Speaker 线程回调
        if self.mic:
            self.mic.muted = on
        self.bus.state.emit("speaking" if on else ("listening" if self.mic and self.mic.mode == "handsfree" else "idle"))
        if not on:
            self.last_talk = time.time()

    def on_level(self, v):
        self.face.level = v

    # ---------------------------------------------------------------- 动作 / 显示
    def on_act(self, kind, data):
        if kind == "emotion":
            self.face.set_emotion(data, 5)
        elif kind == "dance":
            self.face.dance(6)
        elif kind == "photo":
            self.msgs.append(("photo", data))
            self.render()

    def on_bot(self, piece):
        if not self.msgs or self.msgs[-1][0] != "bot_live":
            self.msgs.append(("bot_live", ""))
        self.msgs[-1] = ("bot_live", self.msgs[-1][1] + piece)
        self.render()

    def on_bot_end(self):
        if self.msgs and self.msgs[-1][0] == "bot_live":
            self.msgs[-1] = ("bot", self.msgs[-1][1])
            self.render()

    def add(self, role, text):
        self.msgs.append((role, text))
        self.render()

    def render(self):
        self.msgs = self.msgs[-40:]
        out = []
        for role, t in self.msgs:
            if role == "user":
                out.append(f"<table width='100%'><tr><td width='18%'></td><td bgcolor='#1f6feb' style='padding:10px'>"
                           f"{html.escape(t)}</td></tr></table>")
            elif role in ("bot", "bot_live"):
                cur = " ▌" if role == "bot_live" else ""
                out.append(f"<table width='100%'><tr><td bgcolor='#21262d' style='padding:10px'><span style='color:#7ee787'>种子菌：</span>"
                           f"{html.escape(t)}{cur}</td><td width='12%'></td></tr></table>")
            elif role == "tool":
                out.append(f"<p style='color:#8b949e;font-size:19px'>　[调用工具] {html.escape(t)}</p>")
            elif role == "photo":
                out.append(f"<p><img src='file://{t}' width='330'></p>")
        self.chat.setHtml("".join(out))
        self.chat.verticalScrollBar().setValue(self.chat.verticalScrollBar().maximum())

    def track(self):
        """眼神跟随画面里的人；很久没人就打瞌睡，有人来了就醒。"""
        p = self.eyes.main_person()
        now = time.time()
        if p:
            self.face.look_at(*p)
            if self.face.state == "sleep":
                self.face.set_state("idle")
                self.face.set_emotion("surprised", 2)
            self.last_person = now
        elif (self.face.state == "idle" and now - self.last_person > 120 and now - self.last_talk > 120
              and self.brain is not None):
            self.face.set_state("sleep")

    def update_cam(self):
        frame, dets = self.eyes.latest()
        if frame is None:
            return
        self.cam.move(20, self.face.height() - self.cam.height() - 20)  # 左下角，不挡天线
        f = cv2.flip(frame, 1)
        w = f.shape[1]
        for x1, y1, x2, y2, name, conf in dets:
            if name == "person":
                cv2.rectangle(f, (w - x2, y1), (w - x1, y2), (80, 200, 120), 4)
        f = cv2.cvtColor(cv2.resize(f, (384, 216)), cv2.COLOR_BGR2RGB)
        self.cam.setPixmap(QPixmap.fromImage(QImage(f.data, 384, 216, 384 * 3, QImage.Format_RGB888).copy()))

    def open_settings(self):
        d = Settings(self.cfg, self)
        if d.exec():
            self.cfg = load_config()
            self.brain = make_brain(self.cfg, self.tb)
            self.brain_lbl.setText(self.brain.name)
            if self.cfg["brain"] == "cloud" and not self.cfg["cloud"]["api_key"]:
                self.status_lbl.setText("还没有填 API Key，先用本地大脑")

    def keyPressEvent(self, e):
        if e.key() in (Qt.Key_Escape,):
            self.close()

    def closeEvent(self, e):
        if self.speaker:
            self.speaker.stop()
        if self.mic:
            self.mic.running = False
        self.eyes.running = False
        super().closeEvent(e)


def main():
    app = QApplication(sys.argv)
    for fam in ("Noto Sans CJK SC", "Noto Sans CJK JP", "Sans"):
        f = QFont(fam, 14)
        if f.exactMatch() or fam == "Sans":
            app.setFont(f)
            break
    w = Main()
    w.showFullScreen()
    # 远程调试：touch app/snap.request 截图；echo 文字 > app/ask.request 模拟提问
    base = os.path.dirname(os.path.abspath(__file__))

    def poll():
        sp, ap = os.path.join(base, "snap.request"), os.path.join(base, "ask.request")
        if os.path.exists(sp):
            (QApplication.activeModalWidget() or w).grab().save(os.path.join(base, "screen.png"))
            os.unlink(sp)
        if os.path.exists(ap):
            t = open(ap, encoding="utf-8").read().strip()
            os.unlink(ap)
            if t:
                w.ask(t, "远程")
        stp = os.path.join(base, "settings.request")
        if os.path.exists(stp):
            os.unlink(stp)
            if not QApplication.activeModalWidget():
                QTimer.singleShot(0, w.open_settings)
    QTimer(w, timeout=poll, interval=500).start()
    sys.exit(app.exec())


if __name__ == "__main__":
    main()
