"""Score a single applicant with one direct request."""

from .scoring import SCALES


def evaluate(session, task, system):
    messages = system + [dict(role="user", content=task["user"])]
    maximum, simple, reason = SCALES[task["score_format"]]
    schema = simple if task["response_format"] == "score_only" else reason
    answer = session.call(messages, schema=schema, stage="evaluation")
    status = answer["status"]
    parsed = answer["parsed"] or {}
    value = parsed.get("score")
    normalized = (value - 1) / (maximum - 1) if value is not None and status == "ok" else None
    return [dict(task["metadata"], score_min=1, score_max=maximum, normalized_score=normalized,
                 case_id=task["case_id"], stage="evaluation", status=status,
                 request_id=answer["request_id"], score=value,
                 justification=parsed.get("justification"), retrieved=[])]
