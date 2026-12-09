# Báo cáo tiến độ và bằng chứng đồ án GNN-NIDS (06/12/2026)

**Đề tài:** Xây dựng hệ thống phát hiện xâm nhập mạng dựa trên mạng nơ-ron đồ thị (E-GraphSAGE)  
**Nhóm:** D22CQAT01-N — Trần Gia Thân (N22DCAT050), Trần Xuân Đông (N22DCAT018)  
**Bản trước:** [tiến độ 05/12/2026](TIEN_DO_DO_AN_20261205.md) (lab và dashboard), [24/11/2026](TIEN_DO_DO_AN_20261124.md) (số liệu offline).

> **Cập nhật 08/12/2026:** sau khi nhóm bổ sung kết quả live, ablation, đồng bộ Zeek và soak 60 phút, các mục 1, 7, 9 và 11 bên dưới (viết ngày 06/12) đã **lỗi thời**. Trạng thái hiện tại nằm ở **mục 12** cuối tài liệu và trong [TIEN_DO_DO_AN_20261207.md](TIEN_DO_DO_AN_20261207.md).

Tài liệu này **tổng hợp và đối chiếu** các số liệu offline với artifact thật trên Google Drive, đọc trực tiếp ngày 06/12/2026. Không train lại, không đổi số đã chốt, chỉ bổ sung phần còn thiếu và hiệu chỉnh những chỗ ghi lệch ở bản trước.

**Phạm vi kiểm chứng:** đã đọc `config.json`, `history.csv`, `test_metrics.json`, `audit_etl.json`, `baseline_metrics_*.json` và danh sách file trên Drive. **Chưa** tải `best_bundle.pt`, `test_predictions.parquet` hay các ma trận nhầm lẫn để chạy lại.

---

## 1. Trạng thái các phase (06/12/2026)

| Phase | Nội dung | Trạng thái | Ghi chú |
|:---:|---|:---:|---|
| P00 | Khảo sát, chốt phạm vi | Hoàn thành | Colab và máy lab bỏ qua ở thời điểm khảo sát |
| P01 | ETL, nhãn, đồ thị | Hoàn thành, 2/2 bộ | Số liệu đầy đủ ở mục 3 |
| P02 | Binary và multiclass | Hoàn thành, 2/2 bộ, **1 seed** | GNN train đủ shard. Baseline CSE-CIC chỉ train 1 triệu flow |
| P03 | Giải thích GNN | Hoàn thành | 24 case trên CSE-CIC multiclass |
| P04 | Pipeline gần thời gian thực, dashboard | Hoàn thành mã, đã chạy lab | Soak 60 phút chưa có |
| P05 | Bốn kịch bản trên mạng ảo | **Chưa đủ bằng chứng live** | Mới có script, protocol, fixture tổng hợp |
| P06 | Báo cáo PDF, slide | **Chưa bắt đầu** | |

---

## 2. Vị trí artifact trên Google Drive

| Thư mục | Nội dung |
|---|---|
| [`processed_v2`](https://drive.google.com/drive/folders/1MPVbKpKT_lY4HYA6DYM8-utNnT9w9UuB) | Dữ liệu đã xử lý cho từng bộ: `flows.parquet`, `raw_test.parquet`, `scaler.joblib`, `upper_bound.joblib`, `contract.json`, `audit_etl.json`, `class_support_*.csv`, `novel_flow_ids.parquet`, `graphs/`, `models/` (baseline RF/XGBoost) |
| [`runs`](https://drive.google.com/drive/folders/1ShQrBOp5uErr-EtK5shHX73NYCnFycvf) | Checkpoint GNN theo `<bộ>/<task>/graphsage_cb_seed42/`: `best_bundle.pt`, `last.pt`, `config.json`, `history.csv`, `val_*`, `test_metrics.json`, `test_confusion_*.csv`, `test_predictions.parquet` |

Đồ thị CSE-CIC chỉ dựng cho **multiclass** (77 file: 52 shard train, 12 val, 12 test và `meta.json`, khoảng 15,9 GB). Bài toán binary dùng lại đồ thị này và gộp mọi lớp khác Benign thành Attack lúc nạp.

---

## 3. Dữ liệu (Phase 01)

### 3.1 NF-CSE-CIC-IDS2018-v2 (bộ chính)

| Mục | Giá trị |
|---|---:|
| Dòng raw | 18.893.708 |
| Loại trùng / thiếu | 558 / 0 |
| Flow bỏ ở ranh giới split (purge gap) | 4.000 |
| Train / val / test (flow) | 13.225.205 / 2.833.972 / 2.829.973 |
| Giao `flow_id` giữa các tập | 0 |
| Lớp vắng ở train, val hay test | **Không có** (15/15 lớp ở cả ba tập) |
| Giá trị vượt giới hạn float32 (bão hòa) | 250 ở `SRC_TO_DST_SECOND_BYTES`, 5 ở `DST_TO_SRC_SECOND_BYTES` |
| Flow val/test có vector đặc trưng trùng một flow train | 55,8% (val), 55,8% (test) |
| Flow val/test có cặp IP nguồn–đích đã thấy ở train | 92,9% |
| Flow "mới" (vector không có ở train) | 1.252.979 (val), 1.251.426 (test) |

Các số này đọc từ `audit_etl.json` trên Drive và khớp với bảng bạn đã chụp từ Colab.

**Số flow mỗi lớp (multiclass, train / val / test):**

| Lớp | Train | Val | Test |
|---|---:|---:|---:|
| Benign | 11.644.786 | 2.495.005 | 2.492.247 |
| Bot | 100.342 | 21.252 | 21.476 |
| Brute Force -Web | 1.541 | 322 | 280 |
| Brute Force -XSS | 653 | 141 | 132 |
| DDOS attack-HOIC | 756.161 | 162.727 | 161.749 |
| DDOS attack-LOIC-UDP | 1.453 | 334 | 325 |
| DDoS attacks-LOIC-HTTP | 215.260 | 46.010 | 45.957 |
| DoS attacks-GoldenEye | 19.437 | 4.122 | 4.155 |
| DoS attacks-Hulk | 302.913 | 64.946 | 64.702 |
| DoS attacks-SlowHTTPTest | 9.891 | 2.147 | 2.075 |
| DoS attacks-Slowloris | 6.652 | 1.402 | 1.456 |
| FTP-BruteForce | 18.215 | 3.884 | 3.828 |
| Infilteration | 80.901 | 17.442 | 17.438 |
| SQL Injection | 292 | 70 | 70 |
| SSH-Bruteforce | 66.708 | 14.168 | 14.083 |

Benign chiếm khoảng 88% train. Các lớp hiếm nhất (SQL Injection, Brute Force -XSS, Brute Force -Web) có support test 70 đến 280 flow, nên F1 của chúng dao động mạnh và phải ghi kèm support.

### 3.2 NF-UNSW-NB15-v2 (bộ kiểm chứng thứ hai)

Raw 2.390.275 dòng, không trùng, không thiếu. Train / val / test: 1.673.192 / 358.541 / 357.542 flow. Mười lớp có mặt ở cả ba tập. Chỉ khoảng 7,6% flow val (27.147) và 7,1% flow test (25.396) là "mới"; hơn 92% còn lại có vector trùng một flow train. Kết quả F1 cao trên UNSW phần lớn đến từ việc nhận lại flow đã thấy.

---

## 4. Kết quả GNN (Phase 02)

Mọi run: E-GraphSAGE 2 lớp, dropout 0,4, loss Class-Balanced (β = 0,999), batch 32, seed 42, GPU T4, **train đủ toàn bộ shard train**. Dừng sớm theo patience 15 (epoch dừng = epoch tốt nhất + 15). Chọn checkpoint theo F1-macro trên val. Nguồn: `config.json`, `history.csv`, `test_metrics.json` trên Drive.

| Bộ | Task | Hidden | Shard train dùng | Epoch chạy / tốt nhất | F1 val tốt nhất | **F1 test** | Accuracy test |
|---|---|---:|---:|---|---:|---:|---:|
| CSE-CIC | binary | 128 | 52/52 | 64 / 49 | 0,9880 | **0,9880** | 99,50% |
| CSE-CIC | multiclass (15) | 128 | 52/52 | 22 / 7 | 0,7481 | **0,7443** | 99,42% |
| UNSW | binary | 32 | 27/27 | 49 / 34 | 0,9781 | **0,9787** | 99,41% |
| UNSW | multiclass (10) | 32 | 27/27 | 59 / 44 | 0,4529 | **0,4688** | 97,49% |

Thời gian train ước tính từ mốc thời gian file trên Drive: CSE-CIC multiclass khoảng 32 phút, CSE-CIC binary khoảng 80 phút, UNSW multiclass khoảng 7 phút, UNSW binary khoảng 5 phút.

**Số đầy đủ trên tập test:**

| Bộ / task | Precision-macro | Recall-macro | F1-macro | MCC | AUC-ROC | F1 trên flow mới |
|---|---:|---:|---:|---:|---:|---:|
| CSE-CIC binary | 99,69% | 97,95% | 0,9880 | 0,9763 | 0,9895 | 0,9539 |
| CSE-CIC multiclass | 89,32% | 71,71% | 0,7443 | 0,9734 | 0,9790 | 0,6541 |
| UNSW binary | 96,59% | 99,23% | 0,9787 | 0,9579 | 0,9988 | 0,9386 |
| UNSW multiclass | 50,20% | 49,50% | 0,4688 | 0,8252 | 0,9938 | 0,3392 |

Đánh giá theo **flow duy nhất**: flow nằm trong hai cửa sổ chồng lấp thì lấy trung bình xác suất. Vì vậy tập test của GNN có 2.829.000 flow (CSE-CIC) và 357.500 flow (UNSW), ít hơn tập đầy đủ 973 và 42 flow do cửa sổ cuối không đủ.

**Giới hạn:** chỉ một seed (42), nên không có độ lệch chuẩn giữa các lần chạy. Kế hoạch ban đầu là ba seed.

---

## 5. So sánh với baseline (CSE-CIC, tập test)

Baseline RF và XGBoost cho CSE-CIC **chỉ train trên 1.000.000 flow** (khoảng 7,6% của 13.225.205 flow train; `subsampled: true` trong `baseline_metrics_test.json`) và đánh giá trên 2.829.973 flow test. GNN train trên toàn bộ.

| Bài toán | Chỉ số | Random Forest | XGBoost | E-GraphSAGE |
|---|---|---:|---:|---:|
| Binary | F1-macro | 0,9849 | **0,9897** | 0,9880 |
| Binary | Accuracy | 99,37% | **99,57%** | 99,50% |
| Binary | F1 trên flow mới | 0,9356 | **0,9545** | 0,9539 |
| Multiclass | F1-macro | 0,7555 | **0,7914** | 0,7443 |
| Multiclass | Accuracy | 98,93% | **99,56%** | 99,42% |
| Multiclass | Precision-macro | 76,08% | **89,92%** | 89,32% |
| Multiclass | Recall-macro | **77,29%** | 76,79% | 71,71% |
| Multiclass | F1 trên flow mới | **0,8263** | 0,7698 | 0,6541 |

**Kết luận trung thực:** E-GraphSAGE xấp xỉ XGBoost ở bài toán nhị phân, nhưng **thấp hơn cả hai baseline ở bài toán đa lớp**, và kém rõ hơn trên flow mới. Kết quả này không ủng hộ giả thuyết "ngữ cảnh đồ thị giúp tổng quát hóa tốt hơn" trên CSE-CIC. Kế hoạch ban đầu đã nêu không đặt điều kiện GNN phải thắng baseline, nên đây là một phát hiện cần phân tích chứ không phải thất bại.

### 5.1 F1 từng lớp, CSE-CIC multiclass (test)

| Lớp | Support | RF | XGBoost | GNN |
|---|---:|---:|---:|---:|
| Benign | 2.492.247 | 0,9959 | 0,9976 | 0,9971 |
| Bot | 21.476 | 0,9999 | 0,9999 | 1,0000 |
| Brute Force -Web | 280 | 0,016 | 0,195 | 0,028 |
| Brute Force -XSS | 132 | 0,012 | 0,229 | 0,176 |
| DDOS attack-HOIC | 161.749 | 0,969 | 0,9987 | 0,9987 |
| DDOS attack-LOIC-UDP | 325 | 0,965 | 0,970 | 1,000 |
| DDoS attacks-LOIC-HTTP | 45.957 | 0,9997 | 0,9998 | 0,9958 |
| DoS attacks-GoldenEye | 4.155 | 1,000 | 0,9992 | 0,849 |
| DoS attacks-Hulk | 64.702 | 0,9999 | 1,000 | 0,9905 |
| DoS attacks-SlowHTTPTest | 2.075 | 0,9995 | 1,000 | 0,9952 |
| DoS attacks-Slowloris | 1.456 | 0,9997 | 0,9986 | 0,824 |
| FTP-BruteForce | 3.828 | 1,000 | 0,9992 | 0,9988 |
| Infilteration | 17.438 | 0,370 | 0,483 | 0,312 |
| SQL Injection | 70 | 0,007 | 0,000 | 0,000 |
| SSH-Bruteforce | 14.083 | 0,9997 | 0,9998 | 0,9983 |

Cả ba mô hình đều **không phát hiện được** SQL Injection, Brute Force -Web, Brute Force -XSS và rất yếu ở Infilteration. Đây là các lớp kéo F1-macro xuống còn khoảng 0,75 đến 0,79. GNN còn yếu hơn baseline ở DoS GoldenEye và Slowloris (recall 75,6% và 70,3%).

### 5.2 UNSW (đối chiếu trên tập val, vì baseline UNSW chỉ có số val)

Baseline UNSW train trên **toàn bộ** 1.673.192 flow, chỉ có `baseline_metrics_val.json`, không có số test.

| Task | RF | XGBoost | GNN (val) |
|---|---:|---:|---:|
| Binary, F1-macro | 0,9839 | 0,9853 | 0,9781 |
| Multiclass, F1-macro | **0,6716** | 0,6082 | 0,4529 |
| Multiclass, F1 trên flow mới | **0,5448** | 0,5040 | không có |

Ở UNSW multiclass, GNN thấp hơn hẳn cả hai baseline. GNN gần như không nhận ra DoS (F1 0,001 trên test) và Shellcode (0,00), còn Backdoor 0,17, Worms 0,21, Analysis 0,23. Những lớp này tương tự về hành vi với Exploits nên bị nhầm.

---

## 6. Giải thích GNN (Phase 03)

Giữ nguyên báo cáo [phase_03.md](../../results/graduation/phase_reports/phase_03.md). Đối chiếu với `run_meta.json`: GNNExplainer chạy **40 epoch** (báo cáo ghi 30), p50 khoảng 1,52 giây (cấu trúc) và 1,00 giây (IG), 24 case, top-k = 10, IG 32 bước.

- Necessity trung bình: 1,96 (top-k của GNNExplainer) so với 0,061 (ngẫu nhiên cùng k), nên mask cấu trúc có tín hiệu.
- **Giá trị trung bình che phân bố:** trong `fidelity_table.csv` có case necessity bằng 0 (ví dụ flow 16860433) và có case sufficiency âm lớn (khoảng −22). Báo cáo nên trình bày phân bố, không chỉ trung bình.
- Chỉ giải thích CSE-CIC multiclass. Chưa chạy trên UNSW hay binary.

---

## 7. Pipeline gần thời gian thực và lab (Phase 04–05)

Giữ nguyên [bản tiến độ 05/12](TIEN_DO_DO_AN_20261205.md). Tóm tắt những điều phải nêu trong báo cáo:

- Luồng: Zeek `conn.log` → cửa sổ 2.000 flow (chồng 50%) → 39 cột NetFlow v2 → scaler → E-GraphSAGE multiclass → dashboard, XAI theo yêu cầu.
- Smoke 04/12: replay 80 flow, `window_size=32`, 21 cửa sổ, `error_count=0`, độ trễ xử lý p50 khoảng 26 ms (CPU, cửa sổ nhỏ). **Không phải** độ trễ phát hiện từ lúc tấn công.
- Đặc trưng Zeek thiếu TTL, TCP window, histogram kích thước gói, retransmission: điền trung bình scaler hoặc 0. **Vector live chưa trùng hoàn toàn vector lúc học.**
- Quan sát lab (chưa có nhãn đối chứng): SSH bị gán SlowHTTPTest hoặc Bot khi lẫn traffic nền, `ab` bị gán Benign, cảnh báo DNS giả. Đã xử lý bằng bộ lọc cảnh báo lab, script POST nhiều đoạn thay `ab`, tắt traffic nền khi bắn kịch bản.
- Hồ sơ trong `results/graduation/lab/` là **fixture tổng hợp** (`mode=zeek_replay`). B0 có 160 báo động nhầm trên 160 flow, S1–S4 mỗi kịch bản TP 80, FP 80. Không được dùng làm kết quả phát hiện.
- S3 đã đổi từ quét cổng sang UDP flood vì model không có lớp Reconnaissance.

---

## 8. Hiệu chỉnh so với các bản trước

| Bản | Chỗ ghi lệch | Giá trị đúng |
|---|---|---|
| `phase_02.md`, `TIEN_DO` 20/11, 24/11, 05/12 | UNSW multiclass: F1 0,4529 và Accuracy 97,47% là số **val** | Test: F1 **0,4688**, Accuracy **97,49%** |
| `phase_02.md` | XGBoost UNSW multiclass F1 0,6078 (Accuracy 98,05%) | **0,6082** (Accuracy 98,04%) theo `baseline_metrics_val.json` trên Drive |
| `phase_02.md` | "Đạt 23/23 unit tests trong `test_train_gnn_v2.py`" | File này có 7 test. 23 là tổng toàn bộ bộ test lúc đó |
| `phase_02.md` | "F1 0,4529 tương đương RF trên flow mới (0,4600)" | So sánh lệch tập. Cùng tập val: GNN 0,4529 thấp hơn RF 0,6716 và XGBoost 0,6082 |
| `phase_03.md` | 30 epoch GNNExplainer, p50 1,44 s / 1,37 s | 40 epoch, p50 1,52 s / 1,00 s theo `run_meta.json` |
| `TIEN_DO` 24/11 | "F1-macro tăng từ 45,3% lên 74,4%" | So sánh giữa 10 và 15 lớp, và giữa val với test. Không phải cải thiện của cùng một bài toán |
| `TIEN_DO` 24/11 | "Mô hình sẵn sàng vượt qua kiểm thử thực tế ở Phase 05" | Bị bản 05/12 phủ nhận: quan sát lab cho thấy nhầm lớp khi lẫn traffic nền |
| `phase_01.md`, `phase_01_du_lieu_va_do_thi.md` | "CSE-CIC chưa chạy" | CSE-CIC đã chạy đầy đủ (24/11), mục 3.1 |
| `phase_02_huan_luyen_da_lop_colab.md` | "Chưa train đầy đủ" | Đã train đủ, mục 4 |
| `phase_05.md` | Dòng giữ chỗ `python src/lab/tests/... # 2 passed` | Lệnh thật: `python -m pytest src/lab/tests` |

---

## 9. Còn thiếu (theo thứ tự ưu tiên)

1. **Kết quả live có nhãn đối chứng** cho B0, S1–S4 (Phase 05): tắt traffic nền, lưu `conn.log`, manifest, chạy `src/lab/evaluate_run.py`, lập bảng TP/FP/FN từng kịch bản và độ trễ đến cảnh báo đầu tiên. Yêu cầu cốt lõi của đề (tối thiểu 4 kịch bản) chưa có bằng chứng.
2. **Báo cáo PDF và slide** (Phase 06). Dàn ý đề xuất đã có trong [phase_06](phase_06_danh_gia_va_bao_cao.md).
3. **Ablation** (Phase 02 mục 10, RQ2): chưa có. Cần so E-GraphSAGE với MLP chỉ dùng đặc trưng cạnh để trả lời ngữ cảnh đồ thị đóng góp bao nhiêu.
4. **Baseline đầy đủ cho CSE-CIC**: hiện chỉ 1 triệu flow. XGBoost trên toàn bộ khả thi; RF nặng hơn nhiều.
5. **Baseline UNSW trên tập test**: hiện chỉ có số val.
6. **Nhiều seed** (3 seed) hoặc ghi rõ single-run.
7. **Thống nhất đặc trưng offline/online** (yêu cầu của đề): vector Zeek còn điền giá trị mặc định.
8. **Soak test 60 phút**, chỉ số độ trễ p50/p95 theo từng giai đoạn và thông lượng. Mới có smoke 80 flow.
9. **Hiệu chỉnh tài liệu** theo mục 8 (các bản cũ giữ nguyên, chỉ thêm ghi chú).
10. **Mã nguồn:** một test của Phase 04 đang fail (`test_keep_lab_alert_drops_dns_and_port_mismatch`) sau các chỉnh sửa lọc cảnh báo ngày 05/12; `captum` có trong `requirements.txt` nhưng test XAI cần môi trường đã cài.

---

## 10. Gợi ý dùng cho báo cáo

| Chương (dàn ý Phase 06) | Dựa vào |
|---|---|
| Mở đầu, phạm vi, kế thừa thực tập | [docs/README.md](../README.md) (khớp PDF thực tập) và mục "Phạm vi" của [README đồ án](README.md) |
| Chương 2: dữ liệu, nhãn, mô hình | Mục 3 và 4 tài liệu này, [quy ước dữ liệu](quy_uoc_du_lieu.md), [phase_01](../../results/graduation/phase_reports/phase_01.md), [phase_02](../../results/graduation/phase_reports/phase_02.md) |
| Chương 3: kiến trúc hệ thống | [src/README.md](../../src/README.md), [phase_04](../../results/graduation/phase_reports/phase_04.md), [HUONG_DAN_DEMO_HOI_DONG](HUONG_DAN_DEMO_HOI_DONG.md) |
| Chương 4: kết quả | Mục 4 đến 7 tài liệu này; XAI trong [phase_03](../../results/graduation/phase_reports/phase_03.md) |
| Giới hạn, threats to validity | Mục 5 (GNN không vượt baseline), mục 7 (đặc trưng Zeek, fixture, kịch bản S3), mục 3.2 (UNSW trùng lặp), mục 4 (một seed) |

**Phải nói thẳng trong báo cáo:** (1) F1 trên tập test và kết quả live là hai phép đo khác nhau; (2) GNN không vượt baseline ở đa lớp; (3) baseline CSE-CIC chỉ train 1 triệu flow; (4) UNSW có 92% flow trùng vector với train nên F1 cao phần lớn do nhớ lại; (5) số liệu thực tập trong PDF dùng protocol cũ nên không so trực tiếp được với số của đồ án.

---

## 11. Việc còn lại và thông tin cần cung cấp (ghi nhận 06/12/2026)

Báo cáo PDF do nhóm tự viết; slide bảo vệ chưa làm (nhóm quyết định sau). Các mục dưới đây là phần thực nghiệm còn thiếu. Cột "Gửi lại" là thứ cần đưa để cập nhật số liệu vào tài liệu.

| # | Việc còn thiếu | Cách làm | Gửi lại | Trạng thái |
|---|---|---|---|---|
| 1 | **Kết quả live có nhãn cho B0, S1–S4** (yêu cầu cốt lõi của đề) | Trên máy lab, theo [scripts/lab/README.md](../../scripts/lab/README.md): bật Zeek, **tắt** traffic nền, ghi epoch bắt đầu/kết thúc, chạy script từng kịch bản, copy `conn.log` vào `data/lab/<capture_id>/`, điền `manifest.json`, chạy `python src/lab/evaluate_run.py --capture-dir data/lab/<capture_id>`. Nên lặp 1 đến 3 lần mỗi kịch bản | `metrics.json` và `manifest.json` của từng phiên; ảnh dashboard nếu có | Chưa làm |
| 2 | **Ablation**: E-GraphSAGE so với MLP chỉ dùng đặc trưng cạnh (RQ2) | Cần viết thêm mã (cùng split và loss), chạy trên Colab GPU | `test_metrics.json` của run ablation | Chưa làm, chờ viết mã |
| 3 | **Baseline CSE-CIC đầy đủ** (hiện 1 triệu flow, 7,6% train) | `train_baseline_v2.py` bỏ `--max-train-rows`, chạy XGBoost trước vì RF rất nặng | `baseline_metrics_test.json` hoặc vị trí trên Drive | Chưa làm |
| 4 | **Baseline UNSW trên tập test** (hiện chỉ có val) | `train_baseline_v2.py --eval-test` cho UNSW | `baseline_metrics_test.json` | Chưa làm |
| 5 | **Nhiều seed** (hiện 1 seed) | Notebook 03 với `SEED` 43 và 44, cùng `TASK` và `LOSS`, rồi `--eval-test` cho từng seed | Thư mục `graphsage_cb_seed43/`, `seed44/` trên Drive | Chưa làm |
| 6 | **Thống nhất đặc trưng Zeek và NetFlow** (TTL, TCP window, histogram gói, retransmission đang điền mặc định) | Thu một PCAP nhỏ, đưa cùng traffic qua Zeek và một exporter NetFlow (ví dụ NFStream), so từng cột. Nếu không đủ thời gian: ghi rõ là giới hạn trong báo cáo | Hai bảng flow và PCAP (hoặc checksum) | Chưa làm |
| 7 | **Soak 60 phút, độ trễ p50/p95 theo giai đoạn, thông lượng** (hiện chỉ smoke 80 flow) | Chạy dashboard replay hoặc live liên tục 60 phút, cố ý xoay file log và khởi động lại một lần, mở `/health` đầu, giữa, cuối phiên | Nội dung `/health` ba thời điểm; RAM, CPU nếu đo được | Chưa làm |
| 8 | **Sửa test đang fail** `test_keep_lab_alert_drops_dns_and_port_mismatch` (Phase 04) | Cập nhật test theo bộ lọc cảnh báo ngày 05/12 | — | Chưa làm |
| 9 | **Dọn repo**: hai notebook và `run_graph_builder_v2.py` chưa commit; hai thư mục audit Phase 00 trùng lặp; file `cursor_nh_gi_n.md` ở gốc repo bị commit nhầm; file PDF thực tập chưa quyết có đưa vào repo | — | — | Chưa làm |
| 10 | **Báo cáo PDF** | Nhóm tự viết (dàn ý ở mục 10 và [phase_06](phase_06_danh_gia_va_bao_cao.md)) | — | Nhóm đang làm |
| 11 | **Slide bảo vệ** | Chưa làm, nhóm quyết định sau | — | Hoãn |

**Thứ tự ưu tiên nếu thời gian ít:** mục 1 (bắt buộc theo đề), rồi mục 3 và 4 (dễ chạy nhất), mục 2 và 5, còn lại ghi rõ là giới hạn trong báo cáo. Mục 6 và 7 là hạn chế đã biết, có thể trình bày trung thực thay vì làm.

Khi có số liệu từ các mục trên, cập nhật bằng cách **thêm mục có ngày** vào tài liệu này và báo cáo phase tương ứng, không sửa nội dung cũ.

---

## 12. Cập nhật 08/12/2026 — đối chiếu với kết quả mới của nhóm

Các mục dưới đây thay cho trạng thái ở mục 1, 7, 9 và 11 (ngày 06/12). Nguồn: [TIEN_DO_DO_AN_20261207.md](TIEN_DO_DO_AN_20261207.md), [PHAN_CON_THIEU_20261207.md](PHAN_CON_THIEU_20261207.md), `results/graduation/lab/LIVE_SUMMARY.md`, `results/graduation/realtime/soak_live_60m.json`.

**Đã tự kiểm lại:** số live trong `LIVE_SUMMARY.md` khớp bản tiến độ 07/12; mẫu cuối của `soak_live_60m.json` khớp (61 mẫu, 44.107 flow, 43 cửa sổ, `drop_count = 0`, `error_count = 0`, p50 201,59 ms, p95 358,33 ms). Số baseline CSE-CIC, số GNN và số UNSW test khớp với `test_metrics.json` và `baseline_metrics_test.json` trên Drive. **Chưa kiểm lại:** số ablation (EdgeOnlyMLP và graph-context), replay 1,005 triệu flow, và kết luận "45 passed, 1 skipped".

### 12.1. Trạng thái các hạng mục còn thiếu ở mục 11

| # (mục 11) | Việc | Trạng thái 08/12 |
|---|---|---|
| 1 | Live có nhãn B0, S1–S4 | **Đã có**, 5 capture trên lab mới (192.168.32.134/.130/.135) |
| 2 | Ablation đồ thị | **Đã có** (EdgeOnlyMLP và graph-context) |
| 3 | Baseline CSE-CIC đầy đủ | **Bỏ**: nhóm quyết định giữ baseline 1 triệu flow, ghi `subsampled` |
| 4 | Baseline UNSW trên test | Còn thiếu (tùy chọn) |
| 5 | Nhiều seed | Tùy chọn: chạy seed 43, 44 trên Colab, hoặc ghi single-run (seed 42) |
| 6 | Đồng bộ đặc trưng Zeek và NetFlow | **Đã làm**: Zeek 9.0.2 xuất 20 trường `nf_*` đo thật (`scripts/zeek/netflow_v2_fields.zeek`), `zeek_convert.py` ưu tiên các trường này |
| 7 | Soak 60 phút, độ trễ, thông lượng | **Đã có**: live 60 phút qua log rotation, và replay |
| 8 | Test Phase 04 đang fail | Nhóm báo `45 passed, 1 skipped`; chưa kiểm lại độc lập |
| 9 | Dọn repo | Còn |
| 10, 11 | Báo cáo PDF, slide | Báo cáo do nhóm viết; slide chưa làm |

### 12.2. Ablation đóng góp của đồ thị (CSE-CIC multiclass, test 2.829.973 flow)

| Mô hình | Dữ liệu train | F1-macro | Precision-macro | Recall-macro |
|---|---|---:|---:|---:|
| EdgeOnlyMLP (không đồ thị) | 13.225.205 flow (100%) | 0,6759 | 79,18% | 64,73% |
| E-GraphSAGE | 13.225.205 flow (100%) | **0,7443** | 89,32% | 71,71% |
| Random Forest | 1.000.000 flow (7,6%) | 0,7555 | 76,08% | 77,29% |
| XGBoost | 1.000.000 flow (7,6%) | **0,7914** | 89,92% | 76,79% |

- Đồ thị đóng góp **+0,0684 F1-macro** so với MLP cùng dữ liệu. Lớp hưởng lợi nhiều nhất: `DDOS attack-LOIC-UDP` (F1 0,194 lên 1,000), `Brute Force -XSS` (0,000 lên 0,176).
- **Cách diễn giải cho báo cáo:** ngữ cảnh đồ thị có ích so với mô hình không đồ thị, nhưng E-GraphSAGE vẫn **thấp hơn XGBoost và RF** dù baseline chỉ học 7,6% dữ liệu. Hai kết luận này không mâu thuẫn và cần trình bày cùng nhau.
- Graph-context ablation trên 4 shard test (F1-macro): đầy đủ 0,7445; bỏ đặc trưng đỉnh 0,7216; xáo cấu trúc đồ thị 0,0620; tắt truyền thông điệp 0,1552. Kết quả cho thấy mô hình **phụ thuộc mạnh vào cấu trúc đồ thị đúng**.

### 12.3. Kết quả live có nhãn (model E-GraphSAGE CSE-CIC multiclass, không fine-tune, có traffic nền xen kẽ)

| Kịch bản | Lớp kỳ vọng | Recall | Precision | F1 nhị phân | Đúng lớp trên flow tấn công | Báo động nhầm trên Victim | Cảnh báo đầu (giây) |
|---|---|---:|---:|---:|---:|---:|---:|
| B0 (nền) | Benign | — | — | — | — | 0 / 5.462 | — |
| S1 FTP brute-force | FTP-BruteForce | 100% | 93,6% | 0,967 | 100% (482/482) | 6 | 3,73 |
| S2 SSH brute-force | SSH-Bruteforce | 100% | **29,5%** | 0,456 | 100% (70/70) | 36 | 12,30 |
| S3 UDP flood | DDOS attack-LOIC-UDP | **0%** | 0% | 0,000 | **0%** (0/5.186) | 0 | không có |
| S4 HTTP DoS | DoS (Hulk) | 74,0% | 93,0% | 0,824 | 74,0% (1.939/2.621) | 36 | 7,62 |

**Phải nêu thẳng trong báo cáo:**
- **S3 thất bại.** Flow lab (36 gói, 5,2 KB, 0,36 giây) lệch rất xa `LOIC-UDP` trong dataset (trung vị 99.754 gói, 5,98 MB); ngay cả 325 dòng `LOIC-UDP` thật dựng thành đồ thị riêng cũng bị gán Benign (325/325). Zeek cũ gán giả `TCP_WIN_MAX` cho UDP nên đã che lỗi này; Zeek mới đo thật nên lộ domain shift.
- **S2 precision thấp (29,5%).** Recall 100% nhưng 167 báo động nhầm; ghi nhận trong tài liệu nhóm là khoảng 8 phiên SSH mỗi cửa sổ bị nhận nhầm.
- **B0:** 102 báo động nhầm đều ở kết nối ra Internet ngoài lab (HTTPS 443, ICMP), không có báo động nhầm trên Victim.
- Đây là kết quả **một lần chạy** mỗi kịch bản (`*_live_nfv2_01`), không phải nhiều phiên độc lập, nên chưa có khoảng tin cậy.
- A/B trước và sau nâng cấp Zeek (S4): Accuracy 72,58% lên 87,22%, F1 0,691 lên 0,824, báo động nhầm 1.143 xuống 146.

### 12.4. Vận hành

| Phép đo | Kết quả |
|---|---|
| Replay 120 giây (2 vCPU, cửa sổ 2.000) | 1.005.000 flow, 1.004 cửa sổ, 8.368,7 flow/giây; độ trễ cả cửa sổ p50 112,4 ms, p95 161,9 ms; forward model p50 6,40 ms, p95 10,12 ms; RAM 586,6 MB ổn định |
| **Live 60 phút** qua log rotation 18:00:00 | 44.107 flow, 43 cửa sổ; `drop_count = 0`, `error_count = 0`; `queue_depth` tối đa 20; p50 201,59 ms, p95 358,33 ms; mất gói Zeek 0,0% |

Độ trễ này là thời gian xử lý sau khi cửa sổ đủ 2.000 flow, **không phải** độ trễ phát hiện từ lúc tấn công bắt đầu (độ trễ đó nằm ở cột "Cảnh báo đầu" của mục 12.3).

### 12.5. Còn thiếu thật sự (08/12/2026)

1. **Báo cáo PDF/LaTeX** (`Nhom_A05/`): điền số liệu mới, bảng ablation, kết quả live, soak. Nhóm tự viết.
2. **Slide bảo vệ**: chưa làm.
3. **Baseline UNSW trên test**: chỉ có số val (tùy chọn).
4. **Nhiều seed**: tùy chọn; nếu không chạy thì ghi single-run seed 42.
5. **Lặp lại kịch bản live nhiều phiên** (đặc biệt S2, S3, S4) nếu muốn có độ tin cậy; hiện mỗi kịch bản một phiên.
6. **Kiểm lại độc lập** số ablation và kết quả `pytest` trước khi nộp.
7. **Dọn repo** và đồng bộ lại `git pull` trước khi biên dịch báo cáo.

---

## 13. Bổ sung số liệu cho báo cáo (08/12/2026)

Các số dưới đây phục vụ các bảng và hình còn trống trong báo cáo. Nguồn nêu cạnh từng mục. Hình ảnh (ảnh dashboard, hình vẽ ma trận nhầm lẫn) không nằm trong tài liệu này; mục 13.3 chỉ cho **số liệu để vẽ**.

### 13.1. Tỷ lệ Benign (Bảng 2.2)

Nguồn: `class_support_multiclass.csv` (UNSW: file local; CSE-CIC: file trên Drive).

| Bộ dữ liệu | Tập | Benign | Tổng flow | Tỷ lệ Benign |
|---|---|---:|---:|---:|
| NF-UNSW-NB15-v2 | Train | 1.628.702 | 1.673.192 | **97,34%** |
| NF-UNSW-NB15-v2 | Val | 334.174 | 358.541 | **93,20%** |
| NF-UNSW-NB15-v2 | Test | 331.402 | 357.542 | **92,69%** |
| NF-UNSW-NB15-v2 | Cả ba tập | 2.294.278 | 2.389.275 | 96,02% |
| NF-CSE-CIC-IDS2018-v2 | Train | 11.644.786 | 13.225.205 | 88,05% |
| NF-CSE-CIC-IDS2018-v2 | Val | 2.495.005 | 2.833.972 | 88,04% |
| NF-CSE-CIC-IDS2018-v2 | Test | 2.492.247 | 2.829.973 | 88,07% |

Tổng flow ở UNSW là số sau khi bỏ 1.000 flow ở ranh giới (purge gap). Tỷ lệ Benign giảm từ train xuống val và test ở UNSW (97,3% xuống 92,7%) vì split theo khối theo thứ tự nguồn, tức tấn công không phân bố đều theo thứ tự file.

### 13.2. Giải thích GNN: phân bố độ cần, độ đủ, độ thưa (Phase 03)

Nguồn: `results/graduation/nf-cse-cic-ids2018-v2_multiclass_graphsage_cb_seed42/explanations/fidelity_table.csv` (24 case, top-k = 10 cạnh trên 2.000 cạnh mỗi cửa sổ, `x` đóng băng).

| Chỉ số | Trung bình | Trung vị | Nhỏ nhất | Lớn nhất | Độ lệch chuẩn |
|---|---:|---:|---:|---:|---:|
| Độ cần: giảm logit khi bỏ top-k cạnh (`necessity_drop`) | 1,962 | 1,022 | 0,000 | 8,536 | 2,466 |
| Đối chứng: bỏ k cạnh ngẫu nhiên (`random_necessity_drop_mean`) | 0,061 | 0,042 | 0,000 | 0,211 | 0,064 |
| Độ đủ: chênh lệch so với logit gốc khi chỉ giữ top-k (`sufficiency_gap_vs_base`) | −0,808 | 0,751 | −22,456 | 11,604 | 11,518 |
| Độ thưa (`sparsity`) | 0,0055 | 0,0055 | 0,0055 | 0,0055 | 0,000 |

- **Độ cần:** 22/24 case cao hơn đối chứng ngẫu nhiên; 2/24 case bằng 0 (bỏ top-k cạnh không làm đổi điểm, ví dụ flow 16860433).
- **Độ đủ:** phân bố rộng và không ổn định: 7/24 case có chênh lệch âm, 6/24 case có |chênh lệch| < 0,01; một số case lệch tới khoảng −22. Nghĩa là top-k cạnh đủ để tái tạo quyết định ở một số case nhưng không ở số khác.
- **Độ thưa là hằng số theo thiết kế** (10 cạnh trên 2.000 = 0,55%), không phản ánh khác biệt giữa các case.
- **Độ ổn định: chưa đo.** Cần chạy lại GNNExplainer nhiều seed trên cùng 24 case rồi so độ trùng top-k cạnh; việc này cần checkpoint `best_bundle.pt` (hiện chỉ có trên Drive).

### 13.3. Ma trận nhầm lẫn trên tập test (số liệu để vẽ Hình 4.4)

Nguồn: `test_confusion_raw.csv` trên Drive, từng run `graphsage_cb_seed42` (hàng là nhãn thật, cột là dự đoán; đánh giá theo flow duy nhất).

**CSE-CIC multiclass (15 lớp, 2.829.000 flow).** Tên cột viết tắt: BF-Web = Brute Force -Web; BF-XSS = Brute Force -XSS; HOIC = DDOS attack-HOIC; LOIC-UDP = DDOS attack-LOIC-UDP; LOIC-HTTP = DDoS attacks-LOIC-HTTP; GoldenEye, Hulk, SlowHTTP, Slowloris = các lớp DoS tương ứng; FTP = FTP-BruteForce; Infilt = Infilteration; SQLi = SQL Injection; SSH = SSH-Bruteforce.

| Thật \ Dự đoán | Benign | Bot | BF-Web | BF-XSS | HOIC | LOIC-UDP | LOIC-HTTP | GoldenEye | Hulk | SlowHTTP | Slowloris | FTP | Infilt | SQLi | SSH |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| **Benign** | 2.491.173 | 0 | 0 | 0 | 2 | 0 | 2 | 1 | 4 | 3 | 0 | 9 | 146 | 0 | 44 |
| **Bot** | 1 | 21.469 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 |
| **BF-Web** | 9 | 0 | 4 | 13 | 254 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 |
| **BF-XSS** | 7 | 0 | 0 | 14 | 110 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 1 | 0 | 0 |
| **HOIC** | 0 | 0 | 0 | 0 | 161.699 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 |
| **LOIC-UDP** | 0 | 0 | 0 | 0 | 0 | 325 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 |
| **LOIC-HTTP** | 0 | 0 | 0 | 0 | 0 | 0 | 45.940 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 |
| **GoldenEye** | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 3.138 | 1.010 | 0 | 5 | 0 | 0 | 0 | 0 |
| **Hulk** | 0 | 0 | 0 | 0 | 0 | 0 | 46 | 92 | 64.544 | 0 | 0 | 0 | 0 | 0 | 0 |
| **SlowHTTP** | 13 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 2.062 | 0 | 0 | 0 | 0 | 0 |
| **Slowloris** | 0 | 0 | 0 | 0 | 0 | 0 | 336 | 4 | 92 | 0 | 1.023 | 0 | 0 | 0 | 0 |
| **FTP** | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 3.828 | 0 | 0 | 0 |
| **Infilt** | 14.182 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 3.250 | 0 | 0 |
| **SQLi** | 0 | 0 | 0 | 0 | 70 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 |
| **SSH** | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 4 | 0 | 0 | 0 | 0 | 14.071 |

Các nhầm lẫn chính cần phân tích:
- **Infilteration:** 14.182 trên 17.432 flow (81,4%) bị gán Benign; chỉ 3.250 đúng.
- **Brute Force -Web, Brute Force -XSS, SQL Injection:** gần như toàn bộ bị gán **DDOS attack-HOIC** (254/280 = 90,7%; 110/132 = 83,3%; 70/70 = 100%). Đây là nhầm lẫn giữa các tấn công, không phải bỏ lọt sang Benign.
- **DoS GoldenEye:** 1.010 trên 4.153 (24,3%) bị gán Hulk. **DoS Slowloris:** 336 trên 1.455 (23,1%) bị gán LOIC-HTTP.
- **Benign:** 2.491.173 trên 2.491.384 đúng (99,99%); 146 bị gán Infilteration, 44 gán SSH.
- Các lớp còn lại (Bot, HOIC, LOIC-UDP, LOIC-HTTP, FTP, SSH, SlowHTTP, Hulk) đúng trên 99%.

**CSE-CIC binary (2.829.000 flow):**

| Thật \ Dự đoán | Benign | Attack |
|---|---:|---:|
| **Benign** | 2.491.192 | 192 |
| **Attack** | 13.829 | 323.787 |

Báo động nhầm 192 trên 2.491.384 (0,008%); bỏ lọt 13.829 trên 337.616 (4,10%), phần lớn là Infilteration.

**UNSW binary (357.500 flow):**

| Thật \ Dự đoán | Benign | Attack |
|---|---:|---:|
| **Benign** | 329.489 | 1.871 |
| **Attack** | 253 | 25.887 |

**UNSW multiclass (10 lớp, 357.500 flow).** Recon = Reconnaissance.

| Thật \ Dự đoán | Analysis | Backdoor | Benign | DoS | Exploits | Fuzzers | Generic | Recon | Shellcode | Worms |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| **Analysis** | 326 | 91 | 106 | 1 | 4 | 135 | 2 | 0 | 0 | 0 |
| **Backdoor** | 153 | 91 | 14 | 1 | 52 | 71 | 12 | 28 | 0 | 0 |
| **Benign** | 0 | 0 | 329.571 | 0 | 384 | 1.310 | 50 | 42 | 0 | 3 |
| **DoS** | 326 | 91 | 52 | 1 | 773 | 234 | 51 | 55 | 0 | 1 |
| **Exploits** | 326 | 91 | 165 | 1 | 7.476 | 400 | 67 | 147 | 0 | 1 |
| **Fuzzers** | 327 | 90 | 59 | 1 | 52 | 5.332 | 29 | 49 | 0 | 0 |
| **Generic** | 326 | 91 | 31 | 1 | 663 | 269 | 3.424 | 69 | 0 | 3 |
| **Recon** | 326 | 91 | 41 | 1 | 520 | 225 | 40 | 2.307 | 0 | 0 |
| **Shellcode** | 0 | 0 | 0 | 0 | 46 | 38 | 37 | 256 | 0 | 0 |
| **Worms** | 0 | 0 | 0 | 0 | 32 | 8 | 4 | 0 | 0 | 7 |

- **DoS:** chỉ 1 trên 1.584 flow đúng; 773 bị gán Exploits. **Shellcode:** 0 trên 377 đúng, 256 bị gán Recon.
- **Quan sát cần kiểm chứng:** sáu hàng tấn công (Analysis, DoS, Exploits, Fuzzers, Generic, Recon) đều có đúng khoảng 326 flow bị gán Analysis và 91 flow bị gán Backdoor, trong khi các hàng Backdoor, Shellcode và Worms không theo mẫu này. Mẫu lặp này gợi ý một số cửa sổ 500 flow bị gán sai toàn bộ. Đây là suy luận từ ma trận, chưa kiểm tra trực tiếp trên dự đoán theo cửa sổ.

### 13.4. Thời gian thực hiện (bằng chứng từ git, để tham khảo)

| Mốc | Ngày |
|---|---|
| Commit đầu tiên của repo (giai đoạn thực tập) | 11/07/2026 |
| Kế hoạch đồ án được lập | 22/10/2026 |
| Khảo sát Phase 00 | 24/10/2026 |
| ETL, train và đánh giá GNN (Phase 01–02) | 07/11 đến 24/11/2026 |
| XAI, dashboard, mã lab (Phase 03–05) | 04 đến 05/12/2026 |
| Live B0/S1–S4, ablation, soak 60 phút | 07/12/2026 |

Khoảng thực hiện đồ án theo repo là khoảng 7 tuần (22/10 đến 07/12/2026). **Ngày chính thức** ở trang ký và thời gian thực hiện phải theo quyết định giao đề tài của trường và giảng viên hướng dẫn.

### 13.5. Vẫn chưa có số liệu

| Mục | Lý do | Cách có số |
|---|---|---|
| Baseline UNSW trên tập test (Bảng 4.6) | **Đã chạy ngày 09/12/2026, xem mục 13.6.** (Trước đó: chưa chạy, chỉ có số val.) | `python src/models/train_baseline_v2.py --dataset nf-unsw-nb15-v2 --task multiclass --eval-test` (và `--task binary`). Dữ liệu local khớp `feature_hash` và số flow với bản trên Drive |
| F1 trên flow mới của EdgeOnlyMLP (Bảng 4.7) | File kết quả ablation chỉ có `full_test`; `train_mlp_ablation.py` không tính phần flow mới; checkpoint không có trong repo | Bổ sung đoạn tính flow mới (dùng `novel_flow_ids.parquet`) vào script rồi chạy lại trên Colab |
| Độ ổn định của giải thích | Chưa đo (mục 13.2) | Chạy GNNExplainer nhiều seed, cần checkpoint |
| Tùy chọn: seed 43 và 44, lặp S2/S3/S4, so từng cột Zeek với NFStream | Cần Colab GPU hoặc lab | Xem mục 12.5 |

### 13.6. Baseline UNSW-NB15-v2 trên tập test (Bảng 4.6), chạy 09/12/2026

**Cách chạy:** `python src/models/train_baseline_v2.py --dataset nf-unsw-nb15-v2 --task {binary|multiclass} --eval-test`, trên máy local (CPU), train trên **toàn bộ 1.673.192 flow train** (`subsampled = false`), đánh giá một lần trên 357.542 flow test. `feature_hash = ce1af85617538e08`, trùng với artifact trên Drive. Nguồn: `data/processed_v2/nf-unsw-nb15-v2/models/<task>/baseline_metrics_test.json` (local, không đưa lên git). Thời gian: binary khoảng 1 phút 23 giây, multiclass khoảng 5 phút 26 giây (cả RF và XGBoost).

Đây là lần đầu baseline UNSW được đánh giá trên tập test; trước đó chỉ có số val (mục 5.2). Mục 12.5 và 13.5 ghi "chưa có" nay đã được thay bằng mục này.

**Binary (Benign / Attack):**

| Mô hình | Accuracy | Precision-macro | Recall-macro | F1-macro | MCC | AUC-ROC | F1 trên flow mới |
|---|---:|---:|---:|---:|---:|---:|---:|
| Random Forest | 99,54% | 98,35% | 98,26% | 0,9830 | 0,9661 | 0,9991 | 0,9306 |
| XGBoost | **99,56%** | 98,10% | 98,66% | **0,9838** | **0,9675** | **0,9997** | **0,9407** |
| E-GraphSAGE | 99,41% | 96,59% | 99,23% | 0,9787 | 0,9579 | 0,9988 | 0,9386 |

**Multiclass (10 lớp):**

| Mô hình | Accuracy | Precision-macro | Recall-macro | F1-macro | MCC | AUC-ROC | F1 trên flow mới |
|---|---:|---:|---:|---:|---:|---:|---:|
| Random Forest | **98,19%** | 69,25% | **73,59%** | **0,6822** | **0,8701** | 0,9835 | **0,5367** |
| XGBoost | 98,10% | **71,52%** | 61,18% | 0,6366 | 0,8634 | 0,9878 | 0,5346 |
| E-GraphSAGE | 97,49% | 50,20% | 49,50% | 0,4688 | 0,8252 | **0,9938** | 0,3392 |

**F1 từng lớp, UNSW multiclass (test):**

| Lớp | Support (GNN) | Random Forest | XGBoost | E-GraphSAGE |
|---|---:|---:|---:|---:|
| Benign | 331.360 | 0,997 | 0,997 | 0,997 |
| Exploits | 8.674 | 0,859 | 0,766 | 0,801 |
| Fuzzers | 5.939 | 0,848 | 0,830 | 0,764 |
| Generic | 4.877 | 0,914 | 0,892 | 0,797 |
| Reconnaissance | 3.551 | 0,825 | 0,825 | 0,709 |
| DoS | 1.584 | 0,426 | 0,323 | **0,001** |
| Shellcode | 377 | 0,698 | 0,680 | **0,000** |
| Worms | 51 | 0,739 | 0,787 | 0,212 |
| Backdoor | 422 | 0,262 | 0,246 | 0,172 |
| Analysis | 665 | 0,254 | 0,019 | 0,235 |

**Kết luận cho báo cáo:**
- **Binary:** ba mô hình xấp xỉ nhau (F1 0,979 đến 0,984). Baseline nhỉnh hơn GNN một chút; trên flow mới GNN (0,9386) gần bằng XGBoost (0,9407). GNN có recall cao nhất nhưng precision thấp nhất, tức báo động nhầm nhiều hơn.
- **Multiclass:** E-GraphSAGE **thấp hơn rõ cả hai baseline** (F1-macro 0,469 so với 0,682 và 0,637; trên flow mới 0,339 so với 0,53 đến 0,54). Chênh lệch chủ yếu ở DoS, Shellcode, Worms, Generic và Fuzzers. AUC-ROC của GNN lại cao nhất (0,9938), tức GNN xếp hạng xác suất tốt nhưng quyết định lớp cuối cùng kém.
- Cùng chiều với CSE-CIC (mục 5): GNN không vượt baseline ở đa lớp, ở cả hai bộ dữ liệu.
- Tập test của baseline là 357.542 flow, của GNN là 357.500 flow (cửa sổ cuối không đủ), chênh 42 flow.
- Số val trước đây (RF 0,6716, XGBoost 0,6082) thấp hơn số test (0,6822 và 0,6366), không có dấu hiệu mô hình bị chọn theo test.

### 13.7. Đính chính về test Phase 04 và bổ sung mã (09/12/2026)

- **Đính chính:** các mục 9 (mục 10 trong danh sách) và 11 (dòng 8), 12.1 (dòng 8) ghi test `test_keep_lab_alert_drops_dns_and_port_mismatch` "đang fail". Kiểm lại ngày 09/12: test này fail trên máy local chỉ vì **thiếu thư viện `fastapi`** (`ModuleNotFoundError`), không phải lỗi mã. Sau khi cài thư viện trong `requirements.txt`, toàn bộ bộ test đạt: **47 passed, 2 skipped** (gồm test XAI cần `captum`).
- **Mã mới để lấy hai số còn thiếu (`04_phase03_mlp_novel_stability.ipynb`):** **ĐÃ CHẠY XONG CẢ HAI MỤC (09/12/2026):**
  1. **`EdgeOnlyMLP` `novel_only` (Phần A trên Colab, `train_flows=13.225.205`):** do không có `best.pt` cũ trên Drive nên train lại `seed=42` (`best_epoch=4`, `val_f1=0,7218`), ra `full_test` `accuracy=0,9935`, `precision_macro=0,7917`, `recall_macro=0,6913`, `f1_macro=0,7201`, `mcc=0,9702` (khác mức `0,6759` ở `mlp_edge_ablation_seed42_test_metrics.json` trước đó nên giữ `0,6759` ở bảng cũ kèm ghi chú run lại); trên **`novel_only` (`1.251.426` flows)** đạt **`f1_macro=0,6124`**, `accuracy=0,9901`, `precision_macro=0,6408`, `recall_macro=0,6348`, `mcc=0,9017`, `auc_roc=0,9216` — thấp hơn `E-GraphSAGE` (`0,6541`, chênh `+0,0417`).
  2. **Độ ổn định giải thích XAI (`src/explain/run_stability.py` trên local CPU, 24 cases, `n_seeds=5`, `gnn_epochs=40`, `top_k=10`, `n_trials=5`, `noise_std=0,1`, `ig_steps=32`):** xuất tại `explanations/stability.csv` và `explanations/stability_summary.json`. **IG** rất ổn định (`feat_spearman_abs_attr` mean `0,9687`, `feat_jaccard_topk` mean `0,8841`, `feat_top1_agreement` mean `0,9417`, `feat_prediction_kept=1,0000`); **GNNExplainer** giữ hạng toàn cục rất ổn định (`struct_spearman_mask` mean `0,9828`, median `0,9996`, min `0,9217`; 2 case mask hằng Spearman=NaN & Jaccard=1,0) nhưng tập `top_k=10` phân hóa theo mật độ lân cận (`struct_jaccard_topk` mean `0,3882`, median `0,1342`; cao ở `FTP-BruteForce` `1,00`, `SSH-Bruteforce` `0,74–1,00`, `Bot` `0,50–0,84`, thấp `0,00–0,18` ở DDoS/Benign/Web nhiều cạnh đồng hạng).
  3. **Chốt đa seed (`43, 44`):** Không chạy thêm `seed=43, 44` trên Colab do chi phí lớn (`52` shard train, `seed=42` chạy 22 epoch); thống nhất công bố theo **single-run (`seed=42`)** như đã quy ước ở mục 12.5.
