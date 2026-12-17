import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from topik_sim.web.app import WebApp


class WorkshopTest(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        self.library = Path(__file__).resolve().parents[1] / "content/library"
        self.restart()

    def restart(self):
        self.app = WebApp(library_dir=self.library, attempt_dir=self.root, audio_enabled=False)

    def call(self, action="", status=200, **body):
        code, data = self.app.handle("POST" if action else "GET",
                                     "/api/vocab/workshop/" + action, body=body)
        self.assertEqual(code, status, data)
        return data

    def test_complete_scene_and_write_misses(self):
        catalog = self.call()
        self.assertGreaterEqual(len(catalog["scenes"]), 4)
        for scene in catalog["scenes"]:
            self.assertGreaterEqual(scene["count"], 10)
            self.assertEqual(len(scene["words"]), scene["count"])
            self.assertNotIn("steps", scene)
        v = self.call("start", topic="metro")
        self.assertNotIn("zh", v["item"])
        self.assertNotIn("tip", v["item"])
        self.assertNotIn("steps", v)
        self.call("start", 400, topic="menu")
        old = v["token"]
        missed = {}
        while "item" in v:
            self.assertEqual(len(set(v["item"]["options"])), 4)
            prompt = v["item"]["prompt"]
            v = self.call("answer", token=v["token"], value="?")
            missed[prompt] = v["feedback"]["answer"]
            self.assertTrue(v["feedback"]["zh"])
            self.call("answer", 400, token=old, value="?")
            self.restart()
            if "item" in v:
                self.assertEqual(self.call()["active"]["token"], v["token"])
        self.assertEqual(v["summary"]["hits"], 0)
        self.assertEqual(self.call()["pending"], len(missed))
        v = self.call("start", topic="corrections")
        while "item" in v:
            self.assertNotIn("options", v["item"])
            v = self.call("answer", token=v["token"], value=missed[v["item"]["prompt"]])
        self.assertEqual(self.call()["pending"], 0)
        self.assertEqual(v["summary"]["hits"], len(missed))
        self.assertFalse((self.root / "vocab_review.json").exists())

    def test_rebuild_requires_original_order_and_preserves_word_retry(self):
        from topik_sim.vocab_workshop import scenes
        scene = scenes(self.library)["menu"]
        first = scene["steps"][0]
        expected = first["prompt"].replace("____", first["options"][0])
        v = self.call("start", topic="menu", mode="rebuild")
        self.assertNotIn("prompt", v["item"])
        self.assertNotIn("options", v["item"])
        self.assertCountEqual(" ".join(v["item"]["tiles"]).split(), expected.split())
        self.assertNotEqual(" ".join(v["item"]["tiles"]), expected)
        v = self.call("answer", token=v["token"], value=expected)
        self.assertTrue(v["feedback"]["correct"])
        v = self.call("answer", token=v["token"], value="?")
        self.assertFalse(v["feedback"]["correct"])
        self.call("finish", token=v["token"])
        self.assertEqual(self.call()["pending"], 1)
        v = self.call("start", topic="corrections")
        self.assertIn("____", v["item"]["prompt"])
        self.assertNotIn("tiles", v["item"])

    def test_rephrase_rejects_copy_and_accepts_alternative(self):
        from topik_sim.vocab_workshop import scenes
        data = scenes(self.library)["menu"]["steps"]
        by_prompt = {q["prompt"]: q for q in data if q.get("alternatives")}
        v = self.call("start", topic="menu", mode="rephrase")
        self.assertGreaterEqual(v["count"], 8)
        self.assertNotIn("options", v["item"])
        self.assertNotIn("alternatives", v["item"])
        self.assertNotIn("zh", v["item"])
        first = v["item"]["given"]
        prompt = v["item"]["prompt"]
        copied = self.call("answer", token=v["token"], value=first)
        self.assertTrue(copied["retry"])
        self.assertEqual(self.call()["active"]["token"], v["token"])
        alt = next(iter(by_prompt[prompt]["alternatives"]))
        v = self.call("answer", token=v["token"], value=" " + alt + "。")
        self.assertTrue(v["feedback"]["correct"])
        self.assertEqual(v["feedback"]["sentence"], prompt.replace("____", alt))
        self.assertEqual(v["feedback"]["answer"], alt)
        self.assertEqual(v["feedback"]["alternatives"][alt], by_prompt[prompt]["alternatives"][alt])
        v = self.call("answer", token=v["token"], value="?")
        self.assertFalse(v["feedback"]["correct"])
        self.call("finish", token=v["token"])
        v = self.call("start", topic="corrections")
        self.assertEqual(v["item"]["given"], by_prompt[v["item"]["prompt"]]["options"][0])
        alt = next(iter(by_prompt[v["item"]["prompt"]]["alternatives"]))
        self.assertTrue(self.call("answer", token=v["token"], value=alt)["feedback"]["correct"])
        self.assertEqual(self.call()["pending"], 0)

    def test_free_choice_and_alternative_in_corrections(self):
        from topik_sim.vocab_workshop import scenes
        data = scenes(self.library)["menu"]["steps"]
        v = self.call("start", topic="menu", mode="write")
        for q in data:
            self.assertNotIn("options", v["item"])
            answer = next(iter(q.get("alternatives", {})), q["options"][0])
            v = self.call("answer", token=v["token"], value=answer)
            self.assertTrue(v["feedback"]["correct"])
        self.assertEqual(v["summary"]["hits"], len(data))
        self.call("start", 400, topic="colors", mode="rephrase")

    def test_every_alternative_is_accepted_and_not_exposed(self):
        from topik_sim.vocab_workshop import scenes, _begin, _grade, _view
        catalog = scenes(self.library)
        for topic, scene in catalog.items():
            run = _begin(catalog, {}, {"topic": topic, "mode": "write"})
            for i, q in enumerate(scene["steps"]):
                run["index"] = i
                self.assertNotIn("alternatives", _view(run)["item"])
                for alt in q.get("alternatives", {}):
                    result = _grade(dict(run), {}, alt)
                    self.assertTrue(result["correct"])
                    self.assertEqual(result["answer"], alt)
                for wrong in q["options"][1:]:
                    self.assertFalse(_grade(dict(run), {}, wrong)["correct"])

    def test_clock_and_invalid_input(self):
        self.call("start", 400, topic="invalid")
        self.call("start", 400, topic="numbers", seconds=-1)
        self.call("start", 400, topic="corrections")
        with patch("topik_sim.vocab_workshop.time", return_value=100):
            v = self.call("start", topic="numbers", seconds=60)
            self.assertEqual(v["remaining"], 60)
            v = self.call("answer", token=v["token"], value="?")
        with patch("topik_sim.vocab_workshop.time", return_value=161):
            result = self.call("answer", token=v["token"], value="?")
            self.assertEqual(result["summary"]["total"], 1)
            self.assertIsNone(self.call()["active"])
            self.assertEqual(self.call()["pending"], 1)

    def test_public_headwords_and_content(self):
        from topik_sim.vocab_workshop import scenes
        notes = set()
        for path in (self.library.parent / "study_notes").glob("*.json"):
            notes.update(json.loads(path.read_text(encoding="utf-8")))
        for scene in scenes(self.library).values():
            for step in scene["steps"]:
                self.assertIn(step["ko"], notes)
                self.assertEqual(step["prompt"].count("____"), 1)
