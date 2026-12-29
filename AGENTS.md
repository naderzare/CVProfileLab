# Working on CVProfileLab

Start with [README](README.md) → [study index](docs/README.md) → the selected study’s **What to edit** table. State which input or behavior will change and who else uses it. Separate research design from observed findings. Private results and credentials stay outside Git.

## Trace the requested study

| Study | Method and input map | Run plan | Entry point | Analysis |
| --- | --- | --- | --- | --- |
| B0 | [Guide](docs/experiments/B0.md#what-to-edit) | [Plan](configs/runs/b0-qwen.json) | [Study](experiments/B0/study.py) | [Shared](src/analysis/analysis.py) |
| B1 extended | [Guide](docs/experiments/B1_extended.md#what-to-edit) | [Plan](configs/runs/b1-qwen-extended.json) | [Study](experiments/B1_extended/study.py) | [Contrasts](experiments/B1_extended/analysis.py) |
| B1 pairwise | [Guide](docs/experiments/B1_pairwise.md#what-to-edit) | [Plan](configs/runs/b1-qwen-pairwise.json) | [Study](experiments/B1_pairwise/study.py) | [Selections](experiments/B1_pairwise/analysis.py) |

- [Create or change a study](.agents/skills/create-experiment/SKILL.md) using the [study contract](docs/creating-experiments.md).
- [Plan, inspect, execute or recover](.agents/skills/run-experiment/SKILL.md) using the [runner](docs/running-experiments.md) and [model catalogue](docs/llm-configurations.md).
- [Analyze saved results](.agents/skills/analyze-results/SKILL.md) following [report checks](docs/analyzing-results.md).

## Keep changes local

- Put independent designs in direct children of `experiments/`. Keep fixed choices, unique templates, data and analysis in the study folder. Let discovery find `study.py`. Avoid a central registry or switches on study names.
- Check [input ownership](docs/data.md) before editing shared files. Keep a single source for shared inputs. B0 must work without B1. A change to an extended-only statement must leave the pairwise schedule unchanged. Use a new configuration or prompt ID to isolate a new setting.
- Use JSON for run settings. Only workers and the per-execution cap may change on resume. Keep identity checks intact. Shared Python changes can invalidate existing resumes. Preserve logs and use a fresh plan name for independent runs.
- Use offline plans and mock responses for development. Both `--execute` and `--resume` can incur charges. Inspect saved work with `--status`. Follow [recovery](docs/running-experiments.md#recovery) before archiving ambiguous reservations.
- Reuse `read_exports` for single-call reports. A clean pause can be analyzed. Missing evidence, failed requests and invalid replies must never become successful scores.

## Before handoff

1. For a new study, link the guide and plan from both indexes and add a row above. In every study guide trace plan → inputs → code → outputs. Include a **What to edit** table with exact paths, settings and affected studies.
2. Update changed commands, linked files, ownership, expected counts and affected [workflows](.agents/skills/) in the same change. Update these instructions when paths or responsibilities change. Preserve the [research backlog](docs/future-experiments.md).
3. Check affected plans offline and run `python -m unittest discover -s tests -v`. Report any changes to counts, order, prompts, controls, output compatibility and live requests.
