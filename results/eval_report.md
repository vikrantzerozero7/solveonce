# SolveOnce benchmark — first-time vs repeat resolutions

Generated: 2026-12-22T01:13:13.464168+00:00

## Headline results

| Metric | Baseline (no shared memory) | SolveOnce + Meko | Change |
|---|---:|---:|---:|
| Tickets resolved | 32 / 32 | 32 / 32 | same quality |
| Avg tokens / ticket (all) | 8,339.4 | 2,168.5 | **-74.0%** |
| Avg tokens / ticket (first-time) | 8,342.1 | 3,000.2 | -64.0% |
| Avg tokens / ticket (repeat) | 8,337.8 | 1,669.5 | **-80.0%** |
| Avg agent steps / ticket (all) | 7 | 7.9 | +12.6% |
| Avg agent steps / ticket (repeat) | 7 | 6 | **-14.3%** |

- Repeat tickets auto-resolved from a verified Meko memory: **20 / 20**
- New verified learnings written to shared memory: **12** (one per issue family)
- Repeat tickets vs first-time tickets in Meko mode: **-44.4% tokens**, **-45.5% steps**
- Average tokens saved per repeat ticket vs baseline: **6,668.3**
- Total tokens across 32 tickets: baseline 266,861 vs Meko 69,393

## First-time vs repeat breakdown

| Segment | Baseline avg steps | Meko avg steps | Baseline avg tokens | Meko avg tokens | Token saving |
|---|---:|---:|---:|---:|---:|
| First-time (12 tickets) | 7 | 11 | 8,342.1 | 3,000.2 | 64.0% |
| Repeat (20 tickets) | 7 | 6 | 8,337.8 | 1,669.5 | 80.0% |

## Per-ticket results

| Ticket | Family | Type | Baseline tokens | Meko tokens | Saved | Baseline steps | Meko steps | Reused memory |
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
| TCK-1013 | sso_login_loop | repeat | 8,364 | 1,672 | 80.0% | 7 | 6 | yes |
| TCK-1014 | webhook_signature_401 | repeat | 8,417 | 1,739 | 79.3% | 7 | 6 | yes |
| TCK-1015 | invoice_vat_address | repeat | 8,342 | 1,646 | 80.3% | 7 | 6 | yes |
| TCK-1016 | seat_count_sync | repeat | 8,288 | 1,634 | 80.3% | 7 | 6 | yes |
| TCK-1017 | email_notifications_missing | repeat | 8,333 | 1,630 | 80.4% | 7 | 6 | yes |
| TCK-1018 | csv_import_date_format | repeat | 8,320 | 1,664 | 80.0% | 7 | 6 | yes |
| TCK-1019 | api_rate_limit_429 | repeat | 8,360 | 1,682 | 79.9% | 7 | 6 | yes |
| TCK-1020 | dashboard_timezone | repeat | 8,320 | 1,687 | 79.7% | 7 | 6 | yes |
| TCK-1021 | two_factor_reset | repeat | 8,328 | 1,693 | 79.7% | 7 | 6 | yes |
| TCK-1022 | password_reset_expired | repeat | 8,324 | 1,700 | 79.6% | 7 | 6 | yes |
| TCK-1023 | attachment_upload_limit | repeat | 8,347 | 1,690 | 79.8% | 7 | 6 | yes |
| TCK-1024 | duplicate_charge_refund | repeat | 8,390 | 1,638 | 80.5% | 7 | 6 | yes |
| TCK-1025 | sso_login_loop | repeat | 8,354 | 1,702 | 79.6% | 7 | 6 | yes |
| TCK-1026 | webhook_signature_401 | repeat | 8,361 | 1,655 | 80.2% | 7 | 6 | yes |
| TCK-1027 | invoice_vat_address | repeat | 8,323 | 1,629 | 80.4% | 7 | 6 | yes |
| TCK-1028 | seat_count_sync | repeat | 8,273 | 1,626 | 80.3% | 7 | 6 | yes |
| TCK-1029 | email_notifications_missing | repeat | 8,321 | 1,689 | 79.7% | 7 | 6 | yes |
| TCK-1030 | csv_import_date_format | repeat | 8,318 | 1,661 | 80.0% | 7 | 6 | yes |
| TCK-1031 | api_rate_limit_429 | repeat | 8,367 | 1,695 | 79.7% | 7 | 6 | yes |
| TCK-1032 | two_factor_reset | repeat | 8,306 | 1,658 | 80.0% | 7 | 6 | yes |

## Methodology

All 32 synthetic tickets are run in order: the 12 first-occurrence tickets first, then the 20 repeat tickets (paraphrased reports of the same 12 issue families). The baseline agent has no shared memory and stuffs the full NimbusDesk knowledge base into every ticket (context stuffing). The Meko run uses the same triage, diagnostics and reply templates, but searches shared context first and writes human-approved fixes to memory. Reused memories skip diagnostics and compose the reply from the verified learning. Both modes are scored with the same ground-truth fix markers. Token counts use a transparent estimator (ceil(characters / 4)) because the local benchmark runs the deterministic policy engine without an external LLM; when an LLM provider is configured, the app records actual provider token usage instead. Latency is wall-clock time in milliseconds on the local SQLite mirror, so it measures orchestration overhead rather than human or LLM latency.

## How to reproduce

```bash
python scripts/run_eval.py
```
