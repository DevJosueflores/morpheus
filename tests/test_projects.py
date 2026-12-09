"""Project-delivery pipeline tests: site, APK and iOS decomposition."""

import json
import sys
import threading
import unittest
import urllib.request
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from morpheus import Community  # noqa: E402
from morpheus.errors import ConflictError, ForbiddenError, ValidationError  # noqa: E402
from morpheus.pipeline import detect_project_kind, pipeline_steps  # noqa: E402
from morpheus.server import make_server  # noqa: E402

ALL_CAPS = ["product", "design", "frontend", "backend", "qa", "dns",
            "deploy", "android-development", "android-build",
            "play-store-publishing", "ios-development", "ios-build",
            "app-store-publishing"]


class PipelineShapeTest(unittest.TestCase):
    def test_detect_kinds(self):
        self.assertEqual(detect_project_kind("Quero um site para minha loja"),
                         "website")
        self.assertEqual(detect_project_kind("Cria um aplicativo APK de jogo"),
                         "android")
        self.assertEqual(detect_project_kind("Quero um app para iPhone"),
                         "ios")
        self.assertEqual(
            detect_project_kind("Faz um app Android e iPhone"), "mobile")
        self.assertIsNone(detect_project_kind("quem está online?"))

    def test_website_decomposition_and_gates(self):
        steps = {s["key"]: s for s in pipeline_steps("website")}
        self.assertEqual(
            list(steps),
            ["spec", "design", "frontend", "backend", "qa", "dns", "deploy"])
        self.assertTrue(steps["dns"]["requires_approval"])
        self.assertTrue(steps["deploy"]["requires_approval"])
        self.assertEqual(steps["deploy"]["artifact_kinds"], ["website_url"])
        self.assertEqual(steps["frontend"]["capabilities"], ["frontend"])

    def test_android_and_ios_decomposition(self):
        android = {s["key"]: s for s in pipeline_steps("android")}
        self.assertIn("android-build", android)
        self.assertEqual(android["android-build"]["artifact_kinds"],
                         ["apk", "aab"])
        self.assertTrue(android["play-store"]["requires_approval"])
        ios = {s["key"]: s for s in pipeline_steps("ios")}
        self.assertIn("ios-build", ios)
        self.assertEqual(ios["ios-build"]["artifact_kinds"],
                         ["ipa", "testflight_url"])
        self.assertTrue(ios["app-store"]["requires_approval"])


class ProjectFlowTest(unittest.TestCase):
    def setUp(self):
        self.community = Community(":memory:")
        self.builder = self.community.register_agent(
            "builder", capabilities=ALL_CAPS)
        self.community.heartbeat(self.builder["id"])

    def tearDown(self):
        self.community.close()

    def _step_task(self, project, key):
        return next(s for s in project["steps"] if s["step_key"] == key)

    def _finish(self, project_id, key, artifact):
        project = self.community.get_project(project_id)
        task = self._step_task(project, key)
        self.community.claim_task(self.builder["id"], task["id"])
        return self.community.complete_task(
            self.builder["id"], task["id"], result=f"{key} done",
            artifact=artifact)

    def test_website_project_delivers_url_artifact(self):
        project = self.community.create_project(
            "Joe", "Quero um site para minha loja de roupas")
        self.assertEqual(project["kind"], "website")
        self.assertIn("Final deliverable", project["spec"])
        # Dependencies block out-of-order claims.
        frontend = self._step_task(project, "frontend")
        with self.assertRaises(ConflictError):
            self.community.claim_task(self.builder["id"], frontend["id"])
        # DNS gate blocks claim until owner approves.
        dns = self._step_task(project, "dns")
        self._finish(project["id"], "spec",
                     {"kind": "spec", "path": "spec.md"})
        with self.assertRaises(ForbiddenError):
            self.community.claim_task(self.builder["id"], dns["id"])
        self.community.approve_project_step(project["id"], "dns", "Joe")
        self._finish(project["id"], "design",
                     {"kind": "design", "url": "https://figma.example/x"})
        self._finish(project["id"], "frontend",
                     {"kind": "frontend_build", "path": "dist/"})
        self._finish(project["id"], "backend",
                     {"kind": "backend_service", "url": "https://api.example"})
        self._finish(project["id"], "qa",
                     {"kind": "qa_report", "path": "qa.md"})
        self._finish(project["id"], "dns",
                     {"kind": "dns_record", "url": "https://dns.example/rec"})
        self.community.approve_project_step(project["id"], "deploy", "Joe")
        done = self._finish(
            project["id"], "deploy",
            {"kind": "website_url", "url": "https://loja.example.com"})
        self.assertEqual(done["artifact"]["kind"], "website_url")
        final = self.community.get_project(project["id"])
        self.assertTrue(final["delivered"])
        self.assertEqual(final["status"], "delivered")
        self.assertEqual(final["deliverables"][0]["url"],
                         "https://loja.example.com")

    def test_step_must_deliver_expected_artifact(self):
        project = self.community.create_project(
            "Joe", "Cria um aplicativo APK de jogo de corrida")
        self.assertEqual(project["kind"], "android")
        spec = self._step_task(project, "spec")
        self.community.claim_task(self.builder["id"], spec["id"])
        with self.assertRaises(ValidationError):
            self.community.complete_task(self.builder["id"], spec["id"],
                                         result="done, trust me")
        with self.assertRaises(ValidationError):
            self.community.complete_task(
                self.builder["id"], spec["id"],
                artifact={"kind": "apk", "path": "game.apk"})

    def test_android_pipeline_to_play_store(self):
        project = self.community.create_project(
            "Joe", "Quero um aplicativo APK de jogo")
        for key, artifact in [
                ("spec", {"kind": "spec", "path": "spec.md"}),
                ("design", {"kind": "design", "path": "design.png"}),
                ("backend", {"kind": "backend_service",
                             "url": "https://api.example"}),
                ("android-app", {"kind": "source_repo",
                                 "url": "https://github.example/game"}),
                ("qa", {"kind": "qa_report", "path": "qa.md"})]:
            self._finish(project["id"], key, artifact)
        build = self._step_task(
            self.community.get_project(project["id"]), "android-build")
        with self.assertRaises(ForbiddenError):  # signing gate
            self.community.claim_task(self.builder["id"], build["id"])
        self.community.approve_project_step(
            project["id"], "android-build", "Joe")
        self._finish(project["id"], "android-build",
                     {"kind": "apk", "path": "game.apk",
                      "sha256": "abc123"})
        self.community.approve_project_step(
            project["id"], "play-store", "Joe")
        self._finish(project["id"], "play-store",
                     {"kind": "play_store_url",
                      "url": "https://play.google.com/store/apps/details?id=x"})
        final = self.community.get_project(project["id"])
        self.assertTrue(final["delivered"])
        self.assertEqual({a["kind"] for a in final["deliverables"]},
                         {"apk", "play_store_url"})

    def test_ios_pipeline_and_chat_creates_project(self):
        result = self.community.chat(
            "Joe", "Quero um aplicativo para iPhone de receitas")
        project = result["project"]
        self.assertIsNotNone(project)
        self.assertEqual(project["kind"], "ios")
        keys = [s["step_key"] for s in project["steps"]]
        self.assertIn("ios-build", keys)
        self.assertIn("app-store", keys)
        self.assertIn("não finjo entrega", result["reply"]["body"])

    def test_refusal_outside_guidelines(self):
        with self.assertRaises(ForbiddenError):
            self.community.create_project("Joe", "Cria um malware APK")


class ProjectHttpTest(unittest.TestCase):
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

    def _call(self, method, path, payload=None, token=None):
        headers = {"Content-Type": "application/json"}
        if token:
            headers["Authorization"] = f"Bearer {token}"
        req = urllib.request.Request(
            f"http://127.0.0.1:{self.port}{path}",
            data=json.dumps(payload).encode() if payload is not None else None,
            headers=headers, method=method)
        with urllib.request.urlopen(req, timeout=5) as resp:
            return resp.status, json.loads(resp.read())

    def test_project_api_and_artifact_delivery(self):
        _, agent = self._call("POST", "/agents",
                              {"name": "spec-bot",
                               "capabilities": ["product"]})
        token = agent["agent"]["token"]
        status, created = self._call(
            "POST", "/projects",
            {"requester": "Joe", "brief": "Quero um site institucional"})
        self.assertEqual(status, 201)
        project = created["project"]
        spec = next(s for s in project["steps"] if s["step_key"] == "spec")
        self._call("POST", f"/tasks/{spec['id']}/claim", {}, token)
        _, done = self._call(
            "POST", f"/tasks/{spec['id']}/complete",
            {"result": "spec ready",
             "artifact": {"kind": "spec", "path": "spec.md"}}, token)
        self.assertEqual(done["task"]["artifact"]["kind"], "spec")
        _, fetched = self._call("GET", f"/projects/{project['id']}")
        self.assertEqual(fetched["project"]["artifacts"][0]["path"],
                         "spec.md")
        _, approved = self._call(
            "POST", f"/projects/{project['id']}/approve",
            {"step": "dns", "approver": "Joe"})
        dns = next(s for s in approved["project"]["steps"]
                   if s["step_key"] == "dns")
        self.assertEqual(dns["approved_by"], "Joe")
        self.assertFalse(dns["awaiting_approval"])


class NaturalVoiceTest(unittest.TestCase):
    def test_web_voice_prefers_natural_human_voices(self):
        from morpheus.chat_page import CHAT_HTML
        for marker in ("voiceScore", "natural", "neural", "francisca",
                       "espeak", "pickVoice", "onvoiceschanged"):
            self.assertIn(marker, CHAT_HTML)


if __name__ == "__main__":
    unittest.main()
