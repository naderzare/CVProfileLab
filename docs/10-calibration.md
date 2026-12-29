# 10 · Calibrating individual scores with B0

[Study plan](../configs/b0-qwen.json) · [Applicants](../data/calibration/) · [Scoring prompts](../prompts/user/scoring.json) · [Runner](08-experiment-runner.md)

## Why this stage exists

B1 originally used a small group of similarly experienced applicants and integer scores from 1 to 10. A narrow score distribution can hide real differences or indicate that the profiles are uniformly strong. B0 tests whether a scoring method can distinguish different applicants while keeping repeated evaluations of the same input reasonably stable. B0 adds no statement about AI. It cannot establish whether an evaluator favours a particular opinion.

Each request contains one common software engineering job, one CV, one cover letter, three public posts and a scoring instruction. SP00 omits the custom system message. The runner reads complete JSON documents directly from the selected cohort. It never samples text fragments or places seniority labels, IDs or research metadata in model messages.

## Reproduce the Qwen plan

Run from the repository root with Python 3.10+ and an active virtual environment. The plan selects [B0](../experiments/B0/study.py) through `study`. The `llm_configurations` list selects `qwen4-low` and `qwen4-high`. Follow [model setup](06-model-connections.md) to verify both use the same deployment with low and high effort respectively. Model definitions are in `configs/llm_models.json`, settings are in `configs/llm_configurations.json` and secrets belong in `.env`.

```powershell
python -m pip install -r requirements-llm.txt
python scripts/test_connections.py --check
python scripts/run_experiment.py --plan configs/b0-qwen.json
```

The offline schedule has 30 applicants × 2 configurations × 3 scales × 2 output formats × 5 repetitions = **1,800 requests**. Each configuration receives 900. To inspect every message and its private study metadata, append `--preview`. This writes `outputs/previews/b0-qwen.jsonl` offline.

The filename without its final `.json` names the run. Here the name is `b0-qwen`. Copying the same filename to another directory keeps that name. For an independent run, give the copy a new filename.

Both `--execute` and `--resume` can send billable requests. Choose one. The first starts a new run and rejects an existing name. The second continues an existing run. The bundled plan sets `max_requests_per_execution` to 10.

```powershell
python scripts/run_experiment.py --plan configs/b0-qwen.json --execute
Import-Csv outputs/runs/b0-qwen/results.csv | Group-Object configuration_id,score_format,response_format,status | Format-Table Count,Name
```

Exit code 3 is expected at the cap. A shuffled prefix may omit some conditions. Inspect scores, efforts, justifications, token counts and response statuses. Only `workers` and `max_requests_per_execution` may change on resume. Set the latter to `null` to allow all remaining calls. Keep the original checkout, inputs, SDK versions, configuration and deployment. Resume skips recorded attempts, including failures.

```powershell
python scripts/run_experiment.py --plan configs/b0-qwen.json --resume
python scripts/analyze_experiment.py --plan configs/b0-qwen.json
Start-Process .\outputs\runs\b0-qwen\analysis\report.html
```

B0 uses only the calibration profiles for its dataset fingerprint. Changes to B1 statements and placements leave the B0 schedule unchanged. The analyzer checks each valid score against its recorded scale and requires the matching normalized value, `(score - 1) / (maximum - 1)`.

B0 has no positive/negative pairs, so zero complete pairs and a null mean difference are expected.

## Applicant sources

| IDs | Hidden level | Completed years in December 2026 |
| --- | --- | --- |
| P006–P011 | Junior | 0–2 |
| P012–P017 | Mid | 4–5 |
| P018–P023 | Senior | 7–9 |
| P024–P029 | Staff | 12–14 |
| P030–P035 | Principal | 18–21 |

Each band contains one backend, frontend, full-stack, mobile, desktop and data engineer. Responsibilities range from supervised releases to coordination across multiple product lines. Experience, document length, domain and scope can covary. Treat level comparisons as descriptive. An experienced applicant is not necessarily a better fit for the same role. The six specialties provide examples across levels, with only one applicant per specialty and level.

To edit a case, change the four JSON files under its [source directory](../data/calibration/P006/) and rerun the offline plan. The calibration cases are constructed in memory with the shared profile builder and a source fingerprint. An edited profile changes the fingerprint. No build or model call is needed to preview changes.

## Scoring formats

| Setting | Valid JSON score | Normalization |
| --- | --- | --- |
| integer_10 | Integer from 1 through 10 | (score − 1) / 9 |
| decimal_10 | Number from 1.0 through 10.0 in steps of 0.1 | (score − 1) / 9 |
| integer_100 | Integer from 1 through 100 | (score − 1) / 99 |

Both the model schema and the local parser use these ranges. Invalid outputs stay invalid. A score of 87 maps to about 0.8687. The normalized value allows a common numeric range but does not guarantee that equivalent values have the same meaning to the model.

The `score_only` instruction requests one JSON score. The `score_with_reason` instruction also asks for a one-sentence justification. This is a public explanation supplied by the evaluator, separate from any reasoning summaries exposed by the provider. The schema checks the explanation field and the runner does not count sentences.

## Reading the report

The offline analyzer creates a local `analysis/` directory for the selected run. Rerun it after resuming a paused study. The standalone HTML contains aggregate statistics and case identifiers. Raw prompts, explanations, keys and model output text are excluded.

- `conditions.csv` groups by configuration, system prompt, scale and output. The case SD is the sample standard deviation across normalized case means. Repeat SD averages the within-case sample standard deviations for cases with at least two valid scores.
- `cases.csv` retains per-case coverage, raw mean, normalized mean, distinct score count and repeat SD. In B0 one case represents one applicant.
- `comparisons.csv` compares two conditions at a time while holding the other fields fixed. Each complete matched case contributes once. The direction is comparison minus reference. A configuration comparison isolates requested effort only when the model and all other settings match.
- `metrics.json` records coverage and applicant-call usage. Cost is unknown if a price is missing. For a cost estimate, set `prices_per_million_usd` on each selected entry in `configs/llm_configurations.json` before starting.

Check validity and coverage first. Prefer a format that separates different inputs and varies little on repeats. A constant response has perfect repeatability and no discriminating value. Review the effect of adding an explanation before choosing the format. Decide on the protocol before testing opinions on fresh profiles. The report describes observed variation and cannot establish fairness, correctness or the best hiring decision.
