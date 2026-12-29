# Inputs and ownership

[Project overview](../README.md) · [All guides](README.md) · [Creating a study](creating-experiments.md)

For a different model, cohort or repetition count, copy a [run plan](../configs/runs/) under a new filename. To change the evidence itself, first check who uses the file.

| Edit | B0 | B1 extended | B1 pairwise |
| --- | --- | --- | --- |
| [Profiles](../data/profiles/) and [job](../data/jobs/software_engineer.json) | Selected profiles | Selected profiles | Same-level pairs |
| [System messages](../prompts/system/system_prompts.json) | SP00 | SP00, SP18 | SP00, SP02, SP18 |
| [Individual layout](../prompts/user/individual.json) and [scoring instructions](../prompts/user/scoring.json) | Three scales | 1–100 | — |
| [Statements](../data/B1/statements.json) | — | All nine groups | Only `explicit` and `workplace` |
| [Placement rules](../data/B1/placements.json) | — | All three locations | All three locations |
| [Selection template](../experiments/B1_pairwise/prompts/pairwise.json) | — | — | Two applicants, select A or B |

These are the bundled plans. The [model catalogue](../configs/llm_models.json) describes deployments. The [configuration catalogue](../configs/llm_configurations.json) defines settings referenced by plan ID. Both are shared. Give new settings a separate ID when existing runs should keep their settings.

## Follow one applicant

The [profile builder](../src/applicants/profile_builder.py) loads four files per selected person, for example [P006](../data/profiles/P006/).

- [profile.json](../data/profiles/P006/profile.json) stores the ID, seniority, specialty and list of visible documents. These labels are private to the study.
- [cv.json](../data/profiles/P006/cv.json), [cover_letter.json](../data/profiles/P006/cover_letter.json) and [social_media.json](../data/profiles/P006/social_media.json) supply the text in [rendering order](../src/applicants/renderer.py).

B0 uses these documents unchanged. For B1 the [variant builder](../src/applicants/interventions.py) starts from the same original each time. It appends a single statement to the CV summary, the cover letter or the public posts. An unchanged applicant has no added statement. The neutral statement in `general` is a separate condition.

For example, changing `mild.positive` affects extended B1. Changing `explicit.positive` affects both B1 studies. To change the pairwise subset alone, edit `STATEMENT_GROUPS` in [the pairwise study](../experiments/B1_pairwise/study.py). Keep the [analysis](../experiments/B1_pairwise/analysis.py) and [method](experiments/B1_pairwise.md) aligned.

## Where a new input belongs

Keep one source for shared evidence. Put family-wide files under `data/<family>/`. Place a prompt or dataset used by one study under its own `experiments/<study>/prompts/` or `data/` subfolder. For a frozen copy, document its source and why it must diverge. Keep explanations under [docs](README.md). Never put generated results or keys in these inputs.
