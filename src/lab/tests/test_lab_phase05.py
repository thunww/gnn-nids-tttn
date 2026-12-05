from __future__ import annotations

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))

from lab.generate_fixtures import _write_scenario
from lab.ground_truth import coverage_stats, label_conn_log
from lab.manifest import LabManifest
from lab.taxonomy import SCENARIO_SPEC


def test_fixture_and_labels(tmp_path):
    cap = _write_scenario(tmp_path, "S2", window_size=32, n_pre=10, n_attack=20, n_post=10)
    m = LabManifest.load(cap / "manifest.json")
    assert m.scenario_id == "S2"
    assert SCENARIO_SPEC["S2"]["multiclass_target"] == 14
    gt = label_conn_log(cap / "conn.log", m)
    cov = coverage_stats(gt)
    assert cov["n_flows"] == 40
    assert cov["n_attack_labeled"] > 0
    assert cov["n_benign_labeled"] > 0


def test_s3_ood_has_no_multiclass_target():
    assert SCENARIO_SPEC["S3"]["supported_multiclass"] is False
    assert SCENARIO_SPEC["S3"]["multiclass_target"] is None
