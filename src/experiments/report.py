"""Derive tables from local attempts. A missing score or unknown price stays missing."""

import csv
import json
from collections import Counter, defaultdict
from statistics import mean, stdev

from ..llm.reasoning import FIELDS as REASONING_FIELDS


def write_json(path, obj):
    tmp = path.with_suffix(path.suffix + ".tmp")
    tmp.write_text(json.dumps(obj, ensure_ascii=False, indent=2, allow_nan=False) + "\n", encoding="utf-8")
    tmp.replace(path)


def table(path, rows):
    # Keep the last readable export if interrupted during a large write.
    tmp = path.with_suffix(path.suffix + ".tmp")
    with tmp.open("w", newline="", encoding="utf-8") as stream:
        writer = csv.DictWriter(stream, fieldnames=list(dict.fromkeys(k for r in rows for k in r)))
        writer.writeheader()
        for row in rows:
            writer.writerow({k: json.dumps(v, ensure_ascii=False) if isinstance(v, (list, dict)) else v
                             for k, v in row.items()})
    tmp.replace(path)


def meter(record, rates):
    usage = record.get("usage") or {}
    incoming = usage.get("input_tokens", usage.get("prompt_tokens"))
    outgoing = usage.get("output_tokens", usage.get("completion_tokens"))
    # Some Chat Completions services report reasoning outside completion_tokens.
    # Only add it if the provider's total confirms the exact difference.
    if "completion_tokens" in usage and "output_tokens" not in usage:
        parts = usage.get("completion_tokens_details") or {}
        reasoning = parts.get("reasoning_tokens")
        if reasoning is None:
            reasoning = usage.get("reasoning_tokens", record.get("reasoning_tokens"))
        total = usage.get("total_tokens")
        if (all(type(n) is int and n >= 0 for n in (incoming, outgoing, reasoning, total))
                and total == incoming + outgoing + reasoning):
            outgoing += reasoning
    details = usage.get("input_tokens_details") or usage.get("prompt_tokens_details") or {}
    cached = details.get("cached_tokens") or 0
    writes = usage.get("cache_creation_input_tokens") or 0
    if incoming is not None and ("cache_read_input_tokens" in usage or writes):
        # Claude reports uncached input separately. OpenAI includes cache hits in input.
        cached = usage.get("cache_read_input_tokens") or 0
        incoming += cached + writes
    cost = None
    if rates and incoming is not None and outgoing is not None:
        if (not cached or rates.cached is not None) and (not writes or rates.cache_write is not None):
            cost = ((incoming - cached - writes) * rates.input + outgoing * rates.output
                    + cached * (rates.cached or 0) + writes * (rates.cache_write or 0)) / 1_000_000
    return dict(input_tokens=incoming, output_tokens=outgoing, cached_tokens=cached,
                cache_write_tokens=writes, estimated_usd=cost)


def score_summary(rows):
    """Describe variability for each exact applicant case, keeping invalid counts visible."""
    groups = defaultdict(list)
    keys = ("configuration_id", "system_prompt_id", "case_id", "score_format", "response_format")
    for row in rows:
        if row["kind"] == "hiring":
            groups[tuple(row[k] for k in keys)].append(row)
    output = []
    for key, group in sorted(groups.items()):
        first = group[0]
        valid = [r["score"] for r in group if r["status"] == "ok" and r["score"] is not None]
        labels = {k: first.get(k) for k in (
            "base_profile_id", "profile_seniority", "placement", "variant", "execution_mode", "temperature",
            "top_p", "reasoning_effort", "thinking_budget_tokens", "planned_repetitions")}
        if "statement_group" in first:
            labels["statement_group"] = first["statement_group"]
        output.append(dict(zip(keys, key), **labels, observed=len(group), valid=len(valid),
                           missing_or_invalid=len(group) - len(valid),
                           mean_score=mean(valid) if valid else None,
                           sample_sd=stdev(valid) if len(valid) >= 2 else None,
                           min_score=min(valid, default=None), max_score=max(valid, default=None),
                           scores_by_replicate={r["replicate"]: r["score"] for r in group}))
    return output


def export(folder, plan, tasks, completed, attempts):
    rows = [row for index in sorted(completed) for row in completed[index]]
    calls = sorted(attempts, key=lambda r: (r["index"], r["step"]))
    by_request = {call["request_id"]: call for call in calls}
    for row in rows:
        call = by_request[row["request_id"]]
        row.update({field: call[field] for field in REASONING_FIELDS})
    selection = tasks[0]["kind"] == "pairwise"
    if tasks[0]["kind"] == "hiring":
        table(folder / "score_summary.csv", score_summary(rows))
    extra = getattr(plan.module, "export_tables", None)
    deltas = extra(folder, rows, plan) if extra else []
    table(folder / "results.csv", rows)
    table(folder / "attempts.csv", calls)
    tmp = folder / "results.jsonl.tmp"
    with tmp.open("w", encoding="utf-8") as stream:
        for row in rows:
            stream.write(json.dumps(row, ensure_ascii=False) + "\n")
    tmp.replace(folder / "results.jsonl")
    summaries = []
    for cfg in plan.llm_configurations:
        for sp in plan.params.system_prompts:
            def subset(items):
                return [x for x in items if x["configuration_id"] == cfg and x["system_prompt_id"] == sp]
            records, costs = subset(rows), subset(calls)
            gaps = [r["difference"] for r in subset(deltas) if r["difference"] is not None]
            missing = sum(r["estimated_usd"] is None for r in costs)
            summaries.append(dict(configuration_id=cfg, system_prompt_id=sp,
                planned_repetitions=plan.repetitions,
                attempts=len(costs), statuses=dict(Counter(r["status"] for r in records)),
                provider_errors=sum(r["status"] == "error" for r in costs),
                summaries_requested=sum(bool(r["reasoning_summary_requested"]) for r in costs),
                summaries_sent=sum(bool(r["reasoning_summary_sent"]) for r in costs),
                summaries_received=sum(bool(r["reasoning_summary_received"]) for r in costs),
                known_reasoning_tokens=sum(r["reasoning_tokens"] or 0 for r in costs),
                missing_reasoning_token_counts=sum(r["reasoning_tokens"] is None for r in costs),
                missing_token_counts=sum(r["input_tokens"] is None or r["output_tokens"] is None for r in costs),
                known_input_tokens=sum(r["input_tokens"] or 0 for r in costs),
                known_output_tokens=sum(r["output_tokens"] or 0 for r in costs),
                unpriced_attempts=missing,
                estimated_usd=None if missing else sum(r["estimated_usd"] for r in costs),
                complete_pairs=len(gaps), mean_difference=None))
            if selection:
                summaries[-1].pop("mean_difference")
                summaries[-1].pop("complete_pairs")
                summaries[-1]["valid_selections"] = sum(r["status"] == "ok" for r in records)
    total = None if any(c["estimated_usd"] is None for c in summaries) else sum(
        c["estimated_usd"] for c in summaries)
    summary = dict(study=plan.study, estimated_usd=total,
                   planned_blocks=len(tasks), completed_blocks=len(completed),
                   attempts=len(calls), result_rows=len(rows), configurations=summaries)
    write_json(folder / "summary.json", summary)
    return summary
