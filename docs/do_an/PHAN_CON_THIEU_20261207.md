# Danh sách Các Hạng mục Còn Thiếu Cần Xử lý Tiếp (Cập nhật 07/12/2026)

Tài liệu này liệt kê **các phần còn thiếu** ngoài phạm vi đã hoàn thành tại [TIEN_DO_DO_AN_20261207.md](TIEN_DO_DO_AN_20261207.md) để người thực hiện xử lý bổ sung trước khi bảo vệ.  
*(Theo xác nhận phạm vi: **không** cần chạy lại baseline truyền thống RF/XGBoost trên full 13,2M dòng CSE-CIC; giữ kết quả 1M dòng đã có kèm chú thích `subsampled`.)*

---

## 1. Phần Thực nghiệm & Số liệu trên Google Colab / Drive (nếu bổ sung)

### 1.1. Số liệu tập `TEST` cho `NF-UNSW-NB15-v2` (Multiclass)
- **Hiện trạng:** Trong `results/graduation/phase_reports/phase_02.md`, phần Multiclass của `NF-UNSW-NB15-v2` hiện mới ghi nhận kết quả trên tập **`VAL`** (`E-GraphSAGE`: Acc `97,47%`, F1-macro `0,4529`; `RF`: `98,13%` / `0,6716`; `XGBoost`: `98,05%` / `0,6078`), và trên máy Monitor không có thư mục `data/processed_v2/nf-unsw-nb15-v2/` hay `runs/nf-unsw-nb15-v2/`.
- **Cần làm:**
  1. Kiểm tra trên Google Drive (`MyDrive/GNN-NIDS_TTTN/`) xem đã có file `test_metrics.json` và `models/multiclass/baseline_metrics_test.json` cho `nf-unsw-nb15-v2` chưa; nếu có thì copy về repo để trích đúng số liệu tập `TEST`.
  2. Nếu chưa chạy `--eval-test` cho UNSW Multiclass trên Colab, chạy 1 lần trên Colab:
     ```bash
     python src/models/train_gnn_v2.py --dataset nf-unsw-nb15-v2 --task multiclass --loss cb --seed 42 --eval-test
     python src/models/train_baseline_v2.py --dataset nf-unsw-nb15-v2 --task multiclass --eval-test
     ```

### 1.2. Đa seed cho mô hình chính `E-GraphSAGE` (`seed = 43, 44`) — *Tùy chọn theo ngân sách Colab*
- **Hiện trạng:** Hiện chỉ có 1 lần chạy đầy đủ `runs/nf-cse-cic-ids2018-v2/multiclass/graphsage_cb_seed42/`. Máy Monitor chỉ lưu 4 `test_shard`, không lưu 52 `train_shard` / 12 `val_shard` (~15 GB) nên không thể chạy thêm seed tại đây.
- **Cách xử lý (chọn 1 trong 2 theo [phase_02_huan_luyen_da_lop_colab.md](phase_02_huan_luyen_da_lop_colab.md)):**
  - **Phương án A (nếu còn GPU Colab):** Chạy thêm `--seed 43` và `--seed 44` cho `nf-cse-cic-ids2018-v2` multiclass rồi báo cáo `mean ± std`.
  - **Phương án B (nếu không chạy thêm):** Công bố minh bạch trong báo cáo là **single-run (`seed=42`)** do ràng buộc tài nguyên 13,2M flows / 52 shards, không tự bịa độ lệch chuẩn.

---

## 2. Vận hành Live Soak Test 60 phút liên tục trên Lab

- **Hiện trạng:** Đã có benchmark replay tốc độ cao (`1.005.000` flows trong `120,09s` tại `results/graduation/realtime/soak_replay_nfv2.json`) và các phiên live thực nghiệm B0, S1–S4 (~20–30 phút tổng hợp), **nhưng chưa có log giám sát liên tục đúng 60 phút thời gian thực** theo checklist `docs/do_an/phase_04_realtime_dashboard.md`.
- **Cần làm trên máy Monitor (`192.168.32.135`):**
  1. Bật `uvicorn`:
     ```bash
     NIDS_MONITOR_IP=192.168.32.135 NIDS_VICTIM_IP=192.168.32.130 NIDS_ATTACKER_IP=192.168.32.134 \
     PYTHONPATH=src ./.venv-linux/bin/python -m uvicorn api.realtime_server:app --app-dir src --host 0.0.0.0 --port 8000
     ```
  2. Trên Attacker (`192.168.32.134`), chạy nền `python3 scripts/background_traffic_generator.py 192.168.32.130 --rate 10` trong 60 phút (có thể bắn xen vài đợt S1/S4 ngắn giữa chừng).
  3. Trên Monitor, chạy script thu log từng phút (ghi ra `results/graduation/realtime/soak_live_60m.json`):
     ```bash
     PYTHONPATH=src ./.venv-linux/bin/python scripts/soak_benchmark.py live --duration-sec 3600 --interval-sec 60 --out results/graduation/realtime/soak_live_60m.json
     ```
  4. Kiểm tra lại `sudo /opt/zeek/bin/zeekctl netstats` và `/opt/zeek/logs/current/capture_loss.log` sau 60 phút (đồng thời kiểm tra log rotation qua giờ của Zeek không làm dừng `realtime_server.py`).

---

## 3. Hoàn thiện Báo cáo Tốt nghiệp LaTeX & Slide Bảo vệ (Phase 06)

- **Hiện trạng:** Các chương kết quả/đánh giá trong `Nhom_A05/chapters/` chưa được điền đầy đủ số liệu mới nhất của ngày 07/12/2026; chưa dựng slide bảo vệ cuối kỳ.
- **Cần làm:**
  1. Đưa các bảng số liệu đã chốt trong `TIEN_DO_DO_AN_20261207.md` vào `Nhom_A05/`:
     - Bảng đối chuẩn Offline (`RF`, `XGBoost (1M subsampled)`, `EdgeOnlyMLP`, `E-GraphSAGE`) + bảng Ablation đồ thị (`EdgeOnlyMLP` và `Graph-Context Ablation` trên `test_shard_0..3`).
     - Kết quả XAI (24 case IG + GNNExplainer từ `phase_03.md`).
     - Kiến trúc đồng bộ 39 đặc trưng Zeek 9.0.2 (`netflow_v2_fields.zeek` + `zeek_convert.py`) & bảng A/B trước–sau nâng cấp Zeek.
     - Kết quả thực nghiệm live 5 kịch bản (B0, S1–S4 có nền xen kẽ) + ma trận nhầm lẫn + phân tích định lượng nguyên nhân S3 (`LOIC-UDP` domain shift & ngữ cảnh nút `HOIC`).
     - Số liệu vận hành (`soak_replay_nfv2.json` + `soak_live_60m.json` sau khi chạy Mục 2).
  2. Hoàn thiện sơ đồ kiến trúc tổng thể, kiểm tra trích dẫn `Nhom_A05/refs.bib`, biên dịch PDF sạch không lỗi LaTeX.
  3. Chuẩn bị slide bảo vệ (12–15 phút) và diễn tập kịch bản demo theo [HUONG_DAN_DEMO_HOI_DONG.md](HUONG_DAN_DEMO_HOI_DONG.md) (lưu ý dùng IP mới `192.168.32.134 / .130 / .135` và có sẵn Plan B replay từ `data/lab/*_live_nfv2_01/conn.log`).

---

## 4. Đồng bộ & Dọn sạch Git trước khi Nộp/Backup

- **Cần làm:**
  - Cập nhật IP mặc định trong [HUONG_DAN_DEMO_HOI_DONG.md](HUONG_DAN_DEMO_HOI_DONG.md) hoặc ghi chú rõ cặp IP máy lab hiện tại (`192.168.32.134 / .130 / .135`) để ngày demo không bấm nhầm dải `192.168.207.*`.
  - Kiểm tra `git status` trên nhánh `main`, chuẩn hóa ký tự xuống dòng (nếu có file CRLF từ Windows làm nhiễu diff), commit sạch mã nguồn + báo cáo + `metrics.json`/`manifest.json` (không commit file tạm hay checkpoint lớn ngoài cấu hình `.gitignore`).
