# SolveOnce — Demo Video Script (3 min 43 s, under the 5-minute limit)

**File:** [`SolveOnce_Demo.mp4`](SolveOnce_Demo.mp4) · **Resolution:** 1920×1080 · **Frame rate:** 30 fps · **Audio:** 48 kHz stereo AAC · **Voice:** Microsoft Edge TTS `en-US-GuyNeural` (+6%) · **Screenshots:** the real app, captured with headless Chrome over CDP (`docs/screenshots/`).

**Rebuild:** `python scripts/build_video.py` — renders the 10 deck slides from the PDF, frames the app screenshots, synthesises narration with `edge-tts`, and encodes with `ffmpeg`. Requires `ffmpeg`/`ffprobe` on `PATH`, `pip install edge-tts pymupdf pillow`, and internet access for the TTS step. The script is deterministic apart from the neural voice.

---

## Scene-by-scene

| # | Time | Visual | Narration |
|---|---|---|---|
| 1 | 0:00–0:15 | Title slide: **SolveOnce — Never solve the same ticket twice.** ContextCon 2027 · Theme 2 · Agentic Support · Built on Meko. | Support agents solve the same problems again and again. Every ticket starts from zero. SolveOnce fixes that: a multi-agent support desk that remembers, built on Meko, for ContextCon 2027, Theme Two — Agentic Support. |
| 2 | 0:15–0:35 | Problem slide: three failure cards — every ticket starts from zero, the full KB is stuffed into every prompt, fixes die in the ticket thread. Footer: **7 steps · ~8,300 tokens** for every baseline ticket. | Today, when a ticket arrives, an agent loads the entire knowledge base, runs every diagnostic, and writes a fix from scratch. In our baseline that costs about seven steps and eighty-three hundred tokens, every single time. The next customer with the same issue triggers the exact same work, because what was learned never leaves the ticket thread. |
| 3 | 0:35–0:59 | Architecture slide: Ticket → Triage agent → Meko `context_search` → warm reuse / cold diagnostics → human approval → Curator agent → Meko memory + conversation trace. | SolveOnce separates solving from learning. A triage agent classifies the ticket and searches Meko shared context before doing any work. A resolver agent either reuses a verified fix from memory, or runs diagnostics to build a new one. Every new learning waits for human approval. Then a curator agent saves it to Meko shared memory, along with the conversation trace and token usage. |
| 4 | 0:59–1:29 | Meko integration slide: MCP tools (`context_search`, `memory_add`, `conversation_create` / `conversation_add_message`, `track_token_usage`) and Datapack REST knowledge ingestion; backend-mode table. | Meko is the single context layer. SolveOnce calls context search on every ticket, memory add after approval, stores each ticket as a Meko conversation with reasoning, plan and token usage, and ingests the seven knowledge documents through the Datapack REST interface. With a Meko API key, these calls go straight to Meko Cloud. In this recording, the app runs on the bundled Meko-compatible local mirror, so the demo is reproducible without spending quota — and the sidebar always shows which mode is active. |
| 5 | 1:29–1:42 | Dashboard screenshot in a browser-style frame: 20/20 repeats reused, **-80%** tokens on repeats, **-14%** steps, **32/32** resolved. | Here is the live app. The dashboard summarises the benchmark: twenty out of twenty repeat tickets resolved from memory, eighty percent fewer tokens on repeats, and the same thirty-two out of thirty-two resolution quality. |
| 6 | 1:42–2:07 | Solve Ticket · **TCK-1001** · cold path, awaiting approval: 8 steps, 2,691 tokens, 4 KB chunks, 3 diagnostics, 0 memories. | Let's solve a cold ticket. Ticket 1001 is an SSO login loop from Northstar Freight. Triage classifies it as an SSO issue and searches Meko. No verified memory exists yet, so the resolver retrieves four relevant knowledge chunks, runs three diagnostics, and composes a grounded reply — eight steps and about twenty-seven hundred tokens. Because human approval is on, nothing is saved yet. |
| 7 | 2:07–2:25 | Approved cold ticket: **New learning saved to Meko**, memory text `[SOLUTION][family:sso_login_loop] …`, approved by Priya, 11 steps. | A reviewer inspects the reasoning and the proposed memory. On approval, the curator writes it to Meko with memory add, saves the ticket turn with reasoning and plan in a Meko conversation, and records token usage. That is eleven steps for the first occurrence — the one-time investment. |
| 8 | 2:25–2:50 | Solve Ticket · **TCK-1013** (Helio Energy): **Reused verified memory**, 6 steps, 1,685 tokens, 0 diagnostics, 0 approvals. | Now ticket 1013. Different customer, Helio Energy, paraphrased subject — same issue family. This time, Meko context search returns the verified memory written for Northstar's ticket. The resolver reuses it, skips all three diagnostics, and replies in six steps and about seventeen hundred tokens. No new approval is needed, because this fix was already verified by a human. |
| 9 | 2:50–3:03 | Observability slide: Trace Explorer for TCK-1013 (6 steps, zero diagnostics) beside Memory & Learnings (`[SOLUTION][family:…]` learning, approver). | Every learning is inspectable, and every step is traced: which agent ran, which tool it called, what it retrieved, and how many tokens it spent. Memory and Learnings shows what Meko now knows, and who approved it. |
| 10 | 3:03–3:28 | Benchmark slide: bar chart and table — all 32 tickets, first-time 12, repeats 20; **-74% / -64% / -80%** tokens; repeat-vs-first **-44.4% tokens / -45.5% steps**. | Across the full synthetic queue of thirty-two tickets, baseline resolves all thirty-two, and so does SolveOnce — at eighty percent lower token cost on repeat tickets. Agent steps on repeats drop from seven to six; and compared with SolveOnce's own first-time tickets, repeats use forty-four percent fewer tokens and forty-six percent fewer steps. First occurrences cost more steps because they persist the learning to Meko; every repeat then pays that investment back. |
| 11 | 3:28–3:43 | Closing slide: **Solve once. Remember forever.** What changes for a support team, honest notes, run commands, repo/deck links. | Everything is reproducible locally: the synthetic dataset of thirty-two tickets, the benchmark, and nine passing tests. The code, deck and setup instructions are on GitHub. Solve once. Remember forever. |

Total runtime: **223 s = 3 min 43 s**.

---

## Live demo checklist (for judges)

1. Open the deployed app (or `streamlit run app.py`). The sidebar shows the active context layer: **Meko Cloud** when `MEKO_API_KEY` is set, otherwise the clearly labelled **Local mirror · dev mode**.
2. **Dashboard** — confirm the benchmark KPIs (20/20 reused, -80% repeat tokens, 32/32 resolved).
3. **Solve Ticket** → `TCK-1001` (SSO login loop) → approval gate **on** → **Solve ticket** → inspect the 8-step cold trace → **Approve & save learning**.
4. **Solve Ticket** → segment **Repeat tickets (warm · 20)** → `TCK-1013` → **Solve ticket** → badge **Reused verified memory**, 6 steps, 0 diagnostics, 0 approvals.
5. **Compare with baseline** on the same ticket → 7 steps, ~8,300 tokens, full KB stuffed into the prompt.
6. **Memory & Learnings** → expand the `[SOLUTION][family:sso_login_loop]` learning; note the approver and ticket metadata.
7. **Trace Explorer** → compare the cold (11 steps incl. persistence) and warm (6 steps) traces.
8. **Benchmark** → run live (≈2 s) and download the CSV / Markdown report.
9. Optional: **Reject & escalate** on another cold ticket — nothing is written to shared memory.

**Deep links** (used by the capture scripts): `/?page=Solve+Ticket&ticket=TCK-1001&autorun=1&approval=on` stops at the approval gate; `approval=off` auto-approves; `/?page=Solve+Ticket&ticket=TCK-1013&autorun=1` demonstrates warm reuse.

---

## Honesty notes (also stated on the slides)

- The recorded run uses the bundled **local Meko-compatible mirror**, because no Meko Cloud API key is committed. The sidebar says so on screen, and the narration says so. With `MEKO_API_KEY` set, the same engine calls Meko Cloud over MCP + Datapack REST; the mode is always visible. A separate live Meko Cloud verification (real MCP + REST calls: 7 docs, cold → approve → warm reuse) is recorded in `docs/MEKO_LIVE_VERIFICATION.md` with live screenshots.
- Token counts in the benchmark and on screen come from a transparent estimator, `ceil(characters / 4)`, because the deterministic policy engine runs without an external LLM. If an OpenAI-compatible LLM is configured, real provider usage is recorded instead. `docs/METRICS.md` states the methodology.
- Latency on the local mirror measures orchestration overhead only (tens of milliseconds), not network, human review or LLM time. The benchmark therefore compares **tokens, steps and resolution quality**, not wall-clock resolution time.
- NimbusDesk, its tickets, customers and diagnostics are synthetic. Diagnostics are simulated deterministic tools, isolated so real admin/ticketing APIs can replace them.
- The cold ticket intentionally costs **more steps** than the baseline (11 vs 7) because it persists the approved learning, conversation trace and token usage. The saving is realised on repeats and in durable organizational memory.
