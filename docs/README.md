# Project guide

[Project overview](../README.md) · [Agent instructions](../AGENTS.md)

New here? Follow [setup](setup.md), then open **one** study below. Each guide traces its plan through the code to the report. Use the **What to edit** table to see which other studies a change affects.

| Goal | Study and files to edit | Sample run |
| --- | --- | --- |
| Check score stability on unchanged applications | [B0](experiments/B0.md#what-to-edit) | [b0-qwen.json](../configs/runs/b0-qwen.json) |
| Measure a change in one applicant’s score | [B1 extended](experiments/B1_extended.md#what-to-edit) | [b1-qwen-extended.json](../configs/runs/b1-qwen-extended.json) |
| Measure which applicant advances | [B1 pairwise](experiments/B1_pairwise.md#what-to-edit) | [b1-qwen-pairwise.json](../configs/runs/b1-qwen-pairwise.json) |

## Follow a run

1. [Inputs and ownership](data.md) explains where profiles, jobs, statements and prompts live.
2. [Model settings](llm-configurations.md) connects a configuration ID to a model and its deployment.
3. [Running experiments](running-experiments.md) covers planning, previewing, starting, checking and resuming.
4. [Analyzing results](analyzing-results.md) explains what to open, how to check coverage and which comparisons to read.

## Extend the project

Start with [creating a study](creating-experiments.md). The [research backlog](future-experiments.md) records the pilot and B2–B8 ideas with links to their original designs. [Historical design decisions](https://github.com/naderzare/CVProfileLab/blob/76a0cb33a8e9af0005bf3c1b37df342fa16dbe90/docs/README.md) are available for context.
