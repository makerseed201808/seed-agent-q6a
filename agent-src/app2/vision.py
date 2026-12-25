"""种子菌的「眼睛」：摄像头、人脸跟踪、手势、人像抠图。全部在板子本地运行，画面不会自动保存，也不会自动上传。

省电的办法：摄像头一直在出帧，但只有真正需要的时候才解码（主页 6 帧/秒，互动页面 25 帧/秒）。
人脸跟踪固定跑在最快的那颗大核上，一帧约 18 ms。
"""
import glob
import os
import threading
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import cv2
import numpy as np

MODELS = Path.home() / "Desktop/agent/models/face"
W, H = 1280, 720

# MediaPipe 478 点里会用到的编号
OVAL = [10, 338, 297, 332, 284, 251, 389, 356, 454, 323, 361, 288, 397, 365, 379, 378, 400, 377, 152, 148, 176, 149, 150,
        136, 172, 58, 132, 93, 234, 127, 162, 21, 54, 103, 67, 109]
EYE_A = [33, 246, 161, 160, 159, 158, 157, 173, 133, 155, 154, 153, 145, 144, 163, 7]
EYE_B = [263, 466, 388, 387, 386, 385, 384, 398, 362, 382, 381, 380, 374, 373, 390, 249]
BROW_A = [70, 63, 105, 66, 107, 55, 65, 52, 53, 46]
BROW_B = [300, 293, 334, 296, 336, 285, 295, 282, 283, 276]
LIPS = [61, 146, 91, 181, 84, 17, 314, 405, 321, 375, 291, 409, 270, 269, 267, 0, 37, 39, 40, 185]
CHEEKS = [50, 280, 205, 425, 101, 330, 151]


def pin(cores):
    """把当前线程放到指定的 CPU 核上（失败就算了）"""
    try:
        os.sched_setaffinity(0, cores)
    except (AttributeError, OSError):
        pass


class Face:
    """一张脸：关键点（像素坐标）+ 表情分数 + 姿态"""

    def __init__(self, lm, bs, w, h):
        a = np.array([(p.x * w, p.y * h, p.z * w) for p in lm], np.float32)
        self.p = a[:, :2]
        self.bs = {c.category_name: c.score for c in bs} if bs else {}
        e0, e1 = (a[33] + a[133]) / 2, (a[263] + a[362]) / 2
        if e0[0] > e1[0]:
            e0, e1 = e1, e0
        d = e1 - e0
        self.roll = float(np.degrees(np.arctan2(d[1], d[0])))
        self.iod = float(np.linalg.norm(d))  # 用三维距离，转头时贴纸不会突然变小
        self.eye = ((e0 + e1) / 2)[:2]
        self.height = float(np.linalg.norm(a[10] - a[152]))
        self.center = (self.p[10] + self.p[152]) / 2
        self.mouth = (self.p[13] + self.p[14]) / 2
        lo, hi = self.p[OVAL].min(0), self.p[OVAL].max(0)
        self.box = (*lo, *hi)
        self.area = float((hi[0] - lo[0]) * (hi[1] - lo[1]))

    def s(self, *names):
        """几个表情分数的平均值"""
        return sum(self.bs.get(n, 0.0) for n in names) / len(names)

    @property
    def jaw(self):
        return self.bs.get("jawOpen", 0.0)


def _camera_name(p):
    try:
        return open(p + "/name").read().strip()
    except OSError:
        return ""


def open_camera():
    """第一个真正的摄像头（跳过高通 iris 编解码节点）"""
    for p in sorted(glob.glob("/sys/class/video4linux/video*"), key=lambda s: int(s.rsplit("video", 1)[1])):
        name = _camera_name(p)
        if not name or "iris" in name.lower():
            continue
        cap = cv2.VideoCapture("/dev/" + os.path.basename(p), cv2.CAP_V4L2)
        if cap.isOpened():
            cap.set(cv2.CAP_PROP_FOURCC, cv2.VideoWriter_fourcc(*"MJPG"))
            cap.set(cv2.CAP_PROP_FRAME_WIDTH, W)
            cap.set(cv2.CAP_PROP_FRAME_HEIGHT, H)
            cap.set(cv2.CAP_PROP_BUFFERSIZE, 1)
            if cap.read()[0]:
                return cap, name
        cap.release()
    return None, None


class Camera(threading.Thread):
    """按需要的帧率解码。latest() 是原始画面（给大模型看），mirror 是镜像后的画面（给人照镜子）。"""

    def __init__(self, source=None):
        super().__init__(daemon=True)
        self.cond = threading.Condition()
        self.frame, self.seq = None, 0
        self.fps, self.on, self.running = 6.0, True, True
        self.device, self.status = None, "摄像头启动中"
        self.source = source  # 测试用：一个返回画面的函数，代替真实摄像头

    def latest(self):
        with self.cond:
            return None if self.frame is None else self.frame.copy()

    def wait(self, last, timeout=0.5):
        with self.cond:
            if self.seq == last:
                self.cond.wait(timeout)
            return self.seq, self.frame

    def _publish(self, f):
        with self.cond:
            self.frame = f
            self.seq += 1
            self.cond.notify_all()

    def run(self):
        cap, last = None, 0.0
        while self.running:
            if not self.on:  # 摄像头开关：关掉就真的放开设备，指示灯也会灭
                if cap is not None:
                    cap.release()
                    cap = None
                self.frame, self.status = None, "摄像头已关闭"
                time.sleep(0.2)
                continue
            if self.source:
                time.sleep(1 / self.fps)
                self._publish(self.source())
                self.status = "正常"
                continue
            if cap is None:
                cap, self.device = open_camera()
                if cap is None:
                    self.status = "没有找到摄像头"
                    time.sleep(2)
                    continue
                self.status = "正常"
            if not cap.grab():  # grab 只取数据不解码，几乎不占 CPU
                cap.release()
                cap = None
                continue
            now = time.monotonic()
            if now - last < 1 / self.fps - 0.012:
                continue
            last = now
            ok, f = cap.retrieve()
            if ok:
                self._publish(f)
        if cap is not None:
            cap.release()


class Faces:
    """人脸关键点 + 表情。在哪个线程里创建，就只在哪个线程里用。"""

    def __init__(self, num=1, still=False):
        import mediapipe as mp
        from mediapipe.tasks.python import BaseOptions, vision as V
        self.mp, self.still = mp, still
        self.lm = V.FaceLandmarker.create_from_options(V.FaceLandmarkerOptions(
            base_options=BaseOptions(model_asset_path=str(MODELS / "face_landmarker.task")),
            running_mode=V.RunningMode.IMAGE if still else V.RunningMode.VIDEO, num_faces=num,
            output_face_blendshapes=True))
        self.t = 0

    def __call__(self, bgr):
        h, w = bgr.shape[:2]
        small = cv2.resize(bgr, (640, round(640 * h / w)), interpolation=cv2.INTER_AREA) if w > 800 else bgr
        im = self.mp.Image(image_format=self.mp.ImageFormat.SRGB, data=cv2.cvtColor(small, cv2.COLOR_BGR2RGB))
        if self.still:
            r = self.lm.detect(im)
        else:
            self.t = max(self.t + 1, int(time.monotonic() * 1000))
            r = self.lm.detect_for_video(im, self.t)
        fs = [Face(p, b, w, h) for p, b in zip(r.face_landmarks, r.face_blendshapes)]
        return sorted(fs, key=lambda f: -f.area)


_SAFE, _SAFE_FACES = ThreadPoolExecutor(1), []  # 打码专用的线程：模型加载要好几秒，只加载一次


def hide_faces(bgr):
    """把人脸打上马赛克，返回新图。照片要离开板子、又不需要认出是谁时用"""
    return _SAFE.submit(_mosaic, bgr).result()


def _mosaic(bgr):
    if not _SAFE_FACES:
        _SAFE_FACES.append(Faces(5, still=True))
    out = bgr.copy()
    h, w = bgr.shape[:2]
    for f in _SAFE_FACES[0](bgr):
        (x0, y0), (x1, y1) = f.p.min(0), f.p.max(0)
        m = 0.12 * (y1 - y0)
        x0, y0, x1, y1 = max(0, int(x0 - m)), max(0, int(y0 - 2 * m)), min(w, int(x1 + m)), min(h, int(y1 + m))
        if x1 - x0 > 8 and y1 - y0 > 8:
            tiny = cv2.resize(out[y0:y1, x0:x1], (8, 10), interpolation=cv2.INTER_AREA)
            out[y0:y1, x0:x1] = cv2.resize(tiny, (x1 - x0, y1 - y0), interpolation=cv2.INTER_NEAREST)
    return out


class Gestures(threading.Thread):
    """看手势：比 V 或竖大拇指 → 自动拍照。一秒看 3 次就够了。"""

    def __init__(self, camera, on_gesture):
        super().__init__(daemon=True)
        self.cam, self.on_gesture, self.active, self.running = camera, on_gesture, False, True

    def run(self):
        pin({4, 5, 6})
        rec = None
        hits = 0
        while self.running:
            if not self.active:
                hits = 0
                time.sleep(0.2)
                continue
            if rec is None:
                import mediapipe as mp
                from mediapipe.tasks.python import BaseOptions, vision as V
                rec = V.GestureRecognizer.create_from_options(V.GestureRecognizerOptions(
                    base_options=BaseOptions(model_asset_path=str(MODELS / "gesture_recognizer.task")),
                    running_mode=V.RunningMode.IMAGE, num_hands=2))
            f = self.cam.latest()
            if f is not None:
                im = mp.Image(image_format=mp.ImageFormat.SRGB, data=cv2.cvtColor(cv2.resize(f, (640, 360)), cv2.COLOR_BGR2RGB))
                g = rec.recognize(im)
                names = {c[0].category_name for c in g.gestures if c and c[0].score > 0.55}
                hits = hits + 1 if names & {"Victory", "Thumb_Up"} else 0
                if hits == 2:  # 连续两次都看到才算，避免误触发
                    self.on_gesture()
            time.sleep(0.3)


class Cutout:
    """人像抠图：返回每个像素属于「人」的程度 0～1。约 0.2～0.3 秒一张，拍完照才用。"""

    def __init__(self):
        import mediapipe as mp
        from mediapipe.tasks.python import BaseOptions, vision as V
        self.mp = mp
        self.seg = V.ImageSegmenter.create_from_options(V.ImageSegmenterOptions(
            base_options=BaseOptions(model_asset_path=str(MODELS / "selfie_multiclass_256x256.tflite")),
            running_mode=V.RunningMode.IMAGE, output_confidence_masks=True, output_category_mask=False))

    def __call__(self, bgr):
        im = self.mp.Image(image_format=self.mp.ImageFormat.SRGB, data=cv2.cvtColor(bgr, cv2.COLOR_BGR2RGB))
        bg = np.squeeze(self.seg.segment(im).confidence_masks[0].numpy_view())  # 第 0 类是背景
        m = np.clip((1 - bg - 0.35) / 0.4, 0, 1).astype(np.float32)
        return cv2.GaussianBlur(m, (0, 0), 2)
