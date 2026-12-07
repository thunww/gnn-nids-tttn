# Hướng dẫn demo hội đồng — GNN-NIDS (E-GraphSAGE)

Tài liệu này để **take note + chạy demo nhanh**. Ưu tiên lộ trình **A (ngày bảo vệ)**; lộ trình **B** chỉ dùng khi lab chưa dựng.

| Mục | Nội dung |
|---|---|
| Mô hình | E-GraphSAGE multiclass CSE-CIC (`best_bundle.pt`) |
| Đầu vào live | Zeek `conn.log` |
| Dashboard | `http://<monitor>:8000` |
| Topology lab hiện tại | Attacker `192.168.32.134` · Victim `192.168.32.130` · Monitor `192.168.32.135` *(hoặc dải `192.168.207.*` nếu đổi mạng ảo)* |

**Zeek là gì?** Phần mềm giám sát mạng trên máy Monitor. Nó không tấn công; nó **ghi lại** các kết nối thành `conn.log`. Hệ thống của bạn đọc log đó → đổi sang đặc trưng giống NetFlow → dựng đồ thị → GNN dự đoán → hiện trên dashboard.

```text
Attacker/Victim tạo traffic
        ↓
Monitor (Zeek) ghi conn.log
        ↓
realtime_server (Phase 04) đọc log → cửa sổ flow → E-GraphSAGE
        ↓
Dashboard: cảnh báo + đồ thị + XAI (bấm cảnh báo)
```

---

## Lộ trình A — Demo ngày bảo vệ (khuyến nghị)

Mục tiêu: **lab đã sẵn từ hôm trước**, hôm nay chỉ bật và chạy 2–3 kịch bản trong ~10–15 phút.

### A0. Checklist chuẩn bị từ hôm trước (bắt buộc)

Làm **một lần**, trước ngày bảo vệ:

1. Ba máy ảo cùng mạng, ping được lẫn nhau.
2. Victim đã có FTP/SSH/HTTP (`scripts/victim_setup.sh`).
3. Monitor: Zeek chạy, card mạng **promiscuous**, thấy được traffic lab.
4. Trên Monitor: repo + venv + `best_bundle.pt` + `data/processed_v2/.../scaler.joblib`.
5. Attacker: có `hydra`, `nmap`, `hey` hoặc `ab`, copy thư mục `scripts/lab/`.
6. Chạy thử **một lần** S1 hoặc S2 và thấy cảnh báo trên dashboard.

**Ý nghĩa:** Tách “setup hạ tầng” khỏi “demo hội đồng” để không mất thời gian khi đang thuyết trình.

### A1. Bật Monitor (Zeek + dashboard)

Trên **Monitor** (`192.168.32.135`), từ thư mục gốc repo:

```bash
# 1) Đảm bảo Zeek đang ghi log (nếu dùng zeekctl)
sudo /opt/zeek/bin/zeekctl status
# Nếu chưa chạy:
sudo /opt/zeek/bin/zeekctl deploy

# 2) Card giám sát ở chế độ promiscuous (đổi ens33 đúng tên NIC của bạn)
sudo ip link set ens33 promisc on

# 3) Chạy dashboard NIDS (live, đọc conn.log hiện tại)
export NIDS_MONITOR_IP=192.168.32.135
export NIDS_VICTIM_IP=192.168.32.130
export NIDS_ATTACKER_IP=192.168.32.134
export NIDS_CONN_LOG=/opt/zeek/logs/current/conn.log
export NIDS_REPLAY=0
# Cửa sổ chuẩn lúc train = 2000. Demo nhanh có thể tạm 200–500 nếu hội đồng ít thời gian,
# NHƯNG phải nói rõ: "đây là cửa sổ rút gọn để demo; mô hình train với 2000".
export NIDS_WINDOW_SIZE=2000

cd /path/to/gnn-nids-tttn
source .venv/bin/activate   # hoặc .venv-linux/bin/activate
python -m uvicorn api.realtime_server:app --app-dir src --host 0.0.0.0 --port 8000
```

Mở trình duyệt: `http://192.168.32.135:8000`

Kiểm tra nhanh:

```bash
curl -s http://127.0.0.1:8000/health | head
# Cần thấy: "model_loaded": true
```

| Bước | Ý nghĩa |
|---|---|
| `zeekctl deploy` | Bắt đầu thu thập flow mạng vào `conn.log` |
| `promisc on` | NIC nhận cả gói không gửi tới chính máy monitor |
| `NIDS_REPLAY=0` | Chỉ đọc dòng **mới** (live), không phát lại cả file cũ |
| `uvicorn ...:8000` | Nạp model một lần, tail log, suy luận theo cửa sổ, đẩy WebSocket |
| `/health` | Xác nhận model + worker sống trước khi hội đồng vào |

### A2. Làm đầy cửa sổ (nền) — ~2–4 phút

Model cần đủ số flow trong cửa sổ (mặc định 2000) mới suy luận lần đầu.

Trên **Attacker hoặc Victim** (không phải Monitor):

```bash
# Sinh ~10 flow/giây tới máy Victim; chạy đến khi thanh progress trên dashboard gần đầy
python3 scripts/background_traffic_generator.py 192.168.32.130 --rate 10
# Ctrl+C khi dashboard đã xử lý ít nhất 1 cửa sổ, hoặc khi gần đủ 2000 flow
```

| Bước | Ý nghĩa |
|---|---|
| Traffic nền | Tạo nhiều flow ngắn để đầy cửa sổ; không phải tấn công |
| Thanh progress dashboard | Cho thấy hệ thống đang gom flow theo đúng thiết kế sliding window |

**Mẹo hội đồng:** Nếu thiếu thời gian, set `NIDS_WINDOW_SIZE=200` từ trước và giải thích rõ đây là cấu hình demo.

### A3. Demo kịch bản (chọn 2–3 cái, không cần đủ 5)

Thứ tự gợi ý khi bảo vệ: **B0 → S1 hoặc S2 → S4** *(nên ưu tiên S1, S2, S4 vì cả 3 đều đã kiểm chứng chạy thật ổn định; không khuyến nghị demo live S3 LOIC-UDP vì giới hạn quy mô gói & ngữ cảnh HOIC đã chứng minh trong báo cáo)*.

Trên **Attacker**, mỗi lần ghi lại giờ bắt đầu/kết thúc (script đã `echo START/END`).

#### B0 — Traffic hợp lệ (đối chứng false positive)

```bash
bash scripts/lab/b0_benign.sh 192.168.32.130
```

| Việc xảy ra | Ý nghĩa khi demo |
|---|---|
| HTTP/SSH/FTP đăng nhập đúng | Chứng minh hệ thống không “gắn Attack cho mọi thứ” |
| Dashboard | Kỳ vọng chủ yếu Benign hoặc ít cảnh báo; nếu nhiều FP phải nói rõ giới hạn Zeek≈NetFlow |

#### S1 — FTP brute-force (khuyến nghị)

```bash
# Nên dùng wordlist ngắn để demo nhanh, ví dụ tạo file /tmp/wl.txt vài chục mật khẩu
bash scripts/lab/s1_ftp_bruteforce.sh 192.168.32.130 demo_target /tmp/wl.txt
```

| Việc xảy ra | Ý nghĩa |
|---|---|
| Nhiều kết nối tới `:21` | Mô phỏng đoán mật khẩu FTP |
| Cảnh báo lớp `FTP-BruteForce` (hoặc Attack) | Khớp taxonomy CSE-CIC lớp 11 |
| Bấm cảnh báo → đồ thị + XAI | Cho thấy “vì sao” (IG feature / cạnh ngữ cảnh), không chỉ nhãn |

#### S2 — SSH brute-force (khuyến nghị)

```bash
bash scripts/lab/s2_ssh_bruteforce.sh 192.168.32.130 demo_target /tmp/wl.txt
```

| Việc xảy ra | Ý nghĩa |
|---|---|
| Nhiều kết nối tới `:22` | Brute-force SSH |
| Kỳ vọng lớp `SSH-Bruteforce` | Khớp lớp 14 trong model multiclass |

#### S3 — UDP có giới hạn (hình LOIC-UDP)

```bash
bash scripts/lab/s3_udp_loic.sh 192.168.32.130 45 20
```

| Việc xảy ra | Ý nghĩa |
|---|---|
| Nhiều gói UDP tới `:80`, không phải HTTP | Quá tải bước nhận gói, không mở phiên web |
| Kết quả đã kiểm chứng trên lab (`s3_live_nfv2_01`) | Model dự đoán `Benign` (`0/5.186`) do lệch quy mô (`36` gói vs trung vị `99.754` gói lúc train) và thiếu cụm `HOIC` đa nguồn — **chỉ dùng phân tích domain shift, không chọn làm kịch bản demo chính** |
| Zeek ghi flow sau khoảng im lặng | UDP không đóng phiên; `conn.log` thường xuất hiện khoảng một phút sau gói cuối |

#### S4 — HTTP DoS có giới hạn

```bash
bash scripts/lab/s4_http_dos_bounded.sh 192.168.32.130 20 30
# 20 giây, 30 kết nối đồng thời — chỉnh nhỏ hơn nếu máy yếu
```

| Việc xảy ra | Ý nghĩa |
|---|---|
| Nhiều HTTP tới `:80` | Tải có chủ đích, 1 nguồn → **không gọi là DDoS** |
| Có thể ra nhóm DoS* | So với taxonomy train (Hulk/LOIC-HTTP…); nói “cùng họ DoS” nếu không đúng từng tên lớp |

### A4. Việc chỉ vào trên dashboard (30–60 giây nói)

1. **Progress / số cửa sổ** — hệ thống near-realtime theo cửa sổ flow, không phải từng packet.  
2. **Bảng cảnh báo** — thời gian, IP nguồn/đích, **tên lớp**, điểm tin cậy.  
3. **Click một cảnh báo** — đồ thị liên quan (đỏ = cạnh đang giải thích).  
4. **Panel XAI** — top feature (IG); nêu: giải thích hành vi model, không phải chứng minh nguyên nhân tấn công pháp lý.  
5. **`/health`** (nếu hỏi kỹ thuật) — `model_loaded`, latency p50.

### A5. Câu nói mẫu (copy khi bảo vệ)

> “Traffic lab được Zeek ghi thành conn.log. Server đọc log, gom cửa sổ flow, dựng đồ thị IP:port, E-GraphSAGE phân loại đa lớp đã train trên CSE-CIC. Dashboard nhận cảnh báo qua WebSocket; khi chọn một cảnh báo, hệ thống giải thích on-demand bằng Integrated Gradients và GNNExplainer trên đúng snapshot cửa sổ đó.”

---

## Lộ trình B — Dự phòng khi lab live hỏng

Dùng khi mất mạng ảo / Zeek / Hydra. Vẫn demo **pipeline + model**, nói rõ đây là **replay**.

### B1. Replay file Zeek mẫu (máy bất kỳ có model)

```bash
cd gnn-nids-tttn
source .venv/bin/activate

# File mẫu có sẵn (hoặc copy conn.log lab về)
export NIDS_CONN_LOG=results/graduation/realtime/sample_conn.log
export NIDS_REPLAY=1
export NIDS_WINDOW_SIZE=32

python -m uvicorn api.realtime_server:app --app-dir src --host 127.0.0.1 --port 8000
```

Mở `http://127.0.0.1:8000`.

| Biến | Ý nghĩa |
|---|---|
| `NIDS_REPLAY=1` | Đọc từ đầu file rồi follow tiếp |
| `WINDOW_SIZE=32` | Cửa sổ nhỏ để có kết quả ngay trên laptop |

### B2. Đánh giá offline 4 kịch bản (fixture protocol)

```bash
python src/lab/generate_fixtures.py --out data/lab --window-size 64
python src/lab/run_all_fixtures.py
# Xem: results/graduation/lab/SUMMARY.md
```

**Nói với hội đồng:** fixture kiểm tra **quy trình gán nhãn + eval**, không thay capture lab thật; số F1 fixture không dùng làm kết quả chính.

### B3. XAI offline (không cần Zeek)

```bash
python src/explain/run_explain.py --dataset nf-cse-cic-ids2018-v2 --n-cases 6 --seed 42
# Kết quả: results/graduation/.../explanations/ + figures/
```

---

## Lộ trình C — Dựng lab lần đầu (không làm ngày bảo vệ)

### C1. Victim

```bash
sudo bash scripts/victim_setup.sh
# Tạo user demo_target / Passw0rd123 — chỉ dùng trong lab cách ly
```

**Ý nghĩa:** Có dịch vụ thật (21/22/80) để brute-force và HTTP có phản hồi.

### C2. Monitor — Zeek

```bash
# Cài Zeek theo distro; ví dụ sau khi có /opt/zeek
sudo bash scripts/zeek_nids_autostart.sh   # hoặc zeekctl deploy thủ công
# Kiểm tra log mới:
ls -l /opt/zeek/logs/current/conn.log
tail -f /opt/zeek/logs/current/conn.log
```

**Ý nghĩa:** Không có `conn.log` mới thì dashboard không có gì để suy luận.

### C3. Attacker — công cụ

```bash
sudo apt update
sudo apt install -y hydra nmap curl apache2-utils   # ab; hoặc cài hey
# Wordlist demo ngắn:
printf '%s\n' wrong1 wrong2 Passw0rd123 > /tmp/wl.txt
```

### C4. Sau mỗi kịch bản — lưu hồ sơ (Phase 05)

Trên máy làm việc (Windows/Linux có repo):

```text
data/lab/s1_lab-test_run01/
  conn.log          # copy từ monitor
  manifest.json     # điền START/END epoch từ script
```

```bash
python src/lab/evaluate_run.py --capture-dir data/lab/s1_lab-test_run01
```

**Ý nghĩa:** Có ground truth + metrics (TP/FP/FN), không chỉ ảnh dashboard.

Mẫu `manifest.json` (rút gọn):

```json
{
  "capture_id": "s1_lab-test_run01",
  "scenario_id": "S1",
  "run_id": "s1_lab-test_run01_eval",
  "split": "lab-test",
  "attacker_ip": "192.168.32.134",
  "victim_ip": "192.168.32.130",
  "monitor_ip": "192.168.32.135",
  "mode": "live",
  "model_bundle": "runs/nf-cse-cic-ids2018-v2/multiclass/graphsage_cb_seed42/best_bundle.pt",
  "window_size": 2000,
  "windows": [
    {"start_ts": 1700000000, "end_ts": 1700000100, "label": "Benign", "scenario_phase": "pre", "dst_ports": [80]},
    {"start_ts": 1700000100, "end_ts": 1700000400, "label": "Attack", "scenario_phase": "attack", "dst_ports": [21]},
    {"start_ts": 1700000400, "end_ts": 1700000500, "label": "Benign", "scenario_phase": "post", "dst_ports": [80]}
  ]
}
```

`start_ts` / `end_ts` lấy từ dòng `epoch=$(date +%s)` khi chạy script.

---

## Bảng “hỏi gì — trả lời gì” nhanh

| Câu hỏi hội đồng | Trả lời ngắn |
|---|---|
| Realtime thật sự? | Near-realtime theo **cửa sổ flow** (Zeek ghi sau khi kết nối kết thúc/timeout), không phải từng packet. |
| Vì sao cần 2000 flow? | Trùng cấu hình lúc train; cửa sổ quá nhỏ đổi phân bố đồ thị. |
| XAI chứng minh tấn công? | Không — giải thích **quyết định mô hình** trên snapshot. |
| S3 nhận đúng PortScan? | CSE-CIC không có lớp PortScan/Recon. Kịch bản S3 được thiết kế lại sang UDP (`LOIC-UDP`) nhưng kiểm chứng định lượng cho thấy thất bại do lệch quy mô gói (`36` vs `99.754`) và phụ thuộc cụm `HOIC` — demo tập trung B0, S1, S2, S4. |
| Zeek thiếu feature NetFlow? | Đã khắc phục bằng `scripts/zeek/netflow_v2_fields.zeek` (Zeek 9.0.2 xuất đủ 20 trường `nf_*` gói tin + IP-level bytes). Chỉ còn khác biệt nhỏ từ lỗi tràn 32-bit `FLOW_DURATION_MILLISECONDS` trong CSV gốc 2018. |

---

## Checklist 5 phút trước khi hội đồng vào

- [ ] Ping được `.134` ↔ `.130` ↔ `.135` (hoặc kiểm tra lại `ip a` trên 3 VM)  
- [ ] `zeekctl status` OK, `conn.log` đang tăng size và có các cột `nf_*`  
- [ ] `curl localhost:8000/health` → `model_loaded: true`  
- [ ] Dashboard mở sẵn trên máy chiếu  
- [ ] Wordlist `/tmp/wl.txt` sẵn trên attacker  
- [ ] Đã quyết định demo **B0 + S1 + S2 + S4** (chỉ dùng B0/S1/S4 hoặc S1/S2 tùy thời gian)  
- [ ] Có plan B: replay `data/lab/s1_live_nfv2_01/conn.log` hoặc `sample_conn.log` trên laptop  

---

## Liên kết trong repo

| File | Vai trò |
|---|---|
| `scripts/lab/*.sh` | Lệnh tấn công/benign từng kịch bản |
| `scripts/victim_setup.sh` | Cài dịch vụ victim |
| `scripts/background_traffic_generator.py` | Đầy cửa sổ |
| `src/api/realtime_server.py` | Dashboard + suy luận live |
| `src/lab/evaluate_run.py` | Đánh giá có nhãn sau khi thu log |
| `docs/do_an/phase_04_realtime_dashboard.md` | Đặc tả kỹ thuật Phase 04 |
| `docs/do_an/phase_05_kiem_thu_4_kich_ban.md` | Protocol 4 kịch bản |
