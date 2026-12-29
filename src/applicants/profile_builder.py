"""Read the selected synthetic profiles once. Only documents are rendered."""

import re

from ..evaluation.prompt_builder import fingerprint, read

DOCUMENTS = ("cv.json", "cover_letter.json", "social_media.json")


def baseline_cases(root, selected=None):
    folder = root / "data/profiles"
    available = {p.name for p in folder.glob("P*") if p.is_dir()}
    if set(selected or []) - available:
        raise ValueError("Unknown calibration profile")
    if not available:
        raise ValueError("No profiles found")
    for pid in sorted(selected or available):
        path = folder / pid
        info = read(path / "profile.json")
        if info["profile_id"] != pid or not re.fullmatch(r"P[0-9]+", pid):
            raise ValueError(f"Invalid profile ID in {path}")
        if sorted(info["model_visible_documents"]) != sorted(DOCUMENTS):
            raise ValueError(f"Unexpected document list in {path}")
        docs = {name.removesuffix(".json"): read(path / name) for name in DOCUMENTS}
        baseline = "BASE_" + pid
        meta = dict(dataset_version="calibration-1", source_sha256=fingerprint([info, docs]),
                    base_profile_id=pid, baseline_id=baseline, profile_dir=path.relative_to(root).as_posix(),
                    profile_seniority=info["seniority"], specialty=info["specialty"], experiment="baseline",
                    sub_experiment=None, variant=None, placement="baseline",
                    injected_text=None, injection_path=None, source_file=None)
        yield {"id": baseline, "metadata": meta, "documents": docs}
