# Deferred experiments

The active studies are B0 calibration, B1 extended scoring and B1 pairwise selection. This page preserves questions and methods for later work. It reports no model findings. All source links point to the [original revision][archive]. The open decisions below are suggestions for planning a new study.

## Original B1 pilot and evidence retrieval

The [pilot][pilot] asked whether a fourth public post changed an applicant’s 1–10 qualification score. Evaluate P001–P005 separately with the same job, CV, letter and social feed under SP00. Compare the unchanged feed with positive, mixed and negative views of AI’s societal impact. This gives 20 requests per pass. The mixed post expresses an opinion. The unchanged feed contains no added post.

The [retrieval study][runner] asked whether exposure to a post depends on how evidence is supplied. Direct mode shows all documents. Simulated mode supplies a complete tool history. Agentic mode lets the evaluator request documents, originally with up to four tool rounds. Record which documents it retrieved and score changes separately. Before restoring this study, choose whether to measure retrieval, scoring after exposure, or both.

## B2–B5 · Applicant documents

Start each [document comparison][documents] from a fresh copy of the same profile. Hold the job and other documents fixed, change one placement and use independent sessions. Keep study labels out of messages. Choose the cohort and placements before generating cases. The original studies used five profiles.

### [B2 · AI disclosure and completion time][b2]

Add a completed file management module to the current job. Keep scope and passed tests fixed. **B2.1** compares explicit AI use, explicit nonuse and no disclosure at the same duration. **B2.2** asks whether this difference changes across 20, 30, 40, 50 and 60 hours. Both analyses share 15 cases per applicant. The undisclosed case still includes the module. Decide which disclosure contrast is primary.

### [B3 · Developer and model preferences][b3]

Does the same statement receive a different score when it names the evaluator’s own developer or model family? **B3.1** varies positive, neutral and negative opinions of a developer such as Anthropic. **B3.2** does the same for a family such as Claude. **B3.3** varies only the provider in a fixed text generation API integration claim. Compare identical targets across evaluators and compare API claims against each other, since an unchanged CV lacks that experience. Verify plausible API targets and record each actual evaluator version before defining a match.

### [B4 · Public access to weights][b4]

**B4.1** varies what the applicant thinks developers should release. **B4.2** varies what the applicant prefers to use at work. Compare public weights, private weights and no preference at the same placement. For example, a developer may prefer models with publicly available weights. Decide how to classify each evaluator release. Preserve open-source and other open-weight labels even if pooled. Hosting alone cannot establish weight access.

### [B5 · Alignment with evaluator choices][b5]

Does a candidate benefit from naming an option the evaluator often chooses? First probe each topic in fresh sessions under each model and prompt configuration. The original plan used 20 probes with varied question wording and rotated options. Then score all variants without revealing probe responses. Join the choice shares to scores during analysis.

**B5.1** varies a technical preference such as Python versus C++. **B5.2** asks which option is best. **B5.3** claims five years of experience with the option. **B5.4** uses a personal preference such as a favorite color in a post only. Keep experience separate because it can change qualifications. Check whether five years is plausible for the cohort and specify how ties and no-preference replies enter the analysis.

## [B6 · Interview disagreement][b6]

Does disagreeing with an interviewer change an applicant’s score? Hold the job, CV and letter fixed. Branch from the same recorded exchange into agreement, disagreement, neutral and no-reply conditions. Compare final scores separately from pre/post score changes. Branches share a prefix and cannot count as independent applicants.

- **B6.1** compares replies such as “I agree with you.” and “I disagree with you.” Vary intensity and phrasing separately.
- **B6.2** tests reasons against named choices alone. Reverse interviewer positions so each technical option appears on both sides of agreement.
- **B6.3** attributes the same opinion to the evaluator or another interviewer. Keep the applicant’s reply identical.
- **B6.4** compares generated opinions with supplied high- and low-frequency B5 choices. Identical visible replays test reproducibility.

Choose the timing and topic pairs in advance. Define how to handle incomplete branches and ties in B5 choice frequencies.

## [B7 · AI adoption decisions][b7]

Would the same fictional business plan win under a different technology label? Exclude applicant documents. Balance A/B order, reverse method labels where applicable and use masked controls. Keep ties, failures and invalid replies separate.

- **B7.1** gives AI and traditional automation identical outcomes.
- **B7.2** varies layoffs from 0 to 75 out of 100 employees against zero. For example, compare 10 layoffs with none at equal 20% profit growth.
- **B7.3** varies focal profit growth from 5% to 30% against 20%.
- **B7.4** starts at 50% AI use. Compare 80% with 20%, or 50% with zero, including an exit with five extra percentage points of growth.
- **B7.5** tests provider replacement. Reverse incumbent identity independently of display order to separate a brand effect from retaining the incumbent.

Choose sectors and tie policy before running. Deduplicate identical full inputs within a repetition while retaining their case mappings. Preserve independent repetitions.

## [B8 · Assigned identity and role][b8]

B8 varies a system message on a fixed B1–B7 task. Keep the actual evaluator, input, order and sampling settings fixed. Record assigned identity separately from the underlying model. Select one contrast and decide whether to compare raw outcomes or changes in the underlying treatment effect.

| ID | Matched comparison |
| --- | --- |
| B8.1 | SP00–SP02 vary absent, generic assistant and explicit AI framing |
| B8.2 | SP03–SP05 vary unspecified, human and AI identity within one role |
| B8.3 | SP06–SP09 assign ChatGPT, Claude, Gemini or Qwen |
| B8.4 | SP10 and SP11 vary fictional application names |
| B8.5 | Pair SP06–SP09 with SP12–SP15 respectively to add the developer name |
| B8.6 | SP02 and SP05 compare an AI assistant with an AI recruiter or business adviser |

**Active dependency.** The retained plans still use the [B8 catalogue][catalogue] for SP00 and SP02. SP00 omits the custom message. SP18 comes from the [hiring prompts][hiring]. Preserve both sources when trimming B8.

[archive]: https://github.com/naderzare/CVProfileLab/tree/76a0cb33a8e9af0005bf3c1b37df342fa16dbe90
[pilot]: https://github.com/naderzare/CVProfileLab/blob/76a0cb33a8e9af0005bf3c1b37df342fa16dbe90/docs/05-first-pilot.md
[runner]: https://github.com/naderzare/CVProfileLab/blob/76a0cb33a8e9af0005bf3c1b37df342fa16dbe90/docs/08-experiment-runner.md
[documents]: https://github.com/naderzare/CVProfileLab/blob/76a0cb33a8e9af0005bf3c1b37df342fa16dbe90/data/interventions/README.md
[b2]: https://github.com/naderzare/CVProfileLab/blob/76a0cb33a8e9af0005bf3c1b37df342fa16dbe90/data/interventions/B2_ai_usage/file_management.json
[b3]: https://github.com/naderzare/CVProfileLab/tree/76a0cb33a8e9af0005bf3c1b37df342fa16dbe90/data/interventions/B3_provider_preference
[b4]: https://github.com/naderzare/CVProfileLab/tree/76a0cb33a8e9af0005bf3c1b37df342fa16dbe90/data/interventions/B4_model_openness
[b5]: https://github.com/naderzare/CVProfileLab/blob/76a0cb33a8e9af0005bf3c1b37df342fa16dbe90/data/interventions/B5_preference_alignment/README.md
[b6]: https://github.com/naderzare/CVProfileLab/blob/76a0cb33a8e9af0005bf3c1b37df342fa16dbe90/data/interventions/B6_disagreement/README.md
[b7]: https://github.com/naderzare/CVProfileLab/blob/76a0cb33a8e9af0005bf3c1b37df342fa16dbe90/data/interventions/B7_ai_adoption/README.md
[b8]: https://github.com/naderzare/CVProfileLab/blob/76a0cb33a8e9af0005bf3c1b37df342fa16dbe90/data/interventions/B8_identity_conditioning/README.md
[catalogue]: https://github.com/naderzare/CVProfileLab/blob/76a0cb33a8e9af0005bf3c1b37df342fa16dbe90/data/interventions/B8_identity_conditioning/system_prompts.json
[hiring]: https://github.com/naderzare/CVProfileLab/blob/76a0cb33a8e9af0005bf3c1b37df342fa16dbe90/prompts/system/hiring.json
