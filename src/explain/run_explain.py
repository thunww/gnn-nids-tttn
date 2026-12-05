"""Phase 03 CLI: giai thich E-GraphSAGE multiclass tren CSE-CIC.

    python src/explain/run_explain.py --dataset nf-cse-cic-ids2018-v2 --n-cases 24 --seed 42
"""

from __future__ import annotations

import argparse
import json
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
import networkx as nx
import pandas as pd
import torch

from explain.cases import load_predictions, select_cases
from explain.evaluate import structural_fidelity
from explain.features import explain_edge_features
from explain.io_meta import feature_names, flow_meta, load_contract, load_raw_test_index
from explain.locate import build_flow_index, load_located_graph
from explain.structure import build_structure_explainer, explain_structure, predict_edge
from models.train_gnn_v2 import load_bundle, resolve_graphs

DEFAULT_PROCESSED = Path("data/processed_v2")
DEFAULT_RUNS = Path("runs")


def parse_args(argv: list[str] | None = None) -> argparse.Namespace:
    p = argparse.ArgumentParser(description="Phase 03 XAI for E-GraphSAGE edge classifier")
    p.add_argument("--dataset", default="nf-cse-cic-ids2018-v2")
    p.add_argument("--task", default="multiclass", choices=["multiclass", "binary"])
    p.add_argument("--processed", type=Path, default=DEFAULT_PROCESSED)
    p.add_argument("--runs-dir", type=Path, default=DEFAULT_RUNS)
    p.add_argument("--run-name", default="graphsage_cb_seed42")
    p.add_argument("--n-cases", type=int, default=24)
    p.add_argument("--seed", type=int, default=42)
    p.add_argument("--gnn-epochs", type=int, default=40)
    p.add_argument("--top-k", type=int, default=10)
    p.add_argument("--ig-steps", type=int, default=32)
    p.add_argument("--device", default=None)
    p.add_argument("--max-figures", type=int, default=6)
    return p.parse_args(argv)


def _tensor_to_list(obj):
    if torch.is_tensor(obj):
        return obj.detach().cpu().tolist()
    return obj


def _native(v):
    if torch.is_tensor(v):
        return _tensor_to_list(v)
    if hasattr(v, "item") and not isinstance(v, (bytes, str)):
        try:
            return v.item()
        except (ValueError, AttributeError):
            pass
    if isinstance(v, dict):
        return {kk: _native(vv) for kk, vv in v.items()}
    if isinstance(v, (list, tuple)):
        return [_native(x) for x in v]
    if isinstance(v, (str, bool)) or v is None:
        return v
    if isinstance(v, float):
        return float(v)
    if isinstance(v, int):
        return int(v)
    try:
        return int(v)
    except (TypeError, ValueError):
        try:
            return float(v)
        except (TypeError, ValueError):
            return str(v)


def _jsonable(d: dict) -> dict:
    out = {}
    for k, v in d.items():
        if k in {"edge_mask", "attribution_vector"}:
            continue  # qua lon / luu rieng neu can
        out[k] = _native(v)
    return out


def plot_feature_bar(top_features: list[dict], title: str, path: Path) -> None:
    names = [f["feature"] for f in reversed(top_features)]
    vals = [f["attribution"] for f in reversed(top_features)]
    colors = ["#c0392b" if v < 0 else "#2980b9" for v in vals]
    fig, ax = plt.subplots(figsize=(8, 4.5))
    ax.barh(names, vals, color=colors)
    ax.axvline(0, color="#333", lw=0.8)
    ax.set_title(title)
    ax.set_xlabel("IG attribution (conditional, x frozen)")
    fig.tight_layout()
    fig.savefig(path, dpi=120)
    plt.close(fig)


def plot_subgraph(
    edge_index: torch.Tensor,
    target_idx: int,
    context: list[dict],
    node_ids: list[int],
    title: str,
    path: Path,
) -> None:
    ctx_set = {c["edge_idx"] for c in context}
    g = nx.DiGraph()
    g.add_nodes_from(node_ids)
    ei = edge_index.cpu()
    for e in range(ei.size(1)):
        u, v = int(ei[0, e]), int(ei[1, e])
        if u in node_ids and v in node_ids:
            g.add_edge(u, v, target=(e == target_idx), context=(e in ctx_set))
    pos = nx.spring_layout(g, seed=42)
    fig, ax = plt.subplots(figsize=(7, 5))
    nx.draw_networkx_nodes(g, pos, node_size=280, node_color="#ecf0f1", edgecolors="#2c3e50", ax=ax)
    nx.draw_networkx_labels(g, pos, font_size=7, ax=ax)
    # edges
    for u, v, data in g.edges(data=True):
        if data.get("target"):
            style, color, w = "solid", "#c0392b", 2.5
        elif data.get("context"):
            style, color, w = "solid", "#2980b9", 2.0
        else:
            style, color, w = "dotted", "#bdc3c7", 0.8
        nx.draw_networkx_edges(g, pos, edgelist=[(u, v)], edge_color=color, width=w, style=style, arrows=True, ax=ax)
    ax.set_title(title)
    ax.axis("off")
    fig.tight_layout()
    fig.savefig(path, dpi=120)
    plt.close(fig)


def main(argv: list[str] | None = None) -> int:
    args = parse_args(argv)
    device = torch.device(args.device or ("cuda" if torch.cuda.is_available() else "cpu"))
    ds_dir = args.processed / args.dataset
    run_dir = args.runs_dir / args.dataset / args.task / args.run_name
    bundle_path = run_dir / "best_bundle.pt"
    pred_path = run_dir / "test_predictions.parquet"
    out_dir = Path("results/graduation") / f"{args.dataset}_{args.task}_{args.run_name}" / "explanations"
    out_dir.mkdir(parents=True, exist_ok=True)
    fig_dir = out_dir / "figures"
    fig_dir.mkdir(exist_ok=True)

    contract = load_contract(ds_dir)
    feats = feature_names(contract)
    graph_dir, meta, _ = resolve_graphs(ds_dir, args.task)
    class_names = {int(k): v for k, v in meta["label_mapping"]["class_names"].items()}

    print(f"[xai] device={device} dataset={args.dataset} task={args.task}")
    print(f"[xai] bundle={bundle_path}")
    model, bundle = load_bundle(bundle_path, device=device)
    assert bundle["feature_hash"] == contract["feature_hash"], "feature_hash mismatch"

    cache = out_dir / "flow_index_local.json"
    print("[xai] building flow index from local test shards...")
    t0 = time.perf_counter()
    index = build_flow_index(graph_dir, split="test", cache_path=cache)
    print(f"[xai] indexed {len(index)} unique flows in {time.perf_counter()-t0:.1f}s")

    pred = load_predictions(pred_path)
    cases = select_cases(pred, index, class_names, n_cases=args.n_cases, seed=args.seed)
    cases.to_csv(out_dir / "selected_cases.csv", index=False)
    print(f"[xai] selected {len(cases)} cases")

    raw_cols = ["flow_id", "IPV4_SRC_ADDR", "L4_SRC_PORT", "IPV4_DST_ADDR", "L4_DST_PORT", "Label", "Attack", "target_multiclass", *feats]
    raw_index = load_raw_test_index(ds_dir / "raw_test.parquet", columns=raw_cols)

    explainer = build_structure_explainer(model, epochs=args.gnn_epochs)
    rows = []
    fidelity_rows = []
    n_fig = 0

    for i, row in cases.iterrows():
        fid = int(row["flow_id"])
        loc = index[fid]
        graph, edge_idx, expected_fid = load_located_graph(graph_dir, loc, device=device)
        assert expected_fid == fid, (expected_fid, fid)

        meta_flow = flow_meta(raw_index, fid, feats)
        pred_class, logits = predict_edge(model, graph, edge_idx)
        # dung lop duoc giai thich = lop mo hinh du doan tren cua so nay
        explained_class = pred_class

        print(f"[xai] case {i+1}/{len(cases)} flow={fid} true={row['true_name']} pred_win={class_names.get(pred_class, pred_class)}")

        struct = explain_structure(
            model, graph, edge_idx, epochs=args.gnn_epochs, top_k=args.top_k, explainer=explainer
        )
        feat = explain_edge_features(
            model,
            graph,
            edge_idx,
            feats,
            target_class=explained_class,
            n_steps=args.ig_steps,
            top_k=args.top_k,
            raw_features=meta_flow.get("features_raw"),
        )
        fidel = structural_fidelity(
            model,
            graph,
            edge_idx,
            explained_class,
            struct["top_context_edges"],
            k=args.top_k,
            seed=args.seed,
        )

        case_doc = {
            "flow_id": fid,
            "location": {
                "shard": loc.shard,
                "graph_idx": loc.graph_idx,
                "edge_idx": edge_idx,
            },
            "y_true": int(row["y_true"]),
            "y_pred_table": int(row["y_pred"]),
            "y_pred_window": pred_class,
            "true_name": row["true_name"],
            "pred_name_table": row["pred_name"],
            "pred_name_window": class_names.get(pred_class, str(pred_class)),
            "case_type": row["case_type"],
            "explained_class": explained_class,
            "explained_class_name": class_names.get(explained_class, str(explained_class)),
            "window_logits_top": {
                class_names.get(int(j), str(int(j))): float(logits[j].item())
                for j in torch.argsort(logits, descending=True)[:5].tolist()
            },
            "flow_meta": {k: v for k, v in meta_flow.items() if k != "features_raw"},
            "structure": _jsonable(struct),
            "features": _jsonable(feat),
            "fidelity": fidel,
        }
        case_path = out_dir / f"case_{fid}.json"
        case_path.write_text(json.dumps(_native(case_doc), indent=2, ensure_ascii=False), encoding="utf-8")

        rows.append(
            {
                "flow_id": fid,
                "case_type": row["case_type"],
                "true_name": row["true_name"],
                "pred_name_table": row["pred_name"],
                "pred_name_window": class_names.get(pred_class, str(pred_class)),
                "src": meta_flow.get("src"),
                "dst": meta_flow.get("dst"),
                "attack": meta_flow.get("attack"),
                "struct_seconds": struct["seconds"],
                "ig_seconds": feat["seconds"],
                "ig_l1": feat["attribution_l1"],
                "top_feature": feat["top_features"][0]["feature"] if feat["top_features"] else None,
                "necessity_drop": fidel["necessity_drop"],
                "random_necessity_drop_mean": fidel["random_necessity_drop_mean"],
                "sufficiency_score": fidel["sufficiency_score"],
                "sparsity": fidel["sparsity"],
            }
        )
        fidelity_rows.append({"flow_id": fid, **fidel})

        if n_fig < args.max_figures:
            plot_feature_bar(
                feat["top_features"],
                f"flow {fid} | {row['true_name']} → pred {class_names.get(pred_class, pred_class)}",
                fig_dir / f"features_{fid}.png",
            )
            plot_subgraph(
                graph.edge_index,
                edge_idx,
                struct["top_context_edges"],
                struct["subgraph_node_ids"][:80],
                f"flow {fid} subgraph (red=target, blue=top context)",
                fig_dir / f"subgraph_{fid}.png",
            )
            n_fig += 1

        # giai phong RAM
        del graph
        if device.type == "cuda":
            torch.cuda.empty_cache()

    summary = pd.DataFrame(rows)
    summary.to_csv(out_dir / "summary.csv", index=False)
    pd.DataFrame(fidelity_rows).to_csv(out_dir / "fidelity_table.csv", index=False)

    report = {
        "dataset": args.dataset,
        "task": args.task,
        "run": args.run_name,
        "bundle": str(bundle_path),
        "n_cases": len(summary),
        "device": str(device),
        "gnnexplainer_epochs": args.gnn_epochs,
        "ig_steps": args.ig_steps,
        "top_k": args.top_k,
        "struct_seconds_p50": float(summary["struct_seconds"].median()) if len(summary) else None,
        "ig_seconds_p50": float(summary["ig_seconds"].median()) if len(summary) else None,
        "necessity_drop_mean": float(summary["necessity_drop"].mean()) if len(summary) else None,
        "random_necessity_drop_mean": float(summary["random_necessity_drop_mean"].mean()) if len(summary) else None,
        "limitations": [
            "Conditional IG with x frozen",
            "edge_mask != 39-feature importance",
            "Direct edge_attr path into classifier may weaken structural mask effect",
            "Cases limited to local test shards",
        ],
    }
    (out_dir / "run_meta.json").write_text(json.dumps(report, indent=2), encoding="utf-8")
    print(f"[xai] done -> {out_dir}")
    print(json.dumps(report, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
