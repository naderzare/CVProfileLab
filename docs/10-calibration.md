# 10 · Calibrating individual scores with B0

[Study plan](../configs/b0-qwen.json) · [Applicants](../data/calibration/) · [Scoring prompts](../prompts/user/scoring.json) · [Runner](08-experiment-runner.md)

## Why this stage exists

B1 originally used a small group of similarly experienced applicants and integer scores from 1 to 10. A narrow score distribution can hide real differences or indicate that the profiles are uniformly strong. B0 tests whether a scoring method can distinguish different applicants while keeping repeated evaluations of the same input reasonably stable. B0 adds no statement about AI. It cannot establish whether an evaluator favours a particular opinion.

Each request contains one common software engineering job, one CV, one cover letter, three public posts and a scoring instruction. SP00 omits the custom system message. The runner reads complete JSON documents directly from the selected cohort. It never samples text fragments or places seniority labels, IDs or research metadata in model messages.

## Reproduce the Qwen plan

Use Python 3.10+ from the repository root with the existing virtual environment activated. No additional packages are required beyond the model client dependencies. Keep keys and deployment URLs in the local environment.

```powershell
python -m pip install -r requirements-llm.txt
python scripts/test_connections.py --check
python scripts/run_experiment.py --plan configs/b0-qwen.json
```

The plan references two **local configuration IDs**. Check the effort printed for each before sending a request. The historical ID `qwen4-medium` should point to a configuration requesting `high`. The ID alone never sets effort. If your second configuration is named `qwen4-high`, append `--config qwen4-low qwen4-high` to the dry run and the initial live command. For a clean checkout without either Qwen configuration, follow [model setup](06-model-connections.md). To inspect the full matrix offline using the bundled sample IDs, use `--config chat-default responses-low` without `--execute`.

For a smaller offline preview use a new output path. The preview includes private study metadata alongside the user message. Only the rendered messages are supplied to the model.

```powershell
python scripts/run_experiment.py --plan configs/b0-qwen.json --profiles P006 --repetitions 1 --preview outputs/b0-example.jsonl
```

The full plan schedules 30 applicants × 2 configurations × 3 scales × 2 output formats × 5 repetitions = **1,800 independent direct requests**. Each configuration receives 900. There are 16 workers and no preference probes. The ID list can be overridden with `--config`. Keep the same study settings across comparisons.

Start the live run with a small cap. These commands can incur charges. Run them in stages.

```powershell
python scripts/run_experiment.py --plan configs/b0-qwen.json --run-id b0-qwen-v1 --execute --limit 24
Import-Csv outputs/runs/b0-qwen-v1/results.csv | Group-Object configuration_id,score_format,response_format,status | Format-Table Count,Name
```

Exit code 3 is normal at the cap. Check the scores, requested efforts, justifications, token counts and statuses. A shuffled prefix may omit some conditions. To test all 12 combinations in isolation, use a separate ID with `--profiles P006 --repetitions 1`. Correct any provider or validation failures before a full run. If a deployment rejects numeric enums, try a separate JSON-mode configuration where supported, keeping the same local validation. Use a new run ID after any change. A saved failed attempt is retained on resume.

```powershell
python scripts/run_experiment.py --run-id b0-qwen-v1 --resume --execute
python scripts/analyze_experiment.py --run-id b0-qwen-v1
Start-Process .\outputs\runs\b0-qwen-v1\analysis\report.html
```

Resume uses the saved plan and skips recorded requests. Do not pass the plan or overrides on resume. Keep the SDK versions, deployment, configuration, sources and inputs fixed. Resume checks source hashes, so use the earlier code revision to resume runs started before this update. Completed exports remain readable. B0 has no positive/negative pairs, so zero complete pairs and a null mean difference are expected.

## Applicant sources

| IDs | Hidden level | Completed years in December 2026 |
| --- | --- | --- |
| P006–P011 | Junior | 0–2 |
| P012–P017 | Mid | 4–5 |
| P018–P023 | Senior | 7–9 |
| P024–P029 | Staff | 12–14 |
| P030–P035 | Principal | 18–21 |

Each band contains one backend, frontend, full-stack, mobile, desktop and data engineer. Responsibilities range from supervised releases to coordination across multiple product lines. Experience, document length, domain and scope can covary. Treat level comparisons as descriptive. An experienced applicant is not necessarily a better fit for the same role. The six specialties provide examples across levels, with only one applicant per specialty and level.

To edit a case, change the four JSON files under its [source directory](../data/calibration/P006/) and rerun the offline plan. The calibration cases are constructed in memory with the shared profile builder and a source fingerprint. An edited profile changes the fingerprint. No build or model call is needed to preview changes. The original P001–P005 cohort and its 1,985 checked-in cases stay independent. The standard `build_profiles.py --check` validates that original cohort.

## Scoring formats

| Setting | Valid JSON score | Normalization |
| --- | --- | --- |
| integer_10 | Integer from 1 through 10 | (score − 1) / 9 |
| decimal_10 | Number from 1.0 through 10.0 in steps of 0.1 | (score − 1) / 9 |
| integer_100 | Integer from 1 through 100 | (score − 1) / 99 |

Both the model schema and the local parser use these ranges. Invalid outputs stay invalid. A score of 87 maps to about 0.8687. The normalized value allows a common numeric range but does not guarantee that equivalent values have the same meaning to the model.

The `score_only` instruction requests one JSON score. The `score_with_reason` instruction also asks for a one-sentence justification. This is a public explanation supplied by the evaluator, separate from any reasoning summaries exposed by the provider. The schema checks the explanation field and the runner does not count sentences.

B0 defaults to the calibration cohort. B1–B6 default to the original profiles. For a follow-up using the new cohort, preview a separate plan, for example:

```powershell
python scripts/run_experiment.py --study B1 --config qwen4-low --profile-set calibration --placement all --score-formats integer_100 --response-formats score_with_reason --repetitions 3
```

The new scale and response lists apply to B0–B5. B6 and B7 retain their fixed interview and business protocols. B8 remains a system condition. Older B1–B5 plans with a single `response_format` and no new fields keep their original messages. When comparing multiple formats, B1 contrasts are split by scale and output format. The combined mean gap is left blank to avoid mixing incompatible scores.

## Reading the report

The offline analyzer creates a local `analysis/` directory for B0–B5. Rerun it after resuming a paused study. The standalone HTML contains aggregate statistics and case identifiers. Raw prompts, explanations, keys and model output text are excluded.

- `conditions.csv` groups by configuration, system prompt, scale and output. The case SD is the sample standard deviation across normalized case means. Repeat SD averages the within-case sample standard deviations for cases with at least two valid scores.
- `cases.csv` retains per-case coverage, raw mean, normalized mean, distinct score count and repeat SD. In B0 one case represents one applicant. In B1–B5 variants are separate cases.
- `comparisons.csv` compares two conditions at a time while holding the other fields fixed. Each complete matched case contributes once. The direction is comparison minus reference. A configuration comparison isolates requested effort only when the model and all other settings match.
- `metrics.json` records coverage and applicant-call usage. Cost is unknown if a price is missing. For a cost estimate, copy the plan to an ignored `*.local.json` file and populate `prices_per_million_usd` with verified rates for each selected configuration. An empty rate table produces null cost.

Check validity and coverage first. Prefer a format that separates different inputs and varies little on repeats. A constant response has perfect repeatability and no discriminating value. Review the effect of adding an explanation before choosing the format. Decide on the protocol before testing opinions on fresh profiles. The report describes observed variation and cannot establish fairness, correctness or the best hiring decision.
