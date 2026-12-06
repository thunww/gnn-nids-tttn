"""Cau hinh Phase 04 -- doc tu bien moi truong (co default lab cu)."""

from __future__ import annotations

import os
from dataclasses import dataclass
from pathlib import Path


def _env(name: str, default: str) -> str:
    return os.environ.get(name, default)


def _env_float(name: str, default: float) -> float:
    return float(os.environ.get(name, default))


def _env_int(name: str, default: int) -> int:
    return int(os.environ.get(name, default))


@dataclass
class RealtimeConfig:
    dataset: str = "nf-cse-cic-ids2018-v2"
    task: str = "multiclass"
    processed_dir: Path = Path("data/processed_v2")
    runs_dir: Path = Path("runs")
    run_name: str = "graphsage_cb_seed42"
    conn_log: Path = Path("/opt/zeek/logs/current/conn.log")
    replay_from_start: bool = False
    window_size: int | None = None  # None = lay tu contract (CSE-CIC = 2000)
    window_overlap: float = 0.5
    allow_partial: bool = False  # True = suy luan ca cua so chua du 2000 flow
    window_timeout_sec: float = 30.0
    min_partial_window: int = 64
    queue_maxsize: int = 5000
    poll_interval: float = 0.5
    persist_dir: Path = Path("results/graduation/realtime")
    monitor_ip: str = "192.168.207.200"
    dashboard_port: str = "8000"
    victim_ip: str = "192.168.207.199"
    attacker_ip: str = "192.168.207.194"
    xai_gnn_epochs: int = 20
    xai_ig_steps: int = 24
    host: str = "0.0.0.0"
    port: int = 8000

    @property
    def ds_dir(self) -> Path:
        return self.processed_dir / self.dataset

    @property
    def bundle_path(self) -> Path:
        return self.runs_dir / self.dataset / self.task / self.run_name / "best_bundle.pt"

    @classmethod
    def from_env(cls) -> "RealtimeConfig":
        return cls(
            dataset=_env("NIDS_DATASET", "nf-cse-cic-ids2018-v2"),
            task=_env("NIDS_TASK", "multiclass"),
            processed_dir=Path(_env("NIDS_PROCESSED", "data/processed_v2")),
            runs_dir=Path(_env("NIDS_RUNS", "runs")),
            run_name=_env("NIDS_RUN_NAME", "graphsage_cb_seed42"),
            conn_log=Path(_env("NIDS_CONN_LOG", "/opt/zeek/logs/current/conn.log")),
            replay_from_start=_env("NIDS_REPLAY", "0") in ("1", "true", "True"),
            window_size=(_env_int("NIDS_WINDOW_SIZE", 0) or None),
            window_overlap=_env_float("NIDS_WINDOW_OVERLAP", 0.5),
            allow_partial=_env("NIDS_ALLOW_PARTIAL", "0") in ("1", "true", "True"),
            window_timeout_sec=_env_float("NIDS_WINDOW_TIMEOUT", 30.0),
            min_partial_window=_env_int("NIDS_MIN_PARTIAL", 64),
            queue_maxsize=_env_int("NIDS_QUEUE_MAX", 5000),
            poll_interval=_env_float("NIDS_POLL", 0.5),
            persist_dir=Path(_env("NIDS_PERSIST", "results/graduation/realtime")),
            monitor_ip=_env("NIDS_MONITOR_IP", "192.168.207.200"),
            dashboard_port=_env("NIDS_DASHBOARD_PORT", "8000"),
            victim_ip=_env("NIDS_VICTIM_IP", "192.168.207.199"),
            attacker_ip=_env("NIDS_ATTACKER_IP", "192.168.207.194"),
            xai_gnn_epochs=_env_int("NIDS_XAI_EPOCHS", 20),
            xai_ig_steps=_env_int("NIDS_XAI_IG_STEPS", 24),
            host=_env("NIDS_HOST", "0.0.0.0"),
            port=_env_int("NIDS_PORT", 8000),
        )
