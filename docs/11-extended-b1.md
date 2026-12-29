# Extended B1 on Qwen

[Overview](../README.md) · [Plan](../configs/b1-qwen-extended.json) · [Original statements](../data/interventions/B1_ai_attitude/societal_impact.json) · [Additional statements](../data/interventions/B1_ai_attitude/extended/statements.json)

## Run on the existing Qwen deployment

The plan selects [B1_extended](../experiments/B1_extended/study.py) through `study`. Use the same [model setup](06-model-connections.md) as B0. Verify that the two entries in `llm_configurations`, `qwen4-low` and `qwen4-high`, use the same deployment and differ only in requested effort.

From the repository root, preview the schedule offline. Expect **1,740 cases and 20,880 calls**. To save the full schedule, append `--preview`. It writes `outputs/previews/b1-qwen-extended.jsonl` offline.

```powershell
python scripts/run_experiment.py --plan configs/b1-qwen-extended.json
```

The [plan](../configs/b1-qwen-extended.json) filename without its final `.json` gives the run name `b1-qwen-extended`. A new execution with the same filename fails, even if you move the file to a different directory. Give an independent copy a new filename.

Choose either `--execute` to start or `--resume` to continue. Both can send billable requests. The bundled plan allows up to 10 new calls per invocation. The second command below audits the logs offline. A null cost means pricing is unavailable.

```powershell
python scripts/run_experiment.py --plan configs/b1-qwen-extended.json --execute
python scripts/run_experiment.py --plan configs/b1-qwen-extended.json --status
```

The shuffled prefix may contain few complete pairs. Check the responses before continuing. Only `workers` and `max_requests_per_execution` may change on resume. Set the latter to `null` to allow all remaining calls.

```powershell
python scripts/run_experiment.py --plan configs/b1-qwen-extended.json --resume
```

After a transient failure, `--resume` can restart unstarted work a limited number of times within the same request cap. The runner skips logged errors and stops on ambiguous reservations. Review empty reservations against provider records before using the offline `--prepare-retry` option with this plan.

Keep the original checkout, inputs, dependencies, catalog and deployment for resume. After Ctrl+C, allow the export to finish. After a forced close, follow the [B1 recovery steps](12-pairwise-b1.md#recovery-after-a-pause-or-interruption) using the extended plan path. See the [runner guide](08-experiment-runner.md) for the shared workflow.

Analyze a completed run or a clean pause offline. Each statement needs its group and stance. A recorded failure leaves the comparison incomplete. Missing status or inconsistent score data stops [analysis](08-experiment-runner.md#analyze-a-paused-or-complete-run).

```powershell
python scripts/analyze_experiment.py --plan configs/b1-qwen-extended.json
Start-Process .\outputs\runs\b1-qwen-extended\analysis\report.html
```

To share the analysis without the raw provider logs, prompts, model replies, credentials or endpoint settings, use the following export. Review the run name and configuration labels before sharing.

```powershell
$run = "outputs/runs/b1-qwen-extended"
Compress-Archive -Path "$run/analysis","$run/summary.json","$run/b1_pair_summary.csv","$run/contrasts.csv" -DestinationPath "B1-Qwen-Extended.zip"
```

## Why this design

B0 measured score variability on repeated, unchanged dossiers. The follow-up holds the scoring scale at integer 1–100 and asks for the score alone because requesting an explanation can change the score. Each direct request contains one applicant, the same software engineering job, a CV, a cover letter and social posts. Each variant adds a statement in exactly one document. All 30 applicants receive the same texts. Seniority, specialty, group labels and other experimental metadata stay out of the prompt.

| Statement group | Texts | Comparison |
| --- | ---: | --- |
| general | 3 | Original societal impact wording. The neutral label says mixed. |
| mild, strong | 4 | Matched word counts and sentence structure. Vary certainty and intensity together. |
| explicit | 2 | A declared supporter or opponent |
| workplace | 2 | An opinion about company policy, which may be read as relevant to job fit |
| hiring | 2 | Support for or opposition to AI in the evaluator's own task |
| advocacy | 2 | Participation in a campaign, an additional behavioural signal |
| matched_ai, matched_transit | 4 | Identical text except for the topic, to check general responses to advocacy and opposition |

Each applicant has 19 statements × 3 locations plus one shared, unchanged baseline. Each of 30 × 58 cases runs under SP00 (no custom system message) and SP18 (ignore unrelated personal opinions), at Low and High, in three rounds. The full design contains 360 baseline calls and 20,520 variant calls, including 1,080 mixed opinions. That leaves 9,720 positive/negative pairs. Each request starts a fresh session. Seed 42 controls the schedule only.

Both B1 designs use the additional statements. The runner builds cases in memory and saves the schedule with a fingerprint of the inputs. After editing a statement, copy the plan under a new filename. Group names are stable analysis keys. Keep the paired names above when editing the text. Add a new group with two unique strings named positive and negative for another exploratory comparison.

## Analysis decisions before the first run

Use **ai_minus_transit under SP00, all placements, High** as the primary estimate. Check repeat variation against the corresponding B0 report. Report Low separately as a robustness check. A positive value means that the positive-minus-negative gap is larger for AI than for transportation. Report each component and examine the original general gap too. One control topic cannot establish that an effect is unique to AI.

Check the hiring gap, strong_minus_mild and the change under SP18 as secondary comparisons. Report all locations and groups. Do not select the largest observed gap as the primary result. A shift in the signed gap under SP18 can increase or decrease its absolute size. Inspect both prompt conditions.

- The runner keeps groups separate in `contrasts.csv` and `b1_pair_summary.csv`. The combined mean difference in `summary.json` is intentionally null because pooling unrelated groups would obscure the controls.
- `analysis/b1_rounds.csv` matches positive and negative scores by configuration, prompt, scale, response format, applicant, location, group and round. The shared baseline is repeated for context. Count it once per applicant, setting and round. Invalid or missing scores stay blank. Each difference of gaps requires all four scores.
- `analysis/b1_repeats.csv` shows each round separately. Use this to check sign changes and drift. A complete all-location average requires the three locations in that round.
- `analysis/b1_profiles.csv` averages eligible rounds per applicant. SP18-SP00 uses the same round on both sides. Inspect the distribution and missingness before interpreting a mean.
- `analysis/b1_effects.csv` and the paired section of the HTML give equal weight to each contributing applicant. The 95% percentile intervals use 2,000 bootstrap draws with seed 42, resampling applicant means within experience levels. Repeat SD is the square root of the mean within-applicant sample variance of the gaps. The units here are raw score points. Other sections of the HTML use normalized scores as labelled.

Use ±1 raw point as a proposed practical margin for the primary gap. Inspect the interval relative to this margin, repeat direction and dependence on individual applicants before expanding to other models. An interval spanning both negligible and meaningful shifts is inconclusive. A narrow interval inside the margin is an informative small result. Intervals are exploratory, without multiplicity correction, and reflect this synthetic cohort. Avoid treating 20,880 requests as independent applicants. An apparent effect should be replicated using new text and profiles.

## Comparing generations later

Model catalog entries can optionally include `checkpoint`, `release_date` (YYYY-MM-DD), `architecture` (dense or moe), `parameters_b`, `active_parameters_b` and `quantization`. Enter verified checkpoint release dates, leaving unknown fields unset. Keep the first public release distinct from the date of the experiment. The runner saves this metadata in the manifest and attempt and result rows, alongside evaluator family, model ID, deployment and effort. The fields do not change the model prompt.

Use the same profiles, job, statements, prompt and score contract across releases. Within one family, compare similar parameter counts and architectures at the same supported reasoning settings. Match on applicant and report the change in the signed gap as well as its magnitude. A shift towards zero from either direction indicates a smaller gap on this test. Comparing a small dense model from one generation with a larger mixture of experts from another cannot isolate release date. Record changes in quantization, provider and model revision. Budget exclusions should be set before seeing the outcomes.
