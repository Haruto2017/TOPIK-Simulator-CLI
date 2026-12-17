import tempfile
import unittest
from datetime import timedelta

from topik_sim import vocab_srs as srs
from topik_sim import vocab_progress as vp


class ProgressTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.now = srs.utc_now()
        self.words = {"책": "book", "집": "house"}

    def test_scope_and_legacy(self):
        deck = {"cards": {}}
        for ko in ("밖", "책"):
            srs.record(deck, ko, "x", False, self.now - timedelta(days=8))
        self.assertEqual([x["ko"] for x in srs.build_session(deck, self.words)], ["책", "집"])
        self.assertEqual(vp.report(deck, self.words)["due"], 1)
        self.assertEqual(vp.items(deck, self.words, "test", 10)[0]["answer"], "책")

    def test_first_pass_and_weekly_test(self):
        for item in vp.items({}, self.words, "review", 5):
            deck = vp.answer(self.tmp.name, item, True, "recall", self.now)
        self.assertFalse(deck["cards"])
        self.assertFalse(vp.items(deck, self.words, "test", 5, self.now))
        later = self.now + timedelta(days=7)
        self.assertTrue(vp.report(deck, self.words, later)["test_due"])
        a, b = vp.items(deck, self.words, "test", 5, later)
        deck = vp.answer(self.tmp.name, a, True, "test", later)
        self.assertFalse(vp.report(deck, self.words, later)["tests"])
        deck = vp.answer(self.tmp.name, b, False, "test", later)
        stats = vp.report(deck, self.words, later)
        self.assertFalse(stats["test_due"])
        self.assertEqual(stats["tests"][0]["hits"], 1)
        self.assertEqual(stats["weak"], [b["answer"]])
        self.assertEqual(stats["week"]["total"], 2)
        self.assertEqual(vp.items(deck, self.words, "weak", 5)[0]["answer"], b["answer"])

    def test_learning_batch_skips_seen_and_preview_is_ungraded(self):
        deck = vp.answer(self.tmp.name, vp.items({}, self.words, "review", 2)[0], True, "recall")
        batch = vp.items(deck, self.words, "learn", 10)
        self.assertEqual([i["answer"] for i in batch], ["집"])
        self.assertEqual(vp.report(deck, self.words)["seen"], 1)
        deck = vp.answer(self.tmp.name, batch[0], False, "learn")
        self.assertEqual(deck["cards"]["집"]["box"], 1)
        self.assertFalse(vp.items(deck, self.words, "learn", 10))
        deck = vp.answer(self.tmp.name, batch[0], True, "weak")
        self.assertFalse(vp.report(deck, self.words)["weak"])
        self.assertEqual(deck["cards"]["집"]["box"], 1)

    def test_recent_legacy_card_waits_and_early_success_does_not_promote(self):
        deck = {"cards": {}}
        srs.record(deck, "책", "book", True, self.now)
        srs.save_deck(deck, self.tmp.name)
        self.assertFalse(vp.items(deck, self.words, "test", 5, self.now))
        tomorrow = self.now + timedelta(days=1)
        item = vp.items(deck, self.words, "test", 5, tomorrow)[0]
        updated = vp.answer(self.tmp.name, item, True, "test", tomorrow)
        self.assertEqual(updated["cards"], deck["cards"])

    def test_unreadable_deck_not_overwritten(self):
        path = srs.vocab_path(self.tmp.name)
        path.write_text("{")
        with self.assertRaises(ValueError):
            vp.answer(self.tmp.name, vp.items({}, self.words, "learn", 2)[0], True, "learn")
        self.assertEqual(path.read_text(), "{")

    def test_daily_and_topic_progress(self):
        import json
        from pathlib import Path

        root = Path(self.tmp.name)
        (root / "vocabulary").mkdir()
        (root / "vocabulary" / "sample.json").write_text(json.dumps({
            "schema_version": "topik-sim.vocabulary.v1", "set": {"id": "sample"},
            "words": [{"ko": k, "en": v, "unit": "home"} for k, v in self.words.items()]}))
        item = vp.items({}, self.words, "review", 1)[0]
        vp.answer(root, item, False, "learn")
        data = vp.dashboard(root, root / "library")
        self.assertEqual(data["daily"][-1]["total"], 1)
        self.assertEqual(len(data["groups"]), 2)
        self.assertEqual(data["groups"][0]["weak"], 1)
        self.assertEqual(data["groups"][1]["seen"], 1)

    def test_web_stages_and_due_only(self):
        deck = {"cards": {}}
        words = {str(i): str(i) for i in range(7)}
        for box in range(1, 6):
            deck["cards"][str(box)] = {"box": box, "ko": str(box),
                "due": (self.now + timedelta(days=box-2)).isoformat()}
        deck["practice"] = {"6": {"hits": 1, "total": 1}}
        rows = vp.word_rows(deck, words, self.now)
        self.assertEqual([r["stage"] for r in rows], [0, 1, 2, 3, 4, 5, 1])
        self.assertEqual([r["ko"] for r in rows if r["due"]], ["1", "2"])
        self.assertEqual([i["answer"] for i in vp.items(deck, words, "due", 10, self.now)], ["1", "2"])

    def test_daily_queue_due_then_balanced_new_then_early(self):
        words = dict.fromkeys("abcdef", "meaning")
        deck = {"cards": {}}
        srs.record(deck, "a", "meaning", False, self.now - timedelta(days=2))
        srs.record(deck, "b", "meaning", True, self.now - timedelta(days=1))
        groups = {"set:x": set("acd"), "unit:y": set("bef")}
        queue = vp.daily_queue(deck, words, groups, self.now)
        self.assertEqual(queue[0], {"ko": "a", "task": "due"})
        self.assertEqual(queue[-1], {"ko": "b", "task": "practice"})
        self.assertEqual(len({r["ko"] for r in queue}), 6)
        self.assertNotEqual(queue[1]["ko"] in groups["set:x"], queue[2]["ko"] in groups["set:x"])
        deck["practice"] = {"c": {"days": {self.now.date().isoformat(): {"total": 1}}}}
        self.assertNotIn("c", [r["ko"] for r in vp.daily_queue(deck, words, groups, self.now)])

    def test_all_pack_words_get_a_collection(self):
        from pathlib import Path
        from topik_sim.library import import_pack
        root = Path(self.tmp.name)
        import_pack(Path("examples/content/topik_i_mini_pack.json"), root / "library")
        data = vp.dashboard(root, root / "library", include_words=True)
        self.assertTrue(data["words"])
        self.assertTrue(all(r["groups"] for r in data["words"]))
        self.assertEqual(len(data["plan"]), data["total"])
