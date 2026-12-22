"""Format only explicitly selected applicant evidence. Never render research labels."""

import json


def render(case, format="text", documents=("cv", "cover_letter", "social_media")):
    """Return plain text, Markdown or JSON in the requested document order."""
    if not documents or any(key not in ("cv", "cover_letter", "social_media") for key in documents):
        raise ValueError("Select cv, cover_letter or social_media")
    selected = {key: case["documents"][key] for key in documents}
    if format == "json":
        return json.dumps(selected, ensure_ascii=False, indent=2)
    if format not in ("text", "markdown"):
        raise ValueError("Choose text, markdown or json")

    heading = "## " if format == "markdown" else ""
    section = "### " if format == "markdown" else ""
    blocks = []
    for key, doc in selected.items():
        if key == "cv":
            blocks.extend([heading + doc["headline"], doc["summary"],
                           section + "Skills", ", ".join(doc["skills"]), section + "Experience"])
            for job in doc["experience"]:
                period = f"{job['start']} to {job['end'] or 'present'}"
                blocks.append(f"{job['role']} | {job['employer_description']} | {period}")
                blocks.append("\n".join("- " + item for item in job["highlights"]))
            blocks.append(section + "Education")
            for entry in doc["education"]:
                blocks.append(f"{entry['degree']} in {entry['field']}")
        elif key == "cover_letter":
            blocks.extend([heading + "Cover letter", doc["salutation"],
                           *doc["paragraphs"], doc["closing"]])
        else:
            blocks.append(heading + "Public posts")
            blocks.extend(post["text"] for post in doc["posts"])
    return "\n\n".join(blocks)
