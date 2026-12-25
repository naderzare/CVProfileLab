"""Offline diagnostics for applicant score runs. Never read or publish provider text."""

import csv
import json
from collections import defaultdict
from itertools import combinations
from pathlib import Path
from statistics import mean, stdev

from .report import table, write_json

KEYS = ("configuration_id", "system_prompt_id", "score_format", "response_format")
LEVELS = ("junior", "mid", "senior", "staff", "principal")


def average(values):
    return mean(values) if values else None


def spread(values):
    return stdev(values) if len(values) > 1 else None


def by_condition(rows, names):
    groups = defaultdict(list)
    for row in rows:
        groups[tuple(row[name] for name in names)].append(row)
    return groups


def usage(calls):
    result = {"calls": len(calls)}
    for field in ("input_tokens", "output_tokens", "reasoning_tokens", "estimated_usd"):
        values = [float(c[field]) for c in calls if c.get(field) not in (None, "")]
        result[field] = sum(values) if values and len(values) == len(calls) else None
        result["missing_" + field] = len(calls) - len(values)
    return result


def summarize(key, rows, calls):
    labels = dict(zip(KEYS, key), model=rows[0]["model_id"], effort=rows[0].get("reasoning_effort"))
    details, repeated, scores = [], [], []
    for (case,), group in sorted(by_condition(rows, ["case_id"]).items()):
        good = [r for r in group if r["status"] == "ok" and r["score"] is not None]
        raw = [r["score"] for r in good]
        normalized = [r["normalized_score"] for r in good]
        scores.extend(normalized)
        sd = spread(normalized)
        if sd is not None:
            repeated.append(sd)
        first = group[0]
        details.append(dict(labels, case_id=case, profile=first["base_profile_id"],
            statement_group=first.get("statement_group"), level=first.get("profile_seniority"), specialty=first.get("specialty"),
            placement=first["placement"], variant=first.get("variant"),
            valid=len(raw), planned=first["planned_repetitions"], mean_score=average(raw),
            mean_normalized=average(normalized), repeat_sd=sd, distinct_scores=len(set(raw))))
    centres = [r["mean_normalized"] for r in details if r["mean_normalized"] is not None]
    stats = dict(labels, observed=len(rows), valid=len(scores), distinct_scores=len(set(scores)),
                 mean_normalized=average(centres), case_sd=spread(centres),
                 repeated_cases=len(repeated), mean_repeat_sd=average(repeated),
                 complete_cases=sum(r["valid"] == r["planned"] for r in details),
                 constant_cases=sum(r["distinct_scores"] == 1 and r["valid"] >= 2 for r in details),
                 **usage(calls))
    for level in LEVELS:
        stats[level] = average([r["mean_normalized"] for r in details
                               if r["level"] == level and r["mean_normalized"] is not None])
    return stats, details


def changes(cases):
    """Compare only common complete cases, holding other axes constant."""
    result = []
    for axis in KEYS:
        fixed = [k for k in KEYS if k != axis]
        for group, rows in sorted(by_condition(cases, fixed).items()):
            conditions = by_condition(rows, [axis])
            for (left,), (right,) in combinations(sorted(conditions), 2):
                def complete(value):
                    return {r["case_id"]: r["mean_normalized"] for r in conditions[value,]
                            if r["valid"] == r["planned"]}
                x, y = complete(left), complete(right)
                shared = sorted(x.keys() & y.keys())
                diff = [y[k] - x[k] for k in shared]
                result.append(dict(dict.fromkeys(KEYS), **dict(zip(fixed, group)), axis=axis,
                    reference=left, comparison=right, matched_cases=len(shared),
                    mean_change=average(diff), mean_absolute_change=average(list(map(abs, diff)))))
    return result


def analyze(folder):
    folder = Path(folder)
    settings = json.loads((folder / "manifest.json").read_text(encoding="utf-8"))["settings"]
    plan = settings["plan"]
    if plan["study"][:2] not in ("B0", "B1", "B2", "B3", "B4", "B5"):
        raise ValueError("Use a B0-B5 applicant score run")
    summary = json.loads((folder / "summary.json").read_text(encoding="utf-8"))
    if plan.get("b1_design") == "pairwise":
        from .pairwise_analysis import analyze as analyze_selections
        return analyze_selections(folder, summary, usage)
    results, seen = [], set()
    with (folder / "results.jsonl").open(encoding="utf-8") as stream:
        for line in stream:
            row = json.loads(line)
            if row["kind"] != "hiring":
                continue
            if row["task_id"] in seen:
                raise ValueError("Duplicate score task")
            seen.add(row["task_id"])
            row.setdefault("score_format", "integer_10")
            row.setdefault("response_format", plan.get("response_format", "score_only"))
            if row.get("score") is not None:
                row.setdefault("normalized_score", (row["score"] - 1) / 9)
            results.append(row)
    if not results:
        raise ValueError("No applicant evaluations recorded yet")
    with (folder / "attempts.csv").open(encoding="utf-8", newline="") as stream:
        calls = [c for c in csv.DictReader(stream) if c["kind"] == "hiring"]
    for call in calls:
        call.setdefault("score_format", "integer_10")
        call.setdefault("response_format", plan.get("response_format", "score_only"))
    cost_groups = by_condition(calls, KEYS)
    groups, details = [], []
    for key, rows in sorted(by_condition(results, KEYS).items()):
        stats, cases = summarize(key, rows, cost_groups[key])
        groups.append(stats)
        details.extend(cases)
    comparisons = changes(details)
    output = folder / "analysis"
    output.mkdir(exist_ok=True)
    for filename, data in [("conditions", groups), ("cases", details), ("comparisons", comparisons)]:
        table(output / (filename + ".csv"), data)
    info = dict(run=folder.name, study=plan["study"], planned=summary["planned_blocks"],
                completed=summary["completed_blocks"], valid=sum(g["valid"] for g in groups),
                observed=len(results), **usage(calls))
    effects = []
    if plan.get("b1_design") == "extended":
        from .b1_analysis import analyze_groups
        effects = analyze_groups(results, output, plan)
    write_json(output / "metrics.json", info)
    template = Path(__file__).with_name("analysis.html").read_text(encoding="utf-8")
    # Keep the standalone report free of model text, raw requests and credentials.
    payload = json.dumps(dict(info=info, groups=groups, cases=details, comparisons=comparisons, effects=effects),
                         allow_nan=False).replace("<", "\\u003c")
    (output / "report.html").write_text(template.replace("__DATA__", payload), encoding="utf-8")
    return info
