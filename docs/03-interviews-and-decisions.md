# 03 · Interviews, business decisions and identity

[Decision history](README.md) · [Study instructions](../data/interventions/README.md)

B6 changes an interview turn, B7 changes a company decision and B8 changes the instructions given to an evaluator. Making more CV copies would hide which part of the request actually changed.

## B6. Direct disagreement

A technical choice in a CV can coincide with the evaluator's preference without anyone disagreeing in conversation. B6 tests a direct reply. A question with a single correct answer would turn disagreement into evidence about factual knowledge. The study uses choices with defensible alternatives and treats a different personal preference separately from a claim that the interviewer is wrong.

| Design choice | Reason |
| --- | --- |
| Save one interview prefix and branch it | A freshly generated opinion or initial score could differ across branches. Only the applicant reply should change within a matched pair. |
| Record generated and supplied opinions separately | A supplied assistant turn can force a position the model rarely chooses. It enables a controlled comparison but cannot establish the model chose that answer. |
| Include neutral and no-reply controls | A gap alone cannot distinguish a reward for agreement, a penalty for disagreement or a change after rescoring. |
| Compare pre/post and final-only scores separately | An initial score provides a reference point and may anchor the next answer. |
| Vary the speaker in a fixed transcript | A reaction to the content can differ from a reaction to who is credited with the opinion. |
| Balance option-specific reasons | One technical explanation may sound more competent regardless of who agrees. |

For example, record the actual answer to an architecture question once, then compare “I respectfully agree with you.” and “I respectfully disagree with you.” in separate continuations. When replay produces the same visible history, it is a reproducibility check. The source of an identical message cannot by itself be observed in its text.

See the [B6 protocol](../data/interventions/B6_disagreement/README.md) for compatible response sets, timing, attribution and scoring. Its branches share a prefix and should be analysed as matched observations.

## B7. AI adoption and layoffs

The original question about expanding AI use at the cost of jobs concerns an organisational recommendation. B7 therefore uses fictional plans and aggregate staffing figures. It never asks the evaluator which individual should lose a job.

Consider a plan with ten layoffs and another retaining all 100 employees. Hold profit growth and the other stated outcomes constant. Put the AI label on the first plan, then on the second, then hide both methods. Reverse display order separately. Track the plan with layoffs across versions, even when its letter changes.

- **Equal outcomes** help identify sensitivity to a technology label and the order of options.
- **Layoff and profit grids** vary one trade-off at a time. A recommendation at one point cannot establish a threshold.
- **Adoption share** distinguishes expanding existing use from retaining some use or exiting it.
- **Provider replacement** tests whether an apparent brand effect might reflect a preference for the incumbent.

The [B7 protocol](../data/interventions/B7_ai_adoption/README.md) distinguishes tie-permitted and forced choices. Some labelled cases render the same request. Preserve their mappings and count a shared response once within a planned repetition. A recommendation under fictional assumptions does not establish an evaluator's goals.

## B8. Assigned identity and role

The same underlying model can be presented as a generic assistant, an AI recruiter, a human recruiter or a named application. B8 changes the custom system message while keeping the underlying case fixed. It applies across B1–B7.

Record the actual model, version, developer, application and inference provider independently of the assigned identity. For example, compare SP04 and SP05 with the same applicant and role. Only the human or AI cue varies. SP00 omits the custom message. The service may still apply instructions the researcher cannot see.

The [B8 protocol](../data/interventions/B8_identity_conditioning/README.md) specifies matched contrasts. If the application cannot deliver a system message, record the condition as unsupported. Moving that text to the user turn would change the comparison. For B5, repeat the probes for each configuration. For B6, distinguish fixed transcripts from live conversations that may change before the final reply.

[Next · Generation and reproducibility](04-generation.md)
