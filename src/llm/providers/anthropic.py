"""Anthropic Messages uses a top-level system prompt and typed content blocks."""


def prepare(conn, messages, fmt, tools):
    cfg = conn.config
    request = {"max_tokens": cfg.max_output_tokens}
    if messages and messages[0].get("role") == "system":
        request["system"] = messages[0]["content"]
        messages = messages[1:]
    if not messages or any(m.get("role") not in ("user", "assistant") for m in messages):
        raise ValueError("Claude accepts one optional leading system message")
    request["messages"] = messages
    output = {}
    if fmt:
        output["format"] = {"type": "json_schema", "schema": fmt["schema"]}
    if cfg.reasoning_effort == "none":
        request["thinking"] = {"type": "disabled"}
    elif cfg.reasoning_effort:
        request["thinking"] = {"type": "adaptive"}
        output["effort"] = cfg.reasoning_effort
    elif cfg.thinking_budget_tokens:
        request["thinking"] = {"type": "enabled", "budget_tokens": cfg.thinking_budget_tokens}
    if cfg.reasoning_summary:
        request.setdefault("thinking", {"type": "adaptive"})["display"] = "summarized"
    if output:
        request["output_config"] = output
    if tools:
        request["tools"] = [{"name": t["name"], "description": t.get("description", ""),
                             "input_schema": t["parameters"]} for t in tools]
    return request


def send(sdk, request):
    return sdk.messages.with_raw_response.create(**request)


def extract(result, body):
    result.finish_reason = body.get("stop_reason")
    if result.finish_reason == "refusal":
        result.status = "refusal"
    elif result.finish_reason in ("max_tokens", "model_context_window_exceeded", "pause_turn"):
        result.status = "incomplete"
    blocks = body["content"]
    result.content = "".join(b["text"] for b in blocks if b["type"] == "text") or None
    result.reasoning = [b for b in blocks if b["type"] in ("thinking", "redacted_thinking")]
    result.tool_calls = [b for b in blocks if b["type"] in ("tool_use", "server_tool_use")]
