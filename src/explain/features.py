"""Integrated Gradients tren vector edge_attr cua canh target (x co dinh -- conditional attribution)."""

from __future__ import annotations

import time
from typing import Any

import torch
import torch.nn as nn
from captum.attr import IntegratedGradients
from torch_geometric.data import Data


class _TargetEdgeFeatureModel(nn.Module):
    """Captum input = vector [F] cua canh target; cac canh khac giu nguyen; x frozen."""

    def __init__(
        self,
        model: nn.Module,
        x: torch.Tensor,
        edge_index: torch.Tensor,
        edge_attr: torch.Tensor,
        edge_idx: int,
        target_class: int,
    ):
        super().__init__()
        self.model = model
        self.register_buffer("x_fixed", x.detach())
        self.register_buffer("edge_index", edge_index.detach())
        self.register_buffer("edge_attr_base", edge_attr.detach().clone())
        self.edge_idx = int(edge_idx)
        self.target_class = int(target_class)

    def forward(self, target_feat: torch.Tensor) -> torch.Tensor:
        # Captum co the them batch dim [1, F] hoac [n_steps, F] tuy version/goi.
        if target_feat.dim() == 1:
            feats = target_feat.unsqueeze(0)
        else:
            feats = target_feat
        scores = []
        for b in range(feats.size(0)):
            ea = self.edge_attr_base.clone()
            ea[self.edge_idx] = feats[b]
            logits = self.model(self.x_fixed, self.edge_index, ea)
            scores.append(logits[self.edge_idx, self.target_class])
        return torch.stack(scores, dim=0)


def explain_edge_features(
    model: nn.Module,
    graph: Data,
    edge_idx: int,
    feature_names: list[str],
    *,
    target_class: int | None = None,
    n_steps: int = 32,
    top_k: int = 10,
    raw_features: dict[str, float] | None = None,
) -> dict[str, Any]:
    """IG tren vector edge_attr[target]; baseline = 0 (mean sau StandardScaler)."""
    device = graph.x.device
    model = model.to(device).eval()

    with torch.no_grad():
        logits = model(graph.x, graph.edge_index, graph.edge_attr)
        if target_class is None:
            target_class = int(logits[edge_idx].argmax().item())
        base_logit = float(logits[edge_idx, target_class].item())

    wrapper = _TargetEdgeFeatureModel(
        model, graph.x, graph.edge_index, graph.edge_attr, edge_idx, target_class
    ).to(device)
    ig = IntegratedGradients(wrapper)

    inputs = graph.edge_attr[edge_idx].detach().clone().unsqueeze(0).requires_grad_(True)
    baselines = torch.zeros_like(inputs)

    started = time.perf_counter()
    attributions, delta = ig.attribute(
        inputs,
        baselines=baselines,
        n_steps=n_steps,
        return_convergence_delta=True,
    )
    elapsed = time.perf_counter() - started

    attr_vec = attributions.detach().float().cpu().view(-1)
    assert attr_vec.numel() == len(feature_names), (attr_vec.numel(), len(feature_names))
    assert torch.isfinite(attr_vec).all()

    abs_scores = attr_vec.abs()
    order = torch.argsort(abs_scores, descending=True).tolist()
    top = []
    for i in order[:top_k]:
        name = feature_names[i]
        item = {
            "feature": name,
            "attribution": float(attr_vec[i].item()),
            "abs_attribution": float(abs_scores[i].item()),
            "scaled_value": float(graph.edge_attr[edge_idx, i].detach().cpu().item()),
        }
        if raw_features and name in raw_features:
            item["raw_value"] = float(raw_features[name])
        top.append(item)

    delta_val = delta.detach()
    if hasattr(delta_val, "mean"):
        delta_val = float(delta_val.mean().item())
    else:
        delta_val = float(delta_val)

    return {
        "method": "IntegratedGradients",
        "reference": "zeros_after_standard_scaler_mean",
        "conditional": True,
        "x_frozen": True,
        "n_steps": n_steps,
        "seconds": elapsed,
        "target_edge_idx": int(edge_idx),
        "target_class": int(target_class),
        "base_logit": base_logit,
        "convergence_delta": delta_val,
        "attribution_l1": float(attr_vec.abs().sum().item()),
        "top_features": top,
        "attribution_vector": attr_vec,
        "limitation": (
            "Conditional attribution: x (node features, gom ca trung binh edge_attr) co dinh. "
            "IG chi doi vector edge_attr cua canh target; cac canh khac va x giu nguyen. "
            "Khong giai thich lai phan node aggregate khi edge_attr target doi."
        ),
    }
