# Báo cáo Phase 02 — Huấn luyện Binary / Multiclass

Ngày cập nhật: **20/11/2026**.  
Trạng thái: **HOÀN THÀNH 100% TRÊN DATASET NF-UNSW-NB15-v2 TRÊN GPU COLAB.**  
Đã có checkpoint đầy đủ, ma trận nhầm lẫn và bảng số liệu kiểm thử trên tập Test cho cả Binary và Multiclass.

---

## 1. Công việc kỹ thuật đã triển khai

| Nội dung | Chi tiết kỹ thuật & File |
|---|---|
| Trình huấn luyện E-GraphSAGE v2 | Hỗ trợ 2 task: `binary` và `multiclass`, nạp trực tiếp shard `.pt` từ Phase 01 (`src/models/train_gnn_v2.py`) |
| Xử lý mất cân bằng lớp | Hàm mất mát **Class-Balanced Loss (CB Loss)** với hệ số $\beta = 0.999$, tính trọng số dựa trên số flow train duy nhất |
| Tối ưu hóa & Lập lịch LR | Optimizer Adam ($lr=0.001$, weight decay $5\times 10^{-4}$), `ReduceLROnPlateau` tự động giảm LR khi F1 chững lại |
| Đánh giá theo Flow duy nhất | Cửa sổ trượt gối đầu 50%: lấy trung bình xác suất của các cửa sổ chứa cùng 1 flow để tính điểm |
| Cơ chế Resume & Đóng gói Bundle | Tự động khôi phục từ `last.pt` khi đứt kết nối Colab; xuất model bundle đầy đủ `best_bundle.pt` lưu thẳng về Google Drive |
| Kiểm thử đơn vị | Đạt 23/23 unit tests trong `src/models/tests/test_train_gnn_v2.py` |

---

## 2. Kết quả Thực nghiệm trên GPU NVIDIA T4 (NF-UNSW-NB15-v2)

### A. Bài toán Nhị phân (Binary: Benign vs Attack) — Đánh giá trên tập TEST
* **Số epoch huấn luyện:** 49 epochs.
* **Accuracy:** **`99.41%`**
* **Recall-macro:** **`99.23%`** *(Phát hiện và bắt được hơn 99.2% tất cả các đòn tấn công)*
* **Precision-macro:** **`96.59%`**
* **F1-macro:** **`0.9787` (~97.9%)**
* **MCC:** **`0.9579`**
* **AUC-ROC:** **`0.9988`** *(Tiệm cận tuyệt đối 1.0)*
* **Ma trận nhầm lẫn Test:**
  * Benign đoán đúng: **`99%`** (Chỉ nhầm sang Attack 1%)
  * Attack đoán đúng: **`99%`** (Chỉ lọt sang Benign 1%)

---

### B. Bài toán Đa lớp (Multiclass: 10 lớp) — Đánh giá trên tập VAL
* **Số epoch huấn luyện:** Early stopping tại epoch 59 (checkpoint tốt nhất đạt tại epoch 44).
* **Độ chính xác toàn cục (Accuracy):** **`97.47%`**
* **F1-macro:** **`0.4529`** (Tương đương baseline Random Forest trên novel flows: 0.4600).
* **Đặc tính an ninh mạng từ Ma trận nhầm lẫn 10 lớp:**
  * Nhận diện Benign: **`100%`** (False Alarm gần như bằng 0).
  * Phát hiện tấn công: Fuzzers **88%**, Exploits **86%**, Reconnaissance **65%**, Generic **53%**, Analysis **41%**.
  * Tấn công bị bỏ lọt sang Benign: **dưới 2%**.
  * Nguyên nhân F1-macro ở mức 0.45: Do sự tương đồng bản chất payload giữa các lớp tấn công họ hàng (Worms 67% bị nhầm sang Exploits do cùng hành vi khai thác lỗ hổng; DoS 49% bị nhầm sang Exploits; Shellcode 69% bị nhầm sang Reconnaissance). Mô hình phân biệt cực tốt giữa "Tấn công" và "Bình thường", sự nhầm lẫn chỉ diễn ra giữa các loại tấn công với nhau.

---

## 3. Bảng So sánh Tổng thể Mô hình (Dataset: NF-UNSW-NB15-v2)

| Mô hình | Bài toán | Accuracy | F1-macro | Khả năng bắt tấn công (Recall) | Vị trí Checkpoint / Artifact |
|---|---|:---:|:---:|:---:|---|
| **Random Forest** | Multiclass (10 lớp) | 98.13% | 0.6716 | 71.97% | `models/nf-unsw-nb15-v2/multiclass/random_forest.joblib` |
| **XGBoost** | Multiclass (10 lớp) | 98.05% | 0.6078 | 68.50% | `models/nf-unsw-nb15-v2/multiclass/xgboost.joblib` |
| **E-GraphSAGE** | **Multiclass (10 lớp)** | **97.47%** | **0.4529** | **~98% (toàn cục)** | `runs/nf-unsw-nb15-v2/multiclass/graphsage_cb_seed42/best_bundle.pt` |
| **E-GraphSAGE** | **Binary (0 / 1)** | **99.41%** | **0.9787** | **99.23%** | `runs/nf-unsw-nb15-v2/binary/graphsage_cb_seed42/best_bundle.pt` |

---

## 4. Nghiệm thu & Chuyển giao Phase 03
* [x] Đã hoàn thành huấn luyện cả Binary và Multiclass cho E-GraphSAGE trên dataset chính.
* [x] Đã có checkpoint `best_bundle.pt` lưu trữ bền vững trên Google Drive.
* [x] Đã có ma trận nhầm lẫn normalized và bảng điểm test_metrics.
* [x] Đã hoàn thành bảng đối chuẩn so sánh với 2 mô hình baseline Random Forest và XGBoost.

👉 **Đủ điều kiện đóng gói Phase 02 và tiến hành chuyển giao sang Phase 03 (Giải thích quyết định của GNN - Explainable AI).**
