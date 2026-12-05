"""Doc metadata flow tu raw_test.parquet (IP:port, Attack, feature goc)."""

from __future__ import annotations

import json
from pathlib import Path

import pandas as pd

from etl.config import IDENTIFIER_COLS
from etl.protocol import FLOW_ID_COL


def load_contract(ds_dir: Path) -> dict:
    return json.loads((ds_dir / "contract.json").read_text(encoding="utf-8"))


def feature_names(contract: dict) -> list[str]:
    return list(contract["feature_cols"])


def load_raw_test_index(raw_test_path: Path, columns: list[str] | None = None) -> pd.DataFrame:
    """Nap raw_test, index theo flow_id de tra cuu nhanh."""
    df = pd.read_parquet(raw_test_path, columns=columns)
    if FLOW_ID_COL not in df.columns:
        raise KeyError(f"Thieu {FLOW_ID_COL} trong {raw_test_path}")
    return df.set_index(FLOW_ID_COL, drop=False)


def flow_meta(raw_index: pd.DataFrame, flow_id: int, feature_cols: list[str]) -> dict:
    """Tra metadata + gia tri feature goc cho mot flow_id."""
    if FLOW_ID_COL in raw_index.columns:
        matches = raw_index.loc[raw_index[FLOW_ID_COL] == flow_id]
    else:
        matches = raw_index.loc[[flow_id]] if flow_id in raw_index.index else raw_index.iloc[0:0]
    if matches.empty:
        return {"flow_id": int(flow_id), "found": False}
    row = matches.iloc[0]

    def _py(v):
        if v is None:
            return None
        if hasattr(v, "item"):
            try:
                return v.item()
            except (ValueError, AttributeError):
                pass
        if isinstance(v, (str, bool)):
            return v
        if isinstance(v, float):
            return float(v)
        if isinstance(v, int):
            return int(v)
        # numpy scalar / pandas types
        try:
            return int(v)
        except (TypeError, ValueError):
            try:
                return float(v)
            except (TypeError, ValueError):
                return str(v)

    meta = {
        "flow_id": int(flow_id),
        "found": True,
        "src": f"{row['IPV4_SRC_ADDR']}:{int(row['L4_SRC_PORT'])}",
        "dst": f"{row['IPV4_DST_ADDR']}:{int(row['L4_DST_PORT'])}",
        "attack": str(row.get("Attack", "")),
        "label": _py(row["Label"]) if "Label" in row.index else None,
        "target_multiclass": _py(row["target_multiclass"]) if "target_multiclass" in row.index else None,
        "features_raw": {name: float(row[name]) for name in feature_cols if name in row.index},
    }
    for col in IDENTIFIER_COLS:
        meta[col] = _py(row[col]) if col in row.index else None
    return meta
