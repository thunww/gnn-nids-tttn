"""Anh xa kich ban lab -> nhan CSE-CIC multiclass / binary. Khong suy lop tu cong khi khong du bang chung."""

from __future__ import annotations

# CSE-CIC multiclass ids (contract.json)
CSE_CIC_CLASS = {
    "Benign": 0,
    "Bot": 1,
    "Brute Force -Web": 2,
    "Brute Force -XSS": 3,
    "DDOS attack-HOIC": 4,
    "DDOS attack-LOIC-UDP": 5,
    "DDoS attacks-LOIC-HTTP": 6,
    "DoS attacks-GoldenEye": 7,
    "DoS attacks-Hulk": 8,
    "DoS attacks-SlowHTTPTest": 9,
    "DoS attacks-Slowloris": 10,
    "FTP-BruteForce": 11,
    "Infilteration": 12,
    "SQL Injection": 13,
    "SSH-Bruteforce": 14,
}

# scenario_id -> quy tac danh gia
# multiclass_target: id lop ky vong neu nam trong taxonomy train; None = chi danh gia binary
SCENARIO_SPEC = {
    "B0": {
        "title": "Benign background",
        "multiclass_target": 0,
        "binary_target": 0,  # 0=Benign, 1=Attack
        "supported_multiclass": True,
        "notes": "Do false positive tren traffic hop le.",
    },
    "S1": {
        "title": "FTP brute-force",
        "multiclass_target": 11,  # FTP-BruteForce
        "binary_target": 1,
        "supported_multiclass": True,
        "notes": "Hydra/medusa FTP toi cong 21.",
    },
    "S2": {
        "title": "SSH brute-force",
        "multiclass_target": 14,  # SSH-Bruteforce
        "binary_target": 1,
        "supported_multiclass": True,
        "notes": "Hydra SSH toi cong 22.",
    },
    "S3": {
        "title": "Controlled port scan",
        "multiclass_target": None,  # KHONG co lop Reconnaissance trong CSE-CIC checkpoint
        "binary_target": 1,
        "supported_multiclass": False,
        "notes": (
            "OOD multiclass: checkpoint khong co lop scan/recon. "
            "Chi bao cao binary is_attack; khong doi ten lop khac thanh Reconnaissance."
        ),
    },
    "S4": {
        "title": "HTTP DoS (bounded)",
        "multiclass_target": 8,  # DoS attacks-Hulk -- lop DoS HTTP gan nhat trong taxonomy
        "binary_target": 1,
        "supported_multiclass": True,
        "notes": (
            "Lab DoS 1 nguon, gioi han toc do. Multiclass doi chieu Hulk nhu proxy DoS HTTP; "
            "khong goi la DDoS."
        ),
        "alt_multiclass_targets": [6, 7, 8, 9, 10],  # bat ky lop DoS* deu tinh dung loai ho
    },
}


def class_name(cid: int | None) -> str:
    if cid is None:
        return "UNSUPPORTED"
    for name, i in CSE_CIC_CLASS.items():
        if i == cid:
            return name
    return str(cid)
