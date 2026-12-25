#!/bin/bash
# 把 Q6A 镜像写入外置盘（TF 卡或硬盘盒里的 SSD）。会清空整块盘。
# 用法: sudo ./flash_disk.sh <disk> <镜像.img.xz> <期望容量GB>   例: sudo ./flash_disk.sh disk5 img.xz 128
set -euo pipefail
D=${1:?disk id, e.g. disk5}; IMG=${2:?image path}; GB=${3:?expected size in GB}
INFO=$(diskutil info "$D")
echo "$INFO" | grep -q 'Device Location: *External' || { echo "ABORT: $D not external"; exit 1; }
echo "$INFO" | grep -q 'Protocol: *USB' || { echo "ABORT: $D not USB"; exit 1; }
BYTES=$(echo "$INFO" | sed -n 's/.*Disk Size:.*(\([0-9]*\) Bytes).*/\1/p')
LO=$(( (GB-6) * 1000000000 )); HI=$(( (GB+6) * 1000000000 ))
[ "$BYTES" -gt "$LO" ] && [ "$BYTES" -lt "$HI" ] || { echo "ABORT: $D is $BYTES bytes, not ~${GB}GB"; exit 1; }
echo "Target: $D  $(echo "$INFO" | sed -n 's/.*Device \/ Media Name: *//p')  $BYTES bytes"
diskutil unmountDisk "$D"
/opt/anaconda3/bin/xz -dc "$IMG" | dd of=/dev/r$D bs=4m
sync
echo "WRITE DONE"
diskutil list "$D"
