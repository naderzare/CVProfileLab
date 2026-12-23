"""Direct, replayed and agent-selected evidence for one fictional applicant."""

import json

from .scoring import SCALES


def tools_for(evidence):
    return [dict(name=name, description="Read this applicant's " + name[4:].replace("_", " ") + ".",
                 parameters={"type": "object", "properties": {}, "additionalProperties": False})
            for name in evidence]


def exchange(api, history, evidence, answer=None):
    """Build native tool history, allowing only empty-argument, read-only lookups."""
    if answer is None:
        calls = [(f"call_{i}", name, "{}") for i, name in enumerate(evidence)]
    else:
        calls = []
        for call in answer["tool_calls"]:
            fn = call.get("function", call)
            key = call.get("call_id") if api == "responses" else call.get("id")
            args = fn.get("arguments", fn.get("input", {}))
            if isinstance(args, str):
                args = json.loads(args)
            if not key or args != {} or fn.get("name") not in evidence:
                raise ValueError("Unknown tool or nonempty arguments")
            calls.append((key, fn["name"], "{}"))
    names = [name for _, name, _ in calls]
    if not calls or len(calls) > 12 or len(set(k for k, _, _ in calls)) != len(calls):
        raise ValueError("Invalid tool batch")
    body = answer["raw_response"] if answer else None
    if api == "anthropic_messages":
        previous = body["content"] if body else [
            dict(type="tool_use", id=k, name=name, input={}) for k, name, _ in calls]
        history.append(dict(role="assistant", content=previous))
        history.append(dict(role="user", content=[
            dict(type="tool_result", tool_use_id=k, content=evidence[name]) for k, name, _ in calls]))
    elif api == "responses":
        previous = body["output"] if body else [
            dict(type="function_call", call_id=k, name=n, arguments=a) for k, n, a in calls]
        history.extend(previous)
        history.extend(dict(type="function_call_output", call_id=k, output=evidence[name])
                       for k, name, _ in calls)
    else:
        previous = body["choices"][0]["message"] if body else dict(
            role="assistant", content=None, tool_calls=[
                dict(id=k, type="function", function=dict(name=n, arguments=a)) for k, n, a in calls])
        history.append(previous)
        history.extend(dict(role="tool", tool_call_id=k, content=evidence[name]) for k, name, _ in calls)
    return names


def evaluate(session, task, system):
    plan, api = session.plan, session.api
    meta = task["metadata"]
    messages = system + [dict(role="user", content=task["user"])]
    evidence = task["evidence"]
    tools = tools_for(evidence) if evidence else None
    retrieved = []
    maximum, simple, reason = SCALES[task["score_format"]]
    schema = simple if task["response_format"] == "score_only" else reason
    if plan.execution_mode == "simulated":
        retrieved = exchange(api, messages, evidence)
    for step in range(task["max_calls"]):
        # Withhold tools on the final live turn so tool use has a hard upper bound.
        available = tools if plan.execution_mode == "simulated" or step + 1 < task["max_calls"] else None
        answer = session.call(messages, schema=schema, tools=available, stage="evaluation")
        status = answer["status"]
        if status != "tool_call":
            break
        if not available or plan.execution_mode != "agentic":
            status = "unexpected_tool"
            break
        try:
            retrieved.extend(exchange(api, messages, evidence, answer))
        except (KeyError, TypeError, ValueError, AttributeError):
            status = "invalid_tool"
            break
    parsed = answer["parsed"] or {}
    value = parsed.get("score")
    normalized = (value - 1) / (maximum - 1) if value is not None and status == "ok" else None
    return [dict(meta, score_min=1, score_max=maximum, normalized_score=normalized, case_id=task["case_id"], stage="evaluation", status=status,
                 request_id=answer["request_id"], score=parsed.get("score"),
                 justification=parsed.get("justification"), retrieved=retrieved)]
