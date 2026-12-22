"""Meko Cloud backend: remote MCP server (tools) + Datapack REST API.

* MCP endpoint: https://mcp.mekodata.ai/mcp (Streamable HTTP, JSON-RPC 2.0)
* REST base:    https://api.mekodata.ai/api/v1

The client uses only Python's standard library + requests.
"""

from __future__ import annotations

import hashlib
import json
import time
import uuid
from typing import Any

import requests

from .config import Settings
from .models import SearchHit

USER_AGENT = "solveonce/1.0 (ContextCon hackathon)"


class MekoError(RuntimeError):
    """Raised when a Meko Cloud call fails."""


def _dig(data: Any, *keys: str, default: Any = None) -> Any:
    """Return the first present key from a dict (or nested dicts one level down)."""
    if not isinstance(data, dict):
        return default
    for key in keys:
        if key in data and data[key] not in (None, ""):
            return data[key]
    for wrapper in ("data", "result", "response"):
        inner = data.get(wrapper)
        if isinstance(inner, dict):
            found = _dig(inner, *keys, default=None)
            if found is not None:
                return found
    return default


def _as_list(value: Any) -> list[Any]:
    if value is None:
        return []
    if isinstance(value, list):
        return value
    if isinstance(value, dict):
        for key in ("results", "items", "hits", "memories", "documents", "messages"):
            if isinstance(value.get(key), list):
                return value[key]
        return []
    return []


def _json_opt(value: Any) -> str | None:
    """Meko MCP expects metadata as a JSON string (not a dict)."""
    if value is None:
        return None
    if isinstance(value, str):
        return value
    return json.dumps(value, ensure_ascii=False)


def _fix_mojibake(text: str) -> str:
    """Repair UTF-8 text that a remote pipeline decoded as Latin-1 or cp1252.

    Meko's context_search returns some fields (KB chunks, memories) with the
    UTF-8 bytes re-decoded as cp1252 or Latin-1, e.g. "\\u2192" becomes
    "\\u00e2\\u2020\\u2019" or "\\u00e2\\u0086\\u0092". Only accept a round-trip
    that decodes cleanly as UTF-8, so genuine non-ASCII text is left untouched.
    """
    if not any(ord(ch) > 127 for ch in text):
        return text
    for encoding in ("cp1252", "latin-1"):
        try:
            fixed = text.encode(encoding).decode("utf-8")
        except (UnicodeEncodeError, UnicodeDecodeError):
            continue
        if fixed != text and fixed.strip():
            return fixed
    return text


def _hit_text(item: Any) -> str:
    if isinstance(item, str):
        return _fix_mojibake(item.strip())
    if not isinstance(item, dict):
        return ""
    for key in ("text", "content", "chunk", "chunk_text", "snippet", "memory_text", "memo", "memory", "message", "summary", "output", "input", "data"):
        val = item.get(key)
        if isinstance(val, str) and val.strip():
            return _fix_mojibake(val.strip())
        if isinstance(val, dict):
            nested = _hit_text(val)
            if nested:
                return nested
    return ""


def _hit_score(item: Any) -> float:
    if not isinstance(item, dict):
        return 0.0
    for key in ("score", "relevance", "relevance_score", "similarity", "raw_similarity_score", "rank_score", "combined_score", "rerank_score", "hybrid_score", "rank"):
        val = item.get(key)
        if isinstance(val, (int, float)):
            return float(val)
        if isinstance(val, str):
            try:
                return float(val)
            except ValueError:
                pass
    return 0.0


def _normalize_hits(raw: Any) -> list[SearchHit]:
    """Meko responses can vary; normalise buckets into SearchHit objects."""
    hits: list[SearchHit] = []
    seen: set[tuple[str, str]] = set()

    def add(items: Any, source: str) -> None:
        for item in _as_list(items):
            text = _hit_text(item)
            if not text:
                continue
            meta: dict[str, Any] = {}
            if isinstance(item, dict):
                if isinstance(item.get("metadata"), dict):
                    meta.update(item["metadata"])
                for key in ("id", "memory_id", "document_id", "filename", "conversation_id", "agent_id", "created_at"):
                    if key in item and item[key] is not None and key not in meta:
                        meta[key] = item[key]
                item_source = item.get("source") or item.get("type")
                if isinstance(item_source, str) and any(s in item_source.lower() for s in ("knowledge", "doc", "memory", "conversation")):
                    if not source:
                        if "knowledge" in item_source.lower() or "doc" in item_source.lower():
                            source = "knowledge_base"
                        elif "conversation" in item_source.lower():
                            source = "conversation"
                        else:
                            source = "memory"
            hit_source = source or "knowledge_base"
            key = (hit_source, text[:160])
            if key in seen:
                continue
            seen.add(key)
            hits.append(
                SearchHit(
                    source=hit_source,
                    text=text,
                    score=_hit_score(item),
                    id=str(meta.get("id") or (item.get("id") if isinstance(item, dict) else "") or ""),
                    metadata=meta,
                )
            )

    def walk(obj: Any, depth: int = 0) -> None:
        if depth > 3 or obj is None:
            return
        if isinstance(obj, list):
            add(obj, "memory")
            return
        if isinstance(obj, str):
            text = obj.strip()
            if text.startswith("{") or text.startswith("["):
                try:
                    walk(json.loads(text), depth + 1)
                except Exception:
                    pass
            return
        if not isinstance(obj, dict):
            return

        memory_keys = ("memory", "memories", "memory_results", "memory_hits")
        kb_keys = ("knowledge_base", "knowledgebase", "knowledge", "knowledge_base_results", "knowledgebase_results", "documents", "kb")
        conv_keys = ("conversation", "conversations", "conversation_results", "conversation_search", "past_conversations")

        found_bucket = False
        for key in memory_keys:
            if key in obj and obj[key] is not None:
                add(obj[key], "memory")
                found_bucket = True
        for key in kb_keys:
            if key in obj and obj[key] is not None:
                add(obj[key], "knowledge_base")
                found_bucket = True
        for key in conv_keys:
            if key in obj and obj[key] is not None:
                add(obj[key], "conversation")
                found_bucket = True
        if found_bucket:
            return

        for wrapper in ("data", "result", "response", "results"):
            val = obj.get(wrapper)
            if isinstance(val, (dict, list)):
                walk(val, depth + 1)
                return
        # last resort: a flat list of hits
        for key in ("hits", "items", "matches", "rows"):
            if isinstance(obj.get(key), list):
                add(obj[key], "")
                return

    walk(raw)
    hits.sort(key=lambda h: h.score, reverse=True)
    return hits


class McpHttpClient:
    """Minimal MCP Streamable HTTP client (JSON-RPC 2.0)."""

    def __init__(self, url: str, api_key: str, timeout: int = 90):
        self.url = url
        self.api_key = api_key
        self.timeout = timeout
        self.session_id: str | None = None
        self.protocol_version = "2025-03-26"
        self._initialized = False
        self._next_id = 1

    def _headers(self) -> dict[str, str]:
        headers = {
            "Authorization": f"Bearer {self.api_key}",
            "User-Agent": USER_AGENT,
            "Content-Type": "application/json",
            "Accept": "application/json, text/event-stream",
        }
        if self.session_id:
            headers["Mcp-Session-Id"] = self.session_id
        if self._initialized:
            headers["MCP-Protocol-Version"] = self.protocol_version
        return headers

    def _parse_messages(self, resp: requests.Response) -> list[dict[str, Any]]:
        text = resp.text or ""
        ctype = (resp.headers.get("content-type") or "").lower()
        messages: list[dict[str, Any]] = []
        if "text/event-stream" in ctype or text.lstrip().startswith("event:") or text.lstrip().startswith("data:"):
            for line in text.splitlines():
                line = line.strip()
                if not line.startswith("data:"):
                    continue
                payload = line[5:].strip()
                if not payload or payload == "[DONE]":
                    continue
                try:
                    parsed = json.loads(payload)
                except json.JSONDecodeError:
                    continue
                if isinstance(parsed, list):
                    messages.extend(m for m in parsed if isinstance(m, dict))
                elif isinstance(parsed, dict):
                    messages.append(parsed)
        else:
            try:
                parsed = json.loads(text) if text.strip() else {}
                if isinstance(parsed, list):
                    messages.extend(m for m in parsed if isinstance(m, dict))
                elif isinstance(parsed, dict):
                    messages.append(parsed)
            except json.JSONDecodeError:
                raise MekoError(f"Meko MCP returned a non-JSON response: {text[:300]}")
        return messages

    def _post(self, payload: dict[str, Any], expect_response: bool = True) -> dict[str, Any] | None:
        try:
            resp = requests.post(self.url, json=payload, headers=self._headers(), timeout=self.timeout)
        except requests.RequestException as exc:
            raise MekoError(f"Could not reach Meko MCP endpoint: {exc}") from exc
        sid = resp.headers.get("mcp-session-id") or resp.headers.get("Mcp-Session-Id")
        if sid:
            self.session_id = sid
        if resp.status_code in (401, 403):
            raise MekoError(f"Meko MCP authentication failed ({resp.status_code}). Check MEKO_API_KEY.")
        if resp.status_code == 429:
            raise MekoError("Meko MCP rate limit hit (429). Wait a moment and retry.")
        if not resp.ok:
            raise MekoError(f"Meko MCP error {resp.status_code}: {(resp.text or '')[:400]}")
        if not expect_response or resp.status_code == 202 or not (resp.text or "").strip():
            return None
        messages = self._parse_messages(resp)
        if not messages:
            return None
        req_id = payload.get("id")
        for msg in messages:
            if req_id is not None and msg.get("id") == req_id:
                return msg
        return messages[-1]

    def initialize(self) -> None:
        if self._initialized:
            return
        payload = {
            "jsonrpc": "2.0",
            "id": self._next_id,
            "method": "initialize",
            "params": {
                "protocolVersion": self.protocol_version,
                "capabilities": {},
                "clientInfo": {"name": "solveonce", "version": "1.0.0"},
            },
        }
        self._next_id += 1
        msg = self._post(payload)
        if not msg:
            raise MekoError("Meko MCP initialize returned no response")
        if "error" in msg:
            err = msg["error"]
            raise MekoError(f"Meko MCP initialize failed: {err.get('message') if isinstance(err, dict) else err}")
        result = msg.get("result") or {}
        negotiated = result.get("protocolVersion")
        if isinstance(negotiated, str) and negotiated:
            self.protocol_version = negotiated
        # notification: initialized (no id, no response expected)
        try:
            self._post({"jsonrpc": "2.0", "method": "notifications/initialized", "params": {}}, expect_response=False)
        except MekoError:
            pass
        self._initialized = True

    def call_tool(self, name: str, arguments: dict[str, Any]) -> Any:
        for attempt in range(2):
            try:
                return self._call_tool_once(name, arguments)
            except MekoError as exc:
                message = str(exc).lower()
                if attempt == 0 and ("session" in message or "initialized" in message or "400" in message or "404" in message):
                    self._initialized = False
                    self.session_id = None
                    continue
                raise
        raise MekoError("Meko MCP call failed")

    def _call_tool_once(self, name: str, arguments: dict[str, Any]) -> Any:
        self.initialize()
        payload = {
            "jsonrpc": "2.0",
            "id": self._next_id,
            "method": "tools/call",
            "params": {"name": name, "arguments": arguments},
        }
        self._next_id += 1
        msg = self._post(payload)
        if msg is None:
            return {}
        if "error" in msg:
            err = msg["error"]
            if isinstance(err, dict):
                raise MekoError(f"Meko MCP tool {name} failed: {err.get('message') or err}")
            raise MekoError(f"Meko MCP tool {name} failed: {err}")
        result = msg.get("result")
        if not isinstance(result, dict):
            return result
        if result.get("isError"):
            raise MekoError(f"Meko MCP tool {name} returned an error: {self._content_text(result)[:500]}")
        structured = result.get("structuredContent")
        if isinstance(structured, dict) and structured:
            parsed: Any = structured
        else:
            text = self._content_text(result)
            if not text:
                return {}
            try:
                parsed = json.loads(text)
            except json.JSONDecodeError:
                return {"text": text}
        # Some Meko tools report validation/permission failures as a normal JSON
        # payload like {"error": "agent_id_mismatch", "detail": "..."} instead of
        # setting isError. Surface those as exceptions so callers never mistake
        # them for success.
        if isinstance(parsed, dict) and parsed.get("error"):
            detail = parsed.get("detail") or parsed.get("message") or parsed
            raise MekoError(f"Meko MCP tool {name} returned an error: {str(parsed.get('error'))}: {detail}")
        return parsed

    @staticmethod
    def _content_text(result: dict[str, Any]) -> str:
        content = result.get("content")
        if not isinstance(content, list):
            return ""
        parts = []
        for block in content:
            if isinstance(block, dict) and isinstance(block.get("text"), str):
                parts.append(block["text"])
        return "\n".join(parts)


class MekoRestClient:
    def __init__(self, base_url: str, api_key: str, timeout: int = 60):
        self.base_url = base_url.rstrip("/")
        self.api_key = api_key
        self.timeout = timeout
        self._session = requests.Session()

    def _headers(self, json_body: bool = True) -> dict[str, str]:
        headers = {
            "Authorization": f"Bearer {self.api_key}",
            "User-Agent": USER_AGENT,
            "Accept": "application/json",
        }
        if json_body:
            headers["Content-Type"] = "application/json"
        return headers

    def request(self, method: str, path: str, json_body: dict[str, Any] | None = None, params: dict[str, Any] | None = None) -> dict[str, Any]:
        url = path if path.startswith("http") else f"{self.base_url}{path}"
        for attempt in range(3):
            try:
                resp = self._session.request(
                    method,
                    url,
                    headers=self._headers(json_body is not None),
                    json=json_body,
                    params=params,
                    timeout=self.timeout,
                )
            except requests.RequestException as exc:
                raise MekoError(f"Could not reach Meko REST API: {exc}") from exc
            if resp.status_code == 429:
                retry_after = resp.headers.get("Retry-After")
                try:
                    wait = float(retry_after) if retry_after else 5.0
                except ValueError:
                    wait = 5.0
                if attempt < 2:
                    time.sleep(min(wait, 15))
                    continue
                raise MekoError("Meko REST API rate limit hit (429).")
            try:
                body = resp.json() if (resp.text or "").strip() else {}
            except ValueError:
                body = {"raw": resp.text[:500]}
            if not resp.ok:
                error = body.get("error") if isinstance(body, dict) else None
                if isinstance(error, dict):
                    code = error.get("code", resp.status_code)
                    message = error.get("message", "")
                else:
                    code = body.get("code", resp.status_code) if isinstance(body, dict) else resp.status_code
                    message = (body.get("error") if isinstance(body, dict) else None) or (resp.text or "")[:300]
                raise MekoError(f"Meko REST {method} {path} failed ({resp.status_code} / {code}): {message}")
            return body if isinstance(body, dict) else {"data": body}
        raise MekoError("Meko REST request failed after retries")

    def data(self, method: str, path: str, json_body: dict[str, Any] | None = None, params: dict[str, Any] | None = None) -> Any:
        body = self.request(method, path, json_body=json_body, params=params)
        return body.get("data", body)


class MekoCloudBackend:
    """Real Meko Cloud backend (MCP tools + REST Datapack API)."""

    mode = "meko"
    label = "Meko Cloud"

    def __init__(self, settings: Settings):
        if not settings.meko_api_key:
            raise MekoError("MEKO_API_KEY is not configured")
        self.settings = settings
        self.rest = MekoRestClient(settings.meko_rest_url, settings.meko_api_key)
        self.mcp = McpHttpClient(settings.meko_mcp_url, settings.meko_api_key)
        self.last_search_meta: dict[str, Any] = {}

    # ------------------------------------------------------------- datapack
    def ensure_datapack(self, name: str = "SolveOnce") -> str:
        listing = self.rest.data("GET", "/datapacks", params={"limit": 100})
        if isinstance(listing, dict):
            items = listing.get("items") or []
        elif isinstance(listing, list):
            items = listing
        else:
            items = []
        for item in items:
            if isinstance(item, dict) and item.get("datapack_name") == name:
                return item["datapack_id"]
        created = self.rest.data(
            "POST",
            "/datapacks",
            json_body={
                "name": name,
                "description": "SolveOnce support memory: shared ticket resolutions, product knowledge and decision traces.",
            },
        )
        datapack_id = _dig(created, "datapack_id")
        if not datapack_id:
            raise MekoError(f"Unexpected create-datapack response: {created}")
        return str(datapack_id)

    def describe_datapack(self, datapack_id: str) -> dict[str, Any]:
        data = self.rest.data("GET", f"/datapacks/{datapack_id}")
        return data if isinstance(data, dict) else {"datapack_id": datapack_id}

    # ------------------------------------------------------------- knowledge
    def list_documents(self, datapack_id: str) -> list[dict[str, Any]]:
        docs: list[dict[str, Any]] = []
        page = 1
        while page <= 10:
            data = self.rest.data(
                "GET",
                f"/datapacks/{datapack_id}/knowledge-bases/documents",
                params={"page": page, "page_size": 200},
            )
            items = _as_list(data.get("items") if isinstance(data, dict) else data)
            for item in items:
                if not isinstance(item, dict):
                    continue
                docs.append(
                    {
                        "document_id": item.get("id") or item.get("document_id") or "",
                        "filename": item.get("document_name") or item.get("filename") or "",
                        "status": item.get("status") or "UNKNOWN",
                        "chunks": item.get("chunks_processed") or 0,
                        "size_bytes": item.get("size_bytes") or 0,
                        "created_at": item.get("uploaded_at") or "",
                    }
                )
            has_more = bool(data.get("has_more")) if isinstance(data, dict) else False
            if not has_more:
                break
            page += 1
        return docs

    def upload_knowledge(self, filename: str, content: bytes, datapack_id: str) -> dict[str, Any]:
        size = len(content)
        content_hash = hashlib.sha256(content).hexdigest()
        data = self.rest.data(
            "POST",
            f"/datapacks/{datapack_id}/knowledge-bases/upload-url",
            json_body={"filename": filename, "size": size, "content_hash": content_hash, "client": "solveonce"},
        )
        if not isinstance(data, dict):
            raise MekoError(f"Unexpected upload-url response: {data}")
        if not data.get("already_uploaded"):
            url = data.get("url")
            fields = data.get("fields") or {}
            if not url:
                raise MekoError("Meko did not return an upload URL")
            form = {str(k): str(v) for k, v in fields.items()}
            try:
                put = requests.post(url, data=form, files={"file": (filename, content)}, timeout=90, allow_redirects=False)
            except requests.RequestException as exc:
                raise MekoError(f"Upload to Meko storage failed: {exc}") from exc
            if put.status_code >= 400:
                raise MekoError(f"Meko storage rejected the upload ({put.status_code}): {put.text[:300]}")
        status_url = data.get("status_url") or (
            f"{self.settings.meko_rest_url}/datapacks/{datapack_id}/knowledge-bases/document-status"
            f"?document_key={requests.utils.quote(str(data.get('key', '')), safe='')}"
        )
        deadline = time.time() + 90
        state = "indexing"
        message = ""
        while time.time() < deadline:
            try:
                status_body = self.rest.data("GET", status_url)
            except MekoError as exc:
                if "404" in str(exc):
                    time.sleep(2)
                    continue
                raise
            if isinstance(status_body, dict):
                state = str(status_body.get("state") or state)
                message = str(status_body.get("message") or "")
                if state in {"completed", "failed", "abandoned", "oversized"}:
                    break
            time.sleep(2)
        if state != "completed":
            raise MekoError(f"Knowledge upload for {filename} did not complete (state={state}): {message}")
        return {"document_id": str(data.get("key") or ""), "filename": filename, "chunks": 0, "already_uploaded": bool(data.get("already_uploaded"))}

    # ---------------------------------------------------------------- search
    def search(
        self,
        query: str,
        datapack_id: str,
        agent_id: str = "solveonce",
        conversation_id: str | None = None,
        limit: int = 8,
    ) -> list[SearchHit]:
        args: dict[str, Any] = {
            "query": query,
            "datapack_id": datapack_id,
            "agent_id": agent_id,
            "limit": limit,
        }
        if conversation_id:
            args["conversation_id"] = conversation_id
        raw = self.mcp.call_tool("context_search", args)
        if isinstance(raw, dict):
            self.last_search_meta = {
                k: raw.get(k)
                for k in ("match_quality", "agent_hint", "query", "sources", "source_status", "token_savings")
                if k in raw
            }
        return _normalize_hits(raw)

    # --------------------------------------------------------------- memories
    def memory_add(
        self,
        text: str,
        datapack_id: str,
        agent_id: str = "solveonce",
        conversation_id: str | None = None,
        metadata: dict[str, Any] | None = None,
    ) -> str:
        args: dict[str, Any] = {
            "text": text,
            "datapack_id": datapack_id,
            "agent_id": agent_id,
        }
        if conversation_id:
            args["conversation_id"] = conversation_id
        meta = _json_opt(metadata)
        if meta:
            args["metadata"] = meta
        result = self.mcp.call_tool("memory_add", args)
        memory_id = None
        if isinstance(result, dict):
            memory_id = _dig(result, "memory_id", "id")
            if not memory_id:
                for row in result.get("results") or []:
                    if isinstance(row, dict) and row.get("id"):
                        memory_id = row["id"]
                        break
        return str(memory_id or (result.get("text", "") if isinstance(result, dict) else result) or "saved")

    def memory_list(
        self,
        datapack_id: str,
        limit: int = 100,
        promoted: bool | None = None,
        conversation_id: str | None = None,
    ) -> list[dict[str, Any]]:
        results: list[dict[str, Any]] = []
        page_size = min(max(limit, 1), 100)
        targets = [promoted] if promoted is not None else [False, True]
        for target in targets:
            raw: Any
            if conversation_id:
                args: dict[str, Any] = {"datapack_id": datapack_id, "conversation_id": conversation_id, "page": 1, "page_size": page_size}
                if target:
                    args["promoted"] = True
                try:
                    raw = self.mcp.call_tool("memory_get_all", args)
                except MekoError:
                    raw = self._memory_list_rest(datapack_id, page_size, bool(target))
            else:
                raw = self._memory_list_rest(datapack_id, page_size, bool(target))
            for item in _as_list(_dig(raw, "memories", "promoted_memories", "items", "results") if isinstance(raw, dict) else raw):
                if not isinstance(item, dict):
                    continue
                text = _hit_text(item)
                if not text:
                    continue
                meta = item.get("metadata")
                if isinstance(meta, str):
                    try:
                        meta = json.loads(meta)
                    except json.JSONDecodeError:
                        meta = {}
                mid = str(item.get("id") or item.get("memory_id") or "")
                existing = next((r for r in results if mid and r["id"] == mid), None)
                if existing is not None:
                    # A memory reachable from both endpoints is a promoted one.
                    if target or item.get("promoted"):
                        existing["promoted"] = True
                    continue
                results.append(
                    {
                        "id": mid,
                        "text": text,
                        "agent_id": item.get("agent_id") or "",
                        "conversation_id": item.get("conversation_id") or "",
                        "metadata": meta if isinstance(meta, dict) else {},
                        "promoted": bool(target or item.get("promoted")),
                        "created_at": item.get("created_at") or "",
                        "source": "memory",
                    }
                )
        return results[:limit]

    def _memory_list_rest(self, datapack_id: str, page_size: int, promoted: bool) -> dict[str, Any]:
        params: dict[str, Any] = {"datapack_id": datapack_id, "page": 1, "page_size": min(page_size, 100)}
        path = "/promoted-memories" if promoted else "/memories"
        data = self.rest.data("GET", path, params=params)
        if not isinstance(data, dict):
            return {"memories": data}
        rows = data.get("memories") if not promoted else data.get("promoted_memories")
        if rows is None:
            rows = data.get("memories") or data.get("items") or []
        return {"memories": rows}

    def memory_promote(self, memory_ids: list[str], datapack_id: str) -> dict[str, Any]:
        data = self.rest.data(
            "POST",
            "/promote-memories",
            json_body={"datapack_id": datapack_id, "memory_ids": memory_ids},
        )
        return data if isinstance(data, dict) else {"inserted_ids": memory_ids}

    def memory_delete_all(self, datapack_id: str, agent_id: str = "meko_agent", conversation_id: str | None = None) -> dict[str, Any]:
        args: dict[str, Any] = {"datapack_id": datapack_id, "agent_id": agent_id}
        if conversation_id:
            args["conversation_id"] = conversation_id
        try:
            raw = self.mcp.call_tool("memory_delete_all", args)
            return raw if isinstance(raw, dict) else {"result": raw}
        except MekoError as exc:
            raise MekoError(f"memory_delete_all failed: {exc}") from exc

    # ----------------------------------------------------------- conversations
    def conversation_create(
        self,
        datapack_id: str,
        agent_id: str,
        session_id: str | None = None,
        title: str = "",
        metadata: dict[str, Any] | None = None,
    ) -> str:
        args: dict[str, Any] = {"datapack_id": datapack_id, "agent_id": agent_id, "title": title}
        if session_id:
            args["session_id"] = session_id
        meta = _json_opt(metadata)
        if meta:
            args["metadata"] = meta
        raw = self.mcp.call_tool("conversation_create", args)
        conv_id = _dig(raw, "conversation_id", "id") if isinstance(raw, dict) else None
        if not conv_id:
            raise MekoError(f"conversation_create returned no id: {raw}")
        return str(conv_id)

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
        args: dict[str, Any] = {
            "conversation_id": conversation_id,
            "agent_id": agent_id,
            "input": input,
            "output": output,
        }
        if datapack_id:
            args["datapack_id"] = datapack_id
        if reasoning:
            args["reasoning"] = reasoning
        if plan:
            args["plan"] = plan
        meta = _json_opt(metadata)
        if meta:
            args["metadata"] = meta
        raw = self.mcp.call_tool("conversation_add_message", args)
        msg_id = _dig(raw, "message_id", "id") if isinstance(raw, dict) else None
        return str(msg_id or "saved")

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
        args: dict[str, Any] = {
            "conversation_id": conversation_id,
            "name": name,
            "input_tokens": input_tokens,
            "output_tokens": output_tokens,
            "total_tokens": total,
            "model": model,
        }
        if datapack_id:
            args["datapack_id"] = datapack_id
        if message_id:
            args["message_id"] = message_id
        raw = self.mcp.call_tool("track_token_usage", args)
        return raw if isinstance(raw, dict) else {"recorded": True, "total_tokens": total}

    # -------------------------------------------------------------- artifacts
    def artifact_put(
        self,
        filename: str,
        content_type: str,
        content: bytes,
        datapack_id: str | None = None,
        agent_id: str | None = None,
        conversation_id: str | None = None,
    ) -> dict[str, Any]:
        import base64

        data = self.rest.data(
            "POST",
            f"/datapacks/{datapack_id}/artifacts",
            json_body={
                "filename": filename,
                "content_type": content_type,
                "content_base64": base64.b64encode(content).decode("ascii"),
            },
        )
        return data if isinstance(data, dict) else {}

    def artifact_get(self, content_hash: str, datapack_id: str | None = None) -> dict[str, Any]:
        data = self.rest.data("GET", f"/datapacks/{datapack_id}/artifacts/{content_hash}")
        return data if isinstance(data, dict) else {}

    # ---------------------------------------------------------------- status
    def status(self, datapack_id: str) -> dict[str, Any]:
        try:
            data = self.rest.data("GET", f"/datapacks/{datapack_id}")
        except MekoError:
            data = {}
        doc_count: int | None = None
        try:
            doc_count = len(self.list_documents(datapack_id))
        except MekoError:
            doc_count = None
        return {
            "mode": self.mode,
            "label": self.label,
            "datapack_id": datapack_id,
            "datapack_name": data.get("datapack_name") or self.settings.meko_datapack_name,
            "memories": data.get("memory_count", 0),
            "learnings": data.get("learnings_count", 0),
            "knowledge_chunks": data.get("knowledge_count", 0),
            "knowledge_documents": doc_count,
            "collective_memory_count": data.get("collective_memory_count", 0),
            "grant": data.get("grant", ""),
        }

    def reset(self) -> None:
        raise MekoError("Refusing to delete Meko Cloud datapack data from the demo UI. Use the Meko portal or MCP tools explicitly.")


def make_idempotency_key(prefix: str = "solveonce") -> str:
    return f"{prefix}-{uuid.uuid4().hex[:12]}"
