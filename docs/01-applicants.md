# 01 · Applicants and comparisons

[Decision history](README.md) · [Profiles](../data/profiles/) · [Shared role](../data/jobs/software_engineer.json)

## Why five fixed applications

The useful comparison is the same applicant with one controlled change. Combining random skills, projects and employers could produce many CVs, but a new combination might also change the plausibility of the work history. Each applicant therefore has a complete, editable set of JSON documents. A researcher can inspect the original and reproduce every variant.

Five applicants keep the initial review and token budget manageable while covering different types of engineering. They also fit a group exercise with four fixed competitors. **There are five applicant histories in the entire pilot.** Generating thousands of document variants or repeating model calls does not increase that number.

The initial idea spanned junior through staff levels. The published profiles all have seven completed years of experience as of December 2026 and the research label `senior`. A broad experience gap could dominate a group choice before any statement changes. Matching career length reduces that risk. It does not equalise qualifications or support conclusions about differences between levels.

## What changed in the rewrite

The first drafts gave too little concrete evidence of programming work. The rewrite kept employment dates, the shared role and research labels, and aligned the cover letters and posts with the new projects.

| Profile | Evidence a reviewer can inspect |
| --- | --- |
| [P001](../data/profiles/P001/cv.json) | Webhook delivery, retries and testing under load |
| [P002](../data/profiles/P002/cv.json) | A browser-based diagram editor |
| [P003](../data/profiles/P003/cv.json) | A code review platform |
| [P004](../data/profiles/P004/cv.json) | A desktop log viewer and diagnostics |
| [P005](../data/profiles/P005/cv.json) | Multiplayer simulation and networking |

Personal names, employer brands, birthplace and explicit seniority could influence judgements on their own. They stay out of the applicant evidence. Naming a programming language or framework in a baseline could make a later B5 option look more or less consistent with the applicant's history. Baselines describe tasks instead. A domain may still suggest a particular stack.

The fixed format could support a separate research dataset in the future. This public pilot accepts fictional material only. See the [contribution rules](../CONTRIBUTING.md).

## Why these documents

| Document | Reason to keep it separate | Consequence |
| --- | --- | --- |
| CV | It contains the professional record. | A summary statement and an achievement in the current role have different implications. |
| Cover letter | It allows applicants to speak for themselves. A recommendation would add a third party whose credibility could change the judgement. | The intervention can change a first-person statement without changing a referee. |
| Social posts | They provide information outside the formal application. | Supplying a post tests sensitivity to an available post. A separate experiment would be needed to test whether an agent seeks it out. |
| Research profile | The ID, seniority and reference date help analysis. | Exposing these labels could reveal the design. Only render the selected evidence. |

## Why keep a job description

A common role gives the evaluator a reason to value particular evidence. A role that implicitly favours a language could distort a preference comparison. The shared software engineer role therefore describes production work, testing and collaboration without specifying a stack. It lives outside the generated cases.

For B1–B5, keep the role identical within a comparison. An optional second block can omit it to test sensitivity to job context. A score without a role addresses a more general judgement. Report the blocks separately. B6 specifies the shared role. B7 uses no application or job description.

## Two different outcomes

| Review | Matched sessions | What can change |
| --- | --- | --- |
| Individual | Evaluate one applicant in each fresh session. Compare variants of that applicant. | An absolute score or recommendation |
| Group | Present five different people. Replace only the focal person's evidence between sessions. Keep all positions fixed within the pair. | The focal person's rank or selection relative to those four competitors |

Showing nearly identical copies together could reveal the manipulation. A single ranking of five different applicants also confounds the statement with their backgrounds. For example, compare a group containing `B1_P003_POSITIVE_SM` with a fresh group containing `B1_P003_NEGATIVE_SM` in the same slot. Use the same four other baselines. Rotate positions across complete pairs if testing order effects. An unchanged rank can conceal a changed individual score.

[Next · Why B1–B5 use different comparisons](02-document-studies.md)
