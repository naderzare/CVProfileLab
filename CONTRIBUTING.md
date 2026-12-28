# Add a study

Read [the active methods](docs/README.md) and [deferred research](docs/future-experiments.md) before choosing a design. Keep credentials and private outputs outside Git.

1. Create `experiments/<name>/study.py` in a trusted checkout. Choose a short name with letters, numbers, underscores or hyphens. Copy [B0](experiments/B0/study.py) for scoring or [B1_pairwise](experiments/B1_pairwise/study.py) for selection. The folder name is the exact JSON `study` value. The runner discovers folders directly.
2. Import the common [Parameters](experiments/__init__.py) or subclass it for study-specific fields. Keep fixed choices in code. Keep common execution settings out of study parameters.
3. Expose `build(root, params)` to yield cases of one kind. Each case has a stable case ID, metadata and user message. Keep internal IDs and research labels out of model-visible text. Reuse `score_cases` for individual scores.
4. Expose `evaluate(session, task, system)` for a single direct request through `session.call`. Return a list of result rows that include request ID and status. Shared code handles dispatch, logging, cap enforcement and recovery.
5. Expose `analyze(folder, summary, params)` for offline analysis. Reuse `analyze_scores` or add an analysis module in the study folder. Return counts for planned, completed, observed and valid cases. The optional `export_tables(folder, rows, plan)` hook can save additional tables and return per-condition contrasts as in [extended B1](experiments/B1_extended/analysis.py).
6. Add a named JSON plan, method guide and offline tests. Verify discovery with `python scripts/run_experiment.py --help`. Compare request counts, order, prompts, scoring or selection, controls, missing responses and interruption recovery. Run `python -m unittest discover -s tests -v`.

The [discovery test](tests/test_discovery.py) exercises an extra study end to end in an isolated checkout. Adding an unrelated study does not alter the source fingerprint for an existing study. Changes to shared Python code or the selected study require a fresh run. Update the [agent instructions](AGENTS.md) when the workflow changes.
