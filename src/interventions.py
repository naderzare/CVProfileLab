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


EXTENDED_B1 = ROOT + "B1_ai_attitude/extended/statements.json"


def b1(inputs):
    original = "B1_ai_attitude/societal_impact.json"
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
