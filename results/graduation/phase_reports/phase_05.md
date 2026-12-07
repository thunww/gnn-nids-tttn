# Báo cáo Phase 05 — Lab & 4 kịch bản có nhãn

Ngày cập nhật: **07/12/2026**.  
Trạng thái: **HOÀN THÀNH (Protocol + Harness + Nâng cấp Zeek 9.0.2 `nf_*` + 5 Hồ sơ Live B0, S1–S4 có traffic nền xen kẽ).** Phiên kiểm thử live được thu trực tiếp trên lab 3 máy (`192.168.32.134` → `192.168.32.130`, monitor `192.168.32.135`).

## 1. Phạm vi đã giao

| Thành phần | Nội dung |
|---|---|
| Taxonomy | `src/lab/taxonomy.py` — S1/S2/S4 map CSE-CIC; **S3 OOD** (không có lớp Recon) |
| Manifest | `src/lab/manifest.py` — capture/run/split/mode/windows |
| Ground truth | `src/lab/ground_truth.py` — gán nhãn theo phase + hướng IP + cổng; để `unlabeled` nếu thiếu bằng chứng |
| Eval offline | `src/lab/evaluate_run.py` — replay conn.log → GNN → metrics |
| Fixtures | `src/lab/generate_fixtures.py` — B0, S1–S4 synthetic (`mode=zeek_replay`) |
| Script lab | `scripts/lab/b0_*.sh`, `s1_*.sh`…`s4_*.sh` + README |

## 2. Bộ kịch bản

| ID | Kịch bản | Multiclass | Ghi chú |
|---|---|---|---|
| B0 | Benign | Benign | Đo FP |
| S1 | FTP brute-force | FTP-BruteForce (11) | Hydra FTP |
| S2 | SSH brute-force | SSH-Bruteforce (14) | Hydra SSH |
| S3 | UDP cổng 80, có giới hạn | DDOS attack-LOIC-UDP (5) | Một nguồn; Zeek ghi flow sau timeout UDP |
| S4 | HTTP DoS bounded | nhóm DoS* | Không gọi DDoS |

## 3. Kết quả fixture offline (protocol smoke)

Lệnh:

```bash
python src/lab/tests/...   # 2 passed
python src/lab/run_all_fixtures.py
```

Tóm tắt (`results/graduation/lab/SUMMARY.md`):

- Pipeline chạy đủ **5 hồ sơ** (manifest + GT + predictions + metrics).
- Synthetic Zeek features **không** đại diện NetFlow train → model thiên về Attack/FTP (FP cao trên B0).  
  **Đây là kiểm tra quy trình**, không phải điểm phát hiện lab thật.
- S3 được đánh dấu `multiclass.skipped` đúng thiết kế OOD.

## 4. Kết quả đánh giá live trên mạng ảo (07/12/2026, có traffic nền xen kẽ)

Đã nâng cấp Zeek 9.0.2 (`scripts/zeek/netflow_v2_fields.zeek`) xuất đầy đủ 20 trường packet-level `nf_*` vào `conn.log` và thu 5 hồ sơ live có ground truth (`data/lab/{b0,s1,s2,s3,s4}_live_nfv2_01/`, `window_size=2000`, `mode=live`, chạy xen kẽ traffic nền sạch HTTP/DNS/FTP/ICMP từ `scripts/background_traffic_generator.py`). Chi tiết tổng hợp tại `results/graduation/lab/LIVE_SUMMARY.md` và `results/graduation/lab/live_summary.json`:

| Capture | Kịch bản | Labeled Flows | TP / FP / FN / TN | Binary Acc | Precision | Recall | F1 | Attack Multiclass Recall |
|---|---|---:|---|---:|---:|---:|---:|---:|
| `b0_live_nfv2_01` | B0 (Benign) | 5.462 | 0 / 102 / 0 / 5.360 | 98,13% | — | — | — | 0 FP trên Victim |
| `s1_live_nfv2_01` | S1 (FTP-BruteForce) | 659 | 482 / 33 / 0 / 144 | 94,99% | 93,59% | 100,00% | 0,9669 | 100,0% (`482/482`) |
| `s2_live_nfv2_01` | S2 (SSH-Bruteforce) | 3.459 | 70 / 167 / 0 / 3.222 | 95,17% | 29,54% | 100,00% | 0,4560 | 100,0% (`70/70`) |
| `s3_live_nfv2_01` | S3 (LOIC-UDP) | 8.485 | 0 / 113 / 5.186 / 3.186 | 37,55% | 0,00% | 0,00% | 0,0000 | 0,0% (domain shift + graph context) |
| `s4_live_nfv2_01` | S4 (DoS-Hulk) | 6.477 | 1.939 / 146 / 682 / 3.710 | 87,22% | 93,00% | 73,98% | 0,8241 | 73,98% (`1.939/2.621`) |

So sánh A/B trên cùng 5 capture (Zeek mới đủ `nf_*` vs. Zeek cũ bỏ `nf_*`): ở S4, Binary Accuracy tăng `72,58% → 87,22%`, F1 tăng `0,6912 → 0,8241`, tổng FP giảm từ `1.143 → 146` (trên Victim giảm `621 → 36`). S3 được giữ làm ca phân tích định lượng hiện tượng domain shift (36 gói/5.2 KB vs. median 99.754 gói/5.98 MB từ 10 IP nguồn kèm HOIC trong `raw_test.parquet`).

## 5. Checklist nghiệm thu

- [x] ≥4 hồ sơ S1–S4 + B0 (fixture + live capture có nhãn thực tế)  
- [x] Phân biệt `zeek_replay` vs live trong manifest  
- [x] Ground truth + coverage + unique-flow metrics trong harness  
- [x] S3 phân tích định lượng giới hạn domain shift (không ép nhãn giả)  
- [x] Báo cáo FP/TP/FN trung thực cả kịch bản đạt lẫn kịch bản thất bại (S3)  
- [x] Live capture trên hạ tầng ảo hóa 3 máy với traffic nền thực tế  

## 6. Kết luận

Phase 05 **đã hoàn thành thu thập và đánh giá định lượng live** cho B0 và S1–S4 với Zeek parity 20 trường `nf_*`, chứng minh hiệu quả thực tế của nâng cấp đặc trưng và ghi nhận trung thực giới hạn trên lớp S3 (`LOIC-UDP`).
