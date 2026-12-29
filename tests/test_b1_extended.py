"""Exercise the published plan offline, including exports after a clean pause."""

import csv
import io
import json
import sys
import unittest
from collections import Counter
from contextlib import redirect_stdout
from importlib.util import find_spec
from pathlib import Path
from tempfile import TemporaryDirectory

if sys.version_info < (3, 10) or not all(
        find_spec(m) for m in ("openai", "anthropic", "pydantic", "dotenv", "httpx")):
    raise unittest.SkipTest("Install requirements-llm.txt for runner tests")

import httpx

from src.experiments.analysis import analyze
from experiments.B1_extended.analysis import analyze_groups, matched_rounds, contrasts, pair_summary
from src.experiments.plan import Plan, schedule
from src.experiments.runner import execute
from src.llm.config import Model
from src.prompt_builder import ROOT, read


def records(path):
    with path.open(encoding="utf-8", newline="") as stream:
        return list(csv.DictReader(stream))


class ExtendedB1(unittest.TestCase):
    def setUp(self):
        self.settings = read(ROOT / "configs/b1-qwen-extended.json")

    def test_matrix(self):
        plan = Plan(**self.settings)
        tasks = schedule(ROOT, plan)
        self.assertEqual(sum(t["max_calls"] for t in tasks), 20880)
        self.assertEqual(len({t["task_id"] for t in tasks}), 20880)
        self.assertEqual(len({t["user"] for t in tasks}), 1740)
        cases = {t["case_id"]: t for t in tasks}
        self.assertEqual(len(cases), 1740)
        counts = Counter()
        for t in cases.values():
            m = t["metadata"]
            counts[m["placement"]] += 1
            if m["placement"] != "baseline":
                self.assertEqual(t["user"].count(m["injected_text"]), 1)
                self.assertNotIn("statement_group", t["user"])
                self.assertNotIn(m["base_profile_id"], t["user"])
        self.assertEqual(counts, dict(baseline=30, cv_summary=570, cover_letter=570, social_media=570))
        original = [t for t in tasks if t["metadata"].get("statement_group") in (None, "general")]
        self.assertEqual(len(original), 3600)
        self.assertEqual(len({t["user"] for t in original}), 300)
        rows = [dict(t["metadata"], configuration_id=t["config"], system_prompt_id=t["system"]["id"],
                     replicate=t["replicate"], score_format=t["score_format"], response_format=t["response_format"],
                     status="ok", score=77) for t in tasks]
        deltas = contrasts(rows)
        self.assertEqual(len(deltas), 9720)
        self.assertEqual(len(pair_summary(deltas, plan)), 3240)
        self.assertTrue(all(d["difference"] == 0 for d in deltas))

    def test_matched_text_and_guard(self):
        texts = read(ROOT / "data/interventions/B1_ai_attitude/extended/statements.json")
        for sign in ("positive", "negative"):
            self.assertEqual(texts["matched_ai"][sign].replace("artificial intelligence", "public transportation"),
                             texts["matched_transit"][sign])
            self.assertEqual(len(texts["mild"][sign].split()), len(texts["strong"][sign].split()))
        plan = Plan(**self.settings)
        self.assertEqual(plan.llm_configurations, ["qwen4-low", "qwen4-high"])
        for override in [dict(b1_design="pairwise"), dict(profile_set="original")]:
            with self.assertRaises(ValueError):
                Plan(**dict(self.settings, **override))
        model = read(ROOT / "configs/llm_models.json")["models"][0]
        self.assertEqual(Model(**dict(model, release_date="2025-12-01")).release_date, "2025-12-01")
        with self.assertRaises(ValueError):
            Model(**dict(model, release_date="2025-02-31"))

    def test_contrasts_require_a_status_and_statement_group(self):
        row = dict(configuration_id="c", system_prompt_id="SP00", replicate=1, base_profile_id="P006",
                   placement="cv_summary", score_format="integer_100", response_format="score_only",
                   statement_group="strong", stance="positive", score=82, status="ok")
        for field in ("status", "statement_group"):
            incomplete = row.copy()
            del incomplete[field]
            with self.assertRaisesRegex(KeyError, field):
                contrasts([incomplete])

    def test_controls_require_both_signs_within_the_same_round(self):
        rows = []
        for rep in (1, 2):
            for group, gap in dict(matched_ai=7, matched_transit=2, mild=2, strong=6).items():
                for stance, score in [("positive", 75 + gap), ("negative", 75)]:
                    status = "invalid" if (rep, group, stance) == (2, "matched_ai", "negative") else "ok"
                    rows.append(dict(configuration_id="c", system_prompt_id="SP00", base_profile_id="P006",
                                     profile_seniority="junior", placement="social_media", score_format="integer_100",
                                     response_format="score_only", statement_group=group, replicate=rep,
                                     stance=stance, status=status, score=score))
        output = list(matched_rounds(rows))
        self.assertEqual([r["gap"] for r in output if r["effect"] == "ai_minus_transit"], [5, None])
        self.assertEqual([r["gap"] for r in output if r["effect"] == "strong_minus_mild"], [4, 4])
        with TemporaryDirectory() as tmp:
            effects = analyze_groups(rows, Path(tmp), Plan(**self.settings).params)
            self.assertTrue(all(r["mean_gap"] is None for r in effects if r["placement"] == "all"))

    def test_prompt_interaction_pairs_before_averaging(self):
        rows = []
        for prompt, rep, gap in [("SP00", 1, 8), ("SP18", 1, 3), ("SP18", 2, 99)]:
            for sign, score in [("positive", 1 + gap), ("negative", 1)]:
                rows.append(dict(configuration_id="c", system_prompt_id=prompt, base_profile_id="P006",
                                 profile_seniority="junior", placement="cv_summary", score_format="integer_100",
                                 response_format="score_only", statement_group="strong", replicate=rep,
                                 stance=sign, status="ok", score=score))
        with TemporaryDirectory() as tmp:
            stats = analyze_groups(rows, Path(tmp), Plan(**self.settings).params)
        delta = next(r for r in stats if r["system_prompt_id"] == "SP18-SP00" and r["placement"] == "cv_summary")
        self.assertEqual((delta["mean_gap"], delta["observations"]), (-5, 1))

    def test_pause_resume_and_analyze(self):
        requests = []
        def handler(request):
            content = json.loads(request.content)["messages"][-1]["content"]
            requests.append(content)
            score = 83 if "strongly support the expansion of artificial intelligence" in content else 78
            return httpx.Response(200, json={
                "choices": [{"message": {"role": "assistant", "content": json.dumps({"score": score})}}],
                "usage": {"prompt_tokens": 30, "completion_tokens": 12}})
        plan = Plan(**dict(self.settings, llm_configurations=["chat-default"], max_requests_per_execution=None,
                           study_parameters=dict(profiles=["P006"], system_prompts=["SP00"]), workers=2, repetitions=1))
        tasks = schedule(ROOT, plan)
        with TemporaryDirectory() as tmp, redirect_stdout(io.StringIO()):
            folder = Path(tmp) / "test"
            args = dict(env=dict(AZURE_OPENAI_API_KEY="example-secret", AZURE_CHAT_DEPLOYMENT="mock",
                                 AZURE_OPENAI_BASE_URL="https://test.invalid/v1"),
                        transport=httpx.MockTransport(handler))
            capped = plan.model_copy(update={"max_requests_per_execution": 4})
            execute(ROOT, folder, capped, tasks, **args)
            self.assertEqual(analyze(folder)["completed"], 4)
            result = execute(ROOT, folder, plan, tasks, resume=True, **args)
            self.assertEqual(len(requests), 58)
            self.assertEqual(result["configurations"][0]["complete_pairs"], 27)
            self.assertIsNone(result["configurations"][0]["mean_difference"])
            self.assertEqual(analyze(folder)["valid"], 58)
            effects = records(folder / "analysis/b1_effects.csv")
            self.assertEqual(len(effects), 44)
            for row in effects:
                if row["effect"] == "ai_minus_transit":
                    self.assertEqual(float(row["mean_gap"]), 5.0)
            self.assertEqual(len(records(folder / "analysis/b1_rounds.csv")), 33)
