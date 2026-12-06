#!/bin/bash
# S4 — HTTP lab flow near the Hulk feature shape (ATTACKER, bounded).
# Khong dung `ab`: moi GET cua ab dai ~10 ms, ~6 goi, <100 byte chieu di,
# trung voi HTTP lanh trong tap hoc nen mo hinh gan Benign.
# Script goi s4_http_flow_shape.py: POST ~3 KB, nhieu doan TCP nho, cong 80.
# Tat background_traffic truoc khi chay. Can du 2000 flow moi co mot cua so.
set -e
VICTIM="${1:-192.168.207.199}"
DURATION="${2:-30}"
CONCUR="${3:-20}"
HERE="$(cd "$(dirname "$0")" && pwd)"
echo "=== S4 HTTP shape -> http://$VICTIM/ (${DURATION}s, c=${CONCUR}) ==="
echo "START $(date '+%Y-%m-%d %H:%M:%S %z') epoch=$(date +%s)"
echo "NOTE: tat scripts/background_traffic_generator.py truoc khi chay."
if command -v python3 >/dev/null 2>&1; then
  python3 "$HERE/s4_http_flow_shape.py" "$VICTIM" --duration "$DURATION" --concurrency "$CONCUR"
else
  echo "Thieu python3 — khong tao flow dang Hulk."
  exit 1
fi
echo "END   $(date '+%Y-%m-%d %H:%M:%S %z') epoch=$(date +%s)"
