# SolveOnce — Architecture

## Overview

SolveOnce is a support automation system built on **Meko** as its single shared context layer. It separates *solving* a ticket from *learning* from it:

- **Solving** = triage + context search + (reuse a verified fix OR run diagnostics and compose a new one).
- **Learning** = a human approves the verified fix, then the curator writes it to Meko shared memory together with the conversation trace and token accounting.

The codebase is a small Python package (`solveonce/`) with a Streamlit UI (`app.py`). It has no server dependencies beyond Python, `requests`, `pandas`, `streamlit`.

```text
┌──────────────────────────── Streamlit UI (app.py) ────────────────────────────┐
│ Dashboard │ Solve Ticket │ Queue │ Memory & Learnings │ KB │ Benchmark │ Trace │
└───────────────────────────────────┬────────────────────────────────────────────┘
                                    │
                         ┌──────────▼──────────┐
                         │    SupportEngine    │  engine.py
                         │  triage → resolve → │
                         │  approval → curate  │
                         └──────┬───────┬──────┘
                                │       │
              ┌─────────────────▼─┐   ┌─▼──────────────────────────┐
              │ MekoCloudBackend  │   │ LocalMirrorBackend         │
              │ meko_client.py    │   │ local_mirror.py (SQLite)   │
              │  • MCP tools      │   │  same high-level API:      │
              │  • REST Datapack  │   │  search / memory_add /     │
              └────────┬──────────┘   │  conversations / usage /   │
                       │              │  artifacts / datapacks     │
             ┌─────────▼─────────┐    └────────────────────────────┘
             │  Meko Cloud       │
             │  mcp.mekodata.ai  │  Bearer auth, Streamable HTTP (JSON/SSE)
             │  api.mekodata.ai  │  Datapack REST + S3 upload flow
             └───────────────────┘
```

Backend selection is explicit and visible in the UI sidebar:

- `MEKO_API_KEY` set and `MEKO_FORCE_LOCAL` not truthy → `MekoCloudBackend` (**Meko Cloud**).
- otherwise → `LocalMirrorBackend` (**Local Meko-compatible mirror · dev mode**).

The mirror exists so tests, benchmarks, offline development and screenshots are reproducible without network or quota. It mirrors the Meko primitives (JSON search hits with source types, memories, conversations/messages, token usage, artifacts, datapacks, knowledge documents) and is never labelled as Meko Cloud.

---

## Ticket lifecycle

### Cold ticket (no verified memory for the family)

```text
ticket
  │
  ├─ 1. conversation_create (agent solver-agent, session=ticket-id, metadata ticket/customer/channel)
  ├─ 2. triage-agent: classify(ticket)  → family, category, priority, confidence, matched terms
  ├─ 3. triage-agent: context_search(query=subject+body, memory + KB + conversations)
  │        └─ no memory tagged [family:<key>] above threshold
  ├─ 4. resolver-agent: pick top KB chunks from the search results
  ├─ 5. resolver-agent: run 3 diagnostics for the family (tool + finding)
  ├─ 6. resolver-agent: compose grounded reply (deterministic, or LLM polish preserving markers)
  ├─ 7. human-approver: approve or reject the proposed learning
  │        └─ reject → status=escalated, nothing saved, trace ends
  │        └─ approve ↓
  ├─ 8. curator-agent: memory_add("[SOLUTION][family:<key>] Verified fix …", metadata={family, ticket_id, verified, markers, approved_by})
  ├─ 9. curator-agent: conversation_add_message(reply, reasoning, plan, metadata)
  └─ 10. curator-agent: track_token_usage(tokens from resolver steps)
```

Cold tickets are deliberately more expensive in steps (11 vs 7 for baseline) because they persist the learning, the conversation trace and token usage in Meko. That is the investment that repeat tickets pay back.

### Warm ticket (verified memory exists)

```text
ticket
  ├─ 1. conversation_create
  ├─ 2. triage-agent: classify  → family
  ├─ 3. triage-agent: context_search
  │        └─ memory hit tagged [family:<key>] with score ≥ threshold  (local: 0.08, Meko: 0.05)
  ├─ 4. resolver-agent: reuse verified fix from the memory (skip diagnostics entirely)
  │        reply composed from the "Resolution:" section of the memory (or full memory text)
  ├─ 5. solver-agent: conversation_add_message(reply, reasoning mentions skipped diagnostics, plan)
  └─ 6. solver-agent: track_token_usage
```

The memory is reused **only** when the tag family matches the classified family, so an unrelated high-scoring memory can never hijack a ticket. The reply still gets verified against the playbook's required fix markers.

### Approval gate

`SupportEngine.solve_ticket(..., auto_approve=False)` returns a run with status `awaiting_approval`, persists it in the local `AppStore`, and renders Approve / Reject controls. `approve_run` resumes the cold flow at step 7 (`_finish_cold_run`), `reject_run` records `human.reject` and marks the ticket `escalated` without writing to memory. The CLI benchmark uses `auto_approve=True` with approver `support-lead` for speed; the UI defaults to approval required.

### Baseline mode (comparison only)

`solve_baseline` simulates a fresh agent with no shared memory: triage, then the **whole knowledge base stuffed into the prompt** (one step with the full KB text), then the same 3 diagnostics, compose, close. It never reads or writes memories and does not create Meko conversations. That isolates the effect of shared memory + targeted retrieval.

---

## Modules

| File | Responsibility |
|---|---|
| `solveonce/config.py` | Frozen `Settings` dataclass from env (+ `.env` loader that never overrides real env vars), paths, `estimate_tokens = ceil(len/4)`. |
| `solveonce/data.py` | Load `tickets.json`, `playbook.json`, `ground_truth.json`, KB markdown; `full_kb_packet()` for baseline. |
| `solveonce/models.py` | `SearchHit` (normalised search result), `TraceStep` helpers. |
| `solveonce/agents.py` | Keyword-weight triage classifier with confidence, marker-based resolution check, grounded reply composer, memory tag parser, warm fix extractor. |
| `solveonce/engine.py` | `SupportEngine`: flow orchestration, trace construction, token accounting, approval/rejection, persistent runs. |
| `solveonce/meko_client.py` | `McpHttpClient` (MCP Streamable HTTP JSON-RPC), `MekoRestClient`, `MekoCloudBackend`, `_normalize_hits` for varied search response shapes. |
| `solveonce/local_mirror.py` | SQLite mirror backend + schema. |
| `solveonce/store.py` | Local app state (`app_kv`, `ticket_runs`). Separate from the context backend so clearing app state does not delete Meko data. |
| `solveonce/llm.py` | Optional OpenAI-compatible `/chat/completions` client returning usage. |
| `solveonce/evaluation.py` | Isolated benchmark DB, baseline + Meko passes, JSON/Markdown/CSV reports. |
| `solveonce/textutil.py` | Tokenizer (alphanumeric + underscore, splitting camel/underscore keys carefully), overlap scoring, markdown chunker. |
| `app.py` | Streamlit UI with custom CSS theme (dark purple + lime), deep links (`?page=…`, `?ticket=…&autorun=1&approval=on|off`). |

---

## Meko client details

### MCP Streamable HTTP (`McpHttpClient`)

- Endpoint default `https://mcp.mekodata.ai/mcp`; headers `Authorization: Bearer <key>`, `User-Agent`, `Accept: application/json, text/event-stream`.
- `initialize` → captures `Mcp-Session-Id` response header and negotiated `protocolVersion` → sends `notifications/initialized` (202, no body).
- `tools/call` accepts JSON or SSE (`data:` lines) responses; extracts `structuredContent` or parses the first text content block as JSON.
- On session/initialization errors, drops the session and retries once.
- 401/403 and 429 produce explicit errors rather than silent fallbacks.

### Tool argument mapping (`MekoCloudBackend`)

| Method | MCP tool / REST | Notes |
|---|---|---|
| `search` | `context_search` | args: `query`, `datapack_id`, `agent_id`, `conversation_id`, `limit`; normalises memory / knowledge base / conversation buckets. |
| `memory_add` | `memory_add` | args: `text`, `datapack_id`, `agent_id`, `conversation_id`, JSON-string `metadata`; returns `results[0].id`. |
| `memory_list` | `memory_get_all` when a `conversation_id` is given, else REST `GET /memories` + `GET /promoted-memories` | dedupes promoted rows, supports `promoted`. |
| `memory_promote` | REST `POST /promote-memories` | moves a memory into the shared Learnings KB; exposed on the local mirror, managed in the Meko portal on Cloud. |
| `conversation_create` | `conversation_create` | `datapack_id`, `agent_id`, `session_id`, `title`, `metadata`. |
| `conversation_add_message` | `conversation_add_message` | input, output, reasoning, plan, metadata. |
| `track_token_usage` | `track_token_usage` | conversation-scoped token totals. |
| `ensure_datapack` | `GET /datapacks` → `POST /datapacks` | finds by `datapack_name` or creates. |
| `upload_knowledge` | `POST /datapacks/{id}/knowledge-bases/upload-url` → S3 POST → poll status | S3 POST intentionally omits `Authorization`; polls every 2 s up to 90 s until `completed`/`failed`/`abandoned`/`oversized`. |
| `list_documents` | `GET /datapacks/{id}/knowledge-bases/documents` | paginated. |
| `artifact_put` / `artifact_get` | `POST/GET /datapacks/{id}/artifacts…` | base64 JSON content. |

Search response normalisation (`_normalize_hits`) tolerates several shapes: bucketed `memory` / `knowledge_base` / `conversations`, nested `data/results`, flat `results` with a `source` field, and text found under keys like `text`, `content`, `chunk_text`, `memory`, `message`. Scores are read from `score`, `relevance`, `similarity`, etc.

### Error handling

- MCP/REST failures raise `MekoError` with a readable message; the UI catches them per action and shows the error while keeping the sidebar status.
- `MekoCloudBackend.reset()` refuses to wipe Meko data from the demo UI (only local app runs are cleared; datapack data must be deleted in the Meko portal). The local mirror can be reset freely.
- Knowledge seeding is idempotent by filename (+ content hash on the mirror) and skips already-present documents.

---

## Local mirror search

The mirror scores every chunk/memory/message against the query using token overlap weighted by inverse document frequency, with small boosts for memories (×1.06, capped at 0.99) and a penalty for conversation messages (×0.92). Results keep a few hits from each source (cap ≈ `limit/2 + 1`) so one source cannot hide the others, then sort by score.

Memories are short, keyword-dense, and tagged `[SOLUTION][family:<key>]`. Even with paraphrased ticket text, the token overlap for the correct family stays above threshold, which is what enables 20/20 reuse on the synthetic set. The warm path also re-verifies the resolved reply against the family's fix markers, so a bad match would be caught rather than shipped.

---

## Data model of a learning

```text
[SOLUTION][family:sso_login_loop] Verified fix for SSO / SAML login loop.
Symptoms: identity provider users bounce between IdP and NimbusDesk sign-in,
SAML assertion expired, login loop after redirect.
Resolution: Enable the 5-minute SSO clock skew tolerance in Admin → Security →
Single Sign-On, re-sync IdP metadata, and verify the ACS URL
https://app.nimbusdesk.example/sso/saml/acs. Ask the user to retry in a private window.
(Verified on ticket TCK-1001; approved by Priya (support lead); human-in-the-loop.)
```

Metadata stored alongside: `family`, `ticket_id`, `verified`, `markers`, `approved_by`.

The tag makes memories self-describing and family-addressable; the natural-language resolution is what the warm resolver replies with.

---

## Extension points

- **Real diagnostic tools**: replace the `pb["diagnostics"]` loop in `engine.py` with calls to real admin/API tools; keep the `_append_step` trace contract.
- **Real ticketing**: `tickets.json` is the seam; `solve_ticket` accepts any ticket dict with `ticket_id`, `subject`, `body`, `customer`, `requester_name`, `priority`.
- **Embedding triage / retrieval**: plug an LLM or embedding classifier inside `classify_ticket` or use Meko's server-side search directly (the Meko backend already returns server-ranked hits).
- **Outbound artifacts**: `artifact_put` can persist digests or post-mortems per ticket; `tests/test_engine.py` exercises the round-trip.
- **Meko promotion**: promote frequently reused learnings to collective memory from the Memory page.
