"""Offline: Zeek conn.log + manifest -> predict cua so -> so ground truth -> metrics.

    python src/lab/evaluate_run.py --capture-dir data/lab/<capture_id>
"""

from __future__ import annotations

import argparse
import json
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import numpy as np
import pandas as pd
from sklearn.metrics import (
    accuracy_score,
    confusion_matrix,
    f1_score,
    precision_score,
    recall_score,
)

from api.infer import RealtimeDetector
from api.window_buffer import SlidingWindowBuffer
from api.zeek_convert import ZeekAux, read_conn_log
from lab.ground_truth import coverage_stats, label_conn_log
from lab.manifest import LabManifest
from lab.taxonomy import SCENARIO_SPEC, class_name


def _first_alert_delay(gt: pd.DataFrame, preds: pd.DataFrame, attack_start: float) -> float | None:
    labeled_attack = set(gt.loc[(gt["gt_binary"] == 1) & (gt["gt_status"] == "labeled"), "uid"].astype(str))
    hits = preds[(preds["is_attack"]) & (preds["uid"].astype(str).isin(labeled_attack))]
    if hits.empty:
        return None
    ts = pd.to_numeric(hits["ts"], errors="coerce").min()
    if pd.isna(ts):
        return None
    return float(ts) - float(attack_start)


def predict_conn_log(
    detector: RealtimeDetector,
    conn_log: Path,
    window_size: int,
    overlap: float = 0.5,
) -> pd.DataFrame:
    """Replay log qua sliding window; khử trùng theo uid (giữ dự đoán đầu tiên)."""
    buffer = SlidingWindowBuffer(window_size, overlap, timeout_sec=1e9, min_partial=max(8, window_size // 4))
    aux = ZeekAux(conn_log.parent)
    rows_iter = list(read_conn_log(conn_log))
    all_pred: list[dict] = []
    seen: set[str] = set()
    latencies: list[float] = []

    def consume(emit_rows: list[dict]) -> None:
        out = detector.predict_window(emit_rows, aux=aux)
        latencies.append(out.processing_latency)
        for _, r in out.result.iterrows():
            uid = str(r.get("uid") or "")
            if uid and uid in seen:
                continue
            if uid:
                seen.add(uid)
            all_pred.append(r.to_dict())

    for row in rows_iter:
        emit = buffer.add(row)
        if emit is not None:
            consume(emit.rows)
    if buffer.buffered >= max(8, window_size // 4):
        consume(list(buffer._buffer))

    pred = pd.DataFrame(all_pred)
    pred.attrs["latencies"] = latencies
    return pred


def evaluate_capture(capture_dir: Path, processed: Path, bundle: Path, device: str = "cpu") -> dict:
    capture_dir = Path(capture_dir)
    manifest = LabManifest.load(capture_dir / "manifest.json")
    conn_log = capture_dir / "conn.log"
    if not conn_log.exists():
        raise FileNotFoundError(conn_log)

    gt = label_conn_log(conn_log, manifest)
    gt.to_csv(capture_dir / "ground_truth.csv", index=False)
    cov = coverage_stats(gt)

    detector = RealtimeDetector(
        processed_dir=processed,
        dataset="nf-cse-cic-ids2018-v2",
        bundle_path=bundle,
        device=device,
    )
    t0 = time.perf_counter()
    pred = predict_conn_log(detector, conn_log, window_size=manifest.window_size)
    runtime = time.perf_counter() - t0
    pred.to_csv(capture_dir / "predictions.csv", index=False)

    merged = gt.merge(pred, on="uid", how="inner", suffixes=("_gt", ""))
    labeled = merged[merged["gt_status"] == "labeled"].copy()

    spec = SCENARIO_SPEC[manifest.scenario_id]
    metrics: dict = {
        "capture_id": manifest.capture_id,
        "scenario_id": manifest.scenario_id,
        "run_id": manifest.run_id,
        "split": manifest.split,
        "mode": manifest.mode,
        "coverage": cov,
        "n_pred_unique": int(len(pred)),
        "n_merged_labeled": int(len(labeled)),
        "runtime_sec": runtime,
        "processing_latency_p50": float(np.median(pred.attrs.get("latencies") or [0.0])),
        "supported_multiclass": spec["supported_multiclass"],
        "notes": spec["notes"],
    }

    if len(labeled) == 0:
        metrics["error"] = "Khong co flow labeled de danh gia"
        (capture_dir / "metrics.json").write_text(json.dumps(metrics, indent=2), encoding="utf-8")
        return metrics

    y_true_b = labeled["gt_binary"].astype(int).to_numpy()
    y_pred_b = labeled["is_attack"].astype(int).to_numpy()
    metrics["binary"] = {
        "accuracy": float(accuracy_score(y_true_b, y_pred_b)),
        "precision": float(precision_score(y_true_b, y_pred_b, zero_division=0)),
        "recall": float(recall_score(y_true_b, y_pred_b, zero_division=0)),
        "f1": float(f1_score(y_true_b, y_pred_b, zero_division=0)),
        "confusion_matrix": confusion_matrix(y_true_b, y_pred_b, labels=[0, 1]).tolist(),
        "tp": int(((y_true_b == 1) & (y_pred_b == 1)).sum()),
        "fp": int(((y_true_b == 0) & (y_pred_b == 1)).sum()),
        "fn": int(((y_true_b == 1) & (y_pred_b == 0)).sum()),
        "tn": int(((y_true_b == 0) & (y_pred_b == 0)).sum()),
    }

    mc_mask = labeled["gt_multiclass"].notna()
    if spec["supported_multiclass"] and mc_mask.any():
        y_true_m = labeled.loc[mc_mask, "gt_multiclass"].astype(int)
        y_pred_m = labeled.loc[mc_mask, "pred_class_id"].astype(int)
        if spec.get("alt_multiclass_targets"):
            correct_type = y_pred_m.isin(spec["alt_multiclass_targets"])
        else:
            correct_type = y_pred_m == int(spec["multiclass_target"])
        metrics["multiclass"] = {
            "target_class": spec["multiclass_target"],
            "target_name": class_name(spec["multiclass_target"]),
            "accuracy_exact": float((y_pred_m.to_numpy() == y_true_m.to_numpy()).mean()),
            "accuracy_type_group": float(correct_type.mean()),
            "pred_class_distribution": {str(k): int(v) for k, v in y_pred_m.value_counts().to_dict().items()},
        }
    else:
        metrics["multiclass"] = {
            "skipped": True,
            "reason": "unsupported or no gt_multiclass (vd S3 OOD)",
        }

    attack_windows = [w for w in manifest.windows if w.label == "Attack"]
    if attack_windows:
        delay = _first_alert_delay(gt, pred, attack_windows[0].start_ts)
        metrics["time_to_first_correct_alert_sec"] = delay
        metrics["detected_scenario"] = bool(delay is not None or metrics["binary"]["tp"] > 0)

    (capture_dir / "metrics.json").write_text(
        json.dumps(metrics, indent=2, ensure_ascii=False, default=str), encoding="utf-8"
    )
    return metrics


def parse_args(argv=None):
    p = argparse.ArgumentParser(description="Phase 05 offline lab evaluation")
    p.add_argument("--capture-dir", type=Path, required=True)
    p.add_argument("--processed", type=Path, default=Path("data/processed_v2"))
    p.add_argument(
        "--bundle",
        type=Path,
        default=Path("runs/nf-cse-cic-ids2018-v2/multiclass/graphsage_cb_seed42/best_bundle.pt"),
    )
    p.add_argument("--device", default="cpu")
    return p.parse_args(argv)


def main(argv=None) -> int:
    args = parse_args(argv)
    m = evaluate_capture(args.capture_dir, args.processed, args.bundle, args.device)
    print(json.dumps(m, indent=2, ensure_ascii=False, default=str))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
