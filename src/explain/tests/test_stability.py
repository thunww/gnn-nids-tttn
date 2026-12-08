"""Test Phase 03: do on dinh giai thich tren do thi tong hop (khong can artifact that)."""

from __future__ import annotations

import sys
from pathlib import Path

import numpy as np
import pytest
import torch
import torch.nn.functional as F
from torch_geometric.data import Data

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))

from explain.stability import feature_stability, jaccard, rank_corr, structure_stability
from models.graphsage import GraphSAGEEdgeClassifier


def _graph():
    ei = torch.tensor([[0, 1, 2, 3, 1, 2, 0, 3], [1, 2, 3, 0, 0, 1, 2, 1]])
    return Data(x=torch.randn(4, 43), edge_index=ei, edge_attr=torch.randn(8, 39), y=torch.tensor([0, 1, 2, 0, 1, 2, 0, 1]))


def _trained_model(g):
    torch.manual_seed(0)
    m = GraphSAGEEdgeClassifier(43, 39, 16, 3, 2, dropout=0.0)
    opt = torch.optim.Adam(m.parameters(), lr=0.01)
    m.train()
    for _ in range(10):
        opt.zero_grad()
        F.cross_entropy(m(g.x, g.edge_index, g.edge_attr), g.y).backward()
        opt.step()
    return m.eval()


def test_metric_helpers():
    assert jaccard({1, 2, 3}, {1, 2, 3}) == 1.0
    assert jaccard({1, 2}, {3, 4}) == 0.0
    assert jaccard(set(), set()) == 1.0
    assert rank_corr(np.arange(10), np.arange(10)) == pytest.approx(1.0)
    assert rank_corr(np.arange(10), -np.arange(10)) == pytest.approx(-1.0)
    assert np.isnan(rank_corr(np.ones(5), np.arange(5)))  # hang so -> khong xac dinh


def test_structure_stability_is_one_for_identical_seeds_and_bounded():
    g = _graph()
    model = _trained_model(g)
    same = structure_stability(model, g, edge_idx=1, seeds=[7, 7], epochs=10, top_k=3)
    assert same["jaccard_topk_mean"] == 1.0  # cung seed => cung ket qua (tat dinh)
    res = structure_stability(model, g, edge_idx=1, seeds=[1, 2, 3], epochs=10, top_k=3)
    assert 0.0 <= res["jaccard_topk_min"] <= res["jaccard_topk_mean"] <= 1.0
    assert -1.0 <= res["spearman_mask_mean"] <= 1.0
    assert res["n_seeds"] == 3


def test_feature_stability_zero_noise_is_perfect_and_noise_changes_it():
    g = _graph()
    model = _trained_model(g)
    names = [f"f{i}" for i in range(39)]
    zero = feature_stability(model, g, 1, names, noise_std=0.0, n_trials=2, n_steps=8, top_k=5)
    assert zero["spearman_abs_attr_mean"] > 0.999 and zero["jaccard_topk_mean"] == 1.0
    assert zero["prediction_kept_rate"] == 1.0
    big = feature_stability(model, g, 1, names, noise_std=5.0, n_trials=3, n_steps=8, top_k=5)
    assert big["jaccard_topk_mean"] <= zero["jaccard_topk_mean"]
    assert 0.0 <= big["prediction_kept_rate"] <= 1.0
