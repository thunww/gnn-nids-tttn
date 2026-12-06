"""Phase 04: nap best_bundle multiclass + scaler/contract, suy luan 1 cua so Zeek."""

from __future__ import annotations

import json
import time
from dataclasses import dataclass
from pathlib import Path

import joblib
import pandas as pd
import torch
import torch.nn.functional as F

from api.zeek_convert import FEATURE_COLS, IDENTIFIER_COLS, convert_rows_to_dataframe, get_scaler_mean
from etl.config import LABEL_COL
from etl.scale import apply_scale
from graph.build_graph import build_graph
from models.train_gnn_v2 import load_bundle


@dataclass
class WindowPrediction:
    result: pd.DataFrame
    graph: object  # torch_geometric.data.Data tren CPU (snapshot XAI)
    model_latency: float
    processing_latency: float
    window_id: str
    feature_names: list[str]
    class_names: dict[int, str]
    benign_class_id: int


class RealtimeDetector:
    """Nap bundle + scaler 1 lan; predict multiclass; giu snapshot graph cho XAI."""

    def __init__(
        self,
        processed_dir: Path,
        dataset: str = "nf-cse-cic-ids2018-v2",
        bundle_path: Path | None = None,
        device: str | None = None,
    ):
        self.device = torch.device(device or ("cuda" if torch.cuda.is_available() else "cpu"))
        self.dataset = dataset
        self.ds_dir = Path(processed_dir) / dataset
        contract_path = self.ds_dir / "contract.json"
        if not contract_path.exists():
            raise FileNotFoundError(f"Thieu contract.json tai {contract_path}")

        self.contract = json.loads(contract_path.read_text(encoding="utf-8"))
        self.feature_names = list(self.contract["feature_cols"])
        if self.feature_names != FEATURE_COLS:
            raise ValueError(
                "Thu tu feature Zeek FEATURE_COLS khong khop contract.json -- "
                f"zeek={FEATURE_COLS[:3]}... contract={self.feature_names[:3]}..."
            )

        self.scaler = joblib.load(self.ds_dir / "scaler.joblib")
        self.upper_bound = joblib.load(self.ds_dir / "upper_bound.joblib")
        self.scaler_mean = get_scaler_mean(self.scaler)
        if list(self.scaler.feature_names_in_) != self.feature_names:
            raise ValueError("scaler.feature_names_in_ khong khop contract feature_cols")

        bundle_path = Path(bundle_path) if bundle_path else (
            Path("runs") / dataset / "multiclass" / "graphsage_cb_seed42" / "best_bundle.pt"
        )
        if not bundle_path.exists():
            raise FileNotFoundError(f"Thieu model bundle: {bundle_path}")

        self.model, self.bundle = load_bundle(bundle_path, device=self.device)
        if self.bundle.get("feature_hash") and self.bundle["feature_hash"] != self.contract.get("feature_hash"):
            raise ValueError(
                f"feature_hash mismatch bundle={self.bundle.get('feature_hash')} "
                f"contract={self.contract.get('feature_hash')}"
            )

        mapping = self.bundle.get("label_mapping") or self.contract["label_mappings"]["multiclass"]
        raw_names = mapping["class_names"]
        self.class_names = {int(k): v for k, v in raw_names.items()}
        self.benign_class_id = int(mapping.get("benign_class_id", 0))
        self.num_classes = int(mapping.get("num_classes", len(self.class_names)))
        cfg = self.bundle["model_config"]
        if int(cfg["num_classes"]) != self.num_classes:
            raise ValueError("num_classes bundle khong khop label_mapping")
        if int(cfg["edge_in_dim"]) != len(self.feature_names):
            raise ValueError("edge_in_dim khong khop so feature")

        self.bundle_path = bundle_path
        self.loaded = True
        self.window_counter = 0

    def predict_window(self, rows: list[dict], aux=None) -> WindowPrediction:
        t0 = time.perf_counter()
        if aux is not None:
            aux.refresh()
        raw_df = convert_rows_to_dataframe(rows, self.scaler_mean, aux)
        scaled_df = apply_scale(raw_df.copy(), FEATURE_COLS, self.scaler, self.upper_bound)
        scaled_df[LABEL_COL] = 0  # placeholder -- khong dung lam ground truth
        graph = build_graph(scaled_df, FEATURE_COLS).to(self.device)

        t_model = time.perf_counter()
        with torch.no_grad():
            logits = self.model(graph.x, graph.edge_index, graph.edge_attr)
            proba = F.softmax(logits, dim=1)
            pred = logits.argmax(dim=1)
        model_latency = time.perf_counter() - t_model

        pred_np = pred.cpu().numpy()
        proba_np = proba.cpu().numpy()
        attack_proba = 1.0 - proba_np[:, self.benign_class_id]
        is_attack = pred_np != self.benign_class_id

        result = raw_df[IDENTIFIER_COLS].copy()
        result["ts"] = [row.get("ts") for row in rows]
        result["uid"] = [row.get("uid") for row in rows]
        result["proto"] = [row.get("ip_proto") or row.get("proto") for row in rows]
        result["pred_label"] = pred_np  # class id (multiclass) -- giu ten cot cu cho UI cu
        result["pred_class_id"] = pred_np
        result["pred_class_name"] = [self.class_names.get(int(i), str(int(i))) for i in pred_np]
        result["pred_proba"] = attack_proba  # P(attack) = 1 - P(benign)
        result["class_proba"] = [float(proba_np[i, pred_np[i]]) for i in range(len(pred_np))]
        result["is_attack"] = is_attack

        self.window_counter += 1
        window_id = f"w{self.window_counter}_{int(time.time())}"
        processing_latency = time.perf_counter() - t0

        # Snapshot tren CPU de XAI / ve do thi -- khong giu GPU
        snap = graph.clone().cpu()
        return WindowPrediction(
            result=result,
            graph=snap,
            model_latency=model_latency,
            processing_latency=processing_latency,
            window_id=window_id,
            feature_names=self.feature_names,
            class_names=self.class_names,
            benign_class_id=self.benign_class_id,
        )
