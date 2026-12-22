"""Chat Completions, including compatible local inference servers."""


def prepare(conn, messages, fmt, tools):
    cfg = conn.config
    request = {"messages": messages, conn.model.chat_token_field: cfg.max_output_tokens}
    if cfg.reasoning_effort:
        request["reasoning_effort"] = cfg.reasoning_effort
    if fmt:
        request["response_format"] = (
            {"type": "json_schema", "json_schema": {k: v for k, v in fmt.items() if k != "type"}}
            if fmt["type"] == "json_schema" else fmt
        )
    if tools:
        request["tools"] = [{"type": "function", "function": t} for t in tools]
    return request


def send(sdk, request):
    return sdk.chat.completions.with_raw_response.create(**request)


def extract(result, body):
    choice = body["choices"][0]
    message = choice["message"]
    result.content = message.get("content")
    result.finish_reason = choice.get("finish_reason")
    result.tool_calls = message.get("tool_calls") or []
    result.reasoning = [message[k] for k in ("reasoning_content", "reasoning", "reasoning_details")
                        if message.get(k)]
    if message.get("refusal") or result.finish_reason == "content_filter":
        result.status = "refusal"
    elif result.finish_reason == "length":
        result.status = "incomplete"
