#!/usr/bin/env python3
"""HTTP lab traffic whose Zeek flows sit nearer DoS-Hulk than a normal GET.

NF-CSE-CIC-IDS2018 Hulk on port 80 is many packets and a few KB of request
bytes. `ab` completes a tiny GET in about 10 ms (about 6 packets, under 100
bytes up), which the model scores as Benign.

Each connection writes a ~3 KB POST in small TCP segments. Bounded by
--duration and --concurrency. Run only against the lab victim.
"""

from __future__ import annotations

import argparse
import socket
import threading
import time


def one_flow(host: str, port: int, chunks: int, chunk_size: int, pause: float) -> None:
    body = b"A" * chunk_size
    head = (
        f"POST / HTTP/1.1\r\nHost: {host}\r\nContent-Type: application/octet-stream\r\n"
        f"Content-Length: {chunks * chunk_size}\r\nConnection: close\r\n\r\n"
    ).encode()
    try:
        with socket.create_connection((host, port), timeout=3) as sock:
            sock.settimeout(3)
            sock.setsockopt(socket.IPPROTO_TCP, socket.TCP_NODELAY, 1)
            sock.sendall(head)
            for _ in range(chunks):
                sock.sendall(body)
                if pause > 0:
                    time.sleep(pause)
            try:
                while sock.recv(4096):
                    pass
            except OSError:
                pass
    except OSError:
        pass


def worker(host: str, port: int, stop: float, chunks: int, chunk_size: int, pause: float) -> None:
    while time.monotonic() < stop:
        one_flow(host, port, chunks, chunk_size, pause)


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("host")
    parser.add_argument("--port", type=int, default=80)
    parser.add_argument("--duration", type=float, default=30)
    parser.add_argument("--concurrency", type=int, default=20)
    parser.add_argument("--chunks", type=int, default=20, help="So doan ghi moi flow (~so goi chieu di)")
    parser.add_argument("--chunk-size", type=int, default=150, help="Byte moi doan; 20x150 ~ 3 KB")
    parser.add_argument("--pause", type=float, default=0.02, help="Giay nghi giua cac doan")
    args = parser.parse_args()

    stop = time.monotonic() + args.duration
    threads = [
        threading.Thread(
            target=worker,
            args=(args.host, args.port, stop, args.chunks, args.chunk_size, args.pause),
            daemon=True,
        )
        for _ in range(max(1, args.concurrency))
    ]
    print(
        f"HTTP lab shape -> {args.host}:{args.port} "
        f"{args.duration:.0f}s c={args.concurrency} "
        f"~{args.chunks} segments x {args.chunk_size}B"
    )
    for thread in threads:
        thread.start()
    for thread in threads:
        thread.join()


if __name__ == "__main__":
    main()
