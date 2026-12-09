# Báo cáo Cập nhật Tiến độ & Số liệu Thực nghiệm GNN-NIDS (07/12/2026)

**Đề tài:** Xây dựng hệ thống phát hiện xâm nhập mạng dựa trên mạng nơ-ron đồ thị (E-GraphSAGE)  
**Nhóm:** D22CQAT01-N — Trần Gia Thân (N22DCAT050), Trần Xuân Đông (N22DCAT018)  
**Bản trước:** [tiến độ 05/12/2026](TIEN_DO_DO_AN_20261205.md) · **Handoff Zeek:** [HANDOFF_MONITOR_ZEEK_NETFLOW_PARITY.md](HANDOFF_MONITOR_ZEEK_NETFLOW_PARITY.md)  
**Phần còn thiếu để xử lý tiếp:** [PHAN_CON_THIEU_20261207.md](PHAN_CON_THIEU_20261207.md)

> **Quyết định phạm vi:** Không chạy lại baseline truyền thống (Random Forest / XGBoost) trên toàn bộ 13,2M dòng train — giữ nguyên kết quả baseline CSE-CIC hiện có (`train_rows_used = 1.000.000 / 13.225.205`, ghi chú rõ `subsampled = true`), tập trung vào mô hình chính **E-GraphSAGE** (đã học đầy đủ 100% 13.225.205 dòng train), đồng bộ đặc trưng Zeek live, thực nghiệm có nhãn B0/S1–S4, ablation chứng minh đóng góp đồ thị và đo hiệu năng vận hành.

---

## 1. Tổng hợp trạng thái các hạng mục đến 07/12/2026

| Hạng mục | Trạng thái 07/12 | Bằng chứng trong repo |
|---|---|---|
| **Offline ETL & E-GraphSAGE** (`UNSW-NB15-v2` & `CSE-CIC-IDS2018-v2`) | ✅ Hoàn thành (`seed=42`, full train, có đủ `test_metrics.json`) | `runs/{nf-unsw-nb15-v2,nf-cse-cic-ids2018-v2}/multiclass/graphsage_cb_seed42/test_metrics.json` |
| **Baseline truyền thống** (RF, XGBoost trên CSE-CIC) | ✅ Giữ nguyên bản 1M (`subsampled`) | `data/processed_v2/nf-cse-cic-ids2018-v2/models/{binary,multiclass}/baseline_metrics_test.json` |
| **Ablation đóng góp đồ thị** (`EdgeOnlyMLP` + Graph-Context) | ✅ Hoàn thành | `runs/.../mlp_edge_ablation_seed42/test_metrics.json`, `graph_context_ablation_shards0_3.json` |
| **XAI** (GNNExplainer + Integrated Gradients) | ✅ Hoàn thành (24 cases + on-demand API) | `results/graduation/phase_reports/phase_03.md` |
| **Đồng bộ 39 đặc trưng Zeek ↔ NetFlow V2** | ✅ Hoàn thành (Zeek 9.0.2 + 20 trường `nf_*`) | `scripts/zeek/netflow_v2_fields.zeek`, `src/api/zeek_convert.py`, `45 passed` |
| **Thực nghiệm live có nhãn B0, S1–S4** (kèm nền sạch xen kẽ) | ✅ Hoàn thành + đối chiếu A/B | `data/lab/{b0,s1,s2,s3,s4}_live_nfv2_01/`, `results/graduation/lab/LIVE_SUMMARY.md` |
| **Đo thông lượng & Soak test live 60 phút** | ✅ Hoàn thành (replay 1,005M flows + **live 60 phút** qua log rotation) | `scripts/soak_benchmark.py`, `soak_replay_nfv2.json`, `soak_live_60m.json` |
| **Viết báo cáo LaTeX & Slide (Phase 06)** | ⬜ Còn lại | Xem `PHAN_CON_THIEU_20261207.md` |

---

## 2. Kết quả Offline trên `NF-CSE-CIC-IDS2018-v2` & Ablation Đồ thị

### 2.1. Đối chuẩn chính trên tập Test (`2.829.973` flows — `raw_test.parquet` / 12 test shards)

| Mô hình | Quy mô dữ liệu học | Accuracy | Precision-macro | Recall-macro | F1-macro | MCC |
|---|---|---:|---:|---:|---:|---:|
| **Random Forest** (baseline) | 1.000.000 flows (`7,56%` train) | 98,93% | 76,08% | 77,29% | 0,7555 | 0,9514 |
| **XGBoost** (baseline) | 1.000.000 flows (`7,56%` train) | **99,56%** | **89,92%** | 76,79% | **0,7914** | **0,9799** |
| **EdgeOnlyMLP** (ablation không đồ thị, `seed=42`) | **13.225.205 flows (`100%` train)** | 99,34% | 79,18% | 64,73% | **0,6759** | 0,9699 |
| **E-GraphSAGE** (cạnh + đỉnh + message passing, `seed=42`) | **13.225.205 flows (`100%` train)** | **99,42%** | **89,32%** | **71,71%** | **0,7443** | **0,9734** |

### 2.2. Đóng góp của ngữ cảnh đồ thị (Ablation `EdgeOnlyMLP` vs. `E-GraphSAGE` trên cùng split & CB Loss $\beta=0,999$)
- So với `EdgeOnlyMLP` chỉ dùng 39 đặc trưng cạnh trên đúng 13,22M flow train: **E-GraphSAGE** tăng **F1-macro thêm `+0,0684`** (`0,6759 → 0,7443`), **Precision-macro `+10,14%`** (`79,18% → 89,32%`) và **Recall-macro `+6,98%`** (`64,73% → 71,71%`).
- Các lớp hưởng lợi rõ rệt nhất từ cấu trúc đồ thị `IP:cổng`:
  - `DDOS attack-LOIC-UDP`: F1 **`0,1939` → `1,0000` (`+0,8061`)**
  - `Brute Force -XSS`: F1 **`0,0000` → `0,1761` (`+0,1761`)**
  - `Brute Force -Web`: F1 **`0,0000` → `0,0282` (`+0,0282`)**
  - `DDoS attacks-LOIC-HTTP`: F1 **`0,9793` → `0,9958` (`+0,0165`)**

### 2.3. Graph-Context Ablation trên checkpoint E-GraphSAGE (`test_shard_0000..0003.pt`)

| Chế độ đánh giá | Accuracy | Precision-macro | Recall-macro | F1-macro | MCC |
|---|---:|---:|---:|---:|---:|
| `full_graph` (đầy đủ cạnh + 43 đặc trưng đỉnh + đồ thị) | 99,42% | 82,71% | 71,76% | **0,7445** | 0,9733 |
| `zero_node_features` (bỏ 43 đặc trưng đỉnh đầu vào) | 99,37% | 75,83% | 71,22% | **0,7216** | 0,9709 |
| `shuffled_topology` (xáo trộn cấu trúc đồ thị) | 63,41% | 23,05% | 7,64% | **0,0620** | 0,0162 |
| `no_message_passing` (tắt truyền thông điệp) | 33,79% | 19,74% | 33,36% | **0,1552** | 0,1718 |

---

## 3. Nâng cấp Zeek 9.0.2 & Đồng bộ 39 đặc trưng NetFlow V2

1. **Tầng thu thập (`scripts/zeek/netflow_v2_fields.zeek`):**
   - Nạp trên Zeek `9.0.2` tại `/opt/zeek/share/zeek/site/local.zeek`, xuất đủ **20 trường `nf_*`** vào `conn.log`: `nf_min_ttl`, `nf_max_ttl`, `nf_win_max_in`, `nf_win_max_out`, `nf_min_pkt_len`, `nf_max_pkt_len`, 5 bucket histogram kích thước gói (`nf_hist_0_128` .. `nf_hist_1024_1514`), 8-bit `nf_tcp_flags` / `nf_client_tcp_flags` / `nf_server_tcp_flags`, theo dõi retransmit RFC-1982 (`nf_rexmit_in/out_pkts/bytes`), và `nf_dur_in_ms` / `nf_dur_out_ms`.
2. **Tầng chuyển đổi (`src/api/zeek_convert.py`):**
   - Ưu tiên dùng 20 cột `nf_*` đo thật, tự động fallback về logic cũ với các log không có `nf_*` (giữ tương thích ngược 100%).
   - Chuyển `IN_BYTES`, `OUT_BYTES`, `*_SECOND_BYTES`, `*_AVG_THROUGHPUT` sang **byte tầng IP** (`orig_ip_bytes`/`resp_ip_bytes`) khớp định nghĩa NetFlow V2; giữ đơn vị mili-giây cho `DURATION_IN`/`DURATION_OUT` khớp `raw_test.parquet`.
   - Kiểm thử tự động (`pytest src -q -p no:cacheprovider`): **`45 passed, 1 skipped`**.
3. **Sửa lỗi thực tế phát sinh khi triển khai lab:**
   - Sửa `scripts/background_traffic_generator.py` từ thăm dò cổng đóng (`9, 10009..10011`) sang lưu lượng hợp lệ theo phân phối Poisson (HTTP GET 67%, DNS UDP 20%, FTP 8%, ICMP 4%, tùy chọn `--ssh` tắt mặc định kèm ghi nhận ngưỡng ~8 phiên SSH/cửa sổ bị nhận nhầm).
   - Sửa `scripts/lab/s4_http_flow_shape.py` từ 20 đoạn POST `150B` (rơi vào bucket `128–256B` giống SSH) sang HTTP/1.1 Keep-Alive GET burst (~390–400B/request, rơi vào `256–512B` và `512–1024B`).
   - Vá đồng bộ hiển thị số cửa sổ/flow khi F5 trình duyệt trên `src/api/realtime_server.py`.

---

## 4. Thực nghiệm Live có nhãn (B0, S1–S4) & Đối chiếu A/B

Điều kiện đo thực tế trên hạ tầng 3 máy (`Attacker 192.168.32.134` → `Victim 192.168.32.130`, `Monitor 192.168.32.135`, `window_size = 2000`, `overlap = 0.5`, **giữ nguyên mô hình gốc không fine-tune**, chạy xen kẽ traffic nền sạch từ `background_traffic_generator.py`):

### 4.1. Bảng kết quả chính thức (`src/lab/evaluate_run.py`)

| Kịch bản | Capture ID | Flows có nhãn (`TP/FP/FN/TN`) | Binary Acc | Precision | Recall | F1 | Đúng lớp trên Attack | FP trên Victim | First Alert (s) |
|---|---|---:|---:|---:|---:|---:|---:|---:|---:|
| **B0** (Benign nền) | `b0_live_nfv2_01` | `5.462` (`0/102/0/5.360`) | **98,13%** | — | — | — | — | **0 / 5.462** | — |
| **S1** (`FTP-BruteForce`) | `s1_live_nfv2_01` | `659` (`482/33/0/144`) | **94,99%** | **93,59%** | **100,00%** | **0,9669** | **100,0%** (`482/482`) | **6** | **3,73** |
| **S2** (`SSH-Bruteforce`) | `s2_live_nfv2_01` | `3.459` (`70/167/0/3.222`) | **95,17%** | 29,54% | **100,00%** | 0,4560 | **100,0%** (`70/70`) | **36** | **12,30** |
| **S3** (`LOIC-UDP`) | `s3_live_nfv2_01` | `8.485` (`0/113/5.186/3.186`) | 37,55% | 0,00% | 0,00% | 0,0000 | **0,0%** (`0/5.186`) | **0** | `null` |
| **S4** (`DoS-Hulk`) | `s4_live_nfv2_01` | `6.477` (`1.939/146/682/3.710`) | **87,22%** | **93,00%** | **73,98%** | **0,8241** | **73,98%** (`1.939/2.621`) | **36** | **7,62** |

### 4.2. So sánh A/B: Trước vs. Sau nâng cấp Zeek (trên cùng 5 capture)

| Kịch bản | Zeek cũ (không `nf_*`) | Zeek mới (đủ 20 cột `nf_*`) | Chênh lệch / Ý nghĩa |
|---|---|---|---|
| **B0** | Acc `98,00%`, FP `109` | Acc **`98,13%`**, FP **`102`** | Victim giữ `0 FP`; giảm FP ngoài lab |
| **S1** | Acc `94,39%`, F1 `0,9630`, FP `37` | Acc **`94,99%`**, F1 **`0,9669`**, FP **`33`** | Tăng Accuracy/F1, giảm FP |
| **S2** | Acc `95,11%`, F1 `0,4531`, FP `169` | Acc **`95,17%`**, F1 **`0,4560`**, FP **`167`** | Giữ Recall `100%`, giảm nhẹ FP |
| **S4** | Acc `72,58%`, F1 `0,6912`, FP `1.143` (Victim `621`) | Acc **`87,22%`**, F1 **`0,8241`**, FP `146` (Victim `36`) | **Acc +14,64%, F1 +0,1329, FP giảm ~8× (Victim giảm 17×)** |
| **S3** | Acc `87,67%`, TP `4.783` (nhưng **0% đúng lớp**, nhầm sang `Slowloris`/`Hulk`) | Acc `37,55%`, TP `0` (đúng lớp `0%`) | Zeek cũ gán giả `TCP_WIN_MAX` cho UDP làm đoán nhầm sang TCP DoS; Zeek mới đo thật `TCP_WIN_MAX=0` nên lộ đúng domain shift |

### 4.3. Phân tích định lượng giới hạn trên S3 (`DDOS attack-LOIC-UDP`)
1. **Lệch quy mô gói tin:** `LOIC-UDP` trong `raw_test.parquet` có trung vị **99.754 gói/flow, 5,98 MB, 60B/gói, 100s** (kèm lỗi `FLOW_DURATION_MILLISECONDS ≈ 4,19 triệu ms`), còn `s3_udp_flow_shape.py` là **36 gói/flow, 5,2 KB, 145B/gói, 0,36s**.
2. **Phụ thuộc ngữ cảnh đồ thị đa nguồn:** Ngay cả khi lấy chính **325 dòng `LOIC-UDP` thật từ `raw_test.parquet`** dựng thành đồ thị riêng (hoặc đổi về 1 nguồn → 1 đích, hoặc trộn với 1.675 flow nền sạch), mô hình đều dự đoán **`Benign` 325/325**, vì trong Row Group 0 của `raw_test.parquet`, nút nạn nhân `172.31.69.28:80` nhận đồng thời **60.112 flow `DDOS attack-HOIC`** + `119` `LOIC-UDP` từ 10 IP nguồn (chỉ có 1 flow Benign).

---

## 5. Kết quả Benchmark Hiệu năng Vận hành (`scripts/soak_benchmark.py`)

Đo stress replay trên CPU Monitor (`2 vCPU`, `window_size=2000`, `overlap=0.5`, lặp qua `31.347` flow live của 5 capture trong `120,09s`, file kết quả `results/graduation/realtime/soak_replay_nfv2.json`):

| Chỉ số | Giai đoạn 1 (0–20s) | Giai đoạn 2–6 (20–120s) | Tổng / Trung bình toàn phiên |
|---|---:|---:|---:|
| Thông lượng (`flows/s`) | `7.077,3` | `8.415,6` – `8.781,7` | **`8.368,7 flows/s`** (`1.005.000` flows / `1.004` cửa sổ) |
| Độ trễ toàn cửa sổ `p50` | `129,12 ms` | `108,46` – `112,77 ms` | **`112,41 ms`** |
| Độ trễ toàn cửa sổ `p95` | `214,23 ms` | `131,47` – `145,59 ms` | **`161,85 ms`** |
| Độ trễ forward model `p50` / `p95` | `7,24 / 20,50 ms` | `6,27–6,40 / 8,05–8,71 ms` | **`6,40 ms` / `10,12 ms`** |
| RAM RSS tiến trình | `586,2 MB` | `586,2` – `586,6 MB` | **`586,6 MB`** (ổn định, không rò rỉ bộ nhớ) |

Trên Zeek live (`/opt/zeek/logs/current/capture_loss.log`), tỷ lệ mất gói đo thực tế ở mức **`0,0%` – `0,0012%`**.

### 5.2. Soak test live 60 phút liên tục (`results/graduation/realtime/soak_live_60m.json`)
Chạy liên tục **`3.600,01 giây`** (61 mẫu mỗi 60 giây) với Zeek 9.0.2 + `uvicorn` (`window_size=2000`, `overlap=0.5`) và lưu lượng nền thực tế từ `background_traffic_generator.py` sang Victim `192.168.32.130`:
- **Tổng lượng xử lý:** `195 → 44.107` flows (`43.912` flow mới, ~`12,2 flows/s`), **`43` cửa sổ đầy đủ**.
- **Chịu lỗi & Log Rotation:** Đi qua mốc xoay log theo giờ lúc **`18:00:00`** (`conn.17:32:35-18:00:00.log.gz`, 800 KB → mở `conn.log` mới), `api/reader.py` bắt lại inode mới liên tục; **`max queue_depth = 20`**, **`drop_count = 0`**, **`error_count = 0`**.
- **Độ trễ vận hành (58 mẫu khi `win >= 1`):** `proc_p50` cuối phiên **`201,59 ms`** (trung vị các phút `223,51 ms`), `proc_p95` cuối phiên **`358,33 ms`** (trung vị `295,64 ms`), `model_p50` **`22,20 ms`**.
- **Tài nguyên & mất gói:** CPU `load1` trung vị **`0,14`** (tối đa `0,68`); RAM trống **`5.068,9 MB → 5.333,3 MB`** (không rò rỉ RAM); `capture_loss.log` sau rotation ghi **`0,0%` loss** (`0` gaps / `214.211` acks).

---

## 6. Bổ sung số liệu TEST bộ phụ `NF-UNSW-NB15-v2` (Multiclass) & Đối chiếu Yêu cầu Đề tài

### 6.1. Kết quả `TEST` E-GraphSAGE Multiclass (`NF-UNSW-NB15-v2` — `357.500` flows)
*(Nguồn: `runs/nf-unsw-nb15-v2/multiclass/graphsage_cb_seed42/test_metrics.json`, `hidden_dim = 32`, `seed = 42`)*

| Phạm vi đánh giá | Accuracy | Precision-macro | Recall-macro | F1-macro | MCC | AUC-ROC |
|---|---:|---:|---:|---:|---:|---:|
| **Toàn tập Test (`357.500` flows)** | **97,49%** | **50,20%** | **49,50%** | **0,4688** | **0,8252** | **0,9938** |
| **Riêng Novel flows (`25.389` flows)** | 86,92% | 33,50% | 37,53% | 0,3392 | 0,7686 | 0,9535 |

### 6.2. Đối chiếu nhanh Toàn bộ Yêu cầu Đề tài (Kỹ thuật & Thực nghiệm — cập nhật 08/12/2026)

| Yêu cầu theo đề cương đồ án | Trạng thái | Bằng chứng xác nhận |
|---|:---:|---|
| Môi trường ảo hóa + Thống nhất lược đồ đặc trưng offline ↔ live | ✅ Đã hoàn thành | Lab 3 VM + `netflow_v2_fields.zeek` (20 trường `nf_*`) + `zeek_convert.py` (`45 passed`) |
| Tiền xử lý, khử trùng lặp, chuẩn hóa NetFlow-v2 | ✅ Đã hoàn thành | ETL v2 cho cả `UNSW-NB15-v2` & `CSE-CIC-IDS2018-v2` (`flow_id_overlap = 0`) |
| Baseline học máy truyền thống & GNN nhị phân $\rightarrow$ đa lớp | ✅ Đã hoàn thành | Đủ RF/XGBoost + E-GraphSAGE (Binary & Multiclass) + Ablation (`EdgeOnlyMLP` & Graph-Context) |
| Giải thích mô hình trên đồ thị (đỉnh, cạnh, đặc trưng) | ✅ Đã hoàn thành | `src/explain/` (PyG `GNNExplainer` + Captum `IntegratedGradients`), 24 cases + API on-demand |
| Pipeline bắt gói, cửa sổ trượt, dựng đồ thị, tích hợp model | ✅ Đã hoàn thành | `src/api/` đọc live Zeek `conn.log` $\rightarrow$ cửa sổ `2000` flows $\rightarrow$ `best_bundle.pt` multiclass |
| Dashboard hiển thị cảnh báo, đồ thị luồng liên quan | ✅ Đã hoàn thành | `src/api/realtime_server.py` (cảnh báo đa lớp, tìm kiếm/phân trang, canvas đồ thị, XAI on-demand) |
| Thực nghiệm $\ge$ 4 kịch bản tấn công trực tiếp trên hạ tầng ảo | ✅ Đã hoàn thành | 5 hồ sơ live có nhãn đối chứng `B0`, `S1–S4` (`data/lab/*_live_nfv2_01/`, `LIVE_SUMMARY.md`) |
| Đánh giá Acc, Precision, Recall, F1, Ma trận nhầm lẫn & hiệu năng | ✅ Đã hoàn thành | Offline + Lab + Replay `1.005.000` flows (`soak_replay_nfv2.json`) + Live Soak 60 phút (`soak_live_60m.json`: `44.107` flows, `43` cửa sổ, `drop_count = 0`, qua log rotation `18:00:00`) |

---

## 7. Bổ sung số liệu từ đợt đồng bộ 09/12/2026 (`e297000`, `3b81f10`)

Chi tiết đầy đủ đã được tổng hợp đối chiếu Drive tại [TIEN_DO_DO_AN_20261206.md](TIEN_DO_DO_AN_20261206.md) (mục 13). Tóm tắt các số liệu mới nhất:

### 7.1. Baseline `NF-UNSW-NB15-v2` trên tập `TEST` (`357.542` flows — train full `1.673.192` flows)
| Bài toán | Mô hình | Accuracy | Precision-macro | Recall-macro | F1-macro | MCC | AUC-ROC | F1 flow mới |
|---|---|---:|---:|---:|---:|---:|---:|---:|
| Binary | Random Forest | 99,54% | **98,35%** | 98,26% | 0,9830 | 0,9661 | 0,9991 | 0,9306 |
| Binary | XGBoost | **99,56%** | 98,10% | 98,66% | **0,9838** | **0,9675** | **0,9997** | **0,9407** |
| Binary | E-GraphSAGE | 99,41% | 96,59% | **99,23%** | 0,9787 | 0,9579 | 0,9988 | 0,9386 |
| Multiclass (10) | Random Forest | **98,19%** | 69,25% | **73,59%** | **0,6822** | **0,8701** | 0,9835 | **0,5367** |
| Multiclass (10) | XGBoost | 98,10% | **71,52%** | 61,18% | 0,6366 | 0,8634 | 0,9878 | 0,5346 |
| Multiclass (10) | E-GraphSAGE | 97,49% | 50,20% | 49,50% | 0,4688 | 0,8252 | **0,9938** | 0,3392 |

### 7.2. Chỉ số `F1 trên flow mới` của E-GraphSAGE trên `CSE-CIC` & Phân bố XAI
* **CSE-CIC `novel_only` F1 (E-GraphSAGE):** Binary = **`0,9539`** (RF `0,9356`, XGB `0,9545`); Multiclass = **`0,6541`** (RF `0,8263`, XGB `0,7698`).
* **Phân bố XAI (`fidelity_table.csv`, 24 cases, GNNExplainer 40 epochs theo `run_meta.json`):**
  * `necessity_drop`: mean **`1,962`**, median **`1,022`**, min `0,000`, max `8,536`, std `2,466` (so với ngẫu nhiên: mean **`0,061`**; `22/24` case cao hơn đối chứng ngẫu nhiên).
  * `sufficiency_gap_vs_base`: mean `−0,808`, median `0,751`, min `−22,456`, max `11,604`, std `11,518`.

### 7.3. Kết quả Độ ổn định XAI (`stability_summary.json`) & `EdgeOnlyMLP` `novel_only` (đã chạy `09/12/2026`)
* **Độ ổn định giải thích XAI (`src/explain/run_stability.py`, 24 cases, `n_seeds=5`, `n_trials=5`, `gnn_epochs=40`, `top_k=10`, `noise_std=0.1`, `ig_steps=32`, CPU):**
  * **Integrated Gradients (IG):** rất ổn định trên cả 24 case — `feat_spearman_abs_attr` mean **`0,9687`** (min `0,9490`, max `0,9852`), `feat_jaccard_topk` mean **`0,8841`** (median `0,8909`), `feat_top1_agreement` mean **`0,9417`** (median `1,0000`), `feat_prediction_kept = 1,0000`.
  * **GNNExplainer (Cấu trúc):** thứ hạng toàn cục rất ổn định (`struct_spearman_mask` mean **`0,9828`**, median `0,9996`, min `0,9217`), nhưng tập `top_k=10` phân hóa theo mật độ lân cận (`struct_jaccard_topk` mean **`0,3882`**, median **`0,1342`**, min `0,0`, max `1,0`; `struct_top1_agreement` mean **`0,1583`**): cao ở `FTP-BruteForce` (`1,00`), `SSH-Bruteforce` (`0,74–1,00`), `Bot` (`0,50–0,84`) và thấp (`0,00–0,18`) ở các flow DDoS/Benign/Web có nhiều cạnh ngữ cảnh đồng hạng.
* **`EdgeOnlyMLP` `novel_only` (Phần A `04_phase03_mlp_novel_stability.ipynb` trên Colab, `train_flows=13.225.205`):**
  * Do trên Drive chưa lưu checkpoint `best.pt` cũ nên script train lại (`seed=42`, `best_epoch=4`, `val_f1=0,7218`): `full_test` đạt `Accuracy = 0,9935`, `F1-macro = 0,7201`, `Precision-macro = 0,7917`, `Recall-macro = 0,6913`, `MCC = 0,9702`; **`novel_only`** (`1.251.426` flows) đạt **`F1-macro = 0,6124`**, `Accuracy = 0,9901`, `Precision-macro = 0,6408`, `Recall-macro = 0,6348`, `MCC = 0,9017`, `AUC-ROC = 0,9216`.
  * **Lưu ý đối chiếu:** Run ablation gốc lưu tại `results/graduation/ablations/mlp_edge_ablation_seed42_test_metrics.json` đạt `full_test F1-macro = 0,6759` (`best_epoch=7`). Do run trên Colab không dùng cùng checkpoint cũ (lệch `full_test`), khi trích dẫn số `novel_only = 0,6124` cần ghi chú đây là từ lần train lại `full_test = 0,7201`. Dù so với run gốc (`0,6759`) hay run lại (`0,7201`), `E-GraphSAGE` vẫn vượt cả trên `full_test` (`0,7443`) lẫn `novel_only` (`0,6541` vs `0,6124`, `+0,0417`).
* **Chốt cấu hình báo cáo E-GraphSAGE Multiclass:** thống nhất công bố theo **single-run (`seed=42`)** (không chạy thêm seed `43, 44` do chi phí huấn luyện trên `13,2M flows / 52 shards`).
