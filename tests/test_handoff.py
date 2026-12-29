"""Keep checked-in guidance tied to the actual plan and command interfaces."""

import re
import shlex
import unittest

from src.runner.plan import MUTABLE_ON_RESUME, Plan
from src.llm.config import load_catalog
from src.evaluation.prompt_builder import ROOT


class HandoffTests(unittest.TestCase):
    def test_plan_docs_and_catalogue(self):
        guide = (ROOT / "docs/running-experiments.md").read_text(encoding="utf-8")
        fields = dict(re.findall(r"^\| `(\w+)` \| [^|]+ \| (Yes|No) \|$", guide, re.M))
        self.assertEqual(set(fields), set(Plan.model_fields))
        self.assertEqual({k for k, v in fields.items() if v == "Yes"}, MUTABLE_ON_RESUME)
        catalog = load_catalog(ROOT)
        for path in (ROOT / "configs/runs").rglob("*.json"):
            if path.name.endswith(".local.json"):
                continue
            plan = Plan.load(path)
            self.assertFalse(set(plan.llm_configurations) - catalog.keys(), path.name)
            method = ROOT / "docs/experiments" / f"{plan.study}.md"
            self.assertIn("## What to edit", method.read_text(encoding="utf-8"))
            for index in ("README.md", "docs/README.md", "AGENTS.md"):
                self.assertIn(f"experiments/{plan.study}.md", (ROOT / index).read_text(encoding="utf-8"))

    def test_handoff_links_and_examples(self):
        docs = [ROOT / name for name in ("AGENTS.md", "README.md", "CONTRIBUTING.md")]
        docs.extend((ROOT / "docs").rglob("*.md"))
        docs.extend((ROOT / ".agents/skills").glob("*/SKILL.md"))
        for doc in docs:
            text = doc.read_text(encoding="utf-8")
            for target in re.findall(r"\]\(([^)]+)\)", text):
                if not target.startswith(("https://", "http://", "#")):
                    self.assertTrue((doc.parent / target.split("#")[0]).exists(), (doc, target))
            for line in re.findall(r"^python scripts/run_experiment\.py (.+)$", text, re.M):
                args = shlex.split(line)
                if args == ["--help"]:
                    continue
                self.assertEqual(args[0], "--plan", doc)
                self.assertTrue((ROOT / args[1]).is_file(), (doc, args))
                self.assertIn(args[2:], [[], ["--resume"], ["--execute"], ["--preview"],
                                         ["--status"], ["--prepare-retry"]], doc)
