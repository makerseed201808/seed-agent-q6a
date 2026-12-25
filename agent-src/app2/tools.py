"""种子菌的「工具箱」。

工具：看一看(视觉大模型) / 数一数(YOLO) / 打开互动应用 / 系统状态 / 做表情 / 跳舞
每个工具都有给云端大模型用的说明(TOOL_SCHEMAS)，本地模式则用关键词路由(route)来决定用哪个工具。
"""
import base64
import glob
import json
import random
import threading
import time
import urllib.request
from collections import Counter
from datetime import datetime
from pathlib import Path

import cv2
import psutil

HOME = Path.home()
YOLO_MODEL = HOME / "Desktop/yolo/models/yolo26n_ncnn_model"  # 复用 yolo 项目导出的模型（只读）
VLM_URL = "http://127.0.0.1:8000"
VLM_LAUNCH = HOME / "Desktop/vlm-npu/radxa-dragon-q6a-qwen3.5-0.8b-qcs6490-qnn-npu/install-2k/launch.sh"

COCO_ZH = {
    "person": "人", "bicycle": "自行车", "car": "汽车", "motorcycle": "摩托车", "airplane": "飞机", "bus": "公交车",
    "train": "火车", "truck": "卡车", "boat": "船", "traffic light": "红绿灯", "fire hydrant": "消防栓",
    "stop sign": "停车标志", "parking meter": "停车计时器", "bench": "长椅", "bird": "鸟", "cat": "猫", "dog": "狗",
    "horse": "马", "sheep": "羊", "cow": "牛", "elephant": "大象", "bear": "熊", "zebra": "斑马", "giraffe": "长颈鹿",
    "backpack": "背包", "umbrella": "雨伞", "handbag": "手提包", "tie": "领带", "suitcase": "行李箱", "frisbee": "飞盘",
    "skis": "滑雪板", "snowboard": "单板滑雪板", "sports ball": "球", "kite": "风筝", "baseball bat": "棒球棒",
    "baseball glove": "棒球手套", "skateboard": "滑板", "surfboard": "冲浪板", "tennis racket": "网球拍",
    "bottle": "瓶子", "wine glass": "酒杯", "cup": "杯子", "fork": "叉子", "knife": "刀", "spoon": "勺子", "bowl": "碗",
    "banana": "香蕉", "apple": "苹果", "sandwich": "三明治", "orange": "橙子", "broccoli": "西兰花", "carrot": "胡萝卜",
    "hot dog": "热狗", "pizza": "披萨", "donut": "甜甜圈", "cake": "蛋糕", "chair": "椅子", "couch": "沙发",
    "potted plant": "盆栽", "bed": "床", "dining table": "桌子", "toilet": "马桶", "tv": "显示器", "laptop": "笔记本电脑",
    "mouse": "鼠标", "remote": "遥控器", "keyboard": "键盘", "cell phone": "手机", "microwave": "微波炉", "oven": "烤箱",
    "toaster": "烤面包机", "sink": "水槽", "refrigerator": "冰箱", "book": "书", "clock": "时钟", "vase": "花瓶",
    "scissors": "剪刀", "teddy bear": "泰迪熊", "hair drier": "吹风机", "toothbrush": "牙刷",
}


def _read(p, d=""):
    try:
        return open(p).read().strip()
    except OSError:
        return d


class ObjectCounter:
    """YOLO（GPU）。以前每秒跑 4 次，现在只在同学问「数一数」的时候才跑，省电又不发热。"""

    def __init__(self):
        self.model, self.lock = None, threading.Lock()

    def detect(self, frame):
        with self.lock:
            if self.model is None:
                from ultralytics import YOLO
                self.model = YOLO(str(YOLO_MODEL), task="detect")
            r = self.model.predict(frame, device="vulkan:0", conf=0.4, verbose=False)[0]
        return [r.names[int(c)] for c in r.boxes.cls.tolist()]


# ---------------------------------------------------------------- 本地视觉大模型（NPU）
def vlm_state():
    """ready 可以用；starting 还没醒；broken 服务还在，但 NPU 里的模型引擎没了（回答到一半被强行断开会这样，重启板子才能恢复）"""
    try:
        with urllib.request.urlopen(VLM_URL + "/health", timeout=3) as r:
            return "ready" if json.load(r).get("ready") else "starting"
    except Exception as e:
        return "broken" if "RemoteDisconnected" in repr(e) else "starting"


def ensure_vlm(wait=180):
    """确保 NPU 大模型服务在运行。服务由 systemd 单独管理（q6a-vlm），本程序只启动、从不停止它。"""
    import subprocess
    if vlm_state() == "ready":
        return True
    subprocess.run(["systemctl", "--user", "start", "--no-block", "q6a-vlm"], check=False)
    for _ in range(wait):
        now = vlm_state()
        if now != "starting":
            return now == "ready"
        st = subprocess.run(["systemctl", "--user", "is-failed", "q6a-vlm"], capture_output=True, text=True).stdout.strip()
        if st == "failed":
            return False
        time.sleep(1)
    return False


NPU_LOCK = threading.Lock()  # NPU 同一时间只处理一个请求（请求重叠会让 NPU 崩溃）。退出程序前也要先拿到它


def _vlm_worker(body, q, cancel):
    """后台线程：持锁把一次请求完整读完。即使前台已经打断，也要等它在 NPU 上正常结束。"""
    with NPU_LOCK:
        if cancel():  # 排队期间就被打断了：不用再发给 NPU
            q.put(("end", None))
            return
        try:
            req = urllib.request.Request(VLM_URL + "/v1/chat/completions", data=json.dumps(body, ensure_ascii=False).encode(),
                                         headers={"Content-Type": "application/json"})
            with urllib.request.urlopen(req, timeout=180) as r:
                for raw in r:
                    if not raw.startswith(b"data:"):
                        continue
                    v = raw[5:].strip()
                    if v == b"[DONE]":
                        break
                    c = json.loads(v)
                    if c.get("error"):
                        raise RuntimeError(str(c["error"]))
                    for ch in c.get("choices", []):
                        piece = ch.get("delta", {}).get("content") or ""
                        if piece:
                            q.put(("text", piece))
            q.put(("end", None))
        except Exception as e:
            q.put(("error", e))


def vlm_chat(messages, max_tokens=120, stream=True, cancel=lambda: False):
    """调用本地 NPU 上的 Qwen3.5-0.8B（OpenAI 兼容接口），逐段产出文字。被打断时只是不再读取，NPU 上的请求会安静地跑完。"""
    import queue
    body = {"model": "qwen3.5-0.8b-q6a-2k", "messages": messages, "max_tokens": max_tokens, "stream": True}
    q = queue.Queue()
    threading.Thread(target=_vlm_worker, args=(body, q, cancel), daemon=True).start()
    while True:
        if cancel():
            return
        try:
            kind, val = q.get(timeout=0.2)
        except queue.Empty:
            continue
        if kind == "end":
            return
        if kind == "error":
            raise val
        yield val


def jpeg_b64(frame, width=1024):
    h, w = frame.shape[:2]
    if w > width:
        frame = cv2.resize(frame, (width, int(h * width / w)))
    ok, jpg = cv2.imencode(".jpg", frame, [cv2.IMWRITE_JPEG_QUALITY, 88])
    return base64.b64encode(jpg.tobytes()).decode()


# ---------------------------------------------------------------- 工具箱
def cpu_temp():
    t = [int(_read(z + "/temp", "0")) / 1000 for z in glob.glob("/sys/class/thermal/thermal_zone*") if "cpu" in _read(z + "/type")]
    return max(t) if t else 0


APPS = {"mirror": "变身魔镜", "studio": "魔法照相馆", "faces": "表情模仿秀", "comic": "四格漫画", "doodle": "涂鸦变变变", "wall": "作品墙", "home": "主页"}


class Toolbox:
    """工具的具体实现。返回给大模型的是一段文字（工具结果）。动作类工具通过 act() 回调驱动界面。"""

    def __init__(self, camera, act):
        self.cam, self.act, self.counter = camera, act, ObjectCounter()

    def describe_objects(self):
        frame = self.cam.latest()
        if frame is None:
            return "摄像头没有画面。"
        names = self.counter.detect(frame)
        if not names:
            return "YOLO 没有检测到认识的物体。"
        c = Counter(COCO_ZH.get(n, n) for n in names)
        return "YOLO 检测到：" + "、".join(f"{n}个{k}" for k, n in c.most_common())

    def look(self, question="你看到了什么？", persona=None):
        """拍一帧交给 NPU 视觉大模型。persona 给了就直接用角色口吻回答（流式）；否则返回客观描述。"""
        frame = self.cam.latest()
        if frame is None:
            yield "我的摄像头好像没有画面。"
            return
        content = [{"type": "image_url", "image_url": {"url": "data:image/jpeg;base64," + jpeg_b64(frame)}},
                   {"type": "text", "text": question}]
        msgs = ([{"role": "system", "content": persona}] if persona else []) + [{"role": "user", "content": content}]
        yield from vlm_chat(msgs, max_tokens=110)

    def open_app(self, app):
        if app not in APPS:
            return f"没有这个应用：{app}"
        self.act("open", app)
        return f"已经打开「{APPS[app]}」。"

    def system_status(self):
        vm = psutil.virtual_memory()
        return (f"CPU 占用 {psutil.cpu_percent(0.3):.0f}%，CPU 温度 {cpu_temp():.0f} 摄氏度，"
                f"内存用了 {(vm.total - vm.available) / 2**30:.1f}GB / {vm.total / 2**30:.1f}GB。"
                "硬件：高通 QCS6490，8 核 CPU，Adreno 643 GPU，Hexagon NPU。")

    def set_emotion(self, emotion="happy"):
        self.act("emotion", emotion)
        return f"已切换表情：{emotion}"

    def dance(self):
        self.act("dance", None)
        return "正在跳舞！"

    # 云端大模型（OpenAI 兼容 function calling）使用的工具说明
    SCHEMAS = [
        {"type": "function", "function": {"name": "look", "description": "用摄像头看一眼，回答关于眼前画面的问题（物体、颜色、文字、人在做什么等）。",
                                          "parameters": {"type": "object", "properties": {"question": {"type": "string", "description": "想问画面的问题"}}, "required": ["question"]}}},
        {"type": "function", "function": {"name": "count_objects", "description": "用 YOLO 目标检测数一数画面里有哪些常见物体、各有几个（人、杯子、手机、椅子、电脑等80类）。",
                                          "parameters": {"type": "object", "properties": {}}}},
        {"type": "function", "function": {"name": "open_app", "description": "打开屏幕上的互动应用。mirror=变身魔镜（猫耳朵、宇航员等贴纸）；studio=魔法照相馆（拍照，把脸放进向日葵、月亮、太空等画面，或让 AI 画进去）；faces=表情模仿秀（表情游戏）；comic=四格漫画（拍照做漫画）；doodle=涂鸦变变变（把手绘变成插画）；wall=作品墙（看保存的照片）；home=回主页。同学想拍照、玩游戏、变身、做漫画时使用。",
                                          "parameters": {"type": "object", "properties": {"app": {"type": "string", "enum": list(APPS)}}, "required": ["app"]}}},
        {"type": "function", "function": {"name": "system_status", "description": "查看自己（开发板）的 CPU、温度、内存等状态。", "parameters": {"type": "object", "properties": {}}}},
        {"type": "function", "function": {"name": "set_emotion", "description": "改变屏幕上种子菌的表情。",
                                          "parameters": {"type": "object", "properties": {"emotion": {"type": "string", "enum": ["happy", "sad", "surprised", "curious", "sleepy", "neutral"]}}, "required": ["emotion"]}}},
        {"type": "function", "function": {"name": "dance", "description": "跳一段舞（屏幕动画）。", "parameters": {"type": "object", "properties": {}}}},
    ]

    def call(self, name, args):
        """云端模式执行工具，返回文字结果。"""
        if name == "look":
            return "".join(self.look(args.get("question", "画面里有什么？请客观描述。")))
        if name == "count_objects":
            return self.describe_objects()
        if name == "open_app":
            return self.open_app(args.get("app", ""))
        if name == "system_status":
            return self.system_status()
        if name == "set_emotion":
            return self.set_emotion(args.get("emotion", "happy"))
        if name == "dance":
            return self.dance()
        return f"没有这个工具：{name}"


# ---------------------------------------------------------------- 本地模式的关键词路由（小模型不会自己调工具）
APP_WORDS = [("mirror", ["魔镜", "变身", "贴纸", "猫耳", "照镜子"]), ("faces", ["表情", "模仿"]), ("comic", ["漫画"]), ("doodle", ["涂鸦", "手绘", "我画的"]),
             ("wall", ["作品墙", "照片墙", "相册", "我的作品", "看照片"]), ("studio", ["照相馆", "拍照", "拍张", "拍个照", "拍一张", "照张相", "合影", "变成向日葵"]),
             ("home", ["回主页", "回到主页", "回首页"])]


def app_route(text):
    """「打开漫画」「我要拍照」→ 应用名"""
    return next((a for a, ws in APP_WORDS if any(w in text for w in ws)), None)


ROUTES = [
    ("time", ["几点", "什么时间", "现在时间", "几号", "星期几", "礼拜几", "日期", "今天是"]),
    ("dance", ["跳舞", "跳个舞", "跳支舞", "扭一扭", "跳一段"]),
    ("status", ["温度", "热不热", "cpu", "内存", "状态", "累不累", "你的配置", "什么芯片"]),
    ("count", ["几个", "多少个", "数一数", "数数", "有哪些东西", "有没有人", "检测一下"]),
    ("look", ["看到", "看看", "看一下", "看一看", "瞧瞧", "这是什么", "这是啥", "我手里", "我拿着", "什么颜色",
              "长什么样", "我在干", "我在做", "画面", "认识这个", "帮我看"]),
]


def route(text):
    t = text.lower()
    if app_route(t) and len(t) < 16:
        return "app"
    for name, keys in ROUTES:
        if any(k in t for k in keys):
            return name
    return None


TEMPLATES = {
    "dance": ["好呀，看我的舞步！", "音乐响起来，种子菌要跳舞啦！", "嘿嘿，跳一段给你看！"],
    "app": ["好呀，跟我来！", "没问题，我们出发！", "这个我最喜欢了，走！"],
}


WEEK = "一二三四五六日"


def now_text():
    n = datetime.now()
    return f"{n.year}年{n.month}月{n.day}日，星期{WEEK[n.weekday()]}，{n.hour}点{n.minute:02d}分"


def template(name):
    return random.choice(TEMPLATES[name])
