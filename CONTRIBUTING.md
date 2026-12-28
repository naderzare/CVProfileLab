# Contributing

Read the [method for the study](README.md) before editing any design, text or control. Keep the original plan and private results for every completed study. Give a changed design a separate plan and run ID. Keep credentials, deployment overrides and model outputs out of Git.

Before a change, preview the affected plans. After editing, compare the message text, display order, applicant mapping, prompt conditions, repetition counts and score or selection format. Run the offline tests.

```sh
python -m unittest discover -s tests -v
```

Do not include internal IDs, seniority labels or intervention metadata in model messages. Preserve invalid responses as missing outcomes. Check both presentation orders when analyzing pairs.

Keep unimplemented ideas in [deferred experiments](docs/future-experiments.md). For the next reorganization, group each study's plan, method, analysis and tests together. Keep request dispatch, run reservation and resume checks shared. Current paths remain in place for the three active studies.
