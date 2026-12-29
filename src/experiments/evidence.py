"""Score a single applicant with one direct request."""

from itertools import product

from ..prompt_builder import JOB, USER, read, render_job
from ..renderer import render
from .scoring import SCALES, scoring_prompt


def score_cases(root, cases, scales, responses):
    template = read(root / USER)
    scoring = read(root / "prompts/user/scoring.json")
    job = render_job(read(root / JOB))
    for case, fmt, response in product(cases, scales, responses):
        question, output = scoring_prompt(scoring, fmt, response)
        text = template["template"].format(job=job, evidence=render(case), question=question, output=output)
        yield dict(kind="hiring", case_id=case["id"], metadata=case["metadata"],
                   user=text, template_id=scoring["id"], evidence=None,
                   score_format=fmt, response_format=response, profile_set="calibration")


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
