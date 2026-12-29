# Read a report

[Project overview](../README.md) · [All guides](README.md) · [Run and recovery](running-experiments.md)

For a paused or completed B0 run, use the same plan filename. Both commands are offline.

```sh
python scripts/run_experiment.py --plan configs/runs/b0-qwen.json --status
python scripts/analyze_experiment.py --plan configs/runs/b0-qwen.json
```

Open `outputs/runs/b0-qwen/analysis/report.html` after a successful analysis. Another plan writes under its own filename stem. Start with coverage. A ten-request pause in a 1,800-request schedule can have ten valid scores and still have no complete comparison.

| Question | Local file under the run directory |
| --- | --- |
| Which settings and schedule were used? | `manifest.json` and `schedule.jsonl` |
| How many requests ran, failed or remain? | `summary.json` and the offline status command |
| Which request produced an outcome? | Match `request_id` and `task_id` in `attempts.csv` and `results.jsonl`. The raw logs in `calls/` are private. |
| Which results can be interpreted? | `analysis/metrics.json` and the study-specific tables below |

- [B0](experiments/B0.md) compares repeated scores on the same input. Start with `analysis/conditions.csv` and `analysis/cases.csv`.
- [B1 extended](experiments/B1_extended.md) compares positive and negative statements within an applicant and round. Start with `analysis/b1_effects.csv`.
- [B1 pairwise](experiments/B1_pairwise.md) compares choices after swapping presentation order. Read `analysis/baseline_checks.csv` before `analysis/pairwise_effects.csv`.

A failed request counts as an attempt and contributes no valid decision. Repetitions measure variability on the same applicants. If [export checks](running-experiments.md#analyze-a-paused-or-complete-run) fail, preserve the run and investigate. A previous report can still be on disk. Never infer missing scores or resubmit requests to repair a report.
