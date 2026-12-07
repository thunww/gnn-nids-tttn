# Báo cáo Phase 04 — Pipeline realtime & dashboard

Ngày cập nhật: **07/12/2026**.  
Trạng thái: **HOÀN THÀNH** (nâng cấp từ demo binary thực tập lên multiclass bundle + dashboard/XAI + Zeek 9.0.2 `nf_*` parity).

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

**14/14 passed** trong `src/api/tests/` (`pytest src -q` đạt `45 passed, 1 skipped`).

Benchmark replay đa giai đoạn (`scripts/soak_benchmark.py replay`, 120,09s trên CPU, `window_size=2000`, `overlap=0.5`, file `results/graduation/realtime/soak_replay_nfv2.json`): tổng cộng **1.005.000 flows / 1.004 cửa sổ**, thông lượng trung bình **`8.368,7 flows/s`**, `proc_p50 = 112,41 ms`, `proc_p95 = 161,85 ms`, `model_p50 = 6,40 ms`, `model_p95 = 10,12 ms`, RAM RSS ổn định **`586,2 → 586,6 MB`**. Zeek live `capture_loss.log` ghi nhận mất gói `0,0%` – `0,0012%`.

## 5. Giới hạn

1. Đã đồng bộ 20 trường packet-level `nf_*` trên Zeek 9.0.2 (`scripts/zeek/netflow_v2_fields.zeek`) + byte tầng IP trong `zeek_convert.py`, loại bỏ xấp xỉ mặc định cho TTL, TCP window, histogram, TCP flags, retransmit và duration 2 chiều.  
2. Cửa sổ train chuẩn = 2000; demo local có thể giảm bằng `NIDS_WINDOW_SIZE` (ghi rõ khi báo cáo).  
3. Snapshot XAI chỉ giữ ~64 cửa sổ gần nhất trong RAM.  
4. Đã có benchmark replay 1,005M flows và các phiên live ~20–30 phút; soak live 60 phút liên tục có sẵn lệnh `scripts/soak_benchmark.py live --duration-sec 3600` (xem `docs/do_an/PHAN_CON_THIEU_20261207.md`).

## 6. Checklist nghiệm thu (code)

- [x] Multiclass bundle + schema check lúc load  
- [x] Reader rotation/truncate/replay/dòng lỗi  
- [x] Queue hữu hạn + drop count  
- [x] Window timeout partial  
- [x] Dedup unique alert theo uid  
- [x] Graph + XAI on-demand đúng snapshot  
- [x] Health có latency p50/p95 + đồng bộ số cửa sổ/flow khi F5 trình duyệt  
- [x] Benchmark replay 1,005M flows p50/p95 theo giai đoạn; soak live 60 phút ghi nhận vào danh sách việc còn lại (`PHAN_CON_THIEU_20261207.md`)
