"""Typed records shared by the Meko Cloud client, the local mirror and the agents."""

from __future__ import annotations

from dataclasses import asdict, dataclass, field
from typing import Any


@dataclass
class SearchHit:
    source: str  # memory | knowledge_base | conversation
    text: str
    score: float = 0.0
    id: str = ""
    metadata: dict[str, Any] = field(default_factory=dict)

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)

    @classmethod
    def from_dict(cls, d: dict[str, Any]) -> "SearchHit":
        return cls(
            source=d.get("source", "memory"),
            text=d.get("text", ""),
            score=float(d.get("score") or 0.0),
            id=str(d.get("id") or ""),
            metadata=dict(d.get("metadata") or {}),
        )


@dataclass
class TraceStep:
    n: int
    agent: str
    title: str
    tool: str = ""
    detail: str = ""
    tokens_in: int = 0
    tokens_out: int = 0
    duration_ms: int = 0
    meta: dict[str, Any] = field(default_factory=dict)

    @property
    def tokens(self) -> int:
        return self.tokens_in + self.tokens_out

    def to_dict(self) -> dict[str, Any]:
        d = asdict(self)
        d["tokens"] = self.tokens
        return d

    @classmethod
    def from_dict(cls, d: dict[str, Any]) -> "TraceStep":
        return cls(
            n=int(d.get("n", 0)),
            agent=d.get("agent", ""),
            title=d.get("title", ""),
            tool=d.get("tool", ""),
            detail=d.get("detail", ""),
            tokens_in=int(d.get("tokens_in", 0)),
            tokens_out=int(d.get("tokens_out", 0)),
            duration_ms=int(d.get("duration_ms", 0)),
            meta=dict(d.get("meta") or {}),
        )
