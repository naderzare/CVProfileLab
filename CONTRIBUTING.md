# Contributing to CVProfileLab

Please use English and UTF-8 throughout. The baseline consists of complete, individually written profiles. Preserve each applicant's career history across documents.

## Add a synthetic profile

1. Choose the next unused ID and create a folder such as `data/profiles/P006/`. Use [P001](data/profiles/P001/) as a guide to the JSON fields.
2. Write a CV, a cover letter and three short public posts. Give the applicant a coherent work history and concrete examples. Use a description of each employer in place of its name.
3. Set `profile_id` to the folder name in `profile.json`. Keep the source, seniority and other research labels in that file. Use `YYYY-MM` for dates and `null` for the current role's end date.
4. Update the profile table in the README. Explain the change in a pull request.

## Review checklist

- Use fictional material only. Exclude personal identifiers, contact details and links to real applicants.
- Check that the dates, completed years of experience, achievements and cover letter agree.
- Keep the baseline free of AI opinions, named programming languages, product names and tools that reveal a particular technology stack.
- Keep experimental variants separate from the baseline. Document any correction to an existing profile so earlier results can be traced to their original version.
- Check that all four files parse as JSON and that the document list excludes `profile.json`.

From the repository root, run this quick syntax check with Python 3.

```sh
python -c "import json, pathlib; files = list(pathlib.Path('data').rglob('*.json')); assert files; [json.loads(p.read_text(encoding='utf-8')) for p in files]; print(len(files), 'JSON files parsed')"
```

## Edit an intervention

Keep reusable text in [data/interventions](data/interventions/README.md). Preserve existing study IDs and use the shared placement names. When adding a B3 target, give it a unique ID and provide both the developer name and the model family. Keep evaluator selection separate. Check the rendered text for spacing, unmatched placeholders and unintended changes to other fields.

### Add a B5 topic

Use a stable, unique topic ID and a list of options that remain distinct after case folding. Provide three comparable questions and use the same option labels in both stages. Include one `{option}` placeholder in each applicable template. Technical topics need preference, opinion and experience templates. Personal topics need one short preference sentence. Verify each substitution and update the counts in both intervention guides. Keep observed model choices outside the static topic files.

### Edit a B6 interview

Follow the [B6 protocol](data/interventions/B6_disagreement/README.md). Pair each change in wording with a matching agreement and disagreement reply. Reuse B5 topic IDs and keep reason keys in sync with technical option labels. Verify both timing modes, including the branch without an applicant reply. Keep the applicant documents unchanged.

### Edit a B7 decision or B8 prompt

For [B7](data/interventions/B7_ai_adoption/README.md), check each sector with both plan orders. Verify that masking removes the technology names and that label swaps leave all numerical outcomes unchanged. Recount identical rendered messages when changing the grid.

For [B8](data/interventions/B8_identity_conditioning/README.md), keep prompt IDs stable and specify the intended comparison. Check role substitutions for both hiring and business decisions. Keep custom system text separate from the task and record actual evaluator details independently.
