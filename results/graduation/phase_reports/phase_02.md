# Báo cáo Phase 02 — Huấn luyện Binary / Multiclass & Ablation

Ngày cập nhật: **08/12/2026**.  
Trạng thái: **HOÀN THÀNH 100% TRÊN CẢ 2 DATASET (`NF-UNSW-NB15-v2` VÀ `NF-CSE-CIC-IDS2018-v2`) TRÊN GPU COLAB.**  
Đã có đầy đủ checkpoint `best_bundle.pt`, ma trận nhầm lẫn, số liệu tập `TEST` cho GNN & Baseline, và thực nghiệm Ablation chứng minh đóng góp của cấu trúc đồ thị.

---

## 1. Công việc kỹ thuật đã triển khai

| Nội dung | Chi tiết kỹ thuật & File |
|---|---|
| Trình huấn luyện E-GraphSAGE v2 | Hỗ trợ `binary` và `multiclass`, nạp shard `.pt` từ Phase 01 (`src/models/train_gnn_v2.py`) |
| Xử lý mất cân bằng lớp | Hàm mất mát **Class-Balanced Loss (CB Loss)** với $\beta = 0,999$, tính trọng số dựa trên số flow train duy nhất |
| Tối ưu hóa & Lập lịch LR | Adam (`lr=0.001`, `weight_decay=5e-4`), `ReduceLROnPlateau` (`factor=0.5`, `patience=8`), `patience=15` |
| Đánh giá theo Flow duy nhất | Khử lặp qua cửa sổ trượt chồng lấp 50% bằng trung bình xác suất trên mỗi `flow_id` |
| Baseline học máy truyền thống | `src/models/train_baseline_v2.py` tối ưu đọc theo batch PyArrow (`RandomForest`, `XGBoost`) |
| Ablation đóng góp đồ thị | `EdgeOnlyMLP` (`src/models/ablate_mlp_v2.py`) và Graph-Context Ablation (`full_graph` vs `zero_node_features` / `shuffled_topology` / `no_message_passing`) |
| Kiểm thử đơn vị | Đạt unit tests trong `src/models/tests/test_train_gnn_v2.py` và `src/models/tests/test_baseline_v2.py` |

---

## 2. Kết quả Thực nghiệm chính thức trên tập TEST — `NF-CSE-CIC-IDS2018-v2`

*(Tập Test: `2.829.973` flows duy nhất; `HIDDEN_DIM=128`, `seed=42`; ghi chú: RF & XGBoost huấn luyện trên mẫu ngẫu nhiên `1.000.000 / 13.225.205` flows train để đảm bảo RAM, còn `EdgeOnlyMLP` & `E-GraphSAGE` học trên 100% `13.225.205` flows).*

### A. Bài toán Nhị phân (Binary: Benign vs Attack)
| Mô hình | Quy mô train | Accuracy | Precision-macro | Recall-macro | F1-macro | MCC | AUC-ROC | F1 trên flow mới |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| **Random Forest** | 1.000.000 | 99,37% | 98,82% | 98,16% | 0,9849 | 0,9698 | 0,9847 | 0,9356 |
| **XGBoost** | 1.000.000 | **99,57%** | **99,74%** | **98,24%** | **0,9897** | **0,9796** | **0,9920** | **0,9545** |
| **E-GraphSAGE** | **13.225.000** | **99,50%** | **99,69%** | 97,95% | **0,9880** | **0,9763** | 0,9895 | 0,9539 |

### B. Bài toán Đa lớp (Multiclass: 15 lớp) & Ablation Đồ thị
| Mô hình | Quy mô train | Accuracy | Precision-macro | Recall-macro | F1-macro | MCC | AUC-ROC | F1 trên flow mới |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| **Random Forest** | 1.000.000 | 98,93% | 76,08% | **77,29%** | 0,7555 | 0,9514 | 0,8947 | **0,8263** |
| **XGBoost** | 1.000.000 | **99,56%** | **89,92%** | 76,79% | **0,7914** | **0,9799** | **0,9847** | 0,7698 |
| **EdgeOnlyMLP** *(ablation không đồ thị)* | 13.225.205 | 99,34% | 79,18% | 64,73% | 0,6759 | 0,9699 | 0,9700 | 0,6124* |
| **E-GraphSAGE** *(mô hình triển khai)* | **13.225.000** | **99,42%** | **89,32%** | **71,71%** | **0,7443** | **0,9734** | **0,9790** | 0,6541 |

* **Đóng góp của đồ thị (`E-GraphSAGE` vs `EdgeOnlyMLP`):** F1-macro tăng **`+0,0684`** (`0,6759 → 0,7443`), Precision-macro tăng **`+10,14%`** (`79,18% → 89,32%`), đặc biệt lớp `DDOS attack-LOIC-UDP` tăng từ `0,1939` lên `1,0000`.
* **`*` Ghi chú `EdgeOnlyMLP` `novel_only` (`09/12/2026`, Phần A `04_phase03_mlp_novel_stability.ipynb`):** Do Drive chưa lưu checkpoint `best.pt` cũ nên Colab train lại với `seed=42` (`best_epoch=4`, `val_f1=0,7218`), thu được `full_test F1-macro = 0,7201` (`Accuracy = 99,35%`, `Precision = 79,17%`, `Recall = 69,13%`, `MCC = 0,9702`) và **`novel_only` (`1.251.426` flows) `F1-macro = 0,6124`** (`Accuracy = 99,01%`, `Precision = 64,08%`, `Recall = 63,48%`, `MCC = 0,9017`, `AUC-ROC = 0,9216`). Dù so với run gốc (`0,6759`) hay run lại (`0,7201`), `E-GraphSAGE` vẫn vượt cả trên `full_test` (`0,7443`) lẫn `novel_only` (`0,6541` vs `0,6124`, **`+0,0417`**). Nhóm thống nhất chốt công bố mô hình chính ở chế độ **single-run (`seed=42`)** theo ràng buộc tài nguyên `13,2M flows / 52 shards`.
* **Graph-Context Ablation trên `test_shard_0000..0003.pt`** (`results/graduation/ablations/graph_context_ablation_shards0_3.json`):
  * `full_graph`: F1-macro **`0,7445`** (Acc `99,42%`)
  * `zero_node_features`: F1-macro **`0,7216`** (Acc `99,37%`)
  * `shuffled_topology`: F1-macro **`0,0620`** (Acc `63,41%`)
  * `no_message_passing`: F1-macro **`0,1552`** (Acc `33,79%`)

---

## 3. Kết quả Thực nghiệm trên tập TEST — `NF-UNSW-NB15-v2` (Bộ phụ)

*(Train đầy đủ `1.673.192` flows; Test: `357.542` flows cho Baseline, `357.500` flows cho GNN; `HIDDEN_DIM=32`, `seed=42`; kết quả Baseline Test chạy ngày `09/12/2026` tại `TIEN_DO_DO_AN_20261206.md` mục 13.6)*

| Mô hình | Bài toán | Accuracy | Precision-macro | Recall-macro | F1-macro | MCC | AUC-ROC | F1 trên flow mới |
|---|---|---:|---:|---:|---:|---:|---:|---:|
| **Random Forest** | Binary (0 / 1) | 99,54% | **98,35%** | 98,26% | 0,9830 | 0,9661 | 0,9991 | 0,9306 |
| **XGBoost** | Binary (0 / 1) | **99,56%** | 98,10% | 98,66% | **0,9838** | **0,9675** | **0,9997** | **0,9407** |
| **E-GraphSAGE** | Binary (0 / 1) | 99,41% | 96,59% | **99,23%** | 0,9787 | 0,9579 | 0,9988 | 0,9386 |
| **Random Forest** | Multiclass (10 lớp) | **98,19%** | 69,25% | **73,59%** | **0,6822** | **0,8701** | 0,9835 | **0,5367** |
| **XGBoost** | Multiclass (10 lớp) | 98,10% | **71,52%** | 61,18% | 0,6366 | 0,8634 | 0,9878 | 0,5346 |
| **E-GraphSAGE** | Multiclass (10 lớp) | 97,49% | 50,20% | 49,50% | 0,4688 | 0,8252 | **0,9938** | 0,3392 |

*Ghi chú nhận xét tổng hợp trên cả 2 bộ dữ liệu:*
* Ở bài toán **Binary**, E-GraphSAGE đạt `0,9880` (CSE-CIC) và `0,9787` (UNSW), xấp xỉ hai mô hình baseline.
* Ở bài toán **Multiclass**, ngữ cảnh đồ thị giúp E-GraphSAGE vượt hẳn `EdgeOnlyMLP` (`+0,0684` F1-macro trên CSE-CIC), nhưng vẫn **thấp hơn RF và XGBoost** ở cả CSE-CIC lẫn UNSW (đặc biệt trên tập `novel_only` và các lớp hiếm/trùng payload như `DoS`, `Shellcode`, `SQL Injection`).
* *(Số liệu trên tập `VAL` UNSW Multiclass để tham khảo lịch sử chọn mô hình: RF `0,6716`, XGBoost `0,6082` (Acc `98,04%`), E-GraphSAGE `0,4529`).*

---

## 4. Nghiệm thu
* [x] Hoàn thành huấn luyện Binary và Multiclass cho E-GraphSAGE trên cả `NF-UNSW-NB15-v2` và `NF-CSE-CIC-IDS2018-v2`.
* [x] Đã chốt model triển khai chính (`runs/nf-cse-cic-ids2018-v2/multiclass/graphsage_cb_seed42/best_bundle.pt`).
* [x] Đã có `test_metrics.json` cho UNSW Multiclass và CSE-CIC Binary/Multiclass trên máy local.
* [x] Đã có đầy đủ bảng đối chuẩn `RandomForest` / `XGBoost` và hai thực nghiệm Ablation đồ thị (`EdgeOnlyMLP` + `Graph-Context`).
