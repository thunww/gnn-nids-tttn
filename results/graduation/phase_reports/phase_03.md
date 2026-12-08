# Báo cáo Phase 03 — Giải thích quyết định GNN (XAI)

Ngày cập nhật: **04/12/2026**.  
Trạng thái: **HOÀN THÀNH** trên `nf-cse-cic-ids2018-v2` / multiclass / `graphsage_cb_seed42` (artifact local).

## 1. Phạm vi đã triển khai

| Hạng mục | Chi tiết |
|---|---|
| Model | `runs/nf-cse-cic-ids2018-v2/multiclass/graphsage_cb_seed42/best_bundle.pt` (không retrain) |
| Cấu trúc | PyG `GNNExplainer` (`task_level=edge`, `return_type=raw`), 30 epochs |
| Đặc trưng | Captum `IntegratedGradients` trên vector `edge_attr` của cạnh target; baseline = 0 (mean sau StandardScaler); **x frozen** |
| Case | 24 flow trong shard test local `0000–0003`: 16 đúng + 8 sai |
| Metadata | `raw_test.parquet` (IP:port, Attack, feature gốc) |

## 2. Lệnh chạy

```bash
python -m pytest src/explain/tests/test_explain_smoke.py -v
python src/explain/run_explain.py --dataset nf-cse-cic-ids2018-v2 --n-cases 24 --seed 42 --gnn-epochs 30 --ig-steps 32 --top-k 10
```

Đầu ra: `results/graduation/nf-cse-cic-ids2018-v2_multiclass_graphsage_cb_seed42/explanations/`  
(`case_*.json`, `summary.csv`, `fidelity_table.csv`, `figures/`, `run_meta.json`)

## 3. Kết quả định lượng (24 case)

| Chỉ số | Giá trị |
|---|---:|
| GNNExplainer p50 | ~1.44 s / case (CPU) |
| IG p50 | ~1.37 s / case (CPU) |
| Necessity drop (bỏ top-10 context) | **mean ≈ 1.97** |
| Random necessity drop (cùng k) | **mean ≈ 0.061** |

Necessity của top-k GNNExplainer cao hơn rõ so với random → mask cấu trúc có tín hiệu, không chỉ nhiễu.

Ví dụ đúng: FTP-BruteForce `flow_id=16529577` (`18.221.219.4:35026 → 172.31.69.25:21`), top IG feature `DURATION_OUT`.  
Ví dụ sai: Infilteration bị gán Benign; Brute Force-Web bị gán DDOS-HOIC — dùng để phân tích lỗi, **không** suy ra nhân quả tấn công từ XAI.

## 4. Giới hạn đã ghi nhận

1. **Conditional IG**: node features `x` cố định (gồm cả trung bình edge_attr); không giải thích lại đường aggregate khi đổi feature cạnh.  
2. **`edge_mask` ≠ importance 39 feature NetFlow** — hai kênh giải thích tách biệt.  
3. Classifier nối thẳng `edge_attr` → mask cấu trúc có thể tác động yếu hơn IG feature trên một số case.  
4. Case chỉ nằm trong 4 test shard local (~1.025M flow unique đã index).

## 5. Checklist nghiệm thu

- [x] Giải thích gắn đúng `flow_id` / edge index trong cửa sổ  
- [x] Gradient/IG và edge_mask finite (pytest smoke + batch thật)  
- [x] Tách giải thích cấu trúc vs đặc trưng  
- [x] Đối chứng random + sparsity/runtime; ghi `x_frozen`  
- [x] Có case đúng/sai và Benign  
- [x] Không retrain model trên test để “làm đẹp” explanation  

## 6. Module mã nguồn

`src/explain/`: `locate.py`, `cases.py`, `structure.py`, `features.py`, `evaluate.py`, `io_meta.py`, `run_explain.py`, `tests/test_explain_smoke.py`.

## Cập nhật 06/12/2026 — đối chiếu với `run_meta.json`

`run_meta.json` ghi GNNExplainer chạy **40 epoch** (không phải 30 như mục 1 và mục 2), thời gian p50 khoảng 1,52 giây (cấu trúc) và 1,00 giây (IG), necessity trung bình 1,962 so với ngẫu nhiên 0,061. Giá trị trung bình che phân bố: `fidelity_table.csv` có case necessity bằng 0 (flow 16860433) và case sufficiency âm lớn (khoảng −22). Khi báo cáo nên trình bày phân bố, không chỉ trung bình. Chỉ giải thích CSE-CIC multiclass, 24 case.
