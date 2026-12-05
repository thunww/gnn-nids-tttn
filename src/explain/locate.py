"""Tim flow_id trong cac graph shard local -> (shard, graph_idx, edge_idx)."""

from __future__ import annotations

import json
from dataclasses import asdict, dataclass
from pathlib import Path

import torch

from models.train_gnn_v2 import load_shard, shard_paths


@dataclass(frozen=True)
class FlowLocation:
    shard: str
    graph_idx: int
    edge_idx: int
    window_size: int
    y: int


def build_flow_index(graph_dir: Path, split: str = "test", cache_path: Path | None = None) -> dict[int, FlowLocation]:
    """Quet moi shard, giu LAN XUAT HIEN DAU TIEN cua moi flow_id (cua so som hon)."""
    if cache_path is not None and cache_path.exists():
        raw = json.loads(cache_path.read_text(encoding="utf-8"))
        return {int(k): FlowLocation(**v) for k, v in raw.items()}

    index: dict[int, FlowLocation] = {}
    for path in shard_paths(graph_dir, split):
        graphs = load_shard(path)
        for gi, g in enumerate(graphs):
            if not hasattr(g, "flow_id"):
                continue
            fids = g.flow_id.tolist()
            ys = g.y.tolist()
            for ei, fid in enumerate(fids):
                fid = int(fid)
                if fid in index:
                    continue
                index[fid] = FlowLocation(
                    shard=path.name,
                    graph_idx=gi,
                    edge_idx=ei,
                    window_size=int(g.edge_attr.size(0)),
                    y=int(ys[ei]),
                )
        del graphs
    if cache_path is not None:
        cache_path.parent.mkdir(parents=True, exist_ok=True)
        serial = {str(k): asdict(v) for k, v in index.items()}
        cache_path.write_text(json.dumps(serial), encoding="utf-8")
    return index


def load_located_graph(
    graph_dir: Path,
    loc: FlowLocation,
    split: str = "test",
    device: torch.device | str = "cpu",
):
    """Nap dung 1 graph chua flow; tra ve (graph tren device, edge_idx)."""
    path = graph_dir / loc.shard
    if not path.exists():
        # cho phep shard_paths resolve
        matches = [p for p in shard_paths(graph_dir, split) if p.name == loc.shard]
        if not matches:
            raise FileNotFoundError(f"Khong tim thay shard {loc.shard} trong {graph_dir}")
        path = matches[0]
    graphs = load_shard(path)
    g = graphs[loc.graph_idx]
    expected = int(g.flow_id[loc.edge_idx].item())
    del graphs
    g = g.to(device)
    return g, loc.edge_idx, expected
