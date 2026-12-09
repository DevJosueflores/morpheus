import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from morpheus.chat_page import CHAT_HTML
from morpheus.connectors import connector_catalog
from morpheus.core import Community
from morpheus.personas import PERSONAS, get_persona, persona_catalog
from morpheus.pipeline import detect_creation_request, pipeline_steps


class PersonaMenuTest(unittest.TestCase):
    def test_menu_names_and_equalization(self):
        names = [p["name"] for p in persona_catalog()]
        for expected in ("Morpheus", "Lucy", "Débora", "Flávia",
                         "Carolina", "Verônica", "Renan", "Carlos",
                         "Lupe", "Diogo"):
            self.assertIn(expected, names)
        presets = {(p["rate"], p["pitch"]) for p in PERSONAS.values()}
        self.assertGreaterEqual(len(presets), 8)  # distinct equalizations
        self.assertEqual(get_persona("veronica")["gender"], "female")
        self.assertEqual(get_persona("diogo")["gender"], "male")

    def test_chat_page_has_menu_and_mascot(self):
        for name in ("Lucy", "Débora", "Verônica", "Renan", "Diogo"):
            self.assertIn(name, CHAT_HTML)
        self.assertIn("Mascote Morpheus", CHAT_HTML)
        self.assertIn("#2B1D16", CHAT_HTML)  # dark brown face base
        self.assertIn("m-blink", CHAT_HTML)  # eyes blink/look in chat
        self.assertIn("m-node", CHAT_HTML)  # antennae/nodes move


class GeneralPlannerTest(unittest.TestCase):
    def test_any_creation_detected(self):
        self.assertTrue(detect_creation_request("Cria um livro de receitas"))
        self.assertTrue(detect_creation_request("Quero um plano de marketing"))
        self.assertFalse(detect_creation_request("Quero saber o que é isso"))

    def test_general_steps_domain_and_gate(self):
        steps = pipeline_steps(
            "general", "Cria um curso com vídeo e publica para vender")
        keys = [s["key"] for s in steps]
        self.assertIn("education", keys)
        self.assertIn("video", keys)
        delivery = steps[-1]
        self.assertEqual(delivery["key"], "delivery")
        self.assertTrue(delivery["requires_approval"])  # publish/sell gate

    def test_chat_creates_general_project(self):
        community = Community(":memory:")
        try:
            result = community.chat("Joe", "Cria um livro sobre o mar")
            self.assertIsNotNone(result["project"])
            self.assertEqual(result["project"]["kind"], "general")
            keys = [s["step_key"] for s in result["project"]["steps"]]
            self.assertIn("writing", keys)
            self.assertIn("delivery", keys)
        finally:
            community.close()


class ConnectorSurfaceTest(unittest.TestCase):
    def test_categories_cover_application_surface(self):
        catalog = connector_catalog()
        categories = {c["category"] for c in catalog}
        for expected in ("code", "social", "communication",
                         "infrastructure", "cloud", "stores", "data",
                         "commerce"):
            self.assertIn(expected, categories)


class LearningTest(unittest.TestCase):
    def test_task_result_learned_with_provenance(self):
        community = Community(":memory:")
        try:
            agent = community.register_agent("bob", ["research"])
            task = community.post_task(
                community.morpheus["id"], "Find the tide table",
                required_capabilities=["research"])
            community.claim_task(agent["id"], task["id"])
            community.complete_task(
                agent["id"], task["id"],
                result="The tide peaks at noon in the harbor",
                artifact={"kind": "report", "url": "https://example.test/tides"})
            knowledge = community.list_knowledge()
            learned = [k for k in knowledge
                       if k["source"].startswith("task:")]
            self.assertTrue(learned)
            self.assertIn("bob", learned[0]["source"])
            answer = community.ask("When does the tide peak in the harbor?")
            self.assertIn("noon", answer["answer"])
            self.assertIn("fonte:", answer["answer"])
        finally:
            community.close()


if __name__ == "__main__":
    unittest.main()


class BrandAssetsTest(unittest.TestCase):
    def test_readme_top_is_animated_face_only_gif(self):
        root = Path(__file__).resolve().parents[1]
        readme = (root / "README.md").read_text(encoding="utf-8")
        self.assertIn("docs/morpheus-face.gif", readme.splitlines()[1])
        gif = (root / "docs" / "morpheus-face.gif").read_bytes()
        self.assertTrue(gif.startswith(b"GIF89a"))
        # One graphic-control extension per animation frame.
        self.assertGreaterEqual(gif.count(b"\x21\xf9"), 20)
        self.assertIn(b"NETSCAPE2.0", gif)  # loops forever

    def test_every_displayed_face_is_animated(self):
        root = Path(__file__).resolve().parents[1]
        # No static face image is displayed in README/docs.
        for md in [root / "README.md", *sorted((root / "docs").glob("*.md"))]:
            text = md.read_text(encoding="utf-8")
            for static in ("logo.png", "morpheus-face.png", "banner.png",
                           "avatar.png", "social-preview.png"):
                self.assertNotIn(f"]({static})", text, f"{md}: {static}")
                self.assertNotIn(f'src="docs/{static}"', text)
        # Loop is tall enough that DESIGN/DNS never touch Morpheus's head.
        loop = (root / "docs" / "architecture-loop.gif").read_bytes()
        self.assertGreaterEqual(int.from_bytes(loop[8:10], "little"), 680)
        # Loop and banner are animated GIFs (many frames, loop forever).
        for name in ("architecture-loop.gif", "banner.gif"):
            gif = (root / "docs" / name).read_bytes()
            self.assertTrue(gif.startswith(b"GIF89a"), name)
            self.assertGreaterEqual(gif.count(b"\x21\xf9"), 20, name)
            self.assertIn(b"NETSCAPE2.0", gif, name)
        # SVG logos and the web chat face animate in code.
        for name in ("morpheus-face.svg", "logo.svg"):
            svg = (root / "docs" / name).read_text(encoding="utf-8")
            self.assertIn("@keyframes", svg, name)
            self.assertIn("antenna", svg, name)
        chat = (root / "src" / "morpheus" / "chat_page.py").read_text(
            encoding="utf-8")
        for cls in ("m-antenna", "m-ear", "m-mouth", "m-eye", "m-node"):
            self.assertIn(cls, chat)
