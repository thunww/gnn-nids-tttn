"""Sinh fixture Zeek conn.log + manifest cho B0/S1-S4 (offline smoke, KHONG phai tan cong that).

    python src/lab/generate_fixtures.py --out data/lab --window-size 64
"""

from __future__ import annotations

import argparse
import hashlib
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from lab.manifest import LabManifest, TimeWindow, default_topology
from lab.taxonomy import SCENARIO_SPEC


def _line(
    ts: float,
    uid: str,
    src: str,
    sport: int,
    dst: str,
    dport: int,
    history: str = "ShADadf",
    proto: str = "tcp",
    ip_proto: int = 6,
) -> str:
    return (
        f"{ts:.3f}\t{uid}\t{src}\t{sport}\t{dst}\t{dport}\t{proto}\t{ip_proto}\t"
        f"0.20\t180\t240\t4\t5\t280\t400\t{history}"
    )


def _write_scenario(
    out_root: Path,
    scenario_id: str,
    *,
    window_size: int,
    split: str = "lab-test",
    n_pre: int = 40,
    n_attack: int = 80,
    n_post: int = 40,
) -> Path:
    topo = default_topology()
    attacker, victim = topo["attacker_ip"], topo["victim_ip"]
    capture_id = f"{scenario_id.lower()}_{split}_fixture01"
    run_id = f"{capture_id}_eval"
    cap_dir = out_root / capture_id
    cap_dir.mkdir(parents=True, exist_ok=True)

    # ports theo kich ban
    if scenario_id == "B0":
        attack_ports: list[int] = []
        benign_ports = [80, 443, 22]
    elif scenario_id == "S1":
        attack_ports = [21]
        benign_ports = [80]
    elif scenario_id == "S2":
        attack_ports = [22]
        benign_ports = [80]
    elif scenario_id == "S3":
        attack_ports = [80]  # UDP/80, hinh LOIC-UDP
        benign_ports = [443]
    elif scenario_id == "S4":
        attack_ports = [80]
        benign_ports = [443]
    else:
        raise ValueError(scenario_id)

    t0 = 1_700_000_000.0
    pre_end = t0 + n_pre
    atk_end = pre_end + n_attack
    post_end = atk_end + n_post

    windows = [
        TimeWindow(t0, pre_end - 0.001, "Benign", "pre", dst_ports=benign_ports, notes="nen truoc"),
    ]
    if scenario_id == "B0":
        windows = [
            TimeWindow(t0, post_end, "Benign", "pre", dst_ports=benign_ports, notes="toan benign"),
        ]
    else:
        windows.append(
            TimeWindow(pre_end, atk_end - 0.001, "Attack", "attack", dst_ports=attack_ports, notes="phase tan cong")
        )
        windows.append(
            TimeWindow(atk_end, post_end, "Benign", "post", dst_ports=benign_ports, notes="nen sau")
        )

    header = (
        "#fields\tts\tuid\tid.orig_h\tid.orig_p\tid.resp_h\tid.resp_p\t"
        "proto\tip_proto\tduration\torig_bytes\tresp_bytes\torig_pkts\tresp_pkts\t"
        "orig_ip_bytes\tresp_ip_bytes\thistory"
    )
    lines = [header]
    uid = 0
    # pre benign (victim<-other or attacker web)
    for i in range(n_pre):
        uid += 1
        dport = benign_ports[i % len(benign_ports)]
        lines.append(_line(t0 + i, f"Cpre{uid}", attacker, 30000 + i, victim, dport, "ShADadf"))
    if scenario_id != "B0":
        for i in range(n_attack):
            uid += 1
            if scenario_id == "S3":
                dport = attack_ports[0]
                lines.append(
                    _line(
                        pre_end + i * 0.5,
                        f"Catk{uid}",
                        attacker,
                        40000 + i,
                        victim,
                        dport,
                        "D",
                        proto="udp",
                        ip_proto=17,
                    )
                )
                continue
            elif scenario_id in ("S1", "S2"):
                dport = attack_ports[0]
                hist = "ShR"  # auth fail-ish
            else:
                dport = attack_ports[0]
                hist = "ShADadAd"
            lines.append(_line(pre_end + i * 0.5, f"Catk{uid}", attacker, 40000 + i, victim, dport, hist))
        for i in range(n_post):
            uid += 1
            dport = benign_ports[i % len(benign_ports)]
            lines.append(_line(atk_end + i, f"Cpost{uid}", attacker, 50000 + i, victim, dport, "ShADadf"))
    else:
        for i in range(n_attack + n_post):
            uid += 1
            dport = benign_ports[i % len(benign_ports)]
            lines.append(_line(pre_end + i, f"Cb0{uid}", attacker, 35000 + i, victim, dport, "ShADadf"))

    conn_path = cap_dir / "conn.log"
    text = "\n".join(lines) + "\n"
    conn_path.write_text(text, encoding="utf-8")
    digest = hashlib.sha256(text.encode()).hexdigest()

    manifest = LabManifest(
        capture_id=capture_id,
        scenario_id=scenario_id,
        run_id=run_id,
        split=split,
        attacker_ip=attacker,
        victim_ip=victim,
        monitor_ip=topo["monitor_ip"],
        mode="zeek_replay",
        model_bundle="runs/nf-cse-cic-ids2018-v2/multiclass/graphsage_cb_seed42/best_bundle.pt",
        window_size=window_size,
        tools={"generator": "src/lab/generate_fixtures.py", "note": "SYNTHETIC — not live attack"},
        limits={"n_pre": n_pre, "n_attack": n_attack, "n_post": n_post},
        windows=windows,
        notes=SCENARIO_SPEC[scenario_id]["notes"] + " | Fixture offline de khoi dong protocol Phase 05.",
    )
    manifest.save(cap_dir / "manifest.json")
    (cap_dir / "checksums.txt").write_text(f"conn.log sha256={digest}\n", encoding="utf-8")
    (cap_dir / "README.md").write_text(
        f"# {capture_id}\n\nSynthetic Zeek replay fixture for **{scenario_id}** "
        f"({SCENARIO_SPEC[scenario_id]['title']}).\n\n"
        f"Mode: `zeek_replay` — **không** phải bằng chứng tấn công live.\n",
        encoding="utf-8",
    )
    return cap_dir


def main(argv=None) -> int:
    p = argparse.ArgumentParser()
    p.add_argument("--out", type=Path, default=Path("data/lab"))
    p.add_argument("--window-size", type=int, default=64)
    p.add_argument("--scenarios", nargs="+", default=["B0", "S1", "S2", "S3", "S4"])
    args = p.parse_args(argv)
    created = []
    for sid in args.scenarios:
        path = _write_scenario(args.out, sid, window_size=args.window_size)
        created.append(str(path))
        print("created", path)
    (args.out / "INDEX.md").write_text(
        "# Lab fixtures\n\n" + "\n".join(f"- `{c}`" for c in created) + "\n",
        encoding="utf-8",
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
