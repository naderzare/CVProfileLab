---
name: run-experiment
description: Inspect, execute or resume a CVProfileLab JSON plan, including recovery after interruption.
---

Start with the [study input map](../../../docs/README.md) and follow the [run rules](../../../docs/running-experiments.md). Identify the exact plan filename and existing output directory first. Preview the full request count offline. Verify the requested model IDs and deployment with the [catalogue guide](../../../docs/llm-configurations.md). Never print private keys.

Use `python scripts/run_experiment.py --plan <plan.json> --status` to audit an existing run offline. Review errors and missing outcomes before continuing. For empty reservations, follow the [recovery procedure](../../../docs/running-experiments.md#recovery). Use `--prepare-retry` only when the user accepts the risk of a duplicate charge.

Both `--execute` and `--resume` can send requests. Resume shares the plan's cap across automatic restarts. Report a pause. Do not loop around a cap or create a second run to bypass a duplicate.
