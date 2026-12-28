"""扫码带回家：手机扫一下，就能存下这一张作品。

装了照片热点（hotspot/install.sh）时扫两次：先连上种子菌临时放出来的 WiFi，再打开照片。手机不用和板子连同一个 WiFi，也不用流量。
没有装热点，或者热点没打开，就用老办法：手机和板子连同一个 WiFi，扫一次。

只有点了「扫码」才会打开；一次只放出一张图片，网址、WiFi 名字和密码每次都换，5 分钟后或关掉窗口就失效。
"""
import http.server
import json
import os
import re
import secrets
import socket
import subprocess
import threading
import time

import cv2
import numpy as np
from PySide6.QtCore import Qt
from PySide6.QtGui import QImage

PORT = 8686
MINUTES = 5
HOTSPOT = "/run/seed-hotspot/sock"
EXTRA = json.loads(os.environ.get("SEED_HOTSPOT", "{}"))  # 调试用，例如 '{"try": [[2437, 20]], "debug": true}'，意思见 hotspot/seed_hotspot.py
STYLE = """<!doctype html><html lang="zh"><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>种子菌作品</title><style>body{margin:0;background:#e6f2fb;font-family:sans-serif;text-align:center;color:#16121f}
img{width:94%;margin:5% auto 0;border-radius:14px;box-shadow:0 8px 30px #0079c833}p{font-size:18px;line-height:1.7;margin:14px 20px}small{font-size:15px;color:#5d6b7a}
a{display:inline-block;margin:6px;padding:14px 34px;border-radius:99px;background:#ff5a36;color:#fff;text-decoration:none;font-size:20px;font-weight:bold}</style>"""
LOST = STYLE + "<p style='margin-top:30%'>这里没有照片。<br>请回到种子菌的屏幕前，扫打开照片的二维码。</p></html>"
# 手机连上 WiFi，会先访问自家的网址看“能不能上网”。答得上来，它才愿意留在这个 WiFi 里
APPLE = "<HTML><HEAD><TITLE>Success</TITLE></HEAD><BODY>Success</BODY></HTML>"
CHECKS = {"/hotspot-detect.html": APPLE, "/library/test/success.html": APPLE, "/connecttest.txt": "Microsoft Connect Test", "/ncsi.txt": "Microsoft NCSI"}


def lan_ip():
    s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    try:
        s.connect(("223.5.5.5", 53))  # UDP connect 不会真的发数据，只是为了知道走哪个网卡
        return s.getsockname()[0]
    except OSError:
        return None
    finally:
        s.close()


def wlan(what):
    """问一下板子自己的无线网卡"""
    try:
        return subprocess.run(["/usr/sbin/iw", "dev", "wlan0", what], capture_output=True, timeout=3).stdout
    except (OSError, subprocess.SubprocessError):
        return b""


def channels():
    """热点用哪个频道，按顺序试 → [[频道, 带宽], …]。先用 2.4G，新旧手机都连得上；板子的 WiFi 也在 2.4G 时跟它用同一个；万一开不了，再试 5G"""
    m = re.search(rb"\((\d+) MHz\)", wlan("info"))
    own = int(m[1]) if m else 0
    return [[f, 20] for f in dict.fromkeys((own if own < 5000 else 2437, 2437, own)) if f]


def wifi_name():
    """板子现在连着的 WiFi 叫什么"""
    m = re.search(rb"SSID: (.+)", wlan("link"))  # 中文名字会写成 \xe7\xa7\x8d 的样子
    return re.sub(rb"\\x([0-9a-f]{2})", lambda x: bytes([int(x[1], 16)]), m[1]).decode("utf-8", "replace").strip() if m else ""


def qr_image(text, px=520, edge=4):
    """edge：四周留几格白边。标准是 4 格；放在白色卡片上时可以少留一点，码就能大一些"""
    m = cv2.QRCodeEncoder.create().encode(text)
    y, x = np.where(m < 128)
    m = m[y.min():y.max() + 1, x.min():x.max() + 1]
    m = np.ascontiguousarray(cv2.copyMakeBorder(m, edge, edge, edge, edge, cv2.BORDER_CONSTANT, value=255))
    h, w = m.shape
    return QImage(m.data, w, h, w, QImage.Format_Grayscale8).copy().scaled(px, px, Qt.KeepAspectRatio, Qt.FastTransformation)


class Hotspot:
    """向 seed-hotspot 服务借一个临时 WiFi。连接一断，热点就关掉，所以程序就算崩溃也不会忘了关"""

    def __init__(self, seconds):
        self.ssid = f"ZhongZiJun-{secrets.randbelow(900) + 100}"  # 不用中文：有的手机扫码时会把中文认错
        self.password = f"{secrets.randbelow(10**8):08d}"
        c = self.c = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
        c.settimeout(25)
        try:
            c.connect(HOTSPOT)
            c.sendall(json.dumps({"ssid": self.ssid, "password": self.password, "seconds": seconds, "try": channels(), **EXTRA}).encode() + b"\n")
            data, fds, *_ = socket.recv_fds(c, 4096, 1)
            r = json.loads(data.split(b"\n")[0] or b"{}")
            if not r.get("ok") or not fds:
                raise OSError(r.get("error", "热点服务没有回答"))
            self.web, self.url = socket.socket(fileno=fds[0]), r["url"]
        except BaseException:
            c.close()
            raise
        c.settimeout(None)

    def listen(self, tell):
        """后台听着：有几台手机连上了、热点是不是断了"""
        def read():
            try:
                for line in self.c.makefile("r"):
                    tell(json.loads(line))
            except (OSError, ValueError):
                pass
            tell({"gone": True})
        threading.Thread(target=read, daemon=True).start()

    def close(self):
        try:
            self.c.shutdown(socket.SHUT_RDWR)
        except OSError:
            pass
        self.c.close()


def handler(token, jpg, until, hotspot, seen):
    tip = "<p><small>存好以后，断开这个 WiFi，手机就能正常上网了。</small></p>" if hotspot else ""
    page = STYLE + f"""<img src="{token}.jpg" alt="我的作品"><p>长按图片保存，或者点下面的按钮</p><a href="{token}.jpg" download="zhongzijun.jpg">保存图片</a>{tip}</html>"""

    class H(http.server.BaseHTTPRequestHandler):
        timeout = 10

        def do_GET(self):
            path, ok = self.path.split("?")[0], time.monotonic() < until
            code, kind, body = 404, "text/html; charset=utf-8", LOST.encode()
            if hotspot and path.endswith("204"):
                code, body = 204, b""
            elif hotspot and path in CHECKS:
                code, body = 200, CHECKS[path].encode()
            elif ok and path == f"/{token}":
                code, body = 200, page.encode()
            elif ok and path == f"/{token}.jpg":
                code, kind, body = 200, "image/jpeg", jpg
            self.send_response(code)
            if code != 204:
                self.send_header("Content-Type", kind)
                self.send_header("Content-Length", str(len(body)))
            self.send_header("Cache-Control", "no-store")
            self.end_headers()
            if self.command != "HEAD":
                self.wfile.write(body)
                if kind == "image/jpeg":
                    seen()

        do_HEAD = do_GET  # 有的手机浏览器下载前会先问一下文件多大

        def log_message(self, *_):
            pass
    return H


class Share:
    def __init__(self):
        self.no = 0  # 第几次扫码。关掉或重开都会 +1，旧的消息就不算数了
        self.srv = self.spot = None
        self.until, self.lock, self.one = 0.0, threading.Lock(), threading.Lock()

    def expired(self):
        """最近一次给出的链接是不是已经到期"""
        return 0 < self.until < time.monotonic()

    def begin(self):
        """关掉上一次，领一个新号"""
        self.stop()
        return self.no

    def start(self, no, jpg, tell):
        """开始分享。要等热点打开（约 2 秒），所以放在后台线程里调用。

        → 要显示的内容：有热点时是 link、ssid、password，没有热点时是 link、wifi，没有网络时什么都没有；等的时候被关掉了就返回 None。
        后面有手机连上、照片被打开、热点断开，都会用 tell 告诉界面。
        """
        with self.one:
            if no != self.no:
                return None
            spot = None
            try:
                spot = Hotspot(MINUTES * 60 + 5)
            except FileNotFoundError:
                pass  # 没有装照片热点
            except (OSError, ValueError) as ex:
                print(f"[share] 照片热点没打开：{ex}", flush=True)
            ip = None if spot else lan_ip()
            if not spot and not ip:
                return {"no": no}
            token, until = secrets.token_urlsafe(9).replace("-", "x").replace("_", "y"), time.monotonic() + MINUTES * 60
            h = handler(token, jpg, until, spot is not None, lambda: tell({"no": no, "got": True}))
            srv = http.server.ThreadingHTTPServer((ip or "", PORT if ip else 0), h, bind_and_activate=not spot)
            if spot:
                srv.socket.close()
                srv.socket = spot.web  # 80 端口要管理员才能占，热点服务已经占好递过来了
            threading.Thread(target=srv.serve_forever, args=(0.1,), daemon=True).start()
            with self.lock:
                mine = no == self.no
                if mine:
                    self.srv, self.spot, self.until = srv, spot, until
            if not mine:
                self._shut(srv, spot)
                return None
            if not spot:
                return {"no": no, "link": f"http://{ip}:{PORT}/{token}", "wifi": wifi_name()}
            spot.listen(lambda m: no == self.no and tell({"no": no, **m}))
            return {"no": no, "link": f"{spot.url}/{token}", "ssid": spot.ssid, "password": spot.password}

    def stop(self):
        with self.lock:
            self.no += 1
            srv, spot, self.srv, self.spot, self.until = self.srv, self.spot, None, None, 0.0
        self._shut(srv, spot)

    @staticmethod
    def _shut(srv, spot):
        if spot:
            spot.close()
        if srv:
            srv.shutdown()
            srv.server_close()
