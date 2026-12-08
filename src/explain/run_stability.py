"""Phase 03: do on dinh cua giai thich tren CUNG cac case da giai thich (selected_cases.csv).

    python src/explain/run_stability.py --dataset nf-cse-cic-ids2018-v2 \
        --processed data/processed_v2 --runs-dir runs --n-seeds 5

Can: best_bundle.pt, contract.json, cac shard test (graphs/multiclass/test_shard_*.pt) va
selected_cases.csv (mac dinh trong results/graduation/<run>/explanations/). Ket qua ghi canh do:
stability.csv (tung case) va stability_summary.json.
"""

from __future__ import annotations

import argparse
import json
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import numpy as np
import pandas as pd
import torch

from explain.io_meta import feature_names, load_contract
from explain.locate import build_flow_index, load_located_graph
from explain.stability import feature_stability, structure_stability
from models.train_gnn_v2 import load_bundle, resolve_graphs

DEFAULT_PROCESSED = Path("data/processed_v2")
DEFAULT_RUNS = Path("runs")


def parse_args(argv: list[str] | None = None) -> argparse.Namespace:
    p = argparse.ArgumentParser(description="Do on dinh giai thich GNNExplainer / Integrated Gradients")
    p.add_argument("--dataset", default="nf-cse-cic-ids2018-v2")
    p.add_argument("--task", default="multiclass", choices=["multiclass", "binary"])
    p.add_argument("--processed", type=Path, default=DEFAULT_PROCESSED)
    p.add_argument("--runs-dir", type=Path, default=DEFAULT_RUNS)
    p.add_argument("--run-name", default="graphsage_cb_seed42")
    p.add_argument("--cases-csv", type=Path, default=None, help="mac dinh: selected_cases.csv cua lan giai thich truoc")
    p.add_argument("--out-dir", type=Path, default=None)
    p.add_argument("--n-seeds", type=int, default=5, help="so seed GNNExplainer cho moi case")
    p.add_argument("--gnn-epochs", type=int, default=40, help="giu bang so epoch luc giai thich (run_meta.json)")
    p.add_argument("--top-k", type=int, default=10)
    p.add_argument("--ig-steps", type=int, default=32)
    p.add_argument("--noise-std", type=float, default=0.1, help="do lech chuan nhieu (don vi sau StandardScaler)")
    p.add_argument("--n-trials", type=int, default=5, help="so lan them nhieu cho IG")
    p.add_argument("--limit", type=int, default=None, help="chi chay N case dau (chay thu)")
    p.add_argument("--seed", type=int, default=42)
    p.add_argument("--device", default=None)
    return p.parse_args(argv)


def summarize(df: pd.DataFrame) -> dict:
    out = {"n_cases": int(len(df))}
    for col in df.columns:
        if col in {"flow_id", "true_name", "case_type", "top_feature"}:
            continue
        s = pd.to_numeric(df[col], errors="coerce").dropna()
        if len(s):
            out[col] = {"mean": float(s.mean()), "median": float(s.median()), "min": float(s.min()), "max": float(s.max())}
    return out


def main(argv: list[str] | None = None) -> int:
    args = parse_args(argv)
    device = torch.device(args.device or ("cuda" if torch.cuda.is_available() else "cpu"))
    ds_dir = args.processed / args.dataset
    run_dir = args.runs_dir / args.dataset / args.task / args.run_name
    expl_dir = Path("results/graduation") / f"{args.dataset}_{args.task}_{args.run_name}" / "explanations"
    cases_csv = args.cases_csv or (expl_dir / "selected_cases.csv")
    out_dir = args.out_dir or expl_dir
    out_dir.mkdir(parents=True, exist_ok=True)

    contract = load_contract(ds_dir)
    feats = feature_names(contract)
    graph_dir, _, _ = resolve_graphs(ds_dir, args.task)
    model, bundle = load_bundle(run_dir / "best_bundle.pt", device=device)
    assert bundle["feature_hash"] == contract["feature_hash"], "feature_hash mismatch"

    cases = pd.read_csv(cases_csv)
    if args.limit:
        cases = cases.head(args.limit)
    print(f"[stab] {len(cases)} case tu {cases_csv} | device={device}")

    index = build_flow_index(graph_dir, split="test", cache_path=out_dir / "flow_index_local.json")
    rows = []
    for i, row in cases.iterrows():
        fid = int(row["flow_id"])
        if fid not in index:
            print(f"[stab] bo qua flow {fid}: khong co trong shard test")
            continue
        graph, edge_idx, expected = load_located_graph(graph_dir, index[fid], device=device)
        assert expected == fid
        t0 = time.perf_counter()
        st = structure_stability(
            model, graph, edge_idx, seeds=[args.seed + k for k in range(args.n_seeds)],
            epochs=args.gnn_epochs, top_k=args.top_k,
        )
        ft = feature_stability(
            model, graph, edge_idx, feats, noise_std=args.noise_std, n_trials=args.n_trials,
            seed=args.seed, n_steps=args.ig_steps, top_k=args.top_k,
        )
        rows.append({
            "flow_id": fid,
            "true_name": row.get("true_name"),
            "case_type": row.get("case_type"),
            "struct_jaccard_topk": st["jaccard_topk_mean"],
            "struct_jaccard_topk_min": st["jaccard_topk_min"],
            "struct_spearman_mask": st["spearman_mask_mean"],
            "struct_top1_agreement": st["top1_edge_agreement"],
            "feat_spearman_abs_attr": ft["spearman_abs_attr_mean"],
            "feat_jaccard_topk": ft["jaccard_topk_mean"],
            "feat_top1_agreement": ft["top1_feature_agreement"],
            "feat_prediction_kept": ft["prediction_kept_rate"],
            "top_feature": ft["top_feature"],
            "seconds": time.perf_counter() - t0,
        })
        print(f"[stab] {len(rows)}/{len(cases)} flow={fid} struct_jac={st['jaccard_topk_mean']:.2f} "
              f"feat_rho={ft['spearman_abs_attr_mean']:.2f}", flush=True)
        del graph
        if device.type == "cuda":
            torch.cuda.empty_cache()

    df = pd.DataFrame(rows)
    df.to_csv(out_dir / "stability.csv", index=False)
    summary = {
        "dataset": args.dataset, "task": args.task, "run": args.run_name,
        "n_seeds": args.n_seeds, "gnn_epochs": args.gnn_epochs, "top_k": args.top_k,
        "noise_std": args.noise_std, "n_trials": args.n_trials, "ig_steps": args.ig_steps,
        "metrics": summarize(df) if len(df) else {},
        "notes": [
            "Cau truc: GNNExplainer lap lai voi nhieu seed tren cung canh; Jaccard cua top-k va Spearman cua edge_mask.",
            "Dac trung: IG tat dinh, nen do do nhay voi nhieu Gaussian tren 39 dac trung cua canh dich.",
            "Day la do ben vung, khong phai do dung dan cua giai thich.",
        ],
    }
    (out_dir / "stability_summary.json").write_text(json.dumps(summary, indent=2, ensure_ascii=False), encoding="utf-8")
    print(json.dumps(summary["metrics"], indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
