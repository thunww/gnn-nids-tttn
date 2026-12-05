"""Giai thich cau truc bang PyG GNNExplainer (edge_mask), khong phai 39 feature."""

from __future__ import annotations

import time
from typing import Any

import torch
from torch_geometric.data import Data
from torch_geometric.explain import Explainer, GNNExplainer


def build_structure_explainer(model: torch.nn.Module, epochs: int = 50) -> Explainer:
    model.eval()
    return Explainer(
        model=model,
        algorithm=GNNExplainer(epochs=epochs),
        explanation_type="model",
        node_mask_type="attributes",
        edge_mask_type="object",
        model_config={
            "mode": "multiclass_classification",
            "task_level": "edge",
            "return_type": "raw",
        },
    )


@torch.no_grad()
def predict_edge(model: torch.nn.Module, graph: Data, edge_idx: int) -> tuple[int, torch.Tensor]:
    logits = model(graph.x, graph.edge_index, graph.edge_attr)
    row = logits[edge_idx]
    return int(row.argmax().item()), row.detach()


def topk_context_edges(edge_mask: torch.Tensor, target_idx: int, k: int = 10) -> list[dict[str, Any]]:
    """Top-k canh ngu canh (loai target). edge_mask: [E]."""
    scores = edge_mask.detach().float().cpu()
    order = torch.argsort(scores, descending=True).tolist()
    out = []
    for ei in order:
        if ei == target_idx:
            continue
        score = float(scores[ei])
        if score <= 0:
            continue
        out.append({"edge_idx": int(ei), "mask_score": score})
        if len(out) >= k:
            break
    return out


def hop_subgraph_nodes(edge_index: torch.Tensor, target_idx: int, hops: int = 2) -> set[int]:
    src = int(edge_index[0, target_idx].item())
    dst = int(edge_index[1, target_idx].item())
    nodes = {src, dst}
    ei = edge_index.cpu()
    for _ in range(hops):
        frontier = set(nodes)
        for e in range(ei.size(1)):
            u, v = int(ei[0, e].item()), int(ei[1, e].item())
            if u in frontier or v in frontier:
                nodes.add(u)
                nodes.add(v)
    return nodes


def explain_structure(
    model: torch.nn.Module,
    graph: Data,
    edge_idx: int,
    *,
    epochs: int = 50,
    top_k: int = 10,
    explainer: Explainer | None = None,
) -> dict[str, Any]:
    """Chay GNNExplainer cho 1 canh target. Tra edge_mask + top-k context + runtime."""
    device = graph.x.device
    model = model.to(device).eval()
    explainer = explainer or build_structure_explainer(model, epochs=epochs)

    pred_class, logits = predict_edge(model, graph, edge_idx)
    started = time.perf_counter()
    explanation = explainer(
        graph.x,
        graph.edge_index,
        edge_attr=graph.edge_attr,
        index=edge_idx,
    )
    elapsed = time.perf_counter() - started

    edge_mask = explanation.edge_mask.detach()
    assert edge_mask.shape[0] == graph.edge_attr.size(0)
    assert torch.isfinite(edge_mask).all()

    context = topk_context_edges(edge_mask, edge_idx, k=top_k)
    nodes = hop_subgraph_nodes(graph.edge_index, edge_idx, hops=2)
    src = int(graph.edge_index[0, edge_idx].item())
    dst = int(graph.edge_index[1, edge_idx].item())

    return {
        "method": "GNNExplainer",
        "epochs": epochs,
        "seconds": elapsed,
        "target_edge_idx": int(edge_idx),
        "target_endpoints": {"src_node": src, "dst_node": dst},
        "pred_class": pred_class,
        "pred_logit": float(logits[pred_class].item()),
        "edge_mask": edge_mask.cpu(),
        "target_mask_score": float(edge_mask[edge_idx].item()),
        "top_context_edges": context,
        "subgraph_node_ids": sorted(nodes),
        "n_nodes_subgraph": len(nodes),
        "limitation": (
            "edge_mask la tam quan trong cau truc message-passing; "
            "KHONG phai importance 39 feature NetFlow. "
            "Classifier van nhan edge_attr truc tiep nen mask canh co the tac dong yeu."
        ),
    }
