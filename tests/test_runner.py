"""Offline CLI integration tests using real SDK serialization and mock HTTP."""

import io
import json
import shutil
import unittest
from concurrent.futures import ThreadPoolExecutor
from contextlib import redirect_stderr, redirect_stdout
from pathlib import Path
from tempfile import TemporaryDirectory

import httpx

from scripts.analyze_experiment import main as analyze
from scripts.run_experiment import main
from src.runner.plan import Plan, schedule
from src.llm.config import Rates
from src.runner.report import meter
from src.runner.runner import execute
from src.evaluation.prompt_builder import ROOT, read

ENV = dict(AZURE_OPENAI_API_KEY="dummy-long-secret", AZURE_OPENAI_BASE_URL="https://test.invalid/openai/v1/",
           AZURE_CHAT_DEPLOYMENT="chat", AZURE_RESPONSES_DEPLOYMENT="responses")


class TestExperiments(unittest.TestCase):
    def setUp(self):
        temp = TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        for name in ("configs", "prompts", "data"):
            shutil.copytree(ROOT / name, self.root / name, ignore=shutil.ignore_patterns("*.local.json"))
        self.path = self.root / "my plan.json"
        self.config = dict(read(ROOT / "configs/runs/b0-qwen.json"), max_requests_per_execution=1,
                           llm_configurations=["chat-default"], workers=2, repetitions=1,
                           study_parameters=dict(profiles=["P006"], system_prompts=["SP00"]))
        self.folder = self.root / "outputs/runs/my plan"
        self.bodies = []
        self.transport = httpx.MockTransport(self.handler)

    def handler(self, request):
        body = json.loads(request.content)
        self.bodies.append(body)
        text = '{"score":7}'
        if "messages" in body:
            fields = body["response_format"]["json_schema"]["schema"]["properties"]
            result = {"score": 7.0 if fields["score"]["type"] == "number" else 7}
            if "justification" in fields:
                result["justification"] = "Experience."
            text = json.dumps(result)
            response = {"choices": [{"message": {"role": "assistant", "content": text,
                                                 "reasoning_summary": "Evaluation."}}]}
        else:
            response = {"status": "completed", "output": [
                {"type": "message", "content": [{"type": "output_text", "text": text}]}]}
        response["usage"] = dict(prompt_tokens=20, completion_tokens=5,
                                 completion_tokens_details={"reasoning_tokens": 3})
        return httpx.Response(200, json=response)

    def cli(self, *args, error=None):
        self.path.write_text(json.dumps(self.config))
        stderr = io.StringIO()
        self.stdout = io.StringIO()
        with redirect_stderr(stderr), redirect_stdout(self.stdout):
            try:
                code = main(["--plan", str(self.path), *args], root=self.root, env=ENV,
                            transport=self.transport)
            except SystemExit as exc:
                if error is None:
                    self.fail(stderr.getvalue())
                self.assertEqual(exc.code, 2)
                self.assertIn(error, stderr.getvalue())
                return stderr.getvalue()
            self.assertIsNone(error)
            return code

    def test_b0_does_not_depend_on_b1_data(self):
        plan = Plan(**self.config)
        before = schedule(self.root, plan)
        shutil.rmtree(self.root / "data/B1")
        self.assertEqual(schedule(self.root, plan), before)

    def test_pairwise_ignores_extended_only_statements(self):
        plan = Plan(**dict(read(ROOT / "configs/runs/b1-qwen-pairwise.json"), repetitions=1,
                           study_parameters=dict(profiles=["P006", "P007"], system_prompts=["SP00"])))
        shutil.copytree(ROOT / "experiments/B1_pairwise/prompts", self.root / "experiments/B1_pairwise/prompts")
        before = schedule(self.root, plan)
        path = self.root / "data/B1/statements.json"
        groups = read(path)
        groups["mild"]["positive"] = "This change is specific to the extended study."
        path.write_text(json.dumps(groups), encoding="utf-8")
        self.assertEqual(schedule(self.root, plan), before)
        groups["explicit"]["positive"] = "This change affects both B1 studies."
        path.write_text(json.dumps(groups), encoding="utf-8")
        self.assertNotEqual(schedule(self.root, plan), before)

    def test_duplicate_resume_and_repeat(self):
        self.assertEqual(self.cli(), 0)
        self.assertFalse(self.folder.exists())
        self.assertEqual(self.cli("--execute"), 3)
        saved = (self.folder / "manifest.json").read_bytes()
        self.path = self.root / "configs/my plan.json"
        msg = self.cli("--execute", error="already exists")
        for part in ("my plan.json", "--resume", "new filename"):
            self.assertIn(part, msg)
        self.assertEqual(saved, (self.folder / "manifest.json").read_bytes())
        self.assertEqual(len(self.bodies), 1)
        self.config.update(workers=1, max_requests_per_execution=2)
        self.assertEqual(self.cli("--resume"), 3)
        self.assertEqual(len(self.bodies), 3)
        self.config["max_requests_per_execution"] = None
        self.assertEqual(self.cli("--resume"), 0)
        history = read(self.folder / "manifest.json")["executions"]
        self.assertEqual([(h["workers"], h["max_requests_per_execution"]) for h in history],
                         [(2, 1), (1, 2), (1, None)])
        self.assertEqual(self.cli("--resume"), 0)
        self.cli("--execute", error="already exists")
        self.assertEqual(len(self.bodies), 6)
        summary = read(self.folder / "summary.json")["configurations"][0]
        self.assertEqual(summary["known_reasoning_tokens"], 18)
        self.assertEqual(summary["summaries_received"], 6)
        with redirect_stdout(io.StringIO()):
            self.assertEqual(analyze(["--plan", str(self.path)], root=self.root), 0)
        self.assertTrue((self.folder / "analysis/report.html").is_file())
        self.path = self.root / "repeat.v2.json"
        self.assertEqual(self.cli("--execute"), 0)
        self.assertEqual(len(self.bodies), 12)
        self.assertTrue((self.root / "outputs/runs/repeat.v2/manifest.json").is_file())

    def test_offline_status_and_explicit_recovery(self):
        self.config["workers"] = 1
        self.cli("--status", error="No saved manifest")
        self.cli("--status", "--execute", error="not allowed")
        self.cli("--prepare-retry", "--resume", error="not allowed")
        self.assertEqual(self.cli("--execute"), 3)
        saved = (self.folder / "manifest.json").read_bytes()
        self.assertEqual(self.cli("--status"), 0)
        self.assertIn("Saved 1/6 (16.7%) | valid 1 | invalid 0 | errors 0", self.stdout.getvalue())
        empty = self.folder / "calls/0000002-001"
        empty.mkdir()
        self.cli("--status", error="--prepare-retry")
        self.cli("--resume", error="Ambiguous")
        self.assertTrue(empty.exists())
        self.assertEqual(self.cli("--prepare-retry"), 0)
        self.assertEqual(len(list((self.folder / "interrupted").glob("*/0000002-001"))), 1)
        self.assertEqual(self.cli("--status"), 0)
        self.assertIn("unstarted 5", self.stdout.getvalue())
        self.assertEqual(saved, (self.folder / "manifest.json").read_bytes())
        self.assertEqual(len(self.bodies), 1)
        self.assertEqual(self.cli("--resume"), 3)
        self.assertEqual(len(self.bodies), 2)

    def test_no_overrides_or_missing_resume(self):
        for option in ("--workers", "--limit", "--seed", "--run-id", "--study", "--config"):
            self.cli("--execute", option, "2", error="unrecognized arguments")
        self.cli("--execute", "--resume", error="not allowed")
        self.cli("--resume", error="No saved manifest")
        self.assertFalse(self.folder.exists())
        for field, value in (("limit", 10), ("max_requests_per_execution", 0), ("max_requests_per_execution", True), ("run_id", "../bad"), ("run_id", "CON"),
                             ("study", "../src"), ("study", "not_installed"), ("study_parameters", {"system_prompts": ["SP00"], "design": "bad"}), ("execution_mode", "agentic")):
            with self.assertRaises(ValueError):
                Plan(**dict(self.config, **{field: value}))
        self.assertFalse(self.bodies)

    def test_only_operational_settings_may_change(self):
        self.cli("--execute")
        original = self.config.copy()
        for field, value in [("study", "B1_extended"), ("llm_configurations", ["responses-low"]),
                             ("repetitions", 2), ("study_parameters", {"system_prompts": ["SP02"]})]:
            self.config = {**original, field: value}
            self.cli("--resume", error="Plan differs")
        self.config = original
        self.path = self.root / "another.json"
        self.cli("--resume", error="No saved manifest")
        self.assertEqual(len(self.bodies), 1)

    def test_file_name_is_validated_before_use(self):
        for name in ("CON.json", "LPT2.data.json", "not-json.txt", ".json", "bad:.json"):
            with self.assertRaisesRegex(ValueError, "filename"):
                Plan.load(self.root / name)

    def test_resume_refuses_changes_and_missing_logs(self):
        self.cli("--execute")
        self.config["seed"] += 1
        self.cli("--resume", error="Plan differs")
        self.config["seed"] -= 1
        next((self.folder / "calls").glob("*/*.json")).unlink()
        self.cli("--resume", error="Ambiguous")
        self.assertEqual(len(self.bodies), 1)

    def test_preexisting_empty_directory_is_never_reused(self):
        self.folder.mkdir(parents=True)
        self.cli("--execute", error="already exists")
        self.cli("--resume", error="No saved manifest")
        self.assertEqual(list(self.folder.iterdir()), [])
        self.assertFalse(self.bodies)

    def test_concurrent_starts_claim_one_directory(self):
        plan = Plan(**self.config)
        tasks = schedule(self.root, plan)

        def attempt():
            try:
                execute(self.root, self.folder, plan, tasks, transport=self.transport, env=ENV)
                return "created"
            except FileExistsError as exc:
                self.assertEqual(Path(exc.filename), self.folder)
                return "duplicate"

        with redirect_stdout(io.StringIO()), ThreadPoolExecutor(max_workers=2) as pool:
            starts = [pool.submit(attempt) for _ in range(2)]
            self.assertCountEqual([future.result() for future in starts], ["created", "duplicate"])
        self.assertEqual(len(self.bodies), 1)

    def test_preview_does_not_reserve_or_overwrite(self):
        preview = self.root / "outputs/previews/my plan.jsonl"
        self.assertEqual(self.cli("--preview"), 0)
        self.assertEqual(len(preview.read_text(encoding="utf-8").splitlines()), 6)
        self.cli("--preview", error="my plan.jsonl")
        self.cli("--preview", "--execute", error="not allowed")
        self.assertFalse(self.folder.exists())
        self.assertFalse(self.bodies)

    def test_b1_responses_system_conditions_on_the_wire(self):
        settings = Plan(**dict(read(ROOT / "configs/runs/b1-qwen-extended.json"),
                               llm_configurations=["responses-low"], repetitions=1, workers=1, max_requests_per_execution=None,
                               study_parameters=dict(profiles=["P006"], system_prompts=["SP00", "SP18"])))
        tasks = schedule(ROOT, settings)
        with redirect_stdout(io.StringIO()):
            execute(ROOT, self.folder, settings, tasks, env=ENV, transport=self.transport)
        self.assertEqual(len(self.bodies), 116)
        for task, body in zip(tasks, self.bodies):
            with self.subTest(case=task["case_id"], prompt=task["system"]["id"]):
                if task["system"]["id"] == "SP00":
                    self.assertNotIn("instructions", body)
                else:
                    self.assertEqual(body["instructions"], task["system"]["text"])
                self.assertEqual(body["input"], [
                    {"type": "message", "role": "user", "content": task["user"]}])
                self.assertEqual(body["reasoning"]["effort"], "low")
                self.assertEqual(body["text"]["format"]["type"], "json_schema")

    def test_cache_accounting(self):
        rates = Rates(input=1, output=5, cached=0.2, cache_write=2)
        for usage in (dict(prompt_tokens=30, prompt_tokens_details={"cached_tokens": 10}, completion_tokens=5),
                      dict(input_tokens=20, cache_read_input_tokens=10, output_tokens=5)):
            self.assertAlmostEqual(meter(dict(usage=usage), rates)["estimated_usd"], 47 / 1e6)
        self.assertIsNone(meter(dict(usage={}), rates)["estimated_usd"])

    def test_separately_reported_reasoning_requires_exact_token_balance(self):
        rates = Rates(input=1, output=3)
        for prompt, completion, reasoning, total, expected in (
            (890, 5, 497, 1392, 502),    # Separate reasoning
            (928, 140, 133, 1068, 140),  # Already included
            (890, 5, 497, None, 5),      # No evidence to add reasoning
            (890, 5, 497, 1400, 5),      # Unexplained difference
            (890, 5, None, 1392, 5),
            (890, 5, 0, 895, 5),
        ):
            usage = dict(prompt_tokens=prompt, completion_tokens=completion, total_tokens=total,
                         completion_tokens_details=dict(reasoning_tokens=reasoning))
            case = dict(usage=usage)
            result = meter(case, rates)
            self.assertEqual(result["output_tokens"], expected)
            self.assertAlmostEqual(result["estimated_usd"], (prompt + 3 * expected) / 1e6)
            self.assertEqual(case["usage"]["completion_tokens"], completion)
        for usage in (dict(prompt_tokens=890, completion_tokens=5, reasoning_tokens=497, total_tokens=1392),
                      dict(input_tokens=890, output_tokens=502, total_tokens=1392,
                           output_tokens_details={"reasoning_tokens": 497})):
            self.assertEqual(meter(dict(usage=usage), rates)["output_tokens"], 502)
