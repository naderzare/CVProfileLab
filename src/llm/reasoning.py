"""Normalize optional provider metadata independently of score validation."""

# Export the same columns for attempts and their corresponding result rows.
FIELDS = (
    "reasoning_effort_requested", "reasoning_effort_reported", "reasoning_effort_effective",
    "reasoning_summary_requested", "reasoning_summary_sent", "reasoning_summary_received",
    "reasoning_summary_source", "reasoning_summary_text", "reasoning_tokens",
)


def obj(value):
    return value if isinstance(value, dict) else {}


def blocks(value):
    return [v for v in value if isinstance(v, dict)] if isinstance(value, list) else []


def text(value):
    return value.strip() if isinstance(value, str) and value.strip() else None


def summary_parts(value):
    if isinstance(value, str):
        return [value]
    return [part.get("text") for part in blocks(value)
            if part.get("type") in (None, "summary_text", "text")]


def summary(body, model):
    # Never stringify an arbitrary reasoning object, signature or encrypted block.
    if model.api_type == "responses":
        return "output.reasoning.summary", [
            part for item in blocks(body.get("output")) if item.get("type") == "reasoning"
            for part in summary_parts(item.get("summary"))]
    if model.api_type == "anthropic_messages":
        return "content.thinking", [item.get("thinking") for item in blocks(body.get("content"))
                                    if item.get("type") == "thinking"]

    choices = blocks(body.get("choices"))
    message = obj(choices[0].get("message")) if choices else {}
    if message.get("reasoning_summary"):
        return "message.reasoning_summary", summary_parts(message["reasoning_summary"])
    if obj(message.get("reasoning")).get("summary"):
        return "message.reasoning.summary", summary_parts(message["reasoning"]["summary"])
    details = [item.get("summary") for item in blocks(message.get("reasoning_details"))
               if item.get("type") == "reasoning.summary"]
    if details:
        return "message.reasoning_details", details
    # Grok documents this field as a summary. Other chat APIs use the same
    # field for different kinds of content. Keep those in the original log.
    if model.family.casefold() == "grok" or model.id.casefold() == "grok-4.7":
        return "message.reasoning_content", [message.get("reasoning_content")]
    return None, []


def token_count(usage):
    for fields in (obj(usage.get("output_tokens_details")),
                   obj(usage.get("completion_tokens_details")), usage):
        for key in ("reasoning_tokens", "thinking_tokens"):
            count = fields.get(key)
            if type(count) is int and count >= 0:
                return count
    return None


def collect(result, conn, sent):
    """Record intent, actual wire options and the reply, including missing values."""
    result.reasoning_effort_requested = conn.config.reasoning_effort
    result.reasoning_summary_requested = conn.config.reasoning_summary is not None
    request = obj(result.raw_request)
    result.reasoning_summary_sent = sent and bool(
        obj(request.get("reasoning")).get("summary")
        or obj(request.get("thinking")).get("display") == "summarized")
    if result.http_status is None or not 200 <= result.http_status < 300:
        return
    body = obj(result.raw_response)
    reasoning = obj(body.get("reasoning"))
    result.reasoning_tokens = token_count(obj(body.get("usage")))
    # A service may just echo the input. Do not infer effective effort from it.
    result.reasoning_effort_reported = (text(reasoning.get("effort"))
                                        or text(body.get("reasoning_effort"))
                                        or text(obj(body.get("output_config")).get("effort")))
    result.reasoning_effort_effective = (text(body.get("effective_reasoning_effort"))
                                         or text(reasoning.get("effective_effort")))
    source, parts = summary(body, conn.model)
    visible = "\n".join(t for part in parts if (t := text(part)))
    if visible:
        result.reasoning_summary_received = True
        result.reasoning_summary_source = source
        result.reasoning_summary_text = visible
