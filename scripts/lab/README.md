# Lab Phase 05 — hướng dẫn chạy trên mạng ảo

**Demo hội đồng (từng bước + ý nghĩa, tối ưu ngày bảo vệ):**  
[`docs/do_an/HUONG_DAN_DEMO_HOI_DONG.md`](../../docs/do_an/HUONG_DAN_DEMO_HOI_DONG.md)

Chỉ chạy trong lab được phép (topology attacker/victim/monitor).  
**Không** coi fixture synthetic trong `data/lab/` là bằng chứng tấn công live.

## Topology mặc định

| Vai trò | IP |
|---|---|
| Attacker | 192.168.207.194 |
| Victim | 192.168.207.199 |
| Monitor | 192.168.207.200 |

Victim: `sudo bash scripts/victim_setup.sh`  
Monitor: Zeek + `NIDS_*` realtime (Phase 04).

## Mỗi kịch bản

1. Bật capture/Zeek trên monitor; ghi `epoch` START.
2. Không chạy `background_traffic_generator.py` trong cùng cửa sổ với S1, S2, S3 hoặc S4. Probe nền làm nút đích của cuộc tấn công bị trung bình với flow rỗng, và mô hình gán Bot hoặc Benign.
3. Chạy script `b0_*.sh` / `s1_*.sh` … trên attacker; ghi START/END epoch. S4 dùng POST nhiều đoạn tới cổng 80 (không dùng `ab`). S3 dùng UDP tới cổng 80 (`s3_udp_loic.sh`), không dùng nmap.
4. Copy `conn.log` (+ PCAP nếu có) vào `data/lab/<capture_id>/`.
5. Điền `manifest.json` (windows theo epoch), rồi:

```bash
python src/lab/evaluate_run.py --capture-dir data/lab/<capture_id>
```

## Taxonomy

- S1 → FTP-BruteForce, S2 → SSH-Bruteforce, S3 → DDOS attack-LOIC-UDP, S4 → nhóm DoS*

## Offline smoke (không cần lab)

```bash
python src/lab/generate_fixtures.py --out data/lab --window-size 64
python src/lab/run_all_fixtures.py
```
