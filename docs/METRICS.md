# SolveOnce — Benchmark Metrics & Methodology

Reproduce: `python scripts/run_eval.py` → writes `results/eval_results.json`, `results/eval_report.md`, `results/eval_tickets.csv`.
Benchmark run: deterministic policy engine, **local Meko-compatible mirror** (no network, no LLM, no Meko quota consumed). Last generated: 2026-12-21 (UTC).

## Headline

| Metric | Baseline (no shared memory) | SolveOnce + Meko | Change |
|---|---:|---:|---:|
| Tickets resolved (all required fix markers present) | 32 / 32 | 32 / 32 | same quality |
| Avg tokens / ticket — all 32 | 8,339.4 | 2,168.5 | **-74.0%** |
| Avg tokens / ticket — first-time (12) | 8,342.1 | 3,000.2 | -64.0% |
| Avg tokens / ticket — repeat (20) | 8,337.8 | 1,669.5 | **-80.0%** |
| Avg agent steps / ticket — all 32 | 7.0 | 7.9 | +12.6% |
| Avg agent steps / ticket — first-time (12) | 7.0 | 11.0 | +57.1% |
| Avg agent steps / ticket — repeat (20) | 7.0 | 6.0 | **-14.3%** |
| Repeat tickets auto-resolved from verified memory | 0 / 20 | **20 / 20** | — |
| Learnings saved after approval | 0 | **12** (one per family) | — |
| Total tokens across 32 tickets | 266,861 | 69,393 | **-74.0%** |
| Average tokens saved per repeat ticket | — | **6,668** | — |

**Within SolveOnce — repeat vs first-time:** tokens **-44.4%** (3,000 → 1,670), steps **-45.5%** (11 → 6).

**Why are first-time tickets slightly more expensive in steps than baseline?** A cold SolveOnce ticket writes the approved learning (`memory_add`), saves the conversation turn, and records token usage — 4 extra steps (11 vs 7). Baseline skips all learning. The extra ~4 steps are the one-time investment; every repeat ticket then resolves in 6 steps with no diagnostics. Cold tickets still use ~64% fewer tokens than baseline because Meko returns 2–4 relevant chunks instead of stuffing all 7 documents into every prompt.

## Segment breakdown

| Segment | Tickets | Baseline steps | Meko steps | Baseline tokens | Meko tokens |
|---|---:|---:|---:|---:|---:|
| First-time (cold) | 12 | 7.0 | 11.0 | 8,342.1 | 3,000.2 |
| Repeat (warm) | 20 | 7.0 | 6.0 | 8,337.8 | 1,669.5 |
| All | 32 | 7.0 | 7.9 | 8,339.4 | 2,168.5 |

## Per-ticket results

| Ticket | Family | Type | Baseline tokens | Meko tokens | Token saving | Baseline steps | Meko steps | Outcome |
|---|---|---|---:|---:|---:|---:|---:|---|
| TCK-1001 | sso_login_loop | first | 8,324 | 2,691 | 67.7% | 7 | 11 | learned |
| TCK-1002 | webhook_signature_401 | first | 8,394 | 3,155 | 62.4% | 7 | 11 | learned |
| TCK-1003 | invoice_vat_address | first | 8,347 | 2,983 | 64.3% | 7 | 11 | learned |
| TCK-1004 | seat_count_sync | first | 8,323 | 2,891 | 65.3% | 7 | 11 | learned |
| TCK-1005 | email_notifications_missing | first | 8,358 | 3,025 | 63.8% | 7 | 11 | learned |
| TCK-1006 | csv_import_date_format | first | 8,313 | 3,050 | 63.3% | 7 | 11 | learned |
| TCK-1007 | api_rate_limit_429 | first | 8,362 | 3,101 | 62.9% | 7 | 11 | learned |
| TCK-1008 | dashboard_timezone | first | 8,318 | 2,996 | 64.0% | 7 | 11 | learned |
| TCK-1009 | two_factor_reset | first | 8,318 | 3,079 | 63.0% | 7 | 11 | learned |
| TCK-1010 | password_reset_expired | first | 8,321 | 2,987 | 64.1% | 7 | 11 | learned |
| TCK-1011 | attachment_upload_limit | first | 8,348 | 3,099 | 62.9% | 7 | 11 | learned |
| TCK-1012 | duplicate_charge_refund | first | 8,379 | 2,946 | 64.8% | 7 | 11 | learned |
| TCK-1013 | sso_login_loop | repeat | 8,364 | 1,672 | 80.0% | 7 | 6 | reused memory |
| TCK-1014 | webhook_signature_401 | repeat | 8,417 | 1,739 | 79.3% | 7 | 6 | reused memory |
| TCK-1015 | invoice_vat_address | repeat | 8,342 | 1,646 | 80.3% | 7 | 6 | reused memory |
| TCK-1016 | seat_count_sync | repeat | 8,288 | 1,634 | 80.3% | 7 | 6 | reused memory |
| TCK-1017 | email_notifications_missing | repeat | 8,333 | 1,630 | 80.4% | 7 | 6 | reused memory |
| TCK-1018 | csv_import_date_format | repeat | 8,320 | 1,664 | 80.0% | 7 | 6 | reused memory |
| TCK-1019 | api_rate_limit_429 | repeat | 8,360 | 1,682 | 79.9% | 7 | 6 | reused memory |
| TCK-1020 | dashboard_timezone | repeat | 8,320 | 1,687 | 79.7% | 7 | 6 | reused memory |
| TCK-1021 | two_factor_reset | repeat | 8,328 | 1,693 | 79.7% | 7 | 6 | reused memory |
| TCK-1022 | password_reset_expired | repeat | 8,324 | 1,700 | 79.6% | 7 | 6 | reused memory |
| TCK-1023 | attachment_upload_limit | repeat | 8,347 | 1,690 | 79.8% | 7 | 6 | reused memory |
| TCK-1024 | duplicate_charge_refund | repeat | 8,390 | 1,638 | 80.5% | 7 | 6 | reused memory |
| TCK-1025 | sso_login_loop | repeat | 8,354 | 1,702 | 79.6% | 7 | 6 | reused memory |
| TCK-1026 | webhook_signature_401 | repeat | 8,361 | 1,655 | 80.2% | 7 | 6 | reused memory |
| TCK-1027 | invoice_vat_address | repeat | 8,323 | 1,629 | 80.4% | 7 | 6 | reused memory |
| TCK-1028 | seat_count_sync | repeat | 8,273 | 1,626 | 80.3% | 7 | 6 | reused memory |
| TCK-1029 | email_notifications_missing | repeat | 8,321 | 1,689 | 79.7% | 7 | 6 | reused memory |
| TCK-1030 | csv_import_date_format | repeat | 8,318 | 1,661 | 80.0% | 7 | 6 | reused memory |
| TCK-1031 | api_rate_limit_429 | repeat | 8,367 | 1,695 | 79.7% | 7 | 6 | reused memory |
| TCK-1032 | two_factor_reset | repeat | 8,306 | 1,658 | 80.0% | 7 | 6 | reused memory |

## Methodology

1. **Fresh state**: a dedicated benchmark SQLite database is deleted and recreated. 7 KB documents are seeded.
2. **Baseline pass** (32 tickets, in order): triage → stuff the entire KB into the prompt → 3 diagnostics → compose → close. No memory reads or writes.
3. **Meko pass** (fresh DB again, same 32 tickets, same order): triage → `context_search` → warm reuse if the family's verified memory is found, otherwise KB chunks + 3 diagnostics + compose + human approval (auto-approved in batch by `support-lead`) + `memory_add` + conversation turn + token usage.
4. **Scoring**: a reply is resolved only if it contains every required fix marker for the ticket's family (ground truth in `data/ground_truth.json`). Both modes are scored identically.
5. **Tokens**: `ceil(characters / 4)` per prompt/output step (transparent estimator, no tokenizer dependency). When an LLM provider is configured in the live app, actual provider usage is recorded where available.
6. **Latency**: wall-clock orchestration time on the local mirror (a few ms per ticket) — it is not a meaningful LLM/network/human latency measure, so it is excluded from headline claims.

## Reproducibility & caveats

- The benchmark intentionally runs on the **local Meko-compatible mirror** so anyone can reproduce the numbers offline and so repeated runs do not burn Meko Cloud free-tier quota. The Meko backend implements the same operations through Meko's MCP/REST APIs and is used by the live app whenever `MEKO_API_KEY` is configured.
- Ticket set is synthetic and balanced (12 families, 20 repeats covering all families), so the repeat-reuse rate is an upper bound for a curated support queue, not a claim about arbitrary real-world tickets.
- Diagnostics are deterministic simulated tools, so cold/repeat steps are exact rather than stochastic. With a real LLM, absolute token counts would change, but the structural savings (skipping diagnostics, retrieving 2–4 chunks instead of the full KB, shorter warm prompt) remain.
- No LLM calls are made during the benchmark; results do not depend on any paid or external service.
