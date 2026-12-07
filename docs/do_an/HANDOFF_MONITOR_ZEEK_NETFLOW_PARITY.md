# Tài liệu Handoff Kỹ thuật — Nâng cấp Zeek trên Ubuntu Monitor để đồng bộ 39 đặc trưng NetFlow V2

**Đối tượng đọc tài liệu:** AI Agent / Kỹ sư thao tác trực tiếp qua SSH trên máy **Ubuntu Monitor** (`192.168.207.200`).  
**Mục tiêu:** Đọc hiểu đầy đủ ngữ cảnh đồ án, thực trạng hệ thống, nguyên nhân sai lệch đặc trưng giữa lúc train và lúc chạy live, rồi triển khai nâng cấp **Zeek script + `src/api/zeek_convert.py`** ngay trên máy Monitor để đồng bộ sát nhất 39 đặc trưng NetFlow V2 **mà không phải dùng nProbe trả phí và không phải train lại model**.

---

## 1. Ngữ cảnh Đồ án & Kiến trúc Lab đang chạy

* **Đề tài:** Xây dựng hệ thống phát hiện xâm nhập mạng dựa trên mạng nơ-ron đồ thị (E-GraphSAGE).
* **Mô hình triển khai cố định (KHÔNG train lại):**
  * Checkpoint: `runs/nf-cse-cic-ids2018-v2/multiclass/graphsage_cb_seed42/best_bundle.pt`
  * Bộ chuẩn hóa: `data/processed_v2/nf-cse-cic-ids2018-v2/scaler.joblib`, `upper_bound.joblib`, `contract.json`
  * Bài toán: Multiclass 15 lớp (`NF-CSE-CIC-IDS2018-v2`, đầu vào cạnh gồm **39 đặc trưng NetFlow V2** + 43 đặc trưng đỉnh dựng từ cửa sổ đồ thị `window_size = 2000`, `overlap = 0.5`).
* **Hạ tầng Lab ảo hóa 3 máy:**
  * **Attacker (Kali):** `192.168.207.194` (chạy các script trong `scripts/lab/`: `b0_benign.sh`, `s1_ftp_bruteforce.sh`, `s2_ssh_bruteforce.sh`, `s3_udp_loic.sh`, `s4_http_dos_bounded.sh`)
  * **Victim:** `192.168.207.199` (chạy FTP/SSH/HTTP theo `scripts/victim_setup.sh`)
  * **Monitor (Ubuntu — máy này):** `192.168.207.200`
    * NIC giám sát: `ens33` ở chế độ `promisc on` (`scripts/zeek_nids_autostart.sh`)
    * Zeek binary/control: `/opt/zeek/bin/zeekctl`
    * Log live: `/opt/zeek/logs/current/conn.log` (cùng thư mục có `dns.log`, `ftp.log`, `ssh.log`)
    * Dashboard FastAPI: `uvicorn api.realtime_server:app --app-dir src --host 0.0.0.0 --port 8000`
* **Ưu tiên CPU trên Monitor:** Người dùng đã xác nhận **chấp nhận tăng tải CPU trên máy Monitor khi hook sự kiện từng gói tin (`new_packet`)** để ưu tiên độ chuẩn xác của 39 đặc trưng.

---

## 2. Thực trạng Hiện tại & Nguyên nhân Lệch Đặc trưng (Đã kiểm chứng)

### 2.1. Thực trạng code hiện tại trong `src/api/zeek_convert.py`
Pipeline live hiện tại đã làm rất tốt phần tầng ứng dụng nhờ lớp `ZeekAux` (đọc ghép thêm `dns.log`, `ftp.log`, `ssh.log` theo `uid` vào `conn.log` để lấy `L7_PROTO`, `DNS_QUERY_ID`, `DNS_QUERY_TYPE`, `DNS_TTL_ANSWER`, `FTP_COMMAND_RET_CODE`).

Tuy nhiên, **`conn.log` mặc định của Zeek chỉ là log tóm tắt kết nối**, KHÔNG chứa dữ liệu thống kê mức từng gói tin (packet-level) như bộ sinh NetFlow **nProbe** đã dùng để tạo ra tập dữ liệu train `NF-CSE-CIC-IDS2018-v2`. Vì vậy `src/api/zeek_convert.py` hiện phải điền giả / xấp xỉ hơn một nửa trong tổng số 39 cột:

| Nhóm cột trong 39 features | Giá trị trung bình trong `scaler.joblib` (tham khảo) | Cách `zeek_convert.py` đang xử lý hiện tại (vấn đề) |
|---|---|---|
| `MIN_TTL`, `MAX_TTL` | `71.38`, `71.44` | Gán cứng bằng `scaler_mean` (`DEFAULT_MEAN_COLS`) — mọi flow đều có TTL giống hệt nhau! |
| `TCP_WIN_MAX_IN`, `TCP_WIN_MAX_OUT` | `11501.99`, `20954.29` | Gán cứng bằng `scaler_mean` (`DEFAULT_MEAN_COLS`) — mất hoàn toàn tín hiệu kích thước cửa sổ TCP của attacker/victim. |
| `RETRANSMITTED_IN_BYTES`, `RETRANSMITTED_IN_PKTS`, `RETRANSMITTED_OUT_BYTES`, `RETRANSMITTED_OUT_PKTS` | `29.11`, `0.47`, `24.57`, `0.06` | Gán cứng `0` (`DEFAULT_ZERO_COLS`) — mất tín hiệu gói gửi lại khi nghẽn/tấn công. |
| `LONGEST_FLOW_PKT`, `SHORTEST_FLOW_PKT`, `MIN_IP_PKT_LEN`, `MAX_IP_PKT_LEN` | `564.15`, `52.34`, `49.30`, `564.15` | Không có min/max từng gói $\rightarrow$ gán cả 4 cột bằng `avg_pkt_len = total_ip_bytes / total_pkts`. |
| 5 cột histogram `NUM_PKTS_UP_TO_128_BYTES` ... `NUM_PKTS_1024_TO_1514_BYTES` | `8.86`, `1.20`, `0.63`, `0.54`, `0.72` | Dồn toàn bộ `total_pkts` vào đúng 1 bucket chứa `avg_pkt_len` thay vì đếm từng gói thật. |
| `DURATION_IN`, `DURATION_OUT` | `10.37`, `9.20` ms | Không tách riêng thời lượng chiều đi và chiều về $\rightarrow$ gán cả 2 bằng tổng `FLOW_DURATION_MILLISECONDS`. |
| `TCP_FLAGS`, `CLIENT_TCP_FLAGS`, `SERVER_TCP_FLAGS` | `76.27`, `75.57`, `20.87` | Suy xấp xỉ từ chuỗi ký tự `history` của Zeek (`F=1, S=2, R=4, D->8, A=16, H=18`), thiếu cờ thực tế trên từng gói (`SYN`, `PSH`, `URG`, `ECE`, `CWR`...). |

### 2.2. Phát hiện cực kỳ quan trọng khi kiểm tra trực tiếp `NF-CSE-CIC-IDS2018-v2.csv` gốc
Khi đối chiếu 15 dòng đầu trong file CSV train gốc `NF-CSE-CIC-IDS2018-v2.csv` với `scaler.joblib`, cần nắm chắc **3 sự thật sau** để tránh map nhầm đơn vị/ngữ nghĩa:

1. **`IN_BYTES` và `OUT_BYTES` trong dataset train là BYTE TẦNG IP (`orig_ip_bytes` / `resp_ip_bytes`), KHÔNG PHẢI payload bytes (`orig_bytes` / `resp_bytes`):**
   * Bằng chứng thực tế từ CSV gốc: ở flow UDP 1 gói vào / 1 gói ra (`SHORTEST_FLOW_PKT=70`, `LONGEST_FLOW_PKT=130`), CSV ghi `IN_BYTES = 70`, `OUT_BYTES = 130`; ở flow TCP `DDoS attacks-LOIC-HTTP` có `IN_PKTS = 5`, `SHORTEST_FLOW_PKT = 40` (gói TCP rỗng chỉ có 20B IP + 20B TCP header), CSV ghi `IN_BYTES = 232`.
   * Trong khi đó `zeek_convert.py` hiện đang lấy `orig_bytes` và `resp_bytes` (chỉ đếm TCP/UDP payload) để tính `IN_BYTES`, `OUT_BYTES`, `SRC_TO_DST_SECOND_BYTES`, `DST_TO_SRC_SECOND_BYTES`, `SRC_TO_DST_AVG_THROUGHPUT`, `DST_TO_SRC_AVG_THROUGHPUT`! Kết quả là mọi luồng SYN scan/flood/handshake lỗi đều bị Zeek ghi `IN_BYTES = 0` dù thực tế đã truyền 40–60 bytes/gói ở tầng IP!
   * *Lưu ý khi sửa:* Kiểm tra kỹ `src/api/tests/test_zeek_convert.py` và `src/api/tests/test_phase04.py` trước khi đổi sang `orig_ip_bytes` / `resp_ip_bytes` (ưu tiên dùng `orig_ip_bytes` khi có giá trị > 0, hoặc cập nhật test tương ứng nếu test cũ đang kiểm tra `orig_bytes`).

2. **Trong CSV train gốc, `LONGEST_FLOW_PKT == MAX_IP_PKT_LEN` và `SHORTEST_FLOW_PKT == MIN_IP_PKT_LEN`:**
   * Do đó từ cùng cặp giá trị min/max độ dài gói IP (`p$ip$len`) đo được trong Zeek, có thể điền trực tiếp cả `SHORTEST_FLOW_PKT`, `MIN_IP_PKT_LEN` (min) và `LONGEST_FLOW_PKT`, `MAX_IP_PKT_LEN` (max).

3. **Hai đặc thù riêng (quirks) của file CSV gốc `NF-CSE-CIC-IDS2018-v2.csv` (KHÔNG giả lập lỗi này trong Zeek):**
   * Nhiều dòng trong CSV gốc có `FLOW_DURATION_MILLISECONDS ≈ 4,294,827` – `4,294,963` ms (lỗi tràn 32-bit timestamp của nProbe năm 2018, kéo `scaler.mean_` lên `574,558.06` ms), trong khi `DURATION_IN` / `DURATION_OUT` thực tế chỉ vài ms (`3`–`140` ms). Zeek luôn ghi `duration` thật — không được bóp méo duration của Zeek.
   * Một số flow UDP 1 gói trong CSV gốc bị nProbe ghi `MIN_TTL = 0, MAX_TTL = 0`. Với Zeek trên mạng thật, giữ nguyên TTL thật đo được từ gói tin.

---

## 3. Ý tưởng Triển khai Chi tiết trên Ubuntu Monitor

Cần thực hiện theo **2 lớp đồng bộ** (Zeek script ở tầng thu thập + Converter fallback ở tầng Python):

### Phần A — Viết script Zeek mở rộng trường vào `conn.log`

1. **Vị trí file:**
   * Tạo file script trong repo (ví dụ: `scripts/zeek/netflow_v2_fields.zeek`) và nạp nó vào cấu hình site của Zeek trên máy Monitor (thường là `/opt/zeek/share/zeek/site/local.zeek` với dòng `@load /path/to/repo/scripts/zeek/netflow_v2_fields.zeek`, hoặc copy sang thư mục site scripts của Zeek rồi `@load`).
   * **Bắt buộc kiểm tra phiên bản Zeek trước khi viết/load:** chạy `/opt/zeek/bin/zeek --version` và kiểm tra cấu trúc `pkt_hdr`, `tcp_packet`, `tcp_rexmit` trên bản Zeek thực tế của máy Ubuntu (Zeek 5.x/6.x/7.x có thể khác tên field nhỏ hoặc event signature).

2. **Mở rộng `Conn::Info` (dùng tiền tố `nf_` để không xung đột trường mặc định của Zeek):**
   ```zeek
   redef record Conn::Info += {
       nf_min_ttl:          count  &optional &log;
       nf_max_ttl:          count  &optional &log;
       nf_win_max_in:       count  &optional &log;
       nf_win_max_out:      count  &optional &log;
       nf_min_pkt_len:      count  &optional &log;
       nf_max_pkt_len:      count  &optional &log;
       nf_hist_0_128:       count  &default=0 &log;
       nf_hist_128_256:     count  &default=0 &log;
       nf_hist_256_512:     count  &default=0 &log;
       nf_hist_512_1024:    count  &default=0 &log;
       nf_hist_1024_1514:   count  &default=0 &log;
       nf_tcp_flags:        count  &default=0 &log;
       nf_client_tcp_flags: count  &default=0 &log;
       nf_server_tcp_flags: count  &default=0 &log;
       nf_rexmit_in_pkts:   count  &default=0 &log;
       nf_rexmit_in_bytes:  count  &default=0 &log;
       nf_rexmit_out_pkts:  count  &default=0 &log;
       nf_rexmit_out_bytes: count  &default=0 &log;
       nf_dur_in_ms:        double &optional &log;
       nf_dur_out_ms:       double &optional &log;
   };
   ```
   *(Cộng thêm các trường nội bộ không gắn `&log` trên `connection` hoặc `Conn::Info` như `nf_orig_first_ts`, `nf_orig_last_ts`, `nf_resp_first_ts`, `nf_resp_last_ts: time &optional` để tính thời lượng từng chiều).*

3. **Logic các Event cần hook trong Zeek:**
   * **Lưu ý cấu hình quan trọng:** Trong Zeek, `event new_packet(c: connection, p: pkt_hdr)` mặc định chỉ hoạt động nếu kết nối chưa bị skip hoặc không dùng bypass packet filter. Cần kiểm tra xem `new_packet` có kích hoạt cho cả TCP, UDP và ICMP hay không trên bản Zeek đang cài (test ngay bằng một file `.pcap` nhỏ với `zeek -r`).
   * **Trong `event new_packet(c: connection, p: pkt_hdr)`:**
     1. Kiểm tra `if ( ! c?$conn ) return;` (hoặc khởi tạo từ `Conn::set_conn` / `new_connection`). Lưu ý thời điểm `c$conn` được gán trong Zeek: `Conn::Info` thường được tạo khi kết nối kết thúc hoặc qua `Conn::set_conn(c, F)` — **đây là bẫy phổ biến nhất khi viết Zeek script!** Nếu lưu state trong `connection` record (`redef record connection += { ... }`) rồi mới copy sang `c$conn` trong `event connection_state_remove(c: connection)` (hoặc `Conn::log_conn` / priority phù hợp trước khi `Conn::log_conn` ghi log!), sẽ **tránh hoàn toàn lỗi `c$conn` chưa tồn tại lúc `new_packet` chạy**!
     2. Xác định độ dài gói IP và TTL (hỗ trợ cả IPv4 `p?$ip` và nếu cần IPv6 `p?$ip6`):
        * `pkt_len = p$ip$len`, `ttl = p$ip$ttl`, `src_ip = p$ip$src`.
        * Xác định chiều gói: `is_orig = (src_ip == c$id$orig_h)`.
     3. Cập nhật `min_ttl`, `max_ttl`, `min_pkt_len`, `max_pkt_len`.
     4. Cập nhật 5 bucket histogram theo `pkt_len`:
        * `<= 128` $\rightarrow$ `nf_hist_0_128`
        * `<= 256` $\rightarrow$ `nf_hist_128_256`
        * `<= 512` $\rightarrow$ `nf_hist_256_512`
        * `<= 1024` $\rightarrow$ `nf_hist_512_1024`
        * `> 1024` $\rightarrow$ `nf_hist_1024_1514`
     5. Cập nhật `first_ts` / `last_ts` riêng cho `orig` và `resp` dùng `network_time()`.
     6. Nếu `p?$tcp`:
        * Lấy `win = p$tcp$win`: cập nhật `win_max_in` (nếu `is_orig`) hoặc `win_max_out` (nếu `!is_orig`).
        * Lấy bitmask cờ TCP (`p$tcp$flags` nếu version Zeek hỗ trợ, hoặc dùng `event tcp_packet(c: connection, is_orig: bool, flags: string, ...)` chuyển ký tự `"F", "S", "R", "P", "A", "U", "E", "C"` thành bit `0x01, 0x02, 0x04, 0x08, 0x10, 0x20, 0x40, 0x80` bằng phép cộng/bitwise OR — **không nhầm `|=` trong Zeek script, kiểm tra toán tử bitwise OR của Zeek hoặc tự tính tổng flag duy nhất/dùng hàm built-in**!).
   * **Trong `event tcp_rexmit(c: connection, is_orig: bool, seq: count, len: count, data_in_gap: count, seq_in_gap: count)`:**
     * Nếu `is_orig`: cộng `1` vào `nf_rexmit_in_pkts`, cộng `len` vào `nf_rexmit_in_bytes`.
     * Nếu `!is_orig`: cộng `1` vào `nf_rexmit_out_pkts`, cộng `len` vào `nf_rexmit_out_bytes`.
   * **Trong `event connection_state_remove(c: connection)` (với priority cao hơn hook log mặc định của `base/protocols/conn`, hoặc gắn trong `Conn::log_conn` hook / `&priority=5`):**
     * Gán toàn bộ giá trị thống kê sang `c$conn$nf_*` và tính:
       * `nf_dur_in_ms = interval_to_double(orig_last_ts - orig_first_ts) * 1000.0` (mặc định `0.0` nếu chỉ có 0–1 gói).
       * `nf_dur_out_ms = interval_to_double(resp_last_ts - resp_first_ts) * 1000.0`.
     * **Cảnh báo kiểm tra thứ tự hook của Zeek:** Trên Zeek, `base/protocols/conn/main.zeek` ghi `Conn::write_log` trong `connection_state_remove` với priority mặc định (`0` hoặc `-5`). Phải kiểm tra thử log thật để chắc chắn việc copy sang `c$conn` chạy **trước** khi dòng `conn.log` được flush ra file! (Cách sạch nhất thường là `hook Conn::log_conn(rec: Conn::Info)` hoặc `event connection_state_remove(c: connection) &priority=10`).

---

### Phần B — Cập nhật `src/api/zeek_convert.py` (Tương thích ngược 100%)

Khi sửa `src/api/zeek_convert.py`, **BẮT BUỘC giữ tương thích ngược hoàn toàn** với:
* File `results/graduation/realtime/sample_conn.log`
* Các bộ fixture trong `data/lab/*_fixture01/conn.log`
* Toàn bộ unit tests hiện có (`pytest src -q` đang đạt `40 passed, 1 skipped` — không được làm gãy bất kỳ test nào).

Quy tắc cập nhật trong `convert_row(row, scaler_mean, aux)`:
1. **Đọc cột `nf_*` theo cơ chế "có thật dùng thật, thiếu thì fallback":**
   * Viết helper kiểm tra trường tồn tại và khác `"-"`, `""`, `None`:
     * `MIN_TTL`, `MAX_TTL`: ưu tiên `nf_min_ttl`, `nf_max_ttl` $\rightarrow$ fallback `scaler_mean["MIN_TTL"]`, `scaler_mean["MAX_TTL"]`.
     * `TCP_WIN_MAX_IN`, `TCP_WIN_MAX_OUT`: ưu tiên `nf_win_max_in`, `nf_win_max_out` $\rightarrow$ fallback `scaler_mean[...]`.
     * `SHORTEST_FLOW_PKT`, `MIN_IP_PKT_LEN`: ưu tiên `nf_min_pkt_len` $\rightarrow$ fallback `avg_pkt_len`.
     * `LONGEST_FLOW_PKT`, `MAX_IP_PKT_LEN`: ưu tiên `nf_max_pkt_len` $\rightarrow$ fallback `avg_pkt_len`.
     * 5 cột `NUM_PKTS_*_BYTES`: nếu cả 5 cột `nf_hist_*` có trong `row` và có tổng $> 0$ (hoặc trường tồn tại khác `"-"`) $\rightarrow$ dùng 5 giá trị thật; ngược lại fallback `_pkt_size_histogram(avg_pkt_len, total_pkts)`.
     * `TCP_FLAGS`, `CLIENT_TCP_FLAGS`, `SERVER_TCP_FLAGS`: ưu tiên `nf_tcp_flags`, `nf_client_tcp_flags`, `nf_server_tcp_flags` (khi `proto == 6`) $\rightarrow$ fallback `_parse_tcp_flags(history)`.
     * `RETRANSMITTED_IN/OUT_BYTES`, `RETRANSMITTED_IN/OUT_PKTS`: ưu tiên `nf_rexmit_*` $\rightarrow$ fallback `0`.
     * `DURATION_IN`, `DURATION_OUT`: ưu tiên `nf_dur_in_ms`, `nf_dur_out_ms` $\rightarrow$ fallback `duration_ms`.
2. **Xử lý `IN_BYTES` / `OUT_BYTES` (quan trọng):**
   * Trên `conn.log` thật từ Zeek, `orig_ip_bytes` và `resp_ip_bytes` khớp đúng định nghĩa NetFlow V2 (IP-level bytes) hơn `orig_bytes` / `resp_bytes` (chỉ có payload).
   * Kiểm tra `src/api/tests/test_zeek_convert.py` và `src/api/tests/test_phase04.py` trước khi đổi: nếu dùng `orig_ip_bytes` / `resp_ip_bytes` khi tồn tại (hoặc khi có cột `nf_*`), hãy kiểm tra cả `SRC_TO_DST_SECOND_BYTES`, `DST_TO_SRC_SECOND_BYTES`, `SRC_TO_DST_AVG_THROUGHPUT`, `DST_TO_SRC_AVG_THROUGHPUT` tính nhất quán trên cùng biến `in_bytes`, `out_bytes` này và cập nhật unit test rõ ràng nếu có test cũ kiểm tra con số payload cũ.
3. **Thứ tự 39 cột đầu ra:**
   * Giữ nguyên chính xác thứ tự `FEATURE_COLS` khớp `scaler.feature_names_in_` và `contract.json` (`feature_hash = ce1af85617538e08`).

---

## 4. Kế hoạch Kiểm thử & Nghiệm thu trên Ubuntu Monitor

Yêu cầu AI Agent trên Ubuntu Monitor thực hiện **đủ 5 bước kiểm tra sau** trước khi báo hoàn thành:

1. **Kiểm tra cú pháp & dry-run trên PCAP mẫu (không phá Zeek đang chạy):**
   * Chạy `zeek -C -r <file_pcap_test> /path/to/netflow_v2_fields.zeek` (hoặc trên tập nhỏ bắt từ `tcpdump -c 200 -w /tmp/test.pcap`) và đọc lại `conn.log` vừa sinh ra.
   * Xác minh dòng `#fields` có đủ 20 cột `nf_*` mới và các giá trị (`nf_min_ttl`, `nf_win_max_in`, `nf_hist_*`, `nf_tcp_flags`, `nf_dur_in_ms`...) có số liệu thật hợp lý (không bị toàn `-` hay `0` do sai hook priority).
2. **Deploy trên Zeek thật & theo dõi `zeekctl`:**
   * Chạy `sudo /opt/zeek/bin/zeekctl check` $\rightarrow$ `sudo /opt/zeek/bin/zeekctl deploy`.
   * Kiểm tra `/opt/zeek/logs/current/conn.log` live có xuất hiện các cột `nf_*`.
   * Kiểm tra `sudo /opt/zeek/bin/zeekctl netstats` khi chạy thử tải (đặc biệt kịch bản S3 UDP / S4 HTTP DoS) để xem tỷ lệ packet drop của Zeek có ở mức chấp nhận được hay không.
3. **Chạy toàn bộ Unit Tests Python:**
   * Bổ sung test trong `src/api/tests/test_zeek_convert.py` kiểm tra đọc dòng `conn.log` có cột `nf_*` thật VÀ dòng `conn.log` cũ không có cột `nf_*` (fallback).
   * Chạy `PYTHONPATH=src python -m pytest src -q -p no:cacheprovider` — yêu cầu 100% passed.
4. **Kiểm tra độ khớp phân phối đặc trưng (Sanity check):**
   * Lấy thử 1 cửa sổ traffic từ `conn.log` mới (đặc biệt **B0 benign** và **S1/S2/S4**) cho qua `convert_rows_to_dataframe()` và `apply_scale()`: kiểm tra các cột TTL, Window, Histogram, Flags, Retransmission không còn bị đứng yên một giá trị hằng số và nằm trong dải hợp lý (`z-score` không bị vọt quá bất thường trên traffic sạch B0).
5. **Chạy đánh giá thực nghiệm 5 kịch bản (Phase 05) để chốt số liệu live mới:**
   * Tắt `background_traffic_generator.py` nhiễu nếu cần tách từng kịch bản, chạy tuần tự **B0, S1 (`s1_ftp_bruteforce.sh`), S2 (`s2_ssh_bruteforce.sh`), S3 (`s3_udp_loic.sh`), S4 (`s4_http_dos_bounded.sh`)**, lưu `conn.log` + `manifest.json` thật của từng lần chạy và chạy `python src/lab/evaluate_run.py` để ghi nhận mức cải thiện thực tế về **False Positive (trên B0)** và **Accuracy / Precision / Recall / F1 / Confusion Matrix (trên S1–S4)**.

---

## 5. Lưu ý Trạng thái Git trước khi đồng bộ sang Ubuntu Monitor

* Tại thời điểm tạo tài liệu này (06/12/2026), repo trên máy Windows đã gỡ sạch các dấu conflict (`<<<<<<<`, `=======`, `>>>>>>>`) và chạy qua `pytest` (`40 passed, 1 skipped`), nhưng vẫn còn đang ở trạng thái chờ `git add -A && git commit` để kết thúc `MERGE_HEAD`.
* Trước khi pull code mới sang máy Ubuntu Monitor (hoặc ngược lại sau khi Ubuntu Monitor sửa code xong), cần đảm bảo commit sạch sẽ trên nhánh `main` để không bị đè conflict lại.
