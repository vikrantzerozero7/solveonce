"""Deterministic agent skills: triage classification and reply composition."""

from __future__ import annotations

import re
from typing import Any

from .data import load_playbook, playbook_by_family
from .textutil import tokenize

FAMILY_PATTERNS: dict[str, list[tuple[str, float]]] = {
    "sso_login_loop": [
        ("login loop", 4), ("saml", 4), ("sso", 3), ("identity provider", 2),
        ("assertion", 3), ("clock skew", 4), ("okta", 2), ("entra", 2),
        ("sign-in loop", 4), ("bounced back", 2), ("sso redirect", 3),
    ],
    "webhook_signature_401": [
        ("webhook", 5), ("x-nimbus-signature", 6), ("signature", 3), ("hmac", 4),
        ("deliveries", 2), ("delivery", 1), ("401", 3), ("receiver", 2),
        ("signing secret", 5), ("webhook secret", 4),
    ],
    "invoice_vat_address": [
        ("invoice", 4), ("vat", 5), ("tax id", 5), ("billing address", 5),
        ("legal entity", 3), ("credit note", 3), ("reissue", 4), ("tax number", 4),
    ],
    "seat_count_sync": [
        ("seat count", 5), ("seats", 4), ("seat", 3), ("deactivated", 3),
        ("scim", 4), ("directory sync", 4), ("offboarding", 3), ("prorated", 2),
        ("overcharged", 2), ("seat usage", 4),
    ],
    "email_notifications_missing": [
        ("notification email", 5), ("emails", 2), ("email", 1), ("spf", 5),
        ("dkim", 5), ("dmarc", 4), ("sending domain", 5), ("suppression", 4),
        ("deliverability", 4), ("spam", 3), ("sender domain", 4), ("pending verification", 3),
    ],
    "csv_import_date_format": [
        ("csv", 5), ("import", 3), ("invalid date", 5), ("invalid_date", 5),
        ("date format", 4), ("dd/mm", 4), ("excel", 3), ("serial number", 3),
        ("date column", 4), ("rows", 1), ("encoding", 2),
    ],
    "api_rate_limit_429": [
        ("429", 5), ("rate limit", 5), ("rate_limit", 5), ("throttl", 4),
        ("requests per minute", 4), ("too many requests", 4), ("api", 2),
        ("burst", 2), ("api token", 3), ("api key", 2),
    ],
    "dashboard_timezone": [
        ("timezone", 5), ("time zone", 5), ("timestamps", 4), ("utc", 4),
        ("dashboard", 2), ("date buckets", 4), ("analytics charts", 3),
        ("bucket", 2), ("hours", 1),
    ],
    "two_factor_reset": [
        ("2fa", 5), ("two-factor", 5), ("two factor", 5), ("authenticator", 5),
        ("totp", 5), ("recovery code", 4), ("locked out", 4), ("lost", 1),
        ("factory-reset", 2), ("mfa", 3),
    ],
    "password_reset_expired": [
        ("reset link", 5), ("password reset", 5), ("reset email", 4),
        ("reset password", 4), ("link expired", 4), ("invalid or has expired", 4),
        ("expired", 2), ("forgot password", 4), ("reset links", 4),
    ],
    "attachment_upload_limit": [
        ("attachment", 5), ("upload", 3), ("413", 5), ("file too large", 5),
        ("pdf", 2), ("uploading", 3), ("attachment limit", 5), ("large", 1),
        ("limit is 25", 4), ("scan bundles", 3),
    ],
    "duplicate_charge_refund": [
        ("refund", 5), ("charged twice", 5), ("duplicate charge", 5),
        ("duplicate payment", 5), ("billed twice", 5), ("duplicate", 3),
        ("paid twice", 5), ("payment", 1), ("card statement", 3), ("void", 2),
    ],
}


def classify_ticket(ticket: dict[str, Any]) -> dict[str, Any]:
    """Transparent keyword-weight triage. Deterministic and testable."""
    text = f"{ticket.get('subject', '')}\n{ticket.get('body', '')}".lower()
    scores: dict[str, float] = {}
    rationale: dict[str, list[str]] = {}
    for family, patterns in FAMILY_PATTERNS.items():
        total = 0.0
        matched: list[str] = []
        for pattern, weight in patterns:
            count = text.count(pattern)
            if count:
                total += weight * min(2, count)
                matched.append(pattern)
        scores[family] = round(total, 2)
        rationale[family] = matched
    ranked = sorted(scores.items(), key=lambda kv: kv[1], reverse=True)
    family, top = ranked[0]
    second = ranked[1][1] if len(ranked) > 1 else 0.0
    denominator = sum(v for _, v in ranked) or 1.0
    confidence = round(min(0.99, max(0.35, (top - second * 0.5) / max(top, 1.0) * (top / denominator) ** 0.25)), 2)

    pb = playbook_by_family()[family]
    return {
        "family": family,
        "title": pb["title"],
        "category": pb["category"],
        "priority": ticket.get("priority") or pb["priority"],
        "confidence": confidence,
        "score": top,
        "runner_up": ranked[1][0] if len(ranked) > 1 else "",
        "matched_terms": rationale[family][:6],
    }


def check_resolution(reply: str, markers: list[str]) -> bool:
    """A reply counts as resolved when it contains the playbook's fix markers."""
    if not reply:
        return False
    low = reply.lower()
    hits = sum(1 for marker in markers if marker.lower() in low)
    return hits == len(markers)


def _first_name(ticket: dict[str, Any]) -> str:
    return str(ticket.get("requester_name") or "there").split()[0]


def compose_reply(
    ticket: dict[str, Any],
    fix_text: str,
    markers: list[str],
    memory_reused: bool = False,
) -> str:
    """Compose a grounded customer reply from the fix (verbatim steps preserved)."""
    name = _first_name(ticket)
    source_line = (
        "We're reusing a verified fix from a similar case we solved earlier, so you get the answer straight away."
        if memory_reused
        else "Thanks for the details — here is what we found and how to fix it."
    )
    reply = (
        f"Hi {name},\n\n"
        f"{source_line}\n\n"
        f"{fix_text.strip()}\n\n"
        f"Once you've tried this, reply here and let us know how it went — if anything still blocks you, "
        f"we'll escalate to a specialist with the diagnostics we've already collected.\n\n"
        f"Best,\nSolveOnce Support"
    )
    low = reply.lower()
    missing = [m for m in markers if m.lower() not in low]
    if missing:
        reply += "\n\nKey steps: " + "; ".join(missing)
    return reply


def warm_fix_from_memory(memory_text: str) -> str:
    """Extract the resolution portion from a stored Meko learning."""
    text = memory_text.strip()
    if "Resolution:" in text:
        return text.split("Resolution:", 1)[1].strip()
    return text


def memory_family_tag(text: str) -> str | None:
    match = re.search(r"\[family:([a-z0-9_]+)\]", text or "", flags=re.IGNORECASE)
    return match.group(1).lower() if match else None


def symptom_query(ticket: dict[str, Any]) -> str:
    return f"{ticket.get('subject', '')}\n{ticket.get('body', '')}".strip()
