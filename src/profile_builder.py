"""Build cases directly from calibration profiles."""

import hashlib
import json
import re
from copy import deepcopy
from pathlib import Path

from .interventions import EXPERIMENTS, EXTENDED_B1, ROOT

PROJECT = Path(__file__).resolve().parents[1]
DOCUMENTS = ("cv.json", "cover_letter.json", "social_media.json")


def sha256(data):
    return hashlib.sha256(data).hexdigest()


def read_inputs(root, directory="data/calibration", *, extended=False):
    """Read the same source set for full and filtered runs, including on Windows."""
    files = {}
    hashes = {}
    patterns = [directory + "/P*/*.json", ROOT + "placements.json", ROOT + "B[1-5]_*/*.json"]
    if extended:
        if not (root / EXTENDED_B1).is_file():
            raise ValueError("Missing extended B1 statements")
        patterns.append(EXTENDED_B1)
    for pattern in patterns:
        for path in sorted(root.glob(pattern)):
            name = path.relative_to(root).as_posix()
            content = path.read_text(encoding="utf-8")  # Normalize CRLF to LF.
            files[name] = json.loads(content)
            hashes[name] = sha256(content.encode("utf-8"))
    digest = sha256(json.dumps(hashes, sort_keys=True).encode("utf-8"))
    return files, hashes, digest


def load_profiles(inputs, directory="data/calibration"):
    profiles = {}
    for folder in sorted({name.split("/")[2] for name in inputs if name.startswith(directory + "/")}):
        prefix = f"{directory}/{folder}/"
        info = inputs[prefix + "profile.json"]
        if info["profile_id"] != folder or not re.fullmatch(r"P[0-9]+", folder):
            raise ValueError(f"Invalid profile ID in {prefix}")
        if sorted(info["model_visible_documents"]) != sorted(DOCUMENTS):
            raise ValueError(f"Unexpected document list in {prefix}")
        profiles[folder] = {Path(name).stem: inputs[prefix + name] for name in DOCUMENTS}
    if not profiles:
        raise ValueError("No profiles found")
    return profiles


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


def cases(profiles, inputs, revision, experiment, directory="data/calibration"):
    rules = inputs[ROOT + "placements.json"]
    conditions = list(EXPERIMENTS[experiment](inputs)) if experiment != "baseline" else []
    for pid, base in profiles.items():
        baseline = "BASE_" + pid
        common = dict(revision, base_profile_id=pid, baseline_id=baseline,
                      profile_dir=f"{directory}/{pid}", experiment=experiment)
        if experiment == "baseline":
            meta = dict(common, sub_experiment=None, variant=None, placement="baseline",
                        injected_text=None, injection_path=None, source_file=None)
            yield {"id": baseline, "metadata": meta, "documents": base}
        for condition in conditions:
            docs = deepcopy(base)
            rule = rules[condition["placement"]]
            path = inject(docs, rule, condition["injected_text"])
            meta = dict(common, **condition, injection_path=path)
            case_id = f"{meta['sub_experiment']}_{pid}_{meta['condition_id']}"
            yield {"id": case_id, "metadata": meta, "documents": docs}


def calibration_cases(root, experiment, selected=None, *, extended=False):
    """Select calibration applicants and annotate their seniority and specialty."""
    directory = "data/calibration"
    inputs, _, digest = read_inputs(root, directory, extended=extended)
    profiles = load_profiles(inputs, directory)
    if set(selected or []) - profiles.keys():
        raise ValueError("Unknown calibration profile")
    if selected:
        profiles = {k: v for k, v in profiles.items() if k in selected}
    revision = dict(dataset_version="calibration-b1-extended-1" if extended else "calibration-1",
                    source_sha256=digest, git_commit=None)
    for case in cases(profiles, inputs, revision, experiment, directory):
        meta = case["metadata"]
        info = inputs[meta["profile_dir"] + "/profile.json"]
        meta["profile_seniority"] = info["seniority"]
        meta["specialty"] = info["specialty"]
        yield case


