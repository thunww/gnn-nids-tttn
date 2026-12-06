#!/bin/bash
# S3 khong con la port scan. Lenh cu duoc giu de khoi chay nmap nham.
echo "S3 da doi thanh flood UDP co gioi han (lop DDOS attack-LOIC-UDP)."
exec "$(cd "$(dirname "$0")" && pwd)/s3_udp_loic.sh" "$@"
