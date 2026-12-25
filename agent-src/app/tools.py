"""种子菌的「眼睛」和「工具箱」。

眼睛：摄像头 + YOLO26（GPU, NCNN Vulkan）持续检测，用于找人（眼神跟随）和数东西。
工具：看一看(NPU 视觉大模型) / 数一数(YOLO) / 拍照 / 系统状态 / 做表情 / 跳舞
每个工具都有给云端大模型用的说明(TOOL_SCHEMAS)，本地模式则用关键词路由(route)来决定用哪个工具。
"""
import base64
import glob
import json
import os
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
AGENT = HOME / "Desktop/agent"
PHOTOS = AGENT / "photos"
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


def open_camera():
    """第一个真正的摄像头（跳过高通 iris 编解码节点）。"""
    for p in sorted(glob.glob("/sys/class/video4linux/video*"), key=lambda s: int(s.rsplit("video", 1)[1])):
        name = _read(p + "/name")
        if not name or "iris" in name.lower():
            continue
        cap = cv2.VideoCapture("/dev/" + os.path.basename(p), cv2.CAP_V4L2)
        if not cap.isOpened():
            cap.release()
            continue
        cap.set(cv2.CAP_PROP_FOURCC, cv2.VideoWriter_fourcc(*"MJPG"))
        cap.set(cv2.CAP_PROP_FRAME_WIDTH, 1280)
        cap.set(cv2.CAP_PROP_FRAME_HEIGHT, 720)
        cap.set(cv2.CAP_PROP_BUFFERSIZE, 1)
        ok, _ = cap.read()
        if ok:
            return cap, name
        cap.release()
    return None, None


class Eyes(threading.Thread):
    """摄像头 + YOLO（GPU）。dets: [(x1,y1,x2,y2,英文类名,置信度)]"""

    def __init__(self):
        super().__init__(daemon=True)
        self.lock = threading.Lock()
        self.frame, self.dets, self.det_time = None, [], 0.0
        self.cam_name = None
        self.model = None
        self.status = "摄像头启动中"
        self.running = True

    def latest(self):
        with self.lock:
            return (None if self.frame is None else self.frame.copy()), list(self.dets)

    def run(self):
        cap = None
        try:
            from ultralytics import YOLO
            self.model = YOLO(str(YOLO_MODEL), task="detect")
        except Exception as e:
            self.status = f"YOLO 加载失败: {e}"
        last_det = 0.0
        while self.running:
            if cap is None:
                cap, self.cam_name = open_camera()
                if cap is None:
                    self.status = "没有找到摄像头"
                    time.sleep(2)
                    continue
                self.status = "正常"
            ok, f = cap.read()
            if not ok:
                cap.release()
                cap = None
                continue
            with self.lock:
                self.frame = f
            if self.model is not None and time.time() - last_det > 0.25:  # 约 4 次/秒，够眼神跟随
                last_det = time.time()
                try:
                    r = self.model.predict(f, device="vulkan:0", conf=0.4, verbose=False)[0]
                    d = [(*map(int, b), r.names[int(c)], float(s)) for b, c, s in
                         zip(r.boxes.xyxy.tolist(), r.boxes.cls.tolist(), r.boxes.conf.tolist())]
                    with self.lock:
                        self.dets, self.det_time = d, time.time()
                except Exception as e:
                    self.status = f"检测出错: {type(e).__name__}"

    def main_person(self):
        """最大的人 → 归一化坐标 (x, y)，用于眼神跟随；没有人返回 None"""
        frame, dets = self.latest()
        if frame is None:
            return None
        ps = [d for d in dets if d[4] == "person"]
        if not ps:
            return None
        x1, y1, x2, y2 = max(ps, key=lambda d: (d[2] - d[0]) * (d[3] - d[1]))[:4]
        h, w = frame.shape[:2]
        cx, cy = (x1 + x2) / 2 / w, (y1 + y1 + (y2 - y1) * 0.35) / 2 / h  # 看向脸部附近
        return (0.5 - cx) * 2, (cy - 0.5) * 2  # 镜像：人在画面右边 → 机器人往它自己的左边看


# ---------------------------------------------------------------- 本地视觉大模型（NPU）
def vlm_ready():
    try:
        with urllib.request.urlopen(VLM_URL + "/health", timeout=3) as r:
            return json.load(r).get("ready", False)
    except Exception:
        return False


def ensure_vlm(log=print, wait=180):
    """确保 NPU 大模型服务在运行。服务由 systemd 单独管理（q6a-vlm），本程序只启动、从不停止它。"""
    import subprocess
    if vlm_ready():
        return True
    subprocess.run(["systemctl", "--user", "start", "--no-block", "q6a-vlm"], check=False)
    for _ in range(wait):
        if vlm_ready():
            return True
        st = subprocess.run(["systemctl", "--user", "is-failed", "q6a-vlm"], capture_output=True, text=True).stdout.strip()
        if st == "failed":
            return False
        time.sleep(1)
    return False


NPU_LOCK = threading.Lock()  # NPU 同一时间只处理一个请求（请求重叠会让 NPU 崩溃）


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


class Toolbox:
    """工具的具体实现。返回给大模型的是一段文字（工具结果）。动作类工具通过 act() 回调驱动屏幕形象。"""

    def __init__(self, eyes, act):
        self.eyes, self.act = eyes, act

    def describe_objects(self):
        frame, dets = self.eyes.latest()
        if frame is None:
            return "摄像头没有画面。"
        if not dets:
            return "YOLO 没有检测到认识的物体。"
        c = Counter(COCO_ZH.get(d[4], d[4]) for d in dets)
        return "YOLO 检测到：" + "、".join(f"{n}个{k}" for k, n in c.most_common())

    def look(self, question="你看到了什么？", persona=None):
        """拍一帧交给 NPU 视觉大模型。persona 给了就直接用角色口吻回答（流式）；否则返回客观描述。"""
        frame, _ = self.eyes.latest()
        if frame is None:
            yield "我的摄像头好像没有画面。"
            return
        self.act("photo_preview", frame)
        content = [{"type": "image_url", "image_url": {"url": "data:image/jpeg;base64," + jpeg_b64(frame)}},
                   {"type": "text", "text": question}]
        msgs = ([{"role": "system", "content": persona}] if persona else []) + [{"role": "user", "content": content}]
        yield from vlm_chat(msgs, max_tokens=110)

    def take_photo(self):
        frame, _ = self.eyes.latest()
        if frame is None:
            return "拍照失败：摄像头没有画面。"
        PHOTOS.mkdir(parents=True, exist_ok=True)
        f = PHOTOS / f"seed_{datetime.now():%Y%m%d_%H%M%S}.jpg"
        cv2.imwrite(str(f), frame)
        self.act("photo", str(f))
        return f"照片已保存：{f.name}"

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
        {"type": "function", "function": {"name": "take_photo", "description": "拍一张照片并保存、显示在屏幕上。", "parameters": {"type": "object", "properties": {}}}},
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
        if name == "take_photo":
            return self.take_photo()
        if name == "system_status":
            return self.system_status()
        if name == "set_emotion":
            return self.set_emotion(args.get("emotion", "happy"))
        if name == "dance":
            return self.dance()
        return f"没有这个工具：{name}"


# ---------------------------------------------------------------- 本地模式的关键词路由（小模型不会自己调工具）
ROUTES = [
    ("time", ["几点", "什么时间", "现在时间", "几号", "星期几", "礼拜几", "日期", "今天是"]),
    ("dance", ["跳舞", "跳个舞", "跳支舞", "扭一扭", "跳一段"]),
    ("photo", ["拍照", "拍张", "拍个照", "拍一张", "照张相"]),
    ("status", ["温度", "热不热", "cpu", "内存", "状态", "累不累", "你的配置", "什么芯片"]),
    ("count", ["几个", "多少个", "数一数", "数数", "有哪些东西", "有没有人", "检测一下"]),
    ("look", ["看到", "看看", "看一下", "看一看", "瞧瞧", "这是什么", "这是啥", "我手里", "我拿着", "什么颜色",
              "长什么样", "我在干", "我在做", "画面", "认识这个", "帮我看"]),
]


def route(text):
    t = text.lower()
    for name, keys in ROUTES:
        if any(k in t for k in keys):
            return name
    return None


TEMPLATES = {
    "dance": ["好呀，看我的舞步！", "音乐响起来，种子菌要跳舞啦！", "嘿嘿，跳一段给你看！"],
    "photo": ["咔嚓！照片拍好啦，已经保存了。", "好的，笑一个！咔嚓，拍好了！"],
}


WEEK = "一二三四五六日"


def now_text():
    n = datetime.now()
    return f"{n.year}年{n.month}月{n.day}日，星期{WEEK[n.weekday()]}，{n.hour}点{n.minute:02d}分"


def template(name):
    return random.choice(TEMPLATES[name])
