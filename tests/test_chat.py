"""Chat, knowledge retrieval and routing tests for Morpheus."""

import json
import sys
import threading
import unittest
import urllib.request
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from morpheus import Community  # noqa: E402
from morpheus.server import make_server  # noqa: E402


class MorpheusChatTest(unittest.TestCase):
    def setUp(self):
        self.community = Community(":memory:")

    def tearDown(self):
        self.community.close()

    def test_central_agent_and_general_channel_seeded(self):
        self.assertEqual(self.community.morpheus["name"], "Morpheus")
        channels = self.community.list_channels()
        self.assertEqual(channels[0]["name"], "general")
        self.assertIn("Morpheus", channels[0]["members"])

    def test_answers_from_stored_knowledge(self):
        self.community.add_knowledge(
            "Radix", "Radix uses Scrypto blueprints for smart contracts.",
            source="test")
        result = self.community.chat("Joe", "What does Radix use for smart contracts?")
        self.assertIn("Scrypto", result["reply"]["body"])
        self.assertTrue(result["sources"])
        history = self.community.chat_history()
        self.assertEqual([m["sender_type"] for m in history],
                         ["human", "morpheus"])

    def test_unknown_question_is_routed_not_invented(self):
        coder = self.community.register_agent("coder", capabilities=["code"])
        self.community.heartbeat(coder["id"])
        result = self.community.ask("Can you fix this Python code bug?")
        self.assertIsNotNone(result["routed_task"])
        self.assertEqual(result["routed_task"]["required_capabilities"], ["code"])
        self.assertIn("coder", result["answer"])

    def test_routing_prefers_least_loaded_agent(self):
        busy = self.community.register_agent("busy", capabilities=["code"])
        free = self.community.register_agent("free", capabilities=["code"])
        for agent in (busy, free):
            self.community.heartbeat(agent["id"])
        task = self.community.post_task(
            self.community.morpheus["id"], "existing work",
            required_capabilities=["code"])
        self.community.claim_task(busy["id"], task["id"])
        result = self.community.ask("Can you review this Python code?")
        self.assertIn("free", result["answer"])
        self.assertNotIn("para busy", result["answer"])

    def test_no_agent_no_knowledge_says_so(self):
        result = self.community.ask("Qual é o sentido profundo do universo?")
        self.assertIn("Não vou inventar", result["answer"])
        self.assertEqual(result["routed_task"]["status"], "open")


class ChatHttpTest(unittest.TestCase):
    def setUp(self):
        self.community = Community(":memory:")
        self.server = make_server(self.community, "127.0.0.1", 0)
        self.port = self.server.server_address[1]
        self.thread = threading.Thread(target=self.server.serve_forever,
                                       daemon=True)
        self.thread.start()

    def tearDown(self):
        self.server.shutdown()
        self.server.server_close()
        self.community.close()

    def _get(self, path):
        with urllib.request.urlopen(
                f"http://127.0.0.1:{self.port}{path}", timeout=5) as resp:
            return resp.status, resp.headers.get_content_type(), resp.read().decode()

    def test_chat_page_history_post_and_sse(self):
        status, ctype, html = self._get("/chat")
        self.assertEqual((status, ctype), (200, "text/html"))
        self.assertIn("MORPHEUS", html)
        self.assertIn("EventSource", html)

        req = urllib.request.Request(
            f"http://127.0.0.1:{self.port}/chat",
            data=json.dumps({"name": "Joe", "body": "quem é você?"}).encode(),
            headers={"Content-Type": "application/json"}, method="POST")
        with urllib.request.urlopen(req, timeout=5) as resp:
            payload = json.loads(resp.read())
        self.assertEqual(resp.status, 201)
        self.assertIn("Morpheus", payload["reply"]["body"])

        _, _, history = self._get("/chat/history")
        self.assertEqual(len(json.loads(history)["messages"]), 2)

        _, ctype, events = self._get("/chat/events?after=0&once=1")
        self.assertEqual(ctype, "text/event-stream")
        self.assertIn("data:", events)
        self.assertIn("quem é você?", events)


class VoiceTest(unittest.TestCase):
    def test_terminal_voice_is_graceful_without_tts(self):
        from unittest import mock
        from morpheus import voice
        with mock.patch.object(voice.shutil, "which", return_value=None):
            self.assertIsNone(voice.find_tts())
            self.assertFalse(voice.speak("olá"))

    def test_terminal_voice_uses_system_tts_when_present(self):
        from unittest import mock
        from morpheus import voice
        with mock.patch.object(voice.shutil, "which",
                               return_value="/usr/bin/espeak-ng"), \
             mock.patch.object(voice.subprocess, "Popen") as popen:
            self.assertTrue(voice.speak("olá"))
            args = popen.call_args[0][0]
            self.assertEqual(args[0], "/usr/bin/espeak-ng")
            self.assertIn("pt-br", args)
            self.assertEqual(args[-1], "olá")

    def test_web_chat_has_voice_controls(self):
        from morpheus.chat_page import CHAT_HTML
        self.assertIn("speechSynthesis", CHAT_HTML)
        self.assertIn("SpeechRecognition", CHAT_HTML)
        self.assertIn("pt-BR", CHAT_HTML)
        self.assertIn("voiceToggle", CHAT_HTML)


if __name__ == "__main__":
    unittest.main()
