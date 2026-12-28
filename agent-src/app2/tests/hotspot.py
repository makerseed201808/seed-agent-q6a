"""照片热点自测：不用管理员密码，也不碰真正的 WiFi。

  python tests/hotspot.py        网络：手机领地址、查网址、打开照片，不该碰的地方是不是真的碰不到
  python tests/hotspot.py card   网卡：新网卡被系统改名、某个频道开不了的时候怎么办
  python tests/hotspot.py ui     界面：从点「扫码」到照片打开、回主页，有热点和没有热点各走一遍
都在一个隔离的小网络里进行：拉一根假网线当热点，另一头当手机。无线信号本身测不了，那部分要装好以后用真的手机试。
"""
import json
import os
import socket
import struct
import subprocess
import sys
import threading
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
if "inside" not in sys.argv:
    sys.exit(subprocess.call(["unshare", "-Urnmpf", "--mount-proc", "--kill-child", sys.executable, __file__, "inside", *sys.argv[1:]]))

sys.path.insert(0, str(ROOT))
os.environ["PATH"] += ":/usr/sbin:/sbin"
os.environ |= {"QT_QPA_PLATFORM": "offscreen", "QT_QUICK_BACKEND": "software", "GLOG_minloglevel": "3"}
import share  # noqa: E402

bad = []


def check(name, ok, more=""):
    print(("✓ " if ok else "✗ ") + name + (f"：{more}" if more != "" and not ok else ""), flush=True)
    if not ok:
        bad.append(name)


def sh(cmd):
    r = subprocess.run(cmd, shell=True, capture_output=True, text=True)
    if r.returncode:
        raise SystemExit(f"{cmd} → {r.stderr}")
    return r.stdout


class Net:
    """另一个隔离的网络。里面的事都由它自己的线程去做"""
    def __init__(self, name):
        self.pool = ThreadPoolExecutor(1, initializer=lambda: os.setns(os.open(f"/run/netns/{name}", os.O_RDONLY), os.CLONE_NEWNET))

    def __call__(self, f, *a):
        return self.pool.submit(f, *a).result()


# ------------------------------------------------------------ 手机会做的事
def dhcp():
    """像手机一样领一个地址 → 地址、网关、查网址的服务器"""
    mac = bytes.fromhex("020000000077")
    s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    s.setsockopt(socket.SOL_SOCKET, socket.SO_BROADCAST, 1)
    s.setsockopt(socket.SOL_SOCKET, socket.SO_BINDTODEVICE, b"p0")
    s.bind(("0.0.0.0", 68))
    s.settimeout(4)

    def ask(kind, extra=b""):
        s.sendto(struct.pack("!BBBBIHH16s16s64s128s", 1, 1, 6, 0, 77, 0, 0x8000, b"", mac, b"", b"") + b"\x63\x82\x53\x63\x35\x01" + bytes([kind]) + b"\x37\x02\x03\x06" + extra + b"\xff",
                 ("255.255.255.255", 67))
        r, o, i = s.recv(1500), {}, 240
        while r[i] != 255:
            o[r[i]] = r[i + 2:i + 2 + r[i + 1]]
            i += 2 + r[i + 1]
        return socket.inet_ntoa(r[16:20]), o
    ip, o = ask(1)
    ip, o = ask(3, b"\x32\x04" + socket.inet_aton(ip) + b"\x36\x04" + o[54])
    s.close()
    subprocess.run(["ip", "addr", "replace", ip + "/24", "dev", "p0"], check=True)
    subprocess.run(["ip", "route", "replace", "default", "via", socket.inet_ntoa(o[3])], check=True)
    return ip, socket.inet_ntoa(o[3]), socket.inet_ntoa(o[6])


def dns(name, server="10.77.7.1"):
    q = struct.pack("!6H", 9, 0x100, 1, 0, 0, 0) + b"".join(bytes([len(x)]) + x.encode() for x in name.split(".")) + b"\0\0\1\0\1"
    with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as s:
        s.settimeout(3)
        s.sendto(q, (server, 53))
        r = s.recv(600)
    return socket.inet_ntoa(r[-4:]) if struct.unpack("!H", r[6:8])[0] else None


def http(ip, path, method="GET", port=80):
    with socket.create_connection((ip, port), 3) as c:
        c.sendall(f"{method} {path} HTTP/1.1\r\nHost: x\r\nConnection: close\r\n\r\n".encode())
        d = b""
        while x := c.recv(65536):
            d += x
    head, body = d.split(b"\r\n\r\n", 1)
    return int(head.split()[1]), body, head.decode()


def knock(ip, port, udp=False):
    """敲一下这个端口 → open / refused / silent"""
    try:
        with socket.socket(socket.AF_INET, socket.SOCK_DGRAM if udp else socket.SOCK_STREAM) as s:
            s.settimeout(1.5)
            s.connect((ip, port))
            if udp:
                s.send(b"hi")
                return "open" if s.recv(10) else "silent"
            return "open"
    except ConnectionRefusedError:
        return "refused"
    except OSError:
        return "silent"


def door(port, reply=b"HTTP/1.0 200 OK\r\n\r\nsecret"):
    """在当前网络里开一个端口"""
    s = socket.create_server(("0.0.0.0", port))

    def run():
        while True:
            c, _ = s.accept()
            c.sendall(reply)
            c.close()
    threading.Thread(target=run, daemon=True).start()


# ------------------------------------------------------------ 搭好：手机 —— 板子 —— 外面的网络
sh("mount -t tmpfs tmpfs /run; mkdir -p /run/netns; ip link set lo up; ip netns add phone; ip netns add web")
sh("ip link add ap0 type veth peer name p0 netns phone; ip link add wan0 type veth peer name w0 netns web")
sh("ip addr add 203.0.113.1/24 dev wan0; ip link set wan0 up; ip route add default via 203.0.113.5; echo 1 > /proc/sys/net/ipv4/ip_forward")
phone, web = Net("phone"), Net("web")
web(sh, "ip link set lo up; ip addr add 203.0.113.5/24 dev w0; ip addr add 203.0.113.6/24 dev w0; ip link set w0 up")
phone(sh, "for i in all default p0; do echo 0 > /proc/sys/net/ipv4/conf/$i/rp_filter; done; ip link set lo up; ip link set p0 up")  # 不然还没有地址时，会丢掉发地址的广播
for p in (22, 80, 443):
    web(door, p)
door(2222)  # 假装是板子的远程登录
rules = lambda: sh("iptables -S; iptables -t nat -S")  # noqa: E731
clean = rules()


def service(**env):
    """热点服务，用真的程序，只是不碰无线网卡"""
    env = dict(os.environ, **(env or {"SEED_FAKE": "1", "SEED_HOSTS": "connect.rom.miui.com=203.0.113.5"}))
    sock = Path("/run/seed-hotspot/sock")
    sock.unlink(missing_ok=True)
    p = subprocess.Popen(["/usr/bin/python3", "-I", str(ROOT / "hotspot/seed_hotspot.py")], env=env, stdout=subprocess.DEVNULL)
    while not sock.exists():
        time.sleep(0.05)
    return p


def network():
    told, jpg = [], b"\xff\xd8" + os.urandom(900_000)
    sh_ = share.Share()

    r = sh_.start(sh_.begin(), jpg, told.append)
    check("没装热点时，退回老办法", r["link"].startswith("http://203.0.113.1:8686/") and "ssid" not in r, r)
    sh_.stop()

    srv = service()
    t = time.monotonic()
    r = sh_.start(sh_.begin(), jpg, told.append)
    check("打开热点，拿到名字、密码、链接", r.get("ssid", "").startswith("ZhongZiJun-") and len(r["password"]) == 8 and r["link"].startswith("http://10.77.7.1/"), r)
    print(f"  用了 {time.monotonic() - t:.1f} 秒（不含无线网卡启动）")
    path = r["link"][len("http://10.77.7.1"):]
    ip, gate, server = phone(dhcp)
    check("手机领到地址", ip.startswith("10.77.7.") and gate == server == "10.77.7.1", (ip, gate, server))
    time.sleep(0.9)
    check("屏幕知道有手机连上了", {"no": sh_.no, "phones": 1} in told, told)

    print("— 手机检查能不能上网")
    check("不管问什么网址都有回答", phone(dns, "www.example.com") == "10.77.7.1")
    check("手机自己指定了查网址的服务器，也有回答", phone(dns, "www.example.com", "8.8.8.8") == "10.77.7.1")
    check("检查用的网址给真地址", phone(dns, "connect.rom.miui.com") == "203.0.113.5")
    check("安卓检查：204", phone(http, "203.0.113.5", "/generate_204")[:2] == (204, b""))
    check("苹果检查：Success", b"Success" in phone(http, "198.51.100.9", "/hotspot-detect.html")[1])
    check("检查用的 https 网址放行", phone(knock, "203.0.113.5", 443) == "open")

    print("— 照片")
    code, body, head = phone(http, "10.77.7.1", path)
    check("网页打得开", code == 200 and path[1:].encode() in body and "断开这个 WiFi".encode() in body, code)
    code, body, head = phone(http, "10.77.7.1", path + ".jpg", "HEAD")
    check("先问大小（HEAD）", code == 200 and body == b"" and f"Content-Length: {len(jpg)}" in head, head)
    check("只问大小不算打开", not any("got" in m for m in told))
    code, body, head = phone(http, "10.77.7.1", path + ".jpg")
    time.sleep(0.2)
    check("照片一个字节不差", code == 200 and body == jpg, (code, len(body)))
    check("屏幕知道照片被打开了", {"no": sh_.no, "got": True} in told, told)
    code, body, head = phone(http, "10.77.7.1", "/wrong.jpg")
    check("网址不对就看不到", code == 404 and "没有照片".encode() in body, code)

    print("— 不该碰的地方")
    check("碰不到板子的远程登录", [phone(knock, a, 2222) for a in ("10.77.7.1", "203.0.113.1")] == ["refused"] * 2)
    check("碰不到板子旁边的设备", [phone(knock, "203.0.113.5", 22), phone(knock, "203.0.113.6", 443)] == ["refused"] * 2)
    check("旁边设备的网页也打不开", b"secret" not in phone(http, "203.0.113.5", "/")[1])
    check("其他上网方式也走不通", phone(knock, "203.0.113.5", 443, True) == "refused")
    check("没有留 IPv6 的后门", "inet6" not in sh("ip -6 addr show dev ap0"))

    print("— 关掉")
    no = sh_.no
    sh_.stop()
    time.sleep(0.8)
    check("关窗口后，网页打不开", phone(knock, "10.77.7.1", 80) != "open")
    check("防火墙恢复原样", rules() == clean, rules())
    check("发地址的程序也停了", "dnsmasq" not in sh("ps -eo comm"))
    check("关掉以后不再打扰界面", not any("gone" in m for m in told), told)

    print("— 意外情况")
    code = f"import sys, time; sys.path.insert(0, {str(ROOT)!r}); import share; s = share.Share(); print('ssid' in s.start(s.begin(), b'x', print), flush=True); time.sleep(60)"
    p = subprocess.Popen([sys.executable, "-c", code], stdout=subprocess.PIPE, text=True)
    opened = p.stdout.readline().strip() == "True" and rules() != clean
    p.kill()
    time.sleep(1.2)
    check("种子菌突然崩溃，热点自己关掉", opened and rules() == clean, opened)
    a, b = share.Share(), share.Share()
    ta, tb = [], []
    ra = a.start(a.begin(), jpg, lambda m: (ta.append(m), "gone" in m and a.stop()))
    rb = b.start(b.begin(), jpg, tb.append)
    time.sleep(0.3)
    check("有新的请求，旧的让位", "ssid" in ra and "ssid" in rb and any("gone" in m for m in ta) and not tb and ra["ssid"] != rb["ssid"], (ra, rb, ta, tb))
    b.stop()
    time.sleep(0.8)
    c = socket.socket(socket.AF_UNIX)
    c.connect(share.HOTSPOT)
    c.sendall(json.dumps({"ssid": 'x"\n}', "password": "12345678"}).encode() + b"\n")
    check("奇怪的名字不接受", not json.loads(c.recv(999))["ok"] and rules() == clean)
    c.close()
    c = socket.socket(socket.AF_UNIX)
    c.connect(share.HOTSPOT)
    c.sendall(json.dumps({"ssid": "ZhongZiJun-1", "password": "12345678", "seconds": 10}).encode() + b"\n")
    t, d = time.monotonic(), c.recv(999)
    while d:
        d = c.recv(999)
    check("到时间自己关", 9 < time.monotonic() - t < 13, time.monotonic() - t)
    time.sleep(0.8)
    srv.terminate()
    srv.wait(5)
    check("服务停掉后不留痕迹", rules() == clean)
    log = Path("/run/seed-hotspot/log").read_text()
    check("记录里没有密码", r["password"] not in log and "12345678" not in log)


def card():
    """真网卡测不了，就把管网卡的几个命令换成假的，其余都是真的"""
    fake, sh_, jpg = Path("/run/fake"), share.Share(), b"\xff\xd8" + os.urandom(100_000)
    fake.mkdir()
    sh("ip link del ap0")

    def tool(name, text=""):
        (fake / name).write_text("#!/bin/bash\n" + text)
        (fake / name).chmod(0o755)

    def has(name):
        return subprocess.run(["ip", "link", "show", name], capture_output=True).returncode == 0

    def case(name, bad="", own=5180):
        """name：系统把新网卡叫成什么；bad：哪些频道开不了；own：板子自己的 WiFi 在哪个频道 → 开出来的结果、这一次的记录"""
        (fake / "name").write_text(name)
        (fake / "own").write_text(str(own))
        share.wlan = lambda what: f"channel 1 ({own} MHz)".encode() if own else b""
        (fake / "bad").write_text(bad)
        old = len(Path("/run/seed-hotspot/log").read_text())
        r = sh_.start(sh_.begin(), jpg, lambda m: None)
        return r, Path("/run/seed-hotspot/log").read_text()[old:]

    def shut():
        sh_.stop()
        time.sleep(1)
        return not has("ap0") and not has("wlx0") and rules() == clean

    # 真的板子上，新网卡一建出来就被系统按硬件地址改了名（2026-12-28 第一次试开就是这样失败的）
    tool("iw", r"""case "$*" in
dev) printf "\tInterface wlxold\n\t\ttype managed\n\tInterface wlan0\n\t\ttype managed\n"; for n in ap0 wlx0; do ip link show $n &>/dev/null && printf "\tInterface $n\n\t\ttype AP\n"; done;;
"dev wlan0 info") f=$(cat /run/fake/own); [ $f = 0 ] || printf "\tchannel 1 ($f MHz), width: 20 MHz\n";;
"dev wlan0 interface add ap0 type __ap") ip link add $(cat /run/fake/name) type veth peer name p0 netns phone;;
"dev "*" del") ip link del $2;;
esac""")
    tool("wpa_supplicant", r"""c="${@: -1}"; f=$(sed -n "s/^ frequency=//p" $c); cp $c /run/fake/conf$f
grep -qx "$f" /run/fake/bad && { echo "ap0: Could not start"; exit 1; }
sleep 0.2; echo "ap0: AP-ENABLED"; exec sleep 99""")
    tool("dnsmasq", 'exec /usr/sbin/dnsmasq "${@/--keep-in-foreground/--no-daemon}"')
    tool("udevadm")
    tool("nmcli")
    srv = service(PATH=f"{fake}:{os.environ['PATH']}", SEED_USER="root")

    r, log = case("wlx0")
    check("新网卡被系统改了名，也能打开", "ssid" in r and has("ap0") and not has("wlx0") and "已经改回" in log and "2437 MHz" in log, (r, log))
    check("名字和密码写对了", f'ssid="{r.get("ssid")}"' in (fake / "conf2437").read_text() and f'psk="{r.get("password")}"' in (fake / "conf2437").read_text())
    phone(sh, "echo 0 > /proc/sys/net/ipv4/conf/p0/rp_filter; ip link set p0 up")
    check("手机领到地址，打得开照片", phone(dhcp)[0].startswith("10.77.7.") and phone(http, "10.77.7.1", r["link"][16:] + ".jpg")[1] == jpg)
    check("关掉后网卡也收走了", shut())
    r, log = case("ap0", own=2462)
    check("板子的 WiFi 在 2.4G，就跟它同一个频道", "ssid" in r and "2462 MHz" in log and "改回" not in log, (r, log))
    check("也收走了", shut())
    r, log = case("ap0", "2437")
    check("2.4G 开不了，就换 5G", "ssid" in r and "5180 MHz（带宽 20），" in log, (r, log))
    check("也收走了", shut())
    r, log = case("ap0", "5180\n2437")
    check("都开不了，退回老办法，不留下网卡", "ssid" not in r and "没有打开" in log and not has("ap0") and rules() == clean, (r, log))
    sh_.stop()
    (fake / "bad").write_text("")
    with socket.socket(socket.AF_UNIX) as c:
        c.connect(share.HOTSPOT)
        (fake / "own").write_text("0")
        c.sendall(json.dumps({"ssid": "ZhongZiJun-1", "password": "12345678"}).encode() + b"\n")
        got = json.loads(c.recv(999))
    check("没有连 WiFi，也没有指定频道，也能开", got.get("freq") == 2437, got)
    time.sleep(1)
    with socket.socket(socket.AF_UNIX) as c:
        c.connect(share.HOTSPOT)
        c.sendall(json.dumps({"ssid": "ZhongZiJun-1", "password": "12345678", "try": [[5745, 80]], "hosts": ["a.example.com", "x;y"], "debug": True}).encode() + b"\n")
        got = json.loads(c.recv(999))
    check("种子菌可以指定频道和带宽", got.get("freq") == 5745 and got["width"] == 80 and "vht_center_freq1=5775" in (fake / "conf5745").read_text(), got)
    time.sleep(1)
    more = Path("/run/seed-hotspot/debug.log")
    text = more.read_text()
    check("排查时有详细记录，别人看不了", "AP-ENABLED" in text and "DHCP" in text and "12345678" not in text and more.stat().st_mode & 0o777 == 0o600, text[:200])
    case("ap0")
    check("下次打开就清掉", not more.exists() and shut())
    srv.terminate()
    srv.wait(5)
    check("服务停掉后不留痕迹", not has("ap0") and rules() == clean)


def ui():
    """真的种子菌程序（没有屏幕也能跑），手机还是假的"""
    import cv2
    import numpy as np

    import effects as fx
    import main
    from PySide6.QtGui import QImage
    from state import S, SHOTS
    im = np.full((720, 1280, 3), 200, np.uint8)
    cv2.circle(im, (640, 360), 200, (60, 140, 250), -1)
    app = main.App(source=lambda: im, light=True)
    core, b = app.core, app.booth
    core.timer.stop()  # 时间由我来拨
    b._sound = lambda *_: None
    said = []
    core.say = lambda text, keep=False: said.append(text)

    def until(f, sec=6.0):
        t = time.monotonic()
        while not f() and time.monotonic() - t < sec:
            app.app.processEvents()
            time.sleep(0.02)
        return f()

    def ago(sec):
        """假装已经 sec 秒没有人了"""
        core.last_touch = core.last_talk = core.last_person = time.monotonic() - sec
        core._tick()
        return S.get("page"), S.get("share")

    def read(url):
        """像手机一样认这个二维码"""
        q = SHOTS.of(url).convertToFormat(QImage.Format_Grayscale8)
        g = np.frombuffer(q.constBits(), np.uint8).reshape(q.height(), q.bytesPerLine())[:, :q.width()]
        return cv2.QRCodeDetector().detectAndDecode(cv2.copyMakeBorder(g, 30, 30, 30, 30, cv2.BORDER_CONSTANT, value=255))[0]

    def photo():
        b.open("mirror", quiet=True)
        S.put(booted=True, phase="idle", booth=True, online=True, shot=SHOTS.add(fx.to_qimage(im)))
        b.shareShot()

    print("— 有热点")
    srv = service()
    photo()
    check("点了扫码，窗口马上出来", S.get("share") == "opening" and S.get("qr") == "")
    check("热点打开，出现第 1 个码", until(lambda: S.get("share") == "join"), S.get("share"))
    name, word = S.get("wifiName"), S.get("wifiPass").replace(" ", "")
    check("第 1 个码是 WiFi", read(S.get("qrWifi")) == f"WIFI:T:WPA;S:{name};P:{word};;", read(S.get("qrWifi")))
    check("第 2 个码是照片", read(S.get("qr")) == S.get("qrText") and S.get("qrText").startswith("http://10.77.7.1/"), read(S.get("qr")))
    check("等手机连的时候不回主页", ago(280) == ("mirror", "join"))
    phone(dhcp)
    check("手机一连上，自动换到第 2 个码", until(lambda: S.get("share") == "scan" and S.get("phones") == 1), S.get("share"))
    check("两步都有语音提示", len(said) == 2 and "先连上" in said[0] and "再扫一次" in said[1], said)
    check("等手机打开照片时不回主页", ago(280) == ("mirror", "scan"))
    code, body, _ = phone(http, "10.77.7.1", S.get("qrText")[16:] + ".jpg")
    check("照片到手机了，屏幕也知道", code == 200 and until(lambda: S.get("share") == "done"), S.get("share"))
    check("照片打开后再留一分钟", (lambda: (core._tick(), S.get("page"))[1])() == "mirror")
    check("没人了就回主页，热点也关掉", ago(100) == ("home", "") and until(lambda: rules() == clean))
    photo()
    b.closeShare()
    time.sleep(1)
    app.app.processEvents()
    check("刚点就关掉，窗口不会又跳出来", S.get("share") == "" and until(lambda: rules() == clean), S.get("share"))
    photo()
    until(lambda: S.get("share") == "join")
    b.share.until = time.monotonic() - 1
    core._tick()
    check("5 分钟到了自动关掉", S.get("share") == "" and until(lambda: rules() == clean), S.get("share"))
    photo()
    until(lambda: S.get("share") == "join")
    srv.kill()
    srv.wait()
    check("热点服务突然没了：窗口关掉，请人再点一次", until(lambda: S.get("share") == "") and "断开" in S.get("toast"), S.get("toast"))

    print("— 没有热点")
    Path("/run/seed-hotspot/sock").unlink(missing_ok=True)
    said.clear()
    photo()
    check("退回一个码的老办法", until(lambda: S.get("share") == "lan") and S.get("qrWifi") == "" and read(S.get("qr")) == S.get("qrText"), S.get("share"))
    check("等手机时不回主页", ago(280) == ("mirror", "lan"))
    code, body, _ = web(http, "203.0.113.1", S.get("qrText")[len("http://203.0.113.1:8686"):] + ".jpg", "GET", 8686)
    check("同一个 WiFi 里的手机能打开", code == 200 and until(lambda: S.get("share") == "done"), (code, S.get("share")))
    b.closeShare()
    sh("ip route del default")
    photo()
    check("什么网络都没有：说清楚，不转圈", until(lambda: S.get("share") == "") and "没有连上网络" in S.get("toast"), S.get("toast"))
    b.share.start = lambda *_: 1 / 0
    photo()
    check("程序出错也不会一直转圈", until(lambda: S.get("share") == "") and "再点一次" in S.get("toast"), S.get("toast"))


{"ui": ui, "card": card}.get(sys.argv[-1], network)()
print(f"\n{'全部通过' if not bad else '没通过：' + '、'.join(bad)}")
sys.stdout.flush()
os._exit(bool(bad))
