#!/usr/bin/env python3
"""Sinh traffic nen sach thuc te (HTTP, DNS, FTP, ICMP, SSH hop le) cho lab GNN-NIDS.

Khac voi ban cu (chi ban TCP/UDP rong vao cong dong kieu port-scan), script nay chi tao
cac phien ket noi hop le, dung giao thuc toi cac dich vu that tren mang lab:
  - HTTP GET (67%): truy cap trang web that tren cong 80, doc het body va dong sach.
  - DNS UDP  (20%): truy van ten mien chuan RFC 1035 (A/AAAA) toi DNS server cua mang.
  - FTP      (8%) : dang nhap hop le, chay PWD/NOOP roi QUIT sach tren cong 21.
  - ICMP     (4%) : ping kiem tra ket noi dinh ky.
  - SSH (tuy chon, mac dinh TAT): dang nhap hop le qua sshpass, bat bang --ssh.
                    Luu y: >= 8 phien SSH thanh cong tu 1 nguon toi 1 dich trong 1 cua so
                    2000 flow bi mo hinh gan SSH-Bruteforce (xem docs, muc gioi han).

Thoi gian giua cac flow dung phan phoi Poisson (random.expovariate) mo phong luu luong
nguoi dung thuc te. Co the chay dong thoi voi cac kich ban tan cong S1-S4.

Vi du chay tren may khach / attacker nham vao victim (192.168.32.130):
    python3 scripts/background_traffic_generator.py 192.168.32.130 --rate 10
"""

from __future__ import annotations

import argparse
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
import ftplib
import http.client
from pathlib import Path
import random
import shutil
import socket
import struct
import subprocess
import threading
import time


HTTP_PATHS = [
    "/",
    "/index.html",
    "/?view=home",
    "/?page=1",
    "/?lang=vi",
]

USER_AGENTS = [
    "Mozilla/5.0 (X11; Linux x86_64; rv:128.0) Gecko/20100101 Firefox/128.0",
    "Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 Chrome/128.0.0.0 Safari/537.36",
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 Chrome/129.0.0.0 Safari/537.36",
]

DNS_DOMAINS = [
    "example.com",
    "ubuntu.com",
    "debian.org",
    "python.org",
    "github.com",
    "wikipedia.org",
    "cloudflare.com",
    "google.com",
]

SSH_COMMANDS = [
    "uptime",
    "uname -a",
    "date",
    "whoami",
]

# Ty le luu luong nen thuc te tren mang LAN/web server (tong = 100%).
TRAFFIC_WEIGHTS: list[tuple[str, float]] = [
    ("http", 0.67),
    ("dns", 0.20),
    ("ftp", 0.08),
    ("icmp", 0.04),
    ("ssh", 0.01),  # chi duoc chon khi bat --ssh; con lai tu chuan hoa lai ty le
]


def detect_dns_server() -> str:
    """Tu dong tim DNS server that (uu tien upstream cua systemd-resolved, roi resolv.conf)."""
    for candidate in (
        Path("/run/systemd/resolve/resolv.conf"),
        Path("/etc/resolv.conf"),
    ):
        try:
            for line in candidate.read_text(encoding="utf-8", errors="ignore").splitlines():
                parts = line.strip().split()
                if len(parts) >= 2 and parts[0] == "nameserver":
                    ip = parts[1]
                    if not ip.startswith("127.") and ":" not in ip:
                        return ip
        except OSError:
            continue
    return "8.8.8.8"


def _build_dns_query(domain: str, qtype: int = 1) -> bytes:
    txid = random.randint(1, 65535)
    # Standard query, Recursion Desired (RD=1), QDCOUNT=1
    header = struct.pack("!HHHHHH", txid, 0x0100, 1, 0, 0, 0)
    labels = b"".join(
        bytes([len(part)]) + part.encode("ascii")
        for part in domain.strip(".").split(".")
    ) + b"\x00"
    question = labels + struct.pack("!HH", qtype, 1)  # QCLASS=IN
    return header + question


def http_browse(host: str, port: int = 80, timeout: float = 3.0) -> bool:
    conn = None
    try:
        conn = http.client.HTTPConnection(host, port, timeout=timeout)
        headers = {
            "User-Agent": random.choice(USER_AGENTS),
            "Accept": "text/html,application/xhtml+xml,*/*;q=0.8",
            "Connection": "close",
        }
        conn.request("GET", random.choice(HTTP_PATHS), headers=headers)
        resp = conn.getresponse()
        resp.read()
        return 200 <= resp.status < 400
    except OSError:
        return False
    finally:
        if conn is not None:
            try:
                conn.close()
            except OSError:
                pass


def dns_query(dns_server: str, timeout: float = 2.0) -> bool:
    domain = random.choice(DNS_DOMAINS)
    qtype = random.choice([1, 1, 1, 28])  # chu yeu A (1), thinh thoang AAAA (28)
    pkt = _build_dns_query(domain, qtype=qtype)
    try:
        with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as sock:
            sock.settimeout(timeout)
            sock.sendto(pkt, (dns_server, 53))
            data, _ = sock.recvfrom(1024)
            return len(data) >= 12
    except OSError:
        return False


def ftp_session(host: str, user: str, password: str, port: int = 21, timeout: float = 4.0) -> bool:
    ftp = ftplib.FTP()
    try:
        ftp.connect(host, port, timeout=timeout)
        ftp.login(user, password)
        if random.random() < 0.5:
            ftp.pwd()
        else:
            ftp.voidcmd("NOOP")
        ftp.quit()
        return True
    except (OSError, ftplib.all_errors):
        try:
            ftp.close()
        except OSError:
            pass
        return False


def icmp_ping(host: str) -> bool:
    res = subprocess.run(
        ["ping", "-c", "1", "-W", "1", host],
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
    )
    return res.returncode == 0


def ssh_session(host: str, user: str, password: str, timeout: float = 5.0) -> bool:
    if shutil.which("sshpass") is None:
        return False
    cmd = [
        "sshpass", "-p", password,
        "ssh",
        "-o", "StrictHostKeyChecking=no",
        "-o", "UserKnownHostsFile=/dev/null",
        "-o", "ConnectTimeout=3",
        "-o", "LogLevel=ERROR",
        f"{user}@{host}",
        random.choice(SSH_COMMANDS),
    ]
    try:
        res = subprocess.run(
            cmd,
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
            timeout=timeout,
        )
        return res.returncode == 0
    except (OSError, subprocess.SubprocessError):
        return False


def _choose_kind(enable_ssh: bool) -> str:
    kinds = [k for k, _ in TRAFFIC_WEIGHTS if enable_ssh or k != "ssh"]
    weights = [w for k, w in TRAFFIC_WEIGHTS if enable_ssh or k != "ssh"]
    return random.choices(kinds, weights=weights, k=1)[0]


def main() -> None:
    parser = argparse.ArgumentParser(
        description=__doc__,
        formatter_class=argparse.RawDescriptionHelpFormatter,
    )
    parser.add_argument("targets", nargs="+", help="IP may victim/dich trong mang lab (vd 192.168.32.130)")
    parser.add_argument("--rate", type=float, default=10.0, help="Toc do trung binh (flow/giay, mac dinh 10)")
    parser.add_argument("--count", type=int, default=0, help="Tong so flow can sinh (0 = chay vo han toi khi Ctrl+C)")
    parser.add_argument("--user", default="demo_target", help="Tai khoan FTP/SSH hop le tren victim")
    parser.add_argument("--password", default="Passw0rd123", help="Mat khau FTP/SSH hop le tren victim")
    parser.add_argument("--http-port", type=int, default=80, help="Cong HTTP cua victim (mac dinh 80)")
    parser.add_argument("--ftp-port", type=int, default=21, help="Cong FTP cua victim (mac dinh 21)")
    parser.add_argument("--dns-server", default="", help="IP DNS server (de trong = tu dong doc resolv.conf)")
    parser.add_argument("--ssh", action="store_true", help="Bat phien SSH hop le (can sshpass). Mac dinh tat.")
    parser.add_argument("--workers", type=int, default=8, help="So luong gui song song (mac dinh 8)")
    parser.add_argument("--seed", type=int, default=None, help="Random seed tuy chon de tai lap")
    args = parser.parse_args()

    if args.seed is not None:
        random.seed(args.seed)

    dns_server = args.dns_server or detect_dns_server()
    enable_ssh = args.ssh and (shutil.which("sshpass") is not None)
    if args.ssh and not enable_ssh:
        print("[note] Khong tim thay 'sshpass' — bo qua SSH, giu HTTP/DNS/FTP/ICMP.")

    counts: Counter[str] = Counter()
    ok_counts: Counter[str] = Counter()
    lock = threading.Lock()

    def run_one(kind: str, target: str) -> None:
        if kind == "http":
            ok = http_browse(target, port=args.http_port)
        elif kind == "dns":
            ok = dns_query(dns_server)
        elif kind == "ftp":
            ok = ftp_session(target, args.user, args.password, port=args.ftp_port)
        elif kind == "icmp":
            ok = icmp_ping(target)
        elif kind == "ssh":
            ok = ssh_session(target, args.user, args.password)
        else:
            ok = False
        with lock:
            counts[kind] += 1
            if ok:
                ok_counts[kind] += 1

    print(
        f"Bat dau sinh traffic nen thuc te toi {args.targets} "
        f"(dns={dns_server}, rate~{args.rate}/s, ssh={'on' if enable_ssh else 'off'}). Ctrl+C de dung."
    )
    dispatched = 0
    t0 = time.monotonic()
    with ThreadPoolExecutor(max_workers=max(1, args.workers)) as pool:
        try:
            while args.count <= 0 or dispatched < args.count:
                target = random.choice(args.targets)
                kind = _choose_kind(enable_ssh)
                pool.submit(run_one, kind, target)
                dispatched += 1
                if dispatched % 100 == 0:
                    with lock:
                        summary = ", ".join(f"{k}={counts[k]}({ok_counts[k]}ok)" for k in sorted(counts))
                    elapsed = max(time.monotonic() - t0, 1e-6)
                    print(f"  da gui {dispatched} flow ({dispatched / elapsed:.1f}/s) | {summary}")
                # Poisson arrival jitter (gioi han tran tranh sleep qua lau)
                delay = min(random.expovariate(max(args.rate, 0.1)), 3.0 / max(args.rate, 0.1))
                time.sleep(delay)
        except KeyboardInterrupt:
            pass

    elapsed = max(time.monotonic() - t0, 1e-6)
    summary = ", ".join(f"{k}={counts[k]}({ok_counts[k]}ok)" for k in sorted(counts))
    print(f"\nDung lai sau {elapsed:.1f}s. Tong: {sum(counts.values())} flow | {summary}")


if __name__ == "__main__":
    main()
