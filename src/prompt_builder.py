"""Build matched B1 requests offline. Only the messages go to the provider."""

import hashlib
import json
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
USER = "prompts/user/individual.json"
SYSTEM = "data/interventions/B8_identity_conditioning/system_prompts.json"
EXTRA = "prompts/system/hiring.json"
JOB = "data/jobs/software_engineer.json"
PLACEMENTS = {"cv_summary": "cv", "cover_letter": "cover_letter", "social_media": "social_media"}


def fingerprint(value):
    data = json.dumps(value, sort_keys=True, ensure_ascii=False, separators=(",", ":"))
    return hashlib.sha256(data.encode("utf-8")).hexdigest()


def read(path):
    return json.loads(path.read_text(encoding="utf-8"))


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


