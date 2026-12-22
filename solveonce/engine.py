"""SolveOnce orchestration engine.

Two execution modes share the same triage / resolver / curator agents:

* ``meko``     — search before solving through Meko, reuse verified memories,
                 save new learnings and conversations, record token usage.
* ``baseline`` — naive agent with the whole knowledge base stuffed into every
                 prompt and no shared memory (used only for comparison).

The three agents:
  triage-agent    classifies the ticket, searches shared context first
  resolver-agent  reuses a verified memory or runs diagnostics + composes reply
  curator-agent   (after human approval) writes the verified fix to memory
"""

from __future__ import annotations

import json
import time
import uuid
from datetime import datetime, timezone
from typing import Any, Callable

from .agents import (
    check_resolution,
    classify_ticket,
    compose_reply,
    memory_family_tag,
    symptom_query,
    warm_fix_from_memory,
)
from .config import Settings, estimate_tokens
from .data import full_kb_packet, load_kb_docs, load_playbook, playbook_by_family
from .llm import LLMClient, LLMResult
from .local_mirror import LocalMirrorBackend
from .meko_client import MekoCloudBackend, MekoError
from .models import SearchHit
from .store import AppStore

TRIAGE_SYSTEM = (
    "You are the SolveOnce triage agent. Classify the support ticket into one issue family, "
    "category and priority. Be concise and return compact JSON."
)
RESOLVER_SYSTEM = (
    "You are the SolveOnce resolver agent for NimbusDesk. Use only the retrieved knowledge, "
    "verified memories and diagnostic findings provided. Preserve every concrete step, URL, "
    "number and product path from the verified resolution."
)


def _now() -> str:
    return datetime.now(timezone.utc).isoformat()


def _append_step(
    steps: list[dict[str, Any]],
    agent: str,
    title: str,
    tool: str = "",
    detail: str = "",
    prompt: str = "",
    output: str = "",
    meta: dict[str, Any] | None = None,
    duration_ms: int = 0,
    tokens_in: int | None = None,
    tokens_out: int | None = None,
) -> dict[str, Any]:
    tin = estimate_tokens(prompt) if tokens_in is None else int(tokens_in)
    tout = estimate_tokens(output) if tokens_out is None else int(tokens_out)
    step = {
        "n": len(steps) + 1,
        "agent": agent,
        "title": title,
        "tool": tool,
        "detail": detail,
        "prompt": prompt,
        "output": output,
        "tokens_in": tin,
        "tokens_out": tout,
        "tokens": tin + tout,
        "duration_ms": int(duration_ms),
        "meta": meta or {},
    }
    steps.append(step)
    return step


def _totals(steps: list[dict[str, Any]]) -> dict[str, int]:
    return {
        "steps": len(steps),
        "tokens_in": sum(int(s.get("tokens_in", 0)) for s in steps),
        "tokens_out": sum(int(s.get("tokens_out", 0)) for s in steps),
        "tokens_total": sum(int(s.get("tokens", 0)) for s in steps),
    }


def _source_counts(hits: list[SearchHit]) -> dict[str, int]:
    counts: dict[str, int] = {"memory": 0, "knowledge_base": 0, "conversation": 0}
    for h in hits:
        counts[h.source] = counts.get(h.source, 0) + 1
    return counts


def _hit_cards(hits: list[SearchHit], limit: int = 6) -> list[dict[str, Any]]:
    cards = []
    for h in hits[:limit]:
        cards.append(
            {
                "source": h.source,
                "score": round(float(h.score), 3),
                "text": h.text[:420],
                "id": h.id,
                "family": memory_family_tag(h.text) or h.metadata.get("family", ""),
                "filename": h.metadata.get("filename", ""),
            }
        )
    return cards


class SupportEngine:
    def __init__(
        self,
        settings: Settings | None = None,
        backend: Any = None,
        store: AppStore | None = None,
        llm: LLMClient | None = None,
        db_path: Any = None,
    ):
        self.settings = settings or Settings.from_env()
        self.store = store or AppStore(db_path)
        if backend is not None:
            self.backend = backend
        elif self.settings.use_meko:
            self.backend = MekoCloudBackend(self.settings)
        else:
            self.backend = LocalMirrorBackend(db_path)
        self.llm = llm or LLMClient(self.settings)
        self.playbook = playbook_by_family()
        self.kb_docs = load_kb_docs()
        self._datapack_id: str | None = None

    # ------------------------------------------------------------- lifecycle
    @property
    def datapack_id(self) -> str:
        if self._datapack_id:
            return self._datapack_id
        if self.backend.mode == "meko":
            did = self.settings.meko_datapack_id or self.store.get_kv("meko_datapack_id")
            if not did:
                did = self.backend.ensure_datapack(self.settings.meko_datapack_name)
                self.store.set_kv("meko_datapack_id", did)
        else:
            did = self.backend.ensure_datapack(self.settings.meko_datapack_name)
        self._datapack_id = str(did)
        return self._datapack_id

    def status(self) -> dict[str, Any]:
        info: dict[str, Any] = {
            "backend_mode": self.backend.mode,
            "backend_label": self.settings.backend_label if self.backend.mode == "meko" else self.backend.label,
            "llm_available": self.llm.available,
            "llm_model": self.llm.model if self.llm.available else "deterministic policy engine",
            "datapack_name": self.settings.meko_datapack_name,
        }
        try:
            info["datapack_id"] = self.datapack_id
            info.update(self.backend.status(self.datapack_id))
        except Exception as exc:  # surfaced in UI
            info["error"] = str(exc)
        return info

    def seed_knowledge(self, force: bool = False) -> dict[str, Any]:
        did = self.datapack_id
        existing: set[str] = set()
        if not force:
            try:
                existing = {d["filename"] for d in self.backend.list_documents(did)}
            except Exception:
                existing = set()
        uploaded: list[str] = []
        skipped: list[str] = []
        for filename, text in self.kb_docs.items():
            if filename in existing and not force:
                skipped.append(filename)
                continue
            self.backend.upload_knowledge(filename, text.encode("utf-8"), did)
            uploaded.append(filename)
        return {"uploaded": uploaded, "skipped": skipped, "total": len(self.kb_docs), "mode": self.backend.mode}

    def reset_demo(self, clear_backend: bool = True) -> str:
        if self.backend.mode == "local":
            if clear_backend:
                self.backend.reset()
            self._datapack_id = None
            self.store.reset_runs()
            if clear_backend:
                # A clean demo should still have the NimbusDesk knowledge base available.
                seeded = self.seed_knowledge(force=True)
                return f"Local mirror and demo state cleared; knowledge base re-seeded ({seeded['total']} docs)."
            return "Local demo runs cleared."
        self.store.reset_runs()
        self._datapack_id = None
        return "Local app state cleared. Meko Cloud memories and knowledge were kept (delete them in the Meko portal if needed)."

    # ------------------------------------------------------------- LLM helper
    def _maybe_polish(
        self,
        ticket: dict[str, Any],
        fix_text: str,
        markers: list[str],
        memory_reused: bool,
        system_context: str = "",
    ) -> tuple[str, LLMResult | None]:
        base = compose_reply(ticket, fix_text, markers, memory_reused=memory_reused)
        if not self.llm.available:
            return base, None
        system = (
            RESOLVER_SYSTEM + " Rewrite the draft reply so it is warm, concise and easy to follow. "
            "Do not add, remove or change any step, URL, number, deadline or product navigation path. "
            "Return only the reply text."
        )
        user = (
            f"Ticket subject: {ticket.get('subject','')}\n"
            f"Ticket body: {ticket.get('body','')}\n\n"
            f"Retrieved context:\n{system_context[:4000]}\n\n"
            f"Verified resolution (keep every concrete step verbatim):\n{fix_text}\n\n"
            f"Draft reply:\n{base}\n"
        )
        res = self.llm.complete(system, user)
        if res.ok and len(res.text) > 60 and check_resolution(res.text, markers):
            return res.text, res
        return base, None

    # ---------------------------------------------------------------- triage
    def _triage_step(self, ticket: dict[str, Any], steps: list[dict[str, Any]]) -> dict[str, Any]:
        started = time.perf_counter()
        classification = classify_ticket(ticket)
        prompt = f"{TRIAGE_SYSTEM}\n\nTicket {ticket['ticket_id']}:\n{ticket.get('subject','')}\n{ticket.get('body','')}"
        output = json.dumps(
            {
                "family": classification["family"],
                "category": classification["category"],
                "priority": classification["priority"],
                "confidence": classification["confidence"],
            }
        )
        _append_step(
            steps,
            agent="triage-agent",
            title="Triage ticket",
            tool="triage.classify",
            detail=f"{classification['title']} · {classification['category']} · {classification['priority']} priority (confidence {classification['confidence']:.2f})",
            prompt=prompt,
            output=output,
            meta={"family": classification["family"], "matched_terms": classification["matched_terms"]},
            duration_ms=int((time.perf_counter() - started) * 1000),
        )
        return classification

    # --------------------------------------------------------------- baseline
    def solve_baseline(self, ticket: dict[str, Any]) -> dict[str, Any]:
        """Full-KB stuffing + no memory: what most support agents do today."""
        started_all = time.perf_counter()
        ticket_text = f"{ticket.get('subject','')}\n\n{ticket.get('body','')}"
        steps: list[dict[str, Any]] = []
        classification = self._triage_step(ticket, steps)
        pb = self.playbook[classification["family"]]
        kb_packet = full_kb_packet()

        # load whole KB into the working context
        t = time.perf_counter()
        load_prompt = f"{RESOLVER_SYSTEM}\n\nYou have no shared memory. Below is the entire NimbusDesk knowledge base:\n\n{kb_packet}"
        load_output = f"Loaded {len(self.kb_docs)} knowledge documents ({estimate_tokens(kb_packet)} tokens) into the working context."
        _append_step(
            steps,
            agent="resolver-agent",
            title="Load full knowledge base into prompt",
            tool="context.stuff_full_kb",
            detail=f"{len(self.kb_docs)} documents · {estimate_tokens(kb_packet)} tokens stuffed into every ticket",
            prompt=load_prompt,
            output=load_output,
            duration_ms=int((time.perf_counter() - t) * 1000),
        )

        findings: list[str] = []
        for diag in pb["diagnostics"]:
            t = time.perf_counter()
            prompt = (
                f"{RESOLVER_SYSTEM}\n\nTicket {ticket['ticket_id']}: {ticket_text[:350]}\n"
                f"Knowledge packet included ({len(kb_packet)} chars).\n"
                f"Run diagnostic tool {diag['tool']} and report what you find."
            )
            _append_step(
                steps,
                agent="resolver-agent",
                title=f"Run diagnostic: {diag['tool']}",
                tool=diag["tool"],
                detail=diag["finding"],
                prompt=prompt,
                output=diag["finding"],
                duration_ms=int((time.perf_counter() - t) * 1000),
            )
            findings.append(f"{diag['tool']}: {diag['finding']}")

        t = time.perf_counter()
        reply, llm_res = self._maybe_polish(
            ticket,
            pb["fix"],
            pb["markers"],
            memory_reused=False,
            system_context=kb_packet,
        )
        compose_prompt = (
            f"{RESOLVER_SYSTEM}\n\nFull knowledge base:\n{kb_packet}\n\nDiagnostics:\n"
            + "\n".join(findings)
            + f"\n\nTicket:\n{ticket_text}\n\nWrite the customer reply."
        )
        if llm_res:
            tin, tout = (llm_res.input_tokens or estimate_tokens(compose_prompt)), (llm_res.output_tokens or estimate_tokens(reply))
        else:
            tin, tout = None, None
        _append_step(
            steps,
            agent="resolver-agent",
            title="Compose resolution from scratch",
            tool="llm" if llm_res else "template.compose",
            detail="Resolved from diagnostics + full KB on every ticket (no memory reuse)",
            prompt=compose_prompt,
            output=reply,
            tokens_in=tin,
            tokens_out=tout,
            duration_ms=int((time.perf_counter() - t) * 1000),
            meta={"llm_used": bool(llm_res), "model": llm_res.model if llm_res else "deterministic-policy"},
        )

        t = time.perf_counter()
        _append_step(
            steps,
            agent="resolver-agent",
            title="Close ticket",
            tool="ticketing.close",
            detail="Reply sent to customer; no learning stored for next time",
            prompt="Close ticket after sending reply.",
            output="ticket closed",
            duration_ms=int((time.perf_counter() - t) * 1000),
        )

        totals = _totals(steps)
        run = {
            "ticket_id": ticket["ticket_id"],
            "status": "solved",
            "mode": "baseline",
            "family": classification["family"],
            "family_title": classification["title"],
            "category": classification["category"],
            "priority": classification["priority"],
            "subject": ticket.get("subject", ""),
            "customer": ticket.get("customer", ""),
            "ticket_input": ticket_text,
            "memory_reused": False,
            "memory_saved": False,
            "memory_id": "",
            "memory_text": "",
            "conversation_id": "",
            "approved_by": "",
            "backend": "baseline",
            "reply": reply,
            "resolved": check_resolution(reply, pb["markers"]),
            "sources": [],
            "search_meta": {},
            "trace": steps,
            **totals,
            "duration_ms": int((time.perf_counter() - started_all) * 1000),
            "llm_used": bool(llm_res),
            "created_at": _now(),
        }
        return run

    # ------------------------------------------------------------------- Meko
    def solve_ticket(
        self,
        ticket: dict[str, Any] | str,
        mode: str = "meko",
        auto_approve: bool = True,
        approver: str = "support-lead",
        persist: bool = True,
    ) -> dict[str, Any]:
        if isinstance(ticket, str):
            from .data import load_tickets

            match = next((t for t in load_tickets() if t["ticket_id"] == ticket), None)
            if not match:
                raise ValueError(f"Unknown ticket: {ticket}")
            ticket = match
        if mode == "baseline":
            return self.solve_baseline(ticket)
        return self._solve_meko(ticket, auto_approve=auto_approve, approver=approver, persist=persist)

    def _solve_meko(
        self,
        ticket: dict[str, Any],
        auto_approve: bool = True,
        approver: str = "support-lead",
        persist: bool = True,
    ) -> dict[str, Any]:
        started_all = time.perf_counter()
        did = self.datapack_id
        ticket_id = ticket["ticket_id"]
        ticket_text = f"{ticket.get('subject','')}\n\n{ticket.get('body','')}"
        steps: list[dict[str, Any]] = []

        # Create the Meko conversation that will hold this ticket turn.
        t = time.perf_counter()
        conv_id = self.backend.conversation_create(
            did,
            agent_id="solver-agent",
            session_id=f"{ticket_id}-{uuid.uuid4().hex[:8]}",
            title=f"{ticket_id}: {ticket.get('subject','')[:80]}",
            metadata={"ticket_id": ticket_id, "channel": ticket.get("channel", ""), "customer": ticket.get("customer", "")},
        )
        _append_step(
            steps,
            agent="solver-agent",
            title="Open Meko conversation",
            tool="meko.conversation_create",
            detail=f"Conversation {conv_id[:8]}… opened for ticket {ticket_id}",
            prompt="conversation_create session for ticket",
            output=conv_id,
            tokens_in=0,
            tokens_out=0,
            duration_ms=int((time.perf_counter() - t) * 1000),
            meta={"conversation_id": conv_id},
        )

        classification = self._triage_step(ticket, steps)
        family = classification["family"]
        pb = self.playbook[family]

        # 1) Search shared context before solving.
        t = time.perf_counter()
        query = symptom_query(ticket)
        search_prompt = (
            "context_search(query=..., force_source=auto). Search shared memory, the knowledge base "
            "and past conversations before doing any work.\nQuery: " + query
        )
        try:
            hits = self.backend.search(query, did, agent_id="triage-agent", conversation_id=conv_id, limit=6)
        except MekoError:
            raise
        search_duration = int((time.perf_counter() - t) * 1000)
        hits_text = "\n".join(
            f"[{h.source} score={h.score:.2f}] {h.id[:8]} {h.text[:600]}" for h in hits
        ) or "[no results]"
        source_status = getattr(self.backend, "last_search_meta", {}) if self.backend.mode == "meko" else {}
        _append_step(
            steps,
            agent="triage-agent",
            title="Search shared context (Meko)",
            tool="meko.context_search",
            detail=(
                f"Retrieved {len(hits)} items — "
                + ", ".join(f"{k}: {v}" for k, v in _source_counts(hits).items())
            ),
            prompt=search_prompt,
            output=hits_text,
            duration_ms=search_duration,
            meta={"hits": len(hits), "sources": _source_counts(hits), "search_meta": source_status},
        )

        source_cards = _hit_cards(hits)
        min_memory_score = 0.05 if self.backend.mode == "meko" else 0.08
        memory_hits = [
            h
            for h in hits
            if h.source == "memory" and memory_family_tag(h.text) == family and h.score >= min_memory_score
        ]
        memory_hit = max(memory_hits, key=lambda h: h.score) if memory_hits else None

        totals_plan: list[str] = [
            "triage.classify",
            "meko.context_search",
            "meko.memory_reuse" if memory_hit else "diagnostics",
            "compose_reply",
            "meko.conversation_add_message",
            "meko.track_token_usage",
        ]

        # --------------------------------------------------------- warm path
        if memory_hit is not None:
            t = time.perf_counter()
            memory_text = memory_hit.text
            fix_text = warm_fix_from_memory(memory_text)
            reply, llm_res = self._maybe_polish(
                ticket,
                fix_text,
                pb["markers"],
                memory_reused=True,
                system_context=memory_text,
            )
            apply_prompt = (
                f"{RESOLVER_SYSTEM}\n\nVerified shared memory hit (score {memory_hit.score:.2f}):\n"
                f"{memory_text}\n\nTicket:\n{ticket_text}\n\nApply the verified fix and reply."
            )
            tin = (llm_res.input_tokens or estimate_tokens(apply_prompt)) if llm_res else None
            tout = (llm_res.output_tokens or estimate_tokens(reply)) if llm_res else None
            _append_step(
                steps,
                agent="resolver-agent",
                title="Reuse verified fix from shared memory",
                tool="meko.memory_reuse",
                detail=(
                    f"Matched learning from {memory_hit.metadata.get('agent_id', 'curator-agent')} "
                    f"[family:{family}] with relevance {memory_hit.score:.2f} — skipped diagnostics"
                ),
                prompt=apply_prompt,
                output=reply,
                tokens_in=tin,
                tokens_out=tout,
                duration_ms=int((time.perf_counter() - t) * 1000),
                meta={
                    "memory_id": memory_hit.id,
                    "score": memory_hit.score,
                    "llm_used": bool(llm_res),
                    "model": llm_res.model if llm_res else "deterministic-policy",
                },
            )

            totals = _totals(steps)
            t = time.perf_counter()
            msg_id = self.backend.conversation_add_message(
                conversation_id=conv_id,
                agent_id="solver-agent",
                input=f"{ticket.get('subject','')}\n\n{ticket.get('body','')}",
                output=reply,
                reasoning=(
                    f"Triage classified ticket as {family}. Meko context_search returned a verified "
                    f"memory hit (score {memory_hit.score:.2f}); applied the learned fix directly and "
                    f"skipped {len(pb['diagnostics'])} diagnostic calls. Prior fix was verified on an earlier ticket."
                ),
                plan=totals_plan,
                metadata={"ticket_id": ticket_id, "family": family, "memory_reused": True, "memory_id": memory_hit.id},
                datapack_id=did,
            )
            _append_step(
                steps,
                agent="solver-agent",
                title="Save turn to Meko conversation",
                tool="meko.conversation_add_message",
                detail=f"Stored turn {str(msg_id)[:12]}… with reasoning and plan",
                prompt="",
                output="",
                tokens_in=0,
                tokens_out=0,
                duration_ms=int((time.perf_counter() - t) * 1000),
            )
            t = time.perf_counter()
            try:
                self.backend.track_token_usage(
                    conversation_id=conv_id,
                    name="solveonce-resolver",
                    input_tokens=totals["tokens_in"],
                    output_tokens=totals["tokens_out"],
                    total_tokens=totals["tokens_total"],
                    model=llm_res.model if llm_res else "solveonce-deterministic-estimator",
                    datapack_id=did,
                )
            except Exception as exc:
                _append_step(steps, agent="solver-agent", title="Record token usage", tool="meko.track_token_usage", detail=f"Warning: {exc}", tokens_in=0, tokens_out=0)
            else:
                _append_step(
                    steps,
                    agent="solver-agent",
                    title="Record token usage in Meko trace",
                    tool="meko.track_token_usage",
                    detail=f"Recorded {totals['tokens_total']} tokens against the conversation trace",
                    tokens_in=0,
                    tokens_out=0,
                    duration_ms=int((time.perf_counter() - t) * 1000),
                )

            totals = _totals(steps)
            run = {
                "ticket_id": ticket_id,
                "status": "solved",
                "mode": "meko",
                "family": family,
                "family_title": classification["title"],
                "category": classification["category"],
                "priority": classification["priority"],
                "subject": ticket.get("subject", ""),
                "customer": ticket.get("customer", ""),
                "ticket_input": ticket_text,
                "memory_reused": True,
                "memory_saved": False,
                "memory_id": memory_hit.id,
                "memory_text": memory_text,
                "conversation_id": conv_id,
                "approved_by": "reused verified learning",
                "backend": self.backend.mode,
                "reply": reply,
                "resolved": check_resolution(reply, pb["markers"]),
                "sources": source_cards,
                "search_meta": source_status if isinstance(source_status, dict) else {},
                "trace": steps,
                **totals,
                "duration_ms": int((time.perf_counter() - started_all) * 1000),
                "llm_used": bool(llm_res),
                "created_at": _now(),
            }
            if persist:
                self.store.save_run(run)
            return run

        # --------------------------------------------------------- cold path
        kb_hits = [h for h in hits if h.source == "knowledge_base"]
        if kb_hits:
            kb_context = "\n\n".join(h.text[:1100] for h in kb_hits[:2])
            kb_detail = f"Used {min(2, len(kb_hits))} knowledge chunks returned by Meko context_search"
        else:
            kb_context = self.kb_docs.get(pb["kb_doc"], "")[:1200]
            kb_detail = f"Fallback to local copy of {pb['kb_doc']} (knowledge base had no matching chunk)"

        findings: list[str] = []
        for diag in pb["diagnostics"]:
            t = time.perf_counter()
            prompt = (
                f"{RESOLVER_SYSTEM}\n\nTicket {ticket_id}: {ticket_text[:280]}\n"
                f"Retrieved knowledge:\n{kb_context[:600]}\n\n"
                f"Run diagnostic tool {diag['tool']} to verify the root cause."
            )
            _append_step(
                steps,
                agent="resolver-agent",
                title=f"Run diagnostic: {diag['tool']}",
                tool=diag["tool"],
                detail=diag["finding"],
                prompt=prompt,
                output=diag["finding"],
                duration_ms=int((time.perf_counter() - t) * 1000),
                meta={"knowledge_source": kb_detail},
            )
            findings.append(f"{diag['tool']}: {diag['finding']}")

        t = time.perf_counter()
        reply, llm_res = self._maybe_polish(
            ticket,
            pb["fix"],
            pb["markers"],
            memory_reused=False,
            system_context=kb_context,
        )
        compose_prompt = (
            f"{RESOLVER_SYSTEM}\n\nRetrieved knowledge:\n{kb_context}\n\nDiagnostic findings:\n"
            + "\n".join(findings)
            + f"\n\nTicket:\n{ticket_text}\n\nWrite the customer reply with the fix."
        )
        tin = (llm_res.input_tokens or estimate_tokens(compose_prompt)) if llm_res else None
        tout = (llm_res.output_tokens or estimate_tokens(reply)) if llm_res else None
        _append_step(
            steps,
            agent="resolver-agent",
            title="Compose grounded resolution",
            tool="llm" if llm_res else "template.compose",
            detail=f"{kb_detail}; {len(findings)} diagnostics turned into a verified fix",
            prompt=compose_prompt,
            output=reply,
            tokens_in=tin,
            tokens_out=tout,
            duration_ms=int((time.perf_counter() - t) * 1000),
            meta={"llm_used": bool(llm_res), "model": llm_res.model if llm_res else "deterministic-policy"},
        )

        memory_text = (
            pb["memory_text"]
            + f" (Verified on ticket {ticket_id}; approved by {approver}; human-in-the-loop.)"
        )
        memory_metadata = {
            "family": family,
            "ticket_id": ticket_id,
            "verified": True,
            "markers": pb["markers"],
            "approved_by": approver,
        }
        reasoning = (
            f"Triage classified ticket as {family}. Meko context_search found {len(kb_hits)} relevant "
            f"knowledge chunks and no verified memory for this family. Ran {len(pb['diagnostics'])} "
            f"diagnostic checks, composed a fix, and promoted it to shared memory after approval."
        )
        run: dict[str, Any] = {
            "ticket_id": ticket_id,
            "status": "solved",
            "mode": "meko",
            "family": family,
            "family_title": classification["title"],
            "category": classification["category"],
            "priority": classification["priority"],
            "subject": ticket.get("subject", ""),
            "customer": ticket.get("customer", ""),
            "ticket_input": ticket_text,
            "memory_reused": False,
            "memory_saved": False,
            "memory_id": "",
            "memory_text": memory_text,
            "pending_memory_metadata": memory_metadata,
            "conversation_id": conv_id,
            "approved_by": "",
            "backend": self.backend.mode,
            "reply": reply,
            "resolved": check_resolution(reply, pb["markers"]),
            "sources": source_cards,
            "search_meta": source_status if isinstance(source_status, dict) else {},
            "reasoning": reasoning,
            "plan": totals_plan,
            "trace": steps,
            "llm_used": bool(llm_res),
            "created_at": _now(),
        }

        if not auto_approve:
            _append_step(
                steps,
                agent="human-approver",
                title="Awaiting human approval",
                tool="human.approve",
                detail=f"New learning needs review by {approver} before it is written to shared memory",
                tokens_in=0,
                tokens_out=0,
            )
            run["status"] = "awaiting_approval"
            run["trace"] = steps
            run.update(_totals(steps))
            run["duration_ms"] = int((time.perf_counter() - started_all) * 1000)
            if persist:
                self.store.save_run(run)
            return run

        self._finish_cold_run(run, approver=approver, started_all=started_all)
        if persist:
            self.store.save_run(run)
        return run

    def _finish_cold_run(self, run: dict[str, Any], approver: str, started_all: float | None = None) -> dict[str, Any]:
        """Append approval + memory_add + conversation + usage steps to a cold run."""
        steps = run["trace"]
        did = self.datapack_id
        ticket_id = run["ticket_id"]
        conv_id = run["conversation_id"]
        family = run["family"]
        pb = self.playbook[family]
        memory_text = run["memory_text"]
        metadata = run.get("pending_memory_metadata") or {"family": family, "ticket_id": ticket_id, "verified": True}

        t = time.perf_counter()
        _append_step(
            steps,
            agent="human-approver",
            title=f"Human approval by {approver}",
            tool="human.approve",
            detail="Reviewer verified the diagnostics and approved saving this fix as a shared learning",
            prompt="Approve saving this verified fix to shared memory?",
            output="approved",
            tokens_in=0,
            tokens_out=0,
            duration_ms=int((time.perf_counter() - t) * 1000),
            meta={"approver": approver},
        )

        t = time.perf_counter()
        memory_id = self.backend.memory_add(
            memory_text,
            did,
            agent_id="curator-agent",
            conversation_id=conv_id,
            metadata=metadata,
        )
        _append_step(
            steps,
            agent="curator-agent",
            title="Save verified fix to shared memory",
            tool="meko.memory_add",
            detail=f"[family:{family}] learning stored via curator-agent (id {str(memory_id)[:8]}…)",
            prompt="Save learning for future tickets.",
            output=str(memory_id),
            tokens_in=0,
            tokens_out=0,
            duration_ms=int((time.perf_counter() - t) * 1000),
            meta={"memory_id": str(memory_id), "family": family},
        )
        run["memory_id"] = str(memory_id)

        t = time.perf_counter()
        totals_before = _totals(steps)
        msg_id = self.backend.conversation_add_message(
            conversation_id=conv_id,
            agent_id="solver-agent",
            input=run.get("ticket_input") or f"{run.get('subject','')}\n\n",
            output=run["reply"],
            reasoning=run.get("reasoning", ""),
            plan=run.get("plan", []),
            metadata={"ticket_id": ticket_id, "family": family, "memory_saved": True, "approved_by": approver},
            datapack_id=did,
        )
        _append_step(
            steps,
            agent="curator-agent",
            title="Save turn to Meko conversation",
            tool="meko.conversation_add_message",
            detail=f"Stored turn {str(msg_id)[:12]}… with reasoning, plan and approval metadata",
            prompt="",
            output="",
            tokens_in=0,
            tokens_out=0,
            duration_ms=int((time.perf_counter() - t) * 1000),
        )

        t = time.perf_counter()
        try:
            self.backend.track_token_usage(
                conversation_id=conv_id,
                name="solveonce-resolver",
                input_tokens=totals_before["tokens_in"],
                output_tokens=totals_before["tokens_out"],
                total_tokens=totals_before["tokens_total"],
                model="solveonce-deterministic-estimator",
                datapack_id=did,
            )
        except Exception as exc:
            _append_step(steps, agent="curator-agent", title="Record token usage", tool="meko.track_token_usage", detail=f"Warning: {exc}", tokens_in=0, tokens_out=0)
        else:
            _append_step(
                steps,
                agent="curator-agent",
                title="Record token usage in Meko trace",
                tool="meko.track_token_usage",
                detail=f"Recorded {totals_before['tokens_total']} tokens against the conversation trace",
                tokens_in=0,
                tokens_out=0,
                duration_ms=int((time.perf_counter() - t) * 1000),
            )

        run["status"] = "solved"
        run["memory_saved"] = True
        run["approved_by"] = approver
        run["trace"] = steps
        run.update(_totals(steps))
        if started_all is not None:
            run["duration_ms"] = int((time.perf_counter() - started_all) * 1000)
        return run

    def approve_run(self, ticket_id: str, approver: str = "support-lead") -> dict[str, Any]:
        run = self.store.get_run(ticket_id)
        if not run:
            raise ValueError(f"No run found for {ticket_id}")
        if run.get("status") != "awaiting_approval":
            return run
        # remove the placeholder awaiting step before appending the final steps
        if run["trace"] and run["trace"][-1].get("tool") == "human.approve":
            run["trace"].pop()
        started = time.perf_counter()
        self._finish_cold_run(run, approver=approver, started_all=started)
        self.store.save_run(run)
        return run

    def reject_run(self, ticket_id: str, approver: str = "support-lead") -> dict[str, Any]:
        run = self.store.get_run(ticket_id)
        if not run:
            raise ValueError(f"No run found for {ticket_id}")
        if run.get("status") != "awaiting_approval":
            return run
        if run["trace"] and run["trace"][-1].get("tool") == "human.approve":
            run["trace"].pop()
        _append_step(
            run["trace"],
            agent="human-approver",
            title="Learning rejected by reviewer",
            tool="human.reject",
            detail=f"{approver} asked for a specialist review; fix was not written to shared memory",
            tokens_in=0,
            tokens_out=0,
            meta={"approver": approver},
        )
        run["status"] = "escalated"
        run["approved_by"] = approver
        run["trace"] = run["trace"]
        run.update(_totals(run["trace"]))
        self.store.save_run(run)
        return run

    # ------------------------------------------------------------- convenience
    def run_benchmark(self, progress: Callable[[str, float], None] | None = None) -> dict[str, Any]:
        from .evaluation import run_benchmark

        return run_benchmark(progress=progress)

    def latest_runs(self) -> list[dict[str, Any]]:
        return self.store.list_runs()

    def get_run(self, ticket_id: str) -> dict[str, Any] | None:
        return self.store.get_run(ticket_id)
