#!/bin/bash
# S3 — Port scan co kiem soat (ATTACKER). Toc do thap de Zeek monitor khong mat goi.
set -e
VICTIM="${1:-192.168.207.199}"
echo "=== S3 Port scan -> $VICTIM (T3, rate 50-200) ==="
echo "START $(date '+%Y-%m-%d %H:%M:%S %z') epoch=$(date +%s)"
nmap -T3 -p- --min-rate 50 --max-rate 200 "$VICTIM"
echo "END   $(date '+%Y-%m-%d %H:%M:%S %z') epoch=$(date +%s)"
echo "NOTE: CSE-CIC multiclass khong co lop Recon — danh gia binary/OOD."
