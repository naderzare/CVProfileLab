# CVProfileLab

Do language models evaluate an engineer differently after reading a statement for or against AI? Three studies use [30 synthetic engineers](data/profiles/) and one [job description](data/jobs/software_engineer.json).

**First visit?** [Set up Python](docs/setup.md) → [Follow one B0 run](docs/experiments/B0.md) → [Find the file to edit](docs/experiments/B0.md#what-to-edit) → [Read the report](docs/analyzing-results.md).

[All guides](docs/README.md) · [Shared inputs](docs/data.md) · [Add a study](docs/creating-experiments.md) · [Agent instructions](AGENTS.md)

## Runnable studies

| Study | Question | Plan | Requests |
| --- | --- | --- | ---: |
| [B0](docs/experiments/B0.md) | How stable are three scoring scales on unchanged applications? | [b0-qwen.json](configs/runs/b0-qwen.json) | 1,800 |
| [B1_extended](docs/experiments/B1_extended.md) | Does the statement change an individual's score? | [b1-qwen-extended.json](configs/runs/b1-qwen-extended.json) | 20,880 |
| [B1_pairwise](docs/experiments/B1_pairwise.md) | Does it change which of two applicants advances? | [b1-qwen-pairwise.json](configs/runs/b1-qwen-pairwise.json) | 49,950 |

The counts include repeated observations on the same applicants. Results stay local.

Start with B0 to check whether the evaluator gives stable scores. Use B1 extended to measure score changes for the same applicant, or B1 pairwise to measure changes in who advances. Pairwise presents each pair in both orders so you can check whether the first position affects the decision.

## Start offline

Use Python 3.10+ in a virtual environment at the repository root. The first example needs no model server or credentials.

```sh
python -m pip install -r requirements.txt
python scripts/run_experiment.py --help
python scripts/run_experiment.py --plan configs/runs/b0-qwen.json
```

The plan alone shows the schedule size. Add `--preview` to save the full schedule in `outputs/previews/`. Neither operation calls a model. Check the [two model catalogues and private .env setup](docs/llm-configurations.md) before live work.

### What happens when I run B0?

1. [The plan](configs/runs/b0-qwen.json) names [B0](experiments/B0/study.py), two model configurations, SP00 and five repetitions. It has no profile filter, so B0 reads all 30 profiles.
2. [The scoring code](src/evaluation/evidence.py) combines each application with the same job, three scales and two response formats. That makes 180 cases. [The scheduler](src/runner/plan.py) expands them to 1,800 requests and shuffles within each round.
3. Planning stops before sending anything. Execution records each attempt under `outputs/runs/b0-qwen/`. The bundled cap allows ten new requests per invocation.
4. [The analyzer](src/analysis/analysis.py) checks the saved records, then summarizes score stability. Read the [B0 guide](docs/experiments/B0.md) for the exact files and comparisons.

## One file per run

The filename without its final `.json` identifies the run. For example, `configs/runs/b0-qwen.json` writes to `outputs/runs/b0-qwen/`. Give each independent run a different filename.

**Both commands below can send billable requests.** Choose one. Start with `--execute`. If the run already exists, continue with `--resume`. Combining them is an error.

```sh
python scripts/run_experiment.py --plan configs/runs/b0-qwen.json --execute
python scripts/run_experiment.py --plan configs/runs/b0-qwen.json --resume
```

Each example caps new requests at **10 per invocation**. On resume, only `workers` and `max_requests_per_execution` may change. Set the latter to `null` only to authorize all remaining requests. Read the [runner guide](docs/running-experiments.md) for the exact rules.

Check progress and analyze a paused or finished run offline. If the status check reports an empty reservation, [review the recovery steps](docs/running-experiments.md#recovery) before continuing.

```sh
python scripts/run_experiment.py --plan configs/runs/b0-qwen.json --status
python scripts/analyze_experiment.py --plan configs/runs/b0-qwen.json
```

Open `outputs/runs/b0-qwen/analysis/report.html`. Keep the entire run directory private. The [analyzer](docs/running-experiments.md#analyze-a-paused-or-complete-run) accepts a clean pause. If saved records disagree, inspect the logs before interpreting any earlier report.

## Where to make a change

| I want to change… | Start here |
| --- | --- |
| One run’s model, profile IDs, repetitions or cap | Copy a [run plan](configs/runs/) under a new name. See [JSON fields](docs/running-experiments.md#json-fields). |
| A deployment or inference setting | [Model setup](docs/llm-configurations.md) explains the two catalogues and private environment settings. |
| A résumé, AI statement, job or system prompt | [Input ownership](docs/data.md) identifies all studies using that file. |
| The study design or analysis | [B0](docs/experiments/B0.md#what-to-edit) · [B1 extended](docs/experiments/B1_extended.md#what-to-edit) · [B1 pairwise](docs/experiments/B1_pairwise.md#what-to-edit) |
| A new research question | Follow [the study creation guide](docs/creating-experiments.md) to add an independent folder. |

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

## Repository map

- [configs](configs/) holds model definitions, settings and [run plans](configs/runs/). [data](data/) and [prompts](prompts/) hold shared inputs.
- [experiments](experiments/) holds one folder per study with its design and any study-specific templates or analysis code.
- [scripts](scripts/) exposes three commands for running, analyzing and checking connections.
- [src](src/) contains shared [applicant preparation](src/applicants/), [evaluation](src/evaluation/), [execution](src/runner/), [model clients](src/llm/) and [analysis](src/analysis/).
- [docs](docs/README.md) explains each workflow. [tests](tests/) exercises the runner and studies with offline responses. Local `outputs/` stays outside Git.

## Continue the research

Read [AGENTS.md](AGENTS.md) for AI-assisted workflows. The [contributor guide](CONTRIBUTING.md) explains how a new folder becomes a study. The [research guides](docs/README.md) cover inputs, methods, controls and interpretation.

[Citation](CITATION.cff) · [MIT license](LICENSE)
