"""Headless UI smoke test for app.py using Streamlit's AppTest (no browser needed).

Runs against a throw-away state directory and the local Meko-compatible mirror, so it
never touches your real .solveonce state or Meko Cloud.

    python scripts/smoke_ui.py
"""
from __future__ import annotations

import os
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
os.environ["SOLVEONCE_STATE_DIR"] = tempfile.mkdtemp(prefix="solveonce-smoke-")
os.environ.pop("MEKO_API_KEY", None)
os.environ["MEKO_FORCE_LOCAL"] = "1"

from streamlit.testing.v1 import AppTest  # noqa: E402

PAGES = ["Dashboard", "Solve Ticket", "Ticket Queue", "Memory & Learnings", "Knowledge Base", "Benchmark", "Trace Explorer", "About"]


def by_label(items, label, contains=False):
    for it in items:
        text = str(getattr(it, "label", ""))
        if (label in text) if contains else (text == label):
            return it
    raise AssertionError(f"widget not found: {label!r} in {[getattr(i, 'label', None) for i in items]}")


def click(at: AppTest, text: str) -> None:
    by_label(at.button, text, contains=True).click().run()
    assert not at.exception, at.exception


def goto(at: AppTest, page: str) -> None:
    # Drive the page via session_state (same key the sidebar radio writes) — robust in AppTest.
    at.session_state["page"] = page
    at.run()
    assert not at.exception, (page, at.exception)


def main() -> None:
    at = AppTest.from_file(str(ROOT / "app.py"), default_timeout=120)
    at.run()
    assert not at.exception, at.exception

    for page in PAGES:
        goto(at, page)
        print(f"page ok: {page}")

    goto(at, "Solve Ticket")
    # --- cold ticket, approval gate on
    ticket_box = at.selectbox[0]
    assert "TCK-1001" in str(ticket_box.value), ticket_box.value
    click(at, "Solve ticket")
    run = at.session_state["last_run"]
    assert run["status"] == "awaiting_approval", run["status"]
    assert run["steps"] == 8, run["steps"]
    print(f"cold pending ok: {run['ticket_id']} status={run['status']} steps={run['steps']} tokens={run['tokens_total']}")
    assert run["ticket_id"] == "TCK-1001" and run["tokens_total"] == 2691

    click(at, "Approve & save learning")
    run = at.session_state["last_run"]
    assert run["status"] == "solved" and run["memory_saved"], run["status"]
    assert run["steps"] == 11, run["steps"]
    print(f"approved ok: steps={run['steps']} tokens={run['tokens_total']} memory_saved={run['memory_saved']}")

    # --- repeat ticket reuses the learning
    at.session_state["solve_segment"] = "Repeat tickets (warm · 20)"
    at.session_state["selected_ticket_id"] = "TCK-1013"
    at.run()
    assert not at.exception, at.exception
    ticket_box = at.selectbox[0]
    assert ticket_box.value == "TCK-1013", ticket_box.value
    click(at, "Solve ticket")
    run = at.session_state["last_run"]
    assert run["ticket_id"] == "TCK-1013", run["ticket_id"]
    assert run["status"] == "solved" and run["memory_reused"], run["status"]
    assert run["steps"] == 6, run["steps"]
    assert len(run["sources"]) >= 1
    print(f"warm reuse ok: ticket={run['ticket_id']} steps={run['steps']} tokens={run['tokens_total']} reused={run['memory_reused']}")

    # --- baseline comparison on the same ticket
    click(at, "Compare with baseline")
    baseline = at.session_state["baseline_run"]
    assert baseline["mode"] == "baseline" and baseline["tokens_total"] > 8000, baseline.get("tokens_total")
    print(f"baseline compare ok: steps={baseline['steps']} tokens={baseline['tokens_total']}")

    # --- reject path saves nothing
    at.session_state["solve_segment"] = "First occurrences (cold · 12)"
    at.session_state["selected_ticket_id"] = "TCK-1002"
    at.run()
    at.selectbox[0].set_value("TCK-1002").run()
    assert not at.exception, at.exception
    click(at, "Solve ticket")
    assert at.session_state["last_run"]["status"] == "awaiting_approval"
    click(at, "Reject & escalate")
    run = at.session_state["last_run"]
    assert run["status"] == "escalated" and not run.get("memory_saved"), run["status"]
    print(f"reject ok: {run['ticket_id']} status={run['status']} memory_saved={run.get('memory_saved')}")

    # --- custom ticket
    at.session_state["solve_source"] = "Write a custom ticket"
    at.run()
    assert not at.exception, at.exception
    click(at, "Solve ticket")
    run = at.session_state["last_run"]
    assert run["ticket_id"].startswith("CUST-"), run["ticket_id"]
    print(f"custom ticket ok: {run['ticket_id']} family={run['family']} status={run['status']}")

    # --- benchmark page re-run
    goto(at, "Benchmark")
    click(at, "Run benchmark now")
    assert not at.exception, at.exception
    print("benchmark rerun ok")

    print("\nALL UI SMOKE CHECKS PASSED")


if __name__ == "__main__":
    try:
        main()
    except AssertionError as exc:
        print(f"SMOKE FAILED: {exc}", file=sys.stderr)
        raise
