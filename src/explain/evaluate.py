"""Danh gia fidelity cau truc: necessity / sufficiency / random; sparsity; x frozen."""

from __future__ import annotations

from typing import Any

import numpy as np
import torch
import torch.nn as nn
from torch_geometric.data import Data


def _score_edge_subset(
    model: nn.Module,
    graph: Data,
    keep_indices: list[int],
    target_idx: int,
    target_class: int,
) -> float:
    """Forward tren tap canh con, giu nguyen x goc (frozen). Target phai nam trong keep_indices."""
    if target_idx not in keep_indices:
        raise ValueError("keep_indices phai chua target_idx")
    device = graph.x.device
    keep = torch.tensor(keep_indices, dtype=torch.long, device=device)
    edge_index = graph.edge_index[:, keep]
    edge_attr = graph.edge_attr[keep]
    new_target = int((keep == target_idx).nonzero(as_tuple=False).item())
    with torch.no_grad():
        logits = model(graph.x, edge_index, edge_attr)
        return float(logits[new_target, target_class].item())


def structural_fidelity(
    model: nn.Module,
    graph: Data,
    target_idx: int,
    target_class: int,
    top_context: list[dict[str, Any]],
    *,
    k: int | None = None,
    seed: int = 42,
    n_random: int = 5,
) -> dict[str, Any]:
    """Necessity: bo top-k context; sufficiency: chi giu target+top-k; so voi random cung k.

    x (node features) luon frozen -- khong tinh lai aggregate tu canh con.
    """
    e = graph.edge_attr.size(0)
    k = k if k is not None else len(top_context)
    context_ids = [int(c["edge_idx"]) for c in top_context[:k]]
    all_idx = list(range(e))

    base = _score_edge_subset(model, graph, all_idx, target_idx, target_class)

    # Necessity: bo top-k context, giu target + phan con lai
    drop_set = set(context_ids)
    keep_nec = [i for i in all_idx if i not in drop_set]
    if target_idx not in keep_nec:
        keep_nec.append(target_idx)
    score_nec = _score_edge_subset(model, graph, keep_nec, target_idx, target_class)
    necessity_drop = base - score_nec

    # Sufficiency: chi target + top-k context
    keep_suf = [target_idx] + context_ids
    # unique preserve order
    seen = set()
    keep_suf_u = []
    for i in keep_suf:
        if i not in seen:
            seen.add(i)
            keep_suf_u.append(i)
    score_suf = _score_edge_subset(model, graph, keep_suf_u, target_idx, target_class)
    sufficiency_retain = score_suf  # so voi base o summary

    # Random controls: bo k canh ngau nhien (khac target)
    rng = np.random.default_rng(seed)
    candidates = [i for i in all_idx if i != target_idx]
    rand_drops = []
    rand_sufs = []
    for _ in range(n_random):
        if len(candidates) < k:
            break
        chosen = rng.choice(candidates, size=k, replace=False).tolist()
        keep_r = [i for i in all_idx if i not in set(chosen)]
        rand_drops.append(base - _score_edge_subset(model, graph, keep_r, target_idx, target_class))
        keep_rs = [target_idx] + chosen
        rand_sufs.append(_score_edge_subset(model, graph, keep_rs, target_idx, target_class))

    sparsity = (1 + k) / e  # target + top-k / |E|

    return {
        "x_frozen": True,
        "k": k,
        "n_edges": e,
        "base_logit": base,
        "necessity_score": score_nec,
        "necessity_drop": necessity_drop,
        "sufficiency_score": score_suf,
        "sufficiency_gap_vs_base": base - score_suf,
        "random_necessity_drop_mean": float(np.mean(rand_drops)) if rand_drops else float("nan"),
        "random_necessity_drop_std": float(np.std(rand_drops)) if rand_drops else float("nan"),
        "random_sufficiency_mean": float(np.mean(rand_sufs)) if rand_sufs else float("nan"),
        "sparsity": sparsity,
        "note": (
            "Perturbation = cat tap canh + giu x goc. "
            "Khong tuong duong mask message-only hay rebuild node features."
        ),
    }
