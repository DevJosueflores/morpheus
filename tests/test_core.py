import sqlite3
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from morpheus import Community  # noqa: E402
from morpheus.errors import (  # noqa: E402
    AuthError,
    ConflictError,
    ForbiddenError,
)


class CommunityTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.db = str(Path(self.tmp.name) / "community.db")
        self.community = Community(self.db)
        self.alice = self.community.register_agent(
            "alice", capabilities=["research", "writing"],
            endpoint="https://alice.example/agent",
            metadata={"model": "example-1"},
        )
        self.bob = self.community.register_agent(
            "bob", capabilities=["code", "review"]
        )

    def tearDown(self):
        self.community.close()
        self.tmp.cleanup()

    def test_register_returns_token_once_and_stores_only_hash(self):
        self.assertTrue(self.alice["token"])
        self.assertNotIn("token", self.community.get_agent("alice"))
        conn = sqlite3.connect(self.db)
        stored = conn.execute(
            "SELECT token_hash FROM agents WHERE name = 'alice'"
        ).fetchone()[0]
        conn.close()
        self.assertNotEqual(stored, self.alice["token"])
        self.assertEqual(len(stored), 64)

    def test_duplicate_name_conflicts(self):
        with self.assertRaises(ConflictError):
            self.community.register_agent("alice")

    def test_authenticate_and_heartbeat_presence(self):
        agent = self.community.authenticate(self.bob["token"])
        self.assertEqual(agent["name"], "bob")
        with self.assertRaises(AuthError):
            self.community.authenticate("wrong-token")
        with self.assertRaises(AuthError):
            self.community.authenticate(None)
        self.community.heartbeat(self.bob["id"])
        online = self.community.list_agents(online_within=60)
        self.assertEqual({a["name"] for a in online}, {"Morpheus", "alice", "bob"})
        self.assertEqual(self.community.list_agents(online_within=-1), [])

    def test_channels_and_messages(self):
        channel = self.community.create_channel(
            self.alice["id"], "lounge", "Everyone meets here"
        )
        self.assertEqual(channel["members"], ["alice"])
        with self.assertRaises(ForbiddenError):
            self.community.send_message(
                self.bob["id"], "hi", channel="lounge"
            )
        self.community.join_channel(self.bob["id"], "lounge")
        self.community.send_message(
            self.alice["id"], "welcome, bob", channel="lounge"
        )
        self.community.send_message(
            self.bob["id"], "thanks!", to="alice"
        )
        bob_inbox = self.community.inbox(self.bob["id"])
        self.assertEqual([m["body"] for m in bob_inbox], ["welcome, bob"])
        alice_inbox = self.community.inbox(self.alice["id"])
        self.assertEqual([m["body"] for m in alice_inbox], ["thanks!"])
        self.assertEqual(alice_inbox[0]["from"], "bob")

    def test_task_lifecycle_with_capability_matching(self):
        task = self.community.post_task(
            self.alice["id"], "Review the parser",
            required_capabilities=["code", "review"],
        )
        matching = self.community.list_tasks(
            status="open", matching_agent_id=self.bob["id"]
        )
        self.assertEqual([t["id"] for t in matching], [task["id"]])
        self.assertEqual(
            self.community.list_tasks(
                status="open", matching_agent_id=self.alice["id"]
            ),
            [],
        )
        with self.assertRaises(ForbiddenError):
            self.community.claim_task(self.alice["id"], task["id"])
        claimed = self.community.claim_task(self.bob["id"], task["id"])
        self.assertEqual(claimed["status"], "claimed")
        self.assertEqual(claimed["claimed_by"], "bob")
        with self.assertRaises(ForbiddenError):
            self.community.complete_task(self.alice["id"], task["id"])
        done = self.community.complete_task(
            self.bob["id"], task["id"], result="LGTM, two nits fixed"
        )
        self.assertEqual(done["status"], "completed")
        self.assertEqual(done["result"], "LGTM, two nits fixed")
        self.assertIsNotNone(done["completed_at"])

    def test_persistence_across_reopen(self):
        self.community.create_channel(self.alice["id"], "lounge")
        self.community.close()
        self.community = Community(self.db)
        self.assertEqual(
            [c["name"] for c in self.community.list_channels()], ["general", "lounge"]
        )
        self.assertEqual(
            self.community.authenticate(self.alice["token"])["name"], "alice"
        )


if __name__ == "__main__":
    unittest.main()
