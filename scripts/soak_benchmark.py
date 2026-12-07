#!/usr/bin/env python3
"""Soak test & latency/throughput profiler cho GNN-NIDS Phase 04/05.

Ho tro 2 che do:
1. `replay`: replay lien tuc danh sach conn.log qua SlidingWindowBuffer + RealtimeDetector
   (window_size=2000, overlap=0.5) trong --duration-sec (hoac --loops) de do thong luong
   cuc dai (flows/s), latency p50/p95 theo tung giai doan, RAM RSS va loi.
2. `live`: theo doi /health cua uvicorn + Zeek conn.log dinh ky trong --duration-sec
   de ghi nhan latency p50/p95, queue_depth, drop_count, CPU/RAM qua thoi gian thuc.
"""

from __future__ import annotations

import argparse
import json
import os
import resource
import sys
import time
import urllib.request
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "src"))

import numpy as np

from api.infer import RealtimeDetector
from api.window_buffer import SlidingWindowBuffer
from api.zeek_convert import ZeekAux, read_conn_log


def _rss_mb() -> float:
    try:
        for line in Path("/proc/self/status").read_text(encoding="utf-8").splitlines():
            if line.startswith("VmRSS:"):
                kb = int(line.split()[1])
                return kb / 1024.0
    except OSError:
        pass
    return resource.getrusage(resource.RUSAGE_SELF).ru_maxrss / 1024.0


def _pct(arr: list[float], q: float) -> float:
    if not arr:
        return 0.0
    return float(np.percentile(arr, q * 100.0))


def run_replay(args: argparse.Namespace) -> dict:
    det = RealtimeDetector(args.processed, args.dataset, args.bundle, device=args.device)
    logs = [Path(p) for p in args.conn_logs]
    datasets: list[tuple[list[dict], ZeekAux]] = []
    for lp in logs:
        aux = ZeekAux(lp.parent)
        aux.refresh()
        rows = list(read_conn_log(lp))
        datasets.append((rows, aux))
        print(f"[replay] loaded {lp}: {len(rows)} flows", flush=True)

    buf = SlidingWindowBuffer(window_size=args.window_size, overlap=0.5, timeout_sec=1e9, min_partial=args.window_size)
    t_start = time.monotonic()
    t_stage = t_start
    stage_idx = 0
    stage_sec = max(5.0, float(args.stage_sec))

    total_flows = 0
    total_windows = 0
    total_attacks = 0
    stage_flows = 0
    stage_proc_ms: list[float] = []
    stage_model_ms: list[float] = []
    all_proc_ms: list[float] = []
    all_model_ms: list[float] = []
    stages: list[dict] = []

    def flush_stage(now: float) -> None:
        nonlocal stage_idx, t_stage, stage_flows, stage_proc_ms, stage_model_ms
        dt = max(now - t_stage, 1e-6)
        stage_idx += 1
        rec = {
            "stage": stage_idx,
            "elapsed_sec": round(now - t_start, 2),
            "duration_sec": round(dt, 2),
            "flows": stage_flows,
            "windows": len(stage_proc_ms),
            "throughput_flows_per_sec": round(stage_flows / dt, 1),
            "proc_p50_ms": round(_pct(stage_proc_ms, 0.50), 2),
            "proc_p95_ms": round(_pct(stage_proc_ms, 0.95), 2),
            "model_p50_ms": round(_pct(stage_model_ms, 0.50), 2),
            "model_p95_ms": round(_pct(stage_model_ms, 0.95), 2),
            "rss_mb": round(_rss_mb(), 1),
        }
        stages.append(rec)
        print(
            f"[stage {stage_idx:02d}] t={rec['elapsed_sec']:6.1f}s | flows={rec['flows']:6d} "
            f"({rec['throughput_flows_per_sec']:7.1f}/s) | win={rec['windows']:2d} | "
            f"proc p50={rec['proc_p50_ms']:5.1f}ms p95={rec['proc_p95_ms']:5.1f}ms | "
            f"model p50={rec['model_p50_ms']:4.1f}ms | RSS={rec['rss_mb']:.1f}MB",
            flush=True,
        )
        t_stage = now
        stage_flows = 0
        stage_proc_ms = []
        stage_model_ms = []

    loops = 0
    while (time.monotonic() - t_start) < args.duration_sec:
        loops += 1
        for rows, aux in datasets:
            for row in rows:
                if (time.monotonic() - t_start) >= args.duration_sec:
                    break
                emit = buf.add(row)
                total_flows += 1
                stage_flows += 1
                if emit is not None:
                    out = det.predict_window(emit.rows, aux=aux)
                    pm = out.processing_latency * 1000.0
                    mm = out.model_latency * 1000.0
                    stage_proc_ms.append(pm)
                    stage_model_ms.append(mm)
                    all_proc_ms.append(pm)
                    all_model_ms.append(mm)
                    total_windows += 1
                    total_attacks += int(out.result["is_attack"].sum())
                    now = time.monotonic()
                    if (now - t_stage) >= stage_sec:
                        flush_stage(now)
            if (time.monotonic() - t_start) >= args.duration_sec:
                break
        if args.max_loops and loops >= args.max_loops:
            break

    now = time.monotonic()
    if stage_flows > 0 or stage_proc_ms:
        flush_stage(now)

    total_dt = max(now - t_start, 1e-6)
    summary = {
        "mode": "replay",
        "duration_sec": round(total_dt, 2),
        "loops": loops,
        "window_size": args.window_size,
        "total_flows": total_flows,
        "total_windows": total_windows,
        "total_attack_edges": total_attacks,
        "overall_throughput_flows_per_sec": round(total_flows / total_dt, 1),
        "proc_p50_ms": round(_pct(all_proc_ms, 0.50), 2),
        "proc_p95_ms": round(_pct(all_proc_ms, 0.95), 2),
        "model_p50_ms": round(_pct(all_model_ms, 0.50), 2),
        "model_p95_ms": round(_pct(all_model_ms, 0.95), 2),
        "final_rss_mb": round(_rss_mb(), 1),
        "stages": stages,
    }
    return summary


def run_live(args: argparse.Namespace) -> dict:
    t_start = time.monotonic()
    samples = []
    while True:
        elapsed = time.monotonic() - t_start
        try:
            with urllib.request.urlopen(args.health_url, timeout=3.0) as resp:
                h = json.loads(resp.read().decode("utf-8"))
        except Exception as exc:
            h = {"error": str(exc)}
        load1, load5, _ = os.getloadavg()
        mem_avail_mb = 0.0
        try:
            for line in Path("/proc/meminfo").read_text(encoding="utf-8").splitlines():
                if line.startswith("MemAvailable:"):
                    mem_avail_mb = int(line.split()[1]) / 1024.0
        except OSError:
            pass
        rec = {
            "elapsed_sec": round(elapsed, 1),
            "total_flows": h.get("total_flows"),
            "total_windows": h.get("total_windows"),
            "unique_alerts": h.get("unique_alerts"),
            "queue_depth": h.get("queue_depth"),
            "drop_count": h.get("drop_count"),
            "error_count": h.get("error_count"),
            "proc_p50_ms": round((h.get("processing_latency_p50") or 0.0) * 1000.0, 2),
            "proc_p95_ms": round((h.get("processing_latency_p95") or 0.0) * 1000.0, 2),
            "model_p50_ms": round((h.get("model_latency_p50") or 0.0) * 1000.0, 2),
            "load1": round(load1, 2),
            "mem_avail_mb": round(mem_avail_mb, 1),
        }
        samples.append(rec)
        print(
            f"[live] t={rec['elapsed_sec']:6.1f}s | flows={rec['total_flows']} win={rec['total_windows']} "
            f"alerts={rec['unique_alerts']} drop={rec['drop_count']} err={rec['error_count']} "
            f"p50={rec['proc_p50_ms']}ms p95={rec['proc_p95_ms']}ms load1={rec['load1']} avail={rec['mem_avail_mb']}MB",
            flush=True,
        )
        if elapsed >= args.duration_sec:
            break
        time.sleep(min(args.interval_sec, max(0.5, args.duration_sec - elapsed)))
    return {"mode": "live", "duration_sec": round(time.monotonic() - t_start, 2), "samples": samples}


def main() -> int:
    p = argparse.ArgumentParser(description=__doc__)
    sub = p.add_subparsers(dest="cmd", required=True)

    pr = sub.add_parser("replay")
    pr.add_argument("conn_logs", nargs="+")
    pr.add_argument("--processed", type=Path, default=Path("data/processed_v2"))
    pr.add_argument("--dataset", default="nf-cse-cic-ids2018-v2")
    pr.add_argument("--bundle", type=Path, default=Path("runs/nf-cse-cic-ids2018-v2/multiclass/graphsage_cb_seed42/best_bundle.pt"))
    pr.add_argument("--device", default="cpu")
    pr.add_argument("--window-size", type=int, default=2000)
    pr.add_argument("--duration-sec", type=float, default=120.0)
    pr.add_argument("--stage-sec", type=float, default=20.0)
    pr.add_argument("--max-loops", type=int, default=0)
    pr.add_argument("--out", type=Path, default=Path("results/graduation/realtime/soak_replay.json"))

    pl = sub.add_parser("live")
    pl.add_argument("--health-url", default="http://127.0.0.1:8000/health")
    pl.add_argument("--duration-sec", type=float, default=3600.0)
    pl.add_argument("--interval-sec", type=float, default=60.0)
    pl.add_argument("--out", type=Path, default=Path("results/graduation/realtime/soak_live.json"))

    args = p.parse_args()
    summary = run_replay(args) if args.cmd == "replay" else run_live(args)
    args.out.parent.mkdir(parents=True, exist_ok=True)
    args.out.write_text(json.dumps(summary, indent=2, ensure_ascii=False), encoding="utf-8")
    print("Saved", args.out)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
