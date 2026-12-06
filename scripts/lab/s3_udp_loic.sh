#!/bin/bash
# S3 — UDP co gioi han, hinh dang gan DDOS attack-LOIC-UDP (ATTACKER).
# Khong phai port scan. Moi socket la mot flow: 36 goi UDP toi cong 80, ~4 KB, khong doc tra loi.
# Tat background_traffic truoc khi chay. Can du 2000 flow moi co mot cua so.
# Zeek ghi conn.log sau khoang im lang cua UDP (thuong ~60s), khong phai ngay khi goi vua gui.
set -e
VICTIM="${1:-192.168.207.199}"
DURATION="${2:-45}"
CONCUR="${3:-20}"
HERE="$(cd "$(dirname "$0")" && pwd)"
echo "=== S3 UDP -> $VICTIM:80 (${DURATION}s, c=${CONCUR}) ==="
echo "START $(date '+%Y-%m-%d %H:%M:%S %z') epoch=$(date +%s)"
echo "NOTE: tat scripts/background_traffic_generator.py truoc khi chay."
echo "NOTE: mot nguon. Lop train mang ten DDoS vi LOIC goc do nhieu may cung ban."
if command -v python3 >/dev/null 2>&1; then
  python3 "$HERE/s3_udp_flow_shape.py" "$VICTIM" --duration "$DURATION" --concurrency "$CONCUR"
else
  echo "Thieu python3 — khong tao flow UDP."
  exit 1
fi
echo "END   $(date '+%Y-%m-%d %H:%M:%S %z') epoch=$(date +%s)"
