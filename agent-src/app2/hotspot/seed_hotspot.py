#!/usr/bin/python3
"""照片热点：板子连着 WiFi 的同时，再临时放出一个只能下载照片的小 WiFi。

这个文件由系统服务 seed-hotspot 以管理员身份运行（install.sh 装好，只要装一次）。
种子菌自己没有管理员权限，只能连上 /run/seed-hotspot/sock，说要什么名字、什么密码：
    → {"ssid": "ZhongZiJun-482", "password": "48271935", "seconds": 300}
    ← {"ok": true, "url": "http://10.77.7.1", …}，同时递过来一个已经占好 80 端口的网页插座
    ← {"phones": 1}        有手机连上了
还可以带上 "try": [[5180, 80], [2437, 20]]（按顺序试这些频道和带宽）、"hosts": ["…"]（多放行几个手机检查网址），这样以后调整不用重装。
排查问题时带上 "debug": true，热点程序和查网址的细节会写进 /run/seed-hotspot/debug.log，只有种子菌的用户能看，下次打开热点就清掉。
连接一断（关窗口、程序退出或崩溃），热点马上关掉；到了 seconds 也会关。

连上的手机：
  - 只能打开照片网页。不能上网，碰不到板子的其他端口和板子所在的网络，手机之间也互相看不见。
  - 手机会先检查“这个 WiFi 能不能上网”，觉得不能，就可能自己切回流量，照片反而打不开。
    所以 http 的检查由照片网页直接回答“可以”，https 的检查只放行各品牌手机自己的那几个网址。
"""
import collections
import errno
import ipaddress
import json
import os
import pwd
import re
import secrets
import select
import signal
import socket
import subprocess
import sys
import threading
import time
from pathlib import Path

RUN = Path("/run/seed-hotspot")
IF, IP, NET = "ap0", "10.77.7.1", "10.77.7.0/24"
MOST = 600                                       # 最长开多少秒
FAKE = os.environ.get("SEED_FAKE") == "1"        # tests/hotspot.py 用：ap0 是一根假网线，不碰无线网卡
# 可以放热点的频道：2.4G 的 1～13，5G 的 36～48 和 149～165。其他 5G 频道要先检测雷达，不用
SAFE = {2407 + 5 * c for c in range(1, 14)} | {5000 + 5 * c for c in (36, 40, 44, 48, 149, 153, 157, 161, 165)}
# 各品牌手机检查“能不能上网”的网址，2026-12-28 逐个试过都能打开
CHECKS = """connectivitycheck.platform.hicloud.com connectivitycheck.cbg-app.huawei.com connectivitycheck.platform.hihonorcloud.com
connect.rom.miui.com conn1.coloros.com conn2.coloros.com conn1.oppomobile.com wifi.vivo.com.cn connectivity.samsung.com.cn
connectivitycheck.gstatic.com www.qualcomm.cn captive.apple.com""".split()
# 连上热点的手机能做什么。IN：找板子自己；FWD：想去外面；BACK：外面回来的；PRE：不管想去哪，网页和查网址都由我来答
WALL = f"""*filter
:SEED_IN - [0:0]
:SEED_OK - [0:0]
:SEED_FWD - [0:0]
:SEED_BACK - [0:0]
-A SEED_IN -p udp --dport 67 -j ACCEPT
-A SEED_IN -d {IP} -p udp --dport 53 -j ACCEPT
-A SEED_IN -d {IP} -p tcp --dport 53 -j ACCEPT
-A SEED_IN -d {IP} -p tcp --dport 80 -j ACCEPT
-A SEED_IN -d {IP} -p icmp -j ACCEPT
-A SEED_IN -p tcp -j REJECT --reject-with tcp-reset
-A SEED_IN -j DROP
-A SEED_FWD -p tcp --dport 443 -j SEED_OK
-A SEED_FWD -p tcp -j REJECT --reject-with tcp-reset
-A SEED_FWD -j REJECT
-A SEED_BACK -m conntrack --ctstate ESTABLISHED,RELATED -j ACCEPT
-A SEED_BACK -j DROP
-I INPUT 1 -i {IF} -j SEED_IN
-I FORWARD 1 -i {IF} -j SEED_FWD
-I FORWARD 1 -o {IF} -j SEED_BACK
COMMIT
*nat
:SEED_PRE - [0:0]
:SEED_POST - [0:0]
-A SEED_PRE -p tcp --dport 80 -j DNAT --to-destination {IP}:80
-A SEED_PRE -p udp --dport 53 -j DNAT --to-destination {IP}:53
-A SEED_PRE -p tcp --dport 53 -j DNAT --to-destination {IP}:53
-A SEED_POST ! -o {IF} -j MASQUERADE
-I PREROUTING 1 -i {IF} -j SEED_PRE
-I POSTROUTING 1 -s {NET} -j SEED_POST
COMMIT
"""
procs = []
trace = None                                     # 排查问题时才有的详细记录


def log(*a):
    line = time.strftime("%F %T ") + " ".join(map(str, a))
    print(line, flush=True)
    try:
        with open(RUN / "log", "a") as f:  # 种子菌也能看，里面不写密码和手机信息
            f.write(line + "\n")
    except OSError:
        pass


def jot(line):
    try:
        if trace:
            trace.write(line)
    except ValueError:  # 刚好关掉了
        pass


def sh(*cmd, ok=False, give=""):
    """执行一条命令，返回它的输出。出错就抛出；ok=True 时不管对错"""
    try:
        r = subprocess.run(cmd, capture_output=True, text=True, timeout=10, input=give)
    except subprocess.TimeoutExpired:
        if ok:
            return ""
        raise RuntimeError(f"{' '.join(cmd[:7])} 十秒没有反应") from None
    if r.returncode and not ok:
        raise RuntimeError(f"{' '.join(cmd[:7])} → {(r.stderr or r.stdout).strip()[:200]}")
    return r.stdout


def wall(rules):
    """一次写好一整套防火墙规则：要么全部生效，要么都不变"""
    sh("iptables-restore", "--noflush", "-w", "5", give=rules)


def unwall():
    """只拆掉自己加的规则，别人的（例如 Docker 的）不动"""
    for table in ("filter", "nat"):
        mine = [x for x in sh("iptables", "-w", "5", "-t", table, "-S", ok=True).splitlines() if "SEED_" in x]
        chains = [x.split()[1] for x in mine if x.startswith("-N")]
        if mine:
            wall("\n".join([f"*{table}"] + ["-D" + x[2:] for x in mine if x.startswith("-A") and not x.startswith("-A SEED_")]
                           + [f"-F {c}" for c in chains] + [f"-X {c}" for c in chains] + ["COMMIT", ""]))


# -------------------------------------------------------------------- 无线网卡
def cards():
    """现在有哪些无线网卡 → {名字: 类型}。managed 是平时上网用的，AP 是放热点用的"""
    out, name = {}, ""
    for line in sh("iw", "dev", ok=True).splitlines():
        if m := re.match(r"\s*Interface (\S+)", line):
            name = m[1]
        elif (m := re.match(r"\s*type (\S+)", line)) and name:
            out[name], name = m[1], ""
    return out


def channel(dev):
    """这块网卡现在在哪个频道，没有连 WiFi 就是 0"""
    m = re.search(r"channel \d+ \((\d+) MHz\)", sh("iw", "dev", dev, "info", ok=True))
    return int(m[1]) if m else 0


def wlan():
    """板子自己上网用的那块无线网卡。不止一块时，用连着 WiFi 的那块"""
    mine = [n for n, kind in cards().items() if kind == "managed" and n != IF]
    return next((n for n in mine if channel(n)), mine[-1] if mine else None)


def plan(q, dev):
    """按什么顺序试哪些频道和带宽 → [(2437, 20), …]。种子菌可以指定，不能用的不理它。

    先用 2.4G，新旧手机都连得上。板子的 WiFi 也在 2.4G 时跟它用同一个频道，只有一块芯片，不用来回换。
    """
    asked = [tuple(x) for x in q.get("try") or [] if isinstance(x, list) and len(x) == 2]
    own = channel(dev)
    return [(f, w) for f, w in asked if f in SAFE and w in (20, 40, 80)][:3] or [(f, 20) for f in dict.fromkeys((own if own < 5000 else 2437, 2437, own)) if f in SAFE]


def wide(freq, mhz):
    """40 和 80 兆的带宽在配置里怎么写。只有 5G 用；频道四个一组，165 是单独的"""
    i = (freq - (5180 if freq < 5700 else 5745)) // 20
    if mhz == 20 or freq < 5000 or i > 3:
        return ""
    return f" ht40={-1 if i % 2 else 1}\n" + (f" vht=1\n max_oper_chwidth=1\n vht_center_freq1={freq - 20 * i + 30}\n" if mhz == 80 else "")


def add_card(dev):
    """在同一块芯片上再建一块虚拟网卡"""
    before = cards()
    sh("iw", "dev", dev, "interface", "add", IF, "type", "__ap")
    sh("udevadm", "settle", "--timeout=3", ok=True)
    new = next((n for n in cards() if n not in before), None)
    if not new:
        raise RuntimeError("虚拟网卡没有建出来")
    if new != IF:  # 系统习惯把 USB 网卡改成按硬件地址起的名字（install.sh 里已经请它别改），改了就改回来
        sh("ip", "link", "set", new, "down", ok=True)
        try:
            sh("ip", "link", "set", new, "name", IF)
            log(f"虚拟网卡被系统改名成 {new}，已经改回 {IF}")
        except RuntimeError:
            sh("iw", "dev", new, "del", ok=True)
            raise


def start_ap(ssid, password, freq, mhz):
    conf = RUN / "ap.conf"
    conf.unlink(missing_ok=True)
    with open(os.open(conf, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600), "w") as f:  # ap_scan=2：不先扫一遍周围的频道，能快 3 秒
        f.write(f'ap_scan=2\np2p_disabled=1\nap_isolate=1\nmax_num_sta=10\nnetwork={{\n ssid="{ssid}"\n mode=2\n frequency={freq}\n{wide(freq, mhz)}'
                f' key_mgmt=WPA-PSK\n proto=RSN\n pairwise=CCMP\n group=CCMP\n psk="{password}"\n}}\n')
    p = subprocess.Popen(["wpa_supplicant", *(["-d"] if trace else []), "-i", IF, "-D", "nl80211", "-c", str(conf)], stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                         stdin=subprocess.DEVNULL, text=True, errors="replace")
    procs.append(p)
    up, tail = threading.Event(), collections.deque(maxlen=8)

    def read():
        for line in p.stdout:
            jot(line)
            if "AP-ENABLED" in line:
                up.set()
            elif "AP-STA" not in line:  # 这一种带着手机的网卡地址，不记
                tail.append(line.strip())
    threading.Thread(target=read, daemon=True).start()
    t = time.monotonic()
    while time.monotonic() - t < 7 and p.poll() is None:
        if up.wait(0.15) or re.search(r"^\s*ssid ", sh("iw", "dev", IF, "info", ok=True), re.M):
            conf.unlink(missing_ok=True)  # 里面有密码，读完就删
            return p
    stop(p)
    procs.remove(p)
    raise RuntimeError(f"{freq} MHz（带宽 {mhz}）开不了热点：" + " | ".join(tail))


# -------------------------------------------------------------------- 发地址、查网址、防火墙
def lookup(more=()):
    """同时去查各品牌手机的检查网址现在是哪个地址；板子没有上网就查不到，不等它"""
    found = dict(x.split("=") for x in os.environ.get("SEED_HOSTS", "").split(",") if x) if FAKE else {}

    def one(h):
        try:
            ip = socket.getaddrinfo(h, 443, socket.AF_INET, socket.SOCK_STREAM)[0][4][0]
            if ipaddress.ip_address(ip).is_global:  # 只放行外网，不能放进板子所在的网络
                found[h] = ip
        except OSError:
            pass
    ts = [] if FAKE else [threading.Thread(target=one, args=(h,), daemon=True) for h in [*CHECKS, *more]]
    for t in ts:
        t.start()
    return ts, found


def start_dns(hosts):
    """给手机发地址；不管问什么网址，都回答是我（检查用的那几个除外）"""
    p = subprocess.Popen(["dnsmasq", "--no-daemon" if FAKE else "--keep-in-foreground", "--conf-file=/dev/null", "--no-resolv", "--no-hosts", "--no-poll", "--pid-file",
                          f"--interface={IF}", "--except-interface=lo", "--bind-interfaces", f"--listen-address={IP}", "--user=dnsmasq",
                          "--dhcp-range=10.77.7.10,10.77.7.200,255.255.255.0,10m", "--dhcp-authoritative", "--dhcp-rapid-commit", "--no-ping",
                          f"--dhcp-option=option:router,{IP}", f"--dhcp-option=option:dns-server,{IP}", f"--dhcp-leasefile={RUN / 'leases'}", *(["--log-queries", "--log-dhcp"] if trace else ["--quiet-dhcp"]),
                          "--log-facility=-", f"--address=/#/{IP}", *[f"--address=/{h}/{ip}" for h, ip in hosts.items()]],
                         stdout=subprocess.DEVNULL, stderr=subprocess.PIPE, stdin=subprocess.DEVNULL, text=True, errors="replace")
    procs.append(p)
    time.sleep(0.25)
    if p.poll() is not None:
        raise RuntimeError("发地址的程序没有启动：" + p.stderr.read()[-200:])
    threading.Thread(target=lambda: [jot(line) for line in p.stderr], daemon=True).start()
    return p


def web_socket():
    """占好 80 端口。上一次的网页可能还没关完，等它一下"""
    for i in range(20):
        try:
            return socket.create_server((IP, 80), backlog=16)
        except OSError as ex:
            if ex.errno != errno.EADDRINUSE or i == 19:
                raise
        time.sleep(0.1)


def stop(p):
    if p.poll() is None:
        p.terminate()
        try:
            p.wait(2)
        except subprocess.TimeoutExpired:
            p.kill()
            p.wait(2)


def off():
    """全部收回，回到没开过热点的样子"""
    global trace
    for p in procs:  # 先关热点，手机马上回到自己的网络
        stop(p)
    procs.clear()
    if not FAKE:
        sh("iw", "dev", IF, "del", ok=True)
    unwall()
    for f in ("ap.conf", "leases"):
        (RUN / f).unlink(missing_ok=True)
    if trace:
        trace.close()
        trace = None


# -------------------------------------------------------------------- 接待种子菌
def on(q):
    """按要求打开热点 → 热点程序、发地址程序、网页插座、频道、带宽、放行了几个网址"""
    global trace
    ssid, password = str(q.get("ssid", "")), str(q.get("password", ""))
    if not re.fullmatch(r"[A-Za-z0-9-]{1,24}", ssid) or not re.fullmatch(r"[A-Za-z0-9]{8,20}", password):
        raise ValueError("名字只能用字母、数字和 -，密码要 8～20 位字母或数字")
    (RUN / "debug.log").unlink(missing_ok=True)
    if q.get("debug") is True:
        trace = open(os.open(RUN / "debug.log", os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600), "w", buffering=1)
        os.chown(RUN / "debug.log", pwd.getpwnam(os.environ["SEED_USER"]).pw_uid, -1)
    ts, hosts = lookup([h for h in q.get("hosts") or [] if isinstance(h, str) and re.fullmatch(r"[a-z0-9-]+(\.[a-z0-9-]+)+", h)][:20])
    freq, mhz, t = 0, 0, time.monotonic()
    if not FAKE:
        dev = wlan()
        if not dev:
            raise RuntimeError("没有找到无线网卡")
        todo = plan(q, dev)
        add_card(dev)
        sh("nmcli", "device", "set", IF, "managed", "no", ok=True)  # 系统的网络管理不要插手
    Path(f"/proc/sys/net/ipv6/conf/{IF}/disable_ipv6").write_text("1")  # 墙只管 IPv4，所以关掉 IPv6
    wall(WALL)  # 先立好墙，再放热点
    ap = None
    if not FAKE:
        for freq, mhz in todo:
            try:
                ap = start_ap(ssid, password, freq, mhz)
                break
            except RuntimeError as ex:
                if (freq, mhz) == todo[-1]:
                    raise
                log(ex, "→ 换下一个频道再试")
    sh("ip", "addr", "replace", f"{IP}/24", "dev", IF)
    sh("ip", "link", "set", IF, "up")
    for x in ts:
        x.join(max(0.0, 1.5 - (time.monotonic() - t)))
    hosts = dict(hosts)
    wall("*filter\n" + "".join(f"-A SEED_OK -d {ip} -j ACCEPT\n" for ip in sorted(set(hosts.values()))) + "COMMIT\n")
    dns = start_dns(hosts)
    return ap, dns, web_socket(), freq, mhz, len(hosts)


def serve(conn, srv):
    conn.settimeout(3)
    data = b""
    while b"\n" not in data and len(data) < 4000:
        got = conn.recv(4000)
        if not got:
            return
        data += got
    q, t = json.loads(data.split(b"\n")[0]), time.monotonic()
    try:
        ap, dns, web, freq, mhz, n = on(q)
    except Exception as ex:
        log("没有打开：", ex)
        if not FAKE:  # 无线驱动自己写了什么
            log("驱动：", " | ".join([x for x in sh("dmesg", ok=True).splitlines() if re.search("aic|rwnx|cfg80211|" + IF, x)][-8:])[:900])
        conn.sendall(json.dumps({"ok": False, "error": str(ex)[:300]}).encode() + b"\n")
        return
    took = round(time.monotonic() - t, 1)
    log(f"打开了 {q['ssid']}，{freq} MHz（带宽 {mhz}），用了 {took} 秒，放行 {n} 个检查网址")
    socket.send_fds(conn, [json.dumps({"ok": True, "url": f"http://{IP}", "freq": freq, "width": mhz, "took": took}).encode() + b"\n"], [web.fileno()])
    web.close()
    end, phones, why = time.monotonic() + max(10, min(MOST, int(q.get("seconds", 300)))), 0, "到时间了"
    while time.monotonic() < end:
        ready = select.select([conn, srv], [], [], 0.4)[0]
        if conn in ready and not conn.recv(100):
            why = "种子菌关掉了"
            break
        if srv in ready:
            why = "有新的请求"
            break
        if ap and ap.poll() is not None or dns.poll() is not None:
            why = "热点程序自己停了"
            break
        leases = RUN / "leases"
        now = len(leases.read_text().splitlines()) if leases.exists() else 0
        if now != phones:
            phones = now
            conn.sendall(json.dumps({"phones": phones}).encode() + b"\n")
    log(f"关掉了（{why}），连过 {phones} 台手机，开了 {time.monotonic() - t:.0f} 秒")


def main():
    signal.signal(signal.SIGTERM, lambda *_: sys.exit(0))
    RUN.mkdir(exist_ok=True)
    (RUN / "log").unlink(missing_ok=True)
    (RUN / "sock").unlink(missing_ok=True)
    off()
    with socket.socket(socket.AF_UNIX, socket.SOCK_STREAM) as srv:
        srv.bind(str(RUN / "sock"))
        os.chmod(RUN / "sock", 0o600)
        if not FAKE:
            os.chown(RUN / "sock", pwd.getpwnam(os.environ["SEED_USER"]).pw_uid, -1)  # 只有种子菌的用户能用
        srv.listen(2)
        log("准备好了")
        while True:
            conn, _ = srv.accept()
            with conn:
                try:
                    serve(conn, srv)
                except Exception as ex:  # 这一次不成，下一次还要能用
                    log("出错了：", repr(ex)[:300])
                finally:
                    off()


def dial():
    """连上服务。刚装好时它可能还没准备好，等它一下"""
    for i in range(30):
        c = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
        c.settimeout(25)
        try:
            c.connect(str(RUN / "sock"))
            return c
        except OSError:
            c.close()
            if i == 29:
                raise
        time.sleep(0.3)


def trial():
    """装好以后试一次：热点能不能打开，板子自己的 WiFi 会不会断"""
    link = lambda: "Connected" in sh("iw", "dev", wlan() or "wlan0", "link", ok=True)
    before = link()
    with dial() as c:
        c.sendall(json.dumps({"ssid": "ZhongZiJun-test", "password": f"{secrets.randbelow(10**8):08d}", "seconds": 30}).encode() + b"\n")
        data, fds, *_ = socket.recv_fds(c, 2000, 1)
        r = json.loads(data.split(b"\n")[0])
        if not r["ok"]:
            print("✗ 热点没有打开。原因记在下面，发给我看就行")
            return 1
        print(f"✓ 热点打开了，用了 {r['took']} 秒（{r['freq']} MHz，带宽 {r['width']}）")
        time.sleep(6)
        kept = link()
        for fd in fds:
            os.close(fd)
    print("✓ 板子自己的 WiFi 一直连着" if kept else "✗ 板子自己的 WiFi 断开了" if before else "· 板子现在没有连 WiFi")
    time.sleep(2)
    return 0 if kept or not before else 1


if __name__ == "__main__":
    if sys.argv[1:] == ["clean"]:
        off()
    elif sys.argv[1:] == ["trial"]:
        sys.exit(trial())
    else:
        try:
            main()
        finally:
            off()
