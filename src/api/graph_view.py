"""Tao payload do thi nho quanh canh target de ve tren dashboard."""

from __future__ import annotations

from typing import Any

import networkx as nx
import torch


def subgraph_payload(
    edge_index: torch.Tensor,
    target_idx: int,
    rows: list[dict],
    *,
    hops: int = 1,
    max_nodes: int = 40,
    highlight_edges: list[int] | None = None,
) -> dict[str, Any]:
    """Tra nodes/edges JSON + layout spring (toa do 0..1) de UI ve canvas."""
    ei = edge_index.cpu()
    e = ei.size(1)
    target_idx = int(target_idx)
    if target_idx < 0 or target_idx >= e:
        return {"nodes": [], "edges": [], "target_edge": None}

    src_t = int(ei[0, target_idx].item())
    dst_t = int(ei[1, target_idx].item())
    nodes = {src_t, dst_t}
    for _ in range(hops):
        frontier = set(nodes)
        for i in range(e):
            u, v = int(ei[0, i].item()), int(ei[1, i].item())
            if u in frontier or v in frontier:
                nodes.add(u)
                nodes.add(v)
            if len(nodes) >= max_nodes:
                break
        if len(nodes) >= max_nodes:
            break

    # map node -> label IP:port neu co trong rows
    node_label: dict[int, str] = {}
    for i, row in enumerate(rows):
        if i >= e:
            break
        u, v = int(ei[0, i].item()), int(ei[1, i].item())
        if u in nodes and u not in node_label:
            node_label[u] = f"{row.get('IPV4_SRC_ADDR')}:{row.get('L4_SRC_PORT')}"
        if v in nodes and v not in node_label:
            node_label[v] = f"{row.get('IPV4_DST_ADDR')}:{row.get('L4_DST_PORT')}"

    g = nx.DiGraph()
    for n in nodes:
        g.add_node(n, label=node_label.get(n, str(n)))
    hl = set(highlight_edges or [])
    edge_payload = []
    for i in range(e):
        u, v = int(ei[0, i].item()), int(ei[1, i].item())
        if u not in nodes or v not in nodes:
            continue
        g.add_edge(u, v)
        kind = "target" if i == target_idx else ("context" if i in hl else "other")
        edge_payload.append({"id": i, "source": u, "target": v, "kind": kind})

    pos = nx.spring_layout(g, seed=42) if g.number_of_nodes() else {}
    # normalize
    if pos:
        xs = [p[0] for p in pos.values()]
        ys = [p[1] for p in pos.values()]
        minx, maxx = min(xs), max(xs)
        miny, maxy = min(ys), max(ys)
        dx = max(maxx - minx, 1e-6)
        dy = max(maxy - miny, 1e-6)
        pos = {n: ((p[0] - minx) / dx, (p[1] - miny) / dy) for n, p in pos.items()}

    nodes_out = [
        {
            "id": n,
            "label": node_label.get(n, str(n)),
            "x": float(pos.get(n, (0.5, 0.5))[0]),
            "y": float(pos.get(n, (0.5, 0.5))[1]),
            "is_endpoint": n in (src_t, dst_t),
        }
        for n in nodes
    ]
    return {
        "nodes": nodes_out,
        "edges": edge_payload,
        "target_edge": target_idx,
        "endpoints": {"src_node": src_t, "dst_node": dst_t},
    }
