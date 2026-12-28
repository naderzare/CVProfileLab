---
name: run-experiment
description: Inspect, execute or resume a CVProfileLab JSON plan, including recovery after interruption.
---

Follow the [run rules](../../../docs/08-experiment-runner.md). Identify the exact plan filename and existing output directory first. Preview the full request count offline. Verify the requested model IDs and deployment with the [catalogue guide](../../../docs/06-model-connections.md). Never print private keys.

Use the operation the user requested. Both `--execute` and `--resume` can send requests. Respect the plan's per-invocation cap and report a pause. Do not loop around a cap or create a second run to bypass a duplicate. Check the manifest, attempts, errors and missing outcomes before continuing. Follow the [recovery procedure](../../../docs/12-pairwise-b1.md#recovery-after-a-pause-or-interruption) for ambiguous reservations.
