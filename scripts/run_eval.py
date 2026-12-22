"""Run the reproducible baseline vs Meko benchmark and print the headline table."""

from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from solveonce.evaluation import run_benchmark


def main() -> int:
    def progress(phase: str, pct: float) -> None:
        print(f"\r[{phase:8s}] {pct * 100:5.1f}%", end="", flush=True)

    result = run_benchmark(progress=progress)
    print("\n")
    s = result["summary"]
    print("=" * 72)
    print("SolveOnce benchmark — baseline vs Meko shared memory")
    print("=" * 72)
    print(f"Tickets: {s['tickets_total']} ({s['first_occurrence']} first-time, {s['repeat_tickets']} repeat)")
    print(f"Resolved: baseline {s['baseline_resolved']}/{s['tickets_total']} · Meko {s['meko_resolved']}/{s['tickets_total']}")
    print(f"Repeat tickets auto-resolved from memory: {s['meko_memory_reused']}/{s['repeat_tickets']}")
    print(f"Learnings saved: {s['meko_learnings_saved']}")
    print("-" * 72)
    b, m = s["baseline"]["overall"], s["meko"]["overall"]
    print(f"Avg tokens/ticket (all):     baseline {b['tokens_total']['mean']:>9,.1f}  |  Meko {m['tokens_total']['mean']:>9,.1f}  |  -{s['savings']['overall_tokens_pct']}%")
    br, mr = s["baseline"]["repeat"], s["meko"]["repeat"]
    print(f"Avg tokens/ticket (repeat):  baseline {br['tokens_total']['mean']:>9,.1f}  |  Meko {mr['tokens_total']['mean']:>9,.1f}  |  -{s['savings']['repeat_tokens_pct']}%")
    print(f"Avg steps/ticket (repeat):   baseline {br['steps']['mean']:>9,.1f}  |  Meko {mr['steps']['mean']:>9,.1f}  |  -{s['savings']['repeat_steps_pct']}%")
    print("-" * 72)
    print(f"Wrote results/eval_results.json, results/eval_report.md, results/eval_tickets.csv")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
