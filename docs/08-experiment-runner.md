# 08 · Running an experiment

[Decision history](README.md) · [Settings](../configs/experiment.json) · [CLI](../scripts/run_experiment.py) · [Model setup](06-model-connections.md)

See [repeated evaluations](09-repeated-evaluations.md) for per-configuration counts and a walkthrough of the B1 request.

For B0, see [calibration](10-calibration.md) for the new cohort, score scales, output formats and standalone reports.

## First run

Use Python 3.10+ with the optional dependencies installed. Run commands from the repository root. Replace `responses-default` with the ID you tested. The default plan scores five fictional applicants individually, each in four independent conditions with the shared job and all three documents. SP00 omits the custom system message. Only the stance in a social post changes between the three statement conditions.

**1. Check the files and count requests offline.**

```sh
python scripts/build_profiles.py --check
python scripts/run_experiment.py --config responses-default --preview outputs/b1-preview.jsonl
```

This builds 20 B1 requests without connecting to a model. Preview files contain research metadata and model input fields for inspection. The file must be new. Never send the entire preview row to a model. The runner constructs messages from the selected plan. It does not read the separate single-case preview directory.

**2. Start with a hard cap of four actual API requests.** This is a live command. It may incur charges. The four requests follow the shuffled schedule and may involve different applicants.

```sh
python scripts/run_experiment.py --config responses-default --run-id b1-first --execute --limit 4
```

Inspect `outputs/runs/b1-first/results.csv`, `attempts.csv` and one raw log. Check the model, messages, scores, completion status and token usage. These attempts are part of this run. For an independent smoke test, use a separate run ID with `--profiles P001` to limit the entire plan to one matched set.

**3. Continue the same plan.** Use the existing run ID. The following command allows all remaining calls.

```sh
python scripts/run_experiment.py --run-id b1-first --resume --execute
```

To cap the next invocation, add `--limit 4` again. When all four initial requests have been recorded in a successful 20-request B1 run, at most 16 remain. A completed run can be resumed without repeating calls.

## Choose the comparison

For a deployment with custom system prompts, test at least one nonempty condition with the actual study. The basic connection probe only sends a user message. This example previews four B1 evaluations using one profile and one system prompt.

```sh
python scripts/run_experiment.py --study B1 --config responses-low --profiles P001 --placement social_media --system-prompts SP17 --repetitions 1
```

If a provider rejects an effort value, use a supported value in that deployment's configuration and document the actual effort separately from the configuration ID. The runner sends the configured value without an automatic fallback. After a code or configuration change, keep the old results and choose a new run ID. Repeating an unchanged HTTP 400 request generally repeats the error.

Each example below is a dry run. Start a new live run by adding a unique `--run-id NAME` and `--execute` to the chosen command. Consider adding a small `--limit` to the first invocation. Model IDs, system prompts and repetitions multiply the number of requests. No other combinations run automatically.

| Question | Example arguments after `python scripts/run_experiment.py` |
| --- | --- |
| B1, compare the four social conditions for one person | `--study B1 --profiles P001` |
| B2, AI use across task durations | `--study B2 --profiles P001` |
| B3.1, attitude toward one company | `--study B3.1 --targets openai --placement cover_letter` |
| B4.2, technical access preferences | `--study B4.2 --placement cv_summary` |
| B5.4, personal colour preferences | `--study B5.4 --topics B5_N01 --profiles P001` |
| B6.1, disagreement with a generated architecture opinion | `--study B6.1 --topics B5_T05 --profiles P001 --timing pre_post` |
| B6.2, reasoned and named choices | `--study B6.2 --topics B5_T05 --profiles P001` |
| B6.3, attribution to self or another interviewer | `--study B6.3 --topics B5_T05 --profiles P001` |
| B6.4, generated and supplied opinions after probes | `--study B6.4 --topics B5_T05 --profiles P001` |
| B7.2, ten layoffs in customer support | `--study B7.2 --sectors S02 --conditions L10 --decision-mode allow_tie` |
| B8, compare two assigned identities on B1 | `--study B1 --system-prompts SP04 SP05` |

B8 is a factor on another study. Keep the same configuration and use two or more system IDs to match cases by `match_id`. The role resolves to business adviser for B7 and recruiter for hiring. SP16–SP18 are extra hiring instructions. For B6 select one sub-study per run. B7.1–B7.5 are available separately or together as B7.

## Controls and defaults

- **Settings** — Copy [experiment.json](../configs/experiment.json) to an ignored path such as `outputs/my-plan.json` and use `--plan outputs/my-plan.json`. The runner reads that file as its settings. CLI values override the selected file. Use `--help` to list flags. The single-case [B1 preview plan](../configs/b1_pilot.json) is separate. The two default B1 message sets are checked for equality in tests.
- **Configuration** — Use `--config responses-low responses-high` for multiple configurations. The JSON key is `configurations`. The same model can have several configurations. Use `--system-prompts SP00 SP05` to cross each with two custom prompt conditions.
- **Scheduling** — Default seed 42, one repetition and one worker. Use `--seed 73 --repetitions 3 --workers 2` to change them. The runner shuffles blocks within each phase. Each model request is independent except for deliberately shared interview prefixes and tool continuations. Worker completion order can differ from schedule order. Start with one worker if rate limits are uncertain.
- **Documents** — B1 defaults to social media. B2–B5 default to all eligible placements. Select `--placement cv_summary`, `cv_work`, `cover_letter`, `social_media` or `all`. One unchanged baseline per applicant is shared across selected placements. B2.1 and B2.2 share B2 rows. B1–B5 accept `--no-job` and `--response-format score_with_reason`. The default is `score_only`.
- **Profiles** — Use `--profiles P001 P003` to select a subset. Each evaluation concerns one applicant. Group ranking is outside this implementation. B7 has no applicants.

### Evidence acquisition for B1–B5

Use one value of `--mode` per run. The runner never accesses public sites, external tools or real applicant data.

| Mode | Evidence delivery | Upper bound per applicant case |
| --- | --- | ---: |
| `direct` | Render the job when enabled, CV, letter and social feed in one message. | 1 |
| `simulated` | Construct a native assistant tool history with all eligible lookups and their results before asking for a score. | 1 |
| `agentic` | Offer the same read-only tools. Return only the evidence requested by the model, then ask for the next turn. | 1 + `--max-tool-rounds` (default 4 rounds) |

Tools accept an empty object and are scoped to the current applicant. In agentic mode the final permitted request omits tool definitions. Unsupported calls and malformed arguments stop that case. The `retrieved` field records the tool names. A missed post can indicate that the evaluator never requested it. Keep tool selection and scoring outcomes separate. Some deployments may reject supplied histories, native schemas with tools or a particular reasoning setting. Run a small check for each configuration before scaling.

### Protocol-specific behaviour

- **B5** — The runner executes [independent probes](../data/interventions/B5_preference_alignment/README.md) before applicant cases. The default is 20 per selected topic per configuration and system condition, shared across applicant repetitions. Change with `--probe-count`. Question permutations and rotated option orders use separate deterministic streams. All eligible applicant options remain in the study. Choice shares use valid selections, with null shares if none were selected.
- **B6** — The [interview protocol](../data/interventions/B6_disagreement/README.md) uses plain integer scores, the job, CV and letter. Use `--timing post_only` (default) or `pre_post`. B6.1 offers `--reply-set intensity` or `phrasing` for technical topics. B6.2 prespecifies the first two listed options and tests both interviewer positions. B6.3 rotates the supplied choice across repetitions. B6.4 probes the same configuration first. Tied extremes make the supplied pair ineligible. Repeated visible histories are flagged as replay checks. The schedule is an upper bound because an invalid prefix can skip branches.
- **B7** — The [decision protocol](../data/interventions/B7_ai_adoption/README.md) uses exact A, B or TIE tokens. Both orders and both response modes run unless a mode is selected. Identical user messages within a configuration, system condition and repetition share one request. The full grid has 870 distinct calls and 1,100 result mappings. Use the shared request ID to avoid counting a response twice as independent evidence.

B5 probes, B6 and B7 use the protocol's plain text contract even when the configuration uses structured output for applicant scores. Their effective settings are saved with the call. The actual evaluator's model family comes from the model catalogue. Verify it before interpreting provider or identity effects.

## Inspect the results

Everything under `outputs/runs/<run-id>/` is local and ignored by Git.

| Output | Contents |
| --- | --- |
| `manifest.json` | Effective plan, deployment names, endpoint fingerprints, package versions, Git commit when available, source and schedule hashes |
| `schedule.jsonl` | Seeded blocks with stable IDs, condition metadata and inputs for generating turns |
| `calls/<block>-<step>/` | One redacted SDK record per attempted turn, including returned reasoning fields, usage and raw bodies |
| `attempts.csv` | One row per provider request, with latency, status, tokens and estimated cost |
| `results.jsonl`, `results.csv` | One row per completed outcome or case mapping. Join with attempts by request ID and task ID. |
| `preferences.json` | B5 and B6.4 choice distributions, including zero counts, non-selections and tied favourites |
| `score_summary.csv` | Per-case B1–B5 scores by replicate, valid counts and sample standard deviations |
| `b1_pair_summary.csv` | B1 differences by applicant, placement, configuration and system condition across repetitions |
| `contrasts.csv` | Matched B1 positive minus negative differences or B6 disagreement minus agreement differences. Missing pairs have no difference. |
| `summary.json` | Block progress, usage, costs, statuses and available paired means by configuration and system prompt |

The summary is descriptive. Pooling placements or interview conditions can hide different effects. Inspect the matched rows before reporting comparisons. Repetitions are additional observations of the same applicants. The sample contains only five applicant histories.

## Cost estimates

The default catalogue has no assumed prices. Set the optional `prices_per_million_usd` mapping in the plan using your actual deployment rates. Keys are configuration IDs. This example uses **illustrative** prices per million tokens.

```json
{
  "prices_per_million_usd": {
    "responses-default": {"input": 2.0, "output": 8.0, "cached": 0.5, "cache_write": 2.5}
  }
}
```

For Chat Completions, some services report reasoning tokens separately. The runner adds them to output usage only when the reported total exactly equals input plus completion plus reasoning. This covers Grok responses with separate counts and keeps inclusive totals such as DeepSeek's from being counted twice. Missing or inconsistent totals leave the reported completion count unchanged. The original provider usage stays in each call log. Do not add the separate reasoning column to the corrected output a second time.

Costs are estimates from reported token usage. Cached input and cache writes are counted separately where reported. Unknown prices or missing usage produce a null total. Check `unpriced_attempts` and the per-call rows. Additional provider fees and pricing tiers are outside this calculation. The hard cap is on requests, not dollars.

## Interruption and recovery

The runner reserves a directory before each call. Resume reconstructs prior turns from the saved records. A transport or provider error pauses new dispatch. Already active workers may finish. Resume preserves recorded failures and continues other cases. A response-format error, refusal or truncated answer is recorded without a correction request. Do not turn missing scores into zeros.

The run ID is locked against concurrent execution. Resume requires the same effective configuration, endpoint, deployment, source, SDK versions and schedule. Keep those files stable until the run finishes. On an ambiguous reservation with no complete log, the runner stops to avoid accidentally billing a second time. Inspect the provider history before making a new run. Do not delete reservations to force a retry.

Exit code 3 means the schedule paused, including at a request cap. Code 1 indicates a completed schedule with provider errors. Code 2 indicates a setup or validation failure. Code 0 can still include invalid study replies. Inspect the status counts. Ctrl+C stops new scheduling and lets active workers finish. Run the resume command to reconstruct tables from saved calls.
