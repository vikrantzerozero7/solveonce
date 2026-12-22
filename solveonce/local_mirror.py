"""SQLite-backed local mirror of the Meko context primitives.

This exists so SolveOnce can run (and its tests / benchmark can be reproduced)
without network access or an API key. When ``MEKO_API_KEY`` is set, the app
uses the real Meko Cloud MCP + REST APIs instead. The mirror implements the
same high-level operations: datapacks, knowledge chunks, memories,
conversations, token traces and artifacts.
"""

from __future__ import annotations

import base64
import hashlib
import json
import math
import sqlite3
import uuid
from collections import Counter
from contextlib import contextmanager
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Iterator

from .config import default_db_path
from .models import SearchHit
from .textutil import chunk_markdown, overlap_score, tokenize


def _now() -> str:
    return datetime.now(timezone.utc).isoformat()


def _new_id() -> str:
    return str(uuid.uuid4())


SCHEMA = """
CREATE TABLE IF NOT EXISTS kv (
    key TEXT PRIMARY KEY,
    value TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS kb_docs (
    id TEXT PRIMARY KEY,
    datapack_id TEXT NOT NULL,
    filename TEXT NOT NULL,
    chunk_index INTEGER NOT NULL,
    text TEXT NOT NULL,
    content_hash TEXT,
    created_at TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS memories (
    id TEXT PRIMARY KEY,
    datapack_id TEXT NOT NULL,
    agent_id TEXT,
    conversation_id TEXT,
    text TEXT NOT NULL,
    metadata TEXT,
    promoted INTEGER NOT NULL DEFAULT 0,
    created_at TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS conversations (
    id TEXT PRIMARY KEY,
    datapack_id TEXT NOT NULL,
    agent_id TEXT,
    session_id TEXT,
    title TEXT,
    metadata TEXT,
    created_at TEXT NOT NULL,
    UNIQUE(datapack_id, session_id)
);
CREATE TABLE IF NOT EXISTS messages (
    id TEXT PRIMARY KEY,
    conversation_id TEXT NOT NULL,
    agent_id TEXT,
    input TEXT,
    output TEXT,
    reasoning TEXT,
    plan TEXT,
    metadata TEXT,
    created_at TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS token_usage (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    conversation_id TEXT,
    name TEXT,
    input_tokens INTEGER,
    output_tokens INTEGER,
    total_tokens INTEGER,
    model TEXT,
    created_at TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS artifacts (
    content_hash TEXT PRIMARY KEY,
    datapack_id TEXT,
    filename TEXT,
    content_type TEXT,
    content BLOB,
    size_bytes INTEGER,
    created_at TEXT NOT NULL
);
"""


class LocalMirrorBackend:
    """Local, deterministic, Meko-compatible context backend."""

    mode = "local"
    label = "Local Meko-compatible mirror"

    def __init__(self, db_path: str | Path | None = None):
        self.db_path = Path(db_path) if db_path else default_db_path()
        self.db_path.parent.mkdir(parents=True, exist_ok=True)
        with self._conn() as conn:
            conn.executescript(SCHEMA)

    @contextmanager
    def _conn(self) -> Iterator[sqlite3.Connection]:
        conn = sqlite3.connect(str(self.db_path), timeout=30)
        conn.row_factory = sqlite3.Row
        try:
            conn.execute("PRAGMA journal_mode=WAL")
            yield conn
            conn.commit()
        finally:
            conn.close()

    # ------------------------------------------------------------------ kv
    def _kv_get(self, key: str) -> str | None:
        with self._conn() as conn:
            row = conn.execute("SELECT value FROM kv WHERE key=?", (key,)).fetchone()
        return row["value"] if row else None

    def _kv_set(self, key: str, value: str) -> None:
        with self._conn() as conn:
            conn.execute(
                "INSERT INTO kv(key, value) VALUES(?, ?) ON CONFLICT(key) DO UPDATE SET value=excluded.value",
                (key, value),
            )

    # ------------------------------------------------------------- datapack
    def ensure_datapack(self, name: str = "SolveOnce") -> str:
        key = f"datapack:{name}"
        existing = self._kv_get(key)
        if existing:
            return existing
        datapack_id = _new_id()
        self._kv_set(key, datapack_id)
        self._kv_set("datapack_id", datapack_id)
        self._kv_set("datapack_name", name)
        return datapack_id

    def describe_datapack(self, datapack_id: str) -> dict[str, Any]:
        return {"datapack_id": datapack_id, "name": self._kv_get("datapack_name") or "SolveOnce"}

    # ------------------------------------------------------------- knowledge
    def upload_knowledge(self, filename: str, content: bytes, datapack_id: str) -> dict[str, Any]:
        text = content.decode("utf-8")
        content_hash = hashlib.sha256(content).hexdigest()
        chunks = chunk_markdown(text)
        with self._conn() as conn:
            existing = conn.execute(
                "SELECT id FROM kb_docs WHERE datapack_id=? AND filename=? AND content_hash=? LIMIT 1",
                (datapack_id, filename, content_hash),
            ).fetchone()
            if existing:
                return {"document_id": existing["id"], "filename": filename, "chunks": 0, "already_uploaded": True}
            conn.execute("DELETE FROM kb_docs WHERE datapack_id=? AND filename=?", (datapack_id, filename))
            first_id = _new_id()
            for idx, chunk in enumerate(chunks):
                conn.execute(
                    "INSERT INTO kb_docs(id, datapack_id, filename, chunk_index, text, content_hash, created_at) VALUES(?,?,?,?,?,?,?)",
                    (_new_id() if idx else first_id, datapack_id, filename, idx, chunk, content_hash, _now()),
                )
        return {"document_id": first_id, "filename": filename, "chunks": len(chunks), "already_uploaded": False}

    def list_documents(self, datapack_id: str) -> list[dict[str, Any]]:
        with self._conn() as conn:
            rows = conn.execute(
                "SELECT filename, MIN(id) AS id, COUNT(*) AS chunks, MAX(content_hash) AS content_hash, MAX(created_at) AS created_at "
                "FROM kb_docs WHERE datapack_id=? GROUP BY filename ORDER BY filename",
                (datapack_id,),
            ).fetchall()
        return [
            {
                "document_id": r["id"],
                "filename": r["filename"],
                "status": "COMPLETED",
                "chunks": r["chunks"],
                "content_hash": r["content_hash"],
                "created_at": r["created_at"],
            }
            for r in rows
        ]

    # --------------------------------------------------------------- memories
    def memory_add(
        self,
        text: str,
        datapack_id: str,
        agent_id: str = "solveonce",
        conversation_id: str | None = None,
        metadata: dict[str, Any] | None = None,
    ) -> str:
        memory_id = _new_id()
        with self._conn() as conn:
            conn.execute(
                "INSERT INTO memories(id, datapack_id, agent_id, conversation_id, text, metadata, created_at) VALUES(?,?,?,?,?,?,?)",
                (memory_id, datapack_id, agent_id, conversation_id, text, json.dumps(metadata or {}), _now()),
            )
        return memory_id

    def memory_list(self, datapack_id: str, limit: int = 100, promoted: bool | None = None) -> list[dict[str, Any]]:
        sql = "SELECT * FROM memories WHERE datapack_id=?"
        params: list[Any] = [datapack_id]
        if promoted is not None:
            sql += " AND promoted=?"
            params.append(1 if promoted else 0)
        sql += " ORDER BY created_at DESC LIMIT ?"
        params.append(limit)
        with self._conn() as conn:
            rows = conn.execute(sql, params).fetchall()
        return [
            {
                "id": r["id"],
                "text": r["text"],
                "agent_id": r["agent_id"],
                "conversation_id": r["conversation_id"],
                "metadata": json.loads(r["metadata"] or "{}"),
                "promoted": bool(r["promoted"]),
                "created_at": r["created_at"],
                "source": "memory",
            }
            for r in rows
        ]

    def memory_promote(self, memory_ids: list[str], datapack_id: str) -> dict[str, Any]:
        with self._conn() as conn:
            for mid in memory_ids:
                conn.execute("UPDATE memories SET promoted=1 WHERE id=? AND datapack_id=?", (mid, datapack_id))
        return {"inserted_ids": memory_ids, "updated_ids": [], "not_found_ids": []}

    def memory_delete_all(self, datapack_id: str, agent_id: str | None = None) -> int:
        with self._conn() as conn:
            if agent_id:
                cur = conn.execute("DELETE FROM memories WHERE datapack_id=? AND agent_id=?", (datapack_id, agent_id))
            else:
                cur = conn.execute("DELETE FROM memories WHERE datapack_id=?", (datapack_id,))
        return cur.rowcount

    # ----------------------------------------------------------- conversations
    def conversation_create(
        self,
        datapack_id: str,
        agent_id: str,
        session_id: str | None = None,
        title: str = "",
        metadata: dict[str, Any] | None = None,
    ) -> str:
        with self._conn() as conn:
            if session_id:
                row = conn.execute(
                    "SELECT id FROM conversations WHERE datapack_id=? AND session_id=?",
                    (datapack_id, session_id),
                ).fetchone()
                if row:
                    return row["id"]
            conv_id = _new_id()
            conn.execute(
                "INSERT INTO conversations(id, datapack_id, agent_id, session_id, title, metadata, created_at) VALUES(?,?,?,?,?,?,?)",
                (conv_id, datapack_id, agent_id, session_id, title, json.dumps(metadata or {}), _now()),
            )
            return conv_id

    def conversation_add_message(
        self,
        conversation_id: str,
        agent_id: str,
        input: str,
        output: str,
        reasoning: str = "",
        plan: list[str] | None = None,
        metadata: dict[str, Any] | None = None,
        datapack_id: str | None = None,
    ) -> str:
        msg_id = _new_id()
        with self._conn() as conn:
            conn.execute(
                "INSERT INTO messages(id, conversation_id, agent_id, input, output, reasoning, plan, metadata, created_at) VALUES(?,?,?,?,?,?,?,?,?)",
                (msg_id, conversation_id, agent_id, input, output, reasoning, json.dumps(plan or []), json.dumps(metadata or {}), _now()),
            )
        return msg_id

    def track_token_usage(
        self,
        conversation_id: str,
        name: str,
        input_tokens: int,
        output_tokens: int,
        total_tokens: int | None = None,
        model: str = "solveonce-deterministic",
        datapack_id: str | None = None,
        message_id: str | None = None,
    ) -> dict[str, Any]:
        total = total_tokens if total_tokens is not None else input_tokens + output_tokens
        with self._conn() as conn:
            conn.execute(
                "INSERT INTO token_usage(conversation_id, name, input_tokens, output_tokens, total_tokens, model, created_at) VALUES(?,?,?,?,?,?,?)",
                (conversation_id, name, input_tokens, output_tokens, total, model, _now()),
            )
        return {"recorded": True, "total_tokens": total}

    # ------------------------------------------------------------- artifacts
    def artifact_put(
        self,
        filename: str,
        content_type: str,
        content: bytes,
        datapack_id: str | None = None,
        agent_id: str | None = None,
        conversation_id: str | None = None,
    ) -> dict[str, Any]:
        content_hash = hashlib.sha256(content).hexdigest()
        with self._conn() as conn:
            conn.execute(
                "INSERT OR IGNORE INTO artifacts(content_hash, datapack_id, filename, content_type, content, size_bytes, created_at) VALUES(?,?,?,?,?,?,?)",
                (content_hash, datapack_id, filename, content_type, content, len(content), _now()),
            )
        return {
            "content_hash": content_hash,
            "filename": filename,
            "content_type": content_type,
            "size_bytes": len(content),
        }

    def artifact_get(self, content_hash: str, datapack_id: str | None = None) -> dict[str, Any]:
        with self._conn() as conn:
            row = conn.execute("SELECT * FROM artifacts WHERE content_hash=?", (content_hash,)).fetchone()
        if not row:
            raise KeyError(content_hash)
        return {
            "content_hash": row["content_hash"],
            "filename": row["filename"],
            "content_type": row["content_type"],
            "content_base64": base64.b64encode(row["content"]).decode("ascii"),
            "size_bytes": row["size_bytes"],
        }

    # ----------------------------------------------------------- context search
    def search(
        self,
        query: str,
        datapack_id: str,
        agent_id: str = "solveonce",
        conversation_id: str | None = None,
        limit: int = 8,
    ) -> list[SearchHit]:
        q_tokens = tokenize(query)
        if not q_tokens:
            return []
        candidates: list[dict[str, Any]] = []
        with self._conn() as conn:
            for r in conn.execute("SELECT id, filename, text FROM kb_docs WHERE datapack_id=?", (datapack_id,)):
                candidates.append(
                    {
                        "source": "knowledge_base",
                        "id": r["id"],
                        "text": r["text"],
                        "metadata": {"filename": r["filename"]},
                    }
                )
            for r in conn.execute("SELECT id, text, agent_id, metadata, created_at FROM memories WHERE datapack_id=?", (datapack_id,)):
                candidates.append(
                    {
                        "source": "memory",
                        "id": r["id"],
                        "text": r["text"],
                        "metadata": {**json.loads(r["metadata"] or "{}"), "agent_id": r["agent_id"], "created_at": r["created_at"]},
                    }
                )
            for r in conn.execute(
                "SELECT m.id, m.conversation_id, m.agent_id, m.input, m.output FROM messages m "
                "JOIN conversations c ON c.id=m.conversation_id WHERE c.datapack_id=? ORDER BY m.created_at DESC LIMIT 200",
                (datapack_id,),
            ):
                text = f"Customer: {r['input'] or ''}\nAgent: {r['output'] or ''}"
                candidates.append(
                    {
                        "source": "conversation",
                        "id": r["id"],
                        "text": text,
                        "metadata": {"conversation_id": r["conversation_id"], "agent_id": r["agent_id"]},
                    }
                )

        # document frequencies for a light idf weighting
        doc_tokens = [tokenize(c["text"]) for c in candidates]
        df: Counter[str] = Counter()
        for toks in doc_tokens:
            for tok in set(toks):
                df[tok] += 1
        n_docs = max(1, len(candidates))
        idf = {tok: math.log((n_docs + 1) / (df.get(tok, 0) + 1)) + 1.0 for tok in set(q_tokens)}

        hits: list[SearchHit] = []
        for cand, toks in zip(candidates, doc_tokens):
            score = overlap_score(q_tokens, toks, idf)
            if score <= 0:
                continue
            if cand["source"] == "memory":
                # learned fixes are concise and curated: small boost
                score = min(0.99, round(score * 1.06, 4))
            elif cand["source"] == "conversation":
                score = round(score * 0.92, 4)
            hits.append(SearchHit(source=cand["source"], text=cand["text"], score=score, id=cand["id"], metadata=cand["metadata"]))

        hits.sort(key=lambda h: h.score, reverse=True)
        # Keep a few results from each source so a single source cannot hide the others.
        per_source: Counter[str] = Counter()
        selected: list[SearchHit] = []
        for hit in hits:
            per_source[hit.source] += 1
            cap = max(2, limit // 2 + 1)
            if per_source[hit.source] <= cap:
                selected.append(hit)
            if len(selected) >= limit:
                break
        selected.sort(key=lambda h: h.score, reverse=True)
        return selected

    # ---------------------------------------------------------------- status
    def status(self, datapack_id: str) -> dict[str, Any]:
        with self._conn() as conn:
            memories = conn.execute("SELECT COUNT(*) AS c FROM memories WHERE datapack_id=?", (datapack_id,)).fetchone()["c"]
            chunks = conn.execute("SELECT COUNT(*) AS c FROM kb_docs WHERE datapack_id=?", (datapack_id,)).fetchone()["c"]
            docs = conn.execute("SELECT COUNT(DISTINCT filename) AS c FROM kb_docs WHERE datapack_id=?", (datapack_id,)).fetchone()["c"]
            convs = conn.execute("SELECT COUNT(*) AS c FROM conversations WHERE datapack_id=?", (datapack_id,)).fetchone()["c"]
        return {
            "mode": self.mode,
            "label": self.label,
            "datapack_id": datapack_id,
            "memories": memories,
            "knowledge_chunks": chunks,
            "knowledge_documents": docs,
            "conversations": convs,
        }

    def reset(self) -> None:
        with self._conn() as conn:
            for table in ("kb_docs", "memories", "conversations", "messages", "token_usage", "artifacts"):
                conn.execute(f"DELETE FROM {table}")
            conn.execute("DELETE FROM kv")

    def get_kv(self, key: str) -> str | None:
        return self._kv_get(key)

    def set_kv(self, key: str, value: str) -> None:
        self._kv_set(key, value)
