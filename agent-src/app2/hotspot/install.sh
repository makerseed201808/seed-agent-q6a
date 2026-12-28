#!/bin/bash
# 安装照片热点，只要装一次，会问管理员密码：
#   sudo bash install.sh            安装（以后开机自动准备好，点「扫码」时才放出 WiFi）
#   sudo bash install.sh remove     卸载，恢复原样
set -e
umask 022
cd "$(dirname "$(readlink -f "$0")")"
[ "$(id -u)" = 0 ] || { echo "要用管理员身份运行：sudo bash $0"; exit 1; }
LIB=/usr/local/lib/seed-hotspot
UNIT=/etc/systemd/system/seed-hotspot.service
NMC=/etc/NetworkManager/conf.d/90-seed-hotspot.conf
LINK=/etc/systemd/network/10-seed-hotspot.link

if [ "$1" = remove ]; then
    systemctl disable --now seed-hotspot 2>/dev/null || true
    rm -rf "$LIB" "$UNIT" "$NMC" "$LINK"
    systemctl daemon-reload
    udevadm control --reload
    nmcli general reload conf
    echo "照片热点已经卸载"
    exit 0
fi

USER_NAME="${SUDO_USER:?请用 sudo 运行，不要直接用 root 登录}"
for x in iw wpa_supplicant dnsmasq iptables python3; do
    command -v $x >/dev/null || { echo "缺少 $x，没有安装"; exit 1; }
done
install -d -o root -g root -m 755 "$LIB"
install -o root -g root -m 755 seed_hotspot.py "$LIB/seed_hotspot.py"      # 放到只有管理员能改的地方
cat >"$NMC" <<END
# 种子菌的照片热点自己管理 ap0，系统的网络管理不要动它
[device-seed-hotspot]
match-device=interface-name:ap0
managed=0
END
cat >"$LINK" <<END
# 系统会把 USB 网卡改成按硬件地址起的名字，ap0 不要改
[Match]
OriginalName=ap0

[Link]
Name=ap0
END
cat >"$UNIT" <<END
[Unit]
Description=种子菌照片热点（点「扫码」时才打开）
After=NetworkManager.service

[Service]
Environment=SEED_USER=$USER_NAME
ExecStart=/usr/bin/python3 -I $LIB/seed_hotspot.py
ExecStopPost=/usr/bin/python3 -I $LIB/seed_hotspot.py clean
RuntimeDirectory=seed-hotspot
Restart=always
RestartSec=3
ProtectSystem=full
ProtectHome=yes
PrivateTmp=yes
NoNewPrivileges=yes

[Install]
WantedBy=multi-user.target
END
udevadm control --reload
nmcli general reload conf
systemctl daemon-reload
systemctl enable seed-hotspot 2>/dev/null
systemctl restart seed-hotspot
echo "装好了，试开 6 秒……"
python3 -I "$LIB/seed_hotspot.py" trial || { echo "--- 记录"; tail -5 /run/seed-hotspot/log; }
