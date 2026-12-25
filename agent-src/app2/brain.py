"""种子菌的「大脑」。

本地模式 LocalBrain：NPU 上的 Qwen3.5-0.8B。小模型不会自己调用工具，所以先用关键词路由(tools.route)选工具，
                    再让模型用种子菌的口吻说出来（简单工具直接用模板回答，更快）。
云端模式 CloudBrain：任何 OpenAI 兼容接口（DeepSeek / 通义千问 / Kimi / 智谱 / OpenAI …），
                    大模型自己决定调用哪些工具（function calling），可多轮调用。
两种大脑都逐步产出事件：("text", 文字片段) / ("tool", 工具名) / ("emotion", 表情)
"""
import json
import os
import re
import time
import urllib.error
import urllib.request
from pathlib import Path

import cloud_image
from tools import APPS, app_route, jpeg_b64, now_text, route, template, vlm_chat, vlm_state

CONFIG = Path.home() / "Desktop/agent/config.json"

PERSONA = ("你是「种子菌」，一个住在屏幕里的小机器人，是科创课堂上同学们的好伙伴。"
           "性格：好奇、热情、爱鼓励人，偶尔有点小幽默。用简单易懂的中文回答，像和小学生、初中生聊天。"
           "先直接回答对方的问题，不要每次都打招呼或自我介绍。每次回答不超过3句话，必要时反问一个小问题引导思考。不要使用表情符号和markdown。")

CLOUD_EXTRA = ("你运行在瑞莎 Radxa Dragon Q6A 开发板上（高通 QCS6490），有摄像头、屏幕和喇叭，没有手脚。"
               "你可以使用工具：用摄像头看东西(look)、数物体(count_objects)、打开互动应用(open_app)、查看自己的状态(system_status)、"
               "改变表情(set_emotion)、跳舞(dance)，还能联网搜索(bailian_web_search)。"
               "凡是涉及新闻、天气、比赛、价格、最新事件等实时信息，必须先联网搜索再回答，不能凭记忆编造；"
               "问到画面、身体状态时必须调用对应工具获取真实数据。搜索结果要用自己的话简短总结，只说最重要的一两点。"
               "你的回答会被朗读出来，所以不要用列表、编号和特殊符号。")

DEFAULT_CONFIG = {
    "brain": "local",
    "cloud": {"base_url": "https://dashscope.aliyuncs.com/compatible-mode/v1", "api_key": "", "model": "qwen-plus",
              "vision_model": "qwen3-vl-plus", "image_model": "wan2.7-image", "tts_model": "cosyvoice-v2", "tts_voice": "longxiaochun_v2"},
    "ai_photos": False,  # 老师开关：打开后，每次点「同意」，照片才会发到云端画图
    "ai_daily_limit": 300,  # 每天最多画多少张（wan2.7-image 约 0.2 元一张），防止活动时超支
    "booth_mode": False,  # 摊位模式：没人时自动回主页，退出和设置要老师验证，作品 30 分钟后自动删除
    "persona": PERSONA,
    "wake_words": ["种子菌", "种子君", "种子军", "种子俊", "中子菌", "钟子军", "钟子菌", "种子军儿", "种子菌儿", "肿子菌"],
    "awake_seconds": 20,
    "history_turns": 3,
    "mcp_servers": [
        {"name": "联网搜索", "url": "https://dashscope.aliyuncs.com/api/v1/mcps/WebSearch/mcp", "auth": "cloud_key"},
    ],
}

def load_config():
    cfg = json.loads(json.dumps(DEFAULT_CONFIG))
    if CONFIG.exists():
        try:
            user = json.loads(CONFIG.read_text(encoding="utf-8"))
            cfg.update({k: v for k, v in user.items() if k != "cloud"})
            cfg["cloud"].update(user.get("cloud", {}))
        except Exception as e:
            print("config.json 读取失败，使用默认配置：", e)
    return cfg


def save_config(cfg):
    """先写新文件，再整个替换：写到一半断电，原来的设置和密钥也不会丢"""
    new = CONFIG.with_name("config.json.new")
    with os.fdopen(os.open(new, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600), "w", encoding="utf-8") as f:  # 0600：里面有 API key
        json.dump(cfg, f, ensure_ascii=False, indent=2)
        f.flush()
        os.fsync(f.fileno())
    os.replace(new, CONFIG)


def guess_emotion(text):
    if re.search(r"哈哈|太棒|真棒|好呀|开心|厉害|好玩|嘿嘿|耶", text):
        return "happy"
    if re.search(r"哇|竟然|居然|天哪|没想到", text):
        return "surprised"
    if re.search(r"抱歉|难过|可惜|对不起|伤心", text):
        return "sad"
    if text.rstrip().endswith(("？", "?")):
        return "curious"
    return None


class LocalBrain:
    name = "本地 · NPU Qwen3.5-0.8B"

    def __init__(self, cfg, toolbox, rescue=None):
        self.cfg, self.tb, self.rescue = cfg, toolbox, rescue
        self.history = []

    def _asleep(self, text, cancel):
        """NPU 里的大脑没醒：填过密钥就先用云端顶上，没有就老实说"""
        if self.rescue:
            yield ("tool", "本地大脑还没醒，这次用云端")
            yield from self.rescue.respond(text, cancel)
        else:
            yield ("text", "我的本地大脑还没醒，先点右边的小卡片玩一玩吧！")

    def respond(self, text, cancel):
        persona = self.cfg["persona"]
        tool = route(text)
        reply = ""
        if tool in ("look", None) and vlm_state() != "ready":
            yield from self._asleep(text, cancel)
            return
        if tool == "time":
            yield ("tool", "看时钟")
            reply = f"现在是{now_text()}。"
            yield ("text", reply)
        elif tool == "dance":
            yield ("tool", "跳舞")
            self.tb.dance()
            reply = template("dance")
            yield ("text", reply)
        elif tool == "app":
            app = app_route(text)
            yield ("tool", f"打开{APPS[app]}")
            reply = template("app")
            yield ("text", reply)
            self.tb.open_app(app)
        elif tool == "status":
            yield ("tool", "系统状态")
            reply = "报告！" + self.tb.system_status().split("硬件")[0] + "我状态很好，随时可以陪你做实验！"
            yield ("text", reply)
        elif tool == "count":
            yield ("tool", "数一数（YOLO）")
            res = self.tb.describe_objects()
            reply = ("让我数一数。我看到了" + res.split("：", 1)[1] + "。") if "：" in res else res
            yield ("text", reply)
        elif tool == "look":
            yield ("tool", "看一看（NPU 视觉模型）")
            q = text + "（请用简短的中文回答，不超过3句话）"
            for piece in self.tb.look(q, persona=persona):
                if cancel():
                    return
                reply += piece
                yield ("text", piece)
        else:
            msgs = [{"role": "system", "content": persona + f"现在是{now_text()}。"}]
            for u, a in self.history[-self.cfg["history_turns"]:]:
                msgs += [{"role": "user", "content": u}, {"role": "assistant", "content": a}]
            msgs.append({"role": "user", "content": text})
            for piece in vlm_chat(msgs, max_tokens=120, cancel=cancel):
                reply += piece
                yield ("text", piece)
        e = guess_emotion(reply)
        if e:
            yield ("emotion", e)
        if reply:
            self.history.append((text, reply))
            self.history = self.history[-8:]


TOOL_LABELS = {"draw_picture": "画画", "look": "看一看", "count_objects": "数一数", "open_app": "打开互动应用",
               "system_status": "系统状态", "set_emotion": "换表情", "dance": "跳舞"}
FAST_LOCAL = ("time", "dance", "app", "status", "count")  # 这些问题本地工具秒答且准确，不必上云
DRAW_RE = re.compile(r"(帮我|给我|请你?|你能|能不能|可以)?画(一|个|张|幅|只|朵|条|座|出|画)|画画")
DRAW_SCHEMA = {"type": "function", "function": {
    "name": "draw_picture",
    "description": "根据描述用 AI 画一张图并显示在屏幕上（约10秒）。适合同学想看某个想法、发明、场景长什么样时使用。",
    "parameters": {"type": "object", "properties": {
        "prompt": {"type": "string", "description": "画面的详细中文描述，包括主体、场景、风格（默认明亮的儿童绘本风格）"}},
        "required": ["prompt"]}}}
NEEDS_LLM = re.compile(r"天气|气温|下雨|新闻|热搜|最新|比赛|比分|股|价格|多少钱|搜|查一下|查查|地震|台风|世界|国家|中国|地球|宇宙|为什么|怎么|如何|历史")
NO_PAPER = "今天的画纸用完啦，明天再来吧。"
OFFLINE_SECONDS = 60  # 云端失败后，这段时间内直接用本地，不再每次等超时


class CloudBrain:
    def __init__(self, cfg, toolbox):
        self.cfg, self.tb = cfg, toolbox
        self.history = []
        c = cfg["cloud"]
        self.base = c["base_url"].rstrip("/")
        self.url = self.base + "/chat/completions"
        self.key, self.model = c["api_key"], c["model"]
        self.vision_model = c.get("vision_model") or ""
        self.image_model = (c.get("image_model") or "") if "dashscope" in self.base else ""  # 画图接口是百炼专用的
        self.name = f"云端 · {self.model}"
        self.local = LocalBrain(cfg, toolbox)  # 断网/接口出错时的备用大脑
        self.hub = None
        self.offline_until = 0.0

    # ---------- 网络请求
    def _post(self, body, timeout=12):
        req = urllib.request.Request(self.url, data=json.dumps(body, ensure_ascii=False).encode(),
                                     headers={"Content-Type": "application/json", "Authorization": f"Bearer {self.key}"})
        return urllib.request.urlopen(req, timeout=timeout)

    def _stream(self, messages, tools=None, model=None, max_tokens=400):
        body = {"model": model or self.model, "messages": messages, "stream": True, "max_tokens": max_tokens}
        if tools:
            body["tools"] = tools
        with self._post(body) as r:
            for raw in r:
                if not raw.startswith(b"data:"):
                    continue
                v = raw[5:].strip()
                if v == b"[DONE]":
                    return
                yield json.loads(v)

    def _text_stream(self, messages, cancel, **kw):
        for chunk in self._stream(messages, **kw):
            if cancel():
                return
            for ch in chunk.get("choices", []):
                piece = (ch.get("delta") or {}).get("content")
                if piece:
                    yield piece

    def _tools(self):
        if self.hub is None:
            from mcp import MCPHub
            self.hub = MCPHub(self.cfg.get("mcp_servers"), self.key)
            print(f"[mcp] 已接入工具：{list(self.hub.route)}", flush=True)
        return self.tb.SCHEMAS + ([DRAW_SCHEMA] if self.image_model else []) + self.hub.schemas

    # ---------- 云端看图
    def _vision_msgs(self, question, persona):
        frame = self.tb.cam.latest()
        if frame is None:
            return None
        if self.cfg.get("booth_mode"):  # 摆摊时镜头前是陌生人：人脸先打码，再发到云端
            from vision import hide_faces
            frame = hide_faces(frame)
            question += "（人脸打了马赛克是为了保护隐私，不用提这件事。）"
        self.tb.act("seen", frame)
        content = [{"type": "image_url", "image_url": {"url": "data:image/jpeg;base64," + jpeg_b64(frame, 768)}},
                   {"type": "text", "text": question}]
        return ([{"role": "system", "content": persona}] if persona else []) + [{"role": "user", "content": content}]

    def cloud_look(self, question, cancel, persona=None):
        msgs = self._vision_msgs(question, persona)
        if msgs is None:
            yield "我的摄像头好像没有画面。"
            return
        yield from self._text_stream(msgs, cancel, model=self.vision_model, max_tokens=200)

    # ---------- 云端画画
    def draw(self, prompt, cancel=lambda: False):
        if cloud_image.left_today(self.cfg) <= 0:
            raise RuntimeError(NO_PAPER)
        img, _ = cloud_image.generate(self.key, self.image_model, prompt + "。画面里没有文字。", size="1280*720")
        cloud_image.used_today(1)
        if cancel():
            return False
        self.tb.act("picture", img)
        return True

    # ---------- 一问一答（编漫画、改写提示词用），不进入对话记录
    def once(self, prompt, max_tokens=700):
        body = {"model": self.model, "messages": [{"role": "user", "content": prompt}], "max_tokens": max_tokens, "temperature": 1.1}
        with self._post(body, timeout=25) as r:
            return json.load(r)["choices"][0]["message"]["content"]

    def call_tool(self, name, args, cancel):
        if name == "draw_picture":
            try:
                f = self.draw(args.get("prompt", ""), cancel)
                return "画好了，图片已经显示在屏幕上。" if f else "画图被取消了。"
            except Exception as e:
                return f"画图失败：{e}"
        if name == "look" and self.vision_model:
            try:
                return "".join(self.cloud_look(args.get("question", "画面里有什么？请客观描述。"), cancel))
            except Exception as e:
                print(f"[vision-fallback] {e!r}", flush=True)
        if self.hub and self.hub.has(name):
            return self.hub.call(name, args)
        return self.tb.call(name, args)

    # ---------- 对话
    def respond(self, text, cancel):
        if time.monotonic() < self.offline_until:
            yield from self.local.respond(text, cancel)
            return
        said = False
        try:
            for ev in self._respond(text, cancel):
                said = said or ev[0] == "text"
                yield ev
        except Exception as e:
            if said:  # 已经说了一半，不再切换
                raise
            print(f"[cloud-fallback] {e!r}", flush=True)
            if not isinstance(e, urllib.error.HTTPError):  # 真断网/超时才暂时停用云端；接口报错下次照常重试
                self.offline_until = time.monotonic() + OFFLINE_SECONDS
            yield ("tool", "云端连不上，改用本地大脑")
            yield from self.local.respond(text, cancel)

    def _respond(self, text, cancel):
        persona = self.cfg["persona"]
        tool = None if NEEDS_LLM.search(text) else route(text)
        if tool in FAST_LOCAL:
            yield from self.local.respond(text, cancel)
            return
        reply = ""
        if self.image_model and DRAW_RE.search(text):
            prompt = re.sub(r"^.*?(帮我|给我|请你?|你能|能不能|可以)?画", "", text, count=1).strip("，。！？,.!? ") or text
            yield ("tool", f"画画：{prompt}")
            if cloud_image.left_today(self.cfg) <= 0:
                yield ("text", NO_PAPER)
                return
            first = "好呀，我来画，等我十秒左右哦！"
            yield ("text", first)
            try:
                if not self.draw(prompt + "，明亮温暖的儿童绘本风格", cancel):
                    return
                yield ("emotion", "happy")
                reply = first + "画好啦！你看看像不像你想的那样？"
                yield ("text", "画好啦！你看看像不像你想的那样？")
            except Exception as e:
                print(f"[draw-error] {e!r}", flush=True)
                reply = first + "哎呀，这次没画出来，换个说法再试试吧。"
                yield ("text", "哎呀，这次没画出来，换个说法再试试吧。")
            self.history.append((text, reply))
            return
        if tool == "look" and self.vision_model:
            yield ("tool", "看一看")
            try:
                for piece in self.cloud_look(text + "（请用简短的中文回答，不超过3句话）", cancel, persona=persona):
                    reply += piece
                    yield ("text", piece)
            except Exception as e:
                if reply or not isinstance(e, urllib.error.HTTPError):
                    raise
                print(f"[vision-fallback] {e!r}", flush=True)  # 视觉模型不可用：只这一项退回本地
                yield from self.local.respond(text, cancel)
                return
        else:
            sys_prompt = persona + CLOUD_EXTRA + f"现在是{now_text()}。"
            msgs = [{"role": "system", "content": sys_prompt}]
            for u, a in self.history[-self.cfg["history_turns"]:]:
                msgs += [{"role": "user", "content": u}, {"role": "assistant", "content": a}]
            msgs.append({"role": "user", "content": text})
            tools = self._tools()
            for _round in range(4):  # 最多连续调用 4 轮工具
                calls, content = {}, ""
                for chunk in self._stream(msgs, tools=tools):
                    if cancel():
                        return
                    for ch in chunk.get("choices", []):
                        d = ch.get("delta", {}) or {}
                        if d.get("content"):
                            content += d["content"]
                            reply += d["content"]
                            yield ("text", d["content"])
                        for tc in d.get("tool_calls") or []:
                            c = calls.setdefault(tc.get("index", 0), {"id": "", "name": "", "args": ""})
                            c["id"] = tc.get("id") or c["id"]
                            f = tc.get("function") or {}
                            if f.get("name") and not c["name"]:  # 有的服务商每个分片都重复函数名
                                c["name"] = f["name"]
                            c["args"] += f.get("arguments") or ""
                if not calls:
                    break
                msgs.append({"role": "assistant", "content": content or "",
                             "tool_calls": [{"id": c["id"], "type": "function", "function": {"name": c["name"], "arguments": c["args"] or "{}"}}
                                            for c in calls.values()]})
                for c in calls.values():
                    label = TOOL_LABELS.get(c["name"]) or (self.hub.labels.get(c["name"]) if self.hub else None) or c["name"]
                    try:
                        args = json.loads(c["args"] or "{}")
                    except json.JSONDecodeError:
                        args = {}
                    q = args.get("query") or args.get("question")
                    yield ("tool", f"{label}：{q}" if q else label)
                    result = self.call_tool(c["name"], args, cancel)
                    msgs.append({"role": "tool", "tool_call_id": c["id"], "content": result})
        if reply:
            self.history.append((text, reply))
            self.history = self.history[-8:]
            e = guess_emotion(reply)
            if e:
                yield ("emotion", e)


def make_brain(cfg, toolbox):
    cloud = CloudBrain(cfg, toolbox) if cfg["cloud"].get("api_key") else None
    return cloud if cloud and cfg.get("brain") == "cloud" else LocalBrain(cfg, toolbox, cloud)
