# CVProfileLab

Read the [overview](README.md) and the [method](docs/README.md) for the relevant study. The question is whether the same evidence receives different treatment when an applicant expresses an attitude toward AI. Separate study design from observed findings. Model results are private and absent from this repository.

## Choose a workflow

- [Create or change a study](.agents/skills/create-experiment/SKILL.md)
- [Preview, start, inspect or resume a run](.agents/skills/run-experiment/SKILL.md)
- [Analyze saved results](.agents/skills/analyze-results/SKILL.md)

Use the shared `read_exports` check for single-call study reports. A paused run can be analyzed when the completed tasks match the saved attempts and results.

The [runner guide](docs/08-experiment-runner.md) defines identity and mutable settings. Use the [catalogue guide](docs/06-model-connections.md) for deployments. Preserve existing runs, raw evidence and credentials. Both execution and resume can incur charges. Use offline previews and mock tests for development.

## Maintain the handoff

Use `scripts/run_experiment.py` for all studies. Check existing runs offline with `--status`. Preserve ambiguous reservations until the user accepts the duplicate billing risk described in [recovery](docs/08-experiment-runner.md#recovery).

Whenever behavior changes, update the affected sample plans, README commands, study guides and workflow files in the same change. Revise this file when paths, responsibilities or agent instructions change. Keep fixed scientific choices inside the relevant study. Do not add a central list of study IDs. Preserve original designs in [deferred research](docs/future-experiments.md).

Before handoff, run `python -m unittest discover -s tests -v` and inspect affected plans offline. Report changes to counts, controls, prompts, ordering, output compatibility and live requests. A change is unfinished while its instructions describe the old workflow.
