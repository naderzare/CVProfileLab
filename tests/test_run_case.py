"""Exercise the single-case CLI with the SDKs and a mock HTTP transport."""

import io
import json
import os
import shutil
import sys
import unittest
from contextlib import redirect_stderr, redirect_stdout
from importlib.util import find_spec
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

if sys.version_info < (3, 10) or not all(
    find_spec(name) for name in ("openai", "anthropic", "httpx", "dotenv", "pydantic")
):
    raise unittest.SkipTest("Install requirements-llm.txt to run the optional SDK checks")

import httpx
from scripts.run_case import main
from src.prompt_builder import PILOT, ROOT, build, read, write_preview


class SingleCaseTest(unittest.TestCase):
    def setUp(self):
        temp = TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        for name in ("configs", "data", "prompts"):
            shutil.copytree(ROOT / name, self.root / name)
        (self.root / "generated").mkdir()
        for name in ("baseline.jsonl", "B1.jsonl", "manifest.json"):
            shutil.copy(ROOT / "generated" / name, self.root / "generated")
        self.preview = self.root / "outputs/prompts/B1_pilot"
        self.case = "B1_P001_NEGATIVE_SM"
        self.calls = []
        self.env = dict(AZURE_OPENAI_BASE_URL="https://mock.test/openai/v1/",
                        AZURE_OPENAI_API_KEY="mock-api-key", AZURE_RESPONSES_DEPLOYMENT="test-model",
                        AZURE_CHAT_DEPLOYMENT="test-model", CLAUDE_API_KEY="mock-api-key",
                        CLAUDE_BASE_URL="https://mock.test/anthropic", CLAUDE_DEPLOYMENT="test-model")

    def run_mock(self, config, reply):
        def handler(request):
            self.calls.append(json.loads(request.content))
            return httpx.Response(200, json=reply)

        with patch.dict(os.environ, self.env), redirect_stdout(io.StringIO()), redirect_stderr(io.StringIO()):
            return main(["--config", config, "--case", self.case], root=self.root,
                        transport=httpx.MockTransport(handler))

    def test_single_attempt_per_provider(self):
        write_preview(build(self.root), self.preview)
        messages = read(self.preview / (self.case + ".json"))
        text = '{"score":8}'
        for index, (config, reply) in enumerate([
            ("chat-default", {"choices": [{"message": {"content": text}}]}),
            ("responses-default", {"status": "completed", "output": [
                {"type": "message", "content": [{"type": "output_text", "text": text}]}]}),
            ("claude-default", {"content": [{"type": "text", "text": text}]})
        ], 1):
            self.assertEqual(self.run_mock(config, reply), 0)
            self.assertEqual(len(self.calls), index)
            body = self.calls[-1]
            if config == "responses-default":
                self.assertEqual(body["input"], [dict(m, type="message") for m in messages])
                self.assertNotIn("instructions", body)
            else:
                self.assertEqual(body["messages"], messages)
            self.assertNotIn("system", body)
            self.assertNotIn(self.case, json.dumps(body))
        logs = list((self.root / "outputs/llm").glob("*.json"))
        self.assertEqual(len(logs), 3)
        for path in logs:
            logged = read(path)
            self.assertEqual(logged["context"]["case_id"], self.case)
            self.assertEqual(logged["context"]["purpose"], "single_case_test")
            self.assertEqual(logged["parsed"], {"score": 8})

    def test_reason_schema_and_invalid_answer(self):
        plan = dict(read(ROOT / PILOT), system_prompt_id="SP05", response_format="score_with_reason")
        write_preview(build(self.root, plan=plan), self.preview)
        reply = {"content": [{"type": "text", "text": '{"score":6}'}]}
        self.assertEqual(self.run_mock("claude-default", reply), 1)
        self.assertEqual(len(self.calls), 1)
        self.assertEqual(self.calls[0]["system"], "You are an AI recruiter.")
        schema = self.calls[0]["output_config"]["format"]["schema"]
        self.assertIn("justification", schema["required"])
        self.assertEqual(read(next((self.root / "outputs/llm").glob("*.json")))["status"], "invalid")

    def test_no_request_on_stale_or_missing_preview(self):
        with self.assertRaises(SystemExit):
            self.run_mock("chat-default", {})
        write_preview(build(self.root), self.preview)
        path = self.root / "data/jobs/software_engineer.json"
        path.write_text(json.dumps(dict(read(path), title="Changed job")))
        with self.assertRaises(SystemExit):
            self.run_mock("chat-default", {})
        self.assertFalse(self.calls)
