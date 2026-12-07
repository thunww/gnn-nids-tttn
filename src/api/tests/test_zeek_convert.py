"""L7_PROTO va truong DNS/FTP lay tu log Zeek, khop ma nDPI cua tap NetFlow."""

from __future__ import annotations

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))

from api.zeek_convert import (
    FEATURE_COLS,
    IDENTIFIER_COLS,
    ZeekAux,
    convert_row,
    convert_rows_to_dataframe,
    read_conn_log,
)

MEAN = {"MIN_TTL": 64.0, "MAX_TTL": 64.0, "TCP_WIN_MAX_IN": 65535.0, "TCP_WIN_MAX_OUT": 65535.0}


def _conn(**overrides) -> dict[str, str]:
    row = {
        "ts": "1",
        "uid": "Cabc",
        "id.orig_h": "192.168.207.194",
        "id.orig_p": "40000",
        "id.resp_h": "192.168.207.199",
        "id.resp_p": "22",
        "ip_proto": "6",
        "service": "-",
        "duration": "1.5",
        "orig_bytes": "100",
        "resp_bytes": "200",
        "orig_pkts": "4",
        "resp_pkts": "5",
        "orig_ip_bytes": "300",
        "resp_ip_bytes": "400",
        "history": "ShADadFf",
    }
    row.update(overrides)
    return row


def test_l7_follows_zeek_service():
    assert convert_row(_conn(service="ssh"), MEAN)["L7_PROTO"] == 92.0
    assert convert_row(_conn(service="http", **{"id.resp_p": "80"}), MEAN)["L7_PROTO"] == 7.0
    assert convert_row(_conn(service="ssl", **{"id.resp_p": "443"}), MEAN)["L7_PROTO"] == 91.0
    assert convert_row(_conn(service="ftp", **{"id.resp_p": "21"}), MEAN)["L7_PROTO"] == 1.0
    assert convert_row(_conn(service="dns", ip_proto="17", **{"id.resp_p": "53"}), MEAN)["L7_PROTO"] == 5.0
    # SYN toi cong 22 chua duoc Zeek goi la ssh thi khong gan 92.
    assert convert_row(_conn(service="-"), MEAN)["L7_PROTO"] == 0.0


def test_aux_logs_fill_dns_ftp_and_ssh(tmp_path: Path):
    (tmp_path / "dns.log").write_text(
        "#fields\tts\tuid\ttrans_id\tqtype\tTTLs\n"
        "1\tCdns\t25415\t1\t60.000000,30.000000\n",
        encoding="utf-8",
    )
    (tmp_path / "ftp.log").write_text(
        "#fields\tts\tuid\treply_code\n"
        "1\tCftp\t530\n",
        encoding="utf-8",
    )
    (tmp_path / "ssh.log").write_text(
        "#fields\tts\tuid\tauth_success\n"
        "1\tCssh\tF\n",
        encoding="utf-8",
    )
    aux = ZeekAux(tmp_path)
    aux.refresh()

    dns = convert_row(_conn(uid="Cdns", service="dns", ip_proto="17", **{"id.resp_p": "53"}), MEAN, aux)
    assert dns["L7_PROTO"] == 5.0
    assert dns["DNS_QUERY_ID"] == 25415.0
    assert dns["DNS_QUERY_TYPE"] == 1.0
    assert dns["DNS_TTL_ANSWER"] == 60.0

    ftp = convert_row(_conn(uid="Cftp", service="ftp", **{"id.resp_p": "21"}), MEAN, aux)
    assert ftp["L7_PROTO"] == 1.0
    assert ftp["FTP_COMMAND_RET_CODE"] == 530.0

    ssh = convert_row(_conn(uid="Cssh", service="-"), MEAN, aux)
    assert ssh["L7_PROTO"] == 92.0

    aux.refresh()
    assert aux.for_uid("Cssh")[2] is True


def test_legacy_conn_row_fallback_and_ip_bytes():
    row = _conn()
    out = convert_row(row, MEAN)

    # IP-layer bytes preferred over payload bytes (300/400 instead of 100/200)
    assert out["IN_BYTES"] == 300.0
    assert out["OUT_BYTES"] == 400.0
    assert out["SRC_TO_DST_SECOND_BYTES"] == 300.0 / 1.5
    assert out["DST_TO_SRC_SECOND_BYTES"] == 400.0 / 1.5
    assert out["SRC_TO_DST_AVG_THROUGHPUT"] == (300.0 * 8) / 1.5
    assert out["DST_TO_SRC_AVG_THROUGHPUT"] == (400.0 * 8) / 1.5

    # Fallback when nf_* columns are absent
    assert out["MIN_TTL"] == MEAN["MIN_TTL"]
    assert out["MAX_TTL"] == MEAN["MAX_TTL"]
    assert out["TCP_WIN_MAX_IN"] == MEAN["TCP_WIN_MAX_IN"]
    assert out["TCP_WIN_MAX_OUT"] == MEAN["TCP_WIN_MAX_OUT"]
    avg_len = (300.0 + 400.0) / (4 + 5)
    assert out["SHORTEST_FLOW_PKT"] == avg_len
    assert out["MIN_IP_PKT_LEN"] == avg_len
    assert out["LONGEST_FLOW_PKT"] == avg_len
    assert out["MAX_IP_PKT_LEN"] == avg_len
    assert out["NUM_PKTS_UP_TO_128_BYTES"] == 9
    assert out["NUM_PKTS_128_TO_256_BYTES"] == 0
    assert out["DURATION_IN"] == 1500.0
    assert out["DURATION_OUT"] == 1500.0
    assert out["TCP_FLAGS"] == 27  # FIN|SYN|PSH|ACK from ShADadFf
    assert out["RETRANSMITTED_IN_PKTS"] == 0
    assert out["RETRANSMITTED_OUT_BYTES"] == 0


def test_syn_only_uses_ip_bytes_and_missing_ip_bytes_falls_back():
    syn_only = _conn(orig_bytes="-", resp_bytes="-", orig_pkts="1", resp_pkts="0", orig_ip_bytes="40", resp_ip_bytes="0", duration="-", history="S")
    out_syn = convert_row(syn_only, MEAN)
    assert out_syn["IN_BYTES"] == 40.0
    assert out_syn["OUT_BYTES"] == 0.0
    assert out_syn["SRC_TO_DST_SECOND_BYTES"] == 40.0

    no_ip = _conn()
    del no_ip["orig_ip_bytes"]
    del no_ip["resp_ip_bytes"]
    out_no_ip = convert_row(no_ip, MEAN)
    assert out_no_ip["IN_BYTES"] == 100.0
    assert out_no_ip["OUT_BYTES"] == 200.0


def test_nf_v2_fields_override_fallbacks():
    row = _conn(
        orig_pkts="6",
        resp_pkts="5",
        orig_ip_bytes="560",
        resp_ip_bytes="2680",
        duration="0.13",
        nf_min_ttl="64",
        nf_max_ttl="128",
        nf_win_max_in="65000",
        nf_win_max_out="30000",
        nf_min_pkt_len="40",
        nf_max_pkt_len="1400",
        nf_hist_0_128="6",
        nf_hist_128_256="2",
        nf_hist_256_512="1",
        nf_hist_512_1024="1",
        nf_hist_1024_1514="1",
        nf_tcp_flags="195",
        nf_client_tcp_flags="194",
        nf_server_tcp_flags="19",
        nf_rexmit_in_pkts="1",
        nf_rexmit_in_bytes="200",
        nf_rexmit_out_pkts="2",
        nf_rexmit_out_bytes="540",
        nf_dur_in_ms="140.5",
        nf_dur_out_ms="120.25",
    )
    out = convert_row(row, MEAN)
    assert out["MIN_TTL"] == 64.0
    assert out["MAX_TTL"] == 128.0
    assert out["TCP_WIN_MAX_IN"] == 65000.0
    assert out["TCP_WIN_MAX_OUT"] == 30000.0
    assert out["SHORTEST_FLOW_PKT"] == 40.0
    assert out["MIN_IP_PKT_LEN"] == 40.0
    assert out["LONGEST_FLOW_PKT"] == 1400.0
    assert out["MAX_IP_PKT_LEN"] == 1400.0
    assert out["NUM_PKTS_UP_TO_128_BYTES"] == 6
    assert out["NUM_PKTS_128_TO_256_BYTES"] == 2
    assert out["NUM_PKTS_256_TO_512_BYTES"] == 1
    assert out["NUM_PKTS_512_TO_1024_BYTES"] == 1
    assert out["NUM_PKTS_1024_TO_1514_BYTES"] == 1
    assert out["TCP_FLAGS"] == 195
    assert out["CLIENT_TCP_FLAGS"] == 194
    assert out["SERVER_TCP_FLAGS"] == 19
    assert out["RETRANSMITTED_IN_PKTS"] == 1
    assert out["RETRANSMITTED_IN_BYTES"] == 200.0
    assert out["RETRANSMITTED_OUT_PKTS"] == 2
    assert out["RETRANSMITTED_OUT_BYTES"] == 540.0
    assert out["DURATION_IN"] == 140.5
    assert out["DURATION_OUT"] == 120.25


def test_nf_v2_udp_zero_windows_and_zero_flags():
    row = _conn(
        ip_proto="17",
        orig_pkts="1",
        resp_pkts="1",
        orig_ip_bytes="70",
        resp_ip_bytes="130",
        history="Dd",
        nf_min_ttl="52",
        nf_max_ttl="64",
        nf_win_max_in="0",
        nf_win_max_out="0",
        nf_min_pkt_len="70",
        nf_max_pkt_len="130",
        nf_hist_0_128="1",
        nf_hist_128_256="1",
        nf_hist_256_512="0",
        nf_hist_512_1024="0",
        nf_hist_1024_1514="0",
        nf_tcp_flags="0",
        nf_client_tcp_flags="0",
        nf_server_tcp_flags="0",
        nf_rexmit_in_pkts="0",
        nf_rexmit_in_bytes="0",
        nf_rexmit_out_pkts="0",
        nf_rexmit_out_bytes="0",
        nf_dur_in_ms="0.0",
        nf_dur_out_ms="0.0",
    )
    out = convert_row(row, MEAN)
    assert out["TCP_WIN_MAX_IN"] == 0.0
    assert out["TCP_WIN_MAX_OUT"] == 0.0
    assert out["TCP_FLAGS"] == 0
    assert out["DURATION_IN"] == 0.0
    assert out["DURATION_OUT"] == 0.0
    assert out["IN_BYTES"] == 70.0
    assert out["OUT_BYTES"] == 130.0


def test_read_conn_log_with_nf_fields_dataframe_order(tmp_path: Path):
    conn_log = tmp_path / "conn.log"
    conn_log.write_text(
        "#fields\tts\tuid\tid.orig_h\tid.orig_p\tid.resp_h\tid.resp_p\tip_proto\tservice\t"
        "duration\torig_bytes\tresp_bytes\torig_pkts\tresp_pkts\torig_ip_bytes\tresp_ip_bytes\thistory\t"
        "nf_min_ttl\tnf_max_ttl\tnf_win_max_in\tnf_win_max_out\tnf_min_pkt_len\tnf_max_pkt_len\t"
        "nf_hist_0_128\tnf_hist_128_256\tnf_hist_256_512\tnf_hist_512_1024\tnf_hist_1024_1514\t"
        "nf_tcp_flags\tnf_client_tcp_flags\tnf_server_tcp_flags\t"
        "nf_rexmit_in_pkts\tnf_rexmit_in_bytes\tnf_rexmit_out_pkts\tnf_rexmit_out_bytes\t"
        "nf_dur_in_ms\tnf_dur_out_ms\n"
        "1.0\tC1\t10.0.0.1\t50000\t10.0.0.2\t80\t6\thttp\t"
        "0.2\t50\t120\t3\t2\t170\t200\tShADadf\t"
        "64\t128\t64240\t29200\t40\t140\t"
        "4\t1\t0\t0\t0\t27\t27\t27\t0\t0\t0\t0\t180.0\t150.0\n",
        encoding="utf-8",
    )
    rows = list(read_conn_log(conn_log))
    df = convert_rows_to_dataframe(rows, MEAN)
    assert list(df.columns) == IDENTIFIER_COLS + FEATURE_COLS
    assert df.loc[0, "MIN_TTL"] == 64.0
    assert df.loc[0, "MAX_TTL"] == 128.0
    assert df.loc[0, "TCP_WIN_MAX_IN"] == 64240.0
    assert df.loc[0, "DURATION_IN"] == 180.0
    assert df.loc[0, "DURATION_OUT"] == 150.0
