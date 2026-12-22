"""Unit/integration tests for SolveOnce (run with: python -m unittest discover -s tests -v)."""

from __future__ import annotations

import json
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from solveonce.agents import classify_ticket, memory_family_tag
from solveonce.config import Settings
from solveonce.data import load_ground_truth, load_tickets
from solveonce.engine import SupportEngine
from solveonce.evaluation import run_benchmark
from solveonce.llm import LLMClient
from solveonce.local_mirror import LocalMirrorBackend
from solveonce.meko_client import McpHttpClient, MekoCloudBackend, MekoError, _normalize_hits
from solveonce.store import AppStore


class SolveOnceTests(unittest.TestCase):
    def setUp(self) -> None:
        self.tmp = tempfile.TemporaryDirectory()
        self.db = Path(self.tmp.name) / "test.sqlite3"
        settings = Settings(force_local=True)
        self.engine = SupportEngine(
            settings=settings,
            backend=LocalMirrorBackend(self.db),
            store=AppStore(self.db),
            llm=LLMClient(settings),
        )
        self.engine.seed_knowledge()
        self.tickets = load_tickets()
        self.gt = load_ground_truth()

    def tearDown(self) -> None:
        self.tmp.cleanup()

    def test_dataset_has_enough_tickets_and_repeats(self) -> None:
        self.assertGreaterEqual(len(self.tickets), 30)
        first = [t for t in self.tickets if t["first_occurrence"]]
        repeats = [t for t in self.tickets if not t["first_occurrence"]]
        self.assertEqual(len(first), 12)
        self.assertEqual(len(repeats), 20)

    def test_classifier_accuracy_on_synthetic_tickets(self) -> None:
        correct = 0
        for ticket in self.tickets:
            result = classify_ticket(ticket)
            if result["family"] == self.gt[ticket["ticket_id"]]["family"]:
                correct += 1
        self.assertEqual(correct, len(self.tickets))

    def test_environment_mirror_works_without_meko_key(self) -> None:
        status = self.engine.status()
        self.assertEqual(status["backend_mode"], "local")
        self.assertEqual(status["knowledge_documents"], 7)
        self.assertFalse(status["llm_available"])

    def test_human_in_the_loop_then_memory_reuse(self) -> None:
        cold_ticket = self.tickets[0]  # SSO login loop, first occurrence
        warm_ticket = next(
            t for t in self.tickets if t["family"] == cold_ticket["family"] and not t["first_occurrence"]
        )

        # 1. Cold ticket with human approval required: nothing saved yet.
        pending = self.engine.solve_ticket(cold_ticket, mode="meko", auto_approve=False)
        self.assertEqual(pending["status"], "awaiting_approval")
        self.assertTrue(pending["resolved"])
        self.assertFalse(pending["memory_saved"])
        self.assertEqual(self.engine.backend.memory_list(self.engine.datapack_id), [])
        self.assertEqual(pending["trace"][-1]["tool"], "human.approve")

        # 2. Human approves: memory is written and turn is saved to Meko conversation.
        approved = self.engine.approve_run(cold_ticket["ticket_id"], approver="priya-lead")
        self.assertEqual(approved["status"], "solved")
        self.assertTrue(approved["memory_saved"])
        self.assertTrue(approved["memory_id"])
        self.assertEqual(approved["approved_by"], "priya-lead")
        tools = [s["tool"] for s in approved["trace"]]
        self.assertIn("meko.context_search", tools)
        self.assertIn("meko.memory_add", tools)
        self.assertIn("meko.conversation_add_message", tools)
        self.assertIn("meko.track_token_usage", tools)
        memories = self.engine.backend.memory_list(self.engine.datapack_id)
        self.assertEqual(len(memories), 1)
        self.assertEqual(memory_family_tag(memories[0]["text"]), cold_ticket["family"])

        # 3. A repeat ticket from a different customer auto-reuses the learning.
        reused = self.engine.solve_ticket(warm_ticket, mode="meko", auto_approve=False)
        self.assertEqual(reused["status"], "solved")
        self.assertTrue(reused["memory_reused"])
        self.assertFalse(reused["memory_saved"])
        self.assertTrue(reused["resolved"])
        self.assertNotEqual(reused["ticket_id"], cold_ticket["ticket_id"])
        self.assertLess(reused["tokens_total"], approved["tokens_total"])
        self.assertLess(reused["steps"], approved["steps"])
        tools = [s["tool"] for s in reused["trace"]]
        self.assertIn("meko.memory_reuse", tools)
        self.assertNotIn("meko.memory_add", tools)

    def test_rejected_learning_is_not_saved(self) -> None:
        ticket = self.tickets[1]
        pending = self.engine.solve_ticket(ticket, mode="meko", auto_approve=False)
        rejected = self.engine.reject_run(ticket["ticket_id"], approver="lead")
        self.assertEqual(rejected["status"], "escalated")
        self.assertEqual(self.engine.backend.memory_list(self.engine.datapack_id), [])

    def test_baseline_does_not_touch_shared_memory(self) -> None:
        ticket = self.tickets[0]
        run = self.engine.solve_ticket(ticket, mode="baseline")
        self.assertTrue(run["resolved"])
        self.assertFalse(run["memory_reused"])
        self.assertFalse(run["memory_saved"])
        self.assertGreater(run["tokens_total"], 5000)
        self.assertEqual(self.engine.backend.memory_list(self.engine.datapack_id), [])
        self.assertIn("context.stuff_full_kb", [s["tool"] for s in run["trace"]])

    def test_artifact_put_get_roundtrip(self) -> None:
        did = self.engine.datapack_id
        stored = self.engine.backend.artifact_put("digest.md", "text/markdown", b"# hello", did)
        fetched = self.engine.backend.artifact_get(stored["content_hash"], did)
        import base64

        self.assertEqual(base64.b64decode(fetched["content_base64"]), b"# hello")

    def test_benchmark_reuses_memory_and_saves_tokens(self) -> None:
        out = Path(self.tmp.name) / "bench_out"
        result = run_benchmark(out_dir=out)
        s = result["summary"]
        self.assertEqual(s["tickets_total"], 32)
        self.assertEqual(s["baseline_resolved"], 32)
        self.assertEqual(s["meko_resolved"], 32)
        self.assertEqual(s["meko_memory_reused"], 20)
        self.assertEqual(s["meko_learnings_saved"], 12)
        self.assertGreater(s["savings"]["repeat_tokens_pct"], 70)
        self.assertGreater(s["savings"]["repeat_steps_pct"], 10)
        self.assertGreater(s["savings"]["repeat_vs_first_tokens_pct"], 30)
        self.assertTrue((out / "eval_results.json").exists())
        self.assertTrue((out / "eval_report.md").exists())
        self.assertTrue((out / "eval_tickets.csv").exists())
        reused = [t for t in result["tickets"] if not t["first_occurrence"]]
        self.assertTrue(all(t["meko"]["memory_reused"] for t in reused))
        firsts = [t for t in result["tickets"] if t["first_occurrence"]]
        self.assertTrue(all(t["meko"]["memory_saved"] for t in firsts))

    def test_normalises_multiple_meko_search_shapes(self) -> None:
        raw = {
            "match_quality": "high",
            "memory": {"results": [{"text": "[SOLUTION][family:sso_login_loop] fix...", "score": 0.91}]},
            "knowledge_base": [{"chunk_text": "SPF records ...", "relevance": 0.77, "filename": "05.md"}],
            "conversations": [{"message": "customer said hi", "score": 0.2}],
        }
        hits = _normalize_hits(raw)
        self.assertEqual(len(hits), 3)
        sources = {h.source for h in hits}
        self.assertEqual(sources, {"memory", "knowledge_base", "conversation"})
        self.assertEqual(hits[0].source, "memory")
        self.assertAlmostEqual(hits[0].score, 0.91)

        flat = {"results": [{"source": "memory", "content": "abc", "score": 0.4}]}
        flat_hits = _normalize_hits(flat)
        self.assertEqual(len(flat_hits), 1)
        self.assertEqual(flat_hits[0].source, "memory")

    def test_normalises_live_meko_cloud_buckets(self) -> None:
        raw = {
            "match_quality": "mid",
            "results": {
                "knowledge_base": [
                    {
                        "id": "k1",
                        "chunk_text": "Admin \u00e2\u2020\u2019 Security",
                        "rank": 0.015,
                        "rerank_score": 0.98,
                    }
                ],
                "memory": [
                    {
                        "id": "m1",
                        "memory": "[SOLUTION][family:sso_login_loop] fix",
                        "score": 0.69,
                        "metadata": {"family": "sso_login_loop"},
                    }
                ],
                "conversation": {"hits": [], "thread": []},
            },
        }
        hits = _normalize_hits(raw)
        self.assertEqual(len(hits), 2)
        self.assertEqual([h.source for h in hits], ["knowledge_base", "memory"])
        self.assertIn("Admin \u2192 Security", hits[0].text)
        self.assertAlmostEqual(hits[0].score, 0.98)
        self.assertEqual(hits[1].metadata.get("family"), "sso_login_loop")

        # The memory bucket can arrive double-encoded as Latin-1 control bytes.
        uniform = _normalize_hits(
            {"results": {"memory": [{"id": "m3", "memory": "Admin \u00e2\u0086\u0092 Security \u00e2\u0086\u0092 SSO", "score": 0.7}]}}
        )
        self.assertEqual(uniform[0].text, "Admin \u2192 Security \u2192 SSO")

    def test_mcp_error_payload_is_raised_and_memory_id_parsed(self) -> None:
        client = McpHttpClient("https://example.invalid/mcp", "mko_tkn_test")
        client._initialized = True

        def fake_post(payload: dict, expect_response: bool = True) -> dict:
            name = payload["params"]["name"]
            if name == "memory_add":
                body = {"results": [{"id": "mem-123", "event": "ADD"}]}
            else:
                body = {"error": "agent_id_mismatch", "detail": "conversation belongs to another agent"}
            return {
                "jsonrpc": "2.0",
                "id": payload["id"],
                "result": {"content": [{"type": "text", "text": json.dumps(body)}]},
            }

        client._post = fake_post  # type: ignore[method-assign]
        with self.assertRaises(MekoError) as ctx:
            client.call_tool("conversation_add_message", {})
        self.assertIn("agent_id_mismatch", str(ctx.exception))
        backend = MekoCloudBackend(Settings(force_local=False, meko_api_key="mko_tkn_test", meko_datapack_name="SolveOnce"))
        backend.mcp._initialized = True
        backend.mcp._post = fake_post  # type: ignore[method-assign]
        saved_id = backend.memory_add("text", "datapack", conversation_id="conv-1")
        self.assertEqual(saved_id, "mem-123")


if __name__ == "__main__":
    unittest.main()
