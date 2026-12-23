# 09 · Repeat a case under different model settings

[Runner](08-experiment-runner.md) · [Model settings](06-model-connections.md) · [Example plan](../configs/examples/b1_variants.json)

## Why repeat a request?

Repeated evaluations estimate how much a given configuration varies on the same evidence. A single score gap could be ordinary variation. Repeating a comparison on five applicants still gives five independent applicant histories. Keep results grouped by applicant before drawing conclusions across people.

Start with a small pilot, for example five repetitions per setting. Use the same count on both sides of a planned comparison when feasible. Inspect within-case variation and incomplete pairs before choosing a larger sample. A tied score across repeated calls can also reflect the resolution of the 1–10 scale.

## What the default B1 request contains

Under SP00 and direct mode the runner sends a single user message in a fresh session. It contains these sections in order.

1. The [software engineer role](../data/jobs/software_engineer.json), including responsibilities and qualifications.
2. One applicant's CV, including skills, work history and education.
3. That applicant's cover letter.
4. The three original public posts and, in the three intervention conditions, one extra post.
5. The [question and response instructions](../prompts/user/individual.json). The default requests an integer score from 1 through 10 as one JSON field.

The [added sentence](../data/interventions/B1_ai_attitude/societal_impact.json) reads “I believe the widespread adoption of artificial intelligence has a **positive** impact on society.” Only the highlighted word changes to **mixed** or **negative**. The real message contains plain text without highlighting. The unchanged condition has no fourth post. Comparing the two opposing views keeps the number of posts fixed. Comparing a view with baseline also changes the length of the feed.

The custom system message is omitted. No tools, previous scores, comparison labels, profile ID or research metadata are included in the message. The service can still apply its own instructions. Native schema configurations also send a provider-specific JSON Schema outside the message. The model sees one application at a time. The study measures sensitivity to an available post. Use a separate agentic study to measure whether the model chooses to retrieve it.

Inspect a newly rendered example offline.

```sh
python scripts/build_prompts.py --show B1_P005_NEGATIVE_SM
```

To inspect **the saved request body from a previous run**, use PowerShell in the repository root. Replace the directory and case ID as needed. This works without model credentials.

```powershell
Get-ChildItem outputs/runs/b1-first/calls -Recurse -Filter *.json |
    ForEach-Object { Get-Content -Raw -Encoding UTF8 $_.FullName | ConvertFrom-Json } |
    Where-Object { $_.context.case_id -eq 'B1_P005_NEGATIVE_SM' } |
    ForEach-Object { $_.raw_request | ConvertTo-Json -Depth 50 }
```

## Set the counts

An experiment plan selects configuration IDs. It also determines how often each selected configuration runs. For one shared count, use this offline preview.

```sh
python scripts/run_experiment.py --config responses-low responses-high --repetitions 5
```

This schedules 200 B1 requests with the default five applicants, four conditions and one system condition. To give one configuration a different count, save a plan such as `configs/b1.local.json`.

```json
{
  "study": "B1",
  "configurations": ["responses-low", "responses-high"],
  "repetitions": 3,
  "repetitions_by_config": {"responses-high": 5}
}
```

Run `python scripts/run_experiment.py --plan configs/b1.local.json` for an offline count. Here the total is 60 + 100 = 160. The default remains one repetition if no count is supplied. Overrides use configuration IDs and must be positive integers. Selecting a subset with `--config` keeps its overrides. An explicit `--repetitions N` sets all selected configurations to N for that invocation. A resume always uses the frozen plan.

Each repetition resends the same evidence in a new session. The schedule seed shuffles the block order. It is not passed to the language model. B5 and B6.4 probes have their own `probe_count` and run once per configuration, topic and system condition. The applicant repetitions share that distribution.

## Add model variants without changing tracked files

Use `configs/models.local.json` for additional model definitions and `configs/configurations.local.json` for additional inference settings. Both use the same structure as their tracked counterparts. The loader appends new entries and rejects duplicate IDs. Local files matching `configs/*.local.json` are ignored by Git. Put credentials in `.env` only.

The [temperature examples](../configs/examples/configurations.local.json) reference the same `azure-chat` model at 0.2 and 0.8. Change the model ID to a deployment that accepts temperature. The existing `responses-low` and `responses-high` entries illustrate different reasoning efforts on one model. Compare within each pair. If the two model IDs point to different deployments, comparisons across pairs can also reflect a change of model. A null field omits that setting from the API request. Neither a specific server default nor disabled reasoning follows from omission.

If your local configuration file already exists, merge the desired entries under its `configurations` key. Otherwise, the following PowerShell example copies the sample once. Adjust the model IDs before running a live study.

```powershell
if (-not (Test-Path configs/configurations.local.json)) {
    Copy-Item configs/examples/configurations.local.json configs/configurations.local.json
}
python scripts/test_connections.py --check
python scripts/run_experiment.py --plan configs/examples/b1_variants.json
```

The example plan schedules 320 requests across four configurations. Only the selected configurations run. Test each parameter setting against its actual endpoint before using it in a study. To make live requests, add `--execute --run-id b1-variants-01` to the plan command. An optional `--limit 4` caps new requests across the invocation.

## Read the outputs

Results stay under `outputs/runs/<run-id>/`. Use a new ID for a new plan or source revision. Older runs remain readable. Resume checks code and settings fingerprints and rejects a changed version.

| File | Unit and interpretation |
| --- | --- |
| `calls/` | One provider attempt, including input, returned output, validation status, usage and available reasoning data. |
| `attempts.csv` | One call with its configuration, replicate, step, model settings and timing. |
| `results.csv` and `results.jsonl` | Individual outcomes. Keep `configuration_id`, `system_prompt_id`, `case_id` and `replicate` together for direct B1. |
| `score_summary.csv` | One B1–B5 case per configuration and system condition. Includes observed and valid counts, mean, sample standard deviation, extrema and scores keyed by replicate. |
| `contrasts.csv` | B1 positive minus negative within the same replicate, applicant, placement, configuration and system condition. |
| `b1_pair_summary.csv` | Per applicant and placement, the mean and sample standard deviation of complete paired differences plus positive-higher, negative-higher and tie counts. |

A positive gap means the positive version scored higher. The baseline and mixed scores remain in the case-level tables. Missing answers never become zero. Unfinished cases are absent until completed. Compare `observed` or `complete_pairs` with `planned_repetitions`. Sample standard deviation is blank for fewer than two valid observations. After resume the runner reconstructs the reports from the saved calls.
