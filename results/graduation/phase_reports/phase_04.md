# Báo cáo Phase 04 — Pipeline realtime & dashboard

Ngày cập nhật: **04/12/2026**.  
Trạng thái: **HOÀN THÀNH** (nâng cấp từ demo binary thực tập lên multiclass bundle + dashboard/XAI).

## 1. Phạm vi đã làm

| Hạng mục | Chi tiết |
|---|---|
| Model | `best_bundle.pt` multiclass CSE-CIC + `contract.json` / scaler `processed_v2` |
| Reader | `api/reader.py`: chờ file, dòng dở, truncate, rotation (inode), replay `NIDS_REPLAY=1`, bỏ BOM |
| Queue | Hàng đợi hữu hạn `NIDS_QUEUE_MAX` — đầy thì drop + đếm |
| Window | Step overlap + **timeout partial** (`NIDS_WINDOW_TIMEOUT`, `NIDS_MIN_PARTIAL`) |
| Inference | Multiclass: `pred_class_name`, `is_attack`, `attack_proba`; snapshot graph cho XAI |
| Dedup | Alert theo `uid` (JSONL persist) |
| API | `/health`, `/api/alerts`, `POST /api/explain`, WebSocket `/ws`, UI `/` |
| Dashboard | Cảnh báo đa lớp, traffic gần nhất, canvas đồ thị, XAI on-demand |

## 2. Module mới / sửa

- `src/api/config.py`, `reader.py`, `store.py`, `graph_view.py`
- `src/api/infer.py` (rewrite multiclass bundle)
- `src/api/window_buffer.py` (timeout)
- `src/api/realtime_server.py` (pipeline + UI)
- `src/api/tests/test_phase04.py`

## 3. Lệnh chạy

```bash
# Lab Zeek (live)
set NIDS_CONN_LOG=/opt/zeek/logs/current/conn.log
set NIDS_REPLAY=0

# Hoac replay file mau
set NIDS_CONN_LOG=results/graduation/realtime/sample_conn.log
set NIDS_REPLAY=1
set NIDS_WINDOW_SIZE=32

python -m uvicorn api.realtime_server:app --app-dir src --host 0.0.0.0 --port 8000
```

Mở `http://127.0.0.1:8000`. Health: `GET /health`.

## 4. Kiểm thử đã chạy

```bash
python -m pytest src/api/tests/test_phase04.py -v
```

**5/5 passed** (window/timeout, dedup, subgraph, reader, infer multiclass).

Smoke local (04/12/2026): replay `sample_conn.log` 80 flow, `window_size=32` → `total_windows=21`, `unique_alerts>0`, `error_count=0`, `processing_latency_p50≈26ms` (CPU, cửa sổ nhỏ). `POST /api/explain` trả top IG + graph nodes.

## 5. Giới hạn

1. Zeek→NetFlow vẫn xấp xỉ một phần feature (như demo cũ) — không phải feature parity đầy đủ.  
2. Cửa sổ train chuẩn = 2000; demo local có thể giảm bằng `NIDS_WINDOW_SIZE` (ghi rõ khi báo cáo).  
3. Snapshot XAI chỉ giữ ~64 cửa sổ gần nhất trong RAM.  
4. Soak 60 phút / rotation lab thật để lại Phase 05.

## 6. Checklist nghiệm thu (code)

- [x] Multiclass bundle + schema check lúc load  
- [x] Reader rotation/truncate/replay/dòng lỗi  
- [x] Queue hữu hạn + drop count  
- [x] Window timeout partial  
- [x] Dedup unique alert theo uid  
- [x] Graph + XAI on-demand đúng snapshot  
- [x] Health có latency p50/p95 (không gọi là E2E attack latency)  
- [ ] Soak 60 phút lab (chuyển Phase 05)  
