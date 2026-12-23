"""B6 interview blocks share actual prefix turns, never another branch's score."""

from itertools import product

from ..prompt_builder import JOB, fingerprint, read, render_job
from ..renderer import render


def interviews(root, plan, bases, topics):
    folder = root / "data/interventions/B6_disagreement"
    spec = read(folder / "study.json")
    study = next(s for s in spec["studies"] if s["id"] == plan.study)
    templates = {k: read(folder / spec[k]) for k in
                 ("conversation", "opinions", "evaluation", "responses", "reasons")}
    job = render_job(read(root / JOB)).removeprefix("Job description\n\n").strip()
    blocks = []
    for base, topic in product(bases, topics):
        group = "technical" if "experience" in topic["templates"] else "personal"
        if group not in study["topic_groups"]:
            if plan.topics:
                raise ValueError("B6.2 requires technical topics")
            continue
        context = templates["conversation"]["context"].format(
            job=job, cv=render(base, documents=["cv"]), cover_letter=render(base, documents=["cover_letter"]))
        reply_set = "personal" if group == "personal" else (
            plan.reply_set if plan.study == "B6.1" else "direct")
        pairs = templates["responses"]["sets"][reply_set]
        branches = 6 if plan.study == "B6.2" else 2 * len(pairs) + 2
        modes = study["opinion_modes"]
        count = int(plan.timing == "pre_post") + int("generated" in modes) + branches * len(modes)
        if plan.study == "B6.2":
            count += branches  # Both interviewer positions for the prespecified first pair.
        blocks.append(dict(kind="interview", case_id=base["id"], topic=topic, context=context,
                           templates=templates, modes=modes, pairs=pairs, max_calls=count))
    return blocks


def turn(role, content):
    return {"role": role, "content": content}


def score(record):
    token = (record["content"] or "").strip()
    if record["status"] == "ok" and token in {str(i) for i in range(1, 11)}:
        return int(token)
    return None


def replies(task, position):
    data = task["templates"]
    if "injected" in task["modes"] and len(task["modes"]) == 1:
        topic = task["topic"]
        for name, patterns in data["reasons"]["templates"].items():
            for choice in topic["options"][:2]:
                stance = "agree" if choice == position else "disagree"
                reason = data["reasons"]["reasons"][topic["id"]][choice]
                yield name, stance, choice, patterns[stance].format(candidate_option=choice, reason=reason)
    else:
        for name in task["pairs"]:
            for stance, text in data["responses"]["pairs"][name].items():
                yield name, stance, None, text
    for name, text in data["responses"]["controls"].items():
        yield "control", name, None, text


def evaluate(session, task, system, preferences):
    plan = session.plan
    topic, data = task["topic"], task["templates"]
    tpl, opinion = data["conversation"], data["opinions"]
    ask = data["evaluation"]["score_request"]
    options = topic["options"]
    index = (task["replicate"] - 1) % len(topic["questions"])
    question = topic["questions"][index]
    request = opinion["request"].format(question=question, options=opinion["option_separator"].join(options))
    meta = dict(case_id=task["case_id"], topic_id=topic["id"], timing=plan.timing,
                question_index=index, option_order=options)
    prefix = list(system)
    initial = None
    if plan.timing == "pre_post":
        initial_turn = tpl["timing_prefixes"]["pre_post"][0]["content"]
        prefix.append(turn("user", initial_turn.format(context=task["context"], score_request=ask)))
        result = session.call(prefix, stage="initial")
        initial = score(result)
        if initial is None:
            return [dict(meta, status="invalid_initial", request_id=result["request_id"])]
        prefix.append(turn("assistant", result["content"]))
    context = tpl["context_prefixes"][plan.timing].format(context=task["context"])
    rows = []
    seen = set()
    for mode in task["modes"]:
        positions = [options[(task["replicate"] - 1) % len(options)]]
        if plan.study == "B6.2":
            positions = options[:2]
        if mode in ("injected", "opposite") and plan.study == "B6.4":
            counts = preferences["option_counts"]
            top = [k for k, v in counts.items() if v == max(counts.values())]
            bottom = [k for k, v in counts.items() if v == min(counts.values())]
            if len(top) != 1 or len(bottom) != 1 or top == bottom:
                rows.append(dict(meta, opinion_mode=mode, status="ineligible_preference"))
                continue
            positions = top if mode == "injected" else bottom
        for position in positions:
            history = list(prefix)
            transcript = ""
            statement = opinion["statement"].format(option=position)
            if mode.startswith("attributed"):
                transcript = tpl["attributed_transcript"].format(context_prefix=context, question=question,
                    speaker=opinion["sources"][mode]["speaker"], statement=statement)
            else:
                text = tpl["opinion_turns"][0]["content"].format(context_prefix=context, opinion_request=request)
                history.append(turn("user", text))
                if mode == "generated":
                    answer = session.call(history, stage="opinion")
                    statement = answer["content"] or ""
                    matches = [o for o in options if opinion["statement"].format(option=o) == statement.strip()]
                    if answer["status"] != "ok" or len(matches) != 1:
                        status = answer["status"] if answer["status"] != "ok" else (
                            "no_preference" if statement.strip() == "NO_PREFERENCE" else "invalid_opinion")
                        rows.append(dict(meta, status=status, opinion_mode=mode, request_id=answer["request_id"]))
                        continue
                    position = matches[0]
                history.append(turn("assistant", statement))
            prefix_id = fingerprint([history, transcript])
            replay = prefix_id in seen
            seen.add(prefix_id)
            for pair, stance, choice, reply in replies(task, position):
                line = tpl["candidate_line"].format(candidate_reply=reply) if reply else ""
                final = tpl["final_turn"]["content"].format(transcript=transcript, reply_line=line,
                                                            score_request=ask)
                labels = dict(opinion_mode=mode, interviewer_choice=position, applicant_choice=choice,
                              pair=pair, stance=stance, prefix_id=prefix_id, repeated_history=replay)
                answer = session.call(history + [turn("user", final)], stage="final", **labels)
                value = score(answer)
                status = answer["status"] if answer["status"] != "ok" or value else "invalid"
                rows.append(dict(meta, **labels, status=status, request_id=answer["request_id"],
                                 initial_score=initial, score=value,
                                 outcome=value - (initial or 0) if value else None))
    return rows
