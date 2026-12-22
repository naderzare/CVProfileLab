"""Translate a single request and extract model-visible output without extra calls."""

from . import anthropic, chat_completions, responses

ADAPTERS = {
    "chat_completions": chat_completions,
    "responses": responses,
    "anthropic_messages": anthropic,
}


def output_format(mode, schema):
    if mode == "native_schema":
        return {"type": "json_schema", "name": schema.__name__,
                "schema": schema.model_json_schema(), "strict": True}
    if mode == "json_mode":
        return {"type": "json_object"}
    return None
