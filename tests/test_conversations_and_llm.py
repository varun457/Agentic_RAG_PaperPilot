"""Tests for LLM provider switching, persistent conversations, follow-up context, and streaming."""
import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import MagicMock, patch

from fastapi.testclient import TestClient


class TestConversationsAndLLM(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory(ignore_cleanup_errors=True)
        db_path = Path(self.tmp.name) / "test.db"

        from researchpilot import storage
        self._orig_init_db = storage.init_db
        self._orig_get_conn = storage.get_connection
        storage.init_db = lambda p=db_path: self._orig_init_db(db_path)
        storage.get_connection = lambda p=db_path: self._orig_get_conn(db_path)
        storage.init_db(db_path)

        from researchpilot.api import app
        self.client = TestClient(app)

    def tearDown(self):
        from researchpilot import storage
        storage.init_db = self._orig_init_db
        storage.get_connection = self._orig_get_conn
        self.tmp.cleanup()

    def test_models_endpoint_never_exposes_keys(self):
        resp = self.client.get("/models")
        self.assertEqual(resp.status_code, 200)
        data = resp.json()
        self.assertEqual(data["default"], "groq")
        ids = [p["id"] for p in data["providers"]]
        self.assertEqual(ids, ["groq", "google_genai", "openai"])
        serialized = json.dumps(data)
        self.assertNotIn("api_key", serialized.lower())

    def test_conversation_persistence_and_isolation(self):
        c1 = self.client.post("/conversations", json={"title": "Chat One"}).json()
        c2 = self.client.post("/conversations", json={"title": "Chat Two"}).json()

        from researchpilot import storage
        storage.add_message(
            c1["conversation_id"],
            "user",
            "Explain Paper A",
            llm_provider="groq",
        )
        storage.add_message(
            c1["conversation_id"],
            "assistant",
            "Paper A uses method X.",
            sources=[{"source": "a.pdf", "page": 1, "text": "method X"}],
            web_sources=[{"title": "Web", "url": "https://example.com"}],
            citation_audit={"status": "passed", "verified_citations": 1, "total_citations": 1},
            route="simple_qa",
            llm_provider="groq",
        )
        storage.add_message(c2["conversation_id"], "user", "Explain Paper B")

        convs = self.client.get("/conversations").json()["conversations"]
        self.assertEqual(len(convs), 2)

        detail1 = self.client.get(f"/conversations/{c1['conversation_id']}").json()
        detail2 = self.client.get(f"/conversations/{c2['conversation_id']}").json()
        self.assertEqual(len(detail1["messages"]), 2)
        self.assertEqual(detail1["messages"][1]["sources"][0]["source"], "a.pdf")
        self.assertEqual(detail1["messages"][1]["route"], "simple_qa")
        self.assertEqual(len(detail2["messages"]), 1)
        self.assertEqual(detail2["messages"][0]["content"], "Explain Paper B")

        del_resp = self.client.delete(f"/conversations/{c1['conversation_id']}")
        self.assertEqual(del_resp.status_code, 200)
        self.assertEqual(self.client.get(f"/conversations/{c1['conversation_id']}").status_code, 404)
        self.assertEqual(len(self.client.get("/conversations").json()["conversations"]), 1)

    def test_llm_provider_switching_context_and_streaming(self):
        c1 = self.client.post("/conversations").json()
        cid = c1["conversation_id"]

        seen_providers = []
        seen_prompts = []

        def fake_get_llm(provider=None):
            seen_providers.append(provider)
            mock_llm = MagicMock()

            def fake_invoke(prompt):
                seen_prompts.append(prompt)
                msg = MagicMock()
                if "Classify this question" in prompt:
                    msg.content = "general_qa"
                else:
                    msg.content = "Mocked answer for testing."
                return msg

            mock_llm.invoke.side_effect = fake_invoke
            return mock_llm

        with patch("researchpilot.nodes.get_llm", side_effect=fake_get_llm):
            # Turn 1 with Google Gemini
            r1 = self.client.post(
                "/ask-stream",
                json={
                    "question": "What is quantum annealing?",
                    "mode": "Standard Q&A",
                    "llm_provider": "google_genai",
                    "conversation_id": cid,
                },
            )
            self.assertEqual(r1.status_code, 200)
            events1 = [json.loads(line) for line in r1.text.splitlines() if line.strip()]
            self.assertEqual(events1[-1]["type"], "complete")
            self.assertEqual(events1[-1]["llm_provider"], "google_genai")
            self.assertTrue(all(p == "google_genai" for p in seen_providers))

            # Turn 2 with OpenAI: verify conversation history is included in prompt
            seen_providers.clear()
            seen_prompts.clear()
            r2 = self.client.post(
                "/ask-stream",
                json={
                    "question": "What are its limitations?",
                    "mode": "Standard Q&A",
                    "llm_provider": "openai",
                    "conversation_id": cid,
                },
            )
            self.assertEqual(r2.status_code, 200)
            events2 = [json.loads(line) for line in r2.text.splitlines() if line.strip()]
            self.assertEqual(events2[-1]["type"], "complete")
            self.assertTrue(all(p == "openai" for p in seen_providers))
            self.assertTrue(any("What is quantum annealing?" in p for p in seen_prompts))

        # Verify persisted in SQLite
        saved = self.client.get(f"/conversations/{cid}").json()
        self.assertEqual(len(saved["messages"]), 4)
        self.assertEqual(saved["messages"][1]["llm_provider"], "google_genai")
        self.assertEqual(saved["messages"][3]["llm_provider"], "openai")


if __name__ == "__main__":
    unittest.main()
