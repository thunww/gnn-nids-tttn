"""Phase D: chuyen 1 dong Zeek conn.log -> 39 cot dac trung NetFlow V2 + 4 cot dinh danh.

Xem docs/README.md cho tong quan luong chuyen doi dac trung.
Zeek khong xuat het 39 cot NetFlow V2 (thieu TTL, histogram kich thuoc goi, TCP window...) --
cac cot khong the tinh duoc dung "0" (dung khi 0 la gia tri hop ly, vd RETRANSMITTED_*, DNS_*)
hoac trung binh cua tap train sau khi clip (lay truc tiep tu scaler.mean_, dung khi 0 se la
outlier phi ly, vd MIN_TTL/MAX_TTL/TCP_WIN_MAX_*) -- xem DEFAULT_MEAN_COLS/DEFAULT_ZERO_COLS.
"""

from __future__ import annotations

from collections import OrderedDict
from collections.abc import Iterator

import pandas as pd
from pathlib import Path

# Ma nDPI quan sat trong NF-CSE-CIC-IDS2018-v2 (L7_PROTO truoc khi chuan hoa).
# Chi gan khi Zeek da nhan dien dich vu. Cong dich mot minh khong du: SYN toi cong 22
# khong phai SSH.
L7_BY_SERVICE: dict[str, float] = {
    "ssh": 92.0,
    "ftp": 1.0,
    "ftp-data": 1.0,
    "http": 7.0,
    "ssl": 91.0,
    "dns": 5.0,
}

# Thu tu 39 cot PHAI khop dung voi scaler.feature_names_in_ (data/processed/<dataset>/scaler.joblib)
# -- day la thu tu cot da dung de fit StandardScaler luc train, sai thu tu se lam sai het suy luan.
FEATURE_COLS = [
    "PROTOCOL", "L7_PROTO", "IN_BYTES", "IN_PKTS", "OUT_BYTES", "OUT_PKTS",
    "TCP_FLAGS", "CLIENT_TCP_FLAGS", "SERVER_TCP_FLAGS",
    "FLOW_DURATION_MILLISECONDS", "DURATION_IN", "DURATION_OUT",
    "MIN_TTL", "MAX_TTL", "LONGEST_FLOW_PKT", "SHORTEST_FLOW_PKT",
    "MIN_IP_PKT_LEN", "MAX_IP_PKT_LEN",
    "SRC_TO_DST_SECOND_BYTES", "DST_TO_SRC_SECOND_BYTES",
    "RETRANSMITTED_IN_BYTES", "RETRANSMITTED_IN_PKTS",
    "RETRANSMITTED_OUT_BYTES", "RETRANSMITTED_OUT_PKTS",
    "SRC_TO_DST_AVG_THROUGHPUT", "DST_TO_SRC_AVG_THROUGHPUT",
    "NUM_PKTS_UP_TO_128_BYTES", "NUM_PKTS_128_TO_256_BYTES",
    "NUM_PKTS_256_TO_512_BYTES", "NUM_PKTS_512_TO_1024_BYTES", "NUM_PKTS_1024_TO_1514_BYTES",
    "TCP_WIN_MAX_IN", "TCP_WIN_MAX_OUT",
    "ICMP_TYPE", "ICMP_IPV4_TYPE",
    "DNS_QUERY_ID", "DNS_QUERY_TYPE", "DNS_TTL_ANSWER", "FTP_COMMAND_RET_CODE",
]

IDENTIFIER_COLS = ["IPV4_SRC_ADDR", "L4_SRC_PORT", "IPV4_DST_ADDR", "L4_DST_PORT"]

# Cot khong tinh duoc tu conn.log, "0" la gia tri hop ly that su (khong phai xap xi) vi hau
# het flow that su khong retransmit / khong phai DNS-FTP.
DEFAULT_ZERO_COLS = [
    "RETRANSMITTED_IN_BYTES", "RETRANSMITTED_IN_PKTS",
    "RETRANSMITTED_OUT_BYTES", "RETRANSMITTED_OUT_PKTS",
    "DNS_QUERY_ID", "DNS_QUERY_TYPE", "DNS_TTL_ANSWER", "FTP_COMMAND_RET_CODE",
]

# Cot ap dung cho GAN NHU MOI flow (TTL/TCP window luon co gia tri that trong goi tin thuc)
# nhung Zeek khong xuat mac dinh -- dung "0" se la outlier phi ly sau khi chuan hoa, nen dung
# trung binh tap train (sau clip 99th percentile) lay truc tiep tu scaler da fit.
DEFAULT_MEAN_COLS = ["MIN_TTL", "MAX_TTL", "TCP_WIN_MAX_IN", "TCP_WIN_MAX_OUT"]

# TCP flag bit -> xap xi tu ky tu "history" cua Zeek (khong phai gia tri co bit chinh xac tu
# goi tin that, vi Zeek khong xuat flag byte truc tiep). Quy uoc history: CHU HOA = ben goi ket
# noi (originator), chu thuong = ben nhan (responder) -- kiem chung tu du lieu that thu duoc
# tren server (vd "Sr" cho REJ = originator gui SYN, responder tra loi RST).
_TCP_FLAG_BITS = {
    "F": 0x01,  # FIN
    "S": 0x02,  # SYN
    "R": 0x04,  # RST
    "D": 0x08,  # xap xi PSH (goi co du lieu thuong kem PSH)
    "A": 0x10,  # ACK
    "H": 0x12,  # SYN+ACK = SYN|ACK
}

# Nguong kich thuoc goi (bytes) cho 5 cot histogram NUM_PKTS_*_BYTES cua NetFlow V2.
_PKT_SIZE_BUCKETS = [128, 256, 512, 1024, 1514]
_HISTOGRAM_COLS = [
    "NUM_PKTS_UP_TO_128_BYTES", "NUM_PKTS_128_TO_256_BYTES", "NUM_PKTS_256_TO_512_BYTES",
    "NUM_PKTS_512_TO_1024_BYTES", "NUM_PKTS_1024_TO_1514_BYTES",
]
_NF_HIST_COLS = [
    "nf_hist_0_128", "nf_hist_128_256", "nf_hist_256_512",
    "nf_hist_512_1024", "nf_hist_1024_1514",
]


def _num(value: str, cast=float) -> float:
    """Zeek dung '-' cho truong khong co gia tri; parse an toan, mac dinh 0."""
    if value in ("-", "", None):
        return 0
    return cast(value)


def _opt_num(row: dict[str, str], key: str, cast=float):
    """Doc gia tri so tu row neu truong ton tai va khac '-', '', None; nguoc lai tra None."""
    value = row.get(key)
    if value in ("-", "", None):
        return None
    return cast(value)


def _parse_tcp_flags(history: str) -> tuple[int, int, int]:
    """Tra ve (TCP_FLAGS, CLIENT_TCP_FLAGS, SERVER_TCP_FLAGS) xap xi tu chuoi history."""
    flags = client_flags = server_flags = 0
    for ch in history:
        bit = _TCP_FLAG_BITS.get(ch.upper())
        if not bit:
            continue
        flags |= bit
        if ch.isupper():
            client_flags |= bit
        else:
            server_flags |= bit
    return flags, client_flags, server_flags


def _pkt_size_histogram(avg_pkt_len: float, total_pkts: int) -> dict[str, int]:
    """Xap xi: khong co do dai tung goi rieng le, gia dinh moi goi trong flow xap xi bang
    kich thuoc trung binh (tong byte IP / tong so goi) va don het vao 1 bucket duy nhat."""
    histogram = dict.fromkeys(_HISTOGRAM_COLS, 0)
    if total_pkts <= 0:
        return histogram
    for threshold, col in zip(_PKT_SIZE_BUCKETS, _HISTOGRAM_COLS):
        if avg_pkt_len <= threshold:
            histogram[col] = total_pkts
            break
    else:
        histogram[_HISTOGRAM_COLS[-1]] = total_pkts
    return histogram


def l7_proto(row: dict[str, str], *, ssh_seen: bool = False) -> float:
    """Ma L7 giong NetFlow: uu tien service cua Zeek, roi uid co trong ssh.log."""
    service = str(row.get("service") or "-").strip().lower()
    if service in L7_BY_SERVICE:
        return L7_BY_SERVICE[service]
    if ssh_seen:
        return L7_BY_SERVICE["ssh"]
    return 0.0


def _first_number(value: str) -> float:
    """Zeek de '-' khi trong, va vector (TTL) ngan cach bang dau phay."""
    if value in ("-", "", None):
        return 0.0
    head = str(value).split(",")[0].strip()
    if head in ("-", ""):
        return 0.0
    try:
        return float(head)
    except ValueError:
        return 0.0


class ZeekAux:
    """Chi muc uid tu dns.log, ftp.log, ssh.log nam cung thu muc voi conn.log.

    Doc tang dan, nho toi da max_uids ban ghi gan nhat. File chua co hoac vua xoay
    (inode doi) thi bo qua hoac doc lai tu dau.
    """

    def __init__(self, log_dir: Path, max_uids: int = 100_000):
        self.log_dir = Path(log_dir)
        self.max_uids = max_uids
        self._dns: OrderedDict[str, tuple[float, float, float]] = OrderedDict()
        self._ftp: OrderedDict[str, float] = OrderedDict()
        self._ssh: OrderedDict[str, None] = OrderedDict()
        # ten file -> (inode, offset, fields)
        self._state: dict[str, tuple[int | None, int, list[str] | None]] = {}

    def refresh(self) -> None:
        self._consume("dns.log", self._on_dns)
        self._consume("ftp.log", self._on_ftp)
        self._consume("ssh.log", self._on_ssh)

    def for_uid(self, uid: str) -> tuple[tuple[float, float, float] | None, float | None, bool]:
        """Tra (dns id/qtype/ttl hoac None, ma FTP hoac None, co trong ssh.log)."""
        return self._dns.get(uid), self._ftp.get(uid), uid in self._ssh

    def _remember(self, store: OrderedDict, uid: str, value) -> None:
        store[uid] = value
        store.move_to_end(uid)
        while len(store) > self.max_uids:
            store.popitem(last=False)

    def _on_dns(self, row: dict[str, str]) -> None:
        uid = row.get("uid") or ""
        if not uid:
            return
        self._remember(
            self._dns,
            uid,
            (_first_number(row.get("trans_id", "-")), _first_number(row.get("qtype", "-")), _first_number(row.get("TTLs", "-"))),
        )

    def _on_ftp(self, row: dict[str, str]) -> None:
        uid = row.get("uid") or ""
        code = row.get("reply_code", "-")
        if not uid or code in ("-", "", None):
            return
        self._remember(self._ftp, uid, _first_number(code))

    def _on_ssh(self, row: dict[str, str]) -> None:
        uid = row.get("uid") or ""
        if uid:
            self._remember(self._ssh, uid, None)

    def _consume(self, name: str, handler) -> None:
        path = self.log_dir / name
        try:
            st = path.stat()
        except OSError:
            return
        ino = getattr(st, "st_ino", None)
        prev = self._state.get(name)
        if prev is None or prev[0] != ino or st.st_size < prev[1]:
            offset, fields = 0, None
        else:
            offset, fields = prev[1], prev[2]
        with path.open(encoding="utf-8", errors="replace") as fh:
            fh.seek(offset)
            while True:
                pos = fh.tell()
                line = fh.readline()
                if not line or not line.endswith("\n"):
                    fh.seek(pos)
                    break
                if line.startswith("\ufeff"):
                    line = line.lstrip("\ufeff")
                if line.startswith("#"):
                    if line.startswith("#fields"):
                        fields = line.rstrip("\n").split("\t")[1:]
                    continue
                if not fields:
                    continue
                values = line.rstrip("\n").split("\t")
                if len(values) != len(fields):
                    continue
                handler(dict(zip(fields, values)))
            self._state[name] = (ino, fh.tell(), fields)


def convert_row(
    row: dict[str, str],
    scaler_mean: dict[str, float],
    aux: ZeekAux | None = None,
) -> dict[str, float | str]:
    """Chuyen 1 dong conn.log (dict tu #fields header, xem read_conn_log()) thanh dict day du
    4 cot dinh danh + 39 cot dac trung NetFlow V2 (chua chuan hoa -- ap dung apply_scale() sau).

    scaler_mean: dict ten_cot -> trung binh tap train (StandardScaler.mean_), dung lam gia tri
    mac dinh cho DEFAULT_MEAN_COLS (xem module docstring).
    """
    proto = int(_num(row["ip_proto"], int))
    orig_bytes = _num(row.get("orig_bytes", "-"))
    resp_bytes = _num(row.get("resp_bytes", "-"))
    orig_pkts = int(_num(row.get("orig_pkts", "-"), int))
    resp_pkts = int(_num(row.get("resp_pkts", "-"), int))
    orig_ip_bytes_opt = _opt_num(row, "orig_ip_bytes", float)
    resp_ip_bytes_opt = _opt_num(row, "resp_ip_bytes", float)
    orig_ip_bytes = orig_ip_bytes_opt if orig_ip_bytes_opt is not None else 0.0
    resp_ip_bytes = resp_ip_bytes_opt if resp_ip_bytes_opt is not None else 0.0
    # NetFlow V2 (nProbe) dem IN_BYTES/OUT_BYTES o tang IP; uu tien orig_ip_bytes/resp_ip_bytes
    # khi co gia tri that, fallback ve orig_bytes/resp_bytes neu log toi gian thieu truong IP bytes.
    in_bytes = (
        orig_ip_bytes_opt
        if (orig_ip_bytes_opt is not None and (orig_ip_bytes_opt > 0 or orig_bytes == 0))
        else orig_bytes
    )
    out_bytes = (
        resp_ip_bytes_opt
        if (resp_ip_bytes_opt is not None and (resp_ip_bytes_opt > 0 or resp_bytes == 0))
        else resp_bytes
    )
    duration_sec = _num(row.get("duration", "-"))
    duration_ms = duration_sec * 1000
    history = row.get("history", "-")
    history = "" if history == "-" else history

    total_pkts = orig_pkts + resp_pkts
    total_ip_bytes = orig_ip_bytes + resp_ip_bytes
    avg_pkt_len = total_ip_bytes / total_pkts if total_pkts > 0 else 0.0

    # Uu tien cac truong nf_* do truc tiep o muc goi tu scripts/zeek/netflow_v2_fields.zeek;
    # fallback ve xap xi cu khi doc conn.log khong co nf_* (tuong thich nguoc 100%).
    nf_min_ttl = _opt_num(row, "nf_min_ttl", float)
    nf_max_ttl = _opt_num(row, "nf_max_ttl", float)
    nf_win_max_in = _opt_num(row, "nf_win_max_in", float)
    nf_win_max_out = _opt_num(row, "nf_win_max_out", float)
    nf_min_pkt_len = _opt_num(row, "nf_min_pkt_len", float)
    nf_max_pkt_len = _opt_num(row, "nf_max_pkt_len", float)
    nf_dur_in_ms = _opt_num(row, "nf_dur_in_ms", float)
    nf_dur_out_ms = _opt_num(row, "nf_dur_out_ms", float)

    if proto == 6:
        nf_flags = _opt_num(row, "nf_tcp_flags", int)
        nf_client_flags = _opt_num(row, "nf_client_tcp_flags", int)
        nf_server_flags = _opt_num(row, "nf_server_tcp_flags", int)
        has_real_tcp_flags = (
            nf_flags is not None
            and nf_client_flags is not None
            and nf_server_flags is not None
            and (nf_flags > 0 or nf_min_ttl is not None or not history)
        )
        if has_real_tcp_flags:
            tcp_flags, client_flags, server_flags = nf_flags, nf_client_flags, nf_server_flags
        else:
            tcp_flags, client_flags, server_flags = _parse_tcp_flags(history)
    else:
        tcp_flags = client_flags = server_flags = 0

    nf_hist_vals = [_opt_num(row, k, int) for k in _NF_HIST_COLS]
    if all(v is not None for v in nf_hist_vals) and (sum(nf_hist_vals) > 0 or total_pkts == 0):
        histogram = dict(zip(_HISTOGRAM_COLS, nf_hist_vals))
    else:
        histogram = _pkt_size_histogram(avg_pkt_len, total_pkts)

    min_pkt_len = nf_min_pkt_len if nf_min_pkt_len is not None else avg_pkt_len
    max_pkt_len = nf_max_pkt_len if nf_max_pkt_len is not None else avg_pkt_len
    # Trong NF-CSE-CIC-IDS2018-v2 (raw_test.parquet), DURATION_IN / DURATION_OUT
    # dung don vi MILI-GIAY (vd DoS-Hulk=250ms, FTP-BruteForce=219ms, ub99=296ms).
    dur_in_ms = nf_dur_in_ms if nf_dur_in_ms is not None else duration_ms
    dur_out_ms = nf_dur_out_ms if nf_dur_out_ms is not None else duration_ms

    if proto == 1:  # icmp: Zeek dung lai id.orig_p/id.resp_p de chua type/code (xac nhan tren du lieu that)
        icmp_type = int(_num(row["id.orig_p"], int))
        icmp_code = int(_num(row["id.resp_p"], int))
    else:
        icmp_type = icmp_code = 0

    out = {
        "IPV4_SRC_ADDR": row["id.orig_h"],
        "L4_SRC_PORT": int(_num(row["id.orig_p"], int)),
        "IPV4_DST_ADDR": row["id.resp_h"],
        "L4_DST_PORT": int(_num(row["id.resp_p"], int)),
        "PROTOCOL": proto,
        "L7_PROTO": 0.0,
        "IN_BYTES": in_bytes,
        "IN_PKTS": orig_pkts,
        "OUT_BYTES": out_bytes,
        "OUT_PKTS": resp_pkts,
        "TCP_FLAGS": tcp_flags,
        "CLIENT_TCP_FLAGS": client_flags,
        "SERVER_TCP_FLAGS": server_flags,
        "FLOW_DURATION_MILLISECONDS": duration_ms,
        "DURATION_IN": dur_in_ms,
        "DURATION_OUT": dur_out_ms,
        "LONGEST_FLOW_PKT": max_pkt_len,
        "SHORTEST_FLOW_PKT": min_pkt_len,
        "MIN_IP_PKT_LEN": min_pkt_len,
        "MAX_IP_PKT_LEN": max_pkt_len,
        "SRC_TO_DST_SECOND_BYTES": in_bytes / duration_sec if duration_sec > 0 else in_bytes,
        "DST_TO_SRC_SECOND_BYTES": out_bytes / duration_sec if duration_sec > 0 else out_bytes,
        "SRC_TO_DST_AVG_THROUGHPUT": (in_bytes * 8) / duration_sec if duration_sec > 0 else 0,
        "DST_TO_SRC_AVG_THROUGHPUT": (out_bytes * 8) / duration_sec if duration_sec > 0 else 0,
        "ICMP_TYPE": icmp_type * 256 + icmp_code,
        "ICMP_IPV4_TYPE": icmp_type,
    }
    out.update(histogram)
    for col in DEFAULT_ZERO_COLS:
        out[col] = 0
    for col in DEFAULT_MEAN_COLS:
        out[col] = scaler_mean[col]

    if nf_min_ttl is not None:
        out["MIN_TTL"] = nf_min_ttl
    if nf_max_ttl is not None:
        out["MAX_TTL"] = nf_max_ttl
    if nf_win_max_in is not None:
        out["TCP_WIN_MAX_IN"] = nf_win_max_in
    if nf_win_max_out is not None:
        out["TCP_WIN_MAX_OUT"] = nf_win_max_out

    nf_rexmit_in_bytes = _opt_num(row, "nf_rexmit_in_bytes", float)
    nf_rexmit_in_pkts = _opt_num(row, "nf_rexmit_in_pkts", int)
    nf_rexmit_out_bytes = _opt_num(row, "nf_rexmit_out_bytes", float)
    nf_rexmit_out_pkts = _opt_num(row, "nf_rexmit_out_pkts", int)
    if nf_rexmit_in_bytes is not None:
        out["RETRANSMITTED_IN_BYTES"] = nf_rexmit_in_bytes
    if nf_rexmit_in_pkts is not None:
        out["RETRANSMITTED_IN_PKTS"] = nf_rexmit_in_pkts
    if nf_rexmit_out_bytes is not None:
        out["RETRANSMITTED_OUT_BYTES"] = nf_rexmit_out_bytes
    if nf_rexmit_out_pkts is not None:
        out["RETRANSMITTED_OUT_PKTS"] = nf_rexmit_out_pkts

    dns = ftp_code = None
    ssh_seen = False
    uid = str(row.get("uid") or "")
    if aux is not None and uid:
        dns, ftp_code, ssh_seen = aux.for_uid(uid)
    out["L7_PROTO"] = l7_proto(row, ssh_seen=ssh_seen)
    if dns is not None:
        out["DNS_QUERY_ID"], out["DNS_QUERY_TYPE"], out["DNS_TTL_ANSWER"] = dns
    if ftp_code is not None:
        out["FTP_COMMAND_RET_CODE"] = ftp_code

    missing = (set(IDENTIFIER_COLS) | set(FEATURE_COLS)) - out.keys()
    assert not missing, f"Thieu cot: {missing}"
    return out


def convert_rows_to_dataframe(
    rows: list[dict[str, str]],
    scaler_mean: dict[str, float],
    aux: ZeekAux | None = None,
) -> pd.DataFrame:
    """Chuyen 1 danh sach dong conn.log tho thanh DataFrame dung thu tu cot IDENTIFIER_COLS +
    FEATURE_COLS -- dau vao truc tiep cho etl.scale.apply_scale() roi graph.build_graph()."""
    converted = [convert_row(row, scaler_mean, aux) for row in rows]
    return pd.DataFrame(converted, columns=IDENTIFIER_COLS + FEATURE_COLS)


def get_scaler_mean(scaler) -> dict[str, float]:
    """Lay dict ten_cot -> trung binh tap train tu 1 StandardScaler da fit (dung cho DEFAULT_MEAN_COLS)."""
    return dict(zip(scaler.feature_names_in_, scaler.mean_))


def read_conn_log(path: Path) -> Iterator[dict[str, str]]:
    """Doc conn.log dang TSV cua Zeek, tu dong lay dung ten cot tu dong '#fields'."""
    with open(path, encoding="utf-8") as f:
        fields: list[str] | None = None
        for line in f:
            line = line.rstrip("\n")
            if line.startswith("#fields"):
                fields = line.split("\t")[1:]
                continue
            if line.startswith("#"):
                continue
            values = line.split("\t")
            if fields is None or len(values) != len(fields):
                continue
            yield dict(zip(fields, values))
