# ⚡ SolveOnce — Never solve the same ticket twice

**ContextCon 2027 · Theme 2 — “Never Solve It Twice” (Agentic Support) · Built on [Meko](https://mekodata.ai)**

SolveOnce is a multi-agent support desk that **remembers**. When a ticket is solved, the verified fix is written to **Meko shared memory** after human approval. The next time any customer reports the same issue — even in different words — a different agent finds that memory through Meko `context_search`, reuses the verified fix, and **skips diagnostics entirely**.

> **Headline result (32 synthetic tickets, reproducible locally):** 20 / 20 repeat tickets auto-resolved from Meko shared memory · **-80% tokens** and **-14% agent steps** on repeat tickets vs a no-memory baseline · **-44% tokens / -45% steps** on repeats vs SolveOnce's own first-time tickets · resolution quality unchanged at **32 / 32**.
> Full breakdown: [`results/eval_report.md`](results/eval_report.md) · PDF deck: [`docs/SolveOnce_Presentation.pdf`](docs/SolveOnce_Presentation.pdf) · 3.7-min demo video: [`docs/SolveOnce_Demo.mp4`](docs/SolveOnce_Demo.mp4) ([script](docs/DEMO_SCRIPT.md))

**Links:** [Live demo (Streamlit Community Cloud)](https://solveonce.streamlit.app/) · [GitHub repository](https://github.com/vikrantzerozero7/solveonce) · [Demo video](https://github.com/vikrantzerozero7/solveonce/blob/main/docs/SolveOnce_Demo.mp4) · [Meko Cloud live verification](docs/MEKO_LIVE_VERIFICATION.md)

![SolveOnce dashboard](docs/screenshots/dashboard.png)

---

## The problem

Support agents re-diagnose the same issues thousands of times. A ticket comes in, the agent loads the whole knowledge base (or spends half an hour searching), runs the same checks as last week, and writes a fix from scratch. The fix dies in that ticket thread. The next customer with the same problem starts from zero. The agent that learned something on Monday is gone on Tuesday.

**Meko fixes the missing piece: a shared context layer.** SolveOnce is built around it — not as an afterthought.

---

## What SolveOnce does

| Agent | Responsibility |
|---|---|
| **Triage agent** | Classifies the ticket into one of 12 issue families, then calls Meko `context_search` **before** doing any work. |
| **Resolver agent** | **Warm path:** if a verified `[SOLUTION][family:<key>]` memory is returned, it reuses that fix and skips diagnostics. **Cold path:** retrieves the most relevant knowledge chunks, runs 3 simulated diagnostics, composes a grounded reply. |
| **Human approver** | Every new learning pauses at a human-in-the-loop gate. Approve → fix is written to shared memory. Reject → ticket escalates, nothing is saved. |
| **Curator agent** | Writes the approved fix via Meko `memory_add`, stores the ticket turn + reasoning + plan with `conversation_add_message`, and records usage with `track_token_usage`. |

Every ticket creates a **trace** you can inspect in the UI: which agent ran, which tool it called, what it retrieved, token counts and duration per step.

### Demo in 60 seconds

1. Open **Solve Ticket** → ticket `TCK-1001` (SSO login loop, first occurrence) → keep **Human approval gate** on → **Solve ticket**.
   Result: 8 steps, 2,691 tokens, all 3 diagnostics run, status _Awaiting human approval_.
2. Click **Approve & save learning**.
   The curator writes `[SOLUTION][family:sso_login_loop]` to Meko and stores the conversation turn. 11 steps total for the cold ticket — that is the investment.
3. Switch **Segment** to `Repeat tickets (warm · 20)` → ticket `TCK-1013` (Helio Energy, paraphrased subject, same issue family) → **Solve ticket**.
   Meko returns the memory written for Northstar Freight's ticket. Result: **Reused verified memory**, **6 steps**, **1,685 tokens**, **0 diagnostics**, no approval needed.
4. Open **Memory & Learnings** to see what Meko now knows, and **Trace Explorer** to inspect both traces side by side.

| Cold ticket — awaiting human approval | Repeat ticket — verified memory reused |
|---|---|
| ![Cold ticket awaiting approval](docs/screenshots/solve_cold_pending.png) | ![Warm reuse](docs/screenshots/solve_warm.png) |

More screenshots (approved cold ticket, dashboard, benchmark, memory, trace explorer, queue, knowledge base) are in [`docs/screenshots/`](docs/screenshots/).

---

## Benchmark — first-time vs repeat resolution

Both modes solve the same 32 synthetic NimbusDesk tickets in the same order: 12 first-occurrence tickets, then 20 paraphrased repeats across the same 12 issue families. Reproduce with `python scripts/run_eval.py` (≈2 seconds, deterministic).

| Metric | Baseline (no shared memory, full KB stuffing) | SolveOnce + Meko | Change |
|---|---:|---:|---:|
| Tickets resolved (fix markers verified) | 32 / 32 | 32 / 32 | same quality |
| Avg tokens / ticket — all | 8,339 | 2,169 | **-74.0%** |
| Avg tokens / ticket — first-time (12) | 8,342 | 3,000 | -64.0% |
| Avg tokens / ticket — repeat (20) | 8,338 | 1,670 | **-80.0%** |
| Avg agent steps / ticket — all | 7.0 | 7.9 | +12.6% |
| Avg agent steps / ticket — repeat | 7.0 | 6.0 | **-14.3%** |
| Repeat tickets reused from Meko memory | 0 / 20 | **20 / 20** | — |
| New learnings saved (human-approved) | 0 | 12 | one per family |
| Total tokens across 32 tickets | 266,861 | 69,393 | **-74.0%** |

**First-time vs repeat inside SolveOnce:** repeats cost **-44.4% tokens** and **-45.5% agent steps** compared to SolveOnce's own first-time tickets. The first occurrence is slightly more expensive than baseline (11 steps vs 7) because it writes the learning, conversation trace and token accounting to Meko — every repeat then pays that investment back. Cold tickets still use ~64% fewer tokens than baseline because targeted retrieval replaces stuffing the entire knowledge base into every prompt.

**Transparency notes**
- Token counts come from a transparent estimator (`ceil(characters / 4)`) because the benchmark runs the deterministic policy engine without an external LLM. When an optional OpenAI-compatible LLM is configured, real provider token usage is recorded instead.
- The benchmark runs against the bundled **local Meko-compatible mirror** so it is reproducible offline without spending Meko Cloud quota. The live app uses the real **Meko Cloud** backend whenever `MEKO_API_KEY` is set (shown in the sidebar), calling the same operations over Meko's MCP server and Datapack REST API.
- Synthetic product (“NimbusDesk”), synthetic tickets, no real customer data.
- See [`docs/METRICS.md`](docs/METRICS.md) for the full per-ticket table and methodology.

---

## Architecture

```mermaid
flowchart LR
    T[Support ticket] --> TR[Triage agent]
    TR -->|classify| CS[("Meko context_search<br/>memory + knowledge base<br/>+ past conversations")]
    CS -->|verified memory hit| W[Resolver: reuse fix<br/>skip diagnostics]
    CS -->|no memory yet| C[Resolver: KB chunks<br/>+ 3 diagnostics + compose]
    W --> S[Reply + trace]
    C --> H{Human approval gate}
    H -->|approve| CU[Curator agent]
    H -->|reject| E[Escalate · nothing saved]
    CU -->|memory_add| M[("Meko shared memory")]
    CU -->|conversation_add_message<br/>track_token_usage| CT[("Meko conversation trace")]
    S --> OUT[Solved ticket]
```

- **Triage agent** (`solveonce/agents.py`, `solveonce/engine.py`) — deterministic keyword-weight classifier (32/32 accuracy on the synthetic set, testable) + `context_search` through Meko.
- **Resolver agent** — warm path reuses the hit; cold path uses retrieved KB chunks and simulated diagnostics (straightforward to swap for real tools).
- **Curator agent** — only runs after approval; writes the structured learning `[SOLUTION][family:<key>] ...` with metadata (`family`, `ticket_id`, `verified`, `markers`, `approved_by`).
- **Human-in-the-loop** — enabled by default in the UI; approval/rejection is recorded as a trace step.
- **Optional LLM polish** — if `LLM_BASE_URL`, `LLM_API_KEY`, `LLM_MODEL` are set (Groq, OpenRouter, Gemini OpenAI-compatible endpoint, Ollama…), the resolver asks the model to polish the reply while verifying that no fix step is lost. Without it, a deterministic composer writes grounded replies. The app is fully functional with zero paid services.

More detail: [`docs/ARCHITECTURE.md`](docs/ARCHITECTURE.md).

---

## Meko integration

SolveOnce uses Meko as its **only** memory/context layer.

**MCP tools used** (Streamable HTTP, `https://mcp.mekodata.ai/mcp`)

| Tool | When |
|---|---|
| `context_search` | Every ticket, before solving — searches shared memory, knowledge base and past conversations together. |
| `memory_add` | After human approval — stores the verified learning as `[SOLUTION][family:<key>] …` with metadata. |
| `memory_get_all` | Available for conversation-scoped lookups; the Memory & Learnings page lists the datapack's memories via REST `/memories` + `/promoted-memories` (MCP `memory_get_all` requires a conversation id). |
| `conversation_create` + `conversation_add_message` | One conversation per ticket; the turn stores reply, reasoning and the agent's plan. |
| `track_token_usage` | Records per-ticket token usage against the conversation trace. |
| `memory_delete_all` / `memory_promote` (REST) | Utility methods in the client. Promotion is exposed on the local mirror; on Meko Cloud, `promote-memories` moves a memory into the shared Learnings KB (removing it from private memory search), so collective promotion is handled in the Meko portal. |

**Datapack REST API used** (`https://api.mekodata.ai/api/v1`)

- `POST /datapacks` / `GET /datapacks` — find or create the `SolveOnce` datapack.
- `POST /datapacks/{id}/knowledge-bases/upload-url` → S3 multipart upload → poll document status — seeds the 7 knowledge documents.
- `GET /datapacks/{id}/knowledge-bases/documents` — list indexed docs.
- `POST /promote-memories` — promote a learning to collective memory.
- `POST /datapacks/{id}/artifacts` / `GET /datapacks/{id}/artifacts/{hash}` — optional artifact storage (round-trip tested).

The client (`solveonce/meko_client.py`) handles Bearer auth, `User-Agent`, MCP `initialize` → `notifications/initialized` → `tools/call`, JSON or SSE responses, session re-initialisation on expiry, 429 retry with `Retry-After`, and response-shape normalisation for `context_search`.

---

## Quick start

**Requirements:** Python 3.11+ (tested on 3.14). No Docker, no database server, no paid APIs.

```bash
git clone https://github.com/vikrantzerozero7/solveonce.git
cd solveonce
python -m venv .venv

# Windows
.venv\Scripts\activate
# macOS / Linux
# source .venv/bin/activate

pip install -r requirements.txt

# 1) Run the live app (works immediately in local mirror mode)
streamlit run app.py
# open http://localhost:8501

# 2) Reproduce the benchmark (writes results/eval_results.json, eval_report.md, eval_tickets.csv)
python scripts/run_eval.py

# 3) Run the test suite
python -m unittest discover -s tests -v
```

### Connect Meko Cloud (recommended for the full experience)

1. Create a free Meko account at <https://cloud.mekodata.ai/signup> and generate an API key (`mko_tkn_…`). The free tier is enough: 1 datapack, 7 small documents, a few hundred memories/conversations/search calls for the demo.
2. Copy `.env.example` to `.env` and set `MEKO_API_KEY=...`.
3. Seed the knowledge base into Meko:

   ```bash
   python scripts/seed.py
   ```

4. Start the app again. The sidebar will show **Context layer: Meko Cloud**. The app creates the `SolveOnce` datapack automatically if it does not exist (or set `MEKO_DATAPACK_ID` to pin an existing one).

**Backend modes**

| `MEKO_API_KEY` | `MEKO_FORCE_LOCAL` | Mode | What is used |
|---|---|---|---|
| set | `0` (default) | **Meko Cloud** | MCP server + Datapack REST API |
| empty | any | **Local mirror** | Bundled SQLite implementation of the same primitives (`solveonce/local_mirror.py`) |
| set | `1` | **Local mirror** | Offline dev/demo |

The active mode is always visible in the sidebar; the UI never pretends the local mirror is Meko Cloud.

> **Live Meko Cloud verification:** this integration was run end-to-end against Meko Cloud on 22 Dec 2026 — 7 documents / 30 chunks indexed, `TCK-1001` solved and approved (`memory_add` → `0b480d4e…`), then repeat `TCK-1013` reused that learning across agents with diagnostics skipped (6 steps, 1,745 tokens). Full details, API findings and screenshots are in [`docs/MEKO_LIVE_VERIFICATION.md`](docs/MEKO_LIVE_VERIFICATION.md). The reproducible offline benchmark numbers in this README come from the deterministic local mirror.

### Optional LLM polish

Set any OpenAI-compatible endpoint in `.env`:

```ini
LLM_BASE_URL=https://api.groq.com/openai/v1
LLM_API_KEY=gsk_...
LLM_MODEL=llama-3.3-70b-versatile
```

Free options: Groq free tier, OpenRouter free models, local Ollama (`http://localhost:11434/v1`, no key needed). If the LLM is unavailable or drops any fix marker, SolveOnce silently falls back to the deterministic grounded reply — the demo never breaks.

---

## Configuration reference

| Variable | Default | Purpose |
|---|---|---|
| `MEKO_API_KEY` | — | Meko API key (`mko_tkn_…`). Empty → local mirror. |
| `MEKO_MCP_URL` | `https://mcp.mekodata.ai/mcp` | Meko MCP Streamable HTTP endpoint. |
| `MEKO_REST_URL` | `https://api.mekodata.ai/api/v1` | Meko REST base URL. |
| `MEKO_DATAPACK` | `SolveOnce` | Datapack name (created on first use). |
| `MEKO_DATAPACK_ID` | — | Pin an existing datapack id. |
| `MEKO_FORCE_LOCAL` | `0` | `1` forces the local mirror even with a key. |
| `LLM_BASE_URL` / `LLM_API_KEY` / `LLM_MODEL` | — | Optional OpenAI-compatible reply polishing. |
| `SOLVEONCE_STATE_DIR` | `./.solveonce` | Where local SQLite state lives. |

Never commit `.env` — it is git-ignored.

---

## Project structure

```text
solveonce/
├─ app.py                       # Streamlit UI (Dashboard, Solve Ticket, Queue, Memory, KB, Benchmark, Trace Explorer, About)
├─ solveonce/
│  ├─ config.py                 # settings, paths, token estimator, .env loader
│  ├─ data.py                   # dataset loaders
│  ├─ models.py                 # SearchHit, TraceStep
│  ├─ agents.py                 # triage classifier, reply composer, memory tag parsing
│  ├─ engine.py                 # SupportEngine: baseline vs Meko solve flow, approval gate, traces
│  ├─ local_mirror.py           # SQLite Meko-compatible mirror (offline mode)
│  ├─ meko_client.py            # MCP Streamable HTTP client + Datapack REST client + MekoCloudBackend
│  ├─ llm.py                    # optional OpenAI-compatible polish
│  ├─ store.py                  # local app state (runs, kv)
│  ├─ textutil.py               # tokenizer, overlap scoring, markdown chunking
│  └─ evaluation.py             # reproducible benchmark + report writer
├─ scripts/
│  ├─ generate_dataset.py       # regenerates the synthetic tickets, playbook and KB docs
│  ├─ run_eval.py               # runs the benchmark
│  ├─ seed.py                   # seeds the 7 KB docs into Meko Cloud (or local mirror)
│  ├─ capture.mjs               # high-res screenshots via Chrome DevTools Protocol
│  ├─ smoke_ui.py               # headless Streamlit AppTest smoke test (temp state dir)
│  ├─ build_deck.py             # builds docs/SolveOnce_Presentation.pdf (reportlab + Pillow)
│  └─ build_video.py            # builds docs/SolveOnce_Demo.mp4 (edge-tts + ffmpeg + PyMuPDF)
├─ data/
│  ├─ tickets.json              # 32 synthetic tickets (12 first occurrences + 20 repeats)
│  ├─ playbook.json             # 12 issue families: symptoms, diagnostics, fix, markers
│  ├─ ground_truth.json         # evaluation ground truth
│  └─ knowledge/*.md            # 7 NimbusDesk knowledge base documents
├─ tests/test_engine.py         # unit + integration tests
├─ results/                     # benchmark outputs (JSON / Markdown / CSV)
├─ docs/                        # deck PDF, demo video + script, architecture, metrics, submission pack, screenshots
└─ requirements.txt
```

---

## Synthetic dataset

- **12 issue families**: `sso_login_loop`, `webhook_signature_401`, `invoice_vat_address`, `seat_count_sync`, `email_notifications_missing`, `csv_import_date_format`, `api_rate_limit_429`, `dashboard_timezone`, `two_factor_reset`, `password_reset_expired`, `attachment_upload_limit`, `duplicate_charge_refund`.
- **32 tickets** (`TCK-1001` … `TCK-1032`): `TCK-1001`–`TCK-1012` are first occurrences; `TCK-1013`–`TCK-1032` are paraphrased repeats from different customers (20 repeats covering all 12 families).
- **7 knowledge documents** (authentication, billing, webhooks & API, imports & files, notifications & email, workspace settings, support playbook).
- Every playbook entry has 3 deterministic diagnostics with concrete findings and a fix with required markers; ground truth scoring checks that every marker appears in the reply.
- Regenerate deterministically with `python scripts/generate_dataset.py`.

---

## Tests

```bash
python -m unittest discover -s tests -v
```

Covers: dataset size and repeat density, 32/32 triage accuracy, local mirror seeding, human-in-the-loop approval → `memory_add` → conversation trace → token usage, repeat reuse across customers with fewer steps/tokens, rejection not saving memory, baseline isolation, artifact round-trip, Meko search-response normalisation (including live Cloud bucket shapes, mojibake repair and MCP error payloads), and benchmark invariants (20/20 reused, 12 learnings saved, 32/32 resolved).

A headless UI smoke test (Streamlit `AppTest`, throw-away state directory, local mirror) exercises every page plus the cold → approval → warm reuse → baseline → reject → custom ticket flow:

```bash
python scripts/smoke_ui.py
```

### Rebuilding the deck and demo video (optional)

The committed `docs/SolveOnce_Presentation.pdf` and `docs/SolveOnce_Demo.mp4` were generated from the files in this repo with `scripts/build_deck.py` and `scripts/build_video.py`:

```bash
pip install reportlab pillow edge-tts pymupdf   # only for regenerating media
python scripts/build_deck.py                    # 10-slide 16:9 deck (needs Segoe UI / Vera fallback)
python scripts/build_video.py                   # 1080p narrated video, ~3.7 min (needs ffmpeg + internet for TTS)
```

The video uses the real app screenshots in `docs/screenshots/` and the deck slides; narration is Microsoft Edge TTS (`en-US-GuyNeural`) and the encoding is ffmpeg. No paid services. Scene-by-scene narration and visual descriptions are in [`docs/DEMO_SCRIPT.md`](docs/DEMO_SCRIPT.md).

---

## Limitations & honest notes

- **Diagnostics are simulated** deterministic tools designed around the synthetic NimbusDesk product. The resolver's tool loop is isolated so real ticketing/admin APIs can replace them.
- **Triage is a deterministic keyword-weight classifier** on the synthetic families; for open-ended real tickets you would combine it with the optional LLM or an embedding classifier. It is intentionally transparent and testable.
- **Token numbers in the offline benchmark are estimates** (`ceil(chars/4)`); the LLM mode records real provider usage. Latency measured on the local mirror reflects orchestration overhead, not network or human latency, so the benchmark focuses on tokens, steps and resolution quality. Live Meko Cloud turns are network-bound (about 7-10 s per ticket in the verification run); see [`docs/MEKO_LIVE_VERIFICATION.md`](docs/MEKO_LIVE_VERIFICATION.md).
- **Meko auto-extracts ambient memories** from saved conversations. SolveOnce only reuses human-approved `[SOLUTION][family:<key>]` learnings, and the Memory page shows the two kinds separately.
- **Cold tickets cost more steps than baseline** (11 vs 7) because SolveOnce writes the approved learning, conversation trace and token usage to Meko. The payoff is on repeat tickets and in organizational memory.
- **Meko free tier limits**: the demo uses one datapack, 7 small documents and one memory per issue family. Check Meko's docs for current quotas.
- **No real customer data**: product, tickets, customers and emails are synthetic.

---

## Hackathon alignment (ContextCon 2027, Theme 2)

| Criterion | Weight | How SolveOnce addresses it |
|---|---|---|
| Use of Meko | 30% | Meko is the single context layer: `context_search` before every solve, `memory_add` for approved learnings, conversations with reasoning/plan, token traces, Datapack knowledge upload + REST APIs. |
| Impact | 25% | 20/20 repeat tickets reused across customers, -80% tokens and -14% steps on repeats, -44% tokens / -45% steps repeat-vs-first, same 32/32 resolved. |
| Technical execution | 20% | Three-agent pipeline, human-in-the-loop gate, MCP + REST clients with retries/normalisation, offline mirror, tests, reproducible benchmark, polished UI. |
| Innovation | 15% | “Separate solving from learning”: curator agent + structured tagged learnings + cross-agent/cross-customer memory reuse; human-approved memory writes. |
| Presentation | 10% | Live Streamlit demo, PDF deck, sub-5-minute narrated demo video, trace explorer, clear README. |

See [`docs/SUBMISSION.md`](docs/SUBMISSION.md) for the submission checklist and field-by-field copy.

---

## License

MIT — see [LICENSE](LICENSE). Built for ContextCon 2027. Meko is a trademark of its respective owners.
