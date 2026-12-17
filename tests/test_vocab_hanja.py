import json
import tempfile
import unittest
from pathlib import Path

from topik_sim.web.app import WebApp


class HanjaTests(unittest.TestCase):
    def test_study_and_feedback_without_answer_leaks(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            for folder in ("vocabulary", "hanja", "private/hanja"):
                (root / folder).mkdir(parents=True)
            (root / "vocabulary/set.json").write_text(json.dumps({
                "schema_version": "topik-sim.vocabulary.v1",
                "words": [{"ko": "학교", "en": "school"}, {"ko": "집", "en": "house"},
                          {"ko": "공부하다", "en": "study"}]}))
            (root / "hanja/set.json").write_text(json.dumps({"학교": "學校"}))
            (root / "private/hanja/set.json").write_text(json.dumps({"공부하다": "工夫하다"}))
            app = WebApp(library_dir=root / "library", attempt_dir=root, audio_enabled=False)
            _, p = app.handle("GET", "/api/vocab/progress")
            rows = {w["ko"]: w for w in p["words"]}
            self.assertEqual(rows["학교"]["hanja"], "學校")
            self.assertEqual(rows["공부하다"]["hanja"], "工夫하다")
            self.assertFalse(rows["집"].get("hanja"))
            _, v = app.handle("POST", "/api/drill/start", body={
                "mode": "vocab", "task": "learn", "guided": True, "words": ["학교"]})
            self.assertEqual(v["meta"]["preview"][0]["hanja"], "學校")
            self.assertNotIn("學校", json.dumps(v["item"], ensure_ascii=False))
            _, result = app.handle("POST", "/api/activity/" + v["id"] + "/answer", body={"value": "?"})
            self.assertEqual(result["hanja"], "學校")

    def test_public_forms(self):
        from topik_sim.hanja import load_hanja
        content = Path(__file__).resolve().parents[1] / "content"
        keys = set()
        for path in (content / "study_notes").glob("*.json"):
            keys.update(json.loads(path.read_text(encoding="utf-8")))
        forms = load_hanja(content / "library")
        for path in (content / "hanja").glob("*.json"):
            for ko in json.loads(path.read_text(encoding="utf-8")):
                self.assertIn(ko, keys)
                self.assertRegex(forms[ko], r"[一-鿿]")
        self.assertEqual(forms["금방"], "今方")
        self.assertEqual(forms["방금"], "方今")
