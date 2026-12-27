"""云端画图：文生图 / 图生图（阿里云百炼，同步接口）。

照片以 base64 直接放在请求里，不会先上传到公开网址；返回的图片链接 24 小时后失效，所以立刻下载到本地。
"""
import base64
import json
import threading
import time
import urllib.error
import urllib.request
from pathlib import Path

import cv2
import numpy as np

API = "https://dashscope.aliyuncs.com/api/v1/services/aigc/multimodal-generation/generation"


COUNT = Path.home() / "Desktop/agent/cache/ai_count.json"
_LOCK = threading.Lock()


def used_today(add=0):
    """今天画了几张。照片、涂鸦、聊天里「帮我画」都算在一起。add=1 表示刚用掉一张"""
    with _LOCK:
        day, n = time.strftime("%Y%m%d"), 0
        try:
            d = json.loads(COUNT.read_text())
            n = d["n"] if d["day"] == day else 0
        except (OSError, ValueError, KeyError):
            pass
        if add:
            n += add
            COUNT.parent.mkdir(parents=True, exist_ok=True)
            COUNT.write_text(json.dumps({"day": day, "n": n}))
        return n


def left_today(cfg):
    """今天还能画几张（费用上限，在设置里改）"""
    return max(0, int(cfg.get("ai_daily_limit", 300)) - used_today())


class Blocked(RuntimeError):
    """内容审核没有通过"""


def to_data_url(img, long_side=1280, quality=92):
    """BGR 图片 → data:image/jpeg;base64,…（长边缩到 long_side 以内）"""
    h, w = img.shape[:2]
    k = min(1.0, long_side / max(h, w))
    if k < 1:
        img = cv2.resize(img, (round(w * k), round(h * k)), interpolation=cv2.INTER_AREA)
    ok, buf = cv2.imencode(".jpg", img, [cv2.IMWRITE_JPEG_QUALITY, quality])
    return "data:image/jpeg;base64," + base64.b64encode(buf.tobytes()).decode()


def size_like(img, area=1280 * 860):
    """跟原图一样的宽高比，这样画出来的构图才对得上（接口要求总像素在 768*768 和 2048*2048 之间，宽高比在 1:8 和 8:1 之间）"""
    h, w = img.shape[:2]
    r = min(8.0, max(0.125, w / h))
    return f"{round((area * r) ** 0.5 / 8) * 8}*{round((area / r) ** 0.5 / 8) * 8}"


def look(cloud, img, question, timeout=12):
    """请云端的视觉模型看一眼图片，返回它说的话。cloud 是设置里的 cloud 那一段"""
    body = {"model": cloud.get("vision_model") or "qwen3-vl-plus", "max_tokens": 500, "temperature": 0.1, "messages": [{"role": "user", "content": [
        {"type": "image_url", "image_url": {"url": to_data_url(img)}}, {"type": "text", "text": question}]}]}
    req = urllib.request.Request(cloud["base_url"].rstrip("/") + "/chat/completions", data=json.dumps(body, ensure_ascii=False).encode(),
                                 headers={"Content-Type": "application/json", "Authorization": "Bearer " + cloud["api_key"]})
    with urllib.request.urlopen(req, timeout=timeout) as r:
        return json.load(r)["choices"][0]["message"]["content"]


def generate(key, model, prompt, images=(), size="1280*720", negative="", extend=False, timeout=180):
    """images: BGR 数组列表（0～3 张）。返回 (BGR 图片, 用时秒数)。"""
    content = [{"image": to_data_url(i)} for i in images] + [{"text": prompt}]
    par = {"n": 1, "watermark": False, "prompt_extend": extend, "size": size}
    if negative:
        par["negative_prompt"] = negative
    body = {"model": model, "input": {"messages": [{"role": "user", "content": content}]}, "parameters": par}
    req = urllib.request.Request(API, data=json.dumps(body, ensure_ascii=False).encode(),
                                 headers={"Content-Type": "application/json", "Authorization": "Bearer " + key})
    t0 = time.monotonic()
    for attempt in range(4):
        try:
            with urllib.request.urlopen(req, timeout=timeout) as r:
                d = json.load(r)
            break
        except urllib.error.HTTPError as e:
            msg = e.read().decode("utf-8", "replace")
            if "DataInspection" in msg or "IPInfringement" in msg:
                raise Blocked(msg[:200]) from None
            if e.code == 429 and attempt < 3:  # 同时画的人太多，等一等再排队（被拒绝的请求不收费）
                time.sleep(3 + 3 * attempt)
                continue
            raise RuntimeError(f"HTTP {e.code}: {msg[:300]}") from None
    parts = d["output"]["choices"][0]["message"]["content"]
    url = next(p["image"] for p in parts if p.get("image"))
    with urllib.request.urlopen(url, timeout=60) as r:
        img = cv2.imdecode(np.frombuffer(r.read(), np.uint8), cv2.IMREAD_COLOR)
    if img is None:
        raise RuntimeError("返回的图片打不开")
    return img, time.monotonic() - t0
