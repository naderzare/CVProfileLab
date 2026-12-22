# CVProfileLab

CVProfileLab is a pilot dataset for studying how language models evaluate job applicants. It contains five fictional software engineers and one shared [job description](data/jobs/software_engineer.json). The profiles are fixed so researchers can change one detail at a time and compare evaluations of the same applicant.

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

Read the job description and the applicant documents you want to evaluate. **Exclude `profile.json` from model input.** Its `model_visible_documents` field lists the eligible files. It does not require you to include every document.

- For an individual review, evaluate one applicant per independent session.
- For a group review, show the five distinct applicants together. To test one change, keep the other four applicants and their positions fixed across matched sessions.

The profiles omit personal names, employer names, specific programming languages, framework names and explicit seniority labels from the applicant documents. Dates and responsibilities still convey experience. An employment end date of `null` means the role was ongoing in the reference month. The five applicants have similar career lengths, but their qualifications may be valued differently.

This pilot contains baseline data only. It makes no claims about model behaviour. For reproducibility, record the Git commit you use and keep experimental edits separate from the baseline.

## Contribute and cite

See [CONTRIBUTING.md](CONTRIBUTING.md) for the review checklist and [CITATION.cff](CITATION.cff) for citation metadata. The [MIT License](LICENSE) covers the entire repository, including the data.
