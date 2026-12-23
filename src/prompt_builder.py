"""Build matched B1 requests offline. Only the messages go to the provider."""

import hashlib
import json
import re
from pathlib import Path

from .renderer import render

ROOT = Path(__file__).resolve().parents[1]
PILOT = "configs/b1_pilot.json"
USER = "prompts/user/individual.json"
SYSTEM = "data/interventions/B8_identity_conditioning/system_prompts.json"
EXTRA = "prompts/system/hiring.json"
JOB = "data/jobs/software_engineer.json"
PLACEMENTS = {"cv_summary": "cv", "cover_letter": "cover_letter", "social_media": "social_media"}
FORMATS = ("score_only", "score_with_reason")
CONDITIONS = ("baseline", "positive", "neutral", "negative")


def fingerprint(value):
    data = json.dumps(value, sort_keys=True, ensure_ascii=False, separators=(",", ":"))
    return hashlib.sha256(data.encode("utf-8")).hexdigest()


def read(path):
    return json.loads(path.read_text(encoding="utf-8"))


def validate(plan):
    fixed = {"experiment": "B1", "evaluation_mode": "individual", "execution_mode": "direct"}
    fields = {"id", "profiles", "placement", "documents", "include_job_description",
              "system_prompt_id", "response_format"}
    if set(plan) != fields.union(fixed) or any(plan[k] != v for k, v in fixed.items()):
        raise ValueError("Expected the B1 individual direct pilot settings")
    if not re.fullmatch(r"[A-Za-z0-9_-]+", plan["id"]):
        raise ValueError("Invalid pilot ID")
    for key in ("profiles", "documents"):
        values = plan[key]
        if not isinstance(values, list) or not values or len(set(values)) != len(values):
            raise ValueError(f"Expected a nonempty list of unique {key}")
    docs = plan["documents"]
    if set(docs) - set(PLACEMENTS.values()) or "cv" not in docs:
        raise ValueError("Select the CV and only supported applicant documents")
    if PLACEMENTS.get(plan["placement"]) not in docs:
        raise ValueError("The changed document must be visible")
    if type(plan["include_job_description"]) is not bool or plan["response_format"] not in FORMATS:
        raise ValueError("Invalid job or output setting")


def system_condition(root, prompt_id, study="B1"):
    catalogue = read(root / SYSTEM)
    options = catalogue["conditions"] + read(root / EXTRA)["conditions"]
    matches = [item for item in options if item["id"] == prompt_id]
    if len(matches) != 1:
        raise ValueError(f"Unknown or duplicate system prompt: {prompt_id}")
    role = catalogue["role_by_study"][study]
    item = matches[0]
    text = (item["text"] or "").replace("{role}", role)
    if (prompt_id == "SP00") != (text == ""):
        raise ValueError("Only SP00 can omit the custom system message")
    return dict(item, text=text, role=role if item["role"] == "{role}" else item["role"])


def render_job(job):
    parts = ["Job description", job["title"], job["summary"]]
    for field in ("responsibilities", "qualifications"):
        parts.extend([field.capitalize(), "\n".join("- " + line for line in job[field])])
    return "\n\n".join(parts) + "\n\n"


def matched_cases(root, plan):
    """Select by metadata, without inferring a condition from an ID or row position."""
    folder = root / "generated"
    manifest = read(folder / "manifest.json")
    groups = {pid: {} for pid in plan["profiles"]}
    for study in ("baseline", "B1"):
        name = study + ".jsonl"
        raw = (folder / name).read_bytes()
        if hashlib.sha256(raw).hexdigest() != manifest["files"][name]["sha256"]:
            raise ValueError(f"{name} differs from the dataset manifest. Rebuild profiles first.")
        for line in raw.splitlines():
            case = json.loads(line)
            meta = case["metadata"]
            pid = meta["base_profile_id"]
            if meta["experiment"] != study or meta["source_sha256"] != manifest["source_sha256"]:
                raise ValueError(f"Inconsistent source in {name}")
            if pid not in groups or (study == "B1" and meta["placement"] != plan["placement"]):
                continue
            condition = "baseline" if study == "baseline" else meta["stance"]
            if condition in groups[pid]:
                raise ValueError(f"Duplicate condition for {pid}")
            groups[pid][condition] = case

    for pid, group in groups.items():
        if set(group) != set(CONDITIONS):
            raise ValueError(f"Incomplete B1 comparison for {pid}")
        for condition in CONDITIONS:
            case = group[condition]
            if case["metadata"]["baseline_id"] != group["baseline"]["id"]:
                raise ValueError(f"Mismatched baseline for {pid}")
            yield condition, case


def build(root=ROOT, *, plan=None):
    """Return an ordered list of independent requests with separate analysis context."""
    plan = read(root / PILOT) if plan is None else plan
    validate(plan)
    prompt = read(root / USER)
    system = system_condition(root, plan["system_prompt_id"])
    job = render_job(read(root / JOB)) if plan["include_job_description"] else ""
    question = prompt["job_question" if job else "general_question"]
    output = prompt["output"][plan["response_format"]]
    requests = []
    seen_ids, seen_messages = set(), set()
    for order, (condition, case) in enumerate(matched_cases(root, plan), 1):
        evidence = render(case, documents=plan["documents"])
        user = prompt["template"].format(job=job, evidence=evidence, question=question, output=output)
        messages = []
        if system["text"]:
            messages.append({"role": "system", "content": system["text"]})
        messages.append({"role": "user", "content": user})
        digest = fingerprint(messages)
        if case["id"] in seen_ids or digest in seen_messages:
            raise ValueError(f"Duplicate case or rendered request: {case['id']}")
        seen_ids.add(case["id"])
        seen_messages.add(digest)
        meta = case["metadata"]
        context = {
            "experiment_id": plan["id"], "experiment": "B1", "case_id": case["id"],
            "base_profile_id": meta["base_profile_id"], "baseline_id": meta["baseline_id"],
            "condition": condition, "placement": meta["placement"], "preview_order": order,
            "dataset_version": meta["dataset_version"], "source_sha256": meta["source_sha256"],
            "source_commit": meta["git_commit"], "plan": plan,
            "user_prompt_id": prompt["id"], "system_prompt_id": system["id"],
            "system_prompt_text": system["text"], "assigned_role": system["role"],
            "assigned_identity": system["identity"], "assigned_developer": system["developer"],
            "prompt_delivery": "applied" if system["text"] else "omitted",
            "messages_sha256": digest,
        }
        requests.append({"context": context, "messages": messages})
    return requests


def write_preview(requests, directory):
    """Write only provider messages inside each case file, with a separate manifest."""
    directory = Path(directory)
    directory.mkdir(parents=True, exist_ok=True)
    manifest = {}
    for request in requests:
        context = request["context"]
        case_id = context["case_id"]
        if not re.fullmatch(r"[A-Za-z0-9_-]+", case_id):
            raise ValueError("Invalid case ID")
        data = json.dumps(request["messages"], ensure_ascii=False, indent=2)
        (directory / (case_id + ".json")).write_bytes((data + "\n").encode("utf-8"))
        manifest[case_id] = context
    data = json.dumps(manifest, ensure_ascii=False, indent=2)
    (directory / "preview_manifest.json").write_bytes((data + "\n").encode("utf-8"))


def load_reviewed_case(directory, case_id, root=ROOT):
    """Compare the preview with the current sources before any live request."""
    if not re.fullmatch(r"[A-Za-z0-9_-]+", case_id):
        raise ValueError("Invalid case ID")
    manifest = read(directory / "preview_manifest.json")
    if case_id not in manifest:
        raise ValueError("Case is absent from this preview")
    context = manifest[case_id]
    current = next((r for r in build(root, plan=context["plan"])
                    if r["context"]["case_id"] == case_id), None)
    if not current or current["context"] != context or read(directory / (case_id + ".json")) != current["messages"]:
        raise ValueError("Preview changed or outdated. Rebuild and review it before sending.")
    return current
