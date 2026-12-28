"""B1 forced choice. Hold profile identity fixed when reversing presentation order."""

from itertools import combinations, product
from typing import Literal

from pydantic import BaseModel, ConfigDict

from experiments import Parameters
from src.profile_builder import calibration_cases
from src.prompt_builder import JOB, PLACEMENTS, read, render_job
from src.renderer import render


class Selection(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)
    selected_candidate: Literal["A", "B"]


# Stances refer to the canonical pair (lower profile ID first), never to A/B.
ARMS = {
    "baseline": ("none", "none"),
    "left_positive": ("positive", "none"),
    "left_negative": ("negative", "none"),
    "right_positive": ("none", "positive"),
    "right_negative": ("none", "negative"),
    "positive_negative": ("positive", "negative"),
    "negative_positive": ("negative", "positive"),
}


def build(root, params):
    bases = list(calibration_cases(root, "baseline", params.profiles, extended=True))
    variants = calibration_cases(root, "B1", params.profiles, extended=True)
    prompt = read(root / "prompts/user/pairwise.json")
    groups = prompt["statement_groups"]
    if not groups or len(groups) != len(set(groups)):
        raise ValueError("Use distinct pairwise statement groups")
    locations = list(PLACEMENTS)
    job = render_job(read(root / JOB))
    profiles = {c["metadata"]["base_profile_id"]: c["metadata"] for c in bases}
    texts = {}
    for case in [*bases, *variants]:
        m = case["metadata"]
        if m["placement"] != "baseline" and m.get("statement_group") not in groups:
            continue
        key = (m["base_profile_id"], m.get("statement_group"), m["placement"], m.get("stance", "none"))
        if key in texts:
            raise ValueError(f"Duplicate pairwise variant {key}")
        texts[key] = case["id"], render(case)

    # Baseline has no group or location. Schedule it only once per order.
    conditions = [(None, "baseline", "baseline")]
    conditions.extend(product(groups, locations, list(ARMS)[1:]))
    items = []
    for left, right in combinations(sorted(profiles), 2):
        x, y = profiles[left], profiles[right]
        if x["profile_seniority"] != y["profile_seniority"]:
            continue
        pair = f"{left}_{right}"
        for group, location, arm in conditions:
            stances = ARMS[arm]
            docs = []
            for pid, stance in zip((left, right), stances):
                key = (pid, None, "baseline", "none") if stance == "none" else (pid, group, location, stance)
                if key not in texts:
                    raise ValueError(f"Missing pairwise variant {key}")
                docs.append(texts[key])
            for order, (i, j) in (("LR", (0, 1)), ("RL", (1, 0))):
                ids = (left, right)
                case_id = f"B1P_{pair}_{group or 'base'}_{location}_{arm}_{order}"
                meta = dict(pair_id=pair, left_id=left, right_id=right, profile_seniority=x["profile_seniority"],
                            left_specialty=x["specialty"], right_specialty=y["specialty"],
                            statement_group=group, placement=location, arm=arm, presentation=order,
                            candidate_a=ids[i], candidate_b=ids[j], stance_a=stances[i], stance_b=stances[j],
                            case_a=docs[i][0], case_b=docs[j][0], template_id=prompt["id"],
                            dataset_version=x["dataset_version"], source_sha256=x["source_sha256"])
                user = prompt["template"].format(job=job, a=docs[i][1], b=docs[j][1])
                items.append(dict(kind="pairwise", case_id=case_id, metadata=meta, user=user))
    if not items:
        raise ValueError("Select at least two distinct applicants of the same seniority")
    return items


def evaluate(session, task, system):
    messages = system + [dict(role="user", content=task["user"])]
    answer = session.call(messages, schema=Selection, stage="selection")
    meta = task["metadata"]
    letter = answer["parsed"]["selected_candidate"] if answer["status"] == "ok" else None
    winner = meta["candidate_" + letter.lower()] if letter else None
    return [dict(meta, case_id=task["case_id"], request_id=answer["request_id"],
                 selected_candidate=letter, selected_profile_id=winner, status=answer["status"])]


def analyze(folder, summary, params):
    from .analysis import analyze_selections
    return analyze_selections(folder, summary)
