"""L7_PROTO va truong DNS/FTP lay tu log Zeek, khop ma nDPI cua tap NetFlow."""

from __future__ import annotations

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))

from api.zeek_convert import ZeekAux, convert_row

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
