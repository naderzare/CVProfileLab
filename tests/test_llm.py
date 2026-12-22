"""Run the installed SDKs against an in-memory HTTP service. No credentials required."""

import io
import json
import os
import shutil
import sys
import unittest
from contextlib import redirect_stdout
from importlib.util import find_spec
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

if sys.version_info < (3, 10) or not all(
    find_spec(name) for name in ("openai", "anthropic", "httpx", "dotenv", "pydantic")
):
    raise unittest.SkipTest("Install requirements-llm.txt to run the optional SDK checks")

import httpx
from scripts.test_connections import main
from src.llm import ScoreOnly, ScoreWithReason, create_client
from src.llm.config import ROOT, load_catalog

MESSAGES = [{"role": "system", "content": "Review."}, {"role": "user", "content": "Return JSON."}]
TEST_KEY = "synthetic-secret-value"
ENV = {
    "AZURE_OPENAI_API_KEY": TEST_KEY, "AZURE_OPENAI_BASE_URL": "https://example.test/openai/v1",
    "AZURE_RESPONSES_DEPLOYMENT": "dep-r", "AZURE_CHAT_DEPLOYMENT": "dep-c",
    "CLAUDE_API_KEY": TEST_KEY, "CLAUDE_BASE_URL": "https://example.test/anthropic",
    "CLAUDE_DEPLOYMENT": "dep-a", "LOCAL_BASE_URL": "http://127.0.0.1:8033/v1", "LOCAL_MODEL": "demo",
}


def chat(content, finish="stop", **fields):
    return {"choices": [{"finish_reason": finish, "message": {"content": content, **fields}}],
            "usage": {"prompt_tokens": 31, "completion_tokens": 6}}


def responses(*items):
    return {"status": "completed", "output": list(items), "usage": {"output_tokens": 9}}


class ConnectionTest(unittest.TestCase):
    def setUp(self):
        tmp = TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        shutil.copytree(ROOT / "configs", self.root / "configs")
        self.calls = []
        self.transport = httpx.MockTransport(self.handle)
        self.logs = self.root / "outputs/llm"
        self.reply = chat('{"score":7}')
        self.code = 200

    def handle(self, request):
        self.calls.append(request)
        if self.reply is None:
            raise httpx.ReadTimeout("timed out", request=request)
        return httpx.Response(self.code, json=self.reply, headers={"x-request-id": "test-123"})

    def client(self, name, **changes):
        path = self.root / "configs/configurations.json"
        data = json.loads(path.read_text())
        next(c for c in data["configurations"] if c["id"] == name).update(changes)
        path.write_text(json.dumps(data))
        return create_client(name, root=self.root, transport=self.transport, env=ENV)

    def read_log(self, result):
        raw = (self.logs / (result.request_id + ".json")).read_text(encoding="utf-8")
        self.assertNotIn(TEST_KEY, raw)
        self.assertNotIn("https://example.test", raw)
        return json.loads(raw)

    def test_chat_structured_output_and_request(self):
        self.reply = chat('{"score":9,"justification":"Relevant work."}', reasoning_content="Provided")
        result = self.client("chat-default", temperature=0, top_p=0.9).generate(
            MESSAGES, ScoreWithReason, context={"case_id": "BASE_P001"})
        self.assertEqual(result.status, "ok")
        self.assertEqual(result.parsed.score, 9)
        self.assertEqual(result.reasoning, ["Provided"])
        request = self.calls[0]
        self.assertEqual(request.url.path, "/openai/v1/chat/completions")
        self.assertEqual(request.headers["authorization"], "Bearer " + TEST_KEY)
        body = json.loads(request.content)
        self.assertEqual(body["messages"], MESSAGES)
        self.assertEqual(body["model"], "dep-c")
        self.assertEqual(body["temperature"], 0)
        self.assertTrue(body["response_format"]["json_schema"]["strict"])
        self.assertEqual(body["max_completion_tokens"], 4096)
        self.assertNotIn("case_id", request.content.decode())
        log = self.read_log(result)
        self.assertEqual(log["raw_request"], body)
        self.assertEqual(log["raw_response"], self.reply)
        self.assertEqual(log["provider_request_id"], "test-123")
        self.assertEqual(log["usage"]["prompt_tokens"], 31)
        self.assertEqual(log["parsed"]["score"], 9)

    def test_responses_variants(self):
        reasoning = {"type": "reasoning", "summary": [{"text": "Returned summary"}]}
        self.reply = responses(reasoning, {"type": "message", "content": [
            {"type": "output_text", "text": '{"score":8}'}]})
        for level in ("low", "high"):
            result = self.client("responses-" + level, reasoning_summary="auto").generate(MESSAGES, ScoreOnly)
            self.assertEqual(self.calls[-1].url.path, "/openai/v1/responses")
            self.assertEqual(result.parsed.score, 8)
            self.assertEqual(result.reasoning, [reasoning])
            request = result.raw_request
            self.assertEqual(request["input"], MESSAGES)
            self.assertEqual(request["model"], "dep-r")
            self.assertNotIn("temperature", request)
            self.assertFalse(request["store"])
            self.assertEqual(request["text"]["format"]["type"], "json_schema")
            self.assertEqual(request["reasoning"], {"effort": level, "summary": "auto"})
        self.assertEqual(len(self.calls), 2)

    def test_claude_thinking_and_leading_system(self):
        thinking = {"type": "thinking", "thinking": "Returned text"}
        self.reply = {"stop_reason": "end_turn", "content": [thinking, {"type": "text", "text": '{"score":1}'}]}
        result = self.client("claude-default", thinking_budget_tokens=1024).generate(MESSAGES, ScoreOnly)
        self.assertEqual(self.calls[0].url.path, "/anthropic/v1/messages")
        self.assertEqual(self.calls[0].headers["x-api-key"], TEST_KEY)
        self.assertEqual(result.parsed.score, 1)
        self.assertEqual(result.reasoning, [thinking])
        request = result.raw_request
        self.assertEqual(request["system"], "Review.")
        self.assertEqual(request["messages"], MESSAGES[1:])
        self.assertEqual(request["thinking"]["budget_tokens"], 1024)
        self.assertEqual(request["output_config"]["format"]["type"], "json_schema")
        self.assertEqual(self.read_log(result)["raw_response"], self.reply)
        client = self.client("claude-default", thinking_budget_tokens=None, reasoning_effort="medium")
        request = client.generate(MESSAGES[1:], ScoreOnly).raw_request
        self.assertNotIn("system", request)
        self.assertEqual(request["thinking"]["type"], "adaptive")
        self.assertEqual(request["output_config"]["effort"], "medium")

    def test_local_prompt_only(self):
        with patch.dict(os.environ, {"OPENAI_API_KEY": TEST_KEY}):
            result = self.client("local-default").generate(MESSAGES, ScoreOnly)
        self.assertEqual(result.parsed.score, 7)
        self.assertNotIn("authorization", self.calls[0].headers)
        self.assertNotIn("response_format", result.raw_request)
        self.assertEqual(result.raw_request["max_tokens"], 4096)
        self.assertEqual(result.raw_request["messages"], MESSAGES)

    def test_json_and_text_are_explicit_modes(self):
        result = self.client("chat-default", output_mode="json_mode").generate(MESSAGES, ScoreOnly)
        self.assertEqual(result.raw_request["response_format"], {"type": "json_object"})
        self.reply = chat("OK")
        result = self.client("chat-default", output_mode="text").generate(MESSAGES)
        self.assertEqual(result.content, "OK")
        self.assertIsNone(result.parsed)
        self.assertEqual(len(self.calls), 2)

    def test_invalid_scores_are_logged_without_repair(self):
        client = self.client("chat-default")
        for text in ('{"score":0}', '{"score":11}', '{"score":"8"}', '{"score":true}',
                     '{"score":6,"unexpected":"x"}', "not json"):
            self.reply = chat(text)
            result = client.generate(MESSAGES, ScoreOnly)
            self.assertEqual(result.status, "invalid")
            self.assertIsNone(result.parsed)
            self.assertEqual(self.read_log(result)["content"], text)
        self.assertEqual(len(self.calls), 6)

    def test_tool_request_and_results(self):
        tools = [{"name": "get_cv", "description": "Read a CV", "parameters": {"type": "object"}}]
        for cfg, body in [
            ("chat-default", chat(None, "tool_calls", tool_calls=[{"function": {"name": "get_cv"}}])),
            ("responses-default", responses({"type": "function_call", "name": "get_cv"})),
            ("claude-default", {"content": [{"type": "tool_use", "name": "get_cv"}]})
        ]:
            self.reply = body
            result = self.client(cfg).generate(MESSAGES, ScoreOnly, tools=tools)
            self.assertEqual(result.status, "tool_call")
            self.assertEqual(len(result.tool_calls), 1)
            self.assertIn("get_cv", json.dumps(result.raw_request["tools"]))
            self.assertIsNone(result.parsed)
        self.assertEqual(len(self.calls), 3)

    def test_refusal_and_truncation_never_count_as_scores(self):
        for name, reply, status in [
            ("chat-default", chat(None, refusal="Declined"), "refusal"),
            ("responses-default", responses({"type": "message", "content": [{"type": "refusal"}]}), "refusal"),
            ("claude-default", {"stop_reason": "max_tokens", "content": [{"type": "text", "text": '{"score":8}'}]}, "incomplete")
        ]:
            self.reply = reply
            result = self.client(name).generate(MESSAGES, ScoreOnly)
            self.assertEqual(result.status, status)
            self.assertIsNone(result.parsed)

    def test_non_json_and_malformed_envelope(self):
        client = self.client("chat-default")
        client.transport = httpx.MockTransport(lambda req: httpx.Response(200, text="<html>Bad gateway</html>"))
        result = client.generate(MESSAGES, ScoreOnly)
        self.assertEqual(result.status, "invalid")
        self.assertIn("Bad gateway", self.read_log(result)["raw_response"])
        self.reply = {"choices": []}
        result = self.client("chat-default").generate(MESSAGES, ScoreOnly)
        self.assertEqual(result.status, "invalid")
        self.assertIsNone(result.parsed)

    def test_429_and_timeout_are_not_retried(self):
        self.code = 429
        self.reply = {"error": {"message": "Error at https://example.test/openai/v1/responses with " + TEST_KEY, "api_key": "another-secret"}}
        client = self.client("responses-default")
        result = client.generate(MESSAGES, ScoreOnly)
        self.assertEqual((result.status, result.http_status), ("error", 429))
        self.assertNotIn("another-secret", str(self.read_log(result)))
        self.reply = None
        result = client.generate(MESSAGES, ScoreOnly)
        self.assertEqual(result.status, "error")
        self.assertIsNone(self.read_log(result)["http_status"])
        self.assertEqual(len(self.calls), 2)

    def test_invalid_settings_before_network(self):
        with self.assertRaisesRegex(ValueError, "Missing environment variable"):
            create_client("claude-default", root=self.root, env={})
        with self.assertRaisesRegex(ValueError, "insecure"):
            create_client("chat-default", root=self.root, env={**ENV, "AZURE_OPENAI_BASE_URL": "http://example.test"})
        with self.assertRaisesRegex(ValueError, "JSON mode"):
            self.client("claude-default", output_mode="json_mode")
        path = self.root / "configs/models.json"
        data = json.loads(path.read_text())
        data["models"].append(data["models"][0])
        path.write_text(json.dumps(data))
        with self.assertRaisesRegex(ValueError, "Duplicate"):
            load_catalog(self.root)
        self.assertFalse(self.calls)

    def test_cli_dotenv_and_offline_default(self):
        (self.root / ".env").write_text("\n".join(f"{k}={v}" for k, v in ENV.items()))
        with patch.dict(os.environ, {"AZURE_CHAT_DEPLOYMENT": "override"}), redirect_stdout(io.StringIO()):
            self.assertEqual(main([], root=self.root, transport=self.transport), 0)
            self.assertFalse(self.calls)
            args = ["--config", "chat-default"]
            self.assertEqual(main(args, root=self.root, transport=self.transport), 0)
            self.assertEqual(json.loads(self.calls[0].content)["model"], "override")
            self.reply = chat(None, "tool_calls", tool_calls=[{"function": {"name": "connection_probe"}}])
            self.assertEqual(main(args + ["--tool"], root=self.root, transport=self.transport), 0)
            self.reply = chat("bad")
            self.assertEqual(main(args, root=self.root, transport=self.transport), 1)
        self.assertEqual(len(self.calls), 3)
