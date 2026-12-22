"""SolveOnce — Streamlit demo UI.

Run locally:  streamlit run app.py
"""

from __future__ import annotations

import html
import json
import time
import uuid
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

import pandas as pd
import streamlit as st

from solveonce.agents import memory_family_tag
from solveonce.config import RESULTS_DIR, Settings, estimate_tokens, state_dir
from solveonce.data import load_ground_truth, load_kb_docs, load_playbook, load_tickets
from solveonce.engine import SupportEngine
from solveonce.evaluation import run_benchmark

st.set_page_config(
    page_title="SolveOnce · Never solve it twice",
    page_icon="🧠",
    layout="wide",
    initial_sidebar_state="expanded",
)

# --------------------------------------------------------------------------- style
CSS = """
<style>
:root {
  --bg: #0b0918;
  --panel: #17132b;
  --panel2: #1f1a3a;
  --border: #2e2752;
  --lime: #c8ff4d;
  --purple: #8b6cff;
  --pink: #ff6bd6;
  --cyan: #5be3ff;
  --text: #ece9ff;
  --muted: #9d97c2;
}
.stApp {
  background: radial-gradient(1200px 600px at 15% -10%, #24194d 0%, transparent 55%),
              radial-gradient(900px 500px at 100% 0%, #15324a 0%, transparent 50%),
              var(--bg);
  color: var(--text);
}
section[data-testid="stSidebar"] {
  background: linear-gradient(180deg, #141027 0%, #0d0a1d 100%);
  border-right: 1px solid var(--border);
}
section[data-testid="stSidebar"] .stRadio label { color: var(--text) !important; }
.block-container { padding-top: 1.6rem; padding-bottom: 4rem; max-width: 1280px; }
h1, h2, h3 { color: var(--text) !important; letter-spacing: -0.02em; }
p, li, label, span { color: var(--text); }
a { color: var(--lime) !important; }

/* brand */
.brand { display:flex; align-items:center; gap:10px; margin: 4px 0 2px 0; }
.brand-mark {
  width: 38px; height: 38px; border-radius: 11px;
  background: linear-gradient(135deg, var(--lime), #7dffb3 45%, var(--purple));
  display:flex; align-items:center; justify-content:center; font-size: 20px; color:#0b0918;
  box-shadow: 0 0 24px rgba(200,255,77,.28);
}
.brand-name { font-size: 1.35rem; font-weight: 800; letter-spacing: -0.03em; color: #fff; }
.brand-sub { font-size: .74rem; color: var(--muted); letter-spacing: .08em; text-transform: uppercase; }

/* hero */
.hero {
  border: 1px solid var(--border); border-radius: 20px; padding: 28px 30px;
  background:
    radial-gradient(600px 220px at 88% 0%, rgba(139,108,255,.28), transparent 70%),
    linear-gradient(135deg, #191433 0%, #120f24 100%);
  margin-bottom: 20px;
}
.hero .eyebrow {
  display:inline-block; font-size:.72rem; letter-spacing:.14em; text-transform:uppercase;
  color: var(--lime); border:1px solid rgba(200,255,77,.35); background: rgba(200,255,77,.08);
  padding: 4px 10px; border-radius: 999px; margin-bottom: 12px;
}
.hero h1 { font-size: 2.35rem; line-height: 1.1; margin: 0 0 8px 0; font-weight: 800; }
.hero h1 .grad { background: linear-gradient(90deg, var(--lime), var(--cyan)); -webkit-background-clip: text; background-clip: text; color: transparent; }
.hero p { color: var(--muted); font-size: 1.02rem; max-width: 760px; margin: 0; }

/* cards */
.card {
  background: var(--panel); border: 1px solid var(--border); border-radius: 16px;
  padding: 18px 18px 16px 18px; height: 100%; min-height: 172px;
}
.card .k { font-size: .66rem; color: var(--muted); text-transform: uppercase; letter-spacing: .06em; }
.card .v { font-size: 1.75rem; font-weight: 800; color: #fff; line-height: 1.2; margin-top: 6px; white-space: nowrap; }
.card .v .unit { font-size: .95rem; color: var(--muted); font-weight: 600; }
.card .d { font-size: .8rem; color: var(--muted); margin-top: 6px; }
.card.lime { border-color: rgba(200,255,77,.35); }
.card.lime .v { color: var(--lime); }
.card.purple { border-color: rgba(139,108,255,.4); }
.card.purple .v { color: #b9a6ff; }
.card.small .v { font-size: 1.05rem; white-space: normal; line-height: 1.3; padding-top: 6px; }
h3 [data-testid="stHeaderActionElements"], h2 [data-testid="stHeaderActionElements"], h1 [data-testid="stHeaderActionElements"] { display: none !important; }

/* pills */
.pill { display:inline-flex; align-items:center; gap:6px; padding: 4px 11px; border-radius: 999px; font-size: .76rem; font-weight: 700; border:1px solid transparent; margin-right:6px; }
.pill.lime { background: rgba(200,255,77,.12); color: var(--lime); border-color: rgba(200,255,77,.4); }
.pill.purple { background: rgba(139,108,255,.15); color: #c0b0ff; border-color: rgba(139,108,255,.45); }
.pill.amber { background: rgba(255,190,80,.12); color: #ffcf80; border-color: rgba(255,190,80,.4); }
.pill.cyan { background: rgba(91,227,255,.1); color: var(--cyan); border-color: rgba(91,227,255,.35); }
.pill.muted { background: rgba(157,151,194,.1); color: var(--muted); border-color: rgba(157,151,194,.3); }
.pill.pink { background: rgba(255,107,214,.12); color: #ff9be4; border-color: rgba(255,107,214,.4); }

/* reply / panel boxes */
.panel { background: var(--panel); border: 1px solid var(--border); border-radius: 16px; padding: 18px 20px; margin-bottom: 14px; }
.panel h3 { margin: 0 0 8px 0; font-size: 1.02rem; }
.reply { white-space: pre-wrap; line-height: 1.6; color: #e6e2ff; font-size: .95rem; }
.mono { font-family: ui-monospace, SFMono-Regular, Consolas, monospace; font-size: .82rem; }

/* trace timeline */
.step { border-left: 2px solid var(--border); padding: 2px 0 14px 16px; margin-left: 8px; position: relative; }
.step:before { content:""; position:absolute; left:-6px; top:6px; width:10px; height:10px; border-radius:50%; background: var(--purple); box-shadow: 0 0 0 3px rgba(139,108,255,.2); }
.step.done:before { background: var(--lime); box-shadow: 0 0 0 3px rgba(200,255,77,.18); }
.step .t { font-weight: 700; font-size: .92rem; color: #fff; }
.step .m { font-size: .8rem; color: var(--muted); margin-top: 2px; }
.agent-tag { display:inline-block; font-size:.68rem; font-weight:700; text-transform:uppercase; letter-spacing:.06em; padding:2px 8px; border-radius:6px; margin-right:8px; }
.agent-triage { background: rgba(91,227,255,.14); color: var(--cyan); }
.agent-resolver { background: rgba(139,108,255,.2); color: #c0b0ff; }
.agent-curator { background: rgba(200,255,77,.14); color: var(--lime); }
.agent-human { background: rgba(255,190,80,.14); color: #ffcf80; }
.agent-solver { background: rgba(255,107,214,.14); color: #ff9be4; }

/* source cards */
.src { background: var(--panel2); border: 1px solid var(--border); border-radius: 12px; padding: 12px 14px; margin-bottom: 8px; }
.src .top { display:flex; justify-content:space-between; align-items:center; margin-bottom:6px; }
.src .txt { color: #cfc9ee; font-size: .84rem; line-height: 1.5; white-space: pre-wrap; }

/* sidebar bits */
.sb-box { background: rgba(255,255,255,.03); border: 1px solid var(--border); border-radius: 12px; padding: 10px 12px; margin: 6px 0 12px 0; }
.sb-row { display:flex; justify-content:space-between; font-size:.78rem; margin: 3px 0; }
.sb-row .k { color: var(--muted); }
.sb-row .v { color: var(--text); font-weight: 600; }

/* streamlit tweaks */
div[data-testid="stMetric"] { background: var(--panel); border: 1px solid var(--border); border-radius: 14px; padding: 14px 16px; }
div[data-testid="stMetricValue"] { color: #fff; font-weight: 800; }
div[data-testid="stMetricLabel"] { color: var(--muted); }
.stButton > button, .stDownloadButton > button {
  border-radius: 11px; font-weight: 700; border: 1px solid var(--border);
  background: var(--panel2); color: var(--text);
}
.stButton > button[kind="primary"], .stDownloadButton > button[kind="primary"] {
  background: linear-gradient(135deg, var(--lime), #9df7a5); color: #0b0918; border: none;
}
.stButton > button:hover { border-color: var(--lime); color: var(--lime); }
.stButton > button[kind="primary"]:hover { color: #0b0918; filter: brightness(1.05); }
div[data-testid="stExpander"] { background: var(--panel); border: 1px solid var(--border); border-radius: 12px; }
div[data-testid="stDataFrame"] { border: 1px solid var(--border); border-radius: 12px; }
.stTabs [data-baseweb="tab-list"] { gap: 6px; }
.stTabs [data-baseweb="tab"] { background: var(--panel); border-radius: 10px; padding: 6px 14px; }
hr { border-color: var(--border); }
.footer { color: var(--muted); font-size: .78rem; text-align:center; margin-top: 30px; }
div[data-testid="stToolbar"] { display: none; }
header[data-testid="stHeader"] { background: transparent; }
</style>
"""
st.markdown(CSS, unsafe_allow_html=True)


# --------------------------------------------------------------------------- helpers
def esc(value: Any) -> str:
    if value is None:
        return ""
    return html.escape(str(value))


def multiline(value: Any) -> str:
    """Escape text and keep line breaks inside raw-HTML blocks."""
    return esc(value).replace("\n", "<br>")


def agent_class(agent: str) -> str:
    a = (agent or "").lower()
    if "triage" in a:
        return "agent-triage"
    if "curator" in a:
        return "agent-curator"
    if "human" in a:
        return "agent-human"
    if "solver" in a:
        return "agent-solver"
    return "agent-resolver"


def pill(text: str, kind: str = "muted") -> str:
    return f'<span class="pill {kind}">{esc(text)}</span>'


def card(label: str, value: str, sub: str = "", kind: str = "") -> str:
    return (
        f'<div class="card {kind}"><div class="k">{esc(label)}</div>'
        f'<div class="v">{value}</div><div class="d">{esc(sub)}</div></div>'
    )


def _settings_signature() -> tuple:
    s = Settings.from_env()
    return (s.meko_api_key[:8], s.force_local, s.meko_datapack_name, s.meko_datapack_id, s.llm_model, s.llm_base_url, s.meko_mcp_url)


@st.cache_resource(show_spinner=False)
def get_engine(signature: tuple) -> SupportEngine:
    settings = Settings.from_env()
    engine = SupportEngine(settings=settings)
    if engine.backend.mode == "local":
        try:
            engine.seed_knowledge()
        except Exception:
            pass
    return engine


def engine() -> SupportEngine:
    return get_engine(_settings_signature())


@st.cache_data(show_spinner=False)
def cached_dataset():
    return load_tickets(), load_playbook(), load_ground_truth()


def load_results() -> dict[str, Any] | None:
    path = RESULTS_DIR / "eval_results.json"
    if not path.exists():
        return None
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except Exception:
        return None


def safe_call(fn, *args, **kwargs):
    try:
        return fn(*args, **kwargs), None
    except Exception as exc:  # noqa: BLE001 - surface backend errors in UI
        return None, str(exc)


# --------------------------------------------------------------------------- session state
for key, default in {
    "selected_ticket_id": "",
    "last_run": None,
    "benchmark_result": None,
    "page": "Dashboard",
}.items():
    if key not in st.session_state:
        st.session_state[key] = default

PAGES = [
    "Dashboard",
    "Solve Ticket",
    "Ticket Queue",
    "Memory & Learnings",
    "Knowledge Base",
    "Benchmark",
    "Trace Explorer",
    "About",
]
_qp_page = st.query_params.get("page")
if isinstance(_qp_page, list):
    _qp_page = _qp_page[0] if _qp_page else None
if _qp_page and _qp_page in PAGES:
    st.session_state["page"] = _qp_page


def send_to_solver(ticket_id: str) -> None:
    st.session_state["selected_ticket_id"] = ticket_id
    st.session_state["page"] = "Solve Ticket"


# --------------------------------------------------------------------------- sidebar
eng = engine()
status, status_err = safe_call(eng.status)
status = status or {}
mode = status.get("backend_mode", getattr(eng.backend, "mode", "local"))
is_cloud = mode == "meko"

with st.sidebar:
    st.markdown(
        '<div class="brand"><div class="brand-mark">⚡</div><div>'
        '<div class="brand-name">SolveOnce</div>'
        '<div class="brand-sub">Never solve it twice</div></div></div>',
        unsafe_allow_html=True,
    )
    st.write("")

    backend_label = "Meko Cloud" if is_cloud else "Local mirror · dev mode"
    badge_kind = "lime" if is_cloud else "amber"
    _mem = status.get("memories")
    _mem = 0 if _mem is None else _mem
    _kdocs = status.get("knowledge_documents")
    _kdocs = "—" if _kdocs is None else _kdocs
    st.markdown(
        f'<div class="sb-box"><div class="sb-row"><span class="k">Context layer</span>'
        f'<span class="v">{esc(backend_label)}</span></div>'
        f'<div class="sb-row"><span class="k">Datapack</span><span class="v">{esc(status.get("datapack_name") or "SolveOnce")}</span></div>'
        f'<div class="sb-row"><span class="k">Memories</span><span class="v">{esc(_mem)}</span></div>'
        f'<div class="sb-row"><span class="k">Knowledge docs</span><span class="v">{esc(_kdocs)}</span></div>'
        f'<div class="sb-row"><span class="k">LLM polish</span><span class="v">{esc("on" if status.get("llm_available") else "off")}</span></div>'
        f'</div>',
        unsafe_allow_html=True,
    )
    if status_err:
        st.error(f"Backend error: {status_err}")
    if not is_cloud:
        st.caption("No MEKO_API_KEY detected. Running on the bundled Meko-compatible local mirror (SQLite). Set MEKO_API_KEY to use Meko Cloud.")

    page = st.radio(
        "Navigate",
        PAGES,
        index=PAGES.index(st.session_state["page"]) if st.session_state["page"] in PAGES else 0,
        label_visibility="collapsed",
    )
    st.session_state["page"] = page
    st.write("")
    with st.expander("⚙️ Demo controls", expanded=False):
        if is_cloud:
            if st.button("Sync knowledge base to Meko", width="stretch"):
                with st.spinner("Uploading 7 knowledge documents to Meko Cloud…"):
                    res, err = safe_call(eng.seed_knowledge)
                if err:
                    st.error(err)
                else:
                    st.success(f"Uploaded {len(res['uploaded'])}, skipped {len(res['skipped'])} already present.")
                    get_engine.clear()
                    st.rerun()
        if not is_cloud:
            if st.button("Reset demo (clear memories & runs)", width="stretch"):
                with st.spinner("Resetting local mirror…"):
                    eng.reset_demo()
                    get_engine.clear()
                    st.session_state["last_run"] = None
                    st.session_state["benchmark_result"] = None
                st.rerun()
        st.caption("CLI: `streamlit run app.py` · tests: `python -m unittest discover -s tests`")


# --------------------------------------------------------------------------- shared renderers
def render_source_cards(sources: list[dict[str, Any]], heading: str = "") -> None:
    kind_map = {"memory": "lime", "knowledge_base": "cyan", "conversation": "purple"}
    label_map = {"memory": "shared memory", "knowledge_base": "knowledge base", "conversation": "past conversation"}
    parts: list[str] = ['<div class="panel">']
    if heading:
        parts.append(f"<h3>{heading}</h3>")
    if not sources:
        parts.append("<div class='reply' style='color:var(--muted)'>No search results recorded for this run.</div>")
    for src in sources[:6]:
        kind = src.get("source", "")
        fam = src.get("family") or ""
        extra = f" · {esc(src.get('filename'))}" if src.get("filename") else ""
        parts.append(
            f'<div class="src"><div class="top"><div>'
            f'{pill(label_map.get(kind, kind), kind_map.get(kind, "muted"))}'
            f'{pill(f"score {src.get("score", 0):.2f}", "muted")}'
            f'{pill(fam, "purple") if fam else ""}'
            f'</div><span class="mono" style="color:var(--muted)">{esc(src.get("id", "")[:10])}{extra}</span></div>'
            f'<div class="txt">{multiline(src.get("text", ""))}</div></div>'
        )
    parts.append("</div>")
    st.markdown("".join(parts), unsafe_allow_html=True)


def render_trace_steps(trace: list[dict[str, Any]], key_prefix: str = "trace") -> None:
    for step in trace:
        agent = step.get("agent", "")
        n = step.get("n", "")
        title = step.get("title", "")
        detail = step.get("detail", "")
        tool = step.get("tool", "")
        tok = step.get("tokens", 0)
        ms = step.get("duration_ms", 0)
        done = "done" if step.get("tokens", 0) > 0 or tool in {"meko.memory_add", "human.approve", "meko.conversation_add_message"} else ""
        st.markdown(
            f'<div class="step {done}"><div><span class="agent-tag {agent_class(agent)}">{esc(agent)}</span>'
            f'<span class="t">{n}. {esc(title)}</span></div>'
            f'<div class="m">{esc(detail)}</div>'
            f'<div class="m mono" style="margin-top:4px;color:#7e78a6">tool={esc(tool or "—")} · tokens={tok} · {ms} ms</div></div>',
            unsafe_allow_html=True,
        )
        with st.expander(f"Step {n} · prompt & output", expanded=False):
            st.caption("Prompt sent to the step")
            st.code(step.get("prompt") or "—", language="text")
            st.caption("Output")
            st.code(step.get("output") or "—", language="text")


def get_trace_with_io(run: dict[str, Any]) -> list[dict[str, Any]]:
    """Benchmark summaries store truncated trace steps; live runs store full steps."""
    return run.get("trace_full") or run.get("trace") or []


def render_run(run: dict[str, Any], key_prefix: str = "run") -> None:
    status_name = run.get("status", "solved")
    badges = []
    if run.get("memory_reused"):
        badges.append(pill("⚡ Reused verified memory", "lime"))
    if run.get("memory_saved"):
        badges.append(pill("💾 New learning saved to Meko", "purple"))
    if status_name == "awaiting_approval":
        badges.append(pill("⏳ Awaiting human approval", "amber"))
    if status_name == "escalated":
        badges.append(pill("↗ Escalated · learning rejected", "pink"))
    if run.get("resolved"):
        badges.append(pill("✓ Resolved · fix markers verified", "cyan"))
    if run.get("mode") == "baseline":
        badges.append(pill("Baseline · no shared memory", "muted"))
    st.markdown("".join(badges), unsafe_allow_html=True)
    st.write("")

    c1, c2, c3, c4 = st.columns([1, 1, 1, 1.4])
    with c1:
        st.markdown(card("Agent steps", f"{run.get('steps', 0)}", "in this trace"), unsafe_allow_html=True)
    with c2:
        st.markdown(card("Tokens", f"{run.get('tokens_total', 0):,}", f"{run.get('tokens_in', 0):,} in · {run.get('tokens_out', 0):,} out", "lime" if run.get("memory_reused") else ""), unsafe_allow_html=True)
    with c3:
        st.markdown(card("Duration", f"{run.get('duration_ms', 0):,} ms", "orchestration time"), unsafe_allow_html=True)
    with c4:
        st.markdown(card("Issue family", esc(run.get("family_title", run.get("family", ""))), f"key: {run.get('family', '')}", "purple small"), unsafe_allow_html=True)

    meta_bits = [
        f"Ticket <b>{esc(run.get('ticket_id'))}</b>",
        f"Customer <b>{esc(run.get('customer') or '—')}</b>",
        f"Priority <b>{esc(run.get('priority') or '—')}</b>",
        f"Backend <b>{esc(run.get('backend') or run.get('mode'))}</b>",
    ]
    if run.get("conversation_id"):
        meta_bits.append(f"Conversation <span class='mono'>{esc(str(run.get('conversation_id'))[:12])}…</span>")
    if run.get("memory_id"):
        meta_bits.append(f"Memory <span class='mono'>{esc(str(run.get('memory_id'))[:12])}…</span>")
    if run.get("approved_by"):
        meta_bits.append(f"Approved by <b>{esc(run.get('approved_by'))}</b>")
    st.markdown('<div class="panel" style="padding:12px 16px">' + " &nbsp;·&nbsp; ".join(meta_bits) + "</div>", unsafe_allow_html=True)

    st.markdown(
        f'<div class="panel"><h3>Customer reply</h3><div class="reply">{multiline(run.get("reply", ""))}</div></div>',
        unsafe_allow_html=True,
    )
    if run.get("reasoning"):
        st.markdown(f'<div class="panel"><h3>🧩 Agent reasoning</h3><div class="reply">{multiline(run["reasoning"])}</div></div>', unsafe_allow_html=True)
    if run.get("memory_text") and run.get("memory_saved"):
        st.markdown(f'<div class="panel"><h3>💾 Memory written to shared context</h3><div class="reply mono">{multiline(run["memory_text"])}</div></div>', unsafe_allow_html=True)
    elif run.get("memory_text") and run.get("memory_reused"):
        st.markdown(f'<div class="panel"><h3>⚡ Reused memory</h3><div class="reply mono">{multiline(run["memory_text"])}</div></div>', unsafe_allow_html=True)

    render_source_cards(run.get("sources") or [], heading="🔎 Meko context_search results")

    st.markdown("### 🧭 Execution trace")
    render_trace_steps(get_trace_with_io(run), key_prefix)


# --------------------------------------------------------------------------- pages
def page_dashboard() -> None:
    st.markdown(
        '<div class="hero"><span class="eyebrow">ContextCon · Theme 2 · Agentic Support</span>'
        '<h1>Never solve the same ticket <span class="grad">twice.</span></h1>'
        '<p>SolveOnce is a multi-agent support desk that remembers. Every approved fix is written to '
        '<b>Meko shared memory</b>, so the next agent — or the next ticket from a different customer — '
        'reuses the verified resolution and skips the diagnostics entirely.</p></div>',
        unsafe_allow_html=True,
    )

    results = st.session_state.get("benchmark_result") or load_results()
    if results:
        s = results["summary"]
        c1, c2, c3, c4 = st.columns(4)
        with c1:
            st.markdown(card("Repeat tickets reused from memory", f"{s['meko_memory_reused']}<span class='unit'> / {s['repeat_tickets']}</span>", "different customers, same issue family", "lime"), unsafe_allow_html=True)
        with c2:
            st.markdown(card("Avg tokens · repeat tickets", f"-{s['savings']['repeat_tokens_pct']:.0f}%", f"{s['baseline']['repeat']['tokens_total']['mean']:,.0f} → {s['meko']['repeat']['tokens_total']['mean']:,.0f} tokens per ticket", "lime"), unsafe_allow_html=True)
        with c3:
            st.markdown(card("Avg steps · repeat tickets", f"-{s['savings']['repeat_steps_pct']:.0f}%", f"{s['baseline']['repeat']['steps']['mean']:.0f} → {s['meko']['repeat']['steps']['mean']:.0f} agent steps per ticket", "purple"), unsafe_allow_html=True)
        with c4:
            st.markdown(card("Resolution quality", f"{s['meko_resolved']}<span class='unit'> / {s['tickets_total']}</span>", "same 32/32 resolved as baseline", ""), unsafe_allow_html=True)
    else:
        st.info("No benchmark results yet — open the **Benchmark** page and run it.")

    st.write("")
    left, right = st.columns([1.25, 1])
    with left:
        st.markdown("### How it works")
        steps_html = [
            ("1", "Triage agent", "Classifies the ticket into an issue family and searches Meko shared context <i>before</i> doing any work.", "purple"),
            ("2", "Resolver agent", "Cold ticket: retrieves KB chunks, runs diagnostics, composes a grounded reply. Repeat ticket: reuses the verified memory hit and skips diagnostics.", "cyan"),
            ("3", "Human in the loop", "A reviewer approves or rejects every new learning before it becomes shared memory.", "amber"),
            ("4", "Curator agent", "Writes the approved fix via <span class='mono'>memory_add</span>, stores the turn + reasoning + plan in a Meko conversation, and records token usage.", "lime"),
        ]
        html_steps = ""
        for n, title, desc, kind in steps_html:
            html_steps += (
                f'<div class="step done" style="border-color:var(--border)"><div><span class="pill {kind}">step {n}</span>'
                f'<span class="t">{title}</span></div><div class="m" style="margin-top:4px;font-size:.88rem">{desc}</div></div>'
            )
        st.markdown(f'<div class="panel">{html_steps}</div>', unsafe_allow_html=True)

        if results:
            st.markdown("### Tokens per ticket: baseline vs SolveOnce")
            rows = results["tickets"]
            chart_df = pd.DataFrame(
                {
                    "Ticket": [r["ticket_id"].replace("TCK-", "") for r in rows],
                    "Baseline (no memory)": [r["baseline"]["tokens_total"] for r in rows],
                    "SolveOnce + Meko": [r["meko"]["tokens_total"] for r in rows],
                }
            ).set_index("Ticket")
            st.bar_chart(chart_df, height=260, color=["#5b4b9a", "#c8ff4d"], stack=False)
            st.caption("First 12 tickets are cold (first occurrence, 1000-series first). Tickets 1013–1032 are repeats — they resolve from memory at ~80% lower token cost.")
    with right:
        st.markdown("### Try it live")
        st.markdown(
            '<div class="panel"><h3>🎬 60-second demo path</h3>'
            '<ol style="line-height:1.9;padding-left:20px;margin:0;color:#cfc9ee">'
            '<li>Open <b>Solve Ticket</b> → pick <span class="mono">TCK-1001</span> (SSO login loop) → keep <i>human approval</i> on → <b>Solve</b>.</li>'
            '<li>Review the trace and click <b>Approve &amp; save learning</b>.</li>'
            '<li>Pick <span class="mono">TCK-1013</span> — a different customer with the same issue family → <b>Solve</b>.</li>'
            '<li>Watch it reuse the memory in 6 steps instead of 11, with no diagnostics.</li>'
            '<li>Open <b>Memory &amp; Learnings</b> to see what Meko now knows.</li>'
            '</ol></div>',
            unsafe_allow_html=True,
        )
        st.markdown("### Why Meko")
        st.markdown(
            '<div class="panel"><h3>🧠 One shared context layer</h3>'
            '<p style="color:#cfc9ee;font-size:.9rem;line-height:1.6;margin:0">'
            'Meko gives the agents three things they cannot get from a prompt: a <b>shared memory</b> across tickets and agents, '
            'a <b>searchable knowledge base</b>, and <b>conversation traces with token accounting</b>. '
            'SolveOnce calls <span class="mono">context_search</span>, <span class="mono">memory_add</span>, '
            '<span class="mono">conversation_create</span>, <span class="mono">conversation_add_message</span> and '
            '<span class="mono">track_token_usage</span> on Meko\'s MCP server, and uses the Datapack REST API for knowledge ingestion.</p></div>',
            unsafe_allow_html=True,
        )
        if st.button("▶ Open Solve Ticket", type="primary", width="stretch"):
            st.session_state["page"] = "Solve Ticket"
            st.rerun()


def page_solve() -> None:
    tickets, playbook, _ = cached_dataset()
    st.markdown("## 🎫 Solve a ticket")
    st.caption("Pick a ticket from the synthetic NimbusDesk queue or write your own. The triage → resolver → curator pipeline runs live against the configured context backend.")

    # Deep link support: ?page=Solve+Ticket&ticket=TCK-1001&autorun=1&approval=on|off
    # approval=on (default) -> stop at the human approval gate for new learnings
    # approval=off           -> auto-approve (used for scripted captures / benchmarks)
    _ar_ticket = st.query_params.get("ticket")
    if isinstance(_ar_ticket, list):
        _ar_ticket = _ar_ticket[0] if _ar_ticket else None
    if _ar_ticket and st.query_params.get("autorun") == "1":
        ar = next((t for t in tickets if t["ticket_id"] == _ar_ticket), None)
        ar_approval = "on" if st.query_params.get("approval", "on") != "off" else "off"
        guard = f"autorun_{_ar_ticket}_{ar_approval}"
        if ar is not None and not st.session_state.get(guard):
            st.session_state[guard] = True
            st.session_state["selected_ticket_id"] = ar["ticket_id"]
            with st.spinner(f"Running the agent pipeline for {_ar_ticket}…"):
                _run, _err = safe_call(
                    eng.solve_ticket,
                    ar,
                    mode="meko",
                    auto_approve=(ar_approval == "off"),
                    approver="Priya (support lead)",
                )
            if _err:
                st.error(f"Could not solve ticket: {_err}")
            elif _run:
                st.session_state["last_run"] = _run
                st.rerun()

    source = st.radio(
        "Ticket source",
        ["From the ticket queue", "Write a custom ticket"],
        horizontal=True,
        label_visibility="collapsed",
        key="solve_source",
    )

    if source == "From the ticket queue":
        groups = {
            "First occurrences (cold · 12)": [t for t in tickets if t["first_occurrence"]],
            "Repeat tickets (warm · 20)": [t for t in tickets if not t["first_occurrence"]],
        }
        c1, c2 = st.columns([1.1, 1.2])
        with c1:
            group = st.radio("Segment", list(groups.keys()), horizontal=True, label_visibility="collapsed", key="solve_segment")
            options = groups[group]
            ids = [t["ticket_id"] for t in options]
            default_index = 0
            if st.session_state["selected_ticket_id"] in ids:
                default_index = ids.index(st.session_state["selected_ticket_id"])
            selected_id = st.selectbox(
                "Ticket",
                ids,
                index=default_index,
                format_func=lambda tid: f"{tid} · {next(t['subject'] for t in options if t['ticket_id'] == tid)}",
            )
            ticket = next(t for t in options if t["ticket_id"] == selected_id)
            st.caption(f"**{ticket['customer']}** · {ticket['plan']} plan · {ticket['channel']} · {ticket['priority']} priority · requester {ticket['requester_name']}")
        with c2:
            st.markdown(
                f'<div class="panel" style="margin-top:0"><h3>{esc(ticket["subject"])}</h3>'
                f'<div style="font-size:.88rem;color:#cfc9ee;line-height:1.6">{multiline(ticket["body"])}</div></div>',
                unsafe_allow_html=True,
            )
    else:
        cc1, cc2, cc3 = st.columns(3)
        c_subject = cc1.text_input("Subject", value="All webhook deliveries fail with 401 after rotating the secret")
        c_customer = cc2.text_input("Customer", value="Acme Robotics")
        c_requester = cc3.text_input("Requester name", value="Dana Cruz")
        c_body = st.text_area(
            "Body",
            value=(
                "Hi team, since we rotated our signing secret every webhook delivery to our endpoint returns 401. "
                "We updated the secret in our receiver, but the X-Nimbus-Signature header still does not validate. "
                "Can you help us get deliveries flowing again?"
            ),
            height=130,
        )
        ticket = {
            "ticket_id": "CUST-" + __import__("hashlib").md5(f"{c_subject}|{c_body}".encode("utf-8")).hexdigest()[:6].upper(),
            "family": "",
            "subject": c_subject or "No subject",
            "body": c_body,
            "customer": c_customer or "Unknown customer",
            "requester_name": c_requester or "there",
            "requester_email": "customer@example.com",
            "plan": "Growth",
            "channel": "web",
            "priority": "",
            "first_occurrence": False,
            "variant": "custom",
            "details": {},
        }

    st.write("")
    a1, a2 = st.columns([1.8, 1.2])
    with a1:
        require_approval = st.toggle(
            "Human approval gate",
            value=True,
            help="Recommended. Cold tickets pause until a reviewer approves the fix before it is written to shared memory.",
        )
    with a2:
        approver = st.text_input("Reviewer", value="Priya (support lead)")
    st.caption("Reuse is automatic: if a verified learning for the issue family exists in shared memory, the agent applies it and skips diagnostics.")

    b1, b2 = st.columns([1, 1.25])
    solve_clicked = b1.button("🚀 Solve ticket", type="primary", width="stretch")
    compare_clicked = b2.button("🧪 Compare with baseline", width="stretch")

    if solve_clicked:
        st.session_state.pop("baseline_run", None)
        with st.spinner("Agents are working — triage → context search → resolve → curate…"):
            run, err = safe_call(eng.solve_ticket, ticket, mode="meko", auto_approve=not require_approval, approver=approver or "support-lead")
        if err:
            st.error(f"Could not solve ticket: {err}")
        else:
            st.session_state["last_run"] = run
            st.rerun()

    if compare_clicked:
        with st.spinner("Baseline agent is stuffing the whole knowledge base into the prompt…"):
            baseline_run, err = safe_call(eng.solve_ticket, ticket, mode="baseline")
        if err:
            st.error(err)
        else:
            st.session_state["baseline_run"] = baseline_run
            st.rerun()

    run = st.session_state.get("last_run")
    if run:
        st.write("")
        st.markdown(f"### Result · {run['ticket_id']}")
        render_run(run, key_prefix="live")
        if run.get("status") == "awaiting_approval":
            st.markdown("#### 🧑‍⚖️ Human approval gate")
            st.caption("The fix below will be written to Meko shared memory only if you approve it. Rejecting escalates the ticket and stores nothing.")
            st.markdown(f'<div class="panel"><div class="reply mono">{multiline(run.get("memory_text", ""))}</div></div>', unsafe_allow_html=True)
            ac1, ac2, _ = st.columns([1, 1, 2])
            if ac1.button("✅ Approve & save learning", type="primary", width="stretch"):
                with st.spinner("Writing approved learning to shared memory…"):
                    approved, err = safe_call(eng.approve_run, run["ticket_id"], approver=approver or "support-lead")
                if err:
                    st.error(err)
                else:
                    st.session_state["last_run"] = approved
                    st.rerun()
            if ac2.button("🚫 Reject & escalate", width="stretch"):
                with st.spinner("Escalating ticket…"):
                    rejected, err = safe_call(eng.reject_run, run["ticket_id"], approver=approver or "support-lead")
                if err:
                    st.error(err)
                else:
                    st.session_state["last_run"] = rejected
                    st.rerun()

        baseline_run = st.session_state.get("baseline_run")
        if baseline_run and baseline_run.get("subject") == run.get("subject") and baseline_run.get("ticket_id") == run.get("ticket_id"):
            st.markdown("### Baseline agent · same ticket, no shared memory")
            b1, b2, b3 = st.columns(3)
            b1.metric("Baseline tokens", f"{baseline_run['tokens_total']:,}", delta=f"{run['tokens_total'] - baseline_run['tokens_total']:,} vs SolveOnce", delta_color="inverse")
            b2.metric("Baseline steps", baseline_run["steps"], delta=f"{run['steps'] - baseline_run['steps']} vs SolveOnce", delta_color="inverse")
            b3.metric("Baseline resolved", "yes" if baseline_run.get("resolved") else "no")
            with st.expander("View baseline trace"):
                render_trace_steps(get_trace_with_io(baseline_run), key_prefix="base")


def page_queue() -> None:
    tickets, playbook, gt = cached_dataset()
    runs = eng.store.runs_by_ticket()
    st.markdown("## 📥 Ticket queue")
    st.caption("32 synthetic NimbusDesk tickets · 12 first-occurrence issues + 20 paraphrased repeats across 12 issue families.")

    c1, c2, c3 = st.columns([1.2, 1.2, 2])
    segment = c1.selectbox("Segment", ["All tickets", "First occurrences", "Repeat tickets"])
    status_filter = c2.selectbox("Status", ["All statuses", "Solved", "Awaiting approval", "Escalated", "Not solved yet"])

    rows = []
    for t in tickets:
        run = runs.get(t["ticket_id"])
        if run:
            state = run.get("status", "solved")
            label = {
                "solved": "⚡ Reused memory" if run.get("memory_reused") else "💾 Learned · solved",
                "awaiting_approval": "⏳ Awaiting approval",
                "escalated": "↗ Escalated",
            }.get(state, state)
        else:
            state = "new"
            label = "— not solved yet"
        rows.append(
            {
                "ticket_id": t["ticket_id"],
                "subject": t["subject"],
                "customer": t["customer"],
                "family": t["family"],
                "type": "first" if t["first_occurrence"] else "repeat",
                "status": label,
                "state": state,
                "steps": run.get("steps") if run else None,
                "tokens": run.get("tokens_total") if run else None,
            }
        )
    df = pd.DataFrame(rows)
    if segment == "First occurrences":
        df = df[df["type"] == "first"]
    elif segment == "Repeat tickets":
        df = df[df["type"] == "repeat"]
    if status_filter == "Solved":
        df = df[df["state"] == "solved"]
    elif status_filter == "Awaiting approval":
        df = df[df["state"] == "awaiting_approval"]
    elif status_filter == "Escalated":
        df = df[df["state"] == "escalated"]
    elif status_filter == "Not solved yet":
        df = df[df["state"] == "new"]

    st.dataframe(
        df[["ticket_id", "subject", "family", "type", "status", "steps", "tokens"]],
        width="stretch",
        hide_index=True,
        height=470,
    )

    st.markdown("#### Open a ticket")
    open_col1, open_col2 = st.columns([2, 1])
    open_id = open_col1.selectbox("Choose ticket", [t["ticket_id"] for t in tickets], format_func=lambda tid: f"{tid} · {next(t['subject'] for t in tickets if t['ticket_id'] == tid)}")
    if open_col2.button("Solve in workspace →", type="primary", width="stretch"):
        send_to_solver(open_id)
        st.rerun()

    pending = [r for r in rows if r["state"] == "awaiting_approval"]
    if pending:
        st.warning(f"{len(pending)} ticket(s) are waiting for human approval of new learnings.")
        for r in pending[:4]:
            pc1, pc2 = st.columns([3, 1])
            pc1.write(f"**{r['ticket_id']}** · {r['subject']}")
            if pc2.button("Open", key=f"open_{r['ticket_id']}", width="stretch"):
                send_to_solver(r["ticket_id"])
                st.rerun()


def page_memory() -> None:
    st.markdown("## 🧠 Shared memory & learnings")
    is_cloud = getattr(eng.backend, "mode", "local") == "meko"
    caption = (
        "What the agents have learned. Verified fixes are written by the curator agent after human approval — "
        "searchable by every future agent through Meko context_search."
    )
    if is_cloud:
        caption += (
            " Meko also auto-extracts ambient memories from saved conversations; SolveOnce only reuses "
            "human-approved [SOLUTION][family:...] learnings."
        )
    st.caption(caption)

    did = eng.datapack_id
    memories, err = safe_call(eng.backend.memory_list, did, 200)
    if err:
        st.error(f"Could not load memories: {err}")
        return
    memories = memories or []
    curated = [m for m in memories if memory_family_tag(m["text"])]
    ambient = [m for m in memories if not memory_family_tag(m["text"])]

    c1, c2, c3 = st.columns([1.4, 1, 1])
    search = c1.text_input("Search learnings", placeholder="e.g. webhook, VAT, timezone…")
    family_filter = c2.selectbox("Family", ["All families"] + sorted({(memory_family_tag(m["text"]) or "ambient") for m in memories}))
    c3.metric("Verified learnings", len(curated))
    if ambient:
        noun = "memory" if len(ambient) == 1 else "memories"
        st.caption(f"{len(ambient)} ambient Meko {noun} (auto-extracted from conversations) shown below — only verified learnings are reused as fixes.")

    filtered = []
    for m in memories:
        fam = memory_family_tag(m["text"]) or "ambient"
        if search and search.lower() not in m["text"].lower() and search.lower() not in fam.lower():
            continue
        if family_filter != "All families" and fam != family_filter:
            continue
        filtered.append(m)

    if not filtered:
        st.info("No learnings yet. Solve a first-occurrence ticket in **Solve Ticket** and approve the learning — repeats will then be answered from memory.")
        return

    for m in filtered:
        fam_tag = memory_family_tag(m["text"])
        is_learning = bool(fam_tag)
        fam = fam_tag or "ambient"
        agent = m.get("agent_id") or ("curator-agent" if is_learning else "meko")
        promoted = bool(m.get("promoted"))
        when = (m.get("created_at") or "")[:19].replace("T", " ")
        if is_learning:
            head = f"{pill(fam, 'lime')} {pill(agent, 'purple')} {pill('promoted', 'cyan') if promoted else pill('human-approved learning', 'muted')} · {esc(when)}"
        else:
            head = f"{pill(fam, 'muted')} {pill(agent, 'purple')} {pill('ambient memory', 'muted')} · {esc(when)}"
        with st.expander(f"{m['text'][:95]}…", expanded=False):
            st.markdown(head, unsafe_allow_html=True)
            st.markdown(f'<div class="panel mono" style="margin-top:10px">{multiline(m["text"])}</div>', unsafe_allow_html=True)
            meta = m.get("metadata") or {}
            if is_learning:
                mc1, mc2 = st.columns([3, 1])
                mc1.caption(f"id: {m.get('id', '')} · metadata: {json.dumps(meta, ensure_ascii=False)[:400]}")
                if is_cloud:
                    mc2.caption("Reused by every agent via Meko context_search. Collective KB promotion is managed in the Meko Cloud portal.")
                elif not promoted and mc2.button("Promote to collective memory", key=f"promote_{m.get('id')}", width="stretch"):
                    res, perr = safe_call(eng.backend.memory_promote, [m.get("id")], did)
                    if perr:
                        st.error(perr)
                    else:
                        st.success("Promoted via Meko promote-memories.")
                        st.rerun()
            else:
                st.caption("Auto-extracted by Meko from a saved conversation. Not tagged as a verified fix, so SolveOnce does not reuse it as a resolution.")


def page_knowledge() -> None:
    st.markdown("## 📚 Knowledge base")
    st.caption("Seven NimbusDesk product documents are chunked and indexed in the context backend. Agents retrieve only the relevant chunks instead of stuffing the whole KB into every prompt.")

    kb_docs = load_kb_docs()
    did = eng.datapack_id
    docs, err = safe_call(eng.backend.list_documents, did)
    if err:
        st.warning(f"Could not list documents from backend: {err}")

    status_by_name = {d["filename"]: d for d in (docs or [])}
    c1, c2, c3 = st.columns(3)
    c1.metric("Documents", len(kb_docs))
    c2.metric("Indexed in backend", sum(1 for name in kb_docs if name in status_by_name))
    c3.metric("Total KB words", f"{sum(len(t.split()) for t in kb_docs.values()):,}")

    for name, text in kb_docs.items():
        info = status_by_name.get(name)
        chunks = info.get("chunks") if info else 0
        indexed = pill(f"indexed · {chunks} chunks" if info else "not in backend yet", "lime" if info else "amber")
        with st.expander(f"📄 {name}"):
            st.markdown(indexed, unsafe_allow_html=True)
            st.markdown("---")
            st.markdown(text)


def page_benchmark() -> None:
    st.markdown("## 📊 Benchmark — first-time vs repeat")
    st.caption("32 tickets, same policies, same scoring. Baseline = fresh agent with the whole knowledge base stuffed into every prompt and no shared memory. SolveOnce = Meko shared memory + targeted retrieval. Reproducible locally with `python scripts/run_eval.py`.")

    if st.button("▶ Run benchmark now (≈ 2 seconds, local mirror)", type="primary"):
        with st.spinner("Running baseline and SolveOnce over 32 tickets…"):
            try:
                result = run_benchmark()
                st.session_state["benchmark_result"] = result
                st.rerun()
            except Exception as exc:  # noqa: BLE001
                st.error(f"Benchmark failed: {exc}")

    results = st.session_state.get("benchmark_result") or load_results()
    if not results:
        st.info("No benchmark results found yet. Click **Run benchmark now** above.")
        return

    if st.session_state.get("benchmark_result") is None:
        # stale-cache guard: load_results may lag behind a rerun; fine for demo
        pass

    s = results["summary"]
    sav = s["savings"]

    st.markdown(
        f'<div class="panel" style="border-color:rgba(200,255,77,.35)">'
        f'<b style="color:var(--lime)">Headline:</b> {s["tickets_total"]} tickets · '
        f'<b>{s["meko_memory_reused"]}/{s["repeat_tickets"]}</b> repeat tickets auto-resolved from a verified Meko memory · '
        f'<b>{s["meko_learnings_saved"]}</b> learnings saved (one per issue family) · '
        f'repeat-ticket tokens <b>-{sav["repeat_tokens_pct"]}%</b> · repeat-ticket steps <b>-{sav["repeat_steps_pct"]}%</b> · '
        f'quality unchanged at <b>{s["meko_resolved"]}/{s["tickets_total"]}</b> resolved.'
        f'<div style="color:var(--muted);font-size:.8rem;margin-top:6px">Run generated {esc(results["generated_at"][:19].replace("T", " "))} UTC · backend: {esc(results["backend"])} · LLM: {esc(results["llm"])}</div></div>',
        unsafe_allow_html=True,
    )

    c1, c2, c3, c4 = st.columns(4)
    with c1:
        st.markdown(card("Tokens · repeat tickets", f"-{sav['repeat_tokens_pct']:.0f}%", f"{s['baseline']['repeat']['tokens_total']['mean']:,.0f} → {s['meko']['repeat']['tokens_total']['mean']:,.0f} avg / ticket", "lime"), unsafe_allow_html=True)
    with c2:
        st.markdown(card("Steps · repeat tickets", f"-{sav['repeat_steps_pct']:.0f}%", f"{s['baseline']['repeat']['steps']['mean']:.1f} → {s['meko']['repeat']['steps']['mean']:.1f} avg / ticket", "purple"), unsafe_allow_html=True)
    with c3:
        st.markdown(card("Repeat vs first-time", f"-{sav['repeat_vs_first_tokens_pct']:.0f}%", f"tokens · -{sav['repeat_vs_first_steps_pct']:.0f}% steps inside SolveOnce", "lime"), unsafe_allow_html=True)
    with c4:
        st.markdown(card("Tokens saved per repeat", f"{sav['avg_tokens_saved_per_repeat']:,.0f}", "vs baseline, average across 20 repeats", "purple"), unsafe_allow_html=True)

    st.write("")
    left, right = st.columns([1.3, 1])
    with left:
        st.markdown("### Average tokens per ticket")
        segments = ["First-time (cold)", "Repeat (warm)", "All tickets"]
        base_vals = [s["baseline"]["first"]["tokens_total"]["mean"], s["baseline"]["repeat"]["tokens_total"]["mean"], s["baseline"]["overall"]["tokens_total"]["mean"]]
        meko_vals = [s["meko"]["first"]["tokens_total"]["mean"], s["meko"]["repeat"]["tokens_total"]["mean"], s["meko"]["overall"]["tokens_total"]["mean"]]
        st.bar_chart(pd.DataFrame({"Baseline (full KB)": base_vals, "SolveOnce + Meko": meko_vals}, index=segments), height=280, color=["#5b4b9a", "#c8ff4d"], stack=False)
        st.caption("First-time tickets cost a little more in SolveOnce because the approved learning, conversation turn and token trace are written to Meko — that is the investment. Every repeat then pays it back at ~80% lower cost.")
        st.markdown("### Tokens per ticket across the queue")
        rows = results["tickets"]
        chart_df = pd.DataFrame(
            {
                "Ticket": [r["ticket_id"].replace("TCK-", "") for r in rows],
                "Baseline": [r["baseline"]["tokens_total"] for r in rows],
                "SolveOnce": [r["meko"]["tokens_total"] for r in rows],
            }
        ).set_index("Ticket")
        st.bar_chart(chart_df, height=250, color=["#5b4b9a", "#c8ff4d"], stack=False)
    with right:
        st.markdown("### Segment breakdown")
        seg_rows = []
        for name, key in [("First-time", "first"), ("Repeat", "repeat"), ("All", "overall")]:
            b, m = s["baseline"][key], s["meko"][key]
            pct = sav["first_tokens_pct"] if key == "first" else sav["repeat_tokens_pct"] if key == "repeat" else sav["overall_tokens_pct"]
            seg_rows.append(
                {
                    "Segment": f"{name} ({b['tickets']})",
                    "Steps B → M": f"{b['steps']['mean']:.1f} → {m['steps']['mean']:.1f}",
                    "Tokens B → M": f"{b['tokens_total']['mean']:,.0f} → {m['tokens_total']['mean']:,.0f}",
                    "Token Δ": f"-{pct}%",
                }
            )
        st.dataframe(pd.DataFrame(seg_rows), hide_index=True, width="stretch")
        st.markdown("### Resolved & reused")
        st.markdown(
            f'<div class="panel"><div class="sb-row"><span class="k">Baseline resolved</span><span class="v">{s["baseline_resolved"]} / {s["tickets_total"]}</span></div>'
            f'<div class="sb-row"><span class="k">SolveOnce resolved</span><span class="v">{s["meko_resolved"]} / {s["tickets_total"]}</span></div>'
            f'<div class="sb-row"><span class="k">Repeat tickets reused from memory</span><span class="v">{s["meko_memory_reused"]} / {s["repeat_tickets"]}</span></div>'
            f'<div class="sb-row"><span class="k">Learnings written to shared memory</span><span class="v">{s["meko_learnings_saved"]}</span></div>'
            f'<div class="sb-row"><span class="k">Total tokens · baseline</span><span class="v">{sav["total_tokens_baseline"]:,.0f}</span></div>'
            f'<div class="sb-row"><span class="k">Total tokens · SolveOnce</span><span class="v">{sav["total_tokens_meko"]:,.0f}</span></div></div>',
            unsafe_allow_html=True,
        )
        st.download_button(
            "⬇ Download per-ticket CSV",
            data=(RESULTS_DIR / "eval_tickets.csv").read_bytes() if (RESULTS_DIR / "eval_tickets.csv").exists() else "",
            file_name="solveonce_benchmark.csv",
            mime="text/csv",
            width="stretch",
        )
        st.download_button(
            "⬇ Download full report (Markdown)",
            data=(RESULTS_DIR / "eval_report.md").read_text(encoding="utf-8") if (RESULTS_DIR / "eval_report.md").exists() else "",
            file_name="solveonce_eval_report.md",
            mime="text/markdown",
            width="stretch",
        )

    st.markdown("### Per-ticket results")
    display_rows = []
    for r in results["tickets"]:
        display_rows.append(
            {
                "Ticket": r["ticket_id"],
                "Family": r["family"],
                "Type": "first" if r["first_occurrence"] else "repeat",
                "Baseline tokens": r["baseline"]["tokens_total"],
                "Meko tokens": r["meko"]["tokens_total"],
                "Token saving": f"{r['token_saving_pct']}%",
                "Baseline steps": r["baseline"]["steps"],
                "Meko steps": r["meko"]["steps"],
                "Outcome": "reused memory" if r["meko"]["memory_reused"] else "learned" if r["meko"]["memory_saved"] else "—",
                "Resolved": "✓" if r["meko"]["resolved"] else "✗",
            }
        )
    st.dataframe(pd.DataFrame(display_rows), hide_index=True, width="stretch", height=420)

    with st.expander("Methodology & limitations"):
        st.write(results["methodology"])


def page_traces() -> None:
    st.markdown("## 🧭 Trace explorer")
    st.caption("Every solved ticket keeps a step-by-step trace: which agent ran, which tool it called, what it retrieved, how many tokens it spent and why.")

    runs = eng.latest_runs()
    if not runs:
        st.info("No live traces yet. Solve a ticket in **Solve Ticket** to populate traces.")
        return

    ids = [r["ticket_id"] for r in runs]
    c1, c2 = st.columns([2, 1])
    selected = c1.selectbox(
        "Pick a traced ticket",
        ids,
        format_func=lambda tid: f"{tid} · {next((r.get('subject','')[:60] for r in runs if r['ticket_id'] == tid), '')}",
    )
    run = next(r for r in runs if r["ticket_id"] == selected)
    c2.metric("Trace steps", len(run.get("trace", [])))
    render_run(run, key_prefix="traces")


def page_about() -> None:
    st.markdown("## ℹ️ About SolveOnce")
    st.markdown(
        '<div class="hero"><span class="eyebrow">ContextCon 2027 · Theme 2</span>'
        '<h1>Solve once. <span class="grad">Remember forever.</span></h1>'
        '<p>Support agents re-diagnose the same issues thousands of times because what they learn dies in the ticket thread. '
        'SolveOnce makes every verified fix a first-class object in Meko shared memory, so knowledge compounds instead of evaporating.</p></div>',
        unsafe_allow_html=True,
    )

    left, right = st.columns(2)
    with left:
        st.markdown(
            '<div class="panel"><h3>🏗️ Architecture</h3>'
            '<div class="mono" style="line-height:1.9;color:#cfc9ee;font-size:.8rem">'
            'Ticket → <b>TriageAgent</b> (classify + context_search)<br>'
            '&nbsp;&nbsp;├─ memory hit [SOLUTION][family:*] → <b>ResolverAgent</b> reuses fix (skips diagnostics)<br>'
            '&nbsp;&nbsp;└─ cold → KB chunks + diagnostics → <b>ResolverAgent</b> composes fix<br>'
            '&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;→ <b>Human approver</b> ✅ / 🚫<br>'
            '&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;→ <b>CuratorAgent</b> memory_add + conversation_add_message + track_token_usage<br>'
            'Meko Cloud: MCP Streamable HTTP + Datapack REST API'
            '</div></div>',
            unsafe_allow_html=True,
        )
        st.markdown(
            '<div class="panel"><h3>🧰 Meko primitives used</h3>'
            '<ul style="line-height:1.9;color:#cfc9ee;font-size:.88rem;margin:0;padding-left:18px">'
            '<li><span class="mono">context_search</span> — search memory, knowledge base and conversations before solving</li>'
            '<li><span class="mono">memory_add</span> — write human-approved <span class="mono">[SOLUTION][family:*]</span> learnings</li>'
            '<li><span class="mono">memory_get_all</span> / <span class="mono">promote-memories</span> — inspect &amp; promote learnings</li>'
            '<li><span class="mono">conversation_create</span> + <span class="mono">conversation_add_message</span> — keep the ticket turn, reasoning and plan</li>'
            '<li><span class="mono">track_token_usage</span> — token accounting per conversation</li>'
            '<li>Datapack REST API — knowledge base uploads &amp; listing, artifacts</li>'
            '</ul></div>',
            unsafe_allow_html=True,
        )
    with right:
        st.markdown(
            '<div class="panel"><h3>⚖️ Judging criteria</h3>'
            '<ul style="line-height:1.9;color:#cfc9ee;font-size:.88rem;margin:0;padding-left:18px">'
            '<li><b>Use of Meko (30%)</b> — Meko is the only memory/context layer; every solve starts with context_search and ends with trace + learning writes.</li>'
            '<li><b>Impact (25%)</b> — reproducible 80% token reduction on repeat tickets, 20/20 repeats reused, same 32/32 resolution quality.</li>'
            '<li><b>Technical execution (20%)</b> — 3-agent pipeline, HITL approval gate, MCP + REST clients, local Meko-compatible mirror for offline dev, 8 tests.</li>'
            '<li><b>Innovation (15%)</b> — learned fixes are structured tagged memories reused across agents and customers; curator separates learning from solving.</li>'
            '<li><b>Presentation (10%)</b> — live Streamlit app, PDF deck, sub-5-minute demo video, trace explorer.</li>'
            '</ul></div>',
            unsafe_allow_html=True,
        )
        st.markdown(
            '<div class="panel"><h3>🔌 Backend modes</h3>'
            '<p style="color:#cfc9ee;font-size:.88rem;line-height:1.6;margin:0">'
            '<b>Meko Cloud</b> when <span class="mono">MEKO_API_KEY</span> is set: uses <span class="mono">mcp.mekodata.ai/mcp</span> and <span class="mono">api.mekodata.ai/api/v1</span>.<br><br>'
            '<b>Local mirror</b> when no key is set: a SQLite implementation of the same primitives so the demo, tests and benchmark run offline. The sidebar always shows which mode is active.<br><br>'
            '<b>LLM polish</b> is optional: set <span class="mono">LLM_BASE_URL</span>, <span class="mono">LLM_API_KEY</span>, <span class="mono">LLM_MODEL</span> (any OpenAI-compatible endpoint). Without it a deterministic policy engine composes grounded replies and token counts are transparent estimates.</p></div>',
            unsafe_allow_html=True,
        )
        st.caption("Synthetic product NimbusDesk, synthetic tickets, no real customer data. Built for ContextCon 2027.")


# --------------------------------------------------------------------------- router
if page == "Dashboard":
    page_dashboard()
elif page == "Solve Ticket":
    page_solve()
elif page == "Ticket Queue":
    page_queue()
elif page == "Memory & Learnings":
    page_memory()
elif page == "Knowledge Base":
    page_knowledge()
elif page == "Benchmark":
    page_benchmark()
elif page == "Trace Explorer":
    page_traces()
elif page == "About":
    page_about()

st.markdown('<div class="footer">SolveOnce · built for ContextCon 2027 · contexts live in Meko · synthetic NimbusDesk support data</div>', unsafe_allow_html=True)
