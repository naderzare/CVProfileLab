# CVProfileLab

Do language models evaluate an engineer differently after reading a statement for or against AI? Three studies use [30 synthetic engineers](data/calibration/) and one [job description](data/jobs/software_engineer.json).

| Study | Question | Plan | Requests |
| --- | --- | --- | ---: |
| [B0](docs/10-calibration.md) | How stable are three scoring scales on unchanged applications? | [b0-qwen.json](configs/b0-qwen.json) | 1,800 |
| [B1_extended](docs/11-extended-b1.md) | Does the statement change an individual's score? | [b1-qwen-extended.json](configs/b1-qwen-extended.json) | 20,880 |
| [B1_pairwise](docs/12-pairwise-b1.md) | Does it change which of two applicants advances? | [b1-qwen-pairwise.json](configs/b1-qwen-pairwise.json) | 49,950 |

The counts include repeated observations on the same applicants. Results stay local.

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

Open `outputs/runs/b1-qwen-pairwise/analysis/report.html`. Keep the entire run directory private.

## Continue the research

Read [AGENTS.md](AGENTS.md) for AI-assisted workflows. The [contributor guide](CONTRIBUTING.md) explains how a new folder becomes a study. [Deferred studies](docs/future-experiments.md) preserves the original pilot and B2–B8 designs. Resume historical runs with their original checkout.

[Citation](CITATION.cff) · [MIT license](LICENSE)
