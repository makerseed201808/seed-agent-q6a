"""种子菌的「耳朵」和「嘴巴」。

耳朵：麦克风(arecord→PipeWire) → Silero VAD(判断有没有人说话) → SenseVoice 语音识别(中英粤日韩, 还能听出情绪)
嘴巴：云端模式用阿里云 CosyVoice；离线/失败时用 Matcha 中英文语音合成(sherpa-onnx，CPU)。→ pw-play 播放(HDMI 显示器喇叭)
      互动页面里的固定台词合成一次就存到 cache/tts/，以后秒播，断网也有同样的声音。
音效：快门、倒数、成功这些声音用代码算出来，不用素材文件。
"""
import hashlib
import queue
import re
import subprocess
import tempfile
import threading
import time
import wave
from pathlib import Path

import numpy as np
import sherpa_onnx

HOME = Path.home()
AGENT = HOME / "Desktop/agent"
SV = AGENT / "models/sensevoice"
VAD_MODEL = AGENT / "models/silero_vad.onnx"
TTS_DIR = HOME / "Desktop/tts/voices/matcha-zh_en"
CACHE = AGENT / "cache/tts"
EN_LEXICON = AGENT / "models/lexicon-en.txt"  # 英文单词音标缓存（自动增长）
SR = 16000

# 预先放一些常见英文词，避免说话时临时重载语音模型
SEED_EN_WORDS = """
hello hi ok yes no AI robot Radxa Dragon Q6A YOLO NPU GPU CPU LED USB WiFi Python Arduino micro bit Scratch
Linux Ubuntu camera laptop phone mouse keyboard tv cup bottle book chair person cat dog car bus apple banana
orange pizza cake clock scissors remote vase umbrella backpack teddy bear bicycle motorcycle airplane train
truck boat bird horse sheep cow elephant zebra giraffe sink bed couch toilet oven microwave refrigerator
""".split()


# ---------------------------------------------------------------- 耳朵
class Ears:
    def __init__(self):
        self.rec = sherpa_onnx.OfflineRecognizer.from_sense_voice(
            model=str(SV / "model.int8.onnx"), tokens=str(SV / "tokens.txt"),
            num_threads=4, use_itn=True, language="auto")
        cfg = sherpa_onnx.VadModelConfig()
        cfg.silero_vad.model = str(VAD_MODEL)
        cfg.silero_vad.threshold = 0.5
        cfg.silero_vad.min_silence_duration = 0.6
        cfg.silero_vad.min_speech_duration = 0.25
        cfg.silero_vad.max_speech_duration = 15
        cfg.sample_rate = SR
        self.vad_cfg = cfg
        self.vad = sherpa_onnx.VoiceActivityDetector(cfg, buffer_size_in_seconds=30)

    def transcribe(self, samples):
        """samples: float32 16k → (文字, 情绪, 语种)"""
        st = self.rec.create_stream()
        st.accept_waveform(SR, samples)
        self.rec.decode_stream(st)
        r = st.result
        return r.text.strip(), getattr(r, "emotion", ""), getattr(r, "lang", "")


class Microphone(threading.Thread):
    """持续读麦克风。两种模式：
    - 按住说话(ptt)：按下开始录，松开后整段识别
    - 免提(handsfree)：VAD 自动切出每一句话
    说话(播放)期间不收音，避免听到自己。"""

    def __init__(self, ears, on_speech, on_level=None):
        super().__init__(daemon=True)
        self.ears, self.on_speech, self.on_level = ears, on_speech, on_level
        self.mode = "off"  # off / ptt / handsfree
        self.ptt_buf = None
        self.muted = False
        self.running = True

    def ptt_start(self):
        self.ptt_buf = []

    def ptt_stop(self):
        buf, self.ptt_buf = self.ptt_buf, None
        if buf:
            audio = np.concatenate(buf)
            if len(audio) > SR * 0.4:
                threading.Thread(target=self.on_speech, args=(audio, True), daemon=True).start()
                return True
        return False

    def run(self):
        n = 512
        while self.running:
            proc = subprocess.Popen(["arecord", "-q", "-D", "default", "-f", "S16_LE", "-r", str(SR), "-c", "1", "-t", "raw"],
                                    stdout=subprocess.PIPE, stderr=subprocess.DEVNULL)
            try:
                while self.running:
                    raw = proc.stdout.read(n * 2)
                    if not raw or len(raw) < n * 2:
                        break
                    x = np.frombuffer(raw, np.int16).astype(np.float32) / 32768
                    if self.on_level:
                        self.on_level(float(np.sqrt(np.mean(x * x))))
                    if self.ptt_buf is not None:
                        self.ptt_buf.append(x)
                        continue
                    if self.mode != "handsfree" or self.muted:
                        if not self.ears.vad.empty() or self.ears.vad.is_speech_detected():
                            self.ears.vad.reset()
                        continue
                    self.ears.vad.accept_waveform(x)
                    while not self.ears.vad.empty():
                        seg = np.array(self.ears.vad.front.samples, np.float32)
                        self.ears.vad.pop()
                        threading.Thread(target=self.on_speech, args=(seg, False), daemon=True).start()
            finally:
                proc.kill()
            time.sleep(1)


# ---------------------------------------------------------------- 嘴巴
def _english_words(text):
    return set(re.findall(r"[A-Za-z]+(?:'[A-Za-z]+)?", text))


class Mouth:
    """Matcha 中英文 TTS。中文用模型自带词典；英文单词用 espeak 生成音标，缓存到 lexicon-en.txt。"""

    def __init__(self):
        from piper_tts.phonemize_espeak import EspeakPhonemizer
        self.ph = EspeakPhonemizer()
        self.toks = {l.rstrip("\n").rsplit(" ", 1)[0] for l in open(TTS_DIR / "tokens.txt", encoding="utf-8") if l.strip()}
        self.known = set()
        if EN_LEXICON.exists():
            self.known = {l.split(" ", 1)[0] for l in open(EN_LEXICON, encoding="utf-8") if l.strip()}
        self._add_words(SEED_EN_WORDS)
        self.lock = threading.Lock()
        self._load()

    def _add_words(self, words):
        new = [w for w in words if w not in self.known and w.lower() not in self.known]
        if not new:
            return False
        with open(EN_LEXICON, "a", encoding="utf-8") as f:
            for w in new:
                p = [c for s in self.ph.phonemize("en-us", w) for c in s if c != " " and c in self.toks]
                if p:
                    for k in {w, w.lower()}:
                        f.write(k + " " + " ".join(p) + "\n")
                        self.known.add(k)
        return True

    def _load(self):
        M = TTS_DIR
        cfg = sherpa_onnx.OfflineTtsConfig(
            model=sherpa_onnx.OfflineTtsModelConfig(
                matcha=sherpa_onnx.OfflineTtsMatchaModelConfig(
                    acoustic_model=str(M / "model-steps-3.onnx"), vocoder=str(M / "vocos-16khz-univ.onnx"),
                    lexicon=f"{M / 'lexicon.txt'},{EN_LEXICON}", tokens=str(M / "tokens.txt"),
                    data_dir=str(M / "espeak-ng-data")),
                num_threads=4),
            rule_fsts=",".join(str(M / f) for f in ("phone-zh.fst", "date-zh.fst", "number-zh.fst")),
            max_num_sentences=1)
        self.tts = sherpa_onnx.OfflineTts(cfg)

    def synth(self, text):
        """→ (int16 采样, 采样率)"""
        with self.lock:
            if self._add_words(_english_words(text)):
                self._load()  # 遇到新英文单词：重载一次（约3秒），以后就快了
            a = self.tts.generate(text, sid=0, speed=1.0)
        pcm = (np.clip(np.asarray(a.samples, np.float32), -1, 1) * 32767).astype(np.int16)
        return pcm, a.sample_rate


class CloudMouth:
    """阿里云百炼 CosyVoice 语音合成（联网）。返回 22.05kHz 单声道 16bit。"""
    SR = 22050

    def __init__(self, key, model="cosyvoice-v2", voice="longxiaochun_v2"):
        self.key, self.model, self.voice = key, model, voice

    def synth(self, text, timeout=8):
        import dashscope
        from dashscope.audio.tts_v2 import AudioFormat, SpeechSynthesizer
        dashscope.api_key = self.key
        box = {}

        def work():
            try:
                box["a"] = SpeechSynthesizer(model=self.model, voice=self.voice,
                                             format=AudioFormat.PCM_22050HZ_MONO_16BIT).call(text)
            except Exception as e:
                box["e"] = e
        t = threading.Thread(target=work, daemon=True)
        t.start()
        t.join(timeout)
        if "e" in box:
            raise box["e"]
        if not box.get("a"):
            raise TimeoutError("CosyVoice 没有返回音频")
        return np.frombuffer(box["a"], np.int16), self.SR


class HybridMouth:
    """有网用 CosyVoice（更自然），失败自动退回本地 Matcha，并在 60 秒内不再尝试云端。"""

    def __init__(self, local):
        self.local, self.cloud = local, None
        self.offline_until = 0.0

    def configure(self, cfg):
        c = cfg.get("cloud", {})
        if cfg.get("brain") == "cloud" and c.get("api_key") and c.get("tts_voice") and "dashscope" in c.get("base_url", ""):
            self.cloud = CloudMouth(c["api_key"], c.get("tts_model", "cosyvoice-v2"), c["tts_voice"])
        else:
            self.cloud = None

    @property
    def name(self):
        return f"CosyVoice · {self.cloud.voice}" if self.cloud else "Matcha（本地）"

    def _file(self, text):
        who = self.cloud.voice if self.cloud else "matcha"
        return CACHE / f"{hashlib.md5((who + text).encode()).hexdigest()}.wav"

    def cached(self, text):
        return self._file(clean_for_speech(text)).exists()

    def synth(self, text, keep=False):
        """keep=True：固定台词，合成一次就存起来"""
        text = clean_for_speech(text)
        f = self._file(text)
        if keep and f.exists():
            with wave.open(str(f), "rb") as w:
                return np.frombuffer(w.readframes(w.getnframes()), np.int16), w.getframerate()
        pcm = sr = None
        if self.cloud and time.monotonic() >= self.offline_until:
            try:
                pcm, sr = self.cloud.synth(text)
            except Exception as e:
                print(f"[tts-fallback] {e!r}", flush=True)
                self.offline_until = time.monotonic() + 60
        if pcm is None:
            pcm, sr = self.local.synth(text)
            keep = keep and not self.cloud  # 云端暂时失败时，不把本地声音当成云端声音存下来
        if keep:
            CACHE.mkdir(parents=True, exist_ok=True)
            with wave.open(str(f), "wb") as w:
                w.setnchannels(1)
                w.setsampwidth(2)
                w.setframerate(sr)
                w.writeframes(pcm.tobytes())
        return pcm, sr


def clean_for_speech(text):
    text = re.sub(r"\[.*?\]|<.*?>|\*\*|#+|`", "", text)
    return text.strip()


class Speaker(threading.Thread):
    """按句排队：一个线程合成、一个线程播放，播这一句时下一句已经在合成。可以随时打断。"""

    def __init__(self, mouth, on_state, on_level):
        super().__init__(daemon=True)
        self.mouth, self.on_state, self.on_level = mouth, on_state, on_level
        self.q = queue.Queue()      # 待合成的句子
        self.ready = queue.Queue()  # 合成好待播放的音频
        self.proc = None
        self.gen = 0  # 打断时 +1，丢弃旧的句子
        self.busy = False
        self.synthing = False

    def say(self, sentence, keep=False):
        s = clean_for_speech(sentence)
        if re.search(r"[\w一-鿿]", s):
            self.q.put((self.gen, s, keep))

    def stop(self):
        self.gen += 1
        for q in (self.q, self.ready):
            while not q.empty():
                try:
                    q.get_nowait()
                except queue.Empty:
                    break
        if self.proc and self.proc.poll() is None:
            self.proc.kill()

    def speaking(self):
        return self.busy or self.synthing or not self.q.empty() or not self.ready.empty()

    def _synth_loop(self):
        while True:
            gen, text, keep = self.q.get()
            if gen != self.gen:
                continue
            self.synthing = True
            if not self.busy:
                self.on_state(True)
            try:
                pcm, sr = self.mouth.synth(text, keep)
                if gen == self.gen:
                    self.ready.put((gen, pcm, sr))
            except Exception as e:
                print("TTS error:", e)
            finally:
                self.synthing = False
                if not self.speaking():
                    self.on_state(False)

    def start(self):
        threading.Thread(target=self._synth_loop, daemon=True).start()
        super().start()

    def run(self):
        while True:
            gen, pcm, sr = self.ready.get()
            if gen != self.gen:
                continue
            self.busy = True
            self.on_state(True)
            f = None
            try:
                pcm = np.concatenate([np.zeros(int(sr * 0.12), np.int16), pcm])
                f = tempfile.NamedTemporaryFile(suffix=".wav", delete=False)
                with wave.open(f, "wb") as w:
                    w.setnchannels(1)
                    w.setsampwidth(2)
                    w.setframerate(sr)
                    w.writeframes(pcm.tobytes())
                f.close()
                hop = sr // 30
                env = [float(np.sqrt(np.mean((pcm[i:i + hop] / 32768.0) ** 2))) for i in range(0, len(pcm), hop)]
                peak = max(env) or 1
                self.proc = subprocess.Popen(["pw-play", f.name], stderr=subprocess.DEVNULL)
                t0 = time.monotonic()
                while self.proc.poll() is None:
                    k = int((time.monotonic() - t0) * 30)
                    self.on_level(min(1.0, env[k] / peak * 1.2) if k < len(env) else 0.0)
                    time.sleep(1 / 30)
            except Exception as e:
                print("play error:", e)
            finally:
                if f:
                    Path(f.name).unlink(missing_ok=True)
                self.on_level(0.0)
                self.busy = False
                if not self.speaking():
                    self.on_state(False)


class SentenceSplitter:
    """把流式文字切成一句一句，边想边说。"""

    def __init__(self, emit):
        self.buf, self.emit = "", emit

    def feed(self, delta):
        self.buf += delta
        while True:
            m = re.search(r"[。！？!?；;\n]", self.buf)
            if not m:
                if len(self.buf) > 40:  # 太长了就在逗号处先说
                    k = max(self.buf.rfind("，"), self.buf.rfind(","))
                    if k > 8:
                        self.emit(self.buf[:k + 1])
                        self.buf = self.buf[k + 1:]
                return
            self.emit(self.buf[:m.end()])
            self.buf = self.buf[m.end():]

    def flush(self):
        if self.buf.strip():
            self.emit(self.buf)
        self.buf = ""


# ---------------------------------------------------------------- 音效
class Sfx:
    """第一次用到时算好存成 wav，之后直接播放"""
    SR = 32000

    def __init__(self):
        self.dir = AGENT / "cache/sfx"
        self.dir.mkdir(parents=True, exist_ok=True)

    def _tone(self, freqs, secs, decay, gain=0.5, kind="sine"):
        t = np.arange(int(self.SR * secs)) / self.SR
        x = sum(np.sin(2 * np.pi * f * t) + (0.25 * np.sin(4 * np.pi * f * t) if kind == "bell" else 0) for f in freqs)
        return gain * x / len(freqs) * np.exp(-t * decay) * np.minimum(1, t * 400)

    def _seq(self, notes, step, decay=9, gain=0.45):
        n = int(self.SR * step)
        out = np.zeros(n * len(notes) + int(self.SR * 0.5))
        for i, f in enumerate(notes):
            y = self._tone([f], 0.5, decay, gain, "bell")
            out[i * n:i * n + len(y)] += y
        return out

    def _make(self, name):
        sr, rng = self.SR, np.random.default_rng(1)
        if name == "tick":
            return self._tone([880], 0.16, 26, 0.5, "bell")
        if name == "shutter":  # 咔嚓：两段很短的噪声
            t = np.arange(int(sr * 0.2)) / sr
            n = rng.standard_normal(len(t))
            return 0.55 * n * (np.exp(-t * 130) + 0.8 * np.where(t > 0.075, np.exp(-(t - 0.075) * 95), 0))
        if name == "pop":
            t = np.arange(int(sr * 0.13)) / sr
            return 0.5 * np.sin(2 * np.pi * (420 * t + 2300 * t * t)) * np.exp(-t * 26)
        if name == "good":
            return self._seq([784, 988, 1319], 0.09)
        if name == "miss":
            return self._seq([523, 440], 0.14, 8, 0.32)
        if name == "win":
            return self._seq([523, 659, 784, 1047, 784, 1047], 0.11)
        if name == "magic":
            return self._seq([1047, 1319, 1568, 2093, 2637], 0.07, 7, 0.28)
        raise KeyError(name)

    def play(self, name):
        f = self.dir / f"{name}.wav"
        if not f.exists():
            y = (np.clip(self._make(name), -1, 1) * 32767).astype(np.int16)
            with wave.open(str(f), "wb") as w:
                w.setnchannels(1)
                w.setsampwidth(2)
                w.setframerate(self.SR)
                w.writeframes(y.tobytes())
        subprocess.Popen(["pw-play", str(f)], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
