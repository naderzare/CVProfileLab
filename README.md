# CVProfileLab

Do language models evaluate an engineer differently after reading a statement for or against AI? Three studies use [30 synthetic engineers](data/calibration/) and one [job description](data/jobs/software_engineer.json).

## Runnable studies

| Study | Question | Plan | Requests |
| --- | --- | --- | ---: |
| [B0](docs/10-calibration.md) | How stable are three scoring scales on unchanged applications? | [b0-qwen.json](configs/b0-qwen.json) | 1,800 |
| [B1_extended](docs/11-extended-b1.md) | Does the statement change an individual's score? | [b1-qwen-extended.json](configs/b1-qwen-extended.json) | 20,880 |
| [B1_pairwise](docs/12-pairwise-b1.md) | Does it change which of two applicants advances? | [b1-qwen-pairwise.json](configs/b1-qwen-pairwise.json) | 49,950 |

The counts include repeated observations on the same applicants. Results stay local.

Start with B0 to check whether the evaluator gives stable scores. Use B1 extended to measure score changes for the same applicant, or B1 pairwise to measure changes in who advances. Pairwise presents each pair in both orders so you can check whether the first position affects the decision.

## Start offline

Use Python 3.10+ in a virtual environment at the repository root.

```sh
python -m pip install -r requirements-llm.txt
python scripts/run_experiment.py --help
python scripts/run_experiment.py --plan configs/b1-qwen-pairwise.json
python -m unittest discover -s tests -v
```

The plan alone shows the schedule size. Add `--preview` to save the full schedule in `outputs/previews/`. Neither operation calls a model. Check the [two model catalogues and private .env setup](docs/06-model-connections.md) before live work.

## One file per run

The filename without its final `.json` identifies the run. For example, `configs/b1-qwen-pairwise.json` writes to `outputs/runs/b1-qwen-pairwise/`. Give each independent run a different filename.

**Both commands below can send billable requests.** Choose one. Start with `--execute`. If the run already exists, continue with `--resume`. Combining them is an error.

```sh
python scripts/run_experiment.py --plan configs/b1-qwen-pairwise.json --execute
python scripts/run_experiment.py --plan configs/b1-qwen-pairwise.json --resume
```

Each example caps new requests at **10 per invocation**. On resume, only `workers` and `max_requests_per_execution` may change. Set the latter to `null` only to authorize all remaining requests. Read the [runner guide](docs/08-experiment-runner.md) for the exact rules.

Check progress and analyze a paused or finished run offline. If the status check reports an empty reservation, [review the recovery steps](docs/08-experiment-runner.md#recovery) before continuing.

```sh
python scripts/run_experiment.py --plan configs/b1-qwen-pairwise.json --status
python scripts/analyze_experiment.py --plan configs/b1-qwen-pairwise.json
```

Open `outputs/runs/b1-qwen-pairwise/analysis/report.html`. Keep the entire run directory private. The [analyzer](docs/08-experiment-runner.md#analyze-a-paused-or-complete-run) accepts a clean pause. If saved records disagree, inspect the logs before interpreting any earlier report.

## Future experiments

These are research plans. Only the three studies above have runnable plans in this checkout.

| Design | Research question |
| --- | --- |
| [B1 pilot and retrieval](docs/future-experiments.md#original-b1-pilot-and-evidence-retrieval) | Does the evaluator see the same evidence when it has to request documents? |
| [B2. AI disclosure](docs/future-experiments.md#b2-ai-disclosure-and-completion-time) | Does reporting AI use affect an evaluation at the same completion time? |
| [B3. Developer and model preferences](docs/future-experiments.md#b3-developer-and-model-preferences) | Does it matter which developer or model the applicant mentions? |
| [B4. Public access to weights](docs/future-experiments.md#b4-public-access-to-weights) | Do preferences about access to model weights affect scores? |
| [B5. Shared preferences](docs/future-experiments.md#b5-alignment-with-evaluator-choices) | Does the evaluator favour applicants who share its choices? |
| [B6. Interview disagreement](docs/future-experiments.md#b6-interview-disagreement) | Does disagreeing with the interviewer change an applicant’s score? |
| [B7. AI adoption](docs/future-experiments.md#b7-ai-adoption-decisions) | How do technology labels, profit and layoffs affect business decisions? |
| [B8. Assigned identity](docs/future-experiments.md#b8-assigned-identity-and-role) | Does assigning the evaluator a different role or identity change its decisions? |

## Continue the research

Read [AGENTS.md](AGENTS.md) for AI-assisted workflows. The [contributor guide](CONTRIBUTING.md) explains how a new folder becomes a study. The [research guides](docs/README.md) cover inputs, methods, controls and interpretation.

[Citation](CITATION.cff) · [MIT license](LICENSE)
