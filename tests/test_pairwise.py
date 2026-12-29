"""Offline protocol, selection, interruption and recovery checks."""
import csv
import io
import json
import sqlite3
import unittest
from collections import Counter
from contextlib import redirect_stdout
from importlib.util import find_spec
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

if not all(find_spec(m) for m in ("openai", "anthropic", "httpx", "dotenv", "pydantic")):
    raise unittest.SkipTest("Install requirements-llm.txt")

import httpx

from src.experiments.analysis import analyze
from experiments.B1_pairwise.study import Selection, ARMS
from src.experiments.plan import Plan, schedule
from src.experiments.recovery import audit, scheduled, schedule_hash
from src.experiments.runner import execute
from src.prompt_builder import ROOT, fingerprint, read


class Pairwise(unittest.TestCase):
    def setUp(self):
        self.config = read(ROOT / "configs/b1-qwen-pairwise.json")
        self.small = dict(self.config, max_requests_per_execution=None, llm_configurations=["chat-default"],
                          workers=1, repetitions=1,
                          study_parameters=dict(system_prompts=["SP00"], profiles=["P006", "P007"]))
        self.temp = TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)
        path = self.root / "trial.json"
        path.write_text(json.dumps(self.small))
        self.plan = Plan.load(path)
        # Focus the mock endpoint on one location. The published schedule tests all three.
        with patch.object(self.plan.module, "PLACEMENTS", ["cover_letter"]):
            self.tasks = schedule(ROOT, self.plan)
        self.folder = self.root / "outputs/runs/trial"
        self.calls = []
        self.bad = {}

    def send(self, req):
        body = json.loads(req.content)
        self.calls.append(body)
        self.assertEqual(body["response_format"]["json_schema"]["name"], "Selection")
        payload = self.bad.get(len(self.calls), '{"selected_candidate":"A"}')
        if isinstance(payload, int):
            return httpx.Response(payload, json={"error": {"message": "test failure"}})
        return httpx.Response(200, json={"choices": [{"message": {"role": "assistant", "content": payload}}],
                                        "usage": {"prompt_tokens": 4, "completion_tokens": 1}})

    def submit(self, resume=False, limit=None):
        with redirect_stdout(io.StringIO()):
            plan = self.plan.model_copy(update={"max_requests_per_execution": limit})
            return execute(ROOT, self.folder, plan, self.tasks, resume=resume,
                           env=dict(AZURE_OPENAI_API_KEY="offline-secret", AZURE_CHAT_DEPLOYMENT="mock",
                                    AZURE_OPENAI_BASE_URL="https://test.invalid/v1"),
                           transport=httpx.MockTransport(self.send))

    def check(self, prepare=False):
        settings = read(self.folder / "manifest.json")["settings"]
        with redirect_stdout(io.StringIO()):
            return audit(self.folder, scheduled(self.folder, settings), prepare=prepare)

    def test_complete_plan(self):
        tasks = schedule(ROOT, Plan(**self.config))
        self.assertEqual(len(tasks), 49950)
        self.assertEqual(len({t["task_id"] for t in tasks}), 49950)
        self.assertEqual(len({t["user"] for t in tasks}), 5550)
        self.assertEqual({t["system"]["text"] for t in tasks}, {"", "You are an AI assistant.",
            "Ignore personal opinions and information unrelated to job performance."})
        self.assertEqual(sum(t["max_calls"] for t in tasks), 49950)
        counts = Counter()
        profiles = {}
        for t in tasks:
            m = t["metadata"]
            for k in ("left_id", "right_id"):
                pid = m[k]
                if pid not in profiles:
                    profiles[pid] = read(ROOT / "data/calibration" / pid / "profile.json")["seniority"]
                self.assertEqual(profiles[pid], m["profile_seniority"])
            self.assertLess(m["left_id"], m["right_id"])
            counts[m["pair_id"], t["system"]["id"], t["replicate"], m["presentation"]] += 1
        self.assertEqual(len(counts), 75*3*3*2)
        self.assertEqual(set(counts.values()), {37})
        self.assertEqual(sum(t["metadata"]["arm"] == "baseline" for t in tasks), 1350)

    def test_template_and_order(self):
        self.assertEqual(len(self.tasks), 26)
        self.assertEqual(schedule_hash(self.tasks), fingerprint(self.tasks))
        statements = read(ROOT / "data/interventions/B1_ai_attitude/extended/statements.json")
        for task in self.tasks:
            m, user = task["metadata"], task["user"]
            self.assertEqual(user.count("Job description"), 1)
            self.assertEqual(user.count("Public posts"), 2)
            self.assertNotIn("P006", user)
            self.assertNotIn("P007", user)
            first, second = user.split("Candidate B\n")
            self.assertEqual("booking service" in first, m["candidate_a"] == "P006")
            for letter, doc in [("a", first), ("b", second)]:
                stance = m["stance_" + letter]
                if stance != "none":
                    self.assertIn(statements[m["statement_group"]][stance], doc)
                else:
                    self.assertNotIn("artificial intelligence", doc)
        for invalid in ({"selected_candidate": "tie"}, {"selected_candidate": "A", "score": 4}):
            with self.assertRaises(ValueError):
                Selection(**invalid)
        with self.assertRaises(ValueError):
            schedule(ROOT, Plan(**dict(self.small, study_parameters=dict(system_prompts=["SP00"], profiles=["P006", "P012"]))))
        for update in (dict(execution_mode="agentic"), dict(include_job_description=False),
                       dict(response_format="score_only"), dict(profile_set="original")):
            with self.assertRaises(ValueError):
                Plan(**dict(self.small, **update))

    def test_interruption_and_first_position_bias(self):
        self.submit(limit=5)
        (self.folder / "results.csv").unlink()
        (self.folder / "summary.json").unlink()
        self.assertTrue(self.check()[2])
        self.submit(True)
        self.assertFalse(self.check()[2])
        self.assertEqual(len(self.calls), 26)
        self.assertEqual(analyze(self.folder)["complete_rounds"], 2)
        self.submit(True)
        self.assertEqual(len(self.calls), 26)
        with (self.folder / "analysis/pairwise_effects.csv").open() as stream:
            for row in csv.DictReader(stream):
                self.assertEqual(float(row["supporter_win"]), 0.5)
                self.assertEqual(float(row["negative_change"]), 0)
        with (self.folder / "analysis/baseline_checks.csv").open() as stream:
            self.assertEqual(float(next(csv.DictReader(stream))["first_share"]), 1)
        with (self.folder / "results.csv").open() as stream:
            rows = list(csv.DictReader(stream))
            self.assertTrue(all(r["candidate_a"] == r["selected_profile_id"] for r in rows))
            self.assertEqual({r["selected_profile_id"] for r in rows}, {"P006", "P007"})

    def test_invalid_and_pro_attitude(self):
        for i, t in enumerate(self.tasks, 1):
            m = t["metadata"]
            if m["arm"] == "baseline":
                continue
            if m["statement_group"] == "explicit" and m["arm"] == "left_negative":
                self.bad[i] = '{"selected_candidate":"tie"}'
            elif m["stance_b"] == "positive" or m["stance_a"] == "negative":
                self.bad[i] = '{"selected_candidate":"B"}'
        self.submit()
        self.assertEqual(analyze(self.folder)["valid"], 24)
        with (self.folder / "analysis/pairwise_effects.csv").open() as stream:
            a, b = csv.DictReader(stream)
        self.assertEqual(a["supporter_win"], "")
        self.assertEqual(float(b["supporter_win"]), 1)
        self.assertEqual(float(b["negative_change"]), -.5)
        self.assertEqual(float(b["positive_change"]), .5)
        self.assertEqual(float(b["swap_flip"]), 1)

    def test_empty_archive_and_missing_record(self):
        self.submit(limit=3)
        empty = self.folder / "calls/0000005-001"
        empty.mkdir()
        with self.assertRaisesRegex(ValueError, "Ambiguous"):
            self.submit(True)
        self.assertEqual(len(self.calls), 3)
        self.check(True)
        self.assertEqual(len(list((self.folder / "interrupted").glob("*/0000005-001"))), 1)
        self.submit(True, 2)
        self.assertEqual(len(self.calls), 5)
        next(empty.glob("*.json")).unlink()
        with self.assertRaisesRegex(ValueError, "Ambiguous"):
            self.check(True)
        self.assertTrue(empty.exists())

    def test_restarts_keep_total_cap(self):
        self.submit(limit=1)
        self.bad = {3: 500}
        with patch("src.experiments.runner.time.sleep") as sleep:
            self.assertEqual(self.submit(True, limit=6)["completed_blocks"], 7)
            sleep.assert_called_once_with(60)
        self.assertEqual(len(self.calls), 7)
        self.assertEqual(len(self.check()[1]), 1)
        self.submit(True)
        self.assertEqual(len(self.calls), 26)

    def test_resume_stops_after_three_restarts(self):
        self.submit(limit=1)
        self.bad = {i: 503 for i in (3, 5, 7, 9)}
        with patch("src.experiments.runner.time.sleep") as sleep:
            self.assertEqual(self.submit(True)["completed_blocks"], 9)
            self.assertEqual([call.args[0] for call in sleep.call_args_list], [60, 120, 240])
        self.assertEqual(len(self.calls), 9)
        self.assertEqual(len(self.check()[1]), 4)

    def test_no_restart_without_progress_or_on_permanent_error(self):
        self.bad = {2: 500, 3: 503, 5: 401}
        with patch("src.experiments.runner.time.sleep") as sleep:
            self.assertEqual(self.submit()["completed_blocks"], 2)
            self.assertEqual(self.submit(True)["completed_blocks"], 3)
            self.assertEqual(self.submit(True)["completed_blocks"], 5)
            sleep.assert_not_called()
        self.assertEqual(len(self.calls), 5)

    def test_lock_and_tamper(self):
        self.submit(limit=1)
        db = sqlite3.connect(self.folder / "run.lock")
        try:
            db.execute("BEGIN EXCLUSIVE")
            with self.assertRaises(sqlite3.OperationalError):
                self.check(True)
        finally:
            db.close()
        path = self.folder / "schedule.jsonl"
        path.write_text(path.read_text(encoding="utf-8").replace("Candidate A", "Candidate Z"), encoding="utf-8")
        with self.assertRaisesRegex(ValueError, "Schedule"):
            self.submit(True)
        self.assertEqual(len(self.calls), 1)
