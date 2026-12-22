# SolveOnce Support Operations Playbook (Fictional)

This playbook describes how support agents at a NimbusDesk customer use the SolveOnce workflow.

## Principles
1. Search before solving. Check shared memory and the knowledge base before running diagnostics or asking the customer for more information.
2. One verified fix becomes every agent's memory. When a resolution is confirmed, save it to the Meko datapack as a durable learning.
3. Human in the loop for new learnings. First-time fixes are reviewed by a human support lead before they are written to shared memory. Reused fixes that were already verified do not need re-approval.
4. Show your work. Every ticket stores a decision trace with the searches, diagnostic tool calls, approvals and token usage behind the reply.

## Escalation matrix
- Priority high: first response within 1 hour; escalation to the on-call engineer after 4 hours without a verified fix.
- Priority medium: first response within 4 hours; escalation after 1 business day.
- Priority low: first response within 1 business day.
- Security or 2FA lockout requests require workspace owner confirmation before any reset.

## Learning format
Approved fixes are stored with a family tag, the symptom description, the concrete step-by-step resolution and the approving agent. Example: `[SOLUTION][family: sso_login_loop] When SSO users loop ... Fix: ...`

## Metrics we track
- First-time vs repeat resolution: steps, latency and tokens.
- Memory reuse rate: percentage of repeat tickets auto-resolved from a prior verified fix.
- Escalation rate and customer satisfaction.
- Token spend per resolved ticket, measured by the context engine.
