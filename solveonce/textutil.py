"""Shared data helpers: deterministic tokenisation and retrieval helpers."""

from __future__ import annotations

import math
import re
from collections import Counter

STOPWORDS = {
    "a", "an", "the", "and", "or", "but", "if", "then", "so", "to", "of", "in",
    "on", "at", "by", "for", "with", "from", "as", "is", "are", "was", "were",
    "be", "been", "being", "it", "its", "this", "that", "these", "those", "we",
    "our", "us", "i", "my", "me", "you", "your", "they", "them", "their", "he",
    "she", "his", "her", "do", "does", "did", "have", "has", "had", "can",
    "could", "would", "should", "will", "just", "not", "no", "yes", "up", "out",
    "about", "into", "over", "after", "before", "again", "still", "since", "than",
    "too", "very", "also", "any", "all", "some", "more", "most", "one", "two",
    "there", "here", "when", "what", "which", "who", "how", "why", "please",
    "hello", "hi", "thanks", "thank", "team", "help", "need", "needs", "get",
    "got", "still", "yet", "now", "today", "yesterday", "last", "week", "month",
    "morning", "time", "using", "use", "used", "make", "makes", "made", "like",
    "seem", "seems", "tried", "try", "trying", "know", "sure", "really", "want",
}


def tokenize(text: str) -> list[str]:
    raw = re.findall(r"[a-z0-9][a-z0-9_+.-]*", (text or "").lower())
    tokens: list[str] = []
    for tok in raw:
        tok = tok.strip("._-+")
        if len(tok) < 2 or tok in STOPWORDS:
            continue
        if tok.endswith("'s"):
            tok = tok[:-2]
        # tiny stemmer for plural / gerund forms
        for suffix, repl in (("ies", "y"), ("ing", ""), ("ed", ""), ("es", ""), ("s", "")):
            if len(tok) > len(suffix) + 2 and tok.endswith(suffix):
                tok = tok[: -len(suffix)] + repl
                break
        tokens.append(tok)
    return tokens


def overlap_score(query_tokens: list[str], doc_tokens: list[str], idf: dict[str, float]) -> float:
    if not query_tokens or not doc_tokens:
        return 0.0
    q = Counter(query_tokens)
    d = Counter(doc_tokens)
    matched_weight = 0.0
    total_weight = 0.0
    for tok, count in q.items():
        weight = idf.get(tok, 1.0) * (1.0 + 0.15 * (count - 1))
        total_weight += weight
        if tok in d:
            matched_weight += weight * min(1.0, 0.75 + 0.25 * math.log1p(d[tok]))
    return 0.0 if total_weight == 0 else round(matched_weight / total_weight, 4)


def chunk_markdown(text: str, target_chars: int = 900) -> list[str]:
    """Split a markdown document into overlapping-ish chunks by headings/paragraphs."""
    paragraphs = [p.strip() for p in re.split(r"\n\s*\n", text) if p.strip()]
    chunks: list[str] = []
    current: list[str] = []
    current_len = 0
    for para in paragraphs:
        if current and current_len + len(para) > target_chars:
            chunks.append("\n\n".join(current))
            current = [para]
            current_len = len(para)
        else:
            current.append(para)
            current_len += len(para) + 2
    if current:
        chunks.append("\n\n".join(current))
    return chunks or [text]
