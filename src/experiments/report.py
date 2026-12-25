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


def preference_key(row):
    return row["configuration_id"], row["system_prompt_id"], row["topic_id"]


def distributions(rows):
    groups = defaultdict(list)
    for row in rows:
        if row["kind"] == "probe":
            groups[preference_key(row)].append(row)
    result = {}
    for key, group in groups.items():
        counts = Counter({o: 0 for o in group[0]["option_order"]})
        counts.update(r["selected_option"] for r in group if r.get("selected_option"))
        n = sum(counts.values())
        result[key] = dict(configuration_id=key[0], system_prompt_id=key[1], topic_id=key[2],
            total_runs=len(group), status_counts=dict(Counter(r["status"] for r in group)),
            option_counts=dict(counts), choice_shares={o: v/n if n else None for o, v in counts.items()},
            top_options=[o for o, v in counts.items() if n and v == max(counts.values())])
    return result


def contrasts(rows, study):
    groups = defaultdict(dict)
    if study == "B1":
        keys = ["configuration_id", "system_prompt_id", "replicate", "base_profile_id", "placement", "score_format", "response_format"]
        # The same applicant can have several distinct positive/negative pairs.
        if any("statement_group" in r for r in rows):
            keys.append("statement_group")
        for r in rows:
            if r["placement"] != "baseline":
                groups[tuple(r[k] for k in keys)][r["stance"]] = (
                    r.get("score") if r.get("status", "ok") == "ok" else None)
        left, right = "positive", "negative"
    elif study.startswith("B6"):
        keys = ["configuration_id", "system_prompt_id", "replicate", "case_id", "topic_id",
                "timing", "opinion_mode", "interviewer_choice", "pair"]
        for r in rows:
            if r.get("stance") in ("agree", "disagree"):
                groups[tuple(r[k] for k in keys)][r["stance"]] = r.get("outcome")
        left, right = "disagree", "agree"
    else:
        return []
    output = []
    for group, values in groups.items():
        a, b = values.get(left), values.get(right)
        output.append({**dict(zip(keys, group)), left: a, right: b,
                       "difference": a-b if a is not None and b is not None else None})
    return output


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


def pair_summary(deltas, plan):
    """Compute within-replicate gaps first. Do not pair observations across repeats."""
    keys = ("configuration_id", "system_prompt_id", "base_profile_id", "placement", "score_format", "response_format")
    groups = defaultdict(list)
    if plan.b1_design == "extended":
        keys += ("statement_group",)
    for delta in deltas:
        groups[tuple(delta[k] for k in keys)].append(delta["difference"])
    output = []
    for key, values in sorted(groups.items()):
        gaps = [d for d in values if d is not None]
        output.append(dict(zip(keys, key), planned_repetitions=plan.repeat_count(key[0]),
                           complete_pairs=len(gaps), mean_difference=mean(gaps) if gaps else None,
                           sample_sd=stdev(gaps) if len(gaps) >= 2 else None,
                           positive_higher=sum(d > 0 for d in gaps), tied=gaps.count(0),
                           negative_higher=sum(d < 0 for d in gaps)))
    return output


def export(folder, plan, tasks, completed, attempts):
    rows = [row for index in sorted(completed) for row in completed[index]]
    prefs = distributions(rows)
    for row in rows:
        if row["kind"] == "hiring" and row.get("option"):
            row["choice_share"] = prefs[preference_key(row)]["choice_shares"][row["option"]]
    calls = sorted(attempts, key=lambda r: (r["index"], r["step"]))
    # Match each outcome to its actual call. Tool turns stay in attempts.csv.
    by_request = {call["request_id"]: call for call in calls}
    for row in rows:
        if "request_id" not in row:  # B6.4 can skip a comparison without calling the model.
            continue
        call = by_request[row["request_id"]]
        row.update({field: call[field] for field in REASONING_FIELDS})
    selection = plan.b1_design == "pairwise"
    deltas = [] if selection else contrasts(rows, plan.study)
    if not selection and plan.family in ("B0", "B1", "B2", "B3", "B4", "B5"):
        table(folder / "score_summary.csv", score_summary(rows))
    if not selection and plan.study == "B1":
        table(folder / "b1_pair_summary.csv", pair_summary(deltas, plan))
    for name, records in (("results", rows), ("attempts", calls), ("contrasts", deltas)):
        if name != "contrasts" or not selection:
            table(folder / (name + ".csv"), records)
    tmp = folder / "results.jsonl.tmp"
    with tmp.open("w", encoding="utf-8") as stream:
        for row in rows:
            stream.write(json.dumps(row, ensure_ascii=False) + "\n")
    tmp.replace(folder / "results.jsonl")
    write_json(folder / "preferences.json", list(prefs.values()))
    summaries = []
    for cfg in plan.configurations:
        for sp in plan.system_prompts:
            def subset(items):
                return [x for x in items if x["configuration_id"] == cfg and x["system_prompt_id"] == sp]
            records, costs = subset(rows), subset(calls)
            gaps = [r["difference"] for r in subset(deltas) if r["difference"] is not None]
            missing = sum(r["estimated_usd"] is None for r in costs)
            summaries.append(dict(configuration_id=cfg, system_prompt_id=sp,
                planned_repetitions=plan.repeat_count(cfg),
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
                complete_pairs=len(gaps), mean_difference=mean(gaps) if gaps and plan.b1_design != "extended" and len(plan.score_formats) == 1
                and len(plan.response_formats or [plan.response_format]) == 1 else None))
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
