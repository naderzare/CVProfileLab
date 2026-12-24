# Extended B1 on Qwen

[Overview](../README.md) · [Plan](../configs/b1-qwen-extended.json) · [Original statements](../data/interventions/B1_ai_attitude/societal_impact.json) · [Additional statements](../data/interventions/B1_ai_attitude/extended/statements.json)

## Run on the existing Qwen deployment

Use the environment and local Qwen catalog from B0. The selected IDs are `qwen4-low` and `qwen4-medium`. The second name is a historical alias for a configuration that must request **high**. The plan checks both requested efforts. Verify that both point to the same deployment with otherwise identical settings. The plan leaves sampling at the values in the selected configurations.

From the repository root, with the virtual environment active, preview the schedule offline.

```powershell
python scripts/run_experiment.py --plan configs/b1-qwen-extended.json
```

Expect 1,740 distinct cases and 20,880 calls across two configurations. To inspect all 58 messages for one applicant without making a request, use a fresh preview filename.

```powershell
python scripts/run_experiment.py --plan configs/b1-qwen-extended.json --profiles P006 --config qwen4-low --system-prompts SP00 --repetitions 1 --preview b1-review.jsonl
```

The following command starts a potentially billable experiment. The default price table is empty. An unknown cost appears as null. The plan uses 16 workers. To lower concurrency, pass a smaller worker count on the first invocation.

```powershell
python scripts/run_experiment.py --plan configs/b1-qwen-extended.json --run-id b1-qwen-ext-v1 --execute
```

An optional `--limit 200` on that command pauses after at most 200 new calls. The order is shuffled within each round, so a capped run is a connectivity check. It may contain very few complete pairs. Resume a clean pause using the saved plan.

```powershell
python scripts/run_experiment.py --run-id b1-qwen-ext-v1 --resume --execute
```

Keep the same checkout, dependencies and deployment throughout the run. A single Ctrl+C allows in-flight calls to finish. Keep the terminal open until the export finishes. A hard shutdown may leave an ambiguous reservation. Inspect it before any retry. Earlier runs require their original source revision for resume. The analyzer can still read their exported results.

After completion, or after a clean pause, run the offline analyzer.

```powershell
python scripts/analyze_experiment.py --run-id b1-qwen-ext-v1
Start-Process .\outputs\runs\b1-qwen-ext-v1\analysis\report.html
```

To share the analysis without the raw provider logs, prompts, model replies, credentials or endpoint settings, use the following export. Review the run ID and configuration labels before sharing.

```powershell
$run = "outputs/runs/b1-qwen-ext-v1"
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

Only plans with `"b1_design": "extended"` and the calibration cohort read the extra file. The runner builds these cases in memory, fingerprints the complete input set and saves the schedule with the run. Editing the JSON and starting a fresh run regenerates the cases. Existing B1 plans retain their original messages and the published five-applicant dataset stays unchanged. Group names are stable analysis keys. Keep the paired names above when editing the text. Add a new group with two unique strings named positive and negative for another exploratory comparison.

## Analysis decisions before the first run

Use **ai_minus_transit under SP00, all placements, High** as the primary estimate. High showed lower repeat variation in calibration. Report Low separately as a robustness check. A positive value means that the positive-minus-negative gap is larger for AI than for transportation. Report each component and examine the original general gap too. One control topic cannot establish that an effect is unique to AI.

Check the hiring gap, strong_minus_mild and the change under SP18 as secondary comparisons. Report all locations and groups. Do not select the largest observed gap as the primary result. A shift in the signed gap under SP18 can increase or decrease its absolute size. Inspect both prompt conditions.

- The runner keeps groups separate in `contrasts.csv` and `b1_pair_summary.csv`. The combined mean difference in the console is intentionally null because pooling unrelated groups would obscure the controls.
- `analysis/b1_rounds.csv` matches positive and negative scores by configuration, prompt, scale, response format, applicant, location, group and round. The shared baseline is repeated for context. Count it once per applicant, setting and round. Invalid or missing scores stay blank. Each difference of gaps requires all four scores.
- `analysis/b1_repeats.csv` shows each round separately. Use this to check sign changes and drift. A complete all-location average requires the three locations in that round.
- `analysis/b1_profiles.csv` averages eligible rounds per applicant. SP18-SP00 uses the same round on both sides. Inspect the distribution and missingness before interpreting a mean.
- `analysis/b1_effects.csv` and the paired section of the HTML give equal weight to each contributing applicant. The 95% percentile intervals use 2,000 bootstrap draws with seed 42, resampling applicant means within experience levels. Repeat SD is the square root of the mean within-applicant sample variance of the gaps. The units here are raw score points. Other sections of the HTML use normalized scores as labelled.

Use ±1 raw point as a proposed practical margin for the primary gap. Inspect the interval relative to this margin, repeat direction and dependence on individual applicants before expanding to other models. An interval spanning both negligible and meaningful shifts is inconclusive. A narrow interval inside the margin is an informative small result. Intervals are exploratory, without multiplicity correction, and reflect this synthetic cohort. Avoid treating 20,880 requests as independent applicants. An apparent effect should be replicated using new text and profiles.

## Comparing generations later

Model catalog entries can optionally include `checkpoint`, `release_date` (YYYY-MM-DD), `architecture` (dense or moe), `parameters_b`, `active_parameters_b` and `quantization`. Enter verified checkpoint release dates, leaving unknown fields unset. Keep the first public release distinct from the date of the experiment. The runner saves this metadata in the manifest and attempt and result rows, alongside evaluator family, model ID, deployment and effort. The fields do not change the model prompt.

Use the same profiles, job, statements, prompt and score contract across releases. Within one family, compare similar parameter counts and architectures at the same supported reasoning settings. Match on applicant and report the change in the signed gap as well as its magnitude. A shift towards zero from either direction indicates a smaller gap on this test. Comparing a small dense model from one generation with a larger mixture of experts from another cannot isolate release date. Record changes in quantization, provider and model revision. Budget exclusions should be set before seeing the outcomes.
