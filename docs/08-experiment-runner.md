# Experiment plans and run identity

The [B0 plan](../configs/b0-qwen.json) is a complete example. All settings live in the JSON plan. The CLI selects the file and the operation. Run commands from the repository root.

| Argument after `python scripts/run_experiment.py --plan configs/b0-qwen.json` | Action | Can send requests? |
| --- | --- | --- |
| None | Validate the plan and count the full schedule | No |
| `--preview` | Write all scheduled cases to `outputs/previews/b0-qwen.jsonl` | No |
| `--status` | Check an existing run and show progress, errors and empty reservations | No |
| `--prepare-retry` | Archive empty reservations after review. See [recovery](#recovery). | No |
| `--execute` | Reserve a new run and start it | Yes |
| `--resume` | Check saved records and continue outstanding work | Yes |

Choose at most one operation. The preview requires a fresh destination. It never reserves a run name. `--help` lists the installed studies. The separate [connection checker](06-model-connections.md) tests the model catalogue.

## What identifies a run?

The final filename minus `.json` names the output directory in this checkout. `configs/trial.v1.json` and `private/trial.v1.json` both refer to `outputs/runs/trial.v1/`. A different filename creates an independent run when you use `--execute`. Keep the original file to resume the original run. Use letters, digits, hyphens or underscores for portable names.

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

1. Run `python scripts/run_experiment.py --plan configs/b0-qwen.json --execute`. With successful responses, 10 of the scheduled 1,800 requests are recorded. Exit code 3 signals a pause.
2. Another `--execute` with that filename fails before any new request. Use `python scripts/run_experiment.py --plan configs/b0-qwen.json --resume` for up to 10 more.
3. In the same file, change `workers` to 4 and `max_requests_per_execution` to `null`. After two successful batches, `--resume` can now send the remaining 1,780 requests. The manifest records each dispatch session, timestamp, worker count and cap.
4. Run `python scripts/analyze_experiment.py --plan configs/b0-qwen.json` to rebuild the offline report. A small sample may lack complete comparisons.

Only the two operational fields above may change between invocations. Resume checks source, deployment, SDK versions, schedule, logs and the frozen plan. A recorded failure remains a missing outcome. A completed run sends no further requests on resume. Exit 1 signals completion with provider errors, 2 indicates an argument, validation or file error, 3 means paused and 130 means interrupted. Review missing outcomes even on exit 0.

## Recovery

Run `python scripts/run_experiment.py --plan configs/b0-qwen.json --status` with your original plan path. This checks the saved schedule, logs and exports offline. The saved count includes provider errors and invalid responses. Resume skips all recorded requests and rebuilds lagging exports.

An empty reservation means the provider might have billed a request before its response was saved. The runner stops and lists the affected folders. Check the provider records. If you accept the risk of a duplicate charge, use `--prepare-retry` with the same plan to move just the empty reservations into `interrupted/`. Inspect again with `--status` before a separate `--resume`. If a log is missing from a recorded attempt, restore the original evidence.

On a fresh provider failure, `--execute` pauses. During `--resume`, an isolated temporary failure after other progress can trigger up to three waits of 60, 120 and 240 seconds. Only unstarted requests can be sent afterward. The original cap covers the entire invocation, including failures. See the [pairwise walkthrough](12-pairwise-b1.md#recovery-after-a-pause-or-interruption) for an example.

## Migration

Resume old runs in the checkout recorded in their manifest. Source checks prevent resuming across revisions that changed the runner. Compared with the [previous runner](https://github.com/naderzare/CVProfileLab/tree/1110e3d6a930c3deae01b5de1f446909cc2c8f51), new schedules omit the unused `evidence` field and may have different task and match IDs. Exports omit `execution_mode` and `retrieved`. The manifest records the cap once as `max_requests_per_execution`.

An [earlier version](https://github.com/naderzare/CVProfileLab/tree/e3bd0dcf923cd548c4bd19096750fd0d788bd2f4) used a JSON run ID and different CLI flags. For a fresh run, copy a current sample to a new filename. Follow the [model migration notes](06-model-connections.md) to bring over nonsecret deployment settings.
