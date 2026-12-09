"""Connector permissions + Claude Code adapter tests (fake CLI fixture)."""

import os
import stat
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from morpheus import Community  # noqa: E402
from morpheus.claude_code import ClaudeCodeAdapter, run_worker_once  # noqa: E402
from morpheus.errors import ValidationError  # noqa: E402

FAKE_OK = """#!/usr/bin/env python3
import json, sys
if "--version" in sys.argv:
    print("2.0.0 (Claude Code)")
elif "-p" in sys.argv:
    mode = sys.argv[sys.argv.index("--permission-mode") + 1]
    print(json.dumps({"result": f"done in {mode} mode",
                      "session_id": "fake-session"}))
"""

FAKE_AUTH = """#!/usr/bin/env python3
import sys
if "--version" in sys.argv:
    print("2.0.0 (Claude Code)")
else:
    print("Please run /login to authenticate", file=sys.stderr)
    sys.exit(1)
"""


def _fake_cli(directory: str, body: str) -> str:
    path = Path(directory) / "claude"
    path.write_text(body)
    path.chmod(path.stat().st_mode | stat.S_IEXEC)
    return str(path)


class ConnectorPermissionTest(unittest.TestCase):
    def setUp(self):
        self.community = Community(":memory:")

    def tearDown(self):
        self.community.close()

    def test_catalog_and_least_privilege_grant_revoke(self):
        ids = {c["id"] for c in self.community.list_connectors()}
        self.assertTrue({"claude-code", "github", "dns", "google-play",
                         "app-store", "social"} <= ids)
        grant = self.community.grant_connector(
            "social", "Joe", scopes=["social:read"],
            account_label="linkedin:devjosueflores",
            credential_ref="os-keychain:linkedin-oauth")
        self.assertTrue(self.community.has_connector_permission(
            "social", "social:read"))
        self.assertFalse(self.community.has_connector_permission(
            "social", "social:post"))
        with self.assertRaises(ValidationError):
            self.community.grant_connector(
                "social", "Joe", scopes=["social:admin"])
        with self.assertRaises(ValidationError):
            self.community.grant_connector(
                "github", "Joe", credential_ref="token=abc123")
        self.community.revoke_connector(grant["id"])
        self.assertFalse(self.community.has_connector_permission(
            "social", "social:read"))


class ClaudeCodeAdapterTest(unittest.TestCase):
    def test_unavailable_state_is_honest(self):
        adapter = ClaudeCodeAdapter(command="claude-does-not-exist-xyz")
        status = adapter.status()
        self.assertEqual(status["state"], "unavailable")
        outcome = adapter.run_task("build it", ".")
        self.assertEqual(outcome["state"], "unavailable")

    def test_fake_cli_ready_plan_and_approved_modes(self):
        with tempfile.TemporaryDirectory() as tmp:
            adapter = ClaudeCodeAdapter(command=_fake_cli(tmp, FAKE_OK))
            status = adapter.status()
            self.assertEqual(status["state"], "ready")
            self.assertIn("2.0.0", status["version"])
            planned = adapter.run_task("refactor", tmp)
            self.assertEqual(planned["state"], "completed")
            self.assertEqual(planned["permission_mode"], "plan")
            self.assertIn("plan mode", planned["result"])
            approved = adapter.run_task("refactor", tmp, approved=True)
            self.assertEqual(approved["permission_mode"], "acceptEdits")

    def test_auth_required_state(self):
        with tempfile.TemporaryDirectory() as tmp:
            adapter = ClaudeCodeAdapter(command=_fake_cli(tmp, FAKE_AUTH))
            outcome = adapter.run_task("build it", tmp)
            self.assertEqual(outcome["state"], "auth_required")
            self.assertIn("/login", outcome["detail"])
            self.assertIn("nunca", outcome["detail"].lower()
                          .replace("never", "nunca"))

    def test_worker_executes_delegated_task(self):
        community = Community(":memory:")
        try:
            result = community.chat(
                "Joe", "Pede pro Claude Code corrigir o parser")
            self.assertEqual(
                result["routed_task"]["required_capabilities"],
                ["claude-code"])
            with tempfile.TemporaryDirectory() as tmp:
                adapter = ClaudeCodeAdapter(command=_fake_cli(tmp, FAKE_OK))
                outcome = run_worker_once(community, adapter, tmp)
            self.assertEqual(outcome["state"], "completed")
            task = community.list_tasks(status="completed")[0]
            self.assertIn("plan mode", task["result"])
        finally:
            community.close()

    def test_worker_never_claims_when_unavailable(self):
        community = Community(":memory:")
        try:
            community.chat("Joe", "Pede pro Claude Code fazer o site")
            adapter = ClaudeCodeAdapter(command="claude-does-not-exist-xyz")
            outcome = run_worker_once(community, adapter, ".")
            self.assertEqual(outcome["state"], "unavailable")
            self.assertEqual(
                community.list_tasks(status="open")[0]["status"], "open")
        finally:
            community.close()


if __name__ == "__main__":
    unittest.main()


class VoicePersonaTest(unittest.TestCase):
    def test_web_voice_picker_and_personas(self):
        from morpheus.chat_page import CHAT_HTML
        for marker in ("personaSelect", "Lucy", "voiceSelect",
                       "voicePreview", "voiceRate", "voicePitch",
                       "localStorage", "morpheus.persona",
                       "Olá, eu sou a Lucy", "personaName"):
            self.assertIn(marker, CHAT_HTML)

    def test_terminal_voice_name_and_rate(self):
        from unittest import mock
        from morpheus import voice
        with mock.patch.object(voice.shutil, "which",
                               return_value="/usr/bin/espeak-ng"), \
             mock.patch.object(voice.subprocess, "Popen") as popen:
            self.assertTrue(voice.speak("olá", voice_name="pt-br+f3",
                                        rate=150))
            args = popen.call_args[0][0]
            self.assertIn("pt-br+f3", args)
            self.assertIn("150", args)
