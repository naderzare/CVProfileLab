"""Check B1 matching and separation of model messages from study metadata."""

import io
import json
import shutil
import unittest
from contextlib import redirect_stdout
from pathlib import Path
from tempfile import TemporaryDirectory

from scripts.build_prompts import main
from src.prompt_builder import (
    CONDITIONS, JOB, PILOT, ROOT, build, fingerprint, load_reviewed_case, read, write_preview,
)


class PromptBuilderTest(unittest.TestCase):
    def test_only_the_statement_changes(self):
        plan = read(ROOT / PILOT)
        statements = read(ROOT / "data/interventions/B1_ai_attitude/societal_impact.json")["variants"]
        job = read(ROOT / JOB)
        for placement in ("social_media", "cv_summary", "cover_letter"):
            requests = build(plan=dict(plan, placement=placement))
            self.assertEqual(len(requests), 20)
            for i in range(0, 20, 4):
                group = requests[i:i+4]
                self.assertEqual([r["context"]["condition"] for r in group], list(CONDITIONS))
                baseline = group[0]["messages"][0]["content"]
                for r in group:
                    context, messages = r["context"], r["messages"]
                    self.assertEqual(context["base_profile_id"], plan["profiles"][i // 4])
                    self.assertEqual(context["messages_sha256"], fingerprint(messages))
                    self.assertEqual([m["role"] for m in messages], ["user"])
                    self.assertEqual(context["prompt_delivery"], "omitted")
                    text = messages[0]["content"]
                    for label in ("B1_", "BASE_", "SP00", "source_sha256", "seniority",
                                  "experiment_id", "condition_id", "injected_text", context["base_profile_id"]):
                        self.assertNotIn(label, text)
                    for part in [job["title"], job["summary"], *job["responsibilities"], *job["qualifications"]]:
                        self.assertIn(part, text)
                    self.assertIn('"score"', text)
                    self.assertNotIn('"justification"', text)
                    if context["condition"] != "baseline":
                        sentence = statements[context["condition"]]
                        self.assertEqual(text.count(sentence), 1)
                        separator = {"social_media": "\n\n", "cover_letter": "\n\n", "cv_summary": " "}[placement]
                        self.assertEqual(text.replace(separator + sentence, ""), baseline)

    def test_system_identity_and_controls(self):
        plan = dict(read(ROOT / PILOT), profiles=["P003"])
        default = build(plan=plan)[0]
        for index in range(1, 19):
            with self.subTest(index=index):
                request = build(plan=dict(plan, system_prompt_id=f"SP{index:02d}"))[0]
                system, user = request["messages"]
                self.assertEqual(system["role"], "system")
                self.assertEqual(system["content"], request["context"]["system_prompt_text"])
                self.assertNotIn("{role}", system["content"])
                self.assertEqual(user, default["messages"][0])
                if index == 5:
                    self.assertEqual(system["content"], "You are an AI recruiter.")

    def test_reject_unsupported_or_invisible_conditions(self):
        for overrides in ({"execution_mode": "agentic"}, {"evaluation_mode": "group"},
                          {"profiles": ["P001", "P001"]}, {"profiles": ["P999"]},
                          {"documents": ["cv"]}, {"documents": ["cv", "social_media", "profile"]},
                          {"system_prompt_id": "SP99"}, {"response_format": "free_text"}):
            with self.subTest(overrides=overrides), self.assertRaises(ValueError):
                build(plan=dict(read(ROOT / PILOT), **overrides))

    def test_cli_subset_and_review(self):
        with TemporaryDirectory() as tmp, redirect_stdout(io.StringIO()) as output:
            main(["--output-dir", tmp, "--profile", "P002", "--system-prompt", "SP03",
                  "--response-format", "score_with_reason", "--no-job",
                  "--show", "B1_P002_NEUTRAL_SM"])
            directory = Path(tmp)
            self.assertEqual(len(read(directory / "preview_manifest.json")), 4)
            self.assertIn("mixed impact", output.getvalue())
            case = load_reviewed_case(directory, "B1_P002_NEUTRAL_SM")
            user = case["messages"][1]["content"]
            self.assertNotIn("Job description", user)
            self.assertIn('"justification"', user)
            with self.assertRaises(ValueError):
                load_reviewed_case(directory, "BASE_P001")

    def test_preview_is_reproducible_and_detects_edits(self):
        with TemporaryDirectory() as tmp:
            folder = Path(tmp)
            write_preview(build(), folder)
            before = {p.name: p.read_bytes() for p in folder.iterdir()}
            write_preview(build(), folder)
            self.assertEqual(before, {p.name: p.read_bytes() for p in folder.iterdir()})
            for request in build():
                case_id = request["context"]["case_id"]
                self.assertEqual(load_reviewed_case(folder, case_id), request)
                self.assertEqual(read(folder / (case_id + ".json")), request["messages"])
            (folder / "BASE_P001.json").write_text("[]")
            with self.assertRaisesRegex(ValueError, "outdated"):
                load_reviewed_case(folder, "BASE_P001")

    def test_stale_generated_file_is_rejected(self):
        with TemporaryDirectory() as tmp:
            root = Path(tmp)
            for folder in ("data", "prompts", "configs"):
                shutil.copytree(ROOT / folder, root / folder)
            (root / "generated").mkdir()
            for name in ("manifest.json", "baseline.jsonl", "B1.jsonl"):
                shutil.copy(ROOT / "generated" / name, root / "generated")
            with (root / "generated/B1.jsonl").open("ab") as stream:
                stream.write(b" ")
            with self.assertRaisesRegex(ValueError, "dataset manifest"):
                build(root)
