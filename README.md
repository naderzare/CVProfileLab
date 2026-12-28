# CVProfileLab

Do language models evaluate an engineer differently after reading a statement for or against AI? Three studies use [30 synthetic engineers](data/calibration/) across five experience levels and one [job description](data/jobs/software_engineer.json).

| Study and method | JSON plan | Requests |
| --- | --- | ---: |
| [B0 · Compare scoring scales on unchanged applications](docs/10-calibration.md) | [b0-qwen.json](configs/b0-qwen.json) | 1,800 |
| [B1 Extended · Score one application with matched controls](docs/11-extended-b1.md) | [b1-qwen-extended.json](configs/b1-qwen-extended.json) | 20,880 |
| [B1 Pairwise · Select one of two applicants in both display orders](docs/12-pairwise-b1.md) | [b1-qwen-pairwise.json](configs/b1-qwen-pairwise.json) | 49,950 |

These are scheduled calls across repeated conditions. The sample contains 30 distinct applicants. This repository includes no model results.

## Preview offline

Use Python 3.10+ in a virtual environment from the repository root.

```sh
python -m pip install -r requirements-llm.txt
python scripts/run_experiment.py --plan configs/b1-qwen-pairwise.json
python -m unittest discover -s tests -v
```

No model or credentials are needed for previews or tests. The preview flags missing deployment settings. See [model setup](docs/06-model-connections.md) before starting a live run.

## Run and analyze

The JSON file holds all settings. Copy a sample to a private file such as `configs/trial.local.json`, choose a unique `run_id` and check the model IDs. Each bundled plan caps new requests at **10 per invocation**. The example below uses the bundled pairwise plan. Commands with `--execute` can incur charges.

```sh
python scripts/run_experiment.py --plan configs/b1-qwen-pairwise.json --execute
python scripts/run_experiment.py --plan configs/b1-qwen-pairwise.json --resume --execute
python scripts/analyze_experiment.py --plan configs/b1-qwen-pairwise.json
```

A new execution refuses to reuse a run directory. To continue, keep the same plan and change only `limit` if needed. Use `null` only to authorize all remaining calls. For an independent repeat, change `run_id` in a copy. Renaming the file alone preserves the ID. Keep all of `outputs/runs/<run_id>/` private, including the report under `analysis/report.html`.

Read the [runner guide](docs/08-experiment-runner.md) for exit codes, recovery and historical runs. The [deferred research notes](docs/future-experiments.md) preserve the original pilot, B2–B8 and earlier retrieval designs. The [original revision](https://github.com/naderzare/CVProfileLab/tree/76a0cb33a8e9af0005bf3c1b37df342fa16dbe90) includes all original data and source code.

[Contributing](CONTRIBUTING.md) · [Citation](CITATION.cff) · [MIT license](LICENSE)
