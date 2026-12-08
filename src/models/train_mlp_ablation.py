"""Ablation: MLP chi dung 39 dac trung canh (khong do thi, khong message passing).

Train va danh gia tren CUNG split (flows.parquet, cot `split`) va CUNG Class-Balanced
loss (beta=0.999) nhu E-GraphSAGE (train_gnn_v2.py) de do dong gop cua ngu canh do thi.
Doc streaming tung row-group tu Parquet nen ton < 300 MB RAM.
"""

from __future__ import annotations

import argparse
import gc
import json
import random
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import numpy as np
import pandas as pd
import pyarrow.parquet as pq
import torch
import torch.nn as nn
import torch.nn.functional as F

from etl.protocol import FLOW_ID_COL, SPLIT_COL, TARGET_COLS, load_mapping
from models.gnn_config import CB_BETA, WEIGHT_DECAY
from models.train_baseline_v2 import task_metrics


class EdgeOnlyMLP(nn.Module):
    """MLP phan loai canh thuan tuy (chi nhan edge_attr, khong co node/graph)."""

    def __init__(self, edge_in_dim: int, hidden_dim: int, num_classes: int, dropout: float = 0.4):
        super().__init__()
        self.net = nn.Sequential(
            nn.Linear(edge_in_dim, hidden_dim),
            nn.ReLU(),
            nn.Dropout(dropout),
            nn.Linear(hidden_dim, hidden_dim),
            nn.ReLU(),
            nn.Dropout(dropout),
            nn.Linear(hidden_dim, num_classes),
        )

    def forward(self, x: torch.Tensor) -> torch.Tensor:
        return self.net(x)


def set_seed(seed: int) -> None:
    random.seed(seed)
    np.random.seed(seed)
    torch.manual_seed(seed)


def _split_row_groups(pf: pq.ParquetFile, split: str) -> list[int]:
    rgs = []
    for rg in range(pf.num_row_groups):
        col = pf.read_row_group(rg, columns=[SPLIT_COL]).column(0).to_pylist()
        if split in col:
            rgs.append(rg)
    return rgs


def _read_rg_tensors(
    pf: pq.ParquetFile, rg: int, split: str, feats: list[str], target_col: str, with_ids: bool = False
):
    """Doc 1 row-group cua split. with_ids=True tra them mang flow_id (cung thu tu hang)."""
    cols = feats + [target_col, SPLIT_COL] + ([FLOW_ID_COL] if with_ids else [])
    tbl = pf.read_row_group(rg, columns=cols)
    sp = tbl.column(SPLIT_COL).to_numpy(zero_copy_only=False)
    mask = sp == split
    if not mask.any():
        empty = (torch.empty((0, len(feats)), dtype=torch.float32), torch.empty((0,), dtype=torch.long))
        return (*empty, np.empty((0,), dtype=np.int64)) if with_ids else empty
    X = np.empty((int(mask.sum()), len(feats)), dtype=np.float32)
    for j, c in enumerate(feats):
        arr = tbl.column(c).to_numpy(zero_copy_only=False)
        X[:, j] = arr[mask]
    y = tbl.column(target_col).to_numpy(zero_copy_only=False)[mask].astype(np.int64)
    if with_ids:
        ids = tbl.column(FLOW_ID_COL).to_numpy(zero_copy_only=False)[mask].astype(np.int64)
        return torch.from_numpy(X), torch.from_numpy(y), ids
    return torch.from_numpy(X), torch.from_numpy(y)


def _cb_weights(counts: np.ndarray, beta: float = CB_BETA) -> torch.Tensor:
    c = np.clip(counts.astype(np.float64), 1.0, None)
    w = (1.0 - beta) / (1.0 - np.power(beta, c))
    w = w / w.mean()
    return torch.tensor(w, dtype=torch.float32)


@torch.no_grad()
def evaluate_split(
    model: nn.Module,
    pf: pq.ParquetFile,
    rgs: list[int],
    split: str,
    feats: list[str],
    target_col: str,
    mapping: dict,
    batch_size: int = 32768,
    collect: bool = False,
):
    """collect=False: (metrics, y_true, y_pred). collect=True: them proba va flow_id
    (metrics, y_true, y_pred, proba, ids) de tinh metric tren tap con (vd flow moi)."""
    model.eval()
    ys, preds, probs, id_parts = [], [], [], []
    for rg in rgs:
        if collect:
            X, y, ids_rg = _read_rg_tensors(pf, rg, split, feats, target_col, with_ids=True)
        else:
            X, y = _read_rg_tensors(pf, rg, split, feats, target_col)
        if len(y) == 0:
            continue
        for start in range(0, len(y), batch_size):
            xb = X[start : start + batch_size]
            logits = model(xb)
            p = F.softmax(logits, dim=1)
            preds.append(logits.argmax(dim=1).numpy())
            probs.append(p.numpy())
        ys.append(y.numpy())
        if collect:
            id_parts.append(ids_rg)
        del X, y
    y_true = np.concatenate(ys)
    y_pred = np.concatenate(preds)
    proba = np.concatenate(probs)
    metrics = task_metrics(y_true, y_pred, proba, mapping)
    if collect:
        return metrics, y_true, y_pred, proba, np.concatenate(id_parts)
    return metrics, y_true, y_pred


def novel_only_metrics(
    y_true: np.ndarray, y_pred: np.ndarray, proba: np.ndarray, ids: np.ndarray, novel_ids: np.ndarray, mapping: dict
) -> dict:
    """Metric tren cac flow 'moi' (vector dac trung khong xuat hien o train) -- cung dinh nghia
    voi baseline_metrics_*.json va test_metrics.json cua GNN ('novel_only')."""
    mask = np.isin(ids, novel_ids)
    out = {"flows": int(mask.sum())}
    if mask.any():
        m = task_metrics(y_true[mask], y_pred[mask], proba[mask], mapping)
        m.pop("per_class", None)
        out.update(m)
    return out


def load_novel_test_ids(path: Path) -> np.ndarray:
    nv = pd.read_parquet(path)
    return nv.loc[nv[SPLIT_COL] == "test", FLOW_ID_COL].to_numpy(dtype=np.int64)


def main() -> int:
    p = argparse.ArgumentParser(description="Edge-only MLP ablation matching E-GraphSAGE split and CB loss")
    p.add_argument("--dataset", default="nf-cse-cic-ids2018-v2")
    p.add_argument("--task", default="multiclass", choices=["binary", "multiclass"])
    p.add_argument("--processed", type=Path, default=Path("data/processed_v2"))
    p.add_argument("--out-dir", type=Path, default=None)
    p.add_argument("--seed", type=int, default=42)
    p.add_argument("--hidden-dim", type=int, default=128)
    p.add_argument("--dropout", type=float, default=0.4)
    p.add_argument("--lr", type=float, default=1e-3)
    p.add_argument("--batch-size", type=int, default=8192)
    p.add_argument("--epochs", type=int, default=12)
    p.add_argument("--patience", type=int, default=4)
    p.add_argument("--novel-ids", type=Path, default=None,
                   help="novel_flow_ids.parquet (mac dinh: <processed>/<dataset>/novel_flow_ids.parquet)")
    p.add_argument("--eval-only", action="store_true",
                   help="bo qua train: nap <out-dir>/best.pt, danh gia test (+ flow moi), ghi de test_metrics.json")
    args = p.parse_args()

    set_seed(args.seed)
    ds_dir = args.processed / args.dataset
    contract = json.loads((ds_dir / "contract.json").read_text(encoding="utf-8"))
    feats = list(contract["feature_cols"])
    mapping = load_mapping(contract, args.task)
    target_col = TARGET_COLS[args.task]
    num_classes = int(mapping["num_classes"])

    out_dir = args.out_dir or (Path("runs") / args.dataset / args.task / f"mlp_edge_ablation_seed{args.seed}")
    out_dir.mkdir(parents=True, exist_ok=True)

    pf = pq.ParquetFile(ds_dir / "flows.parquet")
    train_rgs = _split_row_groups(pf, "train")
    val_rgs = _split_row_groups(pf, "val")
    test_rgs = _split_row_groups(pf, "test")

    best_path = out_dir / "best.pt"
    model = EdgeOnlyMLP(len(feats), args.hidden_dim, num_classes, args.dropout)

    prev_path = out_dir / "test_metrics.json"
    prev = json.loads(prev_path.read_text(encoding="utf-8")) if (args.eval_only and prev_path.exists()) else {}

    best_f1 = -1.0
    best_epoch = int(prev.get("best_epoch", 0))
    bad = 0
    history = list(prev.get("history", []))
    train_flows = int(prev.get("train_flows", 0))

    if args.eval_only:
        if not best_path.exists():
            raise FileNotFoundError(f"--eval-only can {best_path} (checkpoint tot nhat da luu luc train)")
        print(f"[mlp] eval-only: nap {best_path}")
        epoch_range = range(0)
    else:
        # Compute exact class counts from train split
        counts = np.zeros(num_classes, dtype=np.int64)
        for rg in train_rgs:
            _, y = _read_rg_tensors(pf, rg, "train", [], target_col)
            if len(y) > 0:
                counts += np.bincount(y.numpy(), minlength=num_classes)
        weights = _cb_weights(counts)
        train_flows = int(counts.sum())
        print(f"[mlp] train_flows={train_flows}, train_rgs={len(train_rgs)}, val_rgs={len(val_rgs)}, test_rgs={len(test_rgs)}")
        opt = torch.optim.Adam(model.parameters(), lr=args.lr, weight_decay=WEIGHT_DECAY)
        criterion = nn.CrossEntropyLoss(weight=weights)
        epoch_range = range(1, args.epochs + 1)

    for epoch in epoch_range:
        t0 = time.perf_counter()
        model.train()
        total_loss = 0.0
        total_n = 0
        rg_order = list(train_rgs)
        random.Random(args.seed + epoch).shuffle(rg_order)
        for rg in rg_order:
            X, y = _read_rg_tensors(pf, rg, "train", feats, target_col)
            n = len(y)
            if n == 0:
                continue
            perm = torch.randperm(n)
            for start in range(0, n, args.batch_size):
                idx = perm[start : start + args.batch_size]
                xb, yb = X[idx], y[idx]
                opt.zero_grad()
                loss = criterion(model(xb), yb)
                loss.backward()
                opt.step()
                total_loss += float(loss.item()) * len(yb)
                total_n += len(yb)
            del X, y, perm
        train_loss = total_loss / max(1, total_n)

        val_m, _, _ = evaluate_split(model, pf, val_rgs, "val", feats, target_col, mapping)
        val_f1 = val_m["f1_macro"]
        dt = time.perf_counter() - t0
        history.append({"epoch": epoch, "train_loss": train_loss, "val_acc": val_m["accuracy"], "val_f1_macro": val_f1, "sec": dt})
        print(f"Epoch {epoch:02d} ({dt:.1f}s): loss={train_loss:.4f} val_acc={val_m['accuracy']:.4f} val_f1={val_f1:.4f}", flush=True)

        if val_f1 > best_f1:
            best_f1 = val_f1
            best_epoch = epoch
            bad = 0
            torch.save(model.state_dict(), best_path)
        else:
            bad += 1
            if bad >= args.patience:
                print(f"Early stopping at epoch {epoch} (best epoch {best_epoch}, val_f1={best_f1:.4f})")
                break
        gc.collect()

    model.load_state_dict(torch.load(best_path, map_location="cpu", weights_only=True))
    test_m, y_true, y_pred, proba, ids = evaluate_split(
        model, pf, test_rgs, "test", feats, target_col, mapping, collect=True
    )
    novel_path = args.novel_ids or (ds_dir / "novel_flow_ids.parquet")
    novel_m = None
    if novel_path.exists():
        novel_m = novel_only_metrics(y_true, y_pred, proba, ids, load_novel_test_ids(novel_path), mapping)
        print(f"[mlp] novel-only test: {novel_m['flows']} flow, f1_macro={novel_m.get('f1_macro', float('nan')):.4f}")
    else:
        print(f"[mlp] canh bao: khong co {novel_path}, bo qua metric flow moi")
    out = {
        "model": "EdgeOnlyMLP",
        "dataset": args.dataset,
        "task": args.task,
        "seed": args.seed,
        "hidden_dim": args.hidden_dim,
        "dropout": args.dropout,
        "best_epoch": best_epoch,
        "train_flows": train_flows,
        "history": history,
        "full_test": test_m,
    }
    if novel_m is not None:
        out["novel_only"] = novel_m
    (out_dir / "test_metrics.json").write_text(json.dumps(out, indent=2), encoding="utf-8")
    print(
        f"[TEST] EdgeOnlyMLP seed={args.seed}: acc={test_m['accuracy']:.4f}, "
        f"prec_macro={test_m['precision_macro']:.4f}, rec_macro={test_m['recall_macro']:.4f}, "
        f"f1_macro={test_m['f1_macro']:.4f}, mcc={test_m['mcc']:.4f}"
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
