"""扫码带回家：手机和种子菌连同一个 WiFi，扫码就能存下这一张作品。

只有点了「扫码带走」才会打开；一次只放出一张图片，网址是随机的，5 分钟后或关掉窗口就失效。
"""
import http.server
import secrets
import socket
import threading
import time

import cv2
import numpy as np
from PySide6.QtCore import Qt
from PySide6.QtGui import QImage

PORT = 8686
MINUTES = 5
PAGE = """<!doctype html><html lang="zh"><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>种子菌作品</title><style>body{{margin:0;background:#e6f2fb;font-family:sans-serif;text-align:center;color:#16121f}}
img{{width:94%;margin:5% auto 0;border-radius:14px;box-shadow:0 8px 30px #0079c833}}p{{font-size:18px;line-height:1.7}}
a{{display:inline-block;margin:6px;padding:14px 34px;border-radius:99px;background:#ff5a36;color:#fff;text-decoration:none;font-size:20px;font-weight:bold}}</style>
<img src="{t}.jpg" alt="我的作品"><p>长按图片保存，或者点下面的按钮</p><a href="{t}.jpg" download="zhongzijun.jpg">保存图片</a></html>"""


def lan_ip():
    s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    try:
        s.connect(("223.5.5.5", 53))  # UDP connect 不会真的发数据，只是为了知道走哪个网卡
        return s.getsockname()[0]
    except OSError:
        return None
    finally:
        s.close()


def qr_image(text, px=520):
    m = cv2.QRCodeEncoder.create().encode(text)
    m = np.ascontiguousarray(cv2.copyMakeBorder(m, 2, 2, 2, 2, cv2.BORDER_CONSTANT, value=255))
    h, w = m.shape
    return QImage(m.data, w, h, w, QImage.Format_Grayscale8).copy().scaled(px, px, Qt.KeepAspectRatio, Qt.FastTransformation)


class Share:
    def __init__(self):
        self.srv, self.lock = None, threading.Lock()

    def start(self, jpg_bytes):
        """→ 网址；没有网络时返回 None"""
        self.stop()
        ip = lan_ip()
        if not ip:
            return None
        token, until = secrets.token_urlsafe(9).replace("-", "x").replace("_", "y"), time.monotonic() + MINUTES * 60

        class H(http.server.BaseHTTPRequestHandler):
            timeout = 10

            def do_GET(self):
                ok = time.monotonic() < until
                if ok and self.path == f"/{token}":
                    body, kind = PAGE.format(t=token).encode(), "text/html; charset=utf-8"
                elif ok and self.path == f"/{token}.jpg":
                    body, kind = jpg_bytes, "image/jpeg"
                else:
                    self.send_error(404)
                    return
                self.send_response(200)
                self.send_header("Content-Type", kind)
                self.send_header("Content-Length", str(len(body)))
                self.send_header("Cache-Control", "no-store")
                self.end_headers()
                self.wfile.write(body)

            def log_message(self, *_):
                pass

        with self.lock:
            http.server.ThreadingHTTPServer.allow_reuse_address = True
            srv = self.srv = http.server.ThreadingHTTPServer((ip, PORT), H)
        threading.Thread(target=srv.serve_forever, daemon=True).start()
        t = threading.Timer(MINUTES * 60, lambda: self.stop(srv))
        t.daemon = True
        t.start()
        return f"http://{ip}:{PORT}/{token}"

    def stop(self, only=None):
        with self.lock:
            srv = self.srv
            if srv is None or (only is not None and srv is not only):
                return
            self.srv = None
        srv.shutdown()
        srv.server_close()
