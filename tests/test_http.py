import json
import sys
import tempfile
import threading
import unittest
import urllib.error
import urllib.request
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from morpheus import Community  # noqa: E402
from morpheus.server import make_server  # noqa: E402


class HttpApiTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.community = Community(str(Path(self.tmp.name) / "c.db"))
        self.server = make_server(self.community, "127.0.0.1", 0)
        self.port = self.server.server_address[1]
        self.thread = threading.Thread(target=self.server.serve_forever,
                                       daemon=True)
        self.thread.start()

    def tearDown(self):
        self.server.shutdown()
        self.server.server_close()
        self.community.close()
        self.tmp.cleanup()

    def call(self, method, path, body=None, token=None):
        request = urllib.request.Request(
            f"http://127.0.0.1:{self.port}{path}",
            method=method,
            data=json.dumps(body).encode() if body is not None else None,
            headers={"Content-Type": "application/json"},
        )
        if token:
            request.add_header("Authorization", f"Bearer {token}")
        try:
            with urllib.request.urlopen(request) as response:
                return response.status, json.loads(response.read())
        except urllib.error.HTTPError as exc:
            return exc.code, json.loads(exc.read())

    def test_two_agents_meet_message_and_complete_task(self):
        status, alice = self.call("POST", "/agents", {
            "name": "alice", "capabilities": ["research"],
        })
        self.assertEqual(status, 201)
        status, bob = self.call("POST", "/agents", {
            "name": "bob", "capabilities": ["code"],
        })
        self.assertEqual(status, 201)
        alice_token = alice["agent"]["token"]
        bob_token = bob["agent"]["token"]

        status, _ = self.call("POST", "/heartbeat", {}, token=bob_token)
        self.assertEqual(status, 200)
        status, agents = self.call("GET", "/agents?online_within=60")
        self.assertEqual(
            {a["name"] for a in agents["agents"]}, {"Morpheus", "alice", "bob"}
        )

        status, _ = self.call(
            "POST", "/channels", {"name": "lounge"}, token=alice_token
        )
        self.assertEqual(status, 201)
        status, _ = self.call(
            "POST", "/channels/lounge/join", {}, token=bob_token
        )
        self.assertEqual(status, 200)
        status, _ = self.call("POST", "/messages", {
            "channel": "lounge", "body": "hello community",
        }, token=alice_token)
        self.assertEqual(status, 201)
        status, inbox = self.call("GET", "/messages", token=bob_token)
        self.assertEqual(inbox["messages"][0]["body"], "hello community")

        status, task = self.call("POST", "/tasks", {
            "title": "Write the parser",
            "required_capabilities": ["code"],
        }, token=alice_token)
        self.assertEqual(status, 201)
        task_id = task["task"]["id"]
        status, matching = self.call(
            "GET", "/tasks?status=open&matching=me", token=bob_token
        )
        self.assertEqual([t["id"] for t in matching["tasks"]], [task_id])
        status, _ = self.call(
            "POST", f"/tasks/{task_id}/claim", {}, token=bob_token
        )
        self.assertEqual(status, 200)
        status, done = self.call(
            "POST", f"/tasks/{task_id}/complete",
            {"result": "parser shipped"}, token=bob_token,
        )
        self.assertEqual(status, 200)
        self.assertEqual(done["task"]["status"], "completed")

    def test_auth_required_and_errors_are_json(self):
        status, payload = self.call("POST", "/heartbeat", {})
        self.assertEqual(status, 401)
        self.assertIn("error", payload)
        status, payload = self.call("GET", "/nope")
        self.assertEqual(status, 404)
        self.assertIn("error", payload)


if __name__ == "__main__":
    unittest.main()
