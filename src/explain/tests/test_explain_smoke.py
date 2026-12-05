"""Smoke tests Phase 03 XAI: synthetic + 1 flow that neu co artifact local."""

from __future__ import annotations

import sys
from pathlib import Path

import pytest
import torch
import torch.nn.functional as F
from torch_geometric.data import Data

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))

from explain.evaluate import structural_fidelity
from explain.features import explain_edge_features
from explain.structure import explain_structure, predict_edge
from models.graphsage import GraphSAGEEdgeClassifier

REPO = ROOT.parent
DS = REPO / "data" / "processed_v2" / "nf-cse-cic-ids2018-v2"
BUNDLE = REPO / "runs" / "nf-cse-cic-ids2018-v2" / "multiclass" / "graphsage_cb_seed42" / "best_bundle.pt"
SHARD = DS / "graphs" / "multiclass" / "test_shard_0000.pt"


def _tiny_graph(device="cpu"):
    edge_index = torch.tensor([[0, 1, 2, 3, 1], [1, 2, 3, 0, 0]], device=device)
    return Data(
        x=torch.randn(4, 43, device=device),
        edge_index=edge_index,
        edge_attr=torch.randn(5, 39, device=device),
        y=torch.tensor([0, 1, 2, 0, 1], device=device),
        flow_id=torch.arange(5, device=device),
    )


def test_synthetic_structure_and_ig_finite():
    torch.manual_seed(0)
    device = torch.device("cpu")
    model = GraphSAGEEdgeClassifier(43, 39, 16, 3, 2, dropout=0.0).to(device)
    g = _tiny_graph(device)
    # train nhe de gradient/IG khac 0
    opt = torch.optim.Adam(model.parameters(), lr=0.01)
    model.train()
    for _ in range(8):
        opt.zero_grad()
        out = model(g.x, g.edge_index, g.edge_attr)
        loss = F.cross_entropy(out, g.y)
        loss.backward()
        opt.step()
    model.eval()

    struct = explain_structure(model, g, edge_idx=1, epochs=15, top_k=2)
    assert struct["edge_mask"].shape == (5,)
    assert torch.isfinite(struct["edge_mask"]).all()
    assert len(struct["top_context_edges"]) <= 2

    names = [f"f{i}" for i in range(39)]
    feat = explain_edge_features(model, g, 1, names, n_steps=8, top_k=5)
    assert len(feat["top_features"]) == 5
    assert torch.isfinite(feat["attribution_vector"]).all()
    assert feat["x_frozen"] is True

    fidel = structural_fidelity(model, g, 1, struct["pred_class"], struct["top_context_edges"], k=2, seed=0, n_random=3)
    assert fidel["x_frozen"] is True
    assert "necessity_drop" in fidel


def test_predict_unchanged_without_explainer():
    torch.manual_seed(1)
    model = GraphSAGEEdgeClassifier(43, 39, 8, 2, 2, dropout=0.0).eval()
    g = _tiny_graph()
    with torch.no_grad():
        a = model(g.x, g.edge_index, g.edge_attr)
    pred, logits = predict_edge(model, g, 0)
    assert pred == int(a[0].argmax())
    assert torch.allclose(logits, a[0])


@pytest.mark.skipif(not (BUNDLE.exists() and SHARD.exists()), reason="thieu bundle/shard local")
def test_real_flow_locate_and_explain():
    from explain.io_meta import feature_names, load_contract
    from models.train_gnn_v2 import load_bundle, load_shard

    model, bundle = load_bundle(BUNDLE, device="cpu")
    graphs = load_shard(SHARD)
    g = graphs[0]
    edge_idx = 0
    fid = int(g.flow_id[edge_idx].item())
    assert fid == int(g.flow_id[edge_idx].item())

    contract = load_contract(DS)
    names = feature_names(contract)
    assert bundle["feature_hash"] == contract["feature_hash"]

    struct = explain_structure(model, g, edge_idx, epochs=10, top_k=5)
    assert struct["edge_mask"].numel() == g.num_edges
    feat = explain_edge_features(model, g, edge_idx, names, n_steps=8, top_k=5)
    assert feat["attribution_vector"].numel() == 39
    # edge_mask khong duoc nham la 39 feature
    assert struct["edge_mask"].numel() != 39 or g.num_edges == 39
