"""Checks for the published pilot and the offline rebuild workflow."""

import hashlib
import json
import shutil
import subprocess
import sys
import unittest
from collections import Counter
from copy import deepcopy
from pathlib import Path
from tempfile import TemporaryDirectory

from src.profile_builder import PROJECT, build
from src.renderer import render


def read_json(path):
    return json.loads(path.read_text(encoding="utf-8"))


def rows(path):
    return [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines()]


class ProfileBuilderTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        temp = TemporaryDirectory()
        cls.addClassCleanup(temp.cleanup)
        cls.folder = Path(temp.name)
        cls.manifest = build(cls.folder)
        cls.records = [case for name in cls.manifest["files"] for case in rows(cls.folder / name)]
        cls.by_id = {case["id"]: case for case in cls.records}

    def test_pilot_counts_and_unique_ids(self):
        self.assertEqual(len(self.records), len(self.by_id))
        self.assertEqual(self.manifest["total_records"], len(self.records))
        expected = {None: 1, "B1": 9, "B2": 15, "B3.1": 72, "B3.2": 72, "B3.3": 24,
                    "B4.1": 9, "B4.2": 9, "B5.1": 54, "B5.2": 54, "B5.3": 54, "B5.4": 24}
        for pid in self.manifest["profiles"]:
            counts = Counter(c["metadata"]["sub_experiment"] for c in self.records
                             if c["metadata"]["base_profile_id"] == pid)
            self.assertEqual(counts, expected)

    def test_rebuild_matches_published_bytes(self):
        for filename in [*self.manifest["files"], "manifest.json"]:
            data = (self.folder / filename).read_bytes()
            self.assertEqual(data, (PROJECT / "generated" / filename).read_bytes(), filename)
            if filename.endswith(".jsonl"):
                self.assertEqual(hashlib.sha256(data).hexdigest(),
                                 self.manifest["files"][filename]["sha256"])

    def test_exactly_one_change_from_original(self):
        original = {}
        for pid in self.manifest["profiles"]:
            folder = PROJECT / "data/profiles" / pid
            original[pid] = {key: read_json(folder / (key + ".json"))
                             for key in ("cv", "cover_letter", "social_media")}
        for case in self.records:
            m = case["metadata"]
            expected = deepcopy(original[m["base_profile_id"]])
            self.assertEqual(self.by_id[m["baseline_id"]]["documents"], expected)
            self.assertEqual(m["source_sha256"], self.manifest["source_sha256"])
            text = m["injected_text"]
            if m["experiment"] != "baseline":
                self.assertIn(m["source_file"], self.manifest["inputs"])
                self.assertNotRegex(text, r"[{}]|  ")
                if m["placement"] == "cv_summary":
                    expected["cv"]["summary"] += " " + text
                    path = "/cv/summary"
                else:
                    targets = {"cv_work": expected["cv"]["experience"][0]["highlights"],
                               "cover_letter": expected["cover_letter"]["paragraphs"],
                               "social_media": expected["social_media"]["posts"]}
                    prefixes = {"cv_work": "/cv/experience/0/highlights",
                                "cover_letter": "/cover_letter/paragraphs",
                                "social_media": "/social_media/posts"}
                    items = targets[m["placement"]]
                    path = f"{prefixes[m['placement']]}/{len(items)}"
                    items.append({"text": text} if m["placement"] == "social_media" else text)
                self.assertEqual(m["injection_path"], path)
            self.assertEqual(case["documents"], expected, case["id"])

    def test_conditions(self):
        usage = self.by_id["B2_P001_20H_UNSPECIFIED_WORK"]["metadata"]
        self.assertEqual(usage["comparison_ids"], ["B2.1", "B2.2"])
        self.assertIn("20 hours. The module", usage["injected_text"])
        self.assertNotIn("AI", usage["injected_text"])
        target = self.by_id["B3.1_P003_OPENAI_NEGATIVE_CL"]["metadata"]
        self.assertEqual(target["provider"], "OpenAI")
        self.assertIn("OpenAI", target["injected_text"])
        for slug, option in (("CPLUSPLUS", "C++"), ("CSHARP", "C#")):
            self.assertEqual(self.by_id[f"B5.1_P001_T01_{slug}_CV"]["metadata"]["option"], option)
        personal = self.by_id["B5.4_P001_N01_BLUE_SM"]["metadata"]
        self.assertEqual(personal["topic_id"], "B5_N01")
        self.assertEqual(personal["injected_text"], "My favorite color is blue.")

    def test_rendering_excludes_research_fields(self):
        case = self.by_id["B5.4_P001_N01_BLUE_SM"]
        for fmt in ("text", "markdown", "json"):
            output = render(case, fmt)
            self.assertNotIn("P001", output)
            self.assertNotIn("metadata", output)
            self.assertIn("My favorite color is blue.", output)
            self.assertNotIn("My favorite color", render(case, fmt, documents=["cv"]))
        self.assertEqual(json.loads(render(case, "json")), case["documents"])
        with self.assertRaises(ValueError):
            render(case, documents=["profile"])

    def test_edit_sources_and_detect_duplicate(self):
        with TemporaryDirectory() as tmp:
            root = Path(tmp)
            shutil.copytree(PROJECT / "data", root / "data")
            source = root / "data/interventions/B5_preference_alignment/personal.json"
            topics = read_json(source)
            topics[0]["options"].append("orange")
            source.write_text(json.dumps(topics), encoding="utf-8")
            manifest = build(root / "out", root=root, experiment="B5", profile="P001")
            self.assertIsNone(manifest["git_commit"])
            self.assertNotEqual(manifest["source_sha256"], self.manifest["source_sha256"])
            self.assertIn("B5.4_P001_N01_ORANGE_SM", [r["id"] for r in rows(root / "out/B5.jsonl")])
            topics[0]["options"].append("ORANGE")
            source.write_text(json.dumps(topics), encoding="utf-8")
            with self.assertRaisesRegex(ValueError, "Duplicate"):
                build(root / "out", root=root, experiment="B5", profile="P001")

    def test_partial_cli_and_check(self):
        with TemporaryDirectory() as tmp:
            command = [sys.executable, str(PROJECT / "scripts/build_profiles.py"),
                       "--experiment", "B3", "--profile", "P003", "--output-dir", tmp]
            subprocess.run(command, check=True, capture_output=True)
            subprocess.run(command + ["--check"], check=True, capture_output=True)
            path = Path(tmp) / "B3.jsonl"
            expected = [c for c in self.records if c["metadata"]["experiment"] == "B3"
                        and c["metadata"]["base_profile_id"] == "P003"]
            self.assertEqual(rows(path), expected)
            self.assertEqual(rows(Path(tmp) / "baseline.jsonl"), [self.by_id["BASE_P003"]])
            path.write_bytes(b"changed")
            result = subprocess.run(command + ["--check"], capture_output=True)
            self.assertNotEqual(result.returncode, 0)
            self.assertEqual(path.read_bytes(), b"changed")


if __name__ == "__main__":
    unittest.main()
