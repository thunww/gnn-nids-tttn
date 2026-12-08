# Mã nguồn GNN-NIDS

Hệ thống phát hiện xâm nhập mạng bằng **E-GraphSAGE**: mỗi flow là một cạnh, mỗi cặp IP:port là một đỉnh, mô hình phân loại từng cạnh (flow).

Mã nguồn có **hai pipeline song song**. Đừng trộn lẫn:

| | Pipeline thực tập (báo cáo PDF) | Pipeline đồ án (protocol mới) |
|---|---|---|
| Mục đích | Tái lập số liệu trong `NguyenHoangThanh_A05_BCCK.pdf` | Kết quả của đồ án tốt nghiệp |
| Bài toán | Chỉ binary (Benign/Attack) | Binary **và** multiclass (CSE-CIC 15 lớp, UNSW 10 lớp) |
| Split | Baseline chia ngẫu nhiên, GNN chia theo khối (hai cách khác nhau) | **Một split chung theo khối** cho RF, XGBoost, GNN |
| Chuẩn hóa | Scaler fit ở nhánh bảng, áp sang nhánh đồ thị | Scaler **chỉ fit trên flow train** |
| Dữ liệu ra | `data/processed/` | `data/processed_v2/` |
| File | `run_etl.py`, `run_graph_builder.py`, `train_gnn.py`... (không có hậu tố) | File có hậu tố `_v2`, cùng `explain/`, `lab/`, `api/` |

Tài liệu chi tiết: [docs/README.md](../docs/README.md) (phần thực tập, khớp PDF) và [docs/do_an/README.md](../docs/do_an/README.md) (kế hoạch và các phase của đồ án). Số liệu và trạng thái mới nhất: [docs/do_an/TIEN_DO_DO_AN_20261205.md](../docs/do_an/TIEN_DO_DO_AN_20261205.md). Báo cáo từng phase: `results/graduation/phase_reports/`.

---

## 1. Luồng của đồ án

```text
CSV NetFlow v2
  → etl/run_etl_v2.py        flow_id, loại trùng, split khối, scaler train-only
  → graph/run_graph_builder_v2.py   đồ thị theo từng split, ghi shard
  → models/train_baseline_v2.py     RF, XGBoost (cùng split)
  → models/train_gnn_v2.py          E-GraphSAGE (binary / multiclass), best_bundle.pt
  → explain/run_explain.py          GNNExplainer + Integrated Gradients
  → api/realtime_server.py          Zeek conn.log → cửa sổ → model → dashboard + XAI
  → lab/evaluate_run.py             conn.log + manifest → so ground truth
```

Binary không dựng đồ thị riêng: `train_gnn_v2.py --task binary` dùng lại đồ thị multiclass và gộp mọi lớp khác Benign thành Attack lúc nạp (tiết kiệm khoảng 15 GB với CSE-CIC).

## 2. Chạy pipeline đồ án

Chạy từ gốc repo, với `PYTHONPATH=src` (PowerShell: `$env:PYTHONPATH="src"`).

```bash
# 1. ETL (CSE-CIC cần ~10 GB RAM, nên chạy trên Colab: notebooks/02_phase01_cse_cic_etl_graph.ipynb)
python src/etl/run_etl_v2.py --dataset nf-cse-cic-ids2018-v2

# 2. Đồ thị (chỉ multiclass)
python src/graph/run_graph_builder_v2.py --dataset nf-cse-cic-ids2018-v2 --task multiclass --workers 2

# 3. Baseline (đánh giá val; thêm --eval-test chỉ khi chốt cấu hình)
python src/models/train_baseline_v2.py --dataset nf-cse-cic-ids2018-v2 --task multiclass

# 4. GNN (GPU, notebooks/03_phase02_train_gnn.ipynb); resume tự động từ last.pt
python src/models/train_gnn_v2.py --dataset nf-cse-cic-ids2018-v2 --task multiclass --loss cb --seed 42
python src/models/train_gnn_v2.py --dataset nf-cse-cic-ids2018-v2 --task binary     --loss cb --seed 42
python src/models/train_gnn_v2.py ... --eval-test     # chỉ chạy MỘT lần, khi đã khóa cấu hình

# 5. Giải thích
python src/explain/run_explain.py --dataset nf-cse-cic-ids2018-v2 --n-cases 24 --seed 42

# 5b. Độ ổn định giải thích (cần best_bundle.pt và shard test; notebooks/04_phase03_mlp_novel_stability.ipynb)
python src/explain/run_stability.py --dataset nf-cse-cic-ids2018-v2 --n-seeds 5

# 5c. Ablation EdgeOnlyMLP (thêm --eval-only nếu đã có best.pt)
python src/models/train_mlp_ablation.py --dataset nf-cse-cic-ids2018-v2 --task multiclass

# 6. Dashboard thời gian thực (xem mục 5)
python -m uvicorn api.realtime_server:app --app-dir src --host 0.0.0.0 --port 8000

# 7. Đánh giá một phiên lab
python src/lab/evaluate_run.py --capture-dir data/lab/<capture_id>
```

---

## 3. Các module

### 3.1 `etl/` — dữ liệu

| File | Vai trò |
|---|---|
| `config.py` | Tên cột (4 định danh, `Label`, `Attack`) và danh sách dataset |
| `load.py`, `clean.py`, `split.py`, `scale.py`, `run_etl.py` | **Thực tập**: đọc, làm sạch, chia ngẫu nhiên 70/15/15, clip phân vị 99% + StandardScaler |
| `protocol.py` | **Đồ án**: `flow_id`, `block_split` (chia khối + purge gap), mapping nhãn khóa theo task (`benign_class_id`), `fit_preprocessor` train-only, audit chồng lấp (`cross_split_overlap`, `novel_flow_ids`) |
| `run_etl_v2.py` | **Đồ án**: đọc CSV theo khối vào float32 (tiết kiệm RAM), loại trùng bằng hash dòng, chia split, ghi `flows.parquet`, `raw_test.parquet`, `contract.json`, `audit_etl.json`, `class_support_*.csv`, `novel_flow_ids.parquet` |
| `tests/test_protocol.py` | Kiểm thử: split không giao nhau, scaler chỉ học từ train, lớp vắng, đảo thứ tự feature |

### 3.2 `graph/` — dựng đồ thị

| File | Vai trò |
|---|---|
| `nodes.py`, `edges.py`, `node_features.py` | Đỉnh IP:port, cạnh có hướng, đặc trưng đỉnh 43 chiều (bậc vào/ra, PageRank, clustering + trung bình 39 đặc trưng cạnh) |
| `windowing.py`, `config.py` | Cửa sổ trượt: CSE-CIC 2.000 flow, UNSW 500 flow, chồng lấp 50% |
| `build_graph.py` | Ghép đỉnh, cạnh, đặc trưng thành `Data` của PyG. Tùy chọn `target_col` và `flow_id_col` (tương thích ngược với bản thực tập) |
| `run_graph_builder.py` | **Thực tập**: dựng toàn bộ rồi chia khối |
| `run_graph_builder_v2.py` | **Đồ án**: dựng trong từng split (cửa sổ không cắt ranh giới), ghi shard 256 đồ thị, lưu `flow_id` theo thứ tự cạnh, ghi `meta.json` |
| `tests/test_graph_builder.py` | Kiểm thử đồ thị |

### 3.3 `models/` — mô hình và huấn luyện

| File | Vai trò |
|---|---|
| `sage_layer.py`, `graphsage.py` | **Kiến trúc E-GraphSAGE** (dùng chung hai pipeline): 2 lớp truyền thông điệp kết hợp đặc trưng đỉnh hàng xóm và cạnh, tổng hợp bằng phép cộng; bộ phân loại ghép embedding đỉnh nguồn, đích và đặc trưng cạnh |
| `gcn.py`, `gat.py` | Kiến trúc so sánh giai đoạn đầu (không dùng trong kết quả cuối) |
| `baselines.py` | Random Forest và XGBoost |
| `gnn_config.py`, `config.py` | Siêu tham số (hidden 128, LR 0,001, batch 32, patience 15, CB β = 0,999) |
| `metrics.py`, `train_baseline.py`, `train_gnn.py`, `train_gnn_transfer.py`, `shard_graphs.py`, `evaluate_test.py`, `evaluate_cross_dataset.py` | **Thực tập**: train nhị phân, TN1 (cùng bộ), TN2 (chéo bộ) |
| `train_baseline_v2.py` | **Đồ án**: RF/XGBoost trên split chung, metric theo task, F1 riêng trên "flow mới" |
| `train_mlp_ablation.py` | **Đồ án**: ablation EdgeOnlyMLP (chỉ 39 đặc trưng cạnh, không đồ thị), cùng split và loss, để đo đóng góp của ngữ cảnh đồ thị. Báo cả `full_test` và `novel_only` (flow mới); `--eval-only` nạp `best.pt` đã lưu và chỉ đánh giá |
| `train_gnn_v2.py` | **Đồ án**: binary/multiclass, loss `ce`/`cb`/`weighted`, seed, **resume đầy đủ** (model + optimizer + scheduler + epoch), validation **theo flow duy nhất** (trung bình xác suất qua cửa sổ chồng lấp), model bundle, đánh giá test một lần |
| `tests/` | Kiểm thử baseline, resume, binary lấy từ đồ thị multiclass |

### 3.4 `explain/` — giải thích GNN (Phase 03)

| File | Vai trò |
|---|---|
| `run_explain.py` | CLI: chọn case đúng/sai, chạy hai phương pháp, xuất `case_*.json`, `summary.csv`, `fidelity_table.csv`, hình |
| `structure.py` | PyG `GNNExplainer` cho cạnh: mask cấu trúc (`edge_mask`) |
| `features.py` | Captum `IntegratedGradients` trên vector 39 đặc trưng của cạnh đích (`x` cố định) |
| `evaluate.py` | Fidelity: necessity, sufficiency, đối chứng random, sparsity |
| `stability.py`, `run_stability.py` | Độ ổn định giải thích: GNNExplainer nhiều seed (Jaccard top-k cạnh, Spearman `edge_mask`) và IG với nhiễu Gaussian (Spearman, Jaccard top-k đặc trưng). Đo độ **bền vững**, không phải độ đúng |
| `cases.py`, `locate.py`, `io_meta.py` | Chọn case từ dự đoán test, tìm flow trong shard, đọc IP:port và đặc trưng gốc từ `raw_test.parquet` |

Giới hạn cần nêu trong báo cáo: IG là *conditional* (đặc trưng đỉnh đóng băng); `edge_mask` khác importance của 39 đặc trưng; classifier nối thẳng `edge_attr` nên mask cấu trúc có thể yếu hơn.

### 3.5 `api/` — thời gian thực (Phase 04)

| File | Vai trò |
|---|---|
| `config.py` | Cấu hình đọc từ biến môi trường `NIDS_*` (bảng ở mục 5) |
| `reader.py` | Đọc `conn.log`: chờ file chưa có, dòng ghi dở, rotation/truncate, replay từ đầu |
| `zeek_convert.py` | Chuyển dòng Zeek sang **39 cột NetFlow v2**. Ưu tiên 20 trường `nf_*` đo thật do `scripts/zeek/netflow_v2_fields.zeek` (Zeek 9.0.2) ghi vào `conn.log`; với log không có `nf_*` thì quay về cách cũ (cột thiếu điền trung bình scaler hoặc 0). Byte tính theo tầng IP |
| `window_buffer.py` | Gom flow thành cửa sổ trượt, hỗ trợ timeout cho cửa sổ chưa đủ |
| `infer.py` | Nạp `best_bundle.pt` + scaler + contract, suy luận một cửa sổ, trả lớp và xác suất theo `benign_class_id` |
| `store.py` | Lưu cảnh báo, khử trùng theo `uid`, giữ snapshot đồ thị (~64 cửa sổ gần nhất) cho XAI |
| `graph_view.py` | Tạo đồ thị con quanh cạnh đích cho dashboard |
| `realtime_server.py` | FastAPI: `/health`, `/api/alerts`, `/api/explain` (POST), `/ws` (WebSocket), `/` (dashboard). Lọc cảnh báo lab |
| `tests/` | Kiểm thử Phase 04 |

### 3.6 `lab/` — kịch bản và đánh giá (Phase 05)

| File | Vai trò |
|---|---|
| `manifest.py` | Hồ sơ một phiên thu: `capture_id`, cửa sổ thời gian theo epoch, topology mặc định |
| `taxonomy.py` | Ánh xạ kịch bản → nhãn CSE-CIC; **không suy lớp từ số cổng** |
| `ground_truth.py` | Gán nhãn đối chứng cho từng dòng `conn.log` từ manifest (không gán Attack cho mọi flow của IP attacker) |
| `evaluate_run.py` | `conn.log` + manifest → dự đoán cửa sổ → so ground truth → metric, độ trễ đến cảnh báo đầu |
| `generate_fixtures.py`, `run_all_fixtures.py` | Sinh và chạy **fixture tổng hợp** B0/S1–S4 để thử protocol. **Không phải tấn công thật** |
| `tests/` | Kiểm thử Phase 05 |

Script chạy trên mạng ảo: `scripts/lab/` (B0, S1 FTP, S2 SSH, S3 UDP flood, S4 HTTP DoS). Xem [scripts/lab/README.md](../scripts/lab/README.md). Đo vận hành: `scripts/soak_benchmark.py` (replay và soak live). Thu thập đặc trưng NetFlow trên Zeek: `scripts/zeek/netflow_v2_fields.zeek`.

---

## 4. Kết quả đã chốt (tập test, seed 42)

Nguồn: [TIEN_DO_DO_AN_20261205.md](../docs/do_an/TIEN_DO_DO_AN_20261205.md). Không train lại trong đợt lab.

| Bài toán | Accuracy | F1-macro | Ghi chú |
|---|---:|---:|---|
| Binary, UNSW-NB15-v2 | 99,41% | 0,9787 | AUC-ROC 0,9988 |
| Binary, CSE-CIC-IDS2018-v2 | 99,50% | 0,9880 | AUC-ROC 0,9895 |
| Multiclass, CSE-CIC-IDS2018-v2 | 99,42% | 0,7443 | 15 lớp, MCC 0,9734 |
| Multiclass, UNSW-NB15-v2 | 97,49% | 0,4688 | thấp hơn RF (val 0,6716); baseline UNSW chỉ có số val |

Ablation (CSE-CIC multiclass test): EdgeOnlyMLP F1 0,6759, E-GraphSAGE 0,7443, RF 0,7555, XGBoost 0,7914 (baseline train 1 triệu flow).

Kết quả **live có nhãn** (`results/graduation/lab/LIVE_SUMMARY.md`, lab 192.168.32.x, một phiên mỗi kịch bản): S1 FTP F1 0,967, S2 SSH recall 100% nhưng precision 29,5%, S4 DoS recall 74%, **S3 UDP flood 0%** (lệch quy mô so với `LOIC-UDP` trong dataset). Soak live 60 phút: 44.107 flow, 0 drop, 0 lỗi, p95 358 ms (`results/graduation/realtime/soak_live_60m.json`).

Số F1 trên tập test và kết quả live là **hai phép đo khác nhau**. Fixture tổng hợp trong `src/lab/generate_fixtures.py` chỉ kiểm tra quy trình, không dùng làm kết quả.

## 5. Biến môi trường dashboard (`NIDS_*`)

| Biến | Mặc định | Ý nghĩa |
|---|---|---|
| `NIDS_CONN_LOG` | `/opt/zeek/logs/current/conn.log` | Đường dẫn log Zeek |
| `NIDS_REPLAY` | `0` | `1` = đọc từ đầu file (replay) |
| `NIDS_DATASET`, `NIDS_TASK`, `NIDS_RUN_NAME` | CSE-CIC, `multiclass`, `graphsage_cb_seed42` | Chọn model |
| `NIDS_PROCESSED`, `NIDS_RUNS` | `data/processed_v2`, `runs` | Nơi có scaler/contract và `best_bundle.pt` |
| `NIDS_WINDOW_SIZE`, `NIDS_WINDOW_OVERLAP` | theo contract (2000), `0.5` | Cửa sổ trượt |
| `NIDS_ALLOW_PARTIAL`, `NIDS_WINDOW_TIMEOUT`, `NIDS_MIN_PARTIAL` | `0`, `30`, `64` | Suy luận cửa sổ chưa đủ flow |
| `NIDS_QUEUE_MAX`, `NIDS_POLL` | `5000`, `0.5` | Hàng đợi và chu kỳ đọc |
| `NIDS_PERSIST` | `results/graduation/realtime` | Nơi lưu cảnh báo |
| `NIDS_MONITOR_IP`, `NIDS_VICTIM_IP`, `NIDS_ATTACKER_IP` | `.200`, `.199`, `.194` (192.168.207.x) | IP lab, dùng để lọc cảnh báo |
| `NIDS_XAI_EPOCHS`, `NIDS_XAI_IG_STEPS` | `20`, `24` | Tham số giải thích theo yêu cầu |
| `NIDS_HOST`, `NIDS_PORT` | `0.0.0.0`, `8000` | Địa chỉ dashboard |

## 6. Kiểm thử

```bash
PYTHONPATH=src python -m pytest src -q -p no:cacheprovider
```

`captum`, `fastapi`, `uvicorn`, `websockets` đều đã có trong `requirements.txt`; test XAI cần môi trường đã chạy `pip install -r requirements.txt`.
