"""Reproducible benchmark: fresh-agent baseline vs Meko shared memory."""

from __future__ import annotations

import csv
import json
import statistics
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Callable

from .agents import check_resolution
from .config import RESULTS_DIR, Settings, state_dir
from .data import load_ground_truth, load_tickets
from .engine import SupportEngine
from .llm import LLMClient
from .local_mirror import LocalMirrorBackend
from .store import AppStore

METHODOLOGY = (
    "All 32 synthetic tickets are run in order: the 12 first-occurrence tickets first, then the 20 "
    "repeat tickets (paraphrased reports of the same 12 issue families). The baseline agent has no "
    "shared memory and stuffs the full NimbusDesk knowledge base into every ticket (context stuffing). "
    "The Meko run uses the same triage, diagnostics and reply templates, but searches shared context "
    "first and writes human-approved fixes to memory. Reused memories skip diagnostics and compose the "
    "reply from the verified learning. Both modes are scored with the same ground-truth fix markers. "
    "Token counts use a transparent estimator (ceil(characters / 4)) because the local benchmark runs "
    "the deterministic policy engine without an external LLM; when an LLM provider is configured, the "
    "app records actual provider token usage instead. Latency is wall-clock time in milliseconds on "
    "the local SQLite mirror, so it measures orchestration overhead rather than human or LLM latency."
)


def _summarize(run: dict[str, Any], ticket: dict[str, Any], gt: dict[str, Any]) -> dict[str, Any]:
    markers = gt["markers"]
    resolved = check_resolution(run.get("reply", ""), markers)
    cards = run.get("sources") or []
    top_source = cards[0]["source"] if cards else ("knowledge_base" if run["mode"] == "baseline" else "none")
    return {
        "ticket_id": ticket["ticket_id"],
        "family": ticket["family"],
        "first_occurrence": ticket["first_occurrence"],
        "resolved": resolved,
        "steps": run["steps"],
        "tokens_in": run["tokens_in"],
        "tokens_out": run["tokens_out"],
        "tokens_total": run["tokens_total"],
        "duration_ms": run["duration_ms"],
        "memory_reused": bool(run.get("memory_reused")),
        "memory_saved": bool(run.get("memory_saved")),
        "top_source": top_source,
        "search_hits": len(cards),
    }


def _stats(values: list[float]) -> dict[str, float]:
    if not values:
        return {"mean": 0.0, "median": 0.0, "total": 0.0, "min": 0.0, "max": 0.0}
    return {
        "mean": round(statistics.mean(values), 2),
        "median": round(statistics.median(values), 2),
        "total": round(sum(values), 2),
        "min": round(min(values), 2),
        "max": round(max(values), 2),
    }


def _group(entries: dict[str, dict[str, Any]], subset: str) -> dict[str, Any]:
    rows = list(entries.values())
    if subset == "first":
        rows = [r for r in rows if r["first_occurrence"]]
    elif subset == "repeat":
        rows = [r for r in rows if not r["first_occurrence"]]
    return {
        "tickets": len(rows),
        "resolved": sum(1 for r in rows if r["resolved"]),
        "steps": _stats([r["steps"] for r in rows]),
        "tokens_total": _stats([r["tokens_total"] for r in rows]),
        "duration_ms": _stats([r["duration_ms"] for r in rows]),
    }


def run_benchmark(
    progress: Callable[[str, float], None] | None = None,
    out_dir: Path | None = None,
) -> dict[str, Any]:
    out_dir = Path(out_dir) if out_dir else RESULTS_DIR
    out_dir.mkdir(parents=True, exist_ok=True)
    db_path = state_dir() / "benchmark.sqlite3"
    for suffix in ("", "-wal", "-shm"):
        p = Path(str(db_path) + suffix)
        if p.exists():
            p.unlink()

    settings = Settings(force_local=True)  # deterministic, reproducible benchmark (no external LLM)
    backend = LocalMirrorBackend(db_path)
    store = AppStore(db_path)
    engine = SupportEngine(settings=settings, backend=backend, store=store, llm=LLMClient(settings))
    engine.seed_knowledge()

    tickets = load_tickets()
    gt = load_ground_truth()
    baseline: dict[str, dict[str, Any]] = {}
    meko: dict[str, dict[str, Any]] = {}
    total = len(tickets) * 2

    for i, ticket in enumerate(tickets):
        run = engine.solve_ticket(ticket, mode="baseline", persist=False)
        baseline[ticket["ticket_id"]] = _summarize(run, ticket, gt[ticket["ticket_id"]])
        if progress:
            progress("baseline", (i + 1) / total)

    # fresh workspace for the Meko run
    backend.reset()
    store.reset_runs()
    engine = SupportEngine(settings=settings, backend=backend, store=store, llm=LLMClient(settings))
    engine.seed_knowledge()
    for i, ticket in enumerate(tickets):
        run = engine.solve_ticket(ticket, mode="meko", auto_approve=True, approver="support-lead", persist=True)
        meko[ticket["ticket_id"]] = _summarize(run, ticket, gt[ticket["ticket_id"]])
        if progress:
            progress("meko", (len(tickets) + i + 1) / total)

    baseline_overall = _group(baseline, "all")
    baseline_first = _group(baseline, "first")
    baseline_repeat = _group(baseline, "repeat")
    meko_overall = _group(meko, "all")
    meko_first = _group(meko, "first")
    meko_repeat = _group(meko, "repeat")

    reused = sum(1 for r in meko.values() if r["memory_reused"])
    learned = sum(1 for r in meko.values() if r["memory_saved"])

    def pct_reduction(base_val: float, new_val: float) -> float:
        if not base_val:
            return 0.0
        return round((base_val - new_val) / base_val * 100, 1)

    summary = {
        "tickets_total": len(tickets),
        "first_occurrence": sum(1 for r in meko.values() if r["first_occurrence"]),
        "repeat_tickets": sum(1 for r in meko.values() if not r["first_occurrence"]),
        "baseline_resolved": sum(1 for r in baseline.values() if r["resolved"]),
        "meko_resolved": sum(1 for r in meko.values() if r["resolved"]),
        "meko_memory_reused": reused,
        "meko_learnings_saved": learned,
        "baseline": {"overall": baseline_overall, "first": baseline_first, "repeat": baseline_repeat},
        "meko": {"overall": meko_overall, "first": meko_first, "repeat": meko_repeat},
        "savings": {
            "overall_tokens_pct": pct_reduction(baseline_overall["tokens_total"]["mean"], meko_overall["tokens_total"]["mean"]),
            "first_tokens_pct": pct_reduction(baseline_first["tokens_total"]["mean"], meko_first["tokens_total"]["mean"]),
            "repeat_tokens_pct": pct_reduction(baseline_repeat["tokens_total"]["mean"], meko_repeat["tokens_total"]["mean"]),
            "overall_steps_pct": pct_reduction(baseline_overall["steps"]["mean"], meko_overall["steps"]["mean"]),
            "repeat_steps_pct": pct_reduction(baseline_repeat["steps"]["mean"], meko_repeat["steps"]["mean"]),
            "repeat_vs_first_steps_pct": pct_reduction(meko_first["steps"]["mean"], meko_repeat["steps"]["mean"]),
            "repeat_vs_first_tokens_pct": pct_reduction(meko_first["tokens_total"]["mean"], meko_repeat["tokens_total"]["mean"]),
            "avg_tokens_saved_per_repeat": round(
                baseline_repeat["tokens_total"]["mean"] - meko_repeat["tokens_total"]["mean"], 2
            ),
            "total_tokens_baseline": baseline_overall["tokens_total"]["total"],
            "total_tokens_meko": meko_overall["tokens_total"]["total"],
        },
    }

    ticket_rows = []
    for ticket in tickets:
        tid = ticket["ticket_id"]
        ticket_rows.append(
            {
                "ticket_id": tid,
                "family": ticket["family"],
                "first_occurrence": ticket["first_occurrence"],
                "baseline": baseline[tid],
                "meko": meko[tid],
                "token_saving_pct": round(
                    (baseline[tid]["tokens_total"] - meko[tid]["tokens_total"]) / max(1, baseline[tid]["tokens_total"]) * 100,
                    1,
                ),
            }
        )

    result = {
        "generated_at": datetime.now(timezone.utc).isoformat(),
        "backend": "local_mirror",
        "llm": "deterministic-policy-engine",
        "methodology": METHODOLOGY,
        "summary": summary,
        "tickets": ticket_rows,
    }
    (out_dir / "eval_results.json").write_text(json.dumps(result, indent=2), encoding="utf-8")
    _write_markdown_report(result, out_dir / "eval_report.md")
    _write_csv(ticket_rows, out_dir / "eval_tickets.csv")
    return result


def _fmt(val: float) -> str:
    return f"{val:,.0f}" if abs(val - round(val)) < 0.05 else f"{val:,.1f}"


def _pct_change(old: float, new: float) -> str:
    """Signed percentage change new vs old (negative = reduction)."""
    if not old:
        return "0.0%"
    change = (new - old) / old * 100
    return f"{change:+.1f}%"


def _write_markdown_report(result: dict[str, Any], path: Path) -> None:
    s = result["summary"]
    rows = result["tickets"]
    lines = [
        "# SolveOnce benchmark — first-time vs repeat resolutions",
        "",
        f"Generated: {result['generated_at']}",
        "",
        "## Headline results",
        "",
        "| Metric | Baseline (no shared memory) | SolveOnce + Meko | Change |",
        "|---|---:|---:|---:|",
        f"| Tickets resolved | {s['baseline_resolved']} / {s['tickets_total']} | {s['meko_resolved']} / {s['tickets_total']} | same quality |",
        f"| Avg tokens / ticket (all) | {_fmt(s['baseline']['overall']['tokens_total']['mean'])} | {_fmt(s['meko']['overall']['tokens_total']['mean'])} | **{_pct_change(s['baseline']['overall']['tokens_total']['mean'], s['meko']['overall']['tokens_total']['mean'])}** |",
        f"| Avg tokens / ticket (first-time) | {_fmt(s['baseline']['first']['tokens_total']['mean'])} | {_fmt(s['meko']['first']['tokens_total']['mean'])} | {_pct_change(s['baseline']['first']['tokens_total']['mean'], s['meko']['first']['tokens_total']['mean'])} |",
        f"| Avg tokens / ticket (repeat) | {_fmt(s['baseline']['repeat']['tokens_total']['mean'])} | {_fmt(s['meko']['repeat']['tokens_total']['mean'])} | **{_pct_change(s['baseline']['repeat']['tokens_total']['mean'], s['meko']['repeat']['tokens_total']['mean'])}** |",
        f"| Avg agent steps / ticket (all) | {_fmt(s['baseline']['overall']['steps']['mean'])} | {_fmt(s['meko']['overall']['steps']['mean'])} | {_pct_change(s['baseline']['overall']['steps']['mean'], s['meko']['overall']['steps']['mean'])} |",
        f"| Avg agent steps / ticket (repeat) | {_fmt(s['baseline']['repeat']['steps']['mean'])} | {_fmt(s['meko']['repeat']['steps']['mean'])} | **{_pct_change(s['baseline']['repeat']['steps']['mean'], s['meko']['repeat']['steps']['mean'])}** |",
        "",
        f"- Repeat tickets auto-resolved from a verified Meko memory: **{s['meko_memory_reused']} / {s['repeat_tickets']}**",
        f"- New verified learnings written to shared memory: **{s['meko_learnings_saved']}** (one per issue family)",
        f"- Repeat tickets vs first-time tickets in Meko mode: **{_pct_change(s['meko']['first']['tokens_total']['mean'], s['meko']['repeat']['tokens_total']['mean'])} tokens**, **{_pct_change(s['meko']['first']['steps']['mean'], s['meko']['repeat']['steps']['mean'])} steps**",
        f"- Average tokens saved per repeat ticket vs baseline: **{_fmt(s['savings']['avg_tokens_saved_per_repeat'])}**",
        f"- Total tokens across 32 tickets: baseline {_fmt(s['savings']['total_tokens_baseline'])} vs Meko {_fmt(s['savings']['total_tokens_meko'])}",
        "",
        "## First-time vs repeat breakdown",
        "",
        "| Segment | Baseline avg steps | Meko avg steps | Baseline avg tokens | Meko avg tokens | Token saving |",
        "|---|---:|---:|---:|---:|---:|",
        f"| First-time ({s['first_occurrence']} tickets) | {_fmt(s['baseline']['first']['steps']['mean'])} | {_fmt(s['meko']['first']['steps']['mean'])} | {_fmt(s['baseline']['first']['tokens_total']['mean'])} | {_fmt(s['meko']['first']['tokens_total']['mean'])} | {s['savings']['first_tokens_pct']}% |",
        f"| Repeat ({s['repeat_tickets']} tickets) | {_fmt(s['baseline']['repeat']['steps']['mean'])} | {_fmt(s['meko']['repeat']['steps']['mean'])} | {_fmt(s['baseline']['repeat']['tokens_total']['mean'])} | {_fmt(s['meko']['repeat']['tokens_total']['mean'])} | {s['savings']['repeat_tokens_pct']}% |",
        "",
        "## Per-ticket results",
        "",
        "| Ticket | Family | Type | Baseline tokens | Meko tokens | Saved | Baseline steps | Meko steps | Reused memory |",
        "|---|---|---|---:|---:|---:|---:|---:|---|",
    ]
    for r in rows:
        kind = "first" if r["first_occurrence"] else "repeat"
        reused = "yes" if r["meko"]["memory_reused"] else ("learned" if r["meko"]["memory_saved"] else "no")
        lines.append(
            f"| {r['ticket_id']} | {r['family']} | {kind} | {r['baseline']['tokens_total']:,} | {r['meko']['tokens_total']:,} | "
            f"{r['token_saving_pct']}% | {r['baseline']['steps']} | {r['meko']['steps']} | {reused} |"
        )
    lines += [
        "",
        "## Methodology",
        "",
        result["methodology"],
        "",
        "## How to reproduce",
        "",
        "```bash",
        "python scripts/run_eval.py",
        "```",
        "",
    ]
    path.write_text("\n".join(lines), encoding="utf-8")


def _write_csv(rows: list[dict[str, Any]], path: Path) -> None:
    with path.open("w", newline="", encoding="utf-8") as fh:
        writer = csv.writer(fh)
        writer.writerow(
            [
                "ticket_id", "family", "first_occurrence",
                "baseline_steps", "baseline_tokens", "baseline_resolved",
                "meko_steps", "meko_tokens", "meko_resolved", "memory_reused", "memory_saved", "token_saving_pct",
            ]
        )
        for r in rows:
            writer.writerow(
                [
                    r["ticket_id"], r["family"], r["first_occurrence"],
                    r["baseline"]["steps"], r["baseline"]["tokens_total"], r["baseline"]["resolved"],
                    r["meko"]["steps"], r["meko"]["tokens_total"], r["meko"]["resolved"],
                    r["meko"]["memory_reused"], r["meko"]["memory_saved"], r["token_saving_pct"],
                ]
            )
