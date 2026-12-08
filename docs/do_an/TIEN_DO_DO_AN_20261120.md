# Báo cáo Cập nhật Tiến độ Đồ án GNN-NIDS (Ngày 20/11/2026)

**Đề tài:** Xây dựng hệ thống phát hiện xâm nhập mạng dựa trên mạng nơ-ron đồ thị (E-GraphSAGE)  
**Nhóm sinh viên:** D22CQAT01-N — Trần Gia Thân (N22DCAT050), Trần Xuân Đông (N22DCAT018)  
**Trạng thái tổng thể:** **Đã hoàn thành 100% Phase 00, Phase 01 và Phase 02 trên dataset NF-UNSW-NB15-v2.**

---

## 1. Tổng kết Trạng thái Các Phase

| Phase | Tên giai đoạn | Trạng thái | Bằng chứng & Artifact |
|:---:|---|:---:|---|
| **P00** | Khảo sát nền & Chốt phạm vi | ✅ **Hoàn thành** | Đã chốt kiến trúc E-GraphSAGE, schema 45 cột, kiểm chứng smoke local |
| **P01** | Dữ liệu, Nhãn & Đồ thị dùng chung | ✅ **Hoàn thành** | Đã chạy ETL 2.39M dòng, 9.553 đồ thị con (39 shards), baseline RF/XGBoost full không cắt giảm |
| **P02** | Huấn luyện Binary & Multiclass | ✅ **Hoàn thành** | E-GraphSAGE GPU T4: Binary $F_1 = 0.9787$, Multiclass $F_1 = 0.4529$, checkpoint đã lưu Drive |
| **P03** | Giải thích quyết định GNN (XAI) | 🚀 **Bước tiếp theo** | Thiết kế GNNExplainer (cấu trúc) + Integrated Gradients (đặc trưng) |
| **P04** | Pipeline Real-time & Dashboard | ⬜ Chưa bắt đầu | Cập nhật API đọc Model Bundle, tích hợp Zeek streaming |
| **P05** | 4 Kịch bản kiểm thử (Lab ảo hóa) | ⬜ Chưa bắt đầu | Thực nghiệm tấn công có nhãn đối chứng ground-truth |
| **P06** | Đánh giá & Báo cáo tốt nghiệp | ⬜ Chưa bắt đầu | Đóng băng số liệu, viết báo cáo PDF và slide bảo vệ |

---

## 2. Số liệu Thực nghiệm Đã Đạt Được (Bộ NF-UNSW-NB15-v2)

### A. Dữ liệu và Đồ thị (Phase 01)
* **Tổng số dòng đọc vào:** 2.390.275 luồng mạng (NetFlow-v2).
* **Purge Gap:** 1.000 dòng ở ranh giới Train–Val và Val–Test (ngăn chặn tuyệt đối Data Leakage).
* **Quy mô tập chia (Block Split):**
  * Train: 1.673.192 dòng (~70%)
  * Val: 358.541 dòng (~15%)
  * Test: 357.542 dòng (~15%)
* **Đồ thị con sinh ra (Cửa sổ trượt 500 dòng, chồng lấp 50%):**
  * Train: 6.691 đồ thị con (27 shards `.pt`)
  * Val: 1.433 đồ thị con (6 shards `.pt`)
  * Test: 1.429 đồ thị con (6 shards `.pt`)
  * **Kiểm định:** 100% nhãn khớp bảng gốc, 0 flow_id giao nhau giữa các split.

---

### B. Kết quả Huấn luyện (Phase 02)

#### 1. Mô hình đối chuẩn (Baselines dạng bảng — Train full 1.67M dòng):
* **Random Forest (Multiclass 10 lớp):**
  * Accuracy: `98.13%`
  * Precision-macro: `69.18%`
  * Recall-macro: `71.97%`
  * **F1-macro:** **`0.6716`**
* **XGBoost (Multiclass 10 lớp):**
  * F1-macro: **`0.6078`**

#### 2. Mô hình Mạng nơ-ron đồ thị (E-GraphSAGE — Huấn luyện trên GPU T4):
* **Bài toán Nhị phân (Binary: Benign vs Attack) — Đánh giá trên tập TEST:**
  * **Accuracy:** **`99.41%`**
  * **Recall-macro:** **`99.23%`** *(Phát hiện và bắt được hơn 99.2% tất cả các đòn tấn công)*
  * **Precision-macro:** **`96.59%`**
  * **F1-macro:** **`0.9787` (~97.9%)**
  * **MCC:** **`0.9579`**
  * **AUC-ROC:** **`0.9988`** *(Tiệm cận mức 1.0 hoàn hảo)*
  * **Ma trận nhầm lẫn Test:** Benign đúng **99%**, Attack đúng **99%**.

* **Bài toán Đa lớp (Multiclass: 10 lớp) — Đánh giá trên tập VAL:**
  * **Accuracy:** **`97.47%`**
  * **F1-macro:** **`0.4529`** (Early stopping tại epoch 59, checkpoint tốt nhất ở epoch 44).
  * **Đặc tính an ninh mạng từ Ma trận nhầm lẫn:**
    * Phát hiện Benign: **100%** (không có báo động giả).
    * Fuzzers: **88%**, Exploits: **86%**, Reconnaissance: **65%**, Generic: **53%**, Analysis: **41%**.
    * Tấn công bị bỏ lọt sang Benign: **dưới 2%**.
    * F1-macro ở mức 0.45 là do sự tương đồng bản chất payload giữa các đòn tấn công họ hàng (Worms 67% bị nhầm sang Exploits do cùng hành vi khai thác lỗ hổng; DoS 49% bị nhầm sang Exploits; Shellcode 69% bị nhầm sang Reconnaissance).

---

## 3. Vị trí Lưu trữ Artifact trên Google Drive

Toàn bộ dữ liệu sạch và mô hình đã được đồng bộ an toàn tại `MyDrive/GNN-NIDS_TTTN/`:
```text
MyDrive/GNN-NIDS_TTTN/
├── data/
│   └── processed_v2/
│       └── nf-unsw-nb15-v2/
│           ├── flows.parquet              (Bảng 2.39M dòng đã chuẩn hóa)
│           ├── raw_test.parquet           (Tập test nguyên bản)
│           ├── contract.json              (Metadata feature & mapping nhãn)
│           ├── scaler.joblib              (Tham số StandardScaler)
│           ├── upper_bound.joblib         (Ngưỡng clip 99%)
│           ├── audit_etl.json             (Báo cáo kiểm định dữ liệu)
│           └── graphs/multiclass/         (39 file shard .pt)
├── models/
│   └── nf-unsw-nb15-v2/
│       └── multiclass/
│           ├── random_forest.joblib
│           ├── xgboost.joblib
│           └── baseline_metrics_val.json  (Bảng điểm baseline đầy đủ)
└── runs/
    └── nf-unsw-nb15-v2/
        ├── binary/graphsage_cb_seed42/
        │   ├── best_bundle.pt             (Trọng số model Binary tốt nhất)
        │   ├── history.csv
        │   ├── val_confusion_normalized.csv
        │   └── test_metrics.json          (F1 = 0.9787, Acc = 99.41%)
        └── multiclass/graphsage_cb_seed42/
            ├── best_bundle.pt             (Trọng số model Multiclass tốt nhất)
            ├── history.csv
            └── val_confusion_normalized.csv (Ma trận nhầm lẫn 10 lớp)
```

---

## 4. Kế hoạch Cho Buổi Tiếp Theo (Phase 03 — Giải thích mô hình GNN)
1. Triển khai module `src/explain/` sử dụng **GNNExplainer** của PyTorch Geometric (PyG).
2. Xây dựng adapter giải thích trên cạnh (Edge-level attribution) cho mô hình E-GraphSAGE.
3. Sử dụng **Integrated Gradients (Captum)** để tính độ quan trọng của 39 đặc trưng mạng.
4. Trích xuất đồ thị con (Subgraph) minh họa cho 1 ca tấn công điển hình (ví dụ: một luồng Exploits hoặc Reconnaissance được phát hiện) để đưa vào báo cáo và slide bảo vệ đồ án.

## Ghi chú hiệu chỉnh ngày 06/12/2026

Nội dung bên trên giữ nguyên để lưu lịch sử. Với UNSW multiclass, F1 0,4529 và Accuracy 97,47% là số **val**; số **test** là F1 0,4688 và Accuracy 97,49%. XGBoost UNSW multiclass F1 val là 0,6082 (không phải 0,6078). Đối chiếu đầy đủ với artifact trên Drive: [TIEN_DO_DO_AN_20261206.md](TIEN_DO_DO_AN_20261206.md).
