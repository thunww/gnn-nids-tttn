import json
import numpy as np
import pandas as pd

from etl.protocol import build_label_mapping
from models.train_baseline_v2 import _full_proba, run, task_metrics


def test_task_metrics_handles_absent_class_without_crash():
    m = build_label_mapping(pd.Series(["Analysis", "Benign", "DoS"]), "multiclass")
    m["class_names"] = {int(k): v for k, v in m["class_names"].items()}
    y_true = np.array([1, 1, 2, 2])  # lop 0 (Analysis) vang o tap danh gia
    y_pred = np.array([1, 1, 2, 1])
    proba = np.array([[0.1, 0.8, 0.1], [0.1, 0.8, 0.1], [0.1, 0.1, 0.8], [0.1, 0.6, 0.3]])
    r = task_metrics(y_true, y_pred, proba, m)
    assert r["per_class"]["Analysis"]["support"] == 0
    assert 0 < r["f1_macro"] < 1  # trung binh chi tren lop co mat


def test_full_proba_pads_classes_missing_in_train():
    class Fake:
        classes_ = np.array([0, 2])
        def predict_proba(self, X):
            return np.array([[0.3, 0.7]])
    p = _full_proba(Fake(), None, 3)
    assert p.shape == (1, 3) and p[0, 1] == 0 and p[0, 2] == 0.7


def test_run_streaming_subsample_and_multi_splits(tmp_path):
    ds_name = "nf-unsw-nb15-v2"
    ds_dir = tmp_path / ds_name
    ds_dir.mkdir(parents=True)
    feats = ["f0", "f1"]
    rng = np.random.default_rng(7)
    n_tr, n_va, n_te = 40, 20, 20
    n = n_tr + n_va + n_te
    df = pd.DataFrame({
        "flow_id": np.arange(n, dtype="int64"),
        "f0": rng.normal(size=n).astype("float32"),
        "f1": rng.normal(size=n).astype("float32"),
        "split": ["train"] * n_tr + ["val"] * n_va + ["test"] * n_te,
        "target_binary": ([0, 1] * (n // 2)),
    })
    df.to_parquet(ds_dir / "flows.parquet", index=False)
    pd.DataFrame({"flow_id": [41, 61], "split": ["val", "test"]}).to_parquet(
        ds_dir / "novel_flow_ids.parquet", index=False
    )
    mapping = build_label_mapping(pd.Series(["Benign", "Generic"]), "binary")
    (ds_dir / "contract.json").write_text(json.dumps({
        "feature_cols": feats,
        "feature_hash": "deadbeef",
        "label_mappings": {"binary": mapping},
    }), encoding="utf-8")

    res = run(ds_name, "binary", tmp_path, ["xgboost"], max_train_rows=20,
              eval_splits=["val", "test"], chunk_size=7)
    assert set(res) == {"val", "test"}
    assert res["val"]["train_rows_used"] == 20 and res["val"]["train_rows_full"] == 40
    assert res["val"]["subsampled"] is True
    assert (ds_dir / "models" / "binary" / "baseline_metrics_val.json").exists()
    assert (ds_dir / "models" / "binary" / "baseline_metrics_test.json").exists()

    only_test = run(ds_name, "binary", tmp_path, ["xgboost"], max_train_rows=20,
                    eval_splits="test", eval_only=True, chunk_size=7)
    assert only_test["eval_split"] == "test"
    assert only_test["models"]["xgboost"]["novel_only"]["rows"] == 1
