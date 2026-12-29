# Experiment plans and run identity

[Project overview](../README.md) · [All guides](README.md) · [Read a report](analyzing-results.md)

The [B0 plan](../configs/runs/b0-qwen.json) is a complete example. The JSON plan controls the run. The selected study defines its scientific design. The CLI selects the file and the operation. Run commands from the repository root.

| Argument after `python scripts/run_experiment.py --plan configs/runs/b0-qwen.json` | Action | Can send requests? |
| --- | --- | --- |
| None | Validate the plan and count the full schedule | No |
| `--preview` | Write all scheduled cases to `outputs/previews/b0-qwen.jsonl` | No |
| `--status` | Check an existing run and show progress, errors and empty reservations | No |
| `--prepare-retry` | Archive empty reservations after review. See [recovery](#recovery). | No |
| `--execute` | Reserve a new run and start it | Yes |
| `--resume` | Check saved records and continue outstanding work | Yes |

Choose at most one operation. The preview requires a fresh destination. It never reserves a run name. `--help` lists the installed studies. The separate [connection checker](llm-configurations.md) tests the model catalogue.

## What identifies a run?

The final filename minus `.json` names the output directory in this checkout. `configs/runs/trial.v1.json` and `private/trial.v1.json` both refer to `outputs/runs/trial.v1/`. A different filename creates an independent run when you use `--execute`. Keep the original file to resume the original run. Use letters, digits, hyphens or underscores for portable names.

The runner checks the local output directory. Another computer or checkout cannot see a previous run unless it also has that directory. Preserve the full directory, including the manifest, schedule and call logs. A second start fails even if two processes race. A missing manifest or an unexplained empty folder requires inspection. Never delete it to bypass the check.

## JSON fields

| Field | Purpose | Editable on resume |
| --- | --- | --- |
| `study` | Exact folder name under [experiments](../experiments/) | No |
| `llm_configurations` | Distinct IDs from [llm_configurations.json](../configs/llm_configurations.json) | No |
| `repetitions` | Number of full rounds per configuration and prompt | No |
| `seed` | Controls schedule shuffling. Provider sampling may vary. | No |
| `workers` | Concurrent workers, 1–32 | Yes |
| `max_requests_per_execution` | Positive integer cap on newly dispatched requests per invocation. Explicit `null` allows all remaining calls. | Yes |
| `study_parameters` | Inputs validated by the selected study | No |

The bundled studies use `study_parameters.system_prompts` and optionally `study_parameters.profiles` for an explicit subset. Leave profiles absent for the full cohort. B0 compares three fixed scales and two response formats. Extended B1 always scores 1–100. Pairwise B1 always selects A or B. Both B1 studies use all three placements. Each study owns these choices in code.

## Example with a 10-call cap

1. Run `python scripts/run_experiment.py --plan configs/runs/b0-qwen.json --execute`. With successful responses, 10 of the scheduled 1,800 requests are recorded. Exit code 3 signals a pause.
2. Another `--execute` with that filename fails before any new request. Use `python scripts/run_experiment.py --plan configs/runs/b0-qwen.json --resume` for up to 10 more.
3. In the same file, change `workers` to 4 and `max_requests_per_execution` to `null`. After two successful batches, `--resume` can now send the remaining 1,780 requests. The manifest records each dispatch session, timestamp, worker count and cap.
4. Run `python scripts/analyze_experiment.py --plan configs/runs/b0-qwen.json` to rebuild the offline report. A small sample may lack complete comparisons.

Only the two operational fields above may change between invocations. Resume checks source, deployment, SDK versions, schedule, logs and the frozen plan. A recorded failure remains a missing outcome. A completed run sends no further requests on resume. Exit 1 signals completion with provider errors, 2 indicates an argument, validation or file error, 3 means paused and 130 means interrupted. Review missing outcomes even on exit 0.

## Recovery

Run `python scripts/run_experiment.py --plan configs/runs/b0-qwen.json --status` with your original plan path. This checks the saved schedule, logs and exports offline. The saved count includes provider errors and invalid responses. Resume skips all recorded requests and rebuilds lagging exports.

An empty reservation means the provider might have billed a request before its response was saved. The runner stops and lists the affected folders. Check the provider records. If you accept the risk of a duplicate charge, use `--prepare-retry` with the same plan to move just the empty reservations into `interrupted/`. Inspect again with `--status` before a separate `--resume`. If a log is missing from a recorded attempt, restore the original evidence.

On a fresh provider failure, `--execute` pauses. During `--resume`, an isolated temporary failure after other progress can trigger up to three waits of 60, 120 and 240 seconds. Only unstarted requests can be sent afterward. The original cap covers the entire invocation, including failures. See the [pairwise walkthrough](experiments/B1_pairwise.md#recovery-after-a-pause-or-interruption) for an example.

## Analyze a paused or complete run

Run `python scripts/analyze_experiment.py --plan configs/runs/b0-qwen.json` with the plan for your run. A pause is fine as long as each completed task has one matching attempt and result. The analyzer compares `summary.json`, `attempts.csv` and `results.jsonl` before generating the report. A recorded failure counts as an attempt and contributes no score or selection.

If the files disagree, inspect the run with `--status` and follow the [recovery steps](#recovery). Keep the original logs. Never fill in a missing status, score scale or normalized score by hand. A failed analysis leaves any previous report in place.
