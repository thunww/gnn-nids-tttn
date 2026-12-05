"""Manifest 1 phien thu lab (capture_id / run_id)."""

from __future__ import annotations

import json
from dataclasses import asdict, dataclass, field
from datetime import datetime, timezone
from pathlib import Path
from typing import Any


@dataclass
class TimeWindow:
    """Khoang thoi gian su kien (epoch seconds, Zeek ts)."""

    start_ts: float
    end_ts: float
    label: str  # Benign | Attack | unknown
    scenario_phase: str  # pre | attack | post
    dst_ports: list[int] = field(default_factory=list)
    notes: str = ""


@dataclass
class LabManifest:
    capture_id: str
    scenario_id: str  # B0, S1..S4
    run_id: str
    split: str  # lab-train | lab-val | lab-test
    attacker_ip: str
    victim_ip: str
    monitor_ip: str
    mode: str  # live | zeek_replay | packet_replay
    model_bundle: str
    window_size: int
    feature_profile: str = "zeek_approx_v1"
    tools: dict[str, str] = field(default_factory=dict)
    limits: dict[str, Any] = field(default_factory=dict)
    windows: list[TimeWindow] = field(default_factory=list)
    created_utc: str = field(default_factory=lambda: datetime.now(timezone.utc).isoformat())
    notes: str = ""

    def to_dict(self) -> dict:
        d = asdict(self)
        return d

    def save(self, path: Path) -> None:
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(json.dumps(self.to_dict(), indent=2, ensure_ascii=False), encoding="utf-8")

    @classmethod
    def load(cls, path: Path) -> "LabManifest":
        raw = json.loads(Path(path).read_text(encoding="utf-8"))
        windows = [TimeWindow(**w) for w in raw.pop("windows", [])]
        return cls(windows=windows, **raw)


def default_topology() -> dict[str, str]:
    return {
        "attacker_ip": "192.168.207.194",
        "victim_ip": "192.168.207.199",
        "monitor_ip": "192.168.207.200",
    }
