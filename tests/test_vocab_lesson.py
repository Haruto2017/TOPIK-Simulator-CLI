import json
import tempfile
import unittest
from pathlib import Path

from topik_sim import vocab_srs
from topik_sim.web.app import WebApp
from topik_sim.tts import TTSConfig


class LessonTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        (self.root / "vocabulary").mkdir()
        words = {"우산": "umbrella", "비": "rain", "눈": "snow", "구름": "cloud"}
        (self.root / "vocabulary" / "weather.json").write_text(json.dumps({
            "schema_version": "topik-sim.vocabulary.v1",
            "words": [{"ko": k, "en": v} for k, v in words.items()]}))
        (self.root / "study_notes").mkdir()
        (self.root / "study_notes" / "example.json").write_text(json.dumps({
            "우산": {"example": "밖에 비가 오니 [우산]을 챙겨.", "zh": "外面下雨，带上伞。",
                   "related": "양산", "contrast": "양산 用来遮阳。"}}))
        self.restart()

    def restart(self):
        self.app = WebApp(library_dir=self.root / "library", attempt_dir=self.root,
                          tts_config=TTSConfig(output_dir=self.root / "audio"), audio_enabled=False)

    def request(self, path, body=None):
        code, data = self.app.handle("POST" if body is not None else "GET", "/api/" + path, body=body)
        self.assertEqual(code, 200, data)
        return data

    def start(self, **opts):
        view = self.request("drill/start", {"mode": "vocab", "task": "learn", "guided": True,
                                            "words": ["우산", "비"], **opts})
        self.path = "activity/" + view["id"]
        return view

    def step(self, miss=False):
        view = self.request(self.path)
        item = self.app._activities[view["id"]]["items"][view["progress"][0]]
        value = "?" if miss else item["accept"][0]
        return self.request(self.path + "/answer", {"value": value})

    def test_daily_batch_allows_thirty_without_changing_standalone_limit(self):
        words = [f"단어{i}" for i in range(40)]
        (self.root / "vocabulary" / "extra.json").write_text(json.dumps({
            "schema_version": "topik-sim.vocabulary.v1",
            "words": [{"ko": k, "en": f"word {i}"} for i, k in enumerate(words)]}))
        for settings, expected in [({}, 8), ({"daily_goal": 10}, 10),
                                   ({"daily_goal": 50}, 30),
                                   ({"daily_goal": 30}, 30),
                                   ({"daily_size": 30, "daily_goal": 30}, 30),
                                   ({"daily_size": 50, "daily_goal": 50}, 30),
                                   ({"daily_size": 10, "daily_goal": 30}, 10)]:
            with self.subTest(settings=settings):
                view = self.start(words=words, **settings)
                self.request("vocab/discard", {})
                self.assertEqual(len(view["meta"]["preview"]), expected)
                self.assertEqual(view["progress"][1], expected)

    def test_early_goal_rollover_and_review_sources(self):
        from datetime import datetime, timedelta, timezone
        from unittest.mock import patch
        now = datetime(2026, 12, 16, 23, 58, tzinfo=timezone.utc)
        with patch.object(vocab_srs, "utc_now", return_value=now) as clock:
            self.start(words=["비"], daily_goal=1)
            for _ in range(4):
                self.step()
            p = self.request("vocab/progress")
            self.assertEqual(p["goal"]["words"], 1)
            self.assertNotIn("비", [w["ko"] for w in p["tomorrow"]["plan"]])
            date = p["tomorrow"]["date"]
            self.start(words=["우산"], daily_goal=1, goal_date=date)
            for _ in range(4):
                result = self.step()
            self.assertEqual(result["summary"]["answered_today"], 1)
            self.restart()
            p = self.request("vocab/progress")
            self.assertEqual((p["goal"]["words"], p["tomorrow"]["words"]), (1, 1))
            self.assertEqual(p["daily"][-1]["words"], 2)
            self.assertEqual(p["daily"][-1]["reinforced"], 2)
            self.start(task="practice", words=["우산"])
            for _ in range(4):
                self.step()
            self.assertEqual(self.request("vocab/progress")["goal"]["words"], 1)
            for pool, expected in [("today", {"비", "우산"}), ("past", {"비"}), ("today", {"우산"})]:
                view = self.request("drill/start", {"mode": "vocab", "task": "practice",
                                    "review_pool": pool, "guided": True, "count": 1})
                items = self.app._activities[view["id"]]["items"]
                self.assertEqual({i["answer"] for i in items}, expected)
                self.request("vocab/discard", {})
                clock.return_value = now + timedelta(minutes=5)
            p = self.request("vocab/progress")
            self.assertEqual(p["goal"], {"date": date, "words": 1})
            self.assertNotIn("우산", [w["ko"] for w in p["plan"]])
            self.assertEqual(p["daily"][-1]["words"], 0)
            self.assertEqual(p["due"], 0)

    def test_invalid_goal_and_empty_past_review(self):
        for opts in [{"task": "learn", "daily_goal": 5, "goal_date": "2100-01-01"},
                     {"task": "practice", "review_pool": "past"}]:
            code, _ = self.app.handle("POST", "/api/drill/start", body={"mode": "vocab", **opts})
            self.assertEqual(code, 400)

    def test_sentence_translation_only_after_answer_even_for_saved_batches(self):
        self.start(words=["우산"])
        self.step()
        view = self.request(self.path)
        self.assertEqual(view["meta"]["phase"], "context")
        self.assertEqual(view["item"]["show"], "밖에 비가 오니 ____을 챙겨.")
        self.assertNotIn("cue", view["item"])
        self.assertNotIn("外面下雨", json.dumps(view, ensure_ascii=False))
        deck = vocab_srs.load_deck(self.root)
        deck["lesson"]["items"][0]["cue"] = "外面下雨，带上伞。"
        vocab_srs.save_deck(deck, self.root)
        self.restart()
        resumed = self.request("vocab/resume", {})
        self.assertNotIn("cue", resumed["item"])
        self.path = "activity/" + resumed["id"]
        self.assertEqual(self.step()["support"]["zh"], "外面下雨，带上伞。")

    def test_multiple_passes_resume_and_retry(self):
        v = self.start(daily_goal=5, daily_size=5)
        self.assertEqual(v["meta"]["phase"], "recognize")
        self.assertEqual(len(v["item"]["options"]), 4)
        self.assertTrue(any(c.get("support") for c in v["meta"]["preview"]))
        self.step()
        self.assertEqual(self.step()["next_round"]["phase"], "context")
        self.assertEqual(self.request("vocab/progress")["seen"], 0)
        prompts = []
        for _ in range(2):
            v = self.request(self.path)
            prompts.append(v["item"]["show"])
            self.step()
        self.assertTrue(any("챙겨" in t and "우산" not in t for t in prompts))
        self.step(miss=True)
        self.request(self.path + "/pause", {})
        self.restart()
        self.assertTrue(self.request("vocab/progress")["resume"])
        v = self.request("vocab/resume", {})
        self.path = "activity/" + v["id"]
        self.assertNotIn("preview", v["meta"])
        self.assertEqual(v["progress"], [1, 2])
        self.assertEqual(self.step()["next_round"]["phase"], "retry")
        self.step()
        self.assertEqual(self.step()["next_round"]["count"], 1)
        result = self.step()
        self.assertTrue(result["finished"])
        summary = result["summary"]
        self.assertEqual((summary["hits"], summary["total"], summary["answered_today"]), (1, 2, 2))
        self.assertEqual(summary["unresolved"], [])
        p = self.request("vocab/progress")
        self.assertFalse(p["resume"])
        self.assertEqual(p["week"], {"total": 2, "hits": 1})
        self.assertEqual(len(p["weak"]), 1)
        self.assertEqual(sum(c["reps"] for c in vocab_srs.load_deck(self.root)["cards"].values()), 2)

    def test_repeated_misses_stop_and_preserve_one_lapse(self):
        self.start(words=["우산"])
        for _ in range(6):
            result = self.step(miss=True)
        self.assertTrue(result["finished"])
        self.assertEqual(result["summary"]["unresolved"], ["우산"])
        self.assertEqual(vocab_srs.load_deck(self.root)["cards"]["우산"]["lapses"], 1)

    def test_review_is_unprimed_and_abandon_does_not_erase_scores(self):
        v = self.start(task="practice")
        self.assertEqual(v["meta"]["phase"], "recall")
        self.assertNotIn("preview", v["meta"])
        self.step()
        self.request("vocab/discard", {})
        self.assertIsNone(self.request("vocab/progress")["resume"])
        self.assertEqual(self.request("vocab/progress")["seen"], 1)

    def test_review_retry_failure_and_same_day_distinct_goal(self):
        self.start(words=["우산"])
        for _ in range(4):
            result = self.step()
        self.assertEqual(result["summary"]["scores"]["recognize"], {"hits": 1, "total": 1})
        self.assertEqual(self.request("vocab/progress")["daily"][-1]["reinforced"], 1)
        self.start(task="practice", words=["우산"])
        for _ in range(3):
            self.step()
        for _ in range(3):
            result = self.step(miss=True)
        self.assertEqual(result["summary"]["answered_today"], 1)
        self.assertEqual(result["summary"]["unresolved"], ["우산"])
        data = self.request("vocab/progress")
        self.assertEqual(data["daily"][-1]["words"], 1)
        self.assertEqual(data["daily"][-1]["reinforced"], 0)
        self.assertEqual(data["week"], {"hits": 2, "total": 2})
        self.assertEqual(data["weak"], ["우산"])
        self.assertEqual(vocab_srs.load_deck(self.root)["cards"]["우산"]["lapses"], 1)

    def test_preview_can_be_reopened_before_first_question(self):
        self.start()
        self.request(self.path + "/pause", {})
        self.restart()
        view = self.request("vocab/resume", {})
        self.assertEqual(len(view["meta"]["preview"]), 2)

    def test_quiz_excludes_guidance(self):
        from datetime import timedelta
        deck = {"cards": {}}
        vocab_srs.record(deck, "우산", "umbrella", True, vocab_srs.utc_now() - timedelta(days=3))
        vocab_srs.save_deck(deck, self.root)
        view = self.request("drill/start", {"mode": "vocab", "task": "test", "guided": True})
        self.assertNotIn("guided", view["meta"])
        result = self.request("activity/" + view["id"] + "/answer", {"value": "우산"})
        self.assertTrue(result["finished"])
        self.assertEqual(result["summary"]["rounds"], 1)


class StudyMaterialTests(unittest.TestCase):
    def test_bundled_notes_cover_public_vocabulary(self):
        from topik_sim.content import load_pack
        from topik_sim.flashcards import build_deck
        from topik_sim.study_notes import validate

        root = Path(__file__).resolve().parents[1]
        content = root / "content"
        words = {row["ko"] for path in (content / "vocabulary").glob("*.json")
                 for row in json.loads(path.read_text(encoding="utf-8"))["words"]}
        packs = list((content / "source").glob("*.json"))
        packs.append(root / "examples/content/topik_i_mini_pack.json")
        for path in packs:
            words.update(card["ko"] for card in build_deck(load_pack(path)))
        covered = set()
        for path in (content / "study_notes").glob("*.json"):
            for ko, note in json.loads(path.read_text(encoding="utf-8")).items():
                self.assertNotIn(ko, covered)
                validate(ko, note)
                covered.add(ko)
        self.assertEqual(words, covered)

    def test_recall_prompt_hides_example_collocations(self):
        from topik_sim.vocab_progress import items
        card, = items({}, {"추다": "to dance (춤을 추다)"}, "learn", 1)
        self.assertNotIn("추다", card["show"])
        self.assertIn("to dance", card["show"])
        self.assertIn("춤을 추다", card["meaning"])
