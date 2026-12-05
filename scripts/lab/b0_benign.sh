#!/bin/bash
# B0 — Traffic hop le toi victim (ATTACKER hoac may khach).
set -e
VICTIM="${1:-192.168.207.199}"
USER="${2:-demo_target}"
PASS="${3:-Passw0rd123}"
echo "=== B0 benign -> $VICTIM ==="
echo "START $(date '+%Y-%m-%d %H:%M:%S %z') epoch=$(date +%s)"
curl -s -o /dev/null "http://$VICTIM/" || true
curl -s -o /dev/null "http://$VICTIM/" || true
# SSH login hop le (BatchMode se fail neu chua key — dung sshpass neu co)
if command -v sshpass >/dev/null 2>&1; then
  sshpass -p "$PASS" ssh -o StrictHostKeyChecking=no "$USER@$VICTIM" "echo ok" || true
fi
# FTP login hop le
if command -v ftp >/dev/null 2>&1; then
  printf "user %s %s\nquit\n" "$USER" "$PASS" | ftp -n "$VICTIM" || true
fi
echo "END   $(date '+%Y-%m-%d %H:%M:%S %z') epoch=$(date +%s)"
