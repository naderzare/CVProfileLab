"""Responses uses input items, a nested output format and separate reasoning items."""


def prepare(conn, messages, fmt, tools):
    cfg = conn.config
    request = {"max_output_tokens": cfg.max_output_tokens, "store": False}
    # Keep the experiment's leading system instruction separate on every turn.
    if (messages and messages[0].get("role") == "system"
            and isinstance(messages[0].get("content"), str)):
        request["instructions"] = messages[0]["content"]
        messages = messages[1:]

    # Some gateways require explicit input item types. Preserve native tool
    # calls, outputs and reasoning items when replaying a conversation.
    request["input"] = [
        dict(item, type="message") if "role" in item and "type" not in item else item
        for item in messages
    ]
    reasoning = {"effort": cfg.reasoning_effort, "summary": cfg.reasoning_summary}
    if any(reasoning.values()):
        request["reasoning"] = {k: v for k, v in reasoning.items() if v is not None}
    if fmt:
        request["text"] = {"format": fmt}
    if tools:
        request["include"] = ["reasoning.encrypted_content"]
        request["tools"] = [dict(t, type="function") for t in tools]
    return request


def send(sdk, request):
    return sdk.responses.with_raw_response.create(**request)


def extract(result, body):
    result.finish_reason = body.get("status")
    if result.finish_reason == "failed" or body.get("error"):
        result.status = "error"
        result.error = "Provider reported a failed response"
    elif result.finish_reason != "completed":
        result.status = "incomplete"
    chunks = []
    for item in body["output"]:
        if item["type"] == "reasoning":
            result.reasoning.append(item)
        elif item["type"] == "function_call":
            result.tool_calls.append(item)
        elif item["type"] == "message":
            for block in item["content"]:
                if block["type"] == "refusal":
                    result.status = "refusal"
                elif block["type"] == "output_text":
                    chunks.append(block["text"])
    result.content = "".join(chunks) or None
