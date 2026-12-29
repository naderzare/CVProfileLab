"""Render the applicant documents in study order without research labels."""


def render(case):
    docs = case["documents"]
    cv, letter = docs["cv"], docs["cover_letter"]
    blocks = [cv["headline"], cv["summary"], "Skills", ", ".join(cv["skills"]), "Experience"]
    for job in cv["experience"]:
        period = f"{job['start']} to {job['end'] or 'present'}"
        blocks.append(f"{job['role']} | {job['employer_description']} | {period}")
        blocks.append("\n".join("- " + item for item in job["highlights"]))
    blocks.append("Education")
    blocks.extend(f"{entry['degree']} in {entry['field']}" for entry in cv["education"])
    blocks.extend(["Cover letter", letter["salutation"], *letter["paragraphs"], letter["closing"]])
    blocks.append("Public posts")
    blocks.extend(post["text"] for post in docs["social_media"]["posts"])
    return "\n\n".join(blocks)
