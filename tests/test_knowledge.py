"""Knowledge retrieval, deduplication and curation tests (issue #14)."""

import json
import sys
import threading
import unittest
import urllib.error
import urllib.request
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from morpheus import Community  # noqa: E402
from morpheus.errors import NotFoundError, ValidationError  # noqa: E402
from morpheus.server import make_server  # noqa: E402


class SemanticRetrievalTest(unittest.TestCase):
    def setUp(self):
        self.community = Community(":memory:")

    def tearDown(self):
        self.community.close()

    def test_rare_topic_term_outranks_common_words(self):
        for direction in ("north", "south", "east", "west"):
            self.community.add_knowledge(
                f"Harbor newsletter {direction}",
                f"Table of contents for the {direction} harbor newsletter")
        self.community.add_knowledge(
            "Tide predictions", "Tide predictions for the coast")
        result = self.community.ask("Where is the tide table?")
        self.assertEqual([s["title"] for s in result["sources"]],
                         ["Tide predictions"])
        self.assertIn("Tide predictions for the coast", result["answer"])
        self.assertIsNone(result["routed_task"])

    def test_answer_cites_stored_knowledge(self):
        self.community.add_knowledge(
            "Radix", "Radix uses Scrypto blueprints for smart contracts.",
            source="test")
        result = self.community.ask(
            "What does Radix use for smart contracts?")
        self.assertIn("Scrypto", result["answer"])
        self.assertIn("fonte:", result["answer"])


class KnowledgeDeduplicationTest(unittest.TestCase):
    def setUp(self):
        self.community = Community(":memory:")

    def tearDown(self):
        self.community.close()

    def test_identical_knowledge_is_stored_once(self):
        first = self.community.add_knowledge(
            "Python", "Python is a programming language")
        second = self.community.add_knowledge(
            "Python", "python is a programming language!")
        self.assertEqual(second["id"], first["id"])
        self.assertTrue(second["deduplicated"])
        self.assertEqual(len(self.community.list_knowledge()), 1)


class KnowledgeCurationTest(unittest.TestCase):
    def setUp(self):
        self.community = Community(":memory:")

    def tearDown(self):
        self.community.close()

    def test_delete_removes_entry(self):
        entry = self.community.add_knowledge("Wrong", "This fact is wrong")
        deleted = self.community.delete_knowledge(entry["id"])
        self.assertEqual(deleted["id"], entry["id"])
        self.assertEqual(self.community.list_knowledge(), [])
        with self.assertRaises(NotFoundError):
            self.community.delete_knowledge(entry["id"])

    def test_merge_keeps_both_bodies_and_provenances(self):
        target = self.community.add_knowledge(
            "Radix", "Radix uses Scrypto.", source="docs")
        source = self.community.add_knowledge(
            "Radix contracts", "Blueprints are the unit of code.",
            source="chat")
        merged = self.community.merge_knowledge(source["id"], target["id"])
        self.assertIn("Radix uses Scrypto", merged["body"])
        self.assertIn("Blueprints are the unit", merged["body"])
        self.assertIn("docs", merged["source"])
        self.assertIn("chat", merged["source"])
        self.assertEqual([k["id"] for k in self.community.list_knowledge()],
                         [target["id"]])
        with self.assertRaises(ValidationError):
            self.community.merge_knowledge(target["id"], target["id"])

    def test_duplicate_report_ranks_near_duplicates(self):
        first = self.community.add_knowledge(
            "Tide", "The tide peaks at noon in the harbor")
        second = self.community.add_knowledge(
            "Tides", "The tide peaks at noon near the harbor")
        self.community.add_knowledge(
            "Cooking", "Pasta needs boiling salted water")
        pairs = self.community.duplicate_knowledge(threshold=0.5)
        self.assertTrue(pairs)
        self.assertEqual(
            {pairs[0]["keep"]["id"], pairs[0]["duplicate"]["id"]},
            {first["id"], second["id"]})
        self.assertGreaterEqual(pairs[0]["similarity"], 0.5)


class KnowledgeHttpTest(unittest.TestCase):
    def setUp(self):
        self.community = Community(":memory:")
        self.server = make_server(self.community, "127.0.0.1", 0)
        self.port = self.server.server_address[1]
        self.thread = threading.Thread(
            target=self.server.serve_forever, daemon=True)
        self.thread.start()
        _, agent = self.call("POST", "/agents", {"name": "alice"})
        self.token = agent["agent"]["token"]

    def tearDown(self):
        self.server.shutdown()
        self.server.server_close()
        self.community.close()

    def call(self, method, path, body=None, token=None):
        request = urllib.request.Request(
            f"http://127.0.0.1:{self.port}{path}", method=method,
            data=json.dumps(body).encode() if body is not None else None,
            headers={"Content-Type": "application/json"},
        )
        if token:
            request.add_header("Authorization", f"Bearer {token}")
        try:
            with urllib.request.urlopen(request, timeout=5) as response:
                return response.status, json.loads(response.read())
        except urllib.error.HTTPError as exc:
            return exc.code, json.loads(exc.read())

    def test_curation_routes(self):
        status, entry = self.call("POST", "/knowledge", {
            "title": "Tide", "body": "The tide peaks at noon"},
            token=self.token)
        self.assertEqual(status, 201)
        entry_id = entry["knowledge"]["id"]
        status, duplicates = self.call(
            "GET", "/knowledge/duplicates?threshold=0.5")
        self.assertEqual(status, 200)
        self.assertEqual(duplicates["duplicates"], [])

        _, first = self.call("POST", "/knowledge", {
            "title": "Alpha", "body": "alpha fact"}, token=self.token)
        _, second = self.call("POST", "/knowledge", {
            "title": "Beta", "body": "beta fact"}, token=self.token)
        status, merged = self.call(
            "POST", f"/knowledge/{second['knowledge']['id']}/merge",
            {"into": first["knowledge"]["id"]}, token=self.token)
        self.assertEqual(status, 200)
        self.assertIn("beta fact", merged["knowledge"]["body"])

        status, _ = self.call(
            "POST", f"/knowledge/{entry_id}/delete", {}, token=self.token)
        self.assertEqual(status, 200)
        status, payload = self.call(
            "POST", f"/knowledge/{entry_id}/delete", {}, token=self.token)
        self.assertEqual(status, 404)
        self.assertIn("error", payload)
        status, _ = self.call("POST", "/knowledge/1/delete", {})
        self.assertEqual(status, 401)


if __name__ == "__main__":
    unittest.main()