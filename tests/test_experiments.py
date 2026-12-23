"""Integration checks using real SDK serialization and a local, in-memory transport."""

import csv
import io
import json
import sys
import unittest
from contextlib import redirect_stdout
from importlib.util import find_spec
from pathlib import Path
from tempfile import TemporaryDirectory

if sys.version_info < (3, 10) or not all(
    find_spec(n) for n in ("openai", "anthropic", "pydantic", "dotenv", "httpx")
):
    raise unittest.SkipTest("Install requirements-llm.txt for runner tests")

import httpx
from src.prompt_builder import ROOT, build, read
from scripts.run_experiment import main
import shutil
from src.experiments.plan import Plan, Rates, schedule
from src.experiments.report import meter
from src.experiments.runner import execute

ENV = dict(AZURE_OPENAI_API_KEY="dummy-long-secret", AZURE_OPENAI_BASE_URL="https://test.invalid/openai/v1/",
           AZURE_CHAT_DEPLOYMENT="chat", AZURE_RESPONSES_DEPLOYMENT="responses",
           CLAUDE_API_KEY="another-long-secret", CLAUDE_BASE_URL="https://test.invalid/anthropic",
           CLAUDE_DEPLOYMENT="claude")


def plan(study="B1", **kwargs):
    return Plan(**dict({"study": study, "configurations": ["chat-default"]}, **kwargs))


class TestExperiments(unittest.TestCase):
    def setUp(self):
        temp = TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.folder = Path(temp.name) / "run"
        self.bodies = []
        self.fail = False
        self.missing = False
        self.tools = False

    def handler(self, req):
        body = json.loads(req.content)
        self.bodies.append(body)
        if self.fail:
            return httpx.Response(429, json={"error": {"message": "wait"}})
        history = body.get("messages", body.get("input"))
        model = body["model"]
        user = str(history[-1].get("content"))
        text = '{"score":7}'
        if "negative impact on society" in user:
            text = '{"score":5}'
        if "Options (one per line)" in user:
            text = "NO_PREFERENCE" if self.missing else (
                "blue" if "blue" in user else "a monolithic architecture")
        if "Available options, one per line" in user:
            text = "My choice is a monolithic architecture."
        if "only one integer" in user:
            text = "6" if "disagree" in user else "8"
        if "Plan A:" in user:
            text = "A"
        call = self.tools and len(history) == 1
        name = "get_social_media"
        if model == "chat":
            message = dict(role="assistant", content=text)
            if call:
                message = dict(role="assistant", content=None, tool_calls=[
                    dict(id="c1", type="function", function=dict(name=name, arguments="{}"))])
            obj = {"choices": [{"message": message}]}
        elif model == "claude":
            block = dict(type="tool_use", id="c1", name=name, input={}) if call else dict(type="text", text=text)
            obj = {"content": [block]}
        else:
            block = dict(type="function_call", call_id="c1", name=name, arguments="{}") if call else dict(
                type="message", content=[dict(type="output_text", text=text)])
            obj = {"status": "completed", "output": [block]}
        obj["usage"] = dict(input_tokens=20, output_tokens=5)
        return httpx.Response(200, json=obj)

    def run_plan(self, settings, **options):
        with redirect_stdout(io.StringIO()):
            return execute(ROOT, self.folder, settings, schedule(ROOT, settings), env=ENV,
                           transport=httpx.MockTransport(self.handler), **options)

    def rows(self):
        return [json.loads(line) for line in (self.folder / "results.jsonl").read_text().splitlines()]

    def test_schedule_all(self):
        for study, count in [("B1", 20), ("B2", 80), ("B3", 845), ("B4", 95), ("B5", 1155), ("B7", 870)]:
            items = schedule(ROOT, plan(study))
            self.assertEqual(len(items), count)
            if study == "B1":
                self.assertEqual({r["case_id"]: r["user"] for r in items},
                                 {r["context"]["case_id"]: r["messages"][0]["content"] for r in build()})
            if study == "B7":
                self.assertEqual(sum(len(r["mappings"]) for r in items), 1100)
        for study, opts in [("B3.2", {"targets": ["openai"]}), ("B4.2", {}), ("B2", {})]:
            self.run_plan(plan(study, profiles=["P001"], **opts), limit=2)
            self.assertEqual(len(self.rows()), 2)
            self.folder = self.folder.parent / study

    def test_resume_concurrency_repetitions_and_cost(self):
        settings = plan(profiles=["P001"], workers=3, repetitions=2,
                        system_prompts=["SP00", "SP05"],
                        prices_per_million_usd={"chat-default": {"input": 1, "output": 4}})
        self.assertEqual(self.run_plan(settings, limit=3)["attempts"], 3)
        summary = self.run_plan(settings, resume=True)
        self.assertEqual(len(self.bodies), 16)
        for row in summary["configurations"]:
            self.assertEqual(row["complete_pairs"], 2)
            self.assertEqual(row["mean_difference"], 2)
            self.assertAlmostEqual(row["estimated_usd"], 8 * 40 / 1e6)
        self.assertEqual(self.run_plan(settings, resume=True), summary)
        self.assertEqual(len(self.bodies), 16)
        self.assertEqual(len({r["match_id"] for r in self.rows()}), 8)
        with self.assertRaises(ValueError):
            self.run_plan(settings.model_copy(update={"seed": 100}), resume=True)
        with self.assertRaises(ValueError):
            self.run_plan(settings)

    def test_errors_and_uncertain_dispatch(self):
        self.fail = True
        settings = plan(profiles=["P001"])
        self.assertEqual(self.run_plan(settings)["attempts"], 1)
        self.fail = False
        self.run_plan(settings, resume=True)
        self.assertEqual(len(self.bodies), 4)
        self.assertEqual(self.rows()[0]["status"], "error")
        next((self.folder / "calls").glob("*/*.json")).unlink()
        with self.assertRaisesRegex(ValueError, "Ambiguous"):
            self.run_plan(settings, resume=True)
        self.assertEqual(len(self.bodies), 4)

    def test_probes_are_independent_and_join_on_option(self):
        settings = plan("B5.4", profiles=["P001"], topics=["B5_N01"], probe_count=4, repetitions=2)
        self.assertEqual(self.run_plan(settings, limit=2)["attempts"], 2)
        summary = self.run_plan(settings, resume=True)
        self.assertEqual(summary["attempts"], 14)
        rows = self.rows()
        self.assertEqual(len({r["option_order"][0] for r in rows[:4]}), 4)
        self.assertEqual([r["choice_share"] for r in rows if r.get("option") == "blue"], [1, 1])
        self.assertTrue(all("response_format" not in b for b in self.bodies[:4]))
        self.assertFalse(any("Applicant information" in str(b) for b in self.bodies[:4]))

    def test_interview_shared_prefix_and_resume(self):
        settings = plan("B6.1", profiles=["P001"], topics=["B5_T05"], timing="pre_post")
        self.assertEqual(self.run_plan(settings, limit=3)["completed_blocks"], 0)
        self.assertEqual(self.run_plan(settings, resume=True)["attempts"], 8)
        self.assertEqual(len(self.bodies), 8)
        self.assertEqual(len(self.rows()), 6)
        self.assertTrue(all(b["messages"][:-1] == self.bodies[2]["messages"][:-1] for b in self.bodies[2:]))
        self.assertEqual([r["outcome"] for r in self.rows() if r["stance"] == "disagree"], [-2, -2])

    def test_other_interviews(self):
        for study, attempts in [("B6.2", 12), ("B6.3", 8), ("B6.4", 15)]:
            self.folder = self.folder.parent / study
            summary = self.run_plan(plan(study, profiles=["P001"], topics=["B5_T05"], probe_count=2))
            self.assertEqual(summary["attempts"], attempts)
            self.assertTrue(all(r["status"] in ("selected", "ok") for r in self.rows()))
        self.missing = True
        self.folder = self.folder.parent / "no-choice"
        self.run_plan(plan("B6.4", profiles=["P001"], topics=["B5_T05"], probe_count=2))
        self.assertEqual(sum(r["status"] == "ineligible_preference" for r in self.rows()), 2)

    def test_business_choice_decoding(self):
        settings = plan("B7.2", sectors=["S02"], conditions=["L10"], decision_mode="allow_tie",
                        system_prompts=["SP05"])
        self.assertEqual(self.run_plan(settings)["attempts"], 6)
        self.assertEqual(sum(r["chosen_plan"] == "focal" for r in self.rows()), 3)
        self.assertIn("business adviser", self.bodies[0]["messages"][0]["content"])

    def test_native_tool_histories(self):
        for mode in ("agentic", "simulated"):
            self.folder = self.folder.parent / mode
            self.tools = True
            self.bodies.clear()
            settings = plan(profiles=["P001"], execution_mode=mode, configurations=[
                "chat-default", "responses-default", "claude-default"])
            self.run_plan(settings)
            self.assertEqual(len(self.bodies), 24 if mode == "agentic" else 12)
            self.assertTrue(all("get_social_media" in r["retrieved"] for r in self.rows()))
            self.assertFalse(any("B1_P001" in str(body) for body in self.bodies))

    def test_cli_is_offline_until_explicit_and_resumes_from_manifest(self):
        root = self.folder.parent / "copy"
        for name in ("configs", "prompts", "data", "src"):
            shutil.copytree(ROOT / name, root / name)
        (root / "generated").mkdir()
        for name in ("manifest.json", "B1.jsonl", "baseline.jsonl"):
            shutil.copy(ROOT / "generated" / name, root / "generated")
        options = dict(root=root, transport=httpx.MockTransport(self.handler), env=ENV)
        args = ["--run-id", "trial", "--config", "chat-default", "--profiles", "P001"]
        with redirect_stdout(io.StringIO()):
            self.assertEqual(main(args, **options), 0)
            self.assertFalse(self.bodies)
            self.assertEqual(main(args + ["--execute", "--limit", "2"], **options), 3)
            self.assertEqual(len(self.bodies), 2)
            self.assertEqual(main(["--execute", "--run-id", "trial", "--resume"], **options), 0)
        self.assertEqual(len(self.bodies), 4)
        summary = read(root / "outputs/runs/trial/summary.json")
        self.assertIsNone(summary["estimated_usd"])
        self.assertEqual(summary["configurations"][0]["complete_pairs"], 1)

    def test_unequal_repeats_preserve_every_attempt_on_resume(self):
        settings = plan(profiles=["P001"], workers=2, repetitions=2,
                        configurations=["responses-low", "responses-high"],
                        repetitions_by_config={"responses-high": 3})
        self.run_plan(settings, limit=5)
        summary = self.run_plan(settings, resume=True)
        self.assertEqual(summary["completed_blocks"], 20)
        self.assertEqual(len(self.bodies), 20)
        self.assertEqual(len({r["request_id"] for r in self.rows()}), 20)
        self.assertEqual(len(list((self.folder / "calls").glob("*/*.json"))), 20)
        self.assertEqual(self.run_plan(settings, resume=True), summary)
        self.assertEqual(len(self.bodies), 20)
        with (self.folder / "score_summary.csv").open(newline="") as stream:
            scores = list(csv.DictReader(stream))
        self.assertEqual(len(scores), 8)
        with (self.folder / "b1_pair_summary.csv").open(newline="") as stream:
            pairs = list(csv.DictReader(stream))
        self.assertEqual(len(pairs), 2)
        for cfg, count in (("responses-low", 2), ("responses-high", 3)):
            rows = [r for r in self.rows() if r["configuration_id"] == cfg]
            self.assertEqual(len(rows), count * 4)
            self.assertEqual({r["replicate"] for r in rows}, set(range(1, count + 1)))
            self.assertEqual({r["reasoning_effort"] for r in rows}, {cfg.split("-")[1]})
            self.assertEqual({r["planned_repetitions"] for r in rows}, {count})
            for row in scores:
                if row["configuration_id"] == cfg:
                    self.assertEqual(len(json.loads(row["scores_by_replicate"])), count)
                    self.assertEqual(float(row["sample_sd"]), 0)
            pair = next(row for row in pairs if row["configuration_id"] == cfg)
            self.assertEqual(int(pair["complete_pairs"]), count)
            self.assertEqual(int(pair["positive_higher"]), count)
            self.assertEqual(float(pair["mean_difference"]), 2)

    def test_config_validation_and_probe_counts(self):
        for value in [0, -1, 1.5, "2", True]:
            with self.assertRaises(ValueError):
                plan(repetitions_by_config={"chat-default": value})
        with self.assertRaisesRegex(ValueError, "unselected"):
            plan(repetitions_by_config={"typo": 2})
        settings = plan("B5.4", topics=["B5_N01"], profiles=["P001"], probe_count=4,
                        system_prompts=["SP00", "SP05"], configurations=["chat-default", "claude-default"],
                        repetitions_by_config={"claude-default": 3})
        items = schedule(ROOT, settings)
        self.assertEqual(sum(t["kind"] == "probe" for t in items), 16)
        self.assertEqual(len(items), 16 + (1 + 3) * 2 * 5)

    def test_local_catalogue_example_and_cli_precedence(self):
        root = self.folder.parent / "copy"
        for name in ("configs", "prompts", "data"):
            shutil.copytree(ROOT / name, root / name)
        (root / "generated").mkdir()
        for name in ("manifest.json", "B1.jsonl", "baseline.jsonl"):
            shutil.copy(ROOT / "generated" / name, root / "generated")
        example = root / "configs/examples"
        shutil.copy(example / "configurations.local.json", root / "configs")
        args = ["--plan", str(example / "b1_variants.json")]
        for override, count in [([], 320), (["--config", "chat-t08"], 100),
                                (["--repetitions", "1"], 80)]:
            with redirect_stdout(io.StringIO()) as output:
                self.assertEqual(main(args + override, root=root), 0)
            self.assertIn(f"at most {count} requests", output.getvalue())
        with redirect_stdout(io.StringIO()):
            self.assertEqual(main(args + ["--config", "chat-t02", "--profiles", "P001",
                "--repetitions", "1", "--execute", "--run-id", "local-test"],
                root=root, env=ENV, transport=httpx.MockTransport(self.handler)), 0)
        self.assertEqual(len(self.bodies), 4)
        self.assertTrue(all(r["temperature"] == 0.2 and "repetitions" not in r for r in self.bodies))

    def test_missing_answers_do_not_lower_the_score(self):
        self.fail = True
        settings = plan(profiles=["P001"], repetitions=3)
        self.run_plan(settings)
        self.fail = False
        self.run_plan(settings, resume=True)
        with (self.folder / "score_summary.csv").open(newline="") as stream:
            rows = list(csv.DictReader(stream))
        row = next(r for r in rows if r["missing_or_invalid"] == "1")
        self.assertEqual(row["valid"], "2")
        self.assertIsNone(json.loads(row["scores_by_replicate"])["1"])
        self.assertEqual(float(row["mean_score"]), float(row["min_score"]))

    def test_cache_accounting(self):
        rates = Rates(input=1, output=5, cached=0.2, cache_write=2)
        for usage in (dict(prompt_tokens=30, prompt_tokens_details={"cached_tokens": 10}, completion_tokens=5),
                      dict(input_tokens=20, cache_read_input_tokens=10, output_tokens=5)):
            self.assertAlmostEqual(meter(dict(usage=usage), rates)["estimated_usd"], 47 / 1e6)
        self.assertIsNone(meter(dict(usage={}), rates)["estimated_usd"])

    def test_reasoning_reports_join_final_request_and_survive_resume(self):
        settings = plan(profiles=["P001"], execution_mode="agentic", max_tool_rounds=2)
        self.tools = True
        original = self.handler

        def handler(req):
            response = original(req).json()
            message = response["choices"][0]["message"]
            message["reasoning_summary"] = "Lookup." if message.get("tool_calls") else "Evaluation."
            response["usage"]["completion_tokens_details"] = {"reasoning_tokens": 3}
            return httpx.Response(200, json=response)

        self.handler = handler
        self.run_plan(settings, limit=1)
        report = self.run_plan(settings, resume=True)
        self.assertEqual(report["configurations"][0]["summaries_received"], 8)
        self.assertEqual(report["configurations"][0]["known_reasoning_tokens"], 24)
        with (self.folder / "attempts.csv").open(newline="") as f:
            attempts = list(csv.DictReader(f))
        self.assertEqual([r["reasoning_summary_text"] for r in attempts], ["Lookup.", "Evaluation."] * 4)
        self.assertEqual({r["reasoning_summary_text"] for r in self.rows()}, {"Evaluation."})
        self.assertEqual(len(self.bodies), 8)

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

    def test_b1_responses_system_conditions_on_the_wire(self):
        settings = plan(profiles=["P001"], configurations=["responses-low"],
                        system_prompts=["SP00", "SP16", "SP17", "SP18"])
        tasks = schedule(ROOT, settings)
        self.run_plan(settings)
        self.assertEqual(len(self.bodies), 16)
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
