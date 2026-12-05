"""Gan nhan ground truth cho tung dong Zeek conn.log tu manifest windows.

Khong gan Attack cho moi flow co IP attacker; chi flow khop phase + cong dich (neu khai bao).
"""

from __future__ import annotations

from pathlib import Path

import pandas as pd

from api.zeek_convert import read_conn_log
from lab.manifest import LabManifest
from lab.taxonomy import SCENARIO_SPEC


def _ts(row: dict) -> float | None:
    try:
        return float(row.get("ts", "nan"))
    except (TypeError, ValueError):
        return None


def label_rows(rows: list[dict], manifest: LabManifest) -> pd.DataFrame:
    """Tra DataFrame: uid, 5-tuple, ts, gt_binary, gt_multiclass, gt_status, phase."""
    spec = SCENARIO_SPEC[manifest.scenario_id]
    records = []
    for row in rows:
        ts = _ts(row)
        phase = "unknown"
        status = "unlabeled"
        gt_bin = None
        gt_mc = None

        if ts is not None:
            for w in manifest.windows:
                if w.start_ts <= ts <= w.end_ts:
                    phase = w.scenario_phase
                    try:
                        dport = int(float(row.get("id.resp_p", -1)))
                    except ValueError:
                        dport = -1
                    port_ok = (not w.dst_ports) or (dport in w.dst_ports)
                    src = row.get("id.orig_h")
                    dst = row.get("id.resp_h")
                    # Chi gan nhan khi dung huong attacker->victim (hoac nguoc lai neu ghi ro)
                    directed = src == manifest.attacker_ip and dst == manifest.victim_ip
                    if w.label == "Benign":
                        if port_ok:
                            status = "labeled"
                            gt_bin = 0
                            gt_mc = 0 if spec["supported_multiclass"] else None
                    elif w.label == "Attack":
                        if directed and port_ok:
                            status = "labeled"
                            gt_bin = int(spec["binary_target"])
                            gt_mc = spec["multiclass_target"]  # co the None (S3)
                        elif not directed and port_ok and w.scenario_phase == "pre":
                            status = "labeled"
                            gt_bin = 0
                            gt_mc = 0 if spec["supported_multiclass"] else None
                    break

        records.append(
            {
                "uid": row.get("uid"),
                "ts": ts,
                "IPV4_SRC_ADDR": row.get("id.orig_h"),
                "L4_SRC_PORT": row.get("id.orig_p"),
                "IPV4_DST_ADDR": row.get("id.resp_h"),
                "L4_DST_PORT": row.get("id.resp_p"),
                "proto": row.get("ip_proto") or row.get("proto"),
                "gt_binary": gt_bin,
                "gt_multiclass": gt_mc,
                "gt_status": status,
                "phase": phase,
                "scenario_id": manifest.scenario_id,
            }
        )
    return pd.DataFrame(records)


def label_conn_log(conn_log: Path, manifest: LabManifest) -> pd.DataFrame:
    rows = list(read_conn_log(Path(conn_log)))
    return label_rows(rows, manifest)


def coverage_stats(gt: pd.DataFrame) -> dict:
    n = len(gt)
    labeled = int((gt["gt_status"] == "labeled").sum())
    return {
        "n_flows": n,
        "n_labeled": labeled,
        "n_unlabeled": n - labeled,
        "coverage": labeled / n if n else 0.0,
        "n_attack_labeled": int(((gt["gt_binary"] == 1) & (gt["gt_status"] == "labeled")).sum()),
        "n_benign_labeled": int(((gt["gt_binary"] == 0) & (gt["gt_status"] == "labeled")).sum()),
    }
