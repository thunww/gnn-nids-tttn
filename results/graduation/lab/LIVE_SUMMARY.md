# Phase 05 Live Lab Evaluation Summary (Zeek 9.0.2 + 20 `nf_*` Parity Fields)

- **Topology:** Attacker `192.168.32.134`, Victim `192.168.32.130`, Monitor `192.168.32.135`
- **Condition:** Traffic nền sạch thực tế (`background_traffic_generator.py`: HTTP/DNS/FTP/ICMP) chạy xen kẽ trong cùng cửa sổ `window_size = 2000`.
- **Model:** `runs/nf-cse-cic-ids2018-v2/multiclass/graphsage_cb_seed42/best_bundle.pt` (không fine-tune trên dữ liệu lab).

| Capture | Scenario | Labeled Flows | TP / FP / FN / TN | Binary Acc | Precision | Recall | F1 | Attack Multiclass Recall | First Alert (s) |
|---|---|---:|---|---:|---:|---:|---:|---:|---:|
| `b0_live_nfv2_01` | B0 | 5462 | 0/102/0/5360 | 98.13% | 0.00% | 0.00% | 0.0000 | — | — |
| `s1_live_nfv2_01` | S1 | 659 | 482/33/0/144 | 94.99% | 93.59% | 100.00% | 0.9669 | 100.0% (482/482) | 3.73 |
| `s2_live_nfv2_01` | S2 | 3459 | 70/167/0/3222 | 95.17% | 29.54% | 100.00% | 0.4560 | 100.0% (70/70) | 12.30 |
| `s3_live_nfv2_01` | S3 | 8485 | 0/113/5186/3186 | 37.55% | 0.00% | 0.00% | 0.0000 | 0.0% (0/5186) | — |
| `s4_live_nfv2_01` | S4 | 6477 | 1939/146/682/3710 | 87.22% | 93.00% | 73.98% | 0.8241 | 74.0% (1939/2621) | 7.62 |

## Ghi chú kỹ thuật
- **B0:** 0 FP trên Victim (`192.168.32.130`); 102 FP là kết nối HTTPS 443 / ICMP ra Internet ngoài lab (bị `keep_lab_alert` lọc khỏi hàng đợi dashboard).
- **S1 (`FTP-BruteForce`) & S2 (`SSH-Bruteforce`):** Đạt Recall 100% và đúng lớp tấn công 100% trên các flow tấn công ngay trong cửa sổ hỗn hợp có traffic nền.
- **S4 (`DoS attacks-Hulk`):** So với Zeek cũ không có `nf_*`, nâng cấp Zeek giúp tăng Binary Accuracy từ `72.58% -> 87.22%`, F1 `0.6912 -> 0.8241`, giảm FP toàn cục từ `1143 -> 146` (trên Victim giảm `621 -> 36`).
- **S3 (`DDOS attack-LOIC-UDP`):** Thất bại có lý giải định lượng — lệch quy mô (`36` gói/5.2 KB vs `99.754` gói/5.98 MB trong tập train) và phụ thuộc cấu trúc đồ thị đa nguồn gắn kèm `DDOS attack-HOIC` trên nút nạn nhân `172.31.69.28:80`.
