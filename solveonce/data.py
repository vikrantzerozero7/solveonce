"""Dataset loaders for SolveOnce (synthetic tickets, playbook, knowledge base)."""

from __future__ import annotations

import json
from functools import lru_cache
from pathlib import Path
from typing import Any

from .config import DATA_DIR, KNOWLEDGE_DIR


@lru_cache(maxsize=1)
def _tickets() -> list[dict[str, Any]]:
    return json.loads((DATA_DIR / "tickets.json").read_text(encoding="utf-8"))


def load_tickets() -> list[dict[str, Any]]:
    return [dict(t) for t in _tickets()]


@lru_cache(maxsize=1)
def _ground_truth() -> dict[str, dict[str, Any]]:
    return json.loads((DATA_DIR / "ground_truth.json").read_text(encoding="utf-8"))


def load_ground_truth() -> dict[str, dict[str, Any]]:
    return {k: dict(v) for k, v in _ground_truth().items()}


@lru_cache(maxsize=1)
def _playbook() -> list[dict[str, Any]]:
    return json.loads((DATA_DIR / "playbook.json").read_text(encoding="utf-8"))


def load_playbook() -> list[dict[str, Any]]:
    return [dict(p) for p in _playbook()]


def playbook_by_family() -> dict[str, dict[str, Any]]:
    return {p["family"]: p for p in load_playbook()}


def load_kb_docs() -> dict[str, str]:
    docs: dict[str, str] = {}
    for path in sorted(Path(KNOWLEDGE_DIR).glob("*.md")):
        docs[path.name] = path.read_text(encoding="utf-8")
    return docs


def full_kb_packet() -> str:
    """The naive baseline context packet: every knowledge doc in every prompt."""
    parts = []
    for name, content in load_kb_docs().items():
        parts.append(f"### DOCUMENT: {name}\n{content.strip()}")
    return "\n\n".join(parts)
