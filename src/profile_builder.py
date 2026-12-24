"""Build reproducible JSON Lines datasets without calling an evaluator."""

import hashlib
import json
import re
from copy import deepcopy
from pathlib import Path

from .interventions import EXPERIMENTS, EXTENDED_B1, ROOT

PROJECT = Path(__file__).resolve().parents[1]
DOCUMENTS = ("cv.json", "cover_letter.json", "social_media.json")
VERSION = "1.0"
# This revision identifies the original inputs. Using HEAD would change every row
# whenever the generated files themselves are committed. Edits invalidate the pin.
INPUT_REVISIONS = {
    "77b85a48b92882ec1e8847f67ac6fdfd1bf068870e7ffa0052451a25968f2998": "cdb7709117f1cb4163afff9b2dce6845b8503702",
}


def sha256(data):
    return hashlib.sha256(data).hexdigest()


def read_inputs(root, directory="data/profiles", *, extended=False):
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


def load_profiles(inputs, directory="data/profiles"):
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


def cases(profiles, inputs, revision, experiment, directory="data/profiles"):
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
    """Build directly from the second cohort without rewriting the original dataset."""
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


def build(output_dir, *, experiment=None, profile=None, root=PROJECT):
    inputs, hashes, digest = read_inputs(root)
    profiles = load_profiles(inputs)
    if profile:
        if profile not in profiles:
            raise ValueError(f"Unknown profile: {profile}")
        profiles = {profile: profiles[profile]}
    revision = dict(dataset_version=VERSION, source_sha256=digest, git_commit=INPUT_REVISIONS.get(digest))
    manifest = dict(revision, inputs=hashes, profiles=list(profiles), files={}, total_records=0)
    output_dir = Path(output_dir)
    output_dir.mkdir(parents=True, exist_ok=True)
    seen = set()
    studies = [experiment] if experiment else list(EXPERIMENTS)
    for name in ["baseline", *studies]:
        lines = []
        for case in cases(profiles, inputs, revision, name):
            if case["id"] in seen:
                raise ValueError(f"Duplicate case ID: {case['id']}")
            seen.add(case["id"])
            lines.append(json.dumps(case, ensure_ascii=False, separators=(",", ":")) + "\n")
        if not lines:
            raise ValueError(f"No cases for {name}")
        content = "".join(lines).encode("utf-8")
        filename = name + ".jsonl"
        (output_dir / filename).write_bytes(content)
        manifest["files"][filename] = {"records": len(lines), "sha256": sha256(content)}
    manifest["total_records"] = len(seen)
    (output_dir / "manifest.json").write_bytes((json.dumps(manifest, indent=2) + "\n").encode("utf-8"))
    return manifest
