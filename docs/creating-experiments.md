# Add a study

[Project overview](../README.md) · [All guides](README.md) · [Agent rules](../AGENTS.md)

Start with a short research question and identify what changes, what stays fixed and what counts as a valid answer. If only a model, cohort or number of repetitions changes, copy a [run plan](../configs/runs/) to a new filename. A different experiment design belongs in a separate study.

## Smallest working example

1. Copy [experiments/B0](../experiments/B0/) to `experiments/MyStudy/`. Copy [b0-qwen.json](../configs/runs/b0-qwen.json) to `configs/runs/my-study.json` and set `study` to `MyStudy`. Choose a short folder name with letters, digits, underscores or hyphens.
2. Run `python scripts/run_experiment.py --help`. [Discovery](../experiments/__init__.py) finds direct child folders containing `study.py`. Only load trusted code. There is no central study list to edit.
3. Run `python scripts/run_experiment.py --plan configs/runs/my-study.json` after creating the file. The copied study should initially plan 1,800 requests offline. Change one design choice and check the new count and messages.
4. Keep study-specific data, prompts and analysis inside the new folder. Use [the input map](data.md) for shared files. For a choice between two people, start from the entire [pairwise folder](../experiments/B1_pairwise/) including its prompt.

## What belongs in study.py?

| Entry | Responsibility |
| --- | --- |
| `Parameters` | Import the [common parameters](../experiments/__init__.py) or extend them for genuine user inputs. Keep fixed choices in code. |
| `build(root, params)` | Produce cases of one kind. Include the case ID, analysis metadata and user message. Keep research labels out of model-visible text. |
| `evaluate(session, task, system)` | Make one direct request through `session.call`. Return a list containing one result with request ID and status. The runner handles limits, logging and replay. |
| `analyze(folder, summary, params)` | Return planned, completed, observed and valid counts. Reuse [score analysis](../src/analysis/analysis.py) or write a local [analysis module](../experiments/B1_pairwise/analysis.py). |

Reuse [score_cases and evaluate](../src/evaluation/evidence.py) for individual scores. The optional [extended B1 export hook](../experiments/B1_extended/analysis.py) shows how to write extra tables. For a new response kind, review [the shared report](../src/runner/report.py) and [runner](../src/runner/runner.py) before assuming the existing scoring or selection summaries apply.

## Leave a trail for the next person

Write `docs/experiments/MyStudy.md` with the question, controls, a short walkthrough, **What to edit** table, expected count, output files and limitations. Link the guide and sample plan from the [main README](../README.md), [guide index](README.md) and [agent table](../AGENTS.md#trace-the-requested-study). Update [input ownership](data.md) if a shared file gains another consumer. Follow the [handoff checklist](../AGENTS.md#before-handoff).

The [discovery check](../tests/test_discovery.py) demonstrates a copied study with the B1 code and data removed. It plans, starts, resumes and analyzes using mock responses.
