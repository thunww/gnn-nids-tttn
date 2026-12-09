# Danh sách Các Hạng mục Còn Thiếu Cần Xử lý Tiếp (Cập nhật 07/12/2026)

Tài liệu này liệt kê **các phần còn thiếu** ngoài phạm vi đã hoàn thành tại [TIEN_DO_DO_AN_20261207.md](TIEN_DO_DO_AN_20261207.md) để người thực hiện xử lý bổ sung trước khi bảo vệ.  
*(Theo xác nhận phạm vi: **không** cần chạy lại baseline truyền thống RF/XGBoost trên full 13,2M dòng CSE-CIC; giữ kết quả 1M dòng đã có kèm chú thích `subsampled`.)*

---

## 1. Phần Thực nghiệm & Số liệu trên Google Colab / Drive (nếu bổ sung)

### 1.1. Số liệu tập `TEST` cho `NF-UNSW-NB15-v2` (GNN + Baseline) — **ĐÃ HOÀN THÀNH ĐẦY ĐỦ (09/12/2026)**
- **Trạng thái mới nhất:** Đã hoàn tất đủ cả GNN (`runs/nf-unsw-nb15-v2/multiclass/graphsage_cb_seed42/test_metrics.json`) lẫn Baseline RF/XGBoost trên tập `TEST` (`357.542` flows, train full `1.673.192` flows, ghi nhận tại [TIEN_DO_DO_AN_20261206.md](TIEN_DO_DO_AN_20261206.md) mục 13.6).
- **Tổng hợp `TEST` Multiclass UNSW:** `RF F1=0,6822` (`Novel 0,5367`), `XGBoost F1=0,6366` (`Novel 0,5346`), `E-GraphSAGE F1=0,4688` (`Novel 0,3392`, Acc `97,49%`, AUC-ROC `0,9938`).
- **Tổng hợp `TEST` Binary UNSW:** `RF F1=0,9830`, `XGBoost F1=0,9838`, `E-GraphSAGE F1=0,9787`.

### 1.2. Đa seed cho mô hình chính `E-GraphSAGE` (`seed = 43, 44`) — **ĐÃ CHỐT PHƯƠNG ÁN B (`single-run`, 09/12/2026)**
- **Hiện trạng:** Chỉ dùng 1 lần chạy đầy đủ `runs/nf-cse-cic-ids2018-v2/multiclass/graphsage_cb_seed42/` (`22` epoch, `52` train shards).
- **Quyết định chốt:** Áp dụng **Phương án B** (không chạy thêm `seed=43, 44` do chi phí GPU Colab quá lớn); công bố minh bạch trong báo cáo là **single-run (`seed=42`)** do ràng buộc tài nguyên `13,2M flows / 52 shards`, không tự bịa độ lệch chuẩn.

### 1.3. Hai phép đo bổ sung mới chuẩn bị mã (`e297000`, `09/12/2026`) — **ĐÃ HOÀN THÀNH ĐẦY ĐỦ**
- **Độ ổn định giải thích XAI (`src/explain/run_stability.py`):** **ĐÃ CHẠY XONG** trên máy local (`24` cases, `n_seeds=5`, `n_trials=5`), xuất `stability.csv` và `stability_summary.json` (`feat_spearman_abs_attr` mean `0,9687`, `feat_jaccard_topk` mean `0,8841`; `struct_spearman_mask` mean `0,9828`, `struct_jaccard_topk` mean `0,3882`, xem `phase_03.md`).
- **Đo `novel_only` F1 cho `EdgeOnlyMLP` (`notebooks/04_phase03_mlp_novel_stability.ipynb` Phần A):** **ĐÃ CHẠY XONG** trên Colab (do không có sẵn `best.pt` cũ trên Drive nên script train lại với `seed=42`, `best_epoch=4`, `val_f1=0,7218`):
  - `full_test` (train lại): `Accuracy = 0,9935`, `F1-macro = 0,7201`, `Precision-macro = 0,7917`, `Recall-macro = 0,6913`, `MCC = 0,9702` *(lưu ý: khác mức `0,6759` ở `mlp_edge_ablation_seed42_test_metrics.json` trước đó nên giữ `0,6759` ở bảng ablation cũ và ghi chú rõ `novel_only` lấy từ lần train lại này)*.
  - `novel_only` (`1.251.426` flows): **`F1-macro = 0,6124`**, `Accuracy = 0,9901`, `Precision-macro = 0,6408`, `Recall-macro = 0,6348`, `MCC = 0,9017`, `AUC-ROC = 0,9216` — thấp hơn `E-GraphSAGE` (`0,6541`, chênh `+0,0417`).

---

## 2. Vận hành Live Soak Test 60 phút liên tục trên Lab — ✅ ĐÃ HOÀN THÀNH (07/12/2026)

- Đã hoàn tất chạy liên tục **`3.600,01 giây`** (60 phút, từ `17:33` qua mốc log rotation `18:00:00` tới `18:34`), lưu kết quả tại `results/graduation/realtime/soak_live_60m.json`: `44.107` flows, `43` cửa sổ `2000`, `drop_count = 0`, `error_count = 0`, `proc_p50 = 201,59 ms`, `proc_p95 = 358,33 ms`, `capture_loss = 0,0%`. Không cần chạy lại mục này.

---

## 3. Hoàn thiện Báo cáo Tốt nghiệp LaTeX & Slide Bảo vệ (Phase 06)

- **Hiện trạng:** Các chương kết quả/đánh giá trong `Nhom_A05/chapters/` chưa được điền đầy đủ số liệu mới nhất của ngày 07/12/2026; chưa dựng slide bảo vệ cuối kỳ.
- **Cần làm:**
  1. Đưa các bảng số liệu đã chốt trong `TIEN_DO_DO_AN_20261207.md` vào `Nhom_A05/`:
     - Bảng đối chuẩn Offline (`RF`, `XGBoost (1M subsampled)`, `EdgeOnlyMLP`, `E-GraphSAGE`) + bảng Ablation đồ thị (`EdgeOnlyMLP` và `Graph-Context Ablation` trên `test_shard_0..3`).
     - Kết quả XAI (24 case IG + GNNExplainer từ `phase_03.md`).
     - Kiến trúc đồng bộ 39 đặc trưng Zeek 9.0.2 (`netflow_v2_fields.zeek` + `zeek_convert.py`) & bảng A/B trước–sau nâng cấp Zeek.
     - Kết quả thực nghiệm live 5 kịch bản (B0, S1–S4 có nền xen kẽ) + ma trận nhầm lẫn + phân tích định lượng nguyên nhân S3 (`LOIC-UDP` domain shift & ngữ cảnh nút `HOIC`).
     - Số liệu vận hành (`soak_replay_nfv2.json` + `soak_live_60m.json` — đã hoàn thành ở Mục 2).
  2. Hoàn thiện sơ đồ kiến trúc tổng thể, kiểm tra trích dẫn `Nhom_A05/refs.bib`, biên dịch PDF sạch không lỗi LaTeX.
  3. Chuẩn bị slide bảo vệ (12–15 phút) và diễn tập kịch bản demo theo [HUONG_DAN_DEMO_HOI_DONG.md](HUONG_DAN_DEMO_HOI_DONG.md) (lưu ý dùng IP mới `192.168.32.134 / .130 / .135` và có sẵn Plan B replay từ `data/lab/*_live_nfv2_01/conn.log`).

---

## 4. Đồng bộ & Dọn sạch Git trước khi Nộp/Backup

- **Trạng thái đã xong (08/12/2026):** Đã cập nhật IP lab mới (`192.168.32.134 / .130 / .135`), khuyến nghị kịch bản demo `B0 + S1 + S2 + S4` và mô tả nâng cấp Zeek 9.0.2 trong [HUONG_DAN_DEMO_HOI_DONG.md](HUONG_DAN_DEMO_HOI_DONG.md).
- **Còn lại:** Sau khi gộp xong nhánh `main` (với `soak_live_60m.json` từ Monitor), kiểm tra `git status` trên nhánh `main` phía Windows để kéo bản mới nhất trước khi biên dịch/nộp báo cáo.
