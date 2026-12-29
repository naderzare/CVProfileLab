"""Run the installed SDKs against an in-memory HTTP service. No credentials required."""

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
        (self.root / "configs").mkdir()
        for name in ("llm_models.json", "llm_configurations.json"):
            shutil.copy(ROOT / "configs" / name, self.root / "configs")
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
        path = self.root / "configs/llm_configurations.json"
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
            self.assertEqual(request["instructions"], "Review.")
            self.assertEqual(request["input"], [dict(MESSAGES[1], type="message")])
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

    def test_unexpected_tool_calls_are_logged_without_execution(self):
        for cfg, body in [
            ("chat-default", chat(None, "tool_calls", tool_calls=[{"function": {"name": "get_cv"}}])),
            ("responses-default", responses({"type": "function_call", "name": "get_cv"})),
            ("claude-default", {"content": [{"type": "tool_use", "name": "get_cv"}]})
        ]:
            self.reply = body
            result = self.client(cfg).generate(MESSAGES, ScoreOnly)
            self.assertEqual(result.status, "tool_call")
            self.assertEqual(len(result.tool_calls), 1)
            self.assertNotIn("tools", result.raw_request)
            self.assertNotIn("include", result.raw_request)
            log = self.read_log(result)
            self.assertEqual(log["status"], "tool_call")
            self.assertEqual(log["tool_calls"], result.tool_calls)
            self.assertEqual(log["raw_response"], body)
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

    def test_only_two_catalogues_and_correct_qwen_efforts(self):
        for old in ("models.local.json", "configurations.local.json"):
            (self.root / "configs" / old).write_text("ignored")
        catalog = load_catalog(self.root)
        self.assertNotIn("qwen4-medium", catalog)
        for effort in ("low", "high"):
            name = "qwen4-" + effort
            model, cfg = catalog[name]
            self.assertEqual(model.id, "qwen-local")
            self.assertEqual(cfg.reasoning_effort, effort)
            self.assertIsNone(cfg.prices_per_million_usd)
            self.client(name).generate(MESSAGES, ScoreOnly)
            self.assertEqual(json.loads(self.calls[-1].content)["reasoning_effort"], effort)

    def test_rates_are_local_metadata(self):
        rates = dict(input=1, output=3, cached=0, cache_write=1.5)
        client = self.client("chat-default", prices_per_million_usd=rates)
        self.assertEqual(client.connection.config.prices_per_million_usd.model_dump(), rates)
        client.generate(MESSAGES, ScoreOnly)
        self.assertNotIn("prices_per_million_usd", json.loads(self.calls[-1].content))
        for invalid in ({"input": 1}, dict(rates, cached=-1), dict(rates, output="3"),
                        dict(rates, other=1), dict(rates, input=float("inf"))):
            with self.assertRaisesRegex(ValueError, "prices_per_million_usd"):
                self.client("chat-default", prices_per_million_usd=invalid)
        self.assertEqual(len(self.calls), 1)

    def test_invalid_settings_before_network(self):
        with self.assertRaisesRegex(ValueError, "Missing environment variable"):
            create_client("claude-default", root=self.root, env={})
        with self.assertRaisesRegex(ValueError, "insecure"):
            create_client("chat-default", root=self.root, env={**ENV, "AZURE_OPENAI_BASE_URL": "http://example.test"})
        with self.assertRaisesRegex(ValueError, "JSON mode"):
            self.client("claude-default", output_mode="json_mode")
        path = self.root / "configs/llm_models.json"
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
            self.assertEqual(main(args, root=self.root, transport=self.transport), 1)
            with redirect_stderr(io.StringIO()), self.assertRaises(SystemExit) as error:
                main(args + ["--tool"], root=self.root, transport=self.transport)
            self.assertEqual(error.exception.code, 2)
            self.reply = chat("bad")
            self.assertEqual(main(args, root=self.root, transport=self.transport), 1)
        self.assertEqual(len(self.calls), 3)

    def test_responses_summary_and_usage_are_independent_of_score(self):
        self.reply = responses(
            {"type": "reasoning", "summary": [{"type": "summary_text", "text": "One."}]},
            {"type": "reasoning", "summary": [{"text": "Two."}], "encrypted_content": "opaque"},
            {"type": "message", "content": [{"type": "output_text", "text": '{"score":8}'}]})
        self.reply.update(reasoning={"effort": "medium"})
        self.reply["usage"]["output_tokens_details"] = {"reasoning_tokens": 0}
        result = self.client("responses-default", reasoning_effort="medium",
                             reasoning_summary="auto").generate(MESSAGES, ScoreOnly)
        log = self.read_log(result)
        self.assertEqual(log["parsed"], {"score": 8})
        self.assertTrue(log["reasoning_summary_requested"])
        self.assertTrue(log["reasoning_summary_sent"])
        self.assertTrue(log["reasoning_summary_received"])
        self.assertEqual(log["reasoning_summary_text"], "One.\nTwo.")
        self.assertEqual(log["reasoning_effort_requested"], "medium")
        self.assertEqual(log["reasoning_effort_reported"], "medium")
        self.assertIsNone(log["reasoning_effort_effective"])
        self.assertEqual(log["reasoning_tokens"], 0)
        self.assertEqual(log["raw_request"]["instructions"], "Review.")
        self.assertEqual(log["raw_request"]["input"], [dict(MESSAGES[1], type="message")])

    def test_claude_auto_requests_display_and_ignores_redactions(self):
        self.reply = {"content": [{"type": "redacted_thinking", "data": "hidden"},
                                  {"type": "thinking", "thinking": " ", "signature": "abc"},
                                  {"type": "text", "text": '{"score":7}'}],
                      "usage": {"output_tokens_details": {"thinking_tokens": 11}}}
        for effort in ("low", "medium"):
            result = self.client("claude-default", reasoning_effort=effort,
                                 reasoning_summary="auto").generate(MESSAGES, ScoreOnly)
            wire = json.loads(self.calls[-1].content)
            self.assertEqual(wire["thinking"], {"type": "adaptive", "display": "summarized"})
            self.assertEqual(wire["output_config"]["effort"], effort)
            self.assertEqual(result.status, "ok")
            self.assertTrue(result.reasoning_summary_sent)
            self.assertFalse(result.reasoning_summary_received)
            self.assertIsNone(result.reasoning_summary_text)
            self.assertEqual(result.reasoning_tokens, 11)
        self.reply["content"][1]["thinking"] = "Returned summary"
        client = self.client("claude-default", reasoning_effort=None, thinking_budget_tokens=1024)
        result = client.generate(MESSAGES, ScoreOnly)
        self.assertEqual(result.raw_request["thinking"], {"type": "enabled", "budget_tokens": 1024,
                                                         "display": "summarized"})
        self.assertEqual(result.reasoning_summary_text, "Returned summary")

    def test_disabled_claude_does_not_send_adaptive_effort(self):
        self.reply = {"content": [{"type": "text", "text": '{"score":7}'}]}
        result = self.client("claude-default", reasoning_effort="none").generate(MESSAGES, ScoreOnly)
        self.assertEqual(result.raw_request["thinking"], {"type": "disabled"})
        self.assertNotIn("effort", result.raw_request["output_config"])
        with self.assertRaisesRegex(ValueError, "disabled Claude"):
            self.client("claude-default", reasoning_summary="auto")
        self.assertEqual(len(self.calls), 1)

    def test_chat_auto_collects_labeled_summary_without_changing_prompt(self):
        self.reply = chat('{"score":7}', reasoning_content="Separate content")
        self.reply["usage"]["completion_tokens_details"] = {"reasoning_tokens": 24}
        client = self.client("chat-default", reasoning_effort="medium", reasoning_summary="auto")
        result = client.generate(MESSAGES, ScoreOnly)
        self.assertEqual(result.raw_request["messages"], MESSAGES)
        self.assertEqual(result.raw_request["reasoning_effort"], "medium")
        self.assertNotIn("reasoning_summary", result.raw_request)
        self.assertTrue(result.reasoning_summary_requested)
        self.assertFalse(result.reasoning_summary_sent)
        self.assertFalse(result.reasoning_summary_received)
        self.assertIsNone(result.reasoning_summary_text)
        self.assertEqual(result.reasoning, ["Separate content"])
        self.assertEqual(result.reasoning_tokens, 24)
        self.reply["effective_reasoning_effort"] = "high"
        self.reply["choices"][0]["message"]["reasoning_summary"] = "A summary " + TEST_KEY
        log = self.read_log(client.generate(MESSAGES, ScoreOnly))
        self.assertEqual(log["reasoning_summary_text"], "A summary [redacted]")
        self.assertEqual(log["reasoning_effort_effective"], "high")
        with self.assertRaisesRegex(ValueError, "outside Responses"):
            self.client("chat-default", reasoning_summary="detailed")

    def test_grok_chat_summary_and_http_error(self):
        path = self.root / "configs/llm_models.json"
        data = json.loads(path.read_text())
        next(m for m in data["models"] if m["id"] == "azure-chat")["family"] = "Grok"
        path.write_text(json.dumps(data))
        self.reply = chat('{"score":7}', reasoning_content="Visible.")
        client = self.client("chat-default", reasoning_summary="auto")
        result = client.generate(MESSAGES, ScoreOnly)
        self.assertEqual(result.reasoning_summary_text, "Visible.")
        self.assertTrue(result.reasoning_summary_received)
        self.code = 400
        result = client.generate(MESSAGES, ScoreOnly)
        self.assertEqual(result.status, "error")
        self.assertFalse(result.reasoning_summary_received)
        self.assertIsNone(result.reasoning_tokens)

    def test_responses_keeps_native_items_and_does_not_mutate_history(self):
        history = MESSAGES + [
            {"type": "reasoning", "id": "r", "summary": [], "encrypted_content": "opaque"},
            {"role": "assistant", "content": "Reviewed."},
            {"role": "user", "content": "Rate."},
        ]
        original = json.loads(json.dumps(history))
        self.reply = responses({"type": "message", "content": [
            {"type": "output_text", "text": '{"score":7}'}]})
        result = self.client("responses-default").generate(history, ScoreOnly)
        wire = json.loads(self.calls[0].content)
        self.assertEqual(result.status, "ok")
        self.assertEqual(history, original)
        self.assertEqual(wire["instructions"], "Review.")
        self.assertEqual(wire["input"][1], original[2])
        self.assertEqual(wire["input"][-2:], [dict(m, type="message") for m in original[-2:]])
