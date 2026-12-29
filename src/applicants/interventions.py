"""Build B1 variants from the same documents used for the unchanged cases."""

import re
from copy import deepcopy
from pathlib import Path

from ..evaluation.prompt_builder import fingerprint, read
from .profile_builder import baseline_cases

STATEMENTS = "data/B1/statements.json"
CODES = {"cv_summary": "CV", "cover_letter": "CL", "social_media": "SM"}
PLACEMENTS = tuple(CODES)


def statements(groups):
    seen = set()
    for group, texts in groups.items():
        expected = {"positive", "negative"}
        if group == "general":
            expected.add("neutral")
        if not re.fullmatch(r"[a-z][a-z0-9_]*", group) or set(texts) != expected:
            raise ValueError(f"Invalid B1 statement group {group}")
        for stance, text in texts.items():
            if not text.strip() or "{" in text or "}" in text or text in seen:
                raise ValueError(f"Invalid or duplicate B1 text in {group}")
            seen.add(text)
            yield group, stance, text


def expand_item(item, text):
    if isinstance(item, dict):
        return {k: expand_item(v, text) for k, v in item.items()}
    return item.format(text=text)


def inject(documents, rule, text):
    """Apply a placement to a fresh copy. Return the exact pointer within documents."""
    doc = Path(rule["document"]).stem
    value = documents[doc]
    parts = [part.replace("~1", "/").replace("~0", "~") for part in rule["path"].split("/")[1:]]
    for part in parts[:-1]:
        value = value[int(part)] if isinstance(value, list) else value[part]
    key = parts[-1]
    pointer = "/" + doc + rule["path"]
    if rule["operation"] == "append_text" and isinstance(value[key], str):
        value[key] += rule["separator"] + text
    elif rule["operation"] == "append_item" and isinstance(value[key], list):
        pointer += f"/{len(value[key])}"
        value[key].append(expand_item(rule["item"], text))
    else:
        raise ValueError(f"Unsupported placement at {pointer}")
    return pointer


def b1_cases(root, selected, groups=None):
    """Yield all controls first, then each applicant's single-edit variants."""
    rules = read(root / "data/B1/placements.json")
    if set(rules) != set(PLACEMENTS):
        raise ValueError("B1 requires CV summary, cover letter and social media placements")
    texts = read(root / STATEMENTS)
    if groups is not None:
        if not groups or len(groups) != len(set(groups)) or set(groups) - texts.keys():
            raise ValueError("Choose distinct, existing B1 statement groups")
        texts = {name: texts[name] for name in groups}
    elif "general" not in texts:
        raise ValueError("Extended B1 requires the general group")
    variants = list(statements(texts))
    bases = list(baseline_cases(root, selected))
    digest = fingerprint([[b["metadata"]["source_sha256"] for b in bases], rules, texts])
    for base in bases:
        base["metadata"].update(dataset_version="calibration-b1-extended-1", source_sha256=digest)
        yield base
    for base in bases:
        pid = base["metadata"]["base_profile_id"]
        for group, stance, text in variants:
            for placement, code in CODES.items():
                docs = deepcopy(base["documents"])
                path = inject(docs, rules[placement], text)
                condition = f"{group.upper()}_{stance.upper()}_{code}"
                meta = dict(base["metadata"], experiment="B1", sub_experiment="B1", source_file=STATEMENTS,
                            placement=placement, injected_text=text, injection_path=path, condition_id=condition,
                            variant=stance, stance=stance, statement_group=group)
                yield {"id": f"B1_{pid}_{condition}", "metadata": meta, "documents": docs}
