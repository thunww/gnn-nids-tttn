# Báo cáo Phase 05 — Lab & 4 kịch bản có nhãn

Ngày cập nhật: **04/12/2026**.  
Trạng thái: **Protocol + harness + fixture offline HOÀN THÀNH**. Phiên **live lab** (PCAP/Zeek thật trên EVE-NG/VirtualBox) còn phải chạy trên máy lab của nhóm.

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

## 4. Việc còn lại trên lab thật

1. Victim setup + Zeek monitor (Phase 04).  
2. Mỗi S1–S4 (+ B0): thu `conn.log`/PCAP, điền epoch vào manifest, `split=lab-test` (tách phiên train/val nếu fine-tune).  
3. `python src/lab/evaluate_run.py --capture-dir data/lab/<capture_id>`.  
4. Lặp ≥1–3 lần/kịch bản khi đủ thời gian; lưu checksum, không commit PCAP lớn.

## 5. Checklist nghiệm thu

- [x] ≥4 hồ sơ S1–S4 + B0 (fixture + template script)  
- [x] Phân biệt `zeek_replay` vs live trong manifest  
- [ ] Lab-train/val/test khác phiên trên traffic thật  
- [x] Ground truth + coverage + unique-flow metrics trong harness  
- [x] S3 không bị gán nhãn Recon giả  
- [x] Báo cáo FP/TP/FN kể cả khi phát hiện kém (fixture)  
- [ ] Soak/live capture trên hạ tầng ảo hóa của nhóm  

## 6. Kết luận

Phase 05 **đã có đủ công cụ và 5 hồ sơ đánh giá tái lập**. Số liệu phát hiện đáng tin cần thay fixture bằng log Zeek thu từ lab; cho đến lúc đó không tuyên bố đã hoàn thành kiểm thử tấn công live.
