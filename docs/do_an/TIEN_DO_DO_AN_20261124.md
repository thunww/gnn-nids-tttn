# Báo cáo Cập nhật Tiến độ Đồ án GNN-NIDS (Ngày 24/11/2026)

Bản mới hơn, tính đến lab và dashboard ngày 05/12/2026: [TIEN_DO_DO_AN_20261205.md](TIEN_DO_DO_AN_20261205.md).



**Đề tài:** Xây dựng hệ thống phát hiện xâm nhập mạng dựa trên mạng nơ-ron đồ thị (E-GraphSAGE)  
**Nhóm sinh viên:** D22CQAT01-N — Trần Gia Thân (N22DCAT050), Trần Xuân Đông (N22DCAT018)  
**Trạng thái tổng thể:** **Đã hoàn thành 100% Phase 00, Phase 01 và Phase 02 trên CẢ 2 BỘ DỮ LIỆU: NF-UNSW-NB15-v2 VÀ NF-CSE-CIC-IDS2018-v2.**

---

## 1. Tổng kết Trạng thái Các Phase (Đã cập nhật đến 24/11/2026)

| Phase | Tên giai đoạn | Trạng thái | Bằng chứng & Artifact cốt lõi |
|:---:|---|:---:|---|
| **P00** | Khảo sát nền & Chốt phạm vi | ✅ **Hoàn thành** | Đã chốt kiến trúc E-GraphSAGE, schema 45 cột, kiểm chứng smoke local |
| **P01** | Dữ liệu, Nhãn & Đồ thị dùng chung | ✅ **Hoàn thành (2/2 Dataset)** | Đã ETL & Dựng đồ thị shard `.pt` cho cả **UNSW-NB15-v2** (2.39M dòng) và **CSE-CIC-IDS2018-v2** (18.89M dòng, 0 flow overlap) |
| **P02** | Huấn luyện Binary & Multiclass | ✅ **Hoàn thành (2/2 Dataset)** | Đã train E-GraphSAGE Binary & Multiclass trên GPU T4, kiểm thử độc lập trên tập TEST cho cả 2 bộ dữ liệu |
| **P03** | Giải thích quyết định GNN (XAI) | ✅ **Hoàn thành (04/12/2026)** | GNNExplainer + IG conditional; 24 case CSE-CIC multiclass; xem `results/graduation/phase_reports/phase_03.md` |
| **P04** | Pipeline Real-time & Dashboard | ✅ **Hoàn thành (04/12/2026)** | Multiclass bundle + queue/timeout/dedup/graph/XAI; xem `results/graduation/phase_reports/phase_04.md` |
| **P05** | 4 Kịch bản kiểm thử (Lab ảo hóa) | 🟡 **Protocol+fixture xong; live lab còn lại** | Harness `src/lab/` + scripts; xem `results/graduation/phase_reports/phase_05.md` |
| **P06** | Đánh giá & Báo cáo tốt nghiệp | ⬜ Chưa bắt đầu | Tổng hợp số liệu đối chuẩn, viết báo cáo PDF hoàn chỉnh và làm slide bảo vệ |

---

## 2. Bảng So Sánh Số Liệu Thực Nghiệm Cuối Cùng Giữa 2 Bộ Dữ Liệu (TEST SET)

Sau khi bổ sung bộ dữ liệu lớn **NF-CSE-CIC-IDS2018-v2**, chất lượng nhận diện của mô hình đã có bước nhảy vọt toàn diện, đặc biệt ở bài toán đa lớp (**F1-macro tăng từ 45.3% lên 74.4%**):

| Bài toán | Chỉ số đánh giá | NF-UNSW-NB15-v2 (Bộ cũ) | NF-CSE-CIC-IDS2018-v2 (Bộ mới vừa train) | Đánh giá cải thiện |
|:---:|:---|:---:|:---:|:---|
| **BINARY**<br>*(Benign vs Attack)* | **Accuracy**<br>**Precision-macro**<br>**Recall-macro**<br>**F1-macro**<br>**AUC-ROC** | 99.41%<br>96.59%<br>99.23%<br>**0.9787**<br>0.9988 | **99.50%**<br>**99.69%**<br>97.95%<br>**0.9880**<br>**0.9895** | Giữ vững hiệu năng xuất sắc (~99%). Báo động giả (False Positive) $\approx 0$. |
| **MULTICLASS**<br>*(10 - 15 Lớp)* | **Accuracy**<br>**Precision-macro**<br>**Recall-macro**<br>**F1-macro**<br>**MCC** | 97.47%<br>—<br>—<br>**0.4529** *(Val)*<br>— | **99.42%** *(Test)*<br>**89.32%** *(Test)*<br>**71.71%** *(Test)*<br>**0.7443** *(Test)*<br>**0.9734** *(Test)* | 🔥 **F1-Macro tăng vọt gần 30%!**<br>9/14 lớp tấn công đạt độ chính xác tuyệt đối **100%**. |

### 🎯 Điểm sáng nổi bật trên Ma trận nhầm lẫn của CSE-CIC-IDS2018-v2:
* **Benign:** Nhận diện đúng **100%** (1.00).
* **Các đòn tấn công quy mô lớn (DDoS HOIC, DDoS LOIC UDP/HTTP, DoS Hulk, DoS SlowHTTPTest, Botnet):** Nhận diện đúng **100%** (1.00).
* **Hai đòn tấn công trọng điểm của phòng Lab (Phase 05):**
  * **FTP-BruteForce:** Nhận diện đúng **100%** (1.00).
  * **SSH-Bruteforce:** Nhận diện đúng **100%** (1.00).
  $\rightarrow$ Khẳng định mô hình sẵn sàng vượt qua các bài kiểm thử thực tế ở Phase 05.

---

## 3. Bản Đồ Lưu Trữ Artifact Đã Hoàn Thành Trên Google Drive

Toàn bộ dữ liệu sạch, đồ thị shard và checkpoint đã được đóng gói an toàn tại `MyDrive/GNN-NIDS_TTTN/`:

```text
MyDrive/GNN-NIDS_TTTN/
├── data/
│   ├── raw/
│   │   ├── nf-unsw-nb15-v2/NF-UNSW-NB15-v2.csv
│   │   └── nf-cse-cic-ids2018-v2/NF-CSE-CIC-IDS2018-v2.csv
│   └── processed_v2/
│       ├── nf-unsw-nb15-v2/
│       │   ├── flows.parquet, contract.json, audit_etl.json
│       │   └── graphs/multiclass/ (39 file shard .pt)
│       └── nf-cse-cic-ids2018-v2/
│           ├── flows.parquet, raw_test.parquet, contract.json
│           ├── scaler.joblib, upper_bound.joblib, audit_etl.json
│           ├── class_support_multiclass.csv, class_support_binary.csv
│           └── graphs/multiclass/ (Hơn 50 file shard .pt chuẩn 256 graphs)
└── runs/
    ├── nf-unsw-nb15-v2/
    │   ├── binary/graphsage_cb_seed42/ (best.pt, test_metrics.json)
    │   └── multiclass/graphsage_cb_seed42/ (best.pt, history.csv)
    └── nf-cse-cic-ids2018-v2/
        ├── binary/graphsage_cb_seed42/
        │   ├── best.pt, last.pt, history.csv, val_confusion_normalized.csv
        │   └── test_metrics.json (Acc: 99.50%, F1: 0.9880)
        └── multiclass/graphsage_cb_seed42/
            ├── best.pt, last.pt, history.csv, val_confusion_normalized.csv
            └── test_metrics.json (Acc: 99.42%, F1: 0.7443)
```

---

## 4. Kế Hoạch Hành Động Tiếp Theo: Phase 03 & Phase 04

### 🎯 Ưu tiên 1: Triển khai Phase 03 — Giải thích mô hình GNN (XAI) [Tuần này]
Mục tiêu: Xóa bỏ định kiến "hộp đen" của AI. Khi mô hình cảnh báo một luồng mạng là `SSH-Bruteforce` hoặc `DDoS`, hệ thống phải chỉ ra được:
1. **Giải thích mức đặc trưng (Feature Attribution):** Sử dụng **Integrated Gradients (IG)** để tìm ra top 5 đặc trưng NetFlow nào (ví dụ: `L4_DST_PORT = 22`, `OUT_PKTS`, `FLOW_DURATION_MILLISECONDS`) đóng góp nhiều nhất vào quyết định cảnh báo.
2. **Giải thích mức đồ thị (Graph Subgraph Explanation):** Sử dụng **GNNExplainer** để trích xuất đồ thị con liên quan (nút IP kẻ tấn công, nút máy chủ nạn nhân và các cạnh lân cận tạo nên hình thái tấn công).
3. **Đánh giá định lượng tính trung thực (Fidelity & Sparsity):**
   * $Fidelity^+$ (Khi che các đặc trưng quan trọng đi, độ tin cậy phải sụt giảm mạnh).
   * $Sparsity$ (Lời giải thích phải cô đọng, chỉ giữ lại < 20% đặc trưng nổi bật nhất để chuyên viên an ninh dễ quan sát).

### 🎯 Ưu tiên 2: Chuẩn bị Phase 04 — Nâng cấp Dashboard Real-Time
1. Viết API backend (`src/api/infer.py`) nạp model bundle `best.pt` của CSE-CIC-IDS2018-v2.
2. Tích hợp bộ tiền xử lý `scaler.joblib` để chuẩn hóa các luồng mạng trực tiếp thu thập từ Zeek IDS theo đúng phân phối lúc train.
3. Hiển thị đồ thị mạng động và bảng cảnh báo chi tiết loại tấn công kèm điểm giải thích XAI trên giao diện Web.

## Ghi chú hiệu chỉnh ngày 06/12/2026

Nội dung bên trên giữ nguyên để lưu lịch sử. Hai chỗ cần đọc kèm hiệu chỉnh:
- "F1-macro tăng từ 45,3% lên 74,4%" so sánh hai bộ có số lớp khác nhau (10 so với 15) và hai tập khác nhau (val so với test). Không phải cải thiện của cùng một bài toán. Số test UNSW multiclass là F1 0,4688 (không phải 0,4529 val).
- "Khẳng định mô hình sẵn sàng vượt qua các bài kiểm thử thực tế ở Phase 05": quan sát lab ngày 05/12 cho thấy nhầm lớp khi lẫn traffic nền (xem [bản 05/12](TIEN_DO_DO_AN_20261205.md) mục 4). Tỷ lệ đúng 100% ở trên là trên ma trận nhầm lẫn tập test, không phải kết quả live.

Số liệu đã được đối chiếu với artifact trên Drive và bổ sung so sánh baseline: [TIEN_DO_DO_AN_20261206.md](TIEN_DO_DO_AN_20261206.md).
