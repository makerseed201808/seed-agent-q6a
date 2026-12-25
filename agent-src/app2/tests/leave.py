"""退出测试。不碰真的摄像头和 NPU。

  python tests/leave.py quit; echo $?    本地大脑正在回答时关掉程序：要等它说完才能走，不然会弄坏 NPU 里的模型引擎。应该是 0
  python tests/leave.py rest; echo $?    内存用得太多又没人在玩：应该自己退出，退出码是 3，run.sh 看到就会重新启动
"""
import http.server
import os
import subprocess
import sys
import threading
import time
from pathlib import Path

PORT = 18099


class FakeVLM(http.server.BaseHTTPRequestHandler):
    """假的大模型服务：慢慢说 8 秒，中途断开就算失败"""

    def do_POST(self):
        self.rfile.read(int(self.headers["Content-Length"]))
        self.send_response(200)
        self.end_headers()
        try:
            for _ in range(16):
                self.wfile.write('data: {"choices":[{"delta":{"content":"嗯"}}]}\n\n'.encode())
                self.wfile.flush()
                time.sleep(0.5)
            self.wfile.write(b"data: [DONE]\n\n")
            print(f"\n{time.strftime('%T')} 通过：回答完整跑完了", flush=True)
        except OSError:
            print(f"\n{time.strftime('%T')} 失败：回答被中途断开", flush=True)
        os._exit(0)

    def log_message(self, *_):
        pass


if sys.argv[1] == "serve":
    http.server.HTTPServer(("127.0.0.1", PORT), FakeVLM).serve_forever()

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
import numpy as np  # noqa: E402
from PySide6.QtCore import QTimer  # noqa: E402

import core  # noqa: E402
import main  # noqa: E402
import tools  # noqa: E402
from state import S  # noqa: E402

App = main.App


def app():
    a = App(source=lambda: np.zeros((720, 1280, 3), np.uint8), light=True)
    S.put(windowed=True, booted=True, phase="idle", booth=True)

    def talk():
        print(f"{time.strftime('%T')} 本地大脑开始回答", flush=True)
        threading.Thread(target=lambda: [print(w, end="", flush=True) for w in tools.vlm_chat([])], daemon=True).start()

    def leave():
        print(f"\n{time.strftime('%T')} 关掉程序", flush=True)
        a.core.quit()

    def tired():
        core.REST_MB = 1
        c = a.core
        c.last_touch = c.last_talk = c.last_person = c.last_check = -1e6

    if sys.argv[1] == "quit":
        QTimer.singleShot(3000, talk)
        QTimer.singleShot(5000, leave)
    else:
        QTimer.singleShot(3000, tired)
    QTimer.singleShot(25000, lambda: (print("没有退出，测试失败", flush=True), os._exit(9)))
    return a


if sys.argv[1] == "quit":
    tools.VLM_URL = f"http://127.0.0.1:{PORT}"
    subprocess.Popen([sys.executable, __file__, "serve"])
main.App = app
main.main()
