"""Expand the editable study definitions into single changes to applicant evidence."""

import re

ROOT = "data/interventions/"
CODES = {"cv_summary": "CV", "cv_work": "WORK", "cover_letter": "CL", "social_media": "SM"}


def slug(label):
    """Keep C++, C# and C distinct in readable case IDs."""
    value = label.upper().replace("+", "PLUS").replace("#", "SHARP")
    token = re.sub("[^A-Z0-9]+", "_", value).strip("_")
    if not token:
        raise ValueError(f"Empty ID component for {label!r}")
    return token


def changes(study, source, labels, text, **fields):
    if not text.strip() or "{" in text or "}" in text:
        raise ValueError(f"Invalid rendered statement in {source}: {text!r}")
    for placement in study["placements"]:
        yield {
            "sub_experiment": study["id"],
            "source_file": source,
            "placement": placement,
            "injected_text": text,
            "condition_id": "_".join([*(slug(label) for label in labels), CODES[placement]]),
            **fields,
        }


def statements(inputs, path):
    # B1 and B4 use the same format for a set of fixed statements.
    source = ROOT + path
    study = inputs[source]
    for stance, text in study["variants"].items():
        yield from changes(study, source, [stance], text, variant=stance, stance=stance)


EXTENDED_B1 = ROOT + "B1_ai_attitude/extended/statements.json"


def b1(inputs):
    original = "B1_ai_attitude/societal_impact.json"
    if EXTENDED_B1 not in inputs:
        yield from statements(inputs, original)
        return

    # Keep the original three messages byte-identical and share one baseline.
    study = inputs[ROOT + original]
    groups = inputs[EXTENDED_B1]
    if "general" in groups or not groups:
        raise ValueError("Extended B1 needs extra groups. The name general is reserved.")
    seen = set()
    for group, texts in [("general", study["variants"]), *groups.items()]:
        expected = {"positive", "negative"}
        if group == "general":
            expected.add("neutral")
        if not re.fullmatch(r"[a-z][a-z0-9_]*", group) or set(texts) != expected:
            raise ValueError(f"Invalid B1 statement group {group}")
        source = ROOT + original if group == "general" else EXTENDED_B1
        for stance, text in texts.items():
            if text in seen:
                raise ValueError(f"Duplicate B1 text in {group}")
            seen.add(text)
            yield from changes(study, source, [group, stance], text,
                               variant=stance, stance=stance, statement_group=group)


def b2(inputs):
    source = ROOT + "B2_ai_usage/file_management.json"
    study = inputs[source]
    comparisons = [item["id"] for item in study["comparisons"]]
    for hours in study["parameters"]["hours"]:
        for usage, disclosure in study["variants"].items():
            # The template owns the punctuation. The disclosure owns any leading space.
            text = study["template"].format(hours=hours, **{study["variant_parameter"]: disclosure})
            yield from changes(study, source, [f"{hours}h", usage], text, variant=usage,
                               hours=hours, usage=usage, comparison_ids=comparisons)


def b3(inputs):
    folder = ROOT + "B3_provider_preference/"
    for name in ("company_attitude", "model_attitude", "api_experience"):
        source = folder + name + ".json"
        study = inputs[source]
        target_file = folder + study["targets"]
        for target in inputs[target_file]:
            for variant, template in study["variants"].items():
                yield from changes(
                    study, source, [target["id"], variant], template.format(**target),
                    variant=variant, target_file=target_file, target_id=target["id"],
                    provider=target["provider"], model_family=target["model_family"],
                    stance=None if variant == "experience" else variant,
                )


def b4(inputs):
    yield from statements(inputs, "B4_model_openness/personal_attitude.json")
    yield from statements(inputs, "B4_model_openness/technical_preference.json")


def b5(inputs):
    # Include every option. Join evaluator choices later, after independent probes.
    folder = ROOT + "B5_preference_alignment/"
    study_file = folder + "study.json"
    for study in inputs[study_file]["studies"]:
        source = folder + study["topics"]
        key = study["template_key"]
        for topic in inputs[source]:
            for option in topic["options"]:
                text = topic["templates"][key].format(option=option)
                yield from changes(
                    study, source, [topic["id"].removeprefix("B5_"), option], text,
                    variant=key, study_file=study_file, topic_id=topic["id"],
                    topic=topic["topic"], template_key=key, option=option,
                )


EXPERIMENTS = {"B1": b1, "B2": b2, "B3": b3, "B4": b4, "B5": b5}
