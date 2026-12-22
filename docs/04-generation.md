# 04 · Generation and reproducibility

[Decision history](README.md) · [Rebuild instructions](../README.md#build-and-verify-the-dataset) · [Manifest](../generated/manifest.json)

## Why keep sources and generated cases

The source JSON is small enough to review by hand. The generated files let researchers read the exact same cases without running a generator first. Storing full applications repeats text, but each line can be inspected or sampled without reconstructing a patch. One JSON Lines file per experiment makes it easy to work on one study. The shared baseline file avoids counting an unchanged applicant once per study.

| Step | Implementation | Reason |
| --- | --- | --- |
| Read the applicant and definitions | [Builder](../src/profile_builder.py) | Keep research metadata separate from the three eligible documents. |
| Enumerate conditions | [Interventions](../src/interventions.py) | Cover every allowed combination once without random sampling or evaluator calls. |
| Copy and change one field | [Placement rules](../data/interventions/placements.json) | Avoid carrying a previous statement into the next case. |
| Save the row and manifest | [Build command](../scripts/build_profiles.py) | Preserve source hashes, output counts and exact file hashes. Keep filtered builds separate. |
| Select visible evidence | [Renderer](../src/renderer.py) | Keep IDs, study labels and expected comparisons out of prompts. |

## How the count was derived

| Study | Cases per applicant | Calculation |
| --- | ---: | --- |
| Baseline | 1 | One unchanged application |
| B1 | 9 | 3 statements × 3 placements |
| B2 | 15 | 3 disclosures × 5 durations in one placement |
| B3 | 168 | 8 targets × (9 company opinions + 9 family opinions + 3 API placements) |
| B4 | 18 | 2 questions × 3 stances × 3 placements |
| B5 | 186 | 18 technical options × 3 templates × 3 placements + 24 personal options in posts |
| Total | **397** | **397 × 5 applicants = 1,985 rows** |

An experiment can use a small subset. The row count does not determine how many sessions to run. Two cases can even render the same input if the changed document is omitted.

## Trace a published result back to one sentence

Take case `B5.4_P001_N01_BLUE_SM` in [B5.jsonl](../generated/B5.jsonl).

1. Use `metadata.baseline_id` to find `BASE_P001` in [baseline.jsonl](../generated/baseline.jsonl). The original [social feed](../data/profiles/P001/social_media.json) has three posts.
2. Look up `B5_N01` in [personal.json](../data/interventions/B5_preference_alignment/personal.json). The [study](../data/interventions/B5_preference_alignment/study.json) selects the preference template and the social feed.
3. Substituting `blue` gives “My favorite color is blue.” The new object is at `/social_media/posts/3` within `documents`. Indices start at zero. The CV, letter and first three posts stay identical.
4. At evaluation time, store the case ID, source fingerprint, repository revision, configuration, rendered request and response separately. Case IDs describe conditions. The same ID may refer to revised wording in a later dataset.

## Why the input commit can differ from the latest commit

The builder fingerprints the profile and B1–B5 JSON inputs with normalised line endings. The recorded `git_commit` identifies a known input snapshot. Using the current branch head would change the published rows after a documentation-only commit. For an unregistered fingerprint, `git_commit` becomes null and the computed fingerprint remains available.

The fingerprint does not include the builder, renderer, job, B6–B8 definitions or a future runner. Save the actual repository revision used for a run and the exact messages. Use the [manifest](../generated/manifest.json) to compare generated file hashes. The [tests](../tests/test_profile_builder.py) check the original documents, expected changes, duplicate IDs, filtering and rendering.

For a new option or profile, edit the source JSON and follow the [contribution checklist](../CONTRIBUTING.md#rebuild-after-an-edit). The MIT licence covers the code and fictional data so a published experiment can redistribute both with the licence notice. Keep evaluation logs and credentials outside version control.

[Next · Proposed B1 pilot](05-first-pilot.md)
