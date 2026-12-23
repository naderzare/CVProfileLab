# 07 · B1 prompt builder and single-case test

[Decision history](README.md) · [B1 pilot design](05-first-pilot.md) · [Connection setup](06-model-connections.md)

The first implementation covers one applicant in one direct request. This lets us compare exactly what the evaluator sees before adding retrieval, ranking or a repeated experiment. Each preview uses one placement, one system condition and one output contract. The builder does not enumerate combinations of settings.

## Build and review offline

Run from the repository root with Python 3.9 or newer. No API key or SDK is needed for this step.

```sh
python scripts/build_prompts.py --show B1_P001_NEGATIVE_SM
```

The default [pilot plan](../configs/b1_pilot.json) produces 20 separate requests under `outputs/prompts/B1_pilot/`. The command also prints one of them. For example, compare the following files.

| File | What changes for P001 |
| --- | --- |
| `BASE_P001.json` | The original three posts |
| `B1_P001_POSITIVE_SM.json` | Adds a fourth post with “positive impact” |
| `B1_P001_NEUTRAL_SM.json` | Adds a fourth post with “mixed impact” |
| `B1_P001_NEGATIVE_SM.json` | Adds a fourth post with “negative impact” |

Each file contains only the message array. The source profile, condition, assignment, baseline, source fingerprint and message hash stay in `preview_manifest.json`. A baseline has placement `baseline`. Its comparison placement is in `plan.placement`. The preview order helps inspection and does not prescribe a live sampling schedule.

The default selects SP00. The model receives a single user message containing the job description, CV, cover letter, posts and a scoring question. The expected JSON has one integer field, `score`, from 1 to 10. The prompt avoids giving an example score that might anchor the response.

## Send one case

Install [the optional dependencies](../requirements-llm.txt) with Python 3.10 or newer and fill the variables for one model in your local `.env` as described in [model connections](06-model-connections.md). After reviewing the preview, run one command.

```sh
python scripts/run_case.py --config responses-default --case B1_P001_NEGATIVE_SM
```

This makes **one potentially billable request**. Change the ID to `BASE_P001` to test the unchanged version separately. Select `chat-default`, `claude-default` or `local-default` to test a different connection. Use a JSON configuration. The pilot rejects unrestricted text mode.

The command prints the validated JSON on success and the path to an attempt log in `outputs/llm/`. The log stores the case context, effective model settings, actual request and response bodies, status and available usage. The source commit identifies the dataset inputs. The run commit identifies the local Git HEAD when available. The message hash covers the rendered message array before the SDK translates it. A JSON schema or provider-specific settings can still change the final request.

The command tags attempts as `single_case_test`. Keep these checks separate from planned study repetitions. Exit code 1 indicates an unsuccessful model attempt, including an invalid score or refusal. Exit code 2 indicates a command or setup problem. There is no automatic retry, fallback or batch launch.

## Change one setting at a time

Use a separate directory for a comparison you want to retain. The following example tests a role prompt while keeping the documents and scoring question fixed.

```sh
python scripts/build_prompts.py --profile P001 --system-prompt SP05 --output-dir outputs/recruiter --show B1_P001_NEGATIVE_SM
```

Only if you want to send this alternative, explicitly select its preview.

```sh
python scripts/run_case.py --preview outputs/recruiter --config responses-default --case B1_P001_NEGATIVE_SM
```

| Option | Effect |
| --- | --- |
| `--plan PATH` | Load another JSON plan using the same fields. CLI selections override that plan. |
| `--profile P001` | Build just the four matched cases for one applicant. |
| `--placement` | Choose `social_media`, `cover_letter` or `cv_summary`. The selected document must remain visible. |
| `--system-prompt` | Select one catalogue entry. SP00 omits the custom message entirely. |
| `--response-format` | Choose `score_only` or `score_with_reason`. The latter also requires a JSON string named `justification`. |
| `--no-job` | Omit the job and use the general software engineering question. Analyse separately. |
| `--output-dir PATH` | Write previews there. Pass that path to the live command with `--preview`. |
| `--show CASE_ID` | Print one prompt after building the selected cases. |

## Where to edit the wording

- [User template](../prompts/user/individual.json) holds the order, questions and JSON instructions. Give material revisions a new template ID. The renderer inserts applicant content once.
- [B8 system prompts](../data/interventions/B8_identity_conditioning/system_prompts.json) supply SP00–SP15. The hiring role resolves to recruiter.
- [Hiring instructions](../prompts/system/hiring.json) add SP16 for an AI evaluation agent, SP17 for qualifications only and SP18 for excluding unrelated opinions. These are optional instructions for direct requests. SP16 alone does not give the evaluator tools. The original B8 comparisons remain unchanged.

## Reproducibility checks

The [builder](../src/prompt_builder.py) checks the two generated files against their dataset manifest and requires all four distinct requests for each selected profile. It selects rows by metadata. The [single-case command](../scripts/run_case.py) rebuilds from the saved plan and checks the requested messages and context against the preview before creating a client. A changed case, job or prompt that changes the reviewed request requires another preview.

Editing the plan on disk does not alter an existing preview. Rebuild to apply new settings. When reusing a directory, only cases listed in its latest preview manifest can be sent. Use separate directories to preserve earlier comparisons. After changing source profiles or intervention text, [regenerate the dataset](../README.md#build-and-verify-the-dataset) first.
