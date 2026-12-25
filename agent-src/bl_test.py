import sys, os, json, time, urllib.request
sys.path.insert(0, os.path.expanduser("~/Desktop/agent/app"))
import brain
KEY = brain.load_config()["cloud"]["api_key"]
OUT = os.path.expanduser("~/Desktop/agent/bltest"); os.makedirs(OUT, exist_ok=True)
TEXT = "大家好，我是种子菌！今天我们用Arduino和超声波传感器做一个smart小车，准备好了吗？"

def tts():
    import dashscope
    from dashscope.audio.tts_v2 import SpeechSynthesizer, AudioFormat
    dashscope.api_key = KEY
    for model, voice in [("cosyvoice-v2", "longxiaochun_v2"), ("cosyvoice-v2", "longhua_v2"), ("cosyvoice-v2", "longwan_v2"),
                         ("cosyvoice-v2", "longcheng_v2"), ("cosyvoice-v3-flash", "longanyang"), ("cosyvoice-v3-plus", "longanhuan")]:
        try:
            t = time.time()
            s = SpeechSynthesizer(model=model, voice=voice, format=AudioFormat.WAV_22050HZ_MONO_16BIT)
            a = s.call(TEXT)
            if not a:
                print(model, voice, "EMPTY", s.get_last_request_id()); continue
            f = f"{OUT}/tts_{model}_{voice}.wav"; open(f, "wb").write(a)
            print(model, voice, "OK", len(a), f"首包 {s.get_first_package_delay()}ms 总 {time.time()-t:.1f}s")
        except Exception as e:
            print(model, voice, "ERR", repr(e)[:200])

def t2i():
    H = {"Authorization": "Bearer " + KEY, "Content-Type": "application/json", "X-DashScope-Async": "enable"}
    prompt = "一辆会飞的自行车，带着螺旋桨和彩色翅膀，飞过学校操场，儿童绘本风格，明亮温暖"
    for model in ["wan2.2-t2i-flash", "wanx2.1-t2i-turbo", "qwen-image"]:
        try:
            t = time.time()
            body = {"model": model, "input": {"prompt": prompt}, "parameters": {"size": "1024*1024", "n": 1}}
            r = json.load(urllib.request.urlopen(urllib.request.Request(
                "https://dashscope.aliyuncs.com/api/v1/services/aigc/text2image/image-synthesis",
                data=json.dumps(body, ensure_ascii=False).encode(), headers=H), timeout=20))
            tid = r["output"]["task_id"]
            while True:
                time.sleep(2)
                st = json.load(urllib.request.urlopen(urllib.request.Request(
                    f"https://dashscope.aliyuncs.com/api/v1/tasks/{tid}", headers={"Authorization": "Bearer " + KEY}), timeout=20))
                s = st["output"]["task_status"]
                if s in ("SUCCEEDED", "FAILED", "CANCELED", "UNKNOWN"):
                    break
            if s != "SUCCEEDED":
                print(model, s, json.dumps(st["output"], ensure_ascii=False)[:200]); continue
            url = st["output"]["results"][0]["url"]
            f = f"{OUT}/t2i_{model}.png"; urllib.request.urlretrieve(url, f)
            print(model, "OK", f"{time.time()-t:.1f}s", os.path.getsize(f))
        except Exception as e:
            print(model, "ERR", repr(e)[:150], getattr(e, "read", lambda: b"")()[:200])

{"tts": tts, "t2i": t2i}[sys.argv[1]]()
