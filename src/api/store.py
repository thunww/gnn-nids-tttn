"""Luu prediction/alert, khử trùng uid, snapshot graph cho XAI (Phase 04)."""

from __future__ import annotations

import json
import threading
import time
from collections import OrderedDict
from dataclasses import asdict, dataclass, field
from pathlib import Path
from typing import Any

import torch


@dataclass
class AlertRecord:
    alert_id: str
    window_id: str
    edge_idx: int
    uid: str
    ts: str | None
    src: str
    dst: str
    proto: str | None
    pred_class_id: int
    pred_class_name: str
    class_proba: float
    attack_proba: float
    created_mono: float
    created_wall: float


def _endpoint_key(value: str) -> tuple[str, int]:
    host, sep, port = str(value).rpartition(":")
    if not sep:
        return (str(value).casefold(), -1)
    try:
        return (host.casefold(), int(port))
    except ValueError:
        return (str(value).casefold(), -1)


def _ts_key(alert: AlertRecord) -> float:
    try:
        return float(alert.ts) if alert.ts not in (None, "") else float("-inf")
    except ValueError:
        return float("-inf")


def _alert_haystack(alert: AlertRecord) -> str:
    return " ".join(
        (
            alert.src,
            alert.dst,
            alert.pred_class_name,
            alert.proto or "",
            alert.alert_id,
        )
    ).casefold()


_ALERT_SORTS = {
    "ts": _ts_key,
    "src": lambda alert: _endpoint_key(alert.src),
    "dst": lambda alert: _endpoint_key(alert.dst),
    "class": lambda alert: alert.pred_class_name.casefold(),
    "score": lambda alert: alert.class_proba,
}


class AlertStore:
    def __init__(self, persist_dir: Path, max_snapshots: int = 64):
        self.persist_dir = Path(persist_dir)
        self.persist_dir.mkdir(parents=True, exist_ok=True)
        self.alerts_path = self.persist_dir / "alerts.jsonl"
        self.max_snapshots = max_snapshots
        self._lock = threading.Lock()
        self._seen_uids: set[str] = set()
        self._alerts: list[AlertRecord] = []
        # window_id -> {graph, feature_names, class_names, edge_meta}
        self._snapshots: OrderedDict[str, dict[str, Any]] = OrderedDict()
        self._alert_seq = 0

    def save_snapshot(
        self,
        window_id: str,
        graph: torch.nn.Module | object,
        feature_names: list[str],
        class_names: dict[int, str],
        result_rows: list[dict],
    ) -> None:
        with self._lock:
            self._snapshots[window_id] = {
                "graph": graph,
                "feature_names": feature_names,
                "class_names": class_names,
                "rows": result_rows,
                "saved_at": time.time(),
            }
            while len(self._snapshots) > self.max_snapshots:
                self._snapshots.popitem(last=False)

    def get_snapshot(self, window_id: str) -> dict[str, Any] | None:
        with self._lock:
            return self._snapshots.get(window_id)

    def add_alert_if_new(self, *, window_id: str, edge_idx: int, row: dict) -> AlertRecord | None:
        """Khử trùng theo uid (hoặc src-dst-ts). Tra ve alert moi hoac None neu trung."""
        uid = str(row.get("uid") or "")
        key = uid if uid and uid != "-" else (
            f"{row.get('IPV4_SRC_ADDR')}:{row.get('L4_SRC_PORT')}->"
            f"{row.get('IPV4_DST_ADDR')}:{row.get('L4_DST_PORT')}@{row.get('ts')}"
        )
        with self._lock:
            if key in self._seen_uids:
                return None
            self._seen_uids.add(key)
            self._alert_seq += 1
            alert = AlertRecord(
                alert_id=f"a{self._alert_seq}",
                window_id=window_id,
                edge_idx=int(edge_idx),
                uid=uid,
                ts=str(row.get("ts")) if row.get("ts") is not None else None,
                src=f"{row.get('IPV4_SRC_ADDR')}:{row.get('L4_SRC_PORT')}",
                dst=f"{row.get('IPV4_DST_ADDR')}:{row.get('L4_DST_PORT')}",
                proto=str(row.get("proto")) if row.get("proto") is not None else None,
                pred_class_id=int(row["pred_class_id"]),
                pred_class_name=str(row["pred_class_name"]),
                class_proba=float(row["class_proba"]),
                attack_proba=float(row["pred_proba"]),
                created_mono=time.monotonic(),
                created_wall=time.time(),
            )
            self._alerts.append(alert)
            with open(self.alerts_path, "a", encoding="utf-8") as f:
                f.write(json.dumps(asdict(alert), ensure_ascii=False) + "\n")
            return alert

    def list_alerts(self, limit: int = 100) -> list[dict]:
        with self._lock:
            return [asdict(a) for a in self._alerts[-limit:]]

    def page_alerts(
        self,
        page: int = 1,
        page_size: int = 12,
        q: str = "",
        sort: str = "ts",
        order: str = "desc",
    ) -> dict:
        """Loc va sap xep tren toan bo hang doi, roi moi cat trang. page bat dau tu 1."""
        sort = sort if sort in _ALERT_SORTS else "ts"
        order = "asc" if order == "asc" else "desc"
        needle = (q or "").strip().casefold()
        page_size = min(100, max(1, int(page_size)))
        page = max(1, int(page))
        with self._lock:
            unique = len(self._alerts)
            rows = list(self._alerts)
        if needle:
            rows = [a for a in rows if needle in _alert_haystack(a)]
        rows.sort(key=_ALERT_SORTS[sort], reverse=(order == "desc"))
        total = len(rows)
        pages = max(1, (total + page_size - 1) // page_size) if total else 1
        if page > pages:
            page = pages
        start = (page - 1) * page_size
        chunk = rows[start : start + page_size]
        return {
            "alerts": [asdict(a) for a in chunk],
            "page": page,
            "page_size": page_size,
            "total": total,
            "unique": unique,
            "pages": pages,
            "q": (q or "").strip(),
            "sort": sort,
            "order": order,
        }

    def get_alert(self, alert_id: str) -> AlertRecord | None:
        with self._lock:
            for a in self._alerts:
                if a.alert_id == alert_id:
                    return a
            return None

    @property
    def unique_alerts(self) -> int:
        with self._lock:
            return len(self._alerts)
