"""Phase 04: pipeline Zeek -> window -> E-GraphSAGE multiclass -> dashboard + XAI on-demand.

Chay tu goc repo:
  set NIDS_CONN_LOG=path\\to\\conn.log
  set NIDS_REPLAY=1
  python -m uvicorn api.realtime_server:app --app-dir src --host 0.0.0.0 --port 8000
"""

from __future__ import annotations

import asyncio
import json
import queue
import threading
import time
from collections import deque
from contextlib import asynccontextmanager
from pathlib import Path
from typing import Any, AsyncIterator

from fastapi import FastAPI, HTTPException, WebSocket, WebSocketDisconnect
from fastapi.responses import HTMLResponse
from pydantic import BaseModel

from api.config import RealtimeConfig
from api.zeek_convert import ZeekAux
from api.graph_view import subgraph_payload
from api.infer import RealtimeDetector
from api.reader import follow_conn_log
from api.store import AlertStore
from api.window_buffer import SlidingWindowBuffer

CFG = RealtimeConfig.from_env()

_clients: set[WebSocket] = set()
_loop: asyncio.AbstractEventLoop | None = None
_ingest_q: queue.Queue = queue.Queue(maxsize=CFG.queue_maxsize)
_store = AlertStore(CFG.persist_dir)
_aux = ZeekAux(CFG.conn_log.parent)
_health: dict[str, Any] = {
    "model_loaded": False,
    "worker_alive": False,
    "last_ingest_mono": None,
    "last_inference_mono": None,
    "queue_depth": 0,
    "drop_count": 0,
    "error_count": 0,
    "total_flows": 0,
    "total_windows": 0,
    "unique_alerts": 0,
    "partial_windows": 0,
    "model_latency_samples": deque(maxlen=200),
    "processing_latency_samples": deque(maxlen=200),
    "bundle": None,
    "dataset": CFG.dataset,
    "task": CFG.task,
    "window_size": None,
    "started_wall": time.time(),
}
_detector: RealtimeDetector | None = None
_latest_snapshot_msg: dict | None = None
_health_lock = threading.Lock()


def _pct(samples: deque, q: float) -> float | None:
    if not samples:
        return None
    arr = sorted(samples)
    idx = min(len(arr) - 1, max(0, int(round((len(arr) - 1) * q))))
    return float(arr[idx])


def _is_dashboard_traffic(row: dict[str, str]) -> bool:
    return (row.get("id.resp_h") == CFG.monitor_ip and row.get("id.resp_p") == CFG.dashboard_port) or (
        row.get("id.orig_h") == CFG.monitor_ip and row.get("id.orig_p") == CFG.dashboard_port
    )


# CSE-CIC-IDS2018 gan tung lop voi mot dich vu. Model khong nhan cong L4 lam dac trung,
# nen SYN that bai (DNS TCP toi 8.8.8.8/1.1.1.1, HTTPS, probe nen) co cung hinh dang
# "TCP ngan, 0 byte" voi FTP-BruteForce / SlowHTTPTest va bi bao dong gia.
_WEB_PORTS = {80, 8080}
_SERVICE_PORTS: dict[str, set[int]] = {
    "FTP-BruteForce": {21},
    "SSH-Bruteforce": {22},
    "Brute Force -Web": _WEB_PORTS,
    "Brute Force -XSS": _WEB_PORTS,
    "SQL Injection": _WEB_PORTS,
    "DoS attacks-GoldenEye": _WEB_PORTS,
    "DoS attacks-Hulk": _WEB_PORTS,
    "DoS attacks-SlowHTTPTest": _WEB_PORTS,
    "DoS attacks-Slowloris": _WEB_PORTS,
    "DDOS attack-HOIC": _WEB_PORTS,
    "DDoS attacks-LOIC-HTTP": _WEB_PORTS,
}


def keep_lab_alert(row: dict) -> bool:
    """Giu canh bao khi dich la victim va lop khop dich vu da hoc.

    Bot / Infilteration khong gan mot cong co dinh, nen van qua neu dich la victim
    va khong phai DNS (cong 53).
    """
    if str(row.get("IPV4_DST_ADDR", "")) != CFG.victim_ip:
        return False
    try:
        dport = int(row.get("L4_DST_PORT"))
    except (TypeError, ValueError):
        return False
    if dport == 53:
        return False
    name = str(row.get("pred_class_name", ""))
    if name == "DDOS attack-LOIC-UDP":
        return str(row.get("proto", "")).lower() in {"17", "udp"}
    expected = _SERVICE_PORTS.get(name)
    if expected is not None and dport not in expected:
        return False
    return True


def _broadcast(message: dict) -> None:
    global _latest_snapshot_msg
    if message.get("type") in ("window_result", "progress", "hello"):
        if message.get("type") != "progress":
            _latest_snapshot_msg = message
    if _loop is None:
        return
    payload = json.dumps(message, default=str, ensure_ascii=False)
    for ws in list(_clients):
        asyncio.run_coroutine_threadsafe(_safe_send(ws, payload), _loop)


async def _safe_send(ws: WebSocket, payload: str) -> None:
    try:
        await ws.send_text(payload)
    except Exception:
        _clients.discard(ws)


def _ingest_loop() -> None:
    skipped = 0
    for row in follow_conn_log(CFG.conn_log, from_start=CFG.replay_from_start, poll_interval=CFG.poll_interval):
        if row is None:
            with _health_lock:
                _health["queue_depth"] = _ingest_q.qsize()
            continue
        if _is_dashboard_traffic(row):
            skipped += 1
            continue
        try:
            _ingest_q.put_nowait(("row", row, time.monotonic()))
        except queue.Full:
            with _health_lock:
                _health["drop_count"] += 1
            continue
        with _health_lock:
            _health["last_ingest_mono"] = time.monotonic()
            _health["total_flows"] += 1
            _health["queue_depth"] = _ingest_q.qsize()
            _health["skipped_dashboard"] = skipped


def _process_window(detector: RealtimeDetector, emit, buffer: SlidingWindowBuffer) -> None:
    global _detector
    t_ready = time.monotonic()
    pred = detector.predict_window(emit.rows, aux=_aux)
    result = pred.result
    rows = result.to_dict("records")
    _store.save_snapshot(pred.window_id, pred.graph, pred.feature_names, pred.class_names, rows)

    new_alerts = []
    for pos, (_, row) in enumerate(result.iterrows()):
        if not bool(row["is_attack"]):
            continue
        if not keep_lab_alert(row.to_dict()):
            with _health_lock:
                _health["suppressed_alerts"] = _health.get("suppressed_alerts", 0) + 1
            continue
        alert = _store.add_alert_if_new(window_id=pred.window_id, edge_idx=pos, row=row.to_dict())
        if alert is None:
            continue
        graph_json = subgraph_payload(pred.graph.edge_index, pos, rows, hops=1, max_nodes=36)
        new_alerts.append({**alert.__dict__, "graph": graph_json})

    with _health_lock:
        _health["last_inference_mono"] = time.monotonic()
        _health["total_windows"] += 1
        total_windows = _health["total_windows"]
        if emit.partial:
            _health["partial_windows"] += 1
        _health["unique_alerts"] = _store.unique_alerts
        _health["model_latency_samples"].append(pred.model_latency)
        _health["processing_latency_samples"].append(pred.processing_latency)
        _health["ingest_to_alert_sample"] = time.monotonic() - t_ready

    cols_recent = [
        "ts", "uid", "IPV4_SRC_ADDR", "L4_SRC_PORT", "IPV4_DST_ADDR", "L4_DST_PORT",
        "pred_class_id", "pred_class_name", "class_proba", "pred_proba", "is_attack", "proto",
    ]
    recent = result.tail(20)[cols_recent].to_dict("records")
    for rec in recent:
        rec["lab_alert"] = bool(rec.get("is_attack")) and keep_lab_alert(rec)
    _broadcast(
        {
            "type": "window_result",
            "window_id": pred.window_id,
            "total_windows": total_windows,
            "partial": emit.partial,
            "reason": emit.reason,
            "num_flows": int(len(result)),
            "num_attack": int(result["is_attack"].sum()),
            "model_latency": pred.model_latency,
            "processing_latency": pred.processing_latency,
            "alerts": new_alerts,
            "recent": recent,
            "unique_alerts": _store.unique_alerts,
        }
    )


def _worker() -> None:
    global _detector
    with _health_lock:
        _health["worker_alive"] = True
    try:
        print(f"[realtime] nap bundle {CFG.bundle_path} ...")
        detector = RealtimeDetector(CFG.processed_dir, CFG.dataset, CFG.bundle_path)
        _detector = detector
        window_size = CFG.window_size or int(detector.contract.get("window_size", 2000))
        # Train/test dung dung window_size flow. Partial chi bat khi NIDS_ALLOW_PARTIAL=1.
        min_partial = CFG.min_partial_window if CFG.allow_partial else window_size + 1
        buffer = SlidingWindowBuffer(
            window_size,
            CFG.window_overlap,
            timeout_sec=CFG.window_timeout_sec,
            min_partial=min_partial,
        )
        with _health_lock:
            _health["model_loaded"] = True
            _health["bundle"] = str(CFG.bundle_path)
            _health["window_size"] = window_size
            _health["num_classes"] = detector.num_classes
            _health["class_names"] = detector.class_names
        print(
            f"[realtime] ready window_size={window_size} overlap={CFG.window_overlap} "
            f"partial={CFG.allow_partial} classes={detector.num_classes}"
        )
        _broadcast({"type": "hello", "window_size": window_size, "dataset": CFG.dataset, "task": CFG.task})

        while True:
            try:
                item = _ingest_q.get(timeout=0.25)
            except queue.Empty:
                emit = buffer.poll_timeout()
                if emit is not None:
                    try:
                        _process_window(detector, emit, buffer)
                    except Exception as exc:
                        with _health_lock:
                            _health["error_count"] += 1
                        print(f"[realtime] partial window error: {exc}")
                with _health_lock:
                    _health["queue_depth"] = _ingest_q.qsize()
                    _health["buffer_size"] = buffer.buffered
                    _health["flows_until_next"] = buffer.flows_until_next_window()
                continue

            kind, row, _ingested = item
            if kind != "row":
                continue
            emit = buffer.add(row)
            with _health_lock:
                total = _health["total_flows"]
                skipped = _health.get("skipped_dashboard", 0)
            _broadcast(
                {
                    "type": "progress",
                    "total_flows": total,
                    "skipped_dashboard": skipped,
                    "flows_until_next_window": buffer.flows_until_next_window(),
                    "window_size": window_size,
                    "buffer_size": buffer.buffered,
                    "queue_depth": _ingest_q.qsize(),
                    "last_flow": {
                        "src": f"{row.get('id.orig_h')}:{row.get('id.orig_p')}",
                        "dst": f"{row.get('id.resp_h')}:{row.get('id.resp_p')}",
                        "proto": row.get("ip_proto"),
                    },
                }
            )
            if emit is None:
                emit = buffer.poll_timeout()
            if emit is None:
                continue
            try:
                _process_window(detector, emit, buffer)
            except Exception as exc:
                with _health_lock:
                    _health["error_count"] += 1
                print(f"[realtime] window error: {exc}")
    except Exception as exc:
        with _health_lock:
            _health["error_count"] += 1
            _health["worker_alive"] = False
            _health["last_error"] = str(exc)
        print(f"[realtime] worker stopped: {exc}")
        raise


@asynccontextmanager
async def lifespan(_app: FastAPI) -> AsyncIterator[None]:
    global _loop
    _loop = asyncio.get_running_loop()
    threading.Thread(target=_ingest_loop, name="nids-ingest", daemon=True).start()
    threading.Thread(target=_worker, name="nids-worker", daemon=True).start()
    yield


app = FastAPI(title="GNN-NIDS Phase 04", lifespan=lifespan)


@app.get("/health")
def health() -> dict:
    with _health_lock:
        h = dict(_health)
        samples_m = list(h.pop("model_latency_samples"))
        samples_p = list(h.pop("processing_latency_samples"))
    h["model_latency_p50"] = _pct(deque(samples_m), 0.5)
    h["model_latency_p95"] = _pct(deque(samples_m), 0.95)
    h["processing_latency_p50"] = _pct(deque(samples_p), 0.5)
    h["processing_latency_p95"] = _pct(deque(samples_p), 0.95)
    h["uptime_sec"] = time.time() - h.get("started_wall", time.time())
    return h


@app.get("/api/alerts")
def api_alerts(
    page: int = 1,
    page_size: int = 12,
    q: str = "",
    sort: str = "ts",
    order: str = "desc",
) -> dict:
    return _store.page_alerts(page, page_size, q=q, sort=sort, order=order)


class ExplainRequest(BaseModel):
    alert_id: str
    with_structure: bool = True


@app.post("/api/explain")
def api_explain(req: ExplainRequest) -> dict:
    """XAI on-demand tu snapshot cua so -- khong chay dong bo tren moi flow."""
    from explain.features import explain_edge_features
    from explain.structure import explain_structure

    alert = _store.get_alert(req.alert_id)
    if alert is None:
        raise HTTPException(404, f"Khong tim thay alert {req.alert_id}")
    snap = _store.get_snapshot(alert.window_id)
    if snap is None:
        raise HTTPException(410, "Snapshot cua so da bi day khoi bo nho -- khong giai thich duoc")
    if _detector is None:
        raise HTTPException(503, "Model chua san sang")

    graph = snap["graph"].to(_detector.device)
    edge_idx = alert.edge_idx
    feat = explain_edge_features(
        _detector.model,
        graph,
        edge_idx,
        snap["feature_names"],
        target_class=alert.pred_class_id,
        n_steps=CFG.xai_ig_steps,
        top_k=8,
    )
    out: dict[str, Any] = {
        "alert_id": alert.alert_id,
        "flow": {
            "uid": alert.uid,
            "src": alert.src,
            "dst": alert.dst,
            "pred_class_name": alert.pred_class_name,
        },
        "features": {
            "method": feat["method"],
            "x_frozen": feat["x_frozen"],
            "reference": feat["reference"],
            "seconds": feat["seconds"],
            "top_features": feat["top_features"],
            "limitation": feat["limitation"],
        },
        "graph": subgraph_payload(graph.edge_index.cpu(), edge_idx, snap["rows"], hops=1, max_nodes=36),
    }
    if req.with_structure:
        struct = explain_structure(
            _detector.model, graph, edge_idx, epochs=CFG.xai_gnn_epochs, top_k=8
        )
        out["structure"] = {
            "method": struct["method"],
            "seconds": struct["seconds"],
            "top_context_edges": struct["top_context_edges"],
            "limitation": struct["limitation"],
        }
        out["graph"] = subgraph_payload(
            graph.edge_index.cpu(),
            edge_idx,
            snap["rows"],
            hops=1,
            max_nodes=36,
            highlight_edges=[c["edge_idx"] for c in struct["top_context_edges"]],
        )
    return out


@app.websocket("/ws")
async def websocket_endpoint(websocket: WebSocket) -> None:
    await websocket.accept()
    _clients.add(websocket)
    # snapshot gan nhat khi reconnect
    if _latest_snapshot_msg is not None:
        await _safe_send(websocket, json.dumps(_latest_snapshot_msg, default=str, ensure_ascii=False))
    hello = {
        "type": "hello",
        "window_size": _health.get("window_size"),
        "dataset": CFG.dataset,
        "unique_alerts": _store.unique_alerts,
    }
    await _safe_send(websocket, json.dumps(hello, default=str, ensure_ascii=False))
    try:
        while True:
            await websocket.receive_text()
    except WebSocketDisconnect:
        _clients.discard(websocket)


def _dashboard_html() -> str:
    return f"""<!doctype html>
<html lang="vi">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>GNN-NIDS Phase 04</title>
<script>
try {{
  var savedTheme=localStorage.getItem("nids-theme");
  document.documentElement.dataset.theme=savedTheme==="light"?"light":"dark";
}} catch (e) {{
  document.documentElement.dataset.theme="dark";
}}
</script>
<style>
:root, html[data-theme="dark"] {{
  color-scheme: dark;
  --page:#0e1114; --page-glow:#1a2330; --surface:#171b20; --field:#12161b; --track:#222;
  --line:rgba(255,255,255,.1); --ink:#f4f6f8; --muted:#9aa3ad;
  --blue:#3b82f6; --good:#22c55e; --bad:#ef4444; --warn:#f59e0b; --link:#93c5fd;
  --badge-atk-bg:rgba(239,68,68,.15); --badge-atk:#fca5a5;
  --badge-ok-bg:rgba(34,197,94,.12); --badge-ok:#86efac;
  --badge-skip-bg:rgba(148,163,184,.12); --badge-skip:#94a3b8;
}}
html[data-theme="light"] {{
  color-scheme: light;
  --page:#f3f5f8; --page-glow:#e7eef8; --surface:#ffffff; --field:#f8fafc; --track:#e2e8f0;
  --line:rgba(15,23,42,.12); --ink:#0f172a; --muted:#526072;
  --blue:#2563eb; --good:#16a34a; --bad:#dc2626; --warn:#d97706; --link:#1d4ed8;
  --badge-atk-bg:rgba(220,38,38,.12); --badge-atk:#b91c1c;
  --badge-ok-bg:rgba(22,163,74,.12); --badge-ok:#15803d;
  --badge-skip-bg:rgba(71,85,105,.12); --badge-skip:#475569;
}}
*{{box-sizing:border-box}}
body{{margin:0;font-family:Segoe UI,system-ui,sans-serif;background:radial-gradient(1200px 600px at 10% -10%,var(--page-glow),var(--page));color:var(--ink);padding:22px}}
h1{{margin:0;font-size:22px}} h1 span{{color:var(--blue)}}
.sub{{color:var(--muted);font-size:13px;margin-top:4px}}
header{{display:flex;justify-content:space-between;gap:12px;flex-wrap:wrap;margin-bottom:16px;align-items:center}}
.pill{{display:inline-flex;gap:8px;align-items:center;border:1px solid var(--line);background:var(--surface);padding:6px 12px;border-radius:999px;font-size:13px}}
.dot{{width:8px;height:8px;border-radius:50%;background:var(--good)}}
.grid{{display:grid;grid-template-columns:repeat(4,minmax(120px,1fr));gap:12px;margin:14px 0}}
.card{{background:var(--surface);border:1px solid var(--line);border-radius:12px}}
.stat{{padding:14px 16px}} .stat .lbl{{color:var(--muted);font-size:12px}} .stat .num{{font-size:28px;font-weight:700;margin-top:6px}}
.main{{display:grid;grid-template-columns:1.2fr 1fr;gap:14px}}
@media (max-width:980px){{.main,.grid{{grid-template-columns:1fr}}}}
.panel{{padding:12px}} .panel h3{{margin:0 0 10px;font-size:14px}}
table{{width:100%;border-collapse:collapse;font-size:13px}}
th,td{{padding:8px 10px;text-align:left;border-top:1px solid var(--line);white-space:nowrap}}
th{{color:var(--muted);font-size:11px;text-transform:uppercase}}
tr.clickable{{cursor:pointer}} tr.clickable:hover{{background:rgba(59,130,246,.08)}}
tr.clickable.selected{{background:rgba(59,130,246,.16)}}
.alert-head{{display:flex;justify-content:space-between;align-items:baseline;gap:8px;margin-bottom:4px}}
.alert-head h3{{margin:0}}
.alert-meta{{color:var(--muted);font-size:12px}}
.ops{{font-variant-numeric:tabular-nums}}
.ops td.mono{{font-family:ui-monospace,SFMono-Regular,Consolas,monospace;font-size:12px}}
.pager{{display:flex;justify-content:space-between;align-items:center;gap:8px;margin-top:8px;font-size:12px;color:var(--muted)}}
.pager button{{background:var(--field);color:var(--ink);border:1px solid var(--line);border-radius:8px;padding:4px 10px;cursor:pointer}}
.pager button:disabled{{opacity:.4;cursor:default}}
button.linkish{{display:block;border:0;background:transparent;color:var(--link);cursor:pointer;font-size:12px;padding:0 0 8px;text-align:left}}
button.linkish[hidden]{{display:none}}
.alert-tools{{margin:10px 0 8px}}
.alert-search{{display:flex;align-items:center;gap:8px;background:var(--field);border:1px solid var(--line);border-radius:8px;padding:0 10px}}
.alert-search svg{{width:14px;height:14px;flex:none;color:var(--link);display:block}}
.alert-search input{{flex:1;min-width:0;border:0;background:transparent;color:var(--ink);padding:8px 0;font-size:13px}}
.alert-search input:focus{{outline:none}}
.alert-search:focus-within{{border-color:var(--blue)}}
th .sort{{background:transparent;border:0;color:inherit;font:inherit;letter-spacing:inherit;text-transform:inherit;cursor:pointer;padding:0;display:inline-flex;align-items:center;gap:4px}}
th .sort.active{{color:var(--ink)}}
th .mark{{font-size:11px;min-width:12px;color:var(--link);display:inline-block}}
.badge{{display:inline-block;padding:2px 8px;border-radius:999px;font-size:11px;font-weight:600}}
.badge.atk{{background:var(--badge-atk-bg);color:var(--badge-atk)}} .badge.ok{{background:var(--badge-ok-bg);color:var(--badge-ok)}}
.badge.skip{{background:var(--badge-skip-bg);color:var(--badge-skip)}}
.theme-switch{{display:inline-flex;border:1px solid var(--line);background:var(--surface);border-radius:999px;padding:3px;gap:2px}}
.theme-switch button{{border:0;background:transparent;color:var(--muted);border-radius:999px;padding:5px 12px;font-size:13px;cursor:pointer}}
.theme-switch button[aria-pressed="true"]{{background:var(--blue);color:#fff}}
.graph-box{{position:relative;background:#0b0e12;border-radius:8px;border:1px solid var(--line);overflow:hidden}}
#graph{{width:100%;height:360px;display:block;cursor:grab;touch-action:none}}
#graph.dragging{{cursor:grabbing}}
.graph-tools{{position:absolute;top:8px;right:8px;display:flex;gap:6px;z-index:2}}
.graph-tools button{{background:#f8fafc;color:#0f172a;border:1px solid #cbd5e1;border-radius:8px;padding:4px 9px;font-size:12px;font-weight:600;cursor:pointer;box-shadow:0 1px 3px rgba(0,0,0,.45)}}
.graph-tools button:hover{{background:#fff;border-color:#2563eb;color:#1d4ed8}}
.graph-legend{{display:flex;flex-wrap:wrap;gap:8px 14px;margin-top:10px;font-size:12px;color:var(--ink)}}
.graph-legend span{{display:inline-flex;align-items:center;gap:6px}}
.swatch{{display:inline-block;width:16px;height:3px;border-radius:99px;background:#64748b}}
.swatch.node{{width:9px;height:9px;border-radius:50%}}
.graph-tools button.icon{{padding:5px 6px;display:inline-flex;align-items:center;justify-content:center}}
.graph-tools button.icon svg{{display:block}}
.graph-stage:fullscreen,.graph-stage.graph-fill{{position:fixed;inset:0;z-index:40;background:var(--page);padding:16px;box-sizing:border-box;width:100%;height:100%;display:flex;flex-direction:column}}
.graph-stage:fullscreen .graph-legend,.graph-stage.graph-fill .graph-legend{{margin-top:12px}}
.graph-stage:fullscreen #graph-full .icon-enter,.graph-stage.graph-fill #graph-full .icon-enter{{display:none}}
.graph-stage:fullscreen #graph-full .icon-exit,.graph-stage.graph-fill #graph-full .icon-exit{{display:block}}
#graph-full .icon-exit{{display:none}}
body.graph-fill-open{{overflow:hidden}}
#xai{{font-size:13px;color:var(--muted);min-height:120px}}
.feat{{display:flex;justify-content:space-between;gap:8px;padding:4px 0;border-bottom:1px solid var(--line)}}
.err{{color:var(--bad)}} .muted{{color:var(--muted)}}
</style>
</head>
<body>
<header>
  <div>
    <h1>GNN-NIDS <span>Phase 04</span></h1>
    <div class="sub">{CFG.dataset} · multiclass E-GraphSAGE · Zeek near-realtime</div>
  </div>
  <div style="display:flex;gap:8px;align-items:center;flex-wrap:wrap">
    <div class="theme-switch" role="group" aria-label="Nền dashboard">
      <button type="button" id="theme-light" aria-pressed="false">Sáng</button>
      <button type="button" id="theme-dark" aria-pressed="true">Tối</button>
    </div>
    <div class="pill"><span class="dot" id="live-dot"></span><span id="live-text">Connecting…</span></div>
  </div>
</header>
<div class="legend card" style="padding:10px 14px;margin-bottom:12px;display:flex;gap:18px;flex-wrap:wrap;font-size:13px">
  <div>Attacker <b>{CFG.attacker_ip}</b></div>
  <div>Victim <b>{CFG.victim_ip}</b></div>
  <div>Monitor <b>{CFG.monitor_ip}</b></div>
  <div class="muted">Traffic :{CFG.dashboard_port} bi loai</div>
</div>
<div class="grid">
  <div class="card stat"><div class="lbl">Cửa sổ</div><div class="num" id="n-win">0</div></div>
  <div class="card stat"><div class="lbl">Cảnh báo</div><div class="num" id="n-alert" style="color:var(--bad)">0</div></div>
  <div class="card stat"><div class="lbl">Flow đã nhận</div><div class="num" id="n-flow">0</div></div>
  <div class="card stat"><div class="lbl">Latency p50 (ms)</div><div class="num" id="n-lat">—</div></div>
</div>
<div class="card" style="padding:12px 14px;margin-bottom:14px">
  <div style="display:flex;justify-content:space-between;font-size:13px;margin-bottom:6px">
    <span id="prog-text">Đang chờ dữ liệu…</span>
    <span><b id="remain">—</b> flow tới cửa sổ</span>
  </div>
  <div style="height:8px;background:var(--track);border-radius:99px;overflow:hidden"><div id="bar" style="height:100%;width:0;background:linear-gradient(90deg,var(--link),var(--blue))"></div></div>
  <div class="muted" id="last-flow" style="margin-top:8px;font-size:12px"></div>
</div>
<div class="main">
  <div class="card panel">
    <div class="alert-head">
      <h3>Hàng đợi cảnh báo</h3>
      <span class="alert-meta" id="alert-range">0 cảnh báo</span>
    </div>
    <div class="alert-tools">
      <label class="alert-search">
        <svg viewBox="0 0 16 16" aria-hidden="true"><path d="M1.5 2.25h13l-5 6.1V13l-3 1.4V8.35l-5-6.1z" fill="none" stroke="currentColor" stroke-width="1.4" stroke-linejoin="round"/></svg>
        <input id="alert-q" type="text" placeholder="Tìm nguồn, đích hoặc phân loại" autocomplete="off">
      </label>
    </div>
    <button type="button" id="alert-fresh" class="linkish" hidden>Có cảnh báo mới — về trang 1</button>
    <div style="max-height:360px;overflow:auto">
      <table class="ops"><thead><tr>
        <th><button type="button" class="sort active" data-sort="ts">Thời điểm <span class="mark">↓</span></button></th>
        <th><button type="button" class="sort" data-sort="src">Nguồn <span class="mark">↕</span></button></th>
        <th><button type="button" class="sort" data-sort="dst">Đích <span class="mark">↕</span></button></th>
        <th><button type="button" class="sort" data-sort="class">Phân loại <span class="mark">↕</span></button></th>
        <th><button type="button" class="sort" data-sort="score">Độ tin cậy <span class="mark">↕</span></button></th>
      </tr></thead>
      <tbody id="alert-body"><tr><td colspan="5" class="muted">Chưa có cảnh báo</td></tr></tbody></table>
    </div>
    <div class="pager">
      <button type="button" id="alert-prev">Trang trước</button>
      <span id="alert-page">1 / 1</span>
      <button type="button" id="alert-next">Trang sau</button>
    </div>
    <h3 style="margin-top:16px">Traffic gần nhất</h3>
    <div style="max-height:220px;overflow:auto">
      <table class="ops"><thead><tr><th>Thời điểm</th><th>Nguồn → Đích</th><th>Kết quả</th></tr></thead>
      <tbody id="recent-body"><tr><td colspan="3" class="muted">Chờ cửa sổ…</td></tr></tbody></table>
    </div>
  </div>
  <div class="card panel">
    <h3>Đồ thị liên quan</h3>
    <div class="graph-stage" id="graph-stage">
    <div class="graph-box">
      <div class="graph-tools">
        <button type="button" id="graph-zoom-out" title="Thu nhỏ">−</button>
        <button type="button" id="graph-zoom-in" title="Phóng to">+</button>
        <button type="button" id="graph-fit" title="Vừa toàn bộ nhãn">Vừa khung</button>
        <button type="button" id="graph-full" class="icon" title="Toàn màn hình" aria-label="Toàn màn hình">
          <svg class="icon-enter" viewBox="0 0 16 16" width="14" height="14" aria-hidden="true"><path d="M2.5 6.5V2.5h4M9.5 2.5h4v4M13.5 9.5v4h-4M6.5 13.5h-4v-4" fill="none" stroke="currentColor" stroke-width="1.4" stroke-linecap="round" stroke-linejoin="round"/></svg>
          <svg class="icon-exit" viewBox="0 0 16 16" width="14" height="14" aria-hidden="true"><path d="M6.5 2.5v4h-4M9.5 2.5v4h4M13.5 9.5h-4v4M2.5 9.5h4v4" fill="none" stroke="currentColor" stroke-width="1.4" stroke-linecap="round" stroke-linejoin="round"/></svg>
        </button>
      </div>
      <canvas id="graph"></canvas>
    </div>
    <div class="graph-legend" aria-label="Chú thích đồ thị">
      <span><i class="swatch node" style="background:#f59e0b"></i>Hai đầu flow cảnh báo</span>
      <span><i class="swatch node" style="background:#cbd5e1"></i>IP:cổng lân cận</span>
      <span><i class="swatch" style="background:#ef4444"></i>Flow đang xét</span>
      <span><i class="swatch" style="background:#3b82f6"></i>Cạnh ngữ cảnh (GNNExplainer)</span>
      <span><i class="swatch" style="background:#64748b"></i>Flow khác cùng cửa sổ</span>
    </div>
    </div>
    <h3 style="margin-top:14px">Giải thích (XAI on-demand)</h3>
    <div id="xai" class="muted">Chọn một cảnh báo để giải thích.</div>
  </div>
</div>
<script>
function applyTheme(theme){{
  const next=theme==="light"?"light":"dark";
  document.documentElement.dataset.theme=next;
  try {{ localStorage.setItem("nids-theme", next); }} catch (err) {{}}
  document.getElementById("theme-light").setAttribute("aria-pressed", next==="light"?"true":"false");
  document.getElementById("theme-dark").setAttribute("aria-pressed", next==="dark"?"true":"false");
}}
applyTheme(document.documentElement.dataset.theme||"dark");
document.getElementById("theme-light").onclick=()=>applyTheme("light");
document.getElementById("theme-dark").onclick=()=>applyTheme("dark");
const ATTACKER="{CFG.attacker_ip}";
let totalWin=0, procLat=[];
const ws=new WebSocket(`ws://${{location.host}}/ws`);
function fmt(ts){{
  if(ts===undefined||ts===null||ts==="") return "—";
  const n=parseFloat(ts);
  const d=new Date(n>1e12?n:n*1000);
  if(Number.isNaN(d.getTime())) return "—";
  const p=x=>String(x).padStart(2,"0");
  return `${{p(d.getDate())}}/${{p(d.getMonth()+1)}}/${{d.getFullYear()}} ${{p(d.getHours())}}:${{p(d.getMinutes())}}:${{p(d.getSeconds())}}`;
}}
function badge(name, atk, skip){{return `<span class="badge ${{skip?"skip":(atk?"atk":"ok")}}">${{name}}</span>`;}}
let currentGraph=null;
const graphView={{scale:1,ox:0,oy:0}};
let graphDrag=null;
function graphCssHeight(){{
  const stage=document.getElementById("graph-stage");
  const full=document.fullscreenElement===stage || stage.classList.contains("graph-fill");
  if(!full) return 360;
  const legend=stage.querySelector(".graph-legend");
  const used=(legend?legend.offsetHeight:0)+28;
  return Math.max(280, window.innerHeight-used);
}}
function layoutPoint(n,w,h){{
  const pad=56;
  return {{x:pad+n.x*(w-2*pad), y:pad+n.y*(h-2*pad)}};
}}
function renderGraph(){{
  const c=document.getElementById("graph");
  const dpr=window.devicePixelRatio||1;
  const cssW=c.clientWidth||640, cssH=graphCssHeight();
  c.width=Math.round(cssW*dpr); c.height=Math.round(cssH*dpr); c.style.height=cssH+"px";
  const ctx=c.getContext("2d");
  ctx.setTransform(dpr,0,0,dpr,0,0);
  ctx.clearRect(0,0,cssW,cssH);
  ctx.fillStyle="#0b0e12"; ctx.fillRect(0,0,cssW,cssH);
  const g=currentGraph;
  if(!g||!g.nodes||!g.nodes.length){{
    ctx.fillStyle="#9aa3ad"; ctx.font="13px sans-serif"; ctx.fillText("Chưa có đồ thị",16,28); return;
  }}
  const nodes={{}}; g.nodes.forEach(n=>nodes[n.id]=n);
  ctx.save();
  ctx.translate(graphView.ox, graphView.oy);
  ctx.scale(graphView.scale, graphView.scale);
  g.edges.forEach(e=>{{
    const a=nodes[e.source], b=nodes[e.target]; if(!a||!b)return;
    const pa=layoutPoint(a,cssW,cssH), pb=layoutPoint(b,cssW,cssH);
    ctx.beginPath();
    ctx.strokeStyle=e.kind==="target"?"#ef4444":(e.kind==="context"?"#3b82f6":"#64748b");
    ctx.lineWidth=e.kind==="other"?1.2:2.4;
    ctx.moveTo(pa.x,pa.y); ctx.lineTo(pb.x,pb.y); ctx.stroke();
  }});
  ctx.font="12px Segoe UI,sans-serif";
  g.nodes.forEach(n=>{{
    const p=layoutPoint(n,cssW,cssH);
    const label=n.label||"";
    const r=n.is_endpoint?8:5.5;
    ctx.beginPath(); ctx.arc(p.x,p.y,r,0,Math.PI*2);
    ctx.fillStyle=n.is_endpoint?"#f59e0b":"#cbd5e1"; ctx.fill();
    ctx.lineWidth=1; ctx.strokeStyle="#0b0e12"; ctx.stroke();
    ctx.fillStyle="#e2e8f0"; ctx.fillText(label, p.x+r+6, p.y+4);
  }});
  ctx.restore();
}}
function fitGraph(){{
  const c=document.getElementById("graph");
  const cssW=c.clientWidth||640, cssH=graphCssHeight();
  const g=currentGraph;
  if(!g||!g.nodes||!g.nodes.length){{ graphView.scale=1; graphView.ox=0; graphView.oy=0; renderGraph(); return; }}
  const ctx=c.getContext("2d"); ctx.font="12px Segoe UI,sans-serif";
  let minX=Infinity,minY=Infinity,maxX=-Infinity,maxY=-Infinity;
  g.nodes.forEach(n=>{{
    const p=layoutPoint(n,cssW,cssH);
    const label=n.label||"";
    const tw=ctx.measureText(label).width;
    const r=n.is_endpoint?8:5.5;
    const lx=p.x+r+6;
    minX=Math.min(minX,p.x-r-8,lx);
    maxX=Math.max(maxX,p.x+r+8,lx+tw);
    minY=Math.min(minY,p.y-r-10);
    maxY=Math.max(maxY,p.y+r+16);
  }});
  const bw=Math.max(maxX-minX,1), bh=Math.max(maxY-minY,1);
  const margin=22;
  graphView.scale=Math.max(0.3, Math.min((cssW-2*margin)/bw, (cssH-2*margin)/bh, 1.4));
  const cx=(minX+maxX)/2, cy=(minY+maxY)/2;
  graphView.ox=cssW/2-graphView.scale*cx;
  graphView.oy=cssH/2-graphView.scale*cy;
  renderGraph();
}}
function zoomGraph(factor,mx,my){{
  const c=document.getElementById("graph");
  const rect=c.getBoundingClientRect();
  if(mx==null) mx=rect.width/2;
  if(my==null) my=rect.height/2;
  const next=Math.max(0.25, Math.min(8, graphView.scale*factor));
  const wx=(mx-graphView.ox)/graphView.scale, wy=(my-graphView.oy)/graphView.scale;
  graphView.scale=next;
  graphView.ox=mx-next*wx;
  graphView.oy=my-next*wy;
  renderGraph();
}}
function drawGraph(g){{ currentGraph=g; fitGraph(); }}
function bindGraph(){{
  const c=document.getElementById("graph");
  c.addEventListener("wheel",(ev)=>{{
    ev.preventDefault();
    const rect=c.getBoundingClientRect();
    zoomGraph(ev.deltaY<0?1.12:1/1.12, ev.clientX-rect.left, ev.clientY-rect.top);
  }},{{passive:false}});
  c.addEventListener("pointerdown",(ev)=>{{
    if(ev.button!==0) return;
    try {{ c.setPointerCapture(ev.pointerId); }} catch (err) {{}}
    graphDrag={{x:ev.clientX,y:ev.clientY,ox:graphView.ox,oy:graphView.oy}};
    c.classList.add("dragging");
  }});
  c.addEventListener("pointermove",(ev)=>{{
    if(!graphDrag) return;
    graphView.ox=graphDrag.ox+(ev.clientX-graphDrag.x);
    graphView.oy=graphDrag.oy+(ev.clientY-graphDrag.y);
    renderGraph();
  }});
  const endDrag=()=>{{ graphDrag=null; c.classList.remove("dragging"); }};
  c.addEventListener("pointerup", endDrag);
  c.addEventListener("pointercancel", endDrag);
  c.addEventListener("dblclick", ()=>fitGraph());
  document.getElementById("graph-zoom-in").onclick=()=>zoomGraph(1.25);
  document.getElementById("graph-zoom-out").onclick=()=>zoomGraph(1/1.25);
  document.getElementById("graph-fit").onclick=()=>fitGraph();
  const stage=document.getElementById("graph-stage");
  const fullBtn=document.getElementById("graph-full");
  function syncGraphFull(){{
    const on=document.fullscreenElement===stage || stage.classList.contains("graph-fill");
    fullBtn.title=on?"Thoát toàn màn hình":"Toàn màn hình";
    fullBtn.setAttribute("aria-label", fullBtn.title);
    requestAnimationFrame(()=>{{ if(currentGraph) fitGraph(); else renderGraph(); }});
  }}
  fullBtn.onclick=async()=>{{
    if(document.fullscreenElement===stage){{ await document.exitFullscreen(); return; }}
    if(stage.classList.contains("graph-fill")){{
      stage.classList.remove("graph-fill");
      document.body.classList.remove("graph-fill-open");
      syncGraphFull();
      return;
    }}
    try{{
      if(stage.requestFullscreen){{ await stage.requestFullscreen(); return; }}
    }}catch(err){{}}
    stage.classList.add("graph-fill");
    document.body.classList.add("graph-fill-open");
    syncGraphFull();
  }};
  document.addEventListener("fullscreenchange", ()=>{{
    if(document.fullscreenElement!==stage) stage.classList.remove("graph-fill");
    document.body.classList.toggle("graph-fill-open", document.fullscreenElement===stage || stage.classList.contains("graph-fill"));
    syncGraphFull();
  }});
  document.addEventListener("keydown",(ev)=>{{
    if(ev.key!=="Escape" || !stage.classList.contains("graph-fill") || document.fullscreenElement) return;
    stage.classList.remove("graph-fill");
    document.body.classList.remove("graph-fill-open");
    syncGraphFull();
  }});
  window.addEventListener("resize", ()=>{{ if(currentGraph) fitGraph(); else renderGraph(); }});
}}
bindGraph();
async function explainAlert(id){{
  const box=document.getElementById("xai");
  box.innerHTML="Đang chạy XAI…";
  try{{
    const res=await fetch("/api/explain",{{method:"POST",headers:{{"Content-Type":"application/json"}},body:JSON.stringify({{alert_id:id,with_structure:true}})}});
    const data=await res.json();
    if(!res.ok) throw new Error(data.detail||res.statusText);
    drawGraph(data.graph);
    const feats=(data.features.top_features||[]).map(f=>`<div class="feat"><span>${{f.feature}}</span><b>${{f.attribution.toFixed(4)}}</b></div>`).join("");
    box.innerHTML=`<div><b>${{data.flow.src}}</b> → <b>${{data.flow.dst}}</b> · ${{data.flow.pred_class_name}}</div>
      <div class="muted" style="margin:6px 0">IG (${{data.features.seconds.toFixed(2)}}s, x frozen) · ${{data.structure?("GNNExplainer "+data.structure.seconds.toFixed(2)+"s"):""}}</div>
      ${{feats}}
      <div class="muted" style="margin-top:8px;font-size:12px">${{data.features.limitation}}</div>`;
  }}catch(err){{ box.innerHTML=`<span class="err">${{err.message}}</span>`; }}
}}
let alertPage=1;
const ALERT_PAGE_SIZE=12;
let selectedAlert=null;
let alertQuery="";
let alertSort="ts";
let alertOrder="desc";
let alertTimer=null;
function setAlertCount(n){{
  document.getElementById("n-alert").textContent=Number(n||0).toLocaleString("vi-VN");
}}
function paintSort(){{
  document.querySelectorAll("button.sort").forEach(btn=>{{
    const on=btn.dataset.sort===alertSort;
    btn.classList.toggle("active", on);
    btn.querySelector(".mark").textContent=on?(alertOrder==="asc"?"↑":"↓"):"↕";
  }});
}}
function renderAlerts(data){{
  const body=document.getElementById("alert-body");
  body.innerHTML="";
  if(!data.alerts.length){{
    body.innerHTML=`<tr><td colspan="5" class="muted">${{data.q?"Không có cảnh báo khớp":"Chưa có cảnh báo"}}</td></tr>`;
  }}else{{
    data.alerts.forEach(a=>{{
      const tr=document.createElement("tr");
      tr.className="clickable"+(selectedAlert===a.alert_id?" selected":"");
      tr.onclick=()=>{{
        selectedAlert=a.alert_id;
        body.querySelectorAll("tr").forEach(r=>r.classList.remove("selected"));
        tr.classList.add("selected");
        explainAlert(a.alert_id);
      }};
      tr.innerHTML=`<td>${{fmt(a.ts)}}</td><td class="mono">${{a.src}}</td><td class="mono">${{a.dst}}</td><td>${{badge(a.pred_class_name,true)}}</td><td>${{(a.class_proba*100).toFixed(1)}}%</td>`;
      body.appendChild(tr);
    }});
  }}
  const start=data.total?(data.page-1)*data.page_size+1:0;
  const end=Math.min(data.total, data.page*data.page_size);
  const matched=data.q?` khớp “${{data.q}}”`:"";
  document.getElementById("alert-range").textContent=data.total?`${{start.toLocaleString("vi-VN")}}–${{end.toLocaleString("vi-VN")}} của ${{data.total.toLocaleString("vi-VN")}}${{matched}}`:"0 cảnh báo";
  document.getElementById("alert-page").textContent=`${{data.page}} / ${{data.pages}}`;
  document.getElementById("alert-prev").disabled=data.page<=1;
  document.getElementById("alert-next").disabled=data.page>=data.pages;
  setAlertCount(data.unique!=null?data.unique:data.total);
  paintSort();
}}
async function loadAlerts(page){{
  alertPage=page;
  const params=new URLSearchParams({{page:String(page),page_size:String(ALERT_PAGE_SIZE),sort:alertSort,order:alertOrder}});
  if(alertQuery) params.set("q", alertQuery);
  const res=await fetch(`/api/alerts?${{params.toString()}}`);
  const data=await res.json();
  alertPage=data.page;
  if(data.sort) alertSort=data.sort;
  if(data.order) alertOrder=data.order;
  renderAlerts(data);
  if(alertPage===1) document.getElementById("alert-fresh").hidden=true;
}}
document.getElementById("alert-prev").onclick=()=>{{ if(alertPage>1) loadAlerts(alertPage-1); }};
document.getElementById("alert-next").onclick=()=>loadAlerts(alertPage+1);
document.getElementById("alert-fresh").onclick=()=>loadAlerts(1);
document.getElementById("alert-q").oninput=(ev)=>{{
  alertQuery=ev.target.value.trim();
  clearTimeout(alertTimer);
  alertTimer=setTimeout(()=>loadAlerts(1), 200);
}};
document.querySelectorAll("button.sort").forEach(btn=>{{
  btn.onclick=()=>{{
    const key=btn.dataset.sort;
    if(alertSort===key) alertOrder=alertOrder==="asc"?"desc":"asc";
    else{{
      alertSort=key;
      alertOrder=(key==="src"||key==="dst"||key==="class")?"asc":"desc";
    }}
    loadAlerts(1);
  }};
}});
loadAlerts(1);
ws.onopen=()=>{{document.getElementById("live-text").textContent="Live";}};
ws.onclose=()=>{{document.getElementById("live-text").textContent="Mất kết nối";document.getElementById("live-dot").style.background="var(--bad)";}};
ws.onmessage=(ev)=>{{
  const msg=JSON.parse(ev.data);
  if(msg.type==="hello"){{ setAlertCount(msg.unique_alerts||0); loadAlerts(alertPage); }}
  if(msg.type==="progress"){{
    const pct=100*(msg.window_size-msg.flows_until_next_window)/msg.window_size;
    document.getElementById("bar").style.width=Math.max(0,Math.min(100,pct))+"%";
    document.getElementById("prog-text").textContent=`Flow nhận: ${{msg.total_flows.toLocaleString("vi-VN")}} · queue ${{msg.queue_depth||0}}`;
    document.getElementById("remain").textContent=msg.flows_until_next_window;
    document.getElementById("n-flow").textContent=msg.total_flows.toLocaleString("vi-VN");
    if(msg.last_flow) document.getElementById("last-flow").textContent=`Mới nhất: ${{msg.last_flow.src}} → ${{msg.last_flow.dst}} · proto ${{msg.last_flow.proto}}`;
  }}
  if(msg.type==="window_result"){{
    totalWin=(msg.total_windows!=null)?msg.total_windows:(totalWin+1);
    document.getElementById("n-win").textContent=totalWin;
    setAlertCount(msg.unique_alerts);
    procLat.push(msg.processing_latency*1000); procLat=procLat.slice(-100);
    const s=[...procLat].sort((a,b)=>a-b); document.getElementById("n-lat").textContent=s.length?s[Math.floor(s.length/2)].toFixed(0):"—";
    if(alertPage===1) loadAlerts(1);
    else if((msg.alerts||[]).length) document.getElementById("alert-fresh").hidden=false;
    const rb=document.getElementById("recent-body"); rb.innerHTML="";
    (msg.recent||[]).slice().reverse().forEach(r=>{{
      const tr=document.createElement("tr");
      tr.innerHTML=`<td>${{fmt(r.ts)}}</td><td>${{r.IPV4_SRC_ADDR}}:${{r.L4_SRC_PORT}} → ${{r.IPV4_DST_ADDR}}:${{r.L4_DST_PORT}}</td><td>${{badge(r.pred_class_name, !!r.lab_alert, !!r.is_attack && !r.lab_alert)}}</td>`;
      rb.appendChild(tr);
    }});
  }}
}};
fetch("/health").then(r=>r.json()).then(h=>{{
  if(h.model_loaded) document.getElementById("live-text").textContent="Live · model OK";
  if(h.total_windows!=null){{
    totalWin=h.total_windows;
    document.getElementById("n-win").textContent=totalWin;
  }}
  if(h.total_flows!=null) document.getElementById("n-flow").textContent=Number(h.total_flows).toLocaleString("vi-VN");
  if(h.unique_alerts!=null) setAlertCount(h.unique_alerts);
  if(h.processing_latency_p50!=null) document.getElementById("n-lat").textContent=(h.processing_latency_p50*1000).toFixed(0);
  if(h.window_size && h.flows_until_next!=null){{
    const pct=100*(h.window_size-h.flows_until_next)/h.window_size;
    document.getElementById("bar").style.width=Math.max(0,Math.min(100,pct))+"%";
    document.getElementById("prog-text").textContent=`Flow nhận: ${{Number(h.total_flows||0).toLocaleString("vi-VN")}} · queue ${{h.queue_depth||0}}`;
    document.getElementById("remain").textContent=h.flows_until_next;
  }}
}}).catch(()=>{{}});
</script>
</body></html>"""


@app.get("/", response_class=HTMLResponse)
async def index() -> str:
    return _dashboard_html()
