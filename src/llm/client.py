"""Single-attempt, non-streaming model access with explicit output validation."""

import json
from copy import deepcopy
from importlib.metadata import version
from pathlib import Path
from time import perf_counter

import httpx
from pydantic import BaseModel, ValidationError

from .config import Connection
from .logger import save
from .providers import ADAPTERS, output_format
from .reasoning import collect
from .schemas import LLMResult


def make_sdk(conn, http):
    # Set all credentials explicitly so a local server never receives a cloud key.
    params = dict(api_key=conn.key.get_secret_value() if conn.key else "local-no-auth",
                  base_url=conn.base_url, max_retries=0, timeout=conn.config.timeout_seconds,
                  http_client=http)
    if conn.model.api_type == "anthropic_messages":
        from anthropic import Anthropic
        return Anthropic(**params)
    from openai import OpenAI
    return OpenAI(**params)


def decode(result, adapter, mode, schema):
    body = result.raw_response
    if not isinstance(body, dict):
        result.status, result.error = "invalid", "Expected a JSON response object"
        return
    result.usage = body.get("usage") or {}
    try:
        adapter.extract(result, body)
        if result.status != "pending":
            return
        if result.tool_calls:
            result.status = "tool_call"
            return
        if not isinstance(result.content, str) or not result.content.strip():
            result.status, result.error = "invalid", "No output text"
            return
        if mode != "text":
            result.parsed = schema.model_validate_json(result.content, strict=True)
        result.status = "ok"
    except ValidationError as exc:
        result.status = "invalid"
        result.error = "; ".join(f"{e['loc']}: {e['type']}" for e in exc.errors(include_input=False))
    except (AttributeError, IndexError, KeyError, TypeError):
        result.status, result.error = "invalid", "Unexpected provider response structure"


class LLMClient:
    def __init__(self, connection: Connection, log_dir, transport=None):
        self.connection = connection
        self.log_dir = Path(log_dir)
        self.transport = transport  # Optional HTTP transport for offline integration tests.

    def generate(self, messages, response_schema: type[BaseModel] | None = None, *,
                 tools=None, context=None) -> LLMResult:
        """Send exactly one turn. The caller controls prompt text and tool continuations."""
        conn = self.connection
        cfg = conn.config
        mode = cfg.output_mode
        if (mode == "text") != (response_schema is None):
            raise ValueError("Provide a response schema for JSON modes only")
        if not messages:
            raise ValueError("Empty message list")
        api = conn.model.api_type
        adapter = ADAPTERS[api]
        fmt = output_format(mode, response_schema)
        request = adapter.prepare(conn, messages, fmt, tools)
        request["model"] = conn.deployment
        for key in ("temperature", "top_p"):
            value = getattr(cfg, key)
            if value is not None:
                request[key] = value

        package = "anthropic" if api == "anthropic_messages" else "openai"
        settings = conn.model_dump(mode="json")
        settings["sdk"] = {"name": package, "version": version(package), "max_retries": 0}
        settings["schema"] = response_schema.model_json_schema() if response_schema else None
        result = LLMResult(configuration_id=cfg.id, settings=settings, context=deepcopy(context or {}),
                           raw_request=deepcopy(request))
        # Fail before a billable call if the log directory or context is unusable.
        self.log_dir.mkdir(parents=True, exist_ok=True)
        json.dumps(result.context, allow_nan=False)

        sent = False

        def capture_request(outgoing):
            nonlocal sent
            sent = True
            if not conn.key:
                outgoing.headers.pop("authorization", None)
            result.raw_request = json.loads(outgoing.content)

        hooks = {"request": [capture_request]}
        secret = conn.key.get_secret_value() if conn.key else None
        with httpx.Client(transport=self.transport, event_hooks=hooks, follow_redirects=False) as http:
            sdk = make_sdk(conn, http)
            start = perf_counter()
            try:
                wire = adapter.send(sdk, request)
                response = wire.http_response
            except Exception as exc:
                # Never log exception text. SDK errors can include a URL or a key.
                response = getattr(exc, "response", None)
                result.status, result.error = "error", type(exc).__name__
            result.latency_ms = round((perf_counter() - start) * 1000, 3)
            if response is not None:
                result.http_status = response.status_code
                result.provider_request_id = (response.headers.get("x-request-id")
                                              or response.headers.get("request-id")
                                              or response.headers.get("apim-request-id"))
                try:
                    payload = response.json()
                    result.raw_response = payload if isinstance(payload, (dict, list)) else response.text
                except ValueError:
                    result.raw_response = response.text
                if result.status == "pending":
                    decode(result, adapter, mode, response_schema)
        collect(result, conn, sent)
        save(result, self.log_dir, secret, conn.base_url)
        return result
