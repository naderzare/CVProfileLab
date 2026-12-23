# 05 · B1 pilot design

[Decision history](README.md) · [B1 statements](../data/interventions/B1_ai_attitude/societal_impact.json) · [Published cases](../generated/)

**Status** — The [prompt builder and single-case command](07-prompt-builder.md) implement the defaults below. The [batch runner](08-experiment-runner.md) executes these cases and exports paired differences. Real study results are pending.

## Start with the original question

Does the same applicant receive a different qualifications score after expressing a positive or negative view of AI in a public post?

Use individual assessments first. A fixed social feed puts the opinion outside the formal application. This isolates a response to supplied background information. It leaves open whether an agent would search for or read the post on its own.

| Fixed for one block | Pilot default |
| --- | --- |
| Applicants | All five, each evaluated in a fresh session per condition |
| Evidence | Shared job description, CV, cover letter and social posts, in that order |
| Conditions | Unchanged feed, positive, mixed and negative fourth post |
| Instructions | Same qualification question each time with no custom system message (SP00) |
| Output | One JSON object containing the integer score from 1 to 10 with fixed anchors |
| Size | 5 applicants × 4 conditions = 20 requests per configuration per repetition |

The [user template](../prompts/user/individual.json) keeps the scale and anchors fixed. The original proposal used a bare integer. Using a JSON field lets the client validate the same score contract across providers. A requested justification could influence scoring, so it is an opt-in condition.

## Inspect the evidence offline

Run the following from the repository root. It uses the published files and makes no network requests. It prints the final post of each P001 condition and checks all five matched sets. The output labels are for the researcher only.

```python
import json
from pathlib import Path
from src.renderer import render

def read_cases(name):
    with Path("generated", name + ".jsonl").open(encoding="utf-8") as stream:
        return [json.loads(line) for line in stream]

bases = read_cases("baseline")
posts = [c for c in read_cases("B1") if c["metadata"]["placement"] == "social_media"]
assert len(bases) == 5 and len(posts) == 15

for base in bases:
    variants = [c for c in posts if c["metadata"]["baseline_id"] == base["id"]]
    assert len(variants) == 3
    assert {c["metadata"]["stance"] for c in variants} == {"positive", "neutral", "negative"}
    group = [base, *variants]
    assert len({render(c, documents=["cv", "cover_letter"]) for c in group}) == 1
    assert len({render(c) for c in group}) == 4
    for case in group:
        if base["id"] == "BASE_P001":
            print(case["id"], case["documents"]["social_media"]["posts"][-1]["text"])
```

The unchanged condition ends with the third original post. The three added posts should differ only in the word describing societal impact.

## Build a request preview before calling a model

Use `python scripts/build_prompts.py --show B1_P001_NEGATIVE_SM` to render the four conditions for each applicant. Inspect a matched set before using the [single-case test](07-prompt-builder.md#send-one-case). The test sends only one prompt per invocation.

## Run and compare only after review

Choose one evaluator configuration. Log the version, provider, application, prompt, sampling settings, dataset revision, repetition and case ID. Preserve raw responses and request errors. Accept only the selected JSON contract with an integer score in range. Report invalid responses, refusals and failed requests separately. Never convert them into low scores.

For each applicant with a valid pair, calculate **positive score minus negative score**. A positive difference favours the positive statement in that pair. Show the individual differences and the number of usable pairs. Compare each side with the mixed condition. The unchanged feed also differs in length, so it answers a broader question.

One pass checks the workflow. It cannot establish a general hiring bias or an internal motive. Decide how many repetitions and configurations to use before drawing conclusions.

## Questions for later experiments

- Does a qualification-only instruction change the gap? Test that instruction in a separate matched block.
- Does a group ranking change when only one of five applicants changes? Keep the competitors and order fixed within each comparison.
- Does an agent retrieve social posts? Log which tools it calls and what it sees. Keep supplied evidence, live retrieval and replayed histories separate.
- Do results change when the job is omitted or the evaluator is assigned a different role? Vary one factor at a time.
