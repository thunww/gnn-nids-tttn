"""Smoke / unit tests Phase 04."""

from __future__ import annotations

import sys
import time
from pathlib import Path

import pytest
import torch
from torch_geometric.data import Data

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))

from api.graph_view import subgraph_payload
from api.store import AlertStore
from api.window_buffer import SlidingWindowBuffer

REPO = ROOT.parent
BUNDLE = REPO / "runs" / "nf-cse-cic-ids2018-v2" / "multiclass" / "graphsage_cb_seed42" / "best_bundle.pt"
PROCESSED = REPO / "data" / "processed_v2"


def test_window_step_and_timeout():
    buf = SlidingWindowBuffer(window_size=4, overlap=0.5, timeout_sec=0.05, min_partial=2)
    assert buf.add({"uid": "1"}) is None
    assert buf.add({"uid": "2"}) is None
    assert buf.add({"uid": "3"}) is None
    emit = buf.add({"uid": "4"})
    assert emit is not None and not emit.partial and len(emit.rows) == 4
    # timeout partial
    buf2 = SlidingWindowBuffer(window_size=100, overlap=0.5, timeout_sec=0.01, min_partial=2)
    buf2.add({"uid": "a"})
    buf2.add({"uid": "b"})
    time.sleep(0.02)
    part = buf2.poll_timeout()
    assert part is not None and part.partial and len(part.rows) == 2


def test_keep_lab_alert_drops_dns_and_port_mismatch():
    from api.realtime_server import keep_lab_alert

    dns = {
        "IPV4_DST_ADDR": "8.8.8.8",
        "L4_DST_PORT": 53,
        "pred_class_name": "FTP-BruteForce",
        "proto": "6",
    }
    assert keep_lab_alert(dns) is False
    ftp_on_http = {
        "IPV4_DST_ADDR": "192.168.207.199",
        "L4_DST_PORT": 80,
        "pred_class_name": "FTP-BruteForce",
        "proto": "6",
    }
    assert keep_lab_alert(ftp_on_http) is False
    ftp = {
        "IPV4_DST_ADDR": "192.168.207.199",
        "L4_DST_PORT": 21,
        "pred_class_name": "FTP-BruteForce",
        "proto": "6",
    }
    assert keep_lab_alert(ftp) is True
    http = {
        "IPV4_DST_ADDR": "192.168.207.199",
        "L4_DST_PORT": 80,
        "pred_class_name": "DoS attacks-SlowHTTPTest",
        "proto": "6",
    }
    assert keep_lab_alert(http) is True


def test_alert_dedup(tmp_path):
    store = AlertStore(tmp_path, max_snapshots=5)
    row = {
        "uid": "Cabc",
        "ts": "1",
        "IPV4_SRC_ADDR": "1.1.1.1",
        "L4_SRC_PORT": 1,
        "IPV4_DST_ADDR": "2.2.2.2",
        "L4_DST_PORT": 22,
        "proto": "6",
        "pred_class_id": 14,
        "pred_class_name": "SSH-Bruteforce",
        "class_proba": 0.9,
        "pred_proba": 0.95,
    }
    a1 = store.add_alert_if_new(window_id="w1", edge_idx=0, row=row)
    a2 = store.add_alert_if_new(window_id="w2", edge_idx=3, row=row)
    assert a1 is not None and a2 is None
    assert store.unique_alerts == 1


def test_alert_page_keeps_every_alert(tmp_path):
    store = AlertStore(tmp_path, max_snapshots=5)
    for i in range(25):
        store.add_alert_if_new(
            window_id="w1",
            edge_idx=i,
            row={
                "uid": f"C{i}",
                "ts": str(i),
                "IPV4_SRC_ADDR": "192.168.207.194",
                "L4_SRC_PORT": 40000 + i,
                "IPV4_DST_ADDR": "192.168.207.199",
                "L4_DST_PORT": 22,
                "proto": "6",
                "pred_class_id": 14,
                "pred_class_name": "SSH-Bruteforce",
                "class_proba": 0.9,
                "pred_proba": 0.95,
            },
        )
    assert store.unique_alerts == 25
    reloaded = AlertStore(tmp_path, max_snapshots=5)
    assert reloaded.unique_alerts == 0
    page2 = store.page_alerts(2, 10)
    assert page2["total"] == 25 and page2["pages"] == 3
    assert [a["alert_id"] for a in page2["alerts"]][0] == "a15"
    assert store.page_alerts(1, 10, q="ssh")["total"] == 25
    assert store.page_alerts(1, 10, q="hulk")["total"] == 0
    by_src = store.page_alerts(1, 5, sort="src", order="asc")
    assert by_src["alerts"][0]["src"].endswith(":40000")
    assert by_src["unique"] == 25
    by_score = store.page_alerts(1, 25, sort="score", order="asc")
    assert by_score["order"] == "asc" and len(by_score["alerts"]) == 25


def test_subgraph_payload():
    ei = torch.tensor([[0, 1, 2, 0], [1, 2, 0, 2]])
    rows = [
        {"IPV4_SRC_ADDR": "10.0.0.1", "L4_SRC_PORT": 1, "IPV4_DST_ADDR": "10.0.0.2", "L4_DST_PORT": 80},
        {"IPV4_SRC_ADDR": "10.0.0.2", "L4_SRC_PORT": 80, "IPV4_DST_ADDR": "10.0.0.3", "L4_DST_PORT": 9},
        {"IPV4_SRC_ADDR": "10.0.0.3", "L4_SRC_PORT": 9, "IPV4_DST_ADDR": "10.0.0.1", "L4_DST_PORT": 1},
        {"IPV4_SRC_ADDR": "10.0.0.1", "L4_SRC_PORT": 2, "IPV4_DST_ADDR": "10.0.0.3", "L4_DST_PORT": 9},
    ]
    g = subgraph_payload(ei, 0, rows, hops=1, max_nodes=10)
    assert g["target_edge"] == 0
    assert len(g["nodes"]) >= 2
    assert any(e["kind"] == "target" for e in g["edges"])


def test_reader_replay_and_bad_line(tmp_path):
    from api.reader import follow_conn_log

    log = tmp_path / "conn.log"
    log.write_text(
        "#fields\tts\tuid\tid.orig_h\tid.orig_p\tid.resp_h\tid.resp_p\tip_proto\n"
        "1.0\tu1\t10.0.0.1\t1234\t10.0.0.2\t22\t6\n"
        "bad\tline\n"
        "2.0\tu2\t10.0.0.1\t1235\t10.0.0.2\t22\t6\n",
        encoding="utf-8",
    )
    gen = follow_conn_log(log, from_start=True, poll_interval=0.01)
    rows = []
    # doc het noi dung dau + vai None
    for _ in range(20):
        item = next(gen)
        if item is not None:
            rows.append(item)
        if len(rows) >= 2:
            break
    assert len(rows) == 2
    assert rows[0]["uid"] == "u1"
    assert rows[1]["uid"] == "u2"


@pytest.mark.skipif(not (BUNDLE.exists() and (PROCESSED / "nf-cse-cic-ids2018-v2" / "scaler.joblib").exists()), reason="thieu bundle/scaler")
def test_infer_multiclass_window():
    from api.infer import RealtimeDetector

    det = RealtimeDetector(PROCESSED, "nf-cse-cic-ids2018-v2", BUNDLE, device="cpu")
    assert det.num_classes == 15
    assert det.loaded
    # cua so nho de smoke (khong bat buoc bang train window)
    rows = []
    for i in range(32):
        rows.append(
            {
                "ts": str(1000 + i),
                "uid": f"C{i}",
                "id.orig_h": "192.168.207.194",
                "id.orig_p": str(40000 + i),
                "id.resp_h": "192.168.207.199",
                "id.resp_p": "22",
                "ip_proto": "6",
                "proto": "tcp",
                "duration": "0.2",
                "orig_bytes": "100",
                "resp_bytes": "200",
                "orig_pkts": "3",
                "resp_pkts": "4",
                "orig_ip_bytes": "220",
                "resp_ip_bytes": "360",
                "history": "ShADadf",
            }
        )
    out = det.predict_window(rows)
    assert len(out.result) == 32
    assert "pred_class_name" in out.result.columns
    assert "is_attack" in out.result.columns
    assert out.graph.edge_attr.size(0) == 32
