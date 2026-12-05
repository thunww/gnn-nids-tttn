"""Chon tap flow de giai thich tu test_predictions + index shard local."""

from __future__ import annotations

from pathlib import Path

import pandas as pd

from explain.locate import FlowLocation
from etl.protocol import FLOW_ID_COL


# Muc tieu uu tien (class_id multiclass CSE-CIC)
PREFERRED_CORRECT = [
    (0, "Benign", 4),
    (11, "FTP-BruteForce", 2),
    (14, "SSH-Bruteforce", 2),
    (1, "Bot", 2),
    (4, "DDOS attack-HOIC", 2),
    (8, "DoS attacks-Hulk", 2),
    (6, "DDoS attacks-LOIC-HTTP", 2),
]
PREFERRED_WRONG = [
    (12, 0, "Infilteration->Benign", 4),  # y_true, y_pred, tag, n
    (2, 4, "BruteForce-Web->HOIC", 2),
    (7, 8, "GoldenEye->Hulk", 2),
    (10, 6, "Slowloris->LOIC-HTTP", 2),
]


def load_predictions(path: Path) -> pd.DataFrame:
    return pd.read_parquet(path)


def select_cases(
    pred: pd.DataFrame,
    index: dict[int, FlowLocation],
    class_names: dict[int, str],
    n_cases: int = 24,
    seed: int = 42,
) -> pd.DataFrame:
    """Chon ~n_cases flow co trong index local: dung + sai, uu tien lop lab/XAI."""
    local = pred[pred[FLOW_ID_COL].isin(index.keys())].copy()
    if local.empty:
        raise RuntimeError("Khong co prediction nao nam trong shard local -- kiem tra test shards")

    local["correct"] = local["y_true"] == local["y_pred"]
    rng = pd.Series(dtype=object)
    picked: list[pd.DataFrame] = []
    used: set[int] = set()

    def take(frame: pd.DataFrame, n: int) -> pd.DataFrame:
        frame = frame[~frame[FLOW_ID_COL].isin(used)]
        if frame.empty or n <= 0:
            return frame.iloc[0:0]
        sample = frame.sample(n=min(n, len(frame)), random_state=seed)
        used.update(sample[FLOW_ID_COL].tolist())
        return sample

    for y_true, _name, n in PREFERRED_CORRECT:
        sub = local[(local["y_true"] == y_true) & local["correct"]]
        picked.append(take(sub, n))

    for y_true, y_pred, _tag, n in PREFERRED_WRONG:
        sub = local[(local["y_true"] == y_true) & (local["y_pred"] == y_pred) & ~local["correct"]]
        picked.append(take(sub, n))

    out = pd.concat([p for p in picked if len(p)], ignore_index=True) if picked else local.iloc[0:0]

    # Bo sung neu thieu: uu tien wrong con lai, roi correct con lai
    if len(out) < n_cases:
        need = n_cases - len(out)
        rest_wrong = take(local[~local["correct"]], need)
        out = pd.concat([out, rest_wrong], ignore_index=True)
    if len(out) < n_cases:
        need = n_cases - len(out)
        rest_ok = take(local[local["correct"]], need)
        out = pd.concat([out, rest_ok], ignore_index=True)

    out = out.head(n_cases).copy()
    out["true_name"] = out["y_true"].map(lambda i: class_names.get(int(i), str(i)))
    out["pred_name"] = out["y_pred"].map(lambda i: class_names.get(int(i), str(i)))
    out["case_type"] = out["correct"].map(lambda c: "correct" if c else "wrong")
    _ = rng  # seed da dung qua sample
    return out.reset_index(drop=True)
