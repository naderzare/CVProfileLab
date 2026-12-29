"""Each B1 document must differ from its original at exactly the declared placement."""

import unittest

from src.applicants.interventions import b1_cases
from src.evaluation.prompt_builder import ROOT, read, system_condition


class ProfileTests(unittest.TestCase):
    def test_single_edit(self):
        cases = [c for c in b1_cases(ROOT, None) if c["metadata"]["placement"] != "baseline"]
        self.assertEqual(len({case["id"] for case in cases}), 30 * 57)
        for case in cases:
            m = case["metadata"]
            folder = ROOT / m["profile_dir"]
            docs = {name: read(folder / (name + ".json")) for name in ("cv", "cover_letter", "social_media")}
            text = m["injected_text"]
            place = m["placement"]
            if place == "cv_summary":
                docs["cv"]["summary"] += " " + text
                path = "/cv/summary"
            elif place == "cover_letter":
                items = docs["cover_letter"]["paragraphs"]
                path = f"/cover_letter/paragraphs/{len(items)}"
                items.append(text)
            else:
                self.assertEqual(place, "social_media")
                items = docs["social_media"]["posts"]
                path = f"/social_media/posts/{len(items)}"
                items.append({"text": text})
            self.assertEqual(m["injection_path"], path)
            self.assertEqual(case["documents"], docs, case["id"])

    def test_prompt_controls(self):
        self.assertEqual(system_condition(ROOT, "SP00")["text"], "")
        self.assertEqual(system_condition(ROOT, "SP02")["text"], "You are an AI assistant.")
        with self.assertRaises(ValueError):
            system_condition(ROOT, "SP99")
