"""Do do on dinh cua giai thich (Phase 03): lap lai giai thich va so sanh ket qua.

Hai khia canh, hai cach do (khong dung chung mot con so):

1. Cau truc (GNNExplainer, edge_mask): GNNExplainer toi uu mask ngau nhien khoi tao, nen ket qua
   phu thuoc seed. Chay lai voi nhieu seed tren CUNG mot canh, do do trung cua top-k canh ngu canh
   (Jaccard) va tuong quan hang cua toan bo edge_mask (Spearman).
2. Dac trung (Integrated Gradients): IG la tat dinh cho mot dau vao, nen "on dinh" duoc do bang
   do nhay voi nhieu nho: cong nhieu Gaussian (don vi sau StandardScaler) vao 39 dac trung cua canh
   dich roi so sanh voi giai thich goc (Spearman cua |attribution|, Jaccard cua top-k dac trung).

Day la do on dinh/ben vung (robustness), KHONG phai do dung dan cua giai thich.
"""

from __future__ import annotations

import random
from itertools import combinations
from typing import Any

import numpy as np
import torch
from scipy.stats import spearmanr
from torch_geometric.data import Data

from explain.features import explain_edge_features
from explain.structure import explain_structure


def _set_seed(seed: int) -> None:
    random.seed(seed)
    np.random.seed(seed)
    torch.manual_seed(seed)
    if torch.cuda.is_available():
        torch.cuda.manual_seed_all(seed)


def jaccard(a: set, b: set) -> float:
    if not a and not b:
        return 1.0
    return len(a & b) / len(a | b)


def rank_corr(u: np.ndarray, v: np.ndarray) -> float:
    """Spearman; hang so (hai vector hang so) khong xac dinh -> nan."""
    u, v = np.asarray(u, dtype=float), np.asarray(v, dtype=float)
    if np.ptp(u) == 0 or np.ptp(v) == 0:
        return float("nan")
    return float(spearmanr(u, v).statistic)


def _nanmean(values: list[float]) -> float:
    arr = np.asarray(values, dtype=float)
    return float(np.nanmean(arr)) if np.isfinite(arr).any() else float("nan")


def structure_stability(
    model: torch.nn.Module,
    graph: Data,
    edge_idx: int,
    *,
    seeds: list[int],
    epochs: int = 40,
    top_k: int = 10,
) -> dict[str, Any]:
    """Chay GNNExplainer voi tung seed tren cung mot canh dich; do do tuong dong giua cac lan chay."""
    if len(seeds) < 2:
        raise ValueError("can it nhat 2 seed")
    top_sets: list[set[int]] = []
    masks: list[np.ndarray] = []
    for seed in seeds:
        _set_seed(seed)
        res = explain_structure(model, graph, edge_idx, epochs=epochs, top_k=top_k)
        top_sets.append({c["edge_idx"] for c in res["top_context_edges"]})
        mask = res["edge_mask"].cpu().numpy().astype(float)
        mask[edge_idx] = np.nan  # canh dich luon duoc giu, khong tinh vao xep hang ngu canh
        masks.append(mask)

    pairs = list(combinations(range(len(seeds)), 2))
    keep = ~np.isnan(masks[0])
    jac = [jaccard(top_sets[i], top_sets[j]) for i, j in pairs]
    rho = [rank_corr(masks[i][keep], masks[j][keep]) for i, j in pairs]
    top1 = []
    for i, j in pairs:
        # canh dau bang: dung thu tu giam dan theo mask de lay canh manh nhat cua moi lan chay
        a = int(np.nanargmax(masks[i])) if np.isfinite(masks[i]).any() else -1
        b = int(np.nanargmax(masks[j])) if np.isfinite(masks[j]).any() else -1
        top1.append(float(a == b))
    return {
        "n_seeds": len(seeds),
        "top_k": top_k,
        "jaccard_topk_mean": float(np.mean(jac)),
        "jaccard_topk_min": float(np.min(jac)),
        "spearman_mask_mean": _nanmean(rho),
        "top1_edge_agreement": float(np.mean(top1)),
        "n_context_edges_found": [len(s) for s in top_sets],
    }


def feature_stability(
    model: torch.nn.Module,
    graph: Data,
    edge_idx: int,
    feature_names: list[str],
    *,
    noise_std: float = 0.1,
    n_trials: int = 5,
    seed: int = 42,
    n_steps: int = 32,
    top_k: int = 10,
) -> dict[str, Any]:
    """IG tren dau vao nhieu: so sanh voi giai thich goc (cung lop duoc giai thich)."""
    base = explain_edge_features(model, graph, edge_idx, feature_names, n_steps=n_steps, top_k=top_k)
    cls = int(base["target_class"])
    base_abs = base["attribution_vector"].abs().numpy()
    base_top = set(np.argsort(-base_abs)[:top_k].tolist())

    gen = torch.Generator().manual_seed(seed)
    rhos, jacs, same_top1, class_kept = [], [], [], []
    for _ in range(n_trials):
        g2 = graph.clone()
        noise = torch.randn(g2.edge_attr.size(1), generator=gen) * noise_std
        g2.edge_attr = g2.edge_attr.clone()
        g2.edge_attr[edge_idx] = g2.edge_attr[edge_idx] + noise.to(g2.edge_attr.device)
        with torch.no_grad():
            pred = int(model(g2.x, g2.edge_index, g2.edge_attr)[edge_idx].argmax().item())
        feat = explain_edge_features(
            model, g2, edge_idx, feature_names, target_class=cls, n_steps=n_steps, top_k=top_k
        )
        a = feat["attribution_vector"].abs().numpy()
        rhos.append(rank_corr(base_abs, a))
        jacs.append(jaccard(base_top, set(np.argsort(-a)[:top_k].tolist())))
        same_top1.append(float(int(np.argmax(a)) == int(np.argmax(base_abs))))
        class_kept.append(float(pred == cls))
    return {
        "noise_std": noise_std,
        "n_trials": n_trials,
        "top_k": top_k,
        "spearman_abs_attr_mean": _nanmean(rhos),
        "jaccard_topk_mean": float(np.mean(jacs)),
        "top1_feature_agreement": float(np.mean(same_top1)),
        "prediction_kept_rate": float(np.mean(class_kept)),
        "top_feature": feature_names[int(np.argmax(base_abs))],
    }
