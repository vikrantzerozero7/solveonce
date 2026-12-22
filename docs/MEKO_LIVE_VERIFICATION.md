# Meko Cloud — live verification (22 Dec 2026)

This run exercised the real **Meko Cloud** service (not the local mirror) with the project's Meko API key, using the MCP Streamable HTTP endpoint and the Datapack REST API.

> The reproducible benchmark in `results/` and the deck/video use the deterministic **local Meko-compatible mirror** so that token/step comparisons stay stable offline. This page records a separate, real Meko Cloud run end to end.

## Connection

- MCP: `https://mcp.mekodata.ai/mcp` (Streamable HTTP, Bearer auth)
- REST: `https://api.mekodata.ai/api/v1`
- Datapack: **SolveOnce** (`8a45e4a1-6f56-4f09-8459-4c8e498ac98f`, owner grant)
- `python scripts/seed.py` → `Backend: Meko Cloud`, **7 documents uploaded, 30 chunks indexed** (all `COMPLETED`)
- Sidebar shows **Context layer: Meko Cloud** (see `docs/screenshots/meko_live_dashboard.png`)

## Live ticket flow

The saved demo state (`.solveonce/state.sqlite3`) was produced by these live Meko Cloud runs:

| Ticket | Customer | Path | Steps | Tokens | Wall time | Outcome |
|---|---|---|---:|---:|---:|---|
| `TCK-1001` | Northstar Freight | First occurrence (`sso_login_loop`), stopped at the human approval gate | 8 | 2,186 | 6.7 s | `awaiting_approval`; 4 KB chunks retrieved, 3 diagnostics, reply resolved |
| `TCK-1001` | Northstar Freight | Approved by *Priya (Support Lead)* | 11 | 2,186 | +7.4 s | `solved`; Curator saved learning `0b480d4e-cb78-4da5-955f-e221565147c7`, stored the conversation turn, recorded token usage |
| `TCK-1013` | Helio Energy | Repeat of `sso_login_loop` | 6 | 1,745 | 9.8 s | `solved`; reused the verified learning from `curator-agent` (relevance 0.69), skipped diagnostics |

Notes:

- `TCK-1013` called `context_search` and received **8 items: 3 memory, 3 knowledge-base, 2 conversation**. An earlier live run of the same warm ticket, before Meko's ambient memories had accumulated, measured **1,485 tokens in 7.2 s**.
- Tokens are deterministic `ceil(chars / 4)` estimates of prompts/replies (LLM polish off). Wall time includes Meko network round-trips (live MCP calls take seconds; the local mirror takes milliseconds).
- Cloud datapack state after the run: **7 knowledge docs / 30 chunks**, **1 verified learning** `[SOLUTION][family:sso_login_loop]` written by `curator-agent`, plus **2 ambient memories** auto-extracted by Meko from the saved conversations (3 memory rows total).
- Screenshots: `docs/screenshots/meko_live_dashboard.png`, `meko_live_warm.png`, `meko_live_memory.png`.

## What the live API taught us (and what was fixed)

1. **Schemas**: MCP `metadata` arguments must be JSON strings; `conversation_id` is required by `context_search`, `memory_add`, `memory_get_all`, `conversation_create`-scoped `conversation_add_message`/delete; `conversation_add_message` must use the same `agent_id` that created the conversation. The client now sends all of these correctly (`solveonce/meko_client.py`).
2. **Result shapes**: `context_search` returns buckets under `results.knowledge_base` (chunk fields `chunk_text`, `rerank_score`, `rank`), `results.memory` (`memory`, `score`, `metadata`) and `results.conversation` (`hits`, `thread`). `memory_add` returns `{"results": [{"id": ...}]}`. `_normalize_hits`/`memory_add`/`memory_list` parse these shapes.
3. **Error payloads**: some MCP failures arrive as a normal JSON object `{"error": "...", "detail": "..."}` rather than `isError`. `McpHttpClient.call_tool` now raises `MekoError` for any truthy `error` field, so failures are surfaced instead of silently treated as success.
4. **Ambient memories**: Meko automatically extracts memories from saved conversations. SolveOnce only reuses `[SOLUTION][family:<key>]` learnings after human approval, and the Memory page separates **verified learnings** from **ambient memories** (and does not offer promotion there in Cloud mode).
5. **Promotion semantics**: REST `POST /promote-memories` moves a memory into the shared Learnings knowledge base and removes it from private memory search. Promotion is therefore only exposed in the local mirror UI; on Meko Cloud, collective promotion is handled from the Meko portal.
6. **Encoding**: some returned fields were UTF-8 decoded as cp1252/Latin-1 (for example the arrow `→` came back as a two/three-byte mojibake sequence). `_fix_mojibake` repairs clean round-trips on retrieval.
7. **Status**: datapack details provide knowledge chunk count (`knowledge_count`) but not document count, so the Meko backend fills `knowledge_documents` from `GET …/knowledge-bases/documents`.

## Reproduce

```bash
cp .env.example .env          # set MEKO_API_KEY=mko_tkn_...
python scripts/seed.py        # uploads 7 docs to the SolveOnce datapack
streamlit run app.py          # sidebar should show "Meko Cloud"
```

To observe a fresh cold → approve → warm flow on Meko Cloud after this verification, point `MEKO_DATAPACK` at a new datapack name (for example `SolveOnceDemo`) so `TCK-1001` has no existing `sso_login_loop` learning yet.
