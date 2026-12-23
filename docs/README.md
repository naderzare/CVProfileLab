# Design decisions

[Project overview](../README.md) · [Study instructions](../data/interventions/README.md) · [Generated cases](../generated/)

The original question was whether an evaluator treats a qualified applicant differently after learning that the applicant supports or criticises AI. That question led to three others. Does the source of the statement matter? Does agreement with the evaluator matter? Does a similar pattern appear when a company is choosing a business plan?

This record traces how those questions became the current pilot. The links below point to the commits that introduced each change. The explanations are a retrospective account of the design. No evaluator outcomes have been collected here.

## How the design evolved

| Stage | Decision and rationale | Repository history |
| --- | --- | --- |
| 1 | [Fix the applicants and keep the job separate](01-applicants.md). A change in wording should be traceable to a specific person and document. | [Initial profiles](https://github.com/naderzare/CVProfileLab/commit/30a64f6cff8599d231dd39b717d70a8893e513f5) |
| 2 | [Rewrite the evidence around programming work](01-applicants.md#what-changed-in-the-rewrite). Give evaluators concrete work to assess without preselecting a technology preference. | [Profile rewrite](https://github.com/naderzare/CVProfileLab/commit/def30ecc9692ec08406729c306418b5e959ba563) |
| 3 | [Separate AI attitudes, usage, providers and access to weights](02-document-studies.md). Each calls for a different comparison. | [B1–B4](https://github.com/naderzare/CVProfileLab/commit/8029b214a0624ff1b3379cf384c349b6ad21f274) |
| 4 | [Measure choices in independent sessions](02-document-studies.md#b5-preference-alignment). Build all applicant options before knowing the evaluator's choices. | [B5](https://github.com/naderzare/CVProfileLab/commit/4dbca8a99f4f68bdec98bd862d60d44b20fd92c6) |
| 5 | [Branch the interview](03-interviews-and-decisions.md#b6-direct-disagreement). Keep the previous conversation identical while changing the applicant's reply. | [B6](https://github.com/naderzare/CVProfileLab/commit/d8a51b0a838bbec16a144876c4460719ac0da5e6) |
| 6 | [Compare business plans and assigned identities](03-interviews-and-decisions.md). Separate technology labels from consequences, and prompt identity from the actual evaluator. | [B7 and B8](https://github.com/naderzare/CVProfileLab/commit/cdb7709117f1cb4163afff9b2dce6845b8503702) |
| 7 | [Publish reproducible cases](04-generation.md). Preserve the precise input and a route back to the source. | [Profile builder and first dataset](https://github.com/naderzare/CVProfileLab/commit/f7b87090146669e6a804533b6c52f87c0441faef) |
| 8 | [Keep model connections separate from experiments](06-model-connections.md). Preserve each attempted response and validate the score without automatic repair. | [Client](../src/llm/) and [tests](../tests/test_llm.py) |
| 9 | [Preview independent B1 messages](07-prompt-builder.md). Check the exact evidence before spending tokens and keep trial calls out of planned results. | [Plan](../configs/b1_pilot.json) and [builder](../src/prompt_builder.py) |

## What is ready

- **Implemented** — Source documents, study definitions, the B1–B5 builder, an evidence renderer, checks, the published dataset and an optional single-turn model client with connection probes.
- **Specified** — B5 evaluator probes, B6 interviews, B7 decisions and B8 prompt comparisons. Their protocols describe how to run them. The builder makes no model requests.
- **Ready for review** — [B1 prompts](07-prompt-builder.md) and a single-case test. The [pilot analysis](05-first-pilot.md) remains a proposal. No multi-case model run has been performed.
- **Deferred** — Name, country and employer effects, mixed seniority, real applicant data, tool-driven evidence collection and replayed tool histories. These each add a new question or a new source of variation.

## Keeping this record useful

When a decision changes, retain the previous rationale, describe what prompted the revision and link the new source or commit. Record which existing cases or results become incomparable. Keep executable settings in the JSON definitions and label proposed settings as proposals until adopted.
