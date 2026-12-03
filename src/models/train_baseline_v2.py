"""Phase 01: RF / XGBoost doc CUNG split chung (flows.parquet, cot `split`) voi GNN.

Mac dinh chi danh gia tren VAL; test chi cham khi truyen --eval-test (chay cuoi, 1 lan).

    python src/models/train_baseline_v2.py --dataset nf-unsw-nb15-v2 --task multiclass
    # chay thu nhanh (ghi ro trong metrics.json):  --max-train-rows 300000
"""

from __future__ import annotations

import argparse
import gc
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import joblib
import numpy as np
import pandas as pd
import pyarrow.dataset as ds
from sklearn.metrics import (
    accuracy_score,
    classification_report,
    f1_score,
    matthews_corrcoef,
    precision_score,
    recall_score,
    roc_auc_score,
)

from etl.config import DATASETS
from etl.protocol import FLOW_ID_COL, NON_FEATURE_COLS, SPLIT_COL, TARGET_COLS, assert_feature_order, load_mapping
from models.baselines import build_random_forest, build_xgboost

MODEL_BUILDERS = {
    "random_forest": lambda k: build_random_forest(),
    "xgboost": lambda k: build_xgboost(k),
}
DEFAULT_PREDICT_CHUNK_SIZE = 250_000


def task_metrics(y_true: np.ndarray, y_pred: np.ndarray, proba: np.ndarray | None, mapping: dict) -> dict:
    """Metric theo task. Lop vang trong y_true van duoc bao cao (support=0), khong lam crash."""
    labels = sorted(int(k) for k in mapping["class_names"])
    names = [mapping["class_names"][i] for i in labels]
    present = np.unique(y_true).astype(int).tolist()
    m = {
        "accuracy": accuracy_score(y_true, y_pred),
        "precision_macro": precision_score(y_true, y_pred, average="macro", labels=labels, zero_division=0),
        "recall_macro": recall_score(y_true, y_pred, average="macro", labels=labels, zero_division=0),
        # F1-macro chi tinh tren cac lop CO MAT trong y_true (lop support=0 khong dua vao trung binh)
        "f1_macro": f1_score(y_true, y_pred, average="macro", labels=present, zero_division=0),
        "mcc": matthews_corrcoef(y_true, y_pred),
        "auc_roc": float("nan"),
    }
    if proba is not None:
        try:
            if mapping["num_classes"] == 2:
                m["auc_roc"] = roc_auc_score(y_true, proba[:, 1])
            else:
                p = proba[:, present].astype("float64", copy=True)
                p /= p.sum(axis=1, keepdims=True)
                m["auc_roc"] = roc_auc_score(y_true, p, multi_class="ovr", average="macro", labels=present)
        except ValueError:
            pass
    m["per_class"] = classification_report(
        y_true, y_pred, labels=labels, target_names=names, output_dict=True, zero_division=0
    )
    return {k: (float(v) if not isinstance(v, dict) else v) for k, v in m.items()}


def _full_proba(model, X, num_classes: int) -> np.ndarray:
    """predict_proba ve du num_classes cot (RF chi tra cac lop thay luc train)."""
    p = model.predict_proba(X)
    classes = np.asarray(getattr(model, "classes_", np.arange(p.shape[1])))
    if p.shape[1] == num_classes and (classes == np.arange(num_classes)).all():
        return p
    full = np.zeros((p.shape[0], num_classes), dtype="float64")
    full[:, classes.astype(int)] = p
    return full


def _load_split_arrays(
    parquet_path: Path,
    split: str,
    feats: list[str],
    target_col: str,
    *,
    include_flow_id: bool = False,
    max_rows: int | None = None,
    seed: int = 42,
) -> tuple[np.ndarray, np.ndarray, np.ndarray | None, int]:
    """Doc dung 1 split tu Parquet theo batch qua pyarrow.dataset de giam dinh RAM.

    Khi max_rows < tong so dong cua split, chi giu lai cac vi tri da lay mau ngay luc doc batch
    nen khong bao gio nap toan bo tap lon (vd 13.2M dong train) vao RAM cung luc.
    """
    dataset = ds.dataset(str(parquet_path), format="parquet")
    row_filter = ds.field(SPLIT_COL) == split
    total_rows = int(dataset.count_rows(filter=row_filter))

    if max_rows and total_rows > max_rows:
        rng = np.random.default_rng(seed)
        keep_idx = np.sort(rng.choice(total_rows, size=max_rows, replace=False))
        n_out = max_rows
    else:
        keep_idx = None
        n_out = total_rows

    cols = list(feats) + [target_col] + ([FLOW_ID_COL] if include_flow_id else [])
    X = np.empty((n_out, len(feats)), dtype="float32")
    y = np.empty(n_out, dtype="int64")
    flow_ids = np.empty(n_out, dtype="int64") if include_flow_id else None

    src_offset = 0
    dst_offset = 0
    keep_ptr = 0
    scanner = dataset.scanner(columns=cols, filter=row_filter)
    for batch in scanner.to_batches():
        m = batch.num_rows
        if m == 0:
            continue
        if keep_idx is None:
            sel = slice(None)
            take = m
        else:
            end_ptr = int(np.searchsorted(keep_idx, src_offset + m, side="left"))
            if end_ptr == keep_ptr:
                src_offset += m
                continue
            sel = keep_idx[keep_ptr:end_ptr] - src_offset
            take = len(sel)
            keep_ptr = end_ptr

        for j, col in enumerate(feats):
            arr = batch.column(j).to_numpy(zero_copy_only=False)
            X[dst_offset : dst_offset + take, j] = arr[sel]
        y_arr = batch.column(len(feats)).to_numpy(zero_copy_only=False)
        y[dst_offset : dst_offset + take] = y_arr[sel]
        if flow_ids is not None:
            fid_arr = batch.column(len(feats) + 1).to_numpy(zero_copy_only=False)
            flow_ids[dst_offset : dst_offset + take] = fid_arr[sel]

        dst_offset += take
        src_offset += m

    assert dst_offset == n_out, f"doc {dst_offset} dong cho split={split}, ky vong {n_out}"
    gc.collect()
    return X, y, flow_ids, total_rows


def _predict_in_chunks(
    model, X: np.ndarray, num_classes: int, chunk_size: int = DEFAULT_PREDICT_CHUNK_SIZE
) -> tuple[np.ndarray, np.ndarray]:
    """Du doan theo khoi nho de tranh phinh RAM khi predict_proba tren ~2.8M dong."""
    n = len(X)
    pred = np.empty(n, dtype="int64")
    proba = np.empty((n, num_classes), dtype="float32")
    for start in range(0, n, chunk_size):
        end = min(start + chunk_size, n)
        chunk = X[start:end]
        pred[start:end] = np.asarray(model.predict(chunk), dtype="int64")
        proba[start:end] = _full_proba(model, chunk, num_classes)
    return pred, proba


def _load_novel_ids(novel_path: Path, eval_split: str) -> np.ndarray | None:
    if not novel_path.exists():
        return None
    table = ds.dataset(str(novel_path), format="parquet").to_table(
        columns=[FLOW_ID_COL], filter=(ds.field(SPLIT_COL) == eval_split)
    )
    arr = np.asarray(table.column(0), dtype="int64")
    del table
    return arr


def _evaluate_split(
    dataset_name: str,
    task: str,
    ds_dir: Path,
    out_dir: Path,
    feats: list[str],
    target: str,
    mapping: dict,
    contract: dict,
    models: list[str],
    eval_split: str,
    train_rows_used: int,
    train_rows_full: int,
    subsampled: bool,
    chunk_size: int,
) -> dict:
    parquet_path = ds_dir / "flows.parquet"
    print(f"[{dataset_name}/{task}] dang doc split={eval_split}...")
    X_ev, y_ev, flow_ids, _ = _load_split_arrays(
        parquet_path, eval_split, feats, target, include_flow_id=True
    )
    novel_arr = _load_novel_ids(ds_dir / "novel_flow_ids.parquet", eval_split)
    keep_novel = np.isin(flow_ids, novel_arr) if novel_arr is not None else None
    del flow_ids, novel_arr
    gc.collect()

    results = {
        "dataset": dataset_name,
        "task": task,
        "eval_split": eval_split,
        "train_rows_used": train_rows_used,
        "train_rows_full": train_rows_full,
        "subsampled": subsampled,
        "eval_rows": len(y_ev),
        "feature_hash": contract["feature_hash"],
        "models": {},
    }

    for name in models:
        print(f"=== EVAL {dataset_name} / {task} / {eval_split} / {name} ===")
        model = joblib.load(out_dir / f"{name}.joblib")
        pred, proba = _predict_in_chunks(model, X_ev, mapping["num_classes"], chunk_size=chunk_size)
        del model
        gc.collect()

        res = task_metrics(y_ev, pred, proba, mapping)
        if keep_novel is not None:
            res["novel_only"] = {"rows": int(keep_novel.sum())}
            if keep_novel.any():
                nm = task_metrics(y_ev[keep_novel], pred[keep_novel], proba[keep_novel], mapping)
                nm.pop("per_class")
                res["novel_only"].update(nm)
        results["models"][name] = res
        print(
            {k: round(v, 4) for k, v in res.items() if isinstance(v, float)},
            "| novel-only f1_macro:",
            res.get("novel_only", {}).get("f1_macro"),
        )
        del pred, proba
        gc.collect()

    del X_ev, y_ev, keep_novel
    gc.collect()

    (out_dir / f"baseline_metrics_{eval_split}.json").write_text(
        json.dumps(results, ensure_ascii=False, indent=2), encoding="utf-8"
    )
    return results


def run(
    dataset: str,
    task: str,
    processed_root: Path,
    models: list[str],
    max_train_rows: int | None,
    eval_splits: str | list[str],
    *,
    eval_only: bool = False,
    chunk_size: int = DEFAULT_PREDICT_CHUNK_SIZE,
) -> dict:
    single_split = isinstance(eval_splits, str)
    splits_list = [eval_splits] if single_split else list(eval_splits)

    ds_dir = processed_root / dataset
    parquet_path = ds_dir / "flows.parquet"
    contract = json.loads((ds_dir / "contract.json").read_text(encoding="utf-8"))
    mapping = load_mapping(contract, task)
    target = TARGET_COLS[task]

    schema_cols = ds.dataset(str(parquet_path), format="parquet").schema.names
    feats = [c for c in schema_cols if c not in NON_FEATURE_COLS]
    assert_feature_order(feats, contract["feature_cols"])

    out_dir = ds_dir / "models" / task
    out_dir.mkdir(parents=True, exist_ok=True)

    train_rows_full = int(
        ds.dataset(str(parquet_path), format="parquet").count_rows(filter=(ds.field(SPLIT_COL) == "train"))
    )
    if eval_only:
        train_rows_used = min(train_rows_full, max_train_rows) if max_train_rows else train_rows_full
        subsampled = bool(max_train_rows and train_rows_full > max_train_rows)
    else:
        print(f"[{dataset}/{task}] dang doc split=train (max_train_rows={max_train_rows})...")
        X_tr, y_tr, _, train_rows_full = _load_split_arrays(
            parquet_path, "train", feats, target, include_flow_id=False, max_rows=max_train_rows
        )
        train_rows_used = len(y_tr)
        subsampled = bool(max_train_rows and train_rows_used < train_rows_full)
        print(f"[{dataset}/{task}] train_rows_used={train_rows_used:,} / full={train_rows_full:,}")

        for name in models:
            print(f"=== FIT {dataset} / {task} / {name} ===")
            model = MODEL_BUILDERS[name](mapping["num_classes"])
            model.fit(X_tr, y_tr)
            joblib.dump(model, out_dir / f"{name}.joblib")
            del model
            gc.collect()

        del X_tr, y_tr
        gc.collect()

    all_results = {}
    for eval_split in splits_list:
        all_results[eval_split] = _evaluate_split(
            dataset, task, ds_dir, out_dir, feats, target, mapping, contract,
            models, eval_split, train_rows_used, train_rows_full, subsampled, chunk_size,
        )
    return all_results[splits_list[0]] if single_split else all_results


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--dataset", choices=list(DATASETS), required=True)
    ap.add_argument("--task", choices=list(TARGET_COLS), required=True)
    ap.add_argument("--processed", type=Path, default=Path("data/processed_v2"))
    ap.add_argument("--models", nargs="+", choices=list(MODEL_BUILDERS), default=list(MODEL_BUILDERS))
    ap.add_argument("--max-train-rows", type=int, default=None)
    ap.add_argument("--eval-test", action="store_true", help="danh gia tren TEST (chi chay cuoi cung)")
    ap.add_argument("--eval-splits", nargs="+", choices=["val", "test"], default=None,
                    help="danh gia 1 hoac nhieu split sau khi train xong (vd: --eval-splits val test)")
    ap.add_argument("--eval-only", action="store_true", help="bo qua fit, nap model .joblib da luu de danh gia")
    ap.add_argument("--chunk-size", type=int, default=DEFAULT_PREDICT_CHUNK_SIZE)
    a = ap.parse_args()
    splits = a.eval_splits or (["test"] if a.eval_test else ["val"])
    run(a.dataset, a.task, a.processed, a.models, a.max_train_rows, splits,
        eval_only=a.eval_only, chunk_size=a.chunk_size)
