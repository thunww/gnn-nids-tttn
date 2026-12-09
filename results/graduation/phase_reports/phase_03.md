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

`src/explain/`: `locate.py`, `cases.py`, `structure.py`, `features.py`, `evaluate.py`, `io_meta.py`, `run_explain.py`, `stability.py`, `run_stability.py`, `tests/test_explain_smoke.py`.

## Cập nhật 06/12/2026 — đối chiếu với `run_meta.json`

`run_meta.json` ghi GNNExplainer chạy **40 epoch** (không phải 30 như mục 1 và mục 2), thời gian p50 khoảng 1,52 giây (cấu trúc) và 1,00 giây (IG), necessity trung bình 1,962 so với ngẫu nhiên 0,061. Giá trị trung bình che phân bố: `fidelity_table.csv` có case necessity bằng 0 (flow 16860433) và case sufficiency âm lớn (khoảng −22). Khi báo cáo nên trình bày phân bố, không chỉ trung bình. Chỉ giải thích CSE-CIC multiclass, 24 case.

## Cập nhật 09/12/2026 — Độ ổn định giải thích (`stability_summary.json`)

Đã chạy `src/explain/run_stability.py --dataset nf-cse-cic-ids2018-v2 --n-seeds 5 --n-trials 5` trên 24 case test (`gnn_epochs=40`, `top_k=10`, `noise_std=0.1`, `ig_steps=32`, CPU). Kết quả lưu tại `explanations/stability.csv` và `explanations/stability_summary.json`:

- **Integrated Gradients (nhiễu Gaussian $\sigma = 0{,}1$, 5 trial):** rất ổn định trên cả 24 case (`feat_spearman_abs_attr` mean `0,9687`, median `0,9694`, min `0,9490`, max `0,9852`; `feat_jaccard_topk` mean `0,8841`, median `0,8909`, min `0,7576`, max `1,0000`; `feat_top1_agreement` mean `0,9417`, median `1,0000`, min `0,6000`; `feat_prediction_kept` đạt `1,0000` trên mọi case).
- **GNNExplainer (5 seed, 40 epoch, `top_k=10`):** thứ hạng toàn cục trên 2.000 cạnh rất ổn định (`struct_spearman_mask` mean `0,9828`, median `0,9996`, min `0,9217`, max `1,0000`; lưu ý 2 case `16860433` và `17061931` có mask hằng nên Spearman là NaN và `struct_jaccard_topk=1,0`), nhưng tập `top_k=10` phân hóa rõ (`struct_jaccard_topk` mean `0,3882`, median `0,1342`, min `0,0000`, max `1,0000`; `struct_top1_agreement` mean `0,1583`, median `0,0000`): ổn định cao trên các flow có lân cận gọn/đặc trưng rõ (`FTP-BruteForce` `1,00`, `SSH-Bruteforce` `0,74–1,00`, `Bot` `0,50–0,84`), và thấp (`0,00–0,18`) trên các flow DDoS/Benign/Web có nhiều cạnh ngữ cảnh đồng hạng gần nhau nên seed đổi tập top-10 cụ thể.
- Thời gian mỗi case: mean `51,83s`, median `51,92s` (`9,69s` – `88,39s`).
