import random
import unittest

from topik_sim.colors import COLOR_LIST
from topik_sim.numbers import native_counter
from topik_sim.vocab_focus import generate


class FocusPracticeTests(unittest.TestCase):
    def test_contract_and_reproducibility(self):
        for kind in ("numbers", "counters", "colors"):
            with self.subTest(kind=kind):
                rows = generate(kind, 60, random.Random(42))
                self.assertEqual(rows, generate(kind, 60, random.Random(42)))
                self.assertEqual(len(rows), 60)
                for item in rows:
                    self.assertEqual(len(item["options"]), 4)
                    self.assertEqual(len(set(item["options"])), 4)
                    self.assertNotRegex(item["prompt"], "[一-鿿a-zA-Z]")
                    self.assertRegex(item["zh"], "[一-鿿]")
                    self.assertRegex(item["tip"], "[一-鿿]")
                    self.assertIsInstance(item["ko"], str)

    def test_numbers_balance_contexts(self):
        rows = generate("numbers", 5, random.Random(1))
        for token in ("한자어", "고유어", "원", "월", ":"):
            self.assertEqual(sum(token in row["prompt"] for row in rows), 1)

    def test_visual_counts(self):
        visual = [r for r in generate("counters", 30, random.Random(2)) if "objects" in r]
        self.assertGreaterEqual(len(visual), 10)
        for row in visual:
            n = row["objects"]["count"]
            self.assertTrue(1 <= n <= 10)
            self.assertEqual(row["options"][0], f'{native_counter(n)} {row["ko"]}')

    def test_color_targets(self):
        colors = {c["hex"]: c for c in COLOR_LIST}
        rows = generate("colors", 30, random.Random(3))
        chips = [r for r in rows if "swatch" in r]
        self.assertGreaterEqual(len(chips), 15)
        for row in chips:
            color = colors[row["swatch"]]
            self.assertIn(row["options"][0], [color["ko"], color.get("modifier")])

    def test_invalid_settings(self):
        for args in (("unknown", 5), ("numbers", 0), ("colors", 61), ("counters", True)):
            with self.assertRaises(ValueError):
                generate(*args, random.Random(1))
