"""Sinh fixture (neu thieu) va danh gia tat ca capture trong data/lab.

    python src/lab/run_all_fixtures.py
"""

from __future__ import annotations

import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from lab.evaluate_run import evaluate_capture
from lab.generate_fixtures import main as gen_main

ROOT = Path(__file__).resolve().parents[2]
LAB = ROOT / "data" / "lab"
OUT = ROOT / "results" / "graduation" / "lab"


def main() -> int:
    if not any(LAB.glob("*/manifest.json")):
        gen_main(["--out", str(LAB), "--window-size", "64"])

    bundle = ROOT / "runs/nf-cse-cic-ids2018-v2/multiclass/graphsage_cb_seed42/best_bundle.pt"
    processed = ROOT / "data/processed_v2"
    OUT.mkdir(parents=True, exist_ok=True)

    summary = []
    for manifest in sorted(LAB.glob("*/manifest.json")):
        cap = manifest.parent
        print(f"=== evaluate {cap.name} ===")
        try:
            m = evaluate_capture(cap, processed, bundle, device="cpu")
        except Exception as exc:
            m = {"capture_id": cap.name, "error": str(exc)}
            print("ERROR", exc)
        summary.append(m)
        (OUT / f"{cap.name}_metrics.json").write_text(
            json.dumps(m, indent=2, ensure_ascii=False, default=str), encoding="utf-8"
        )

    (OUT / "summary.json").write_text(json.dumps(summary, indent=2, ensure_ascii=False, default=str), encoding="utf-8")

    # bang markdown ngan
    lines = [
        "# Phase 05 fixture evaluation summary",
        "",
        "| Capture | Scenario | Binary F1 | TP/FP/FN | Multiclass | Detected |",
        "|---|---|---:|---|---|---|",
    ]
    for m in summary:
        if m.get("error"):
            lines.append(f"| {m.get('capture_id')} | — | ERR | {m['error'][:40]} | — | — |")
            continue
        b = m.get("binary") or {}
        mc = m.get("multiclass") or {}
        mc_s = "skip" if mc.get("skipped") else f"exact={mc.get('accuracy_exact', 0):.2f}"
        lines.append(
            f"| {m['capture_id']} | {m['scenario_id']} | {b.get('f1', 0):.3f} | "
            f"{b.get('tp')}/{b.get('fp')}/{b.get('fn')} | {mc_s} | {m.get('detected_scenario')} |"
        )
    (OUT / "SUMMARY.md").write_text("\n".join(lines) + "\n", encoding="utf-8")
    print("wrote", OUT / "SUMMARY.md")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
