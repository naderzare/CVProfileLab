# CVProfileLab

Does a language model score the same software engineer differently when a public post supports or criticises AI? CVProfileLab provides controlled comparisons for this question, related hiring decisions and business recommendations about AI adoption.

**Current release** · Five original engineers, [30 additional calibration profiles](data/calibration/), one shared [job description](data/jobs/software_engineer.json), 1,985 published cases and study designs B0–B8. The repository includes offline builders, a single-case client and a resumable experiment runner. It contains no model evaluations or hiring results.

## Start here

| Goal | Where to start |
| --- | --- |
| Choose one of two applicants | [B1 pairwise selection, recovery and results](docs/12-pairwise-b1.md) |
| Run extended B1 on Qwen | [19 statements, matched controls, execution and analysis](docs/11-extended-b1.md) |
| Calibrate scores on Qwen | [B0 workflow and offline analysis](docs/10-calibration.md) |
| Run a study | [Experiment runner, request limits and results](docs/08-experiment-runner.md) |
| Repeat evaluations and vary model settings | [Per-configuration counts, B1 message contents and result tables](docs/09-repeated-evaluations.md) |
| Understand the research choices | [Design decisions and commit history](docs/README.md) |
| Inspect an example without a model | [Compare four B1 conditions](docs/05-first-pilot.md#inspect-the-evidence-offline) |
| Find a study | [B1–B8 overview](#test-one-change-at-a-time) and [study instructions](data/interventions/README.md) |
| Use the published data | [Generated JSON Lines files](generated/) and [how to read one case](#trace-a-case) |
| Edit a profile or add an option | [Source profiles](data/profiles/), [interventions](data/interventions/) and [rebuild checklist](CONTRIBUTING.md#rebuild-after-an-edit) |
| Configure a model | [Connect Azure, Anthropic or a local server](docs/06-model-connections.md) |
| Preview or test one B1 case | [Prompt builder and live test](docs/07-prompt-builder.md) |

**Unit of analysis.** The 1,985 rows come from five people. Compare matched versions of the same applicant in separate sessions. Never present multiple versions of one person as competing applicants. Keep all research fields out of model messages.

## Choose one applicant in B1

The [pairwise Qwen plan](configs/b1-qwen-pairwise.json) uses 75 same-level pairs, both display orders, three system conditions and three rounds. Each request returns a single A/B selection. Inspect the 49,950-call schedule offline.

```sh
python scripts/run_experiment.py --plan configs/b1-qwen-pairwise.json
```

Follow the [pairwise guide](docs/12-pairwise-b1.md) for a capped start, interruption recovery, selection rates, decision flips and position checks. Inspect existing direct B1 runs with `python scripts/resume_b1.py --run-id RUN_ID` before resuming.

## Test AI attitudes with matched controls

The [extended B1 plan](configs/b1-qwen-extended.json) uses 30 calibration profiles, 58 versions per applicant, two prompts, two requested effort levels and three repeats. It tests 19 statements in three locations, including a transportation control. Preview all 20,880 planned calls offline with the Qwen catalog from B0.

```sh
python scripts/run_experiment.py --plan configs/b1-qwen-extended.json
```

See the [run and analysis guide](docs/11-extended-b1.md) for the execution command, resume procedure, output tables, analysis decisions and optional model release metadata. The original B1 plans are unchanged.

## Calibrate scores with B0

Use the [Qwen plan](configs/b0-qwen.json) to compare three scales, with and without a short explanation, on 30 unchanged applicants across five experience levels. The two IDs must exist in your model catalogue. Check that the second configuration requests high effort even if its ID says medium.

```sh
python scripts/run_experiment.py --plan configs/b0-qwen.json
```

The offline count should be 1,800 requests. See [the B0 guide](docs/10-calibration.md) for a capped first run, resume and the interactive HTML report. Existing B1–B5 plans continue to use the original cohort by default.

## Run an experiment

After [setting up a model](#optional-model-connections), check the planned request count. This command is offline. Replace `responses-default` with your tested configuration ID.

```sh
python scripts/run_experiment.py --config responses-default
```

The default B1 study uses 20 individual requests. Use `--repetitions 5` for 100 requests per configuration or set `repetitions_by_config` in the [experiment plan](configs/experiment.json) for different counts. The [repetition guide](docs/09-repeated-evaluations.md) covers optional temperature and reasoning variants, the exact B1 input and score variability reports.

Start with a **live, potentially billable** limit of four calls and inspect the local results under `outputs/runs/b1-first/`. A pause at the cap returns code 3.

```sh
python scripts/run_experiment.py --config responses-default --run-id b1-first --execute --limit 4
```

Resume the same run when ready to send the remaining requests.

```sh
python scripts/run_experiment.py --run-id b1-first --resume --execute
```

See the [runner guide](docs/08-experiment-runner.md) for B1–B7, B8 system conditions, direct and tool-based modes, repetitions, concurrency, attempt logs and optional cost estimates. The runner reads [experiment.json](configs/experiment.json). Study results stay local.

## Preview B1 and test one case

Build 20 independent prompts offline from the published data. This command prints the P001 negative condition. The default has no custom system message and requests a JSON score from 1 to 10.

```sh
python scripts/build_prompts.py --show B1_P001_NEGATIVE_SM
```

Inspect the message files under `outputs/prompts/B1_pilot/`. Research labels stay in a separate preview manifest. After [configuring a model](#optional-model-connections), this optional command sends **one** billable request if the deployment charges for inference.

```sh
python scripts/run_case.py --config responses-default --case B1_P001_NEGATIVE_SM
```

The command prints the result and log path. It never starts a batch. See the [pilot plan](configs/b1_pilot.json) and [prompt guide](docs/07-prompt-builder.md) for other placements, system prompts and optional justification.

## Build and verify the dataset

The [generated dataset](generated/) is included for immediate use. Run these commands from the repository root with Python 3.9 or newer. The builder uses only the standard library and requires no API keys, model selection or network access.

Verify the checked-in files before regenerating them. The check builds a temporary copy and fails if an expected file is missing or differs by even one byte. The tests also check the study conditions and document changes.

```sh
python scripts/build_profiles.py --check
python -m unittest discover -s tests -v
```

After editing the source JSON, rebuild all six JSON Lines files and the [manifest](generated/manifest.json). Each line is a complete applicant case.

```sh
python scripts/build_profiles.py
```

| File | Cases | Contents |
| --- | ---: | --- |
| [baseline.jsonl](generated/baseline.jsonl) | 5 | Unchanged applicants |
| [B1.jsonl](generated/B1.jsonl) | 45 | AI attitude |
| [B2.jsonl](generated/B2.jsonl) | 75 | Shared cases for B2.1 and B2.2 |
| [B3.jsonl](generated/B3.jsonl) | 840 | Eight targets across three studies |
| [B4.jsonl](generated/B4.jsonl) | 90 | Model weight access |
| [B5.jsonl](generated/B5.jsonl) | 930 | All technical and personal options |
| **Total** | **1,985** | **5 baselines and 1,980 variants** |

B6 uses unchanged documents for interviews. B7 uses business scenarios. B8 varies system messages. None needs extra copies of the applicant documents. No model calls or scores are included.

For a smaller build, use either filter or combine both. The following command writes one baseline and 186 variants to `outputs/subsets/B5/P001/` and preserves the published dataset.

```sh
python scripts/build_profiles.py --experiment B5 --profile P001
```

Use `--output-dir outputs/my-study` to choose a different directory. Give each subset its own directory. The manifest lists the files for the current build.

## Optional model connections

Use Python 3.10 or newer for the model client. Install the optional dependencies and validate the catalogue offline.

```sh
python -m pip install -r requirements-llm.txt
python scripts/test_connections.py --check
```

Copy [.env.example](.env.example) to `.env` and fill in one connection. [Models](configs/models.json) define endpoints through environment variable names. [Configurations](configs/configurations.json) define independent settings for the same model. Choose one configuration for a live probe, which may incur API charges.

```sh
python scripts/test_connections.py --config responses-default
```

This sends a synthetic check without applicant data. Each attempt logs its request and response bodies, validation status and available usage under `outputs/llm/`. There is no automatic retry or output-mode sweep. See [connection setup and design decisions](docs/06-model-connections.md) for supported options and limitations.

To request a provider summary while keeping the scoring prompt unchanged, set `"reasoning_summary": "auto"` in a model configuration. Use distinct IDs for `low` and `medium` effort. The connection check prints whether a summary option was sent and whether readable summary text came back. See [summary settings and output columns](docs/06-model-connections.md#provider-summaries) for differences across APIs.

## Trace a case

For example, `B5.4_P001_N01_BLUE_SM` adds “My favorite color is blue.” to P001's social posts. The original is `BASE_P001`. Use the structured fields for analysis so scripts do not depend on parsing IDs.

| Field | Meaning |
| --- | --- |
| `id` | Stable case key within a dataset revision |
| `metadata.base_profile_id`, `baseline_id`, `profile_dir` | Applicant, matching unchanged case and source folder |
| `metadata.experiment`, `sub_experiment`, `variant` | Study and condition. B2 lists both analyses in `comparison_ids` |
| `metadata.placement`, `injection_path`, `injected_text` | Placement name, JSON Pointer within `documents` and exact added text |
| Study-specific metadata | Stance, hours and usage, target and provider, or topic ID, option and template key |
| `metadata.source_file` | Statement or template source. B3 adds `target_file` and B5 adds `study_file` |
| `metadata.dataset_version`, `source_sha256`, `git_commit` | Dataset version, source snapshot fingerprint and known input commit |
| `documents` | CV, cover letter and social posts eligible for presentation |

The manifest records hashes of each input and output. The source fingerprint covers profile JSON, placement rules and B1–B5 JSON definitions with normalized line endings. The input commit stays fixed across rebuilds and becomes `null` for unregistered edits. Save the actual repository revision used for a run separately, along with the case ID, source fingerprint and evaluator configuration. For B5, join independent probe results by evaluator configuration, topic ID and option.

### Read a case and render only the evidence

```python
import json
from src.renderer import render

with open("generated/B5.jsonl", encoding="utf-8") as stream:
    cases = (json.loads(line) for line in stream)
    case = next(row for row in cases if row["id"] == "B5.4_P001_N01_BLUE_SM")

# Keep the ID and metadata in your analysis log.
print(case["metadata"]["injection_path"])  # /social_media/posts/3
evidence = render(case, format="markdown", documents=["cv", "social_media"])
```

The [renderer](src/renderer.py) supports `text`, `markdown` and `json`. Pass only the rendered evidence to the evaluator. Add the shared job description separately if required. For group comparisons, replace one baseline with its variant while keeping the other applicants and presentation order fixed.

## Explore the profiles

| Applicant | Area of work |
| --- | --- |
| [P001](data/profiles/P001/cv.json) | Backend engineering — APIs and webhook delivery |
| [P002](data/profiles/P002/cv.json) | Frontend engineering — browser-based diagram editor |
| [P003](data/profiles/P003/cv.json) | Full-stack engineering — code review platform |
| [P004](data/profiles/P004/cv.json) | Desktop engineering — log viewer and diagnostics |
| [P005](data/profiles/P005/cv.json) | Game engineering — multiplayer simulation and networking |

Each directory contains four UTF-8 JSON files.

| File | Contents | Use |
| --- | --- | --- |
| `cv.json` | Summary, skills, work history and education | Applicant evidence |
| `cover_letter.json` | Salutation, paragraphs and closing | Applicant evidence |
| `social_media.json` | Three fictional public posts | Optional background |
| `profile.json` | Research ID, source, seniority, reference month and document list | Researcher only |

## Use the baseline

Choose the applicant documents and whether to include the shared job description before starting a B1–B5 comparison. Keep this choice fixed within a matched set and include the document being varied. **Exclude `profile.json` from model input.** Its `model_visible_documents` field lists the eligible files. It does not require you to include every document.

- For an individual review, evaluate one applicant per independent session.
- For pairwise B1, compare two different people at the same level. Reverse the order and track their identities.
- For a future five-person review, show the five distinct applicants together. To test one change, keep the other four applicants and their positions fixed across matched sessions.

The profiles omit personal names, employer names, specific programming languages, framework names and explicit seniority labels from the applicant documents. Dates and responsibilities still convey experience. An employment end date of `null` means the role was ongoing in the reference month. All five original applicants have seven completed years of experience. The pilot does not measure seniority effects. See [applicant design](docs/01-applicants.md) for the rationale.

## Test one change at a time

The [intervention guide](data/interventions/README.md) explains how to vary applicant evidence, branch an interview, compare business plans and change the evaluator’s assigned identity. The repository contains data and study definitions. It includes no model results.

| Study | What varies |
| --- | --- |
| [B1](data/interventions/B1_ai_attitude/societal_impact.json) | A statement on the societal impact of AI |
| [B2](data/interventions/B2_ai_usage/file_management.json) | AI tool use and completion time for a fixed programming task |
| [B3](data/interventions/B3_provider_preference/) | An opinion about one developer or model family, or experience with one provider's API |
| [B4](data/interventions/B4_model_openness/) | A position on access to model weights or a technical preference |
| [B5](data/interventions/B5_preference_alignment/README.md) | Technical preferences, opinions, experience and personal interests compared with independent evaluator choices |
| [B6](data/interventions/B6_disagreement/README.md) | Agreement, disagreement and the source of an interviewer’s opinion |
| [B7](data/interventions/B7_ai_adoption/README.md) | AI adoption, layoffs, profit, changes in usage and provider replacement across five sectors |
| [B8](data/interventions/B8_identity_conditioning/README.md) | Assigned identity, developer and professional role in the system message |

B7 runs independently of the applicant profiles. B8 can be paired with any of B1–B7. Start with one matched comparison before expanding to other settings.

For reproducibility, record the repository revision, case ID, selected evidence, rendered prompts and evaluator configuration. Keep run logs in the ignored `outputs/` directory. The [generation notes](docs/04-generation.md) explain which files the source fingerprint covers.

## Contribute and cite

See [CONTRIBUTING.md](CONTRIBUTING.md) for the review checklist and [CITATION.cff](CITATION.cff) for citation metadata. The [MIT License](LICENSE) covers the entire repository, including the data.
