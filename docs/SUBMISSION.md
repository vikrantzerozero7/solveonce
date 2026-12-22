# ContextCon 2027 — HackerEarth Submission Pack

**Challenge page:** https://www.hackerearth.com/community/challenges/hackathon/contextcon-remember-everything/
**Theme:** Theme 2 — “Never Solve It Twice” (Agentic Support)
**Project:** SolveOnce — a multi-agent support desk that remembers, built on Meko.

> All links below are live. Everything else is ready to copy-paste into the HackerEarth “Submit Now” form (requirements: video < 5 min, deck PDF, source zip < 50 MB, demo link, repo URL).

---

## 1. One-liners

- **Tagline:** Never solve the same support ticket twice.
- **Elevator pitch (≤ 280 chars):** SolveOnce is a multi-agent support desk that remembers. Every human-approved fix is saved to Meko shared memory, so the next agent — or the next ticket from a different customer — reuses the verified resolution and skips diagnostics. 20/20 repeat tickets reused; -80% tokens on repeats.

## 2. Links

| Field | Value |
|---|---|
| GitHub repository (public) | https://github.com/vikrantzerozero7/solveonce |
| Live demo | https://solveonce.streamlit.app/ (Streamlit Community Cloud, local-mirror mode; set `MEKO_API_KEY` in app secrets to switch to Meko Cloud) |
| Demo video (< 5 min) | https://github.com/vikrantzerozero7/solveonce/blob/main/docs/SolveOnce_Demo.mp4 (3:43, 1080p) |
| Presentation (PDF) | `docs/SolveOnce_Presentation.pdf` (upload the file) |
| Architecture doc | `docs/ARCHITECTURE.md` |
| Benchmark report | `docs/METRICS.md` + `results/eval_report.md` |
| Live Meko Cloud verification | `docs/MEKO_LIVE_VERIFICATION.md` |
| Screenshots | `docs/screenshots/` |

## 3. Problem statement

Support teams solve the same 20–30% of issues over and over. Each ticket is handled by an agent (human or AI) that starts from zero: it searches or stuffs the entire knowledge base into context, runs the same diagnostics as last week, and writes a fix from scratch. The fix then dies in that ticket thread. When another customer reports the same problem — in their own words — the whole investigation repeats. Agentic support tools have memory of *the current conversation*, not memory of *everything the organization has learned*. That missing shared context layer costs tokens, time and consistency.

## 4. Solution

**SolveOnce** is a three-agent support pipeline built around **Meko** as its shared context layer:

1. **Triage agent** classifies the ticket into an issue family and calls Meko `context_search` before doing any work.
2. **Resolver agent** follows one of two paths:
   - **Warm (repeat):** a verified `[SOLUTION][family:<key>]` memory is returned → reuse the fix, skip diagnostics.
   - **Cold (first occurrence):** use the most relevant knowledge chunks, run diagnostics, compose a grounded reply.
3. **Human-in-the-loop gate:** every new learning must be approved by a reviewer before it is saved; rejecting escalates the ticket and stores nothing.
4. **Curator agent:** writes the approved fix to Meko shared memory (`memory_add`), stores the ticket turn with reasoning and plan in a Meko conversation (`conversation_add_message`), and records token usage (`track_token_usage`).

Every ticket produces an inspectable trace: agent, tool, retrieved sources, tokens, duration and the final customer reply. A Benchmark page reproduces the first-time vs repeat comparison locally in ~2 seconds.

## 5. How Meko is used (30% judging criterion)

**Meko is the only memory/context layer — not a side integration.**

| Meko primitive | How SolveOnce uses it |
|---|---|
| MCP `context_search` | Called on **every** ticket before solving. Searches shared memory, the knowledge base and past conversations together; results are normalised and shown in the UI per source. |
| MCP `memory_add` | Called by the curator agent only after human approval. Stores structured `[SOLUTION][family:<key>]` learnings with metadata (family, ticket, markers, approver). |
| MCP `conversation_create` + `conversation_add_message` | One Meko conversation per ticket. Stores customer input, reply, reasoning, plan and approval metadata. |
| MCP `track_token_usage` | Records token totals against the conversation trace. |
| MCP `memory_get_all` | Conversation-scoped memory lookup; the Memory & Learnings page lists memories via REST `/memories` + `/promoted-memories` (MCP `memory_get_all` requires a conversation id). |
| REST `POST /datapacks`, `GET /datapacks` | Creates/reuses the `SolveOnce` datapack. |
| REST knowledge base upload flow | Seeds the 7 NimbusDesk knowledge documents (upload URL → S3 multipart → status polling). |
| REST `GET …/documents` | Knowledge Base page shows indexed documents and chunks. |
| REST `POST /promote-memories` | Moves a memory to the shared Learnings KB; exposed on the local mirror, while Meko Cloud promotion is handled in the Meko portal. |
| REST artifacts | Optional artifact storage; round-trip tested. |

**Backend modes:** with `MEKO_API_KEY` set, the app uses Meko Cloud (MCP Streamable HTTP + Datapack REST). Without a key it runs a clearly labelled **local Meko-compatible mirror** (SQLite) that implements the same operations so tests, benchmark and offline demos are reproducible without spending quota. The sidebar always shows which mode is active.

**Live Meko Cloud verification (22 Dec 2026):** 7 docs / 30 chunks indexed, `TCK-1001` stopped at the approval gate (8 steps, 2,186 tokens), approved → `memory_add` saved `[SOLUTION][family:sso_login_loop]` (`0b480d4e…`), then repeat `TCK-1013` reused it across agents and skipped diagnostics (6 steps, 1,745 tokens). Details and screenshots: `docs/MEKO_LIVE_VERIFICATION.md`.

## 6. Results (reproducible: `python scripts/run_eval.py`)

| Metric | Baseline (no shared memory) | SolveOnce + Meko | Change |
|---|---:|---:|---:|
| Tickets resolved | 32 / 32 | 32 / 32 | same quality |
| Avg tokens / ticket — all | 8,339 | 2,169 | **-74.0%** |
| Avg tokens / ticket — repeat (20) | 8,338 | 1,670 | **-80.0%** |
| Avg agent steps / ticket — repeat | 7.0 | 6.0 | **-14.3%** |
| Repeat tickets reused from memory | 0 / 20 | **20 / 20** | — |
| Learnings saved (human-approved) | 0 | 12 | 1 per family |
| Repeat vs first-time inside SolveOnce | — | — | **-44% tokens, -45% steps** |

Dataset: 32 synthetic tickets (12 first occurrences + 20 paraphrased repeats from different customers across 12 issue families) + 7 knowledge documents. Scoring: a reply counts as resolved only when every required fix marker for its family is present. Methodology and caveats: `docs/METRICS.md`.

## 7. Tech stack

- **Language:** Python 3.11+ (tested on 3.14)
- **Context layer:** Meko Cloud — MCP Streamable HTTP + Datapack REST API; local SQLite mirror for offline/dev
- **UI:** Streamlit with custom dark theme, Plotly-free native charts
- **HTTP:** `requests`
- **Data:** synthetic JSON + Markdown dataset generator (`scripts/generate_dataset.py`)
- **Optional:** any OpenAI-compatible LLM for reply polish (Groq / OpenRouter / Ollama / Gemini-compatible)
- **Tests:** `unittest` (11 tests: agents, approval gate, memory reuse, backend normalisation incl. live Meko Cloud shapes/errors, artifacts, benchmark invariants) + headless Streamlit `AppTest` UI smoke (`scripts/smoke_ui.py`)
- **Media:** ReportLab + headless Chrome CDP + ffmpeg + edge-tts + PyMuPDF for deck and demo video

## 8. Judging criteria mapping

| Criterion | Weight | Evidence |
|---|---|---|
| Use of Meko | 30% | Meko is used on every ticket lifecycle step: search → approve → memory write → conversation trace → token usage → knowledge ingestion; MCP + REST clients; mode shown in UI. |
| Impact | 25% | 20/20 repeat reuse across customers, -80% tokens / -14% steps on repeats, -44% tokens / -45% steps repeat-vs-first, 32/32 resolved. |
| Technical execution | 20% | Three-agent pipeline, HITL approval, MCP session handling + response normalisation + retries, REST KB ingest, offline mirror, 11 passing tests, reproducible benchmark, deep-linkable UI. |
| Innovation | 15% | “Separate solving from learning”: curator agent, structured tagged learnings, human-verified memory writes, cross-agent/cross-customer reuse, trace explorer. |
| Presentation | 10% | Polished live app, 10-slide PDF deck, 3.7-minute narrated 1080p demo video, trace explorer, clear README. |

## 9. What’s next

- Swap simulated diagnostics for real ticketing/admin tools.
- Promote frequently reused learnings to Meko collective memory automatically.
- Embedding-based triage for open-ended real tickets; route low-confidence tickets to humans.
- Per-team datapacks and analytics on tokens saved per learning.

## 10. Submission checklist

- [x] Public GitHub repo with `README.md` setup instructions, `.env.example`, `LICENSE`, tests, results, docs (no `.env` / no secrets): https://github.com/vikrantzerozero7/solveonce.
- [x] `MEKO_API_KEY` tested against Meko Cloud at least once; `python scripts/seed.py` seeds knowledge; sidebar shows “Meko Cloud”. (Live run recorded in `docs/MEKO_LIVE_VERIFICATION.md`.)
- [x] Live demo URL: https://solveonce.streamlit.app/ (Streamlit Community Cloud; local-mirror mode, labelled in the sidebar).
- [x] Demo video < 5 min (3:43) published: https://github.com/vikrantzerozero7/solveonce/blob/main/docs/SolveOnce_Demo.mp4
- [x] Presentation PDF uploaded (`docs/SolveOnce_Presentation.pdf`).
- [x] HackerEarth team registered/logged in (team “Vikrant's Team 2”, registered 21 Dec 2026); Theme 2 selected in the submission form.
- [x] Submitted on HackerEarth on 22 Dec 2026, 07:50 IST — status **Published**, Challenge 2: Never Solve It Twice (`docs/screenshots/hackerearth_submitted.png`).
- [ ] Email/confirmation screen check (dashboard shows “Submission created successfully!”).
