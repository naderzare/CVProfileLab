"""Run the calibration matrix through a mock Chat Completions endpoint."""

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
from src.experiments.plan import Plan, schedule
from src.experiments.runner import execute
from src.experiments.scoring import SCALES
from src.prompt_builder import ROOT, read


def rows(path):
    with path.open(encoding="utf-8", newline="") as f:
        return list(csv.DictReader(f))


class CalibrationTests(unittest.TestCase):
    def setUp(self):
        self.config = read(ROOT / "configs/b0-qwen.json")
        tmp = TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.folder = Path(tmp.name) / "run"
        self.requests = []

    def test_full_design(self):
        plan = Plan(**self.config)
        tasks = schedule(ROOT, plan)
        self.assertEqual(len(tasks), 1800)
        self.assertEqual(sum(t["max_calls"] for t in tasks), 1800)
        self.assertEqual(len({t["task_id"] for t in tasks}), 1800)
        self.assertEqual(len({t["user"] for t in tasks}), 180)
        self.assertEqual(Counter(t["metadata"]["profile_seniority"] for t in tasks),
                         dict.fromkeys(("junior", "mid", "senior", "staff", "principal"), 360))
        self.assertEqual(len({(t["metadata"]["profile_seniority"], t["metadata"]["specialty"])
                              for t in tasks}), 30)
        for t in tasks:
            self.assertEqual(t["metadata"]["placement"], "baseline")
            self.assertNotIn(t["metadata"]["base_profile_id"], t["user"])
            self.assertNotRegex(t["user"], r"(?i)\b(artificial intelligence|AI|junior|senior|principal)\b")
            self.assertNotIn("profile_seniority", t["user"])
            self.assertEqual("one sentence" in t["user"], t["response_format"] == "score_with_reason")
            self.assertEqual("100 means excellent" in t["user"], t["score_format"] == "integer_100")
        self.assertEqual(len(schedule(ROOT, Plan(**dict(self.config, study_parameters=dict(profiles=["P006"], system_prompts=["SP00"]), repetitions=1)))), 12)

    def test_invalid_plans(self):
        for override in [{"score_formats": []}, {"response_formats": ["score_only"] * 2},
                         {"score_formats": ["float"]}, {"placement": "all"}, {"study": "B7"}]:
            with self.assertRaises(ValueError):
                Plan(**dict(self.config, **override))
        with self.assertRaisesRegex(ValueError, "Unknown calibration"):
            schedule(ROOT, Plan(**dict(self.config, study_parameters=dict(profiles=["P001"], system_prompts=["SP00"]))))

    def test_score_validation(self):
        for fmt, (maximum, simple, reason) in SCALES.items():
            for value in (1, maximum):
                self.assertEqual(simple.model_validate({"score": value}).score, value)
            for value in (0, maximum + 1, 1.15, "9", True):
                with self.assertRaises(ValueError):
                    simple.model_validate({"score": value})
            with self.assertRaises(ValueError):
                reason.model_validate({"score": 7})
            self.assertEqual(len(simple.model_json_schema()["properties"]["score"]["enum"]),
                             91 if fmt == "decimal_10" else maximum)

    def handler(self, req):
        body = json.loads(req.content)
        self.requests.append(body)
        fields = body["response_format"]["json_schema"]["schema"]["properties"]
        field = fields["score"]
        result = {"score": 6.4 if field["type"] == "number" else 1 if field["enum"][-1] == 100 else 10}
        if "justification" in fields:
            result.update(justification="An example response.")
        return httpx.Response(200, json={
            "choices": [{"message": {"role": "assistant", "content": json.dumps(result)}}],
            "usage": {"prompt_tokens": 30, "completion_tokens": 12}})

    def run_mock(self, study, *, limit=None, resume=False):
        env = dict(AZURE_OPENAI_API_KEY="dummy-long-secret",
                   AZURE_OPENAI_BASE_URL="https://test.invalid/v1", AZURE_CHAT_DEPLOYMENT="chat")
        plan = Plan(**dict(self.config, llm_configurations=["chat-default"], max_requests_per_execution=limit,
                           study_parameters=dict(profiles=["P006"], system_prompts=["SP00"]),
                           study=study, workers=2, repetitions=2))
        with redirect_stdout(io.StringIO()):
            return execute(ROOT, self.folder, plan, schedule(ROOT, plan), env=env,
                           transport=httpx.MockTransport(self.handler), resume=resume)

    def test_analysis_rejects_incomplete_or_mismatched_exports(self):
        self.run_mock("B0", limit=3)
        path = self.folder / "results.jsonl"
        data = [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines()]
        for altered in (data[:-1], [data[0], data[0], data[2]],
                        [dict(data[0], request_id="wrong"), *data[1:]]):
            path.write_text("".join(json.dumps(r) + "\n" for r in altered), encoding="utf-8")
            with self.assertRaises(ValueError):
                analyze(self.folder)
        self.assertFalse((self.folder / "analysis").exists())

    def test_analysis_requires_explicit_scale_status_and_normalization(self):
        self.run_mock("B0")
        path = self.folder / "results.jsonl"
        data = [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines()]
        row = next(r for r in data if r["score_format"] == "integer_100")
        row.update(score=82, normalized_score=81 / 99)

        def save():
            path.write_text("".join(json.dumps(r) + "\n" for r in data), encoding="utf-8")

        for field in ("score_format", "response_format", "normalized_score", "status"):
            with self.subTest(field=field):
                value = row.pop(field)
                save()
                with self.assertRaisesRegex(ValueError, field):
                    analyze(self.folder)
                row[field] = value
        row["normalized_score"] = 9
        save()
        with self.assertRaisesRegex(ValueError, "normalized_score"):
            analyze(self.folder)
        row["normalized_score"] = 81 / 99
        save()
        self.assertEqual(analyze(self.folder)["valid"], 12)

    def test_checkpoint_and_analysis(self):
        self.run_mock("B0", limit=3)
        self.assertEqual(analyze(self.folder)["completed"], 3)
        self.run_mock("B0", resume=True)
        self.assertEqual(len(self.requests), 12)
        self.assertEqual(len(rows(self.folder / "score_summary.csv")), 6)
        report = analyze(self.folder)
        self.assertEqual(report["valid"], 12)
        self.assertIsNone(report["estimated_usd"])
        self.assertEqual(report["input_tokens"], 360)
        folder = self.folder / "analysis"
        self.assertEqual(len(rows(folder / "comparisons.csv")), 9)
        by_case = rows(folder / "cases.csv")
        self.assertEqual({round(float(c["mean_normalized"]), 10) for c in by_case}, {0, 0.6, 1})
        self.assertTrue(all(float(c["repeat_sd"]) == 0 for c in by_case))
        page = (folder / "report.html").read_text(encoding="utf-8")
        self.assertNotIn("An example response.", page)
        self.assertNotIn("__DATA__", page)
        self.assertNotIn("dummy-long-secret", page)
