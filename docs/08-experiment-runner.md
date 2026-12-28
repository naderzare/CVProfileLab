# Running a study

Choose one [plan](../configs/) and keep a private copy for each independent run. A plan with the same `run_id` points to the same directory under `outputs/runs/` in this checkout, even after you rename the file. Back up the whole directory. Another checkout cannot detect a previous run unless it can see that directory.

| JSON setting | Purpose |
| --- | --- |
| `run_id` | Unique local directory name using letters, digits, underscores and hyphens. Avoid Windows device names. |
| `limit` | Positive integer cap on **new calls per invocation**. A value of `null` permits all remaining calls. Each shipped plan starts at 10. |
| `workers` | Concurrent workers from 1 to 32. Set before first execution. |
| `configurations`, `expected_efforts` | IDs and required effort from the [model catalogue](06-model-connections.md). The historical ID `qwen4-medium` requests high effort. |
| `study`, `b1_design`, `placement` | B0 uses unmodified profiles. B1 uses extended or pairwise comparisons at the selected placement. |
| `system_prompts`, `repetitions`, `seed` | Matched prompts and rounds. The seed controls schedule order, not provider sampling. |
| `score_formats`, `response_formats` | Scoring only. Pairwise always requires a single A/B selection. |
| `profiles`, `prices_per_million_usd` | Optional profile subset and cost estimates. Missing prices give unknown costs. |

## Inspect without sending requests

```sh
python scripts/run_experiment.py --plan configs/b0-qwen.json
python scripts/run_experiment.py --plan configs/b0-qwen.json --preview outputs/b0-preview.jsonl
```

The preview contains every scheduled case, including prompts and research metadata, and can be large. It requires a fresh output path and reserves no run ID. Previewing the same plan multiple times is safe.

## Start, continue or repeat

```sh
python scripts/run_experiment.py --plan configs/b0-qwen.json --execute
python scripts/run_experiment.py --plan configs/b0-qwen.json --resume --execute
python scripts/analyze_experiment.py --plan configs/b0-qwen.json
```

1. Start with a small cap. The runner claims a fresh directory before dispatch. A duplicate start fails with the continuation command. An empty directory or missing manifest requires inspection. Never delete a run to bypass the check.
2. Review attempts, invalid responses and usage. Exit 3 means paused at the cap or after a provider failure. Exit 1 means the schedule finished with provider errors. Exit 2 indicates a usage, validation or file error. Exit 130 indicates interruption. Inspect missing outcomes even after exit 0.
3. To continue, keep the same JSON settings except for `limit`. Resume verifies the frozen plan, source, SDK versions, endpoint settings, schedule and saved calls. It skips logged attempts including errors, and regenerates exports. Only outstanding requests count against the cap.
4. Analyze a paused or finished run offline. Keep the manifest, schedule, raw logs, attempts, results and summary together. A small preview of live results can lack complete matched comparisons.
5. To repeat independently, copy the JSON and change `run_id`. Different IDs may intentionally use the same design.

For B1, [recovery instructions](12-pairwise-b1.md#recovery-after-a-pause-or-interruption) cover auditing, transient failures and ambiguous empty reservations. The helper uses the same plan and respects one cap across restarts. A request interrupted after dispatch may already have been billed. Only prepare a retry after checking provider records.

## Earlier runs

Use the exact checkout, packages, model settings and commands that created an earlier run. The streamlined runner does not resume older manifests. Obtain the original commit from the run manifest when available. The [pre-cleanup version](https://github.com/naderzare/CVProfileLab/tree/76a0cb33a8e9af0005bf3c1b37df342fa16dbe90) includes the original scripts and data. Removing unrelated study inputs changes the dataset fingerprint and derived task IDs. Compare runs by applicant, case, prompt, configuration and round.
