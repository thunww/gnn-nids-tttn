# Báo cáo cập nhật tiến độ đồ án GNN-NIDS (05/12/2026)

**Đề tài:** Xây dựng hệ thống phát hiện xâm nhập mạng dựa trên mạng nơ-ron đồ thị (E-GraphSAGE)  
**Nhóm:** D22CQAT01-N — Trần Gia Thân (N22DCAT050), Trần Xuân Đông (N22DCAT018)  
**Bản trước:** [tiến độ 24/11/2026](TIEN_DO_DO_AN_20261124.md)  
**Trạng thái:** Phase 00–03 giữ nguyên kết quả đã chốt. Phase 04 đã chạy trên lab Zeek. Phase 05 mới có protocol, fixture và script; chưa có bảng điểm live có nhãn đối chứng. Phase 06 chưa viết báo cáo PDF.

Số liệu tập test dưới đây là số đã chốt ngày 24/11. Không train lại trọng số trong đợt này.

---

## 1. Trạng thái các phase

| Phase | Nội dung | Trạng thái 05/12 | Ghi chú |
|:---:|---|:---:|---|
| P00 | Khảo sát và chốt phạm vi | Hoàn thành | E-GraphSAGE, NetFlow v2 |
| P01 | ETL, nhãn, đồ thị | Hoàn thành | UNSW-NB15-v2 và CSE-CIC-IDS2018-v2 |
| P02 | Binary, baseline, multiclass | Hoàn thành | Checkpoint CSE-CIC là model triển khai |
| P03 | XAI | Hoàn thành | IG + GNNExplainer, gọi khi chọn một cảnh báo |
| P04 | Pipeline gần thời gian thực và dashboard | Đang chạy trên lab | Xem mục 3. Báo cáo phase: `results/graduation/phase_reports/phase_04.md` |
| P05 | Bốn kịch bản trên mạng ảo | Chưa đủ bằng chứng live | S3 vẫn là quét cổng, model không có lớp này |
| P06 | Báo cáo và slide | Chưa bắt đầu | |

---

## 2. Kết quả ngoại tuyến đã chốt (không đổi)

Tập test, model E-GraphSAGE, seed 42. Nguồn: bản tiến độ 24/11 và `test_metrics.json` trong bundle CSE-CIC.

| Bài toán | Accuracy | Precision-macro | Recall-macro | F1-macro | Chỉ số thêm |
|---|---:|---:|---:|---:|---|
| Binary, NF-UNSW-NB15-v2 | 99,41% | 96,59% | 99,23% | 0,9787 | AUC-ROC 0,9988 |
| Binary, NF-CSE-CIC-IDS2018-v2 | 99,50% | 99,69% | 97,95% | 0,9880 | AUC-ROC 0,9895 |
| Multiclass, NF-UNSW-NB15-v2 | 97,47% | — | — | 0,4529 (val) | — |
| Multiclass, NF-CSE-CIC-IDS2018-v2 | 99,42% | 89,32% | 71,71% | 0,7443 | MCC 0,9734 |

Lớp mạnh trên tập test CSE-CIC, dùng cho demo có tên lớp: Benign, FTP-BruteForce, SSH-Bruteforce, DoS Hulk, DoS SlowHTTPTest, DDoS HOIC, LOIC-HTTP, LOIC-UDP. F1-macro 0,744 bị kéo xuống bởi các lớp web yếu (SQL injection, XSS, brute-force web) và Infiltration. Checkpoint **không có lớp PortScan / Recon**.

Hai baseline học máy (RF, XGBoost) thuộc Phase 02, không train lại trong đợt lab.

---

## 3. Việc đã làm trên pipeline live và dashboard

Lab: attacker `192.168.207.194`, victim `192.168.207.199`, monitor `192.168.207.200`, Zeek `conn.log`, dashboard cổng 8000.

Luồng xử lý: Zeek `conn.log` → cửa sổ 2000 flow, chồng 50% → 39 cột NetFlow v2 → StandardScaler → E-GraphSAGE multiclass. `NIDS_ALLOW_PARTIAL` tắt, nên cửa sổ đầu tiên chỉ xuất hiện khi đủ 2000 flow. Mỗi nút đồ thị là một cặp IP:cổng.

Đã chỉnh trong mã:

| Việc | Kết quả |
|---|---|
| Map dịch vụ Zeek sang `L7_PROTO` | SSH 92, FTP 1, HTTP 7, TLS 91, DNS 5. Có `ssh.log` thì flow SSH vẫn được gán 92 kể cả khi `service` trống. Cổng một mình không bị coi là SSH. |
| Lọc cảnh báo lab | Chỉ giữ cảnh báo có đích là victim. Bỏ cổng 53. FTP chỉ cổng 21, SSH chỉ 22, lớp web/DoS HTTP chỉ 80 hoặc 8080, LOIC-UDP chỉ khi giao thức là UDP. |
| Hàng đợi cảnh báo | Bỏ trần 500. Đếm đúng số cảnh báo duy nhất của phiên hiện tại. Phân trang 12 dòng, tìm theo nguồn/đích/lớp, sắp xếp đủ cột. Thời điểm dạng `dd/MM/yyyy HH:mm:ss`. Khởi động lại tiến trình không nạp nhật ký cũ. |
| Đồ thị | Kéo, zoom, vừa khung, chú thích màu, toàn màn hình. Nút điều khiển nền trắng để nhìn thấy trên khung đồ thị đen, cả giao diện sáng và tối. |
| Giao diện | Hai chế độ nền Sáng / Tối, lưu trên trình duyệt. |
| Traffic nền | `scripts/background_traffic_generator.py` không còn dò 22, 53, 80, 443, 3306, 8080. |
| S4 | `scripts/lab/s4_http_dos_bounded.sh` gọi POST nhiều đoạn tới cổng 80, không dùng `ab`. `ab` tạo GET rất ngắn, gần HTTP lành, model gán Benign. |

Giới hạn đặc trưng còn lại: TTL, cửa sổ TCP, histogram kích thước gói và số lần truyền lại không có trong `conn.log`. Các cột đó vẫn lấy trung bình scaler hoặc 0. Vector live chưa trùng hoàn toàn vector NetFlow lúc học.

Snapshot giải thích chỉ giữ khoảng 64 cửa sổ gần nhất. Cảnh báo cũ hơn trong phiên vẫn xem được trong bảng, nhưng bấm giải thích có thể không còn đồ thị cửa sổ đó.

---

## 4. Quan sát khi chạy lab (chưa phải điểm chính thức)

Đây là quan sát lúc vận hành, không thay bảng Accuracy/F1 của tập test và chưa có manifest nhãn đối chứng.

| Việc đã thấy | Nguyên nhân đã xác định |
|---|---|
| Dashboard không có flow sau khi reboot | Zeek không chạy, `conn.log` đứng, card mạng không promiscuous. |
| Báo FTP-BruteForce / SlowHTTPTest cho DNS ra 8.8.8.8 và 1.1.1.1 | Handshake TCP thất bại, ngắn, 0 byte. Model không nhận cổng làm đặc trưng. Bộ lọc lab đã loại các cảnh báo này khỏi hàng đợi. |
| SSH bị gán SlowHTTPTest, sau khi sửa L7 thì cửa sổ trộn bị gán Bot | Probe nền và phiên SSH đi vào cùng nút cổng 22. Trung bình đặc trưng của nút kéo cả cụm về một lớp. |
| `ab` bắn HTTP mà bảng gần nhất toàn Benign | Flow khoảng 10 ms, ít gói, ít byte chiều đi, giống GET lành, không giống Hulk. |
| Số cảnh báo đứng ở 500 | Danh sách trong RAM bị cắt 500 phần tử. Đã bỏ trần này. |

Điều kiện để một kịch bản có cơ hội đúng lớp: tắt script traffic nền, chỉ bắn một loại, chờ đủ 2000 flow của loại đó. Kali phải chạy bản script trong repo (`scripts/lab/`), không phải bản cũ còn nằm ở `~/Desktop/lab` nếu chưa copy lại.

---

## 5. Đối chiếu yêu cầu đồ án

| Yêu cầu | Đến 05/12 |
|---|---|
| Mạng ảo sinh lưu lượng và tấn công | Có topology 3 máy và script B0, S1, S2, S3 (UDP cổng 80), S4. |
| Cùng lược đồ đặc trưng lúc học và lúc phát hiện | Chưa xong. Đã khớp dịch vụ tầng ứng dụng cho SSH/FTP/HTTP/DNS. TTL, TCP window, histogram, retransmission vẫn là giá trị điền. |
| Tiền xử lý, khử trùng, chuẩn hóa NetFlow v2 | Xong trên NF-CSE-CIC-IDS2018-v2 và NF-UNSW-NB15-v2. |
| Baseline, GNN nhị phân, rồi đa lớp | Xong ở Phase 02. |
| Bắt gói, cửa sổ trượt, đồ thị, model đã học | Xong và đang chạy. Cửa sổ chuẩn 2000 flow. |
| Dashboard cảnh báo và đồ thị liên quan | Xong, kèm phân trang, tìm kiếm, sắp xếp, sáng/tối, toàn màn hình. |
| Tối thiểu 4 kịch bản tấn công trên hạ tầng ảo, có nhãn | Script đã có đủ bốn kiểu có lớp trong model. Chưa đạt phần chứng cứ: thiếu hồ sơ live có ground truth. |
| Accuracy, Precision, Recall, F1, ma trận nhầm lẫn | Có trên tập test. Chưa có bảng tương đương cho từng lần chạy lab. |

S3 đã là flood UDP có giới hạn, lớp kỳ vọng `DDOS attack-LOIC-UDP` (UDP, cổng đích 80, 36 gói và khoảng 4212 byte một chiều). Lệnh: `bash scripts/lab/s3_udp_loic.sh`. Không dùng XSS, SQL injection hay brute-force web cho demo vì đó là các lớp kéo F1-macro.

---

## 6. Việc còn lại

1. Chạy B0, S1, S2, S3 và S4, mỗi lần tắt traffic nền, lưu `conn.log`, manifest và `evaluate_run.py`. S3 là `scripts/lab/s3_udp_loic.sh`.
2. Ghi rõ trong báo cáo: F1 tập test và kết quả live là hai phép đo khác nhau.
3. Phase 06: báo cáo PDF và slide. Không cần thêm kiến trúc mạng.

## Cập nhật 06/12/2026

Bảng ở mục 2 ghi UNSW multiclass F1 0,4529 và Accuracy 97,47%: đó là số **val**. Số **test** là F1 0,4688, Accuracy 97,49%. Đối chiếu đầy đủ với artifact trên Drive, so sánh GNN với baseline và danh sách việc còn thiếu: [TIEN_DO_DO_AN_20261206.md](TIEN_DO_DO_AN_20261206.md).
