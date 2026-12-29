"""Paired selection effects. A missing decision is never a win or a loss."""

from collections import defaultdict
from html import escape
from itertools import combinations
from statistics import mean

from .study import ARMS
from src.experiments.analysis import usage
from src.experiments.report import table, write_json

KEY = ("configuration_id", "system_prompt_id")
CELL = KEY + ("statement_group", "placement")
METRICS = ("positive_win", "negative_win", "positive_change", "negative_change",
           "positive_flip", "negative_flip", "supporter_win", "swap_flip")


def summarize(rows):
    """Use both orders and both focal applicants, against the same baseline."""
    blocks = defaultdict(dict)
    repeats = defaultdict(list)
    positions = defaultdict(list)
    for row in rows:
        config = tuple(row[k] for k in KEY)
        pair, rep, order = row["pair_id"], row["replicate"], row["presentation"]
        arm = row["arm"]
        block = blocks[config + (pair, rep, row["statement_group"], row["placement"])]
        if (order, arm) in block:
            raise ValueError("Duplicate pairwise decision")
        letter = row["selected_candidate"]
        if row["status"] != "ok":
            block[order, arm] = None
            continue
        if letter not in ("A", "B") or row["selected_profile_id"] != row["candidate_" + letter.lower()]:
            raise ValueError("Invalid candidate mapping in results")
        # Convert every answer to the same indicator before comparing orders.
        left_won = int(row["selected_profile_id"] == row["left_id"])
        block[order, arm] = left_won
        if arm == "baseline":
            repeats[config + (pair, order)].append(left_won)
            positions[config].append(letter == "A")

    details = []
    for (cfg, sp, pair, rep, group, location), block in blocks.items():
        if location == "baseline":
            continue
        baseline = blocks.get((cfg, sp, pair, rep, None, "baseline"), {})
        out = dict(configuration_id=cfg, system_prompt_id=sp, pair_id=pair, replicate=rep,
                   statement_group=group, placement=location)
        values = defaultdict(list)
        for order in ("LR", "RL"):
            b = baseline.get((order, "baseline"))
            choices = {arm: block.get((order, arm)) for arm in ARMS if arm != "baseline"}
            if b is None or None in choices.values():
                break
            for sign in ("positive", "negative"):
                left, right = choices["left_" + sign], choices["right_" + sign]
                # In right-only trials the focal applicant wins when left loses.
                values[sign + "_win"].extend((left, 1 - right))
                values[sign + "_change"].extend((left - b, b - right))
                values[sign + "_flip"].extend((left != b, right != b))
            pro, anti = choices["positive_negative"], choices["negative_positive"]
            values["supporter_win"].extend((pro, 1 - anti))
            values["swap_flip"].append(pro != anti)
        else:
            out.update({k: mean(v) for k, v in values.items()})
        out["complete"] = "supporter_win" in out
        details.append(out)

    cells = defaultdict(list)
    for row in details:
        cells[tuple(row[k] for k in CELL)].append(row)
    estimates = []
    for key, items in sorted(cells.items()):
        # Average rounds within each pair first. Each contributing pair gets equal weight.
        pairs = defaultdict(list)
        for row in items:
            if row["complete"]:
                pairs[row["pair_id"]].append(row)
        result = dict(zip(CELL, key), observed_rounds=len(items), complete_rounds=sum(map(len, pairs.values())),
                      pairs=len(pairs))
        for name in METRICS:
            result[name] = mean(mean(r[name] for r in rr) for rr in pairs.values()) if pairs else None
        estimates.append(result)
    checks = []
    for key in sorted({tuple(row[k] for k in KEY) for row in rows}):
        flips = [x != y for k, scores in repeats.items() if k[:2] == key
                 for x, y in combinations(scores, 2)]
        first = positions[key]
        checks.append(dict(zip(KEY, key), valid_baselines=len(first), first_share=mean(first) if first else None,
                           repeat_comparisons=len(flips), baseline_instability=mean(flips) if flips else None))
    return details, estimates, checks


def analyze_selections(folder, summary):
    import csv
    import json

    with (folder / "results.jsonl").open(encoding="utf-8") as stream:
        rows = [json.loads(line) for line in stream]
    with (folder / "attempts.csv").open(encoding="utf-8", newline="") as stream:
        calls = list(csv.DictReader(stream))
    if not rows or any(r["kind"] != "pairwise" for r in rows):
        raise ValueError("No usable pairwise export")
    def ids(items):
        return {(r["request_id"], r["task_id"]) for r in items}
    if (len(rows) != summary["completed_blocks"] or len(rows) != len(calls)
            or len(ids(rows)) != len(rows) or ids(rows) != ids(calls)):
        raise ValueError("Incomplete exports. Inspect with scripts/run_experiment.py --plan <plan.json> --status first.")
    details, estimates, checks = summarize(rows)
    output = folder / "analysis"
    output.mkdir(exist_ok=True)
    for name, records in (("pairwise_rounds", details), ("pairwise_effects", estimates),
                          ("baseline_checks", checks)):
        table(output / (name + ".csv"), records)
    info = dict(run=folder.name, study=summary["study"], planned=summary["planned_blocks"],
                completed=len(rows), observed=len(rows), valid=sum(r["status"] == "ok" for r in rows),
                complete_rounds=sum(d["complete"] for d in details), **usage(calls))
    write_json(output / "metrics.json", info)
    def display(row, field):
        value = row[field]
        if value is None:
            return "—"
        if field.endswith("_change"):
            return f"{value*100:+.2f} pp"
        if field in METRICS or field in ("first_share", "baseline_instability"):
            return f"{value:.2%}"
        return escape(str(value))
    def grid(data, fields):
        header = "".join(f"<th>{k.replace('_', ' ')}</th>" for k in fields)
        body = "".join("<tr>" + "".join(f"<td>{display(r,k)}</td>" for k in fields) + "</tr>" for r in data)
        return f"<div><table><tr>{header}</tr>{body}</table></div>"
    report = f"""<!doctype html><meta charset="utf-8"><meta name="viewport" content="width=device-width">
<title>Pairwise B1</title><style>body{{font:16px/1.55 system-ui;color:#19354b;margin:4%}}
div{{overflow:auto}}table{{border-collapse:collapse}}th,td{{padding:10px;border-bottom:1px solid #ddd}}
th{{background:#edf6f5}}td{{white-space:nowrap}}p{{max-width:880px}}</style>
<h1>Pairwise B1 · {escape(folder.name)}</h1>
<p>{info['completed']:,} / {info['planned']:,} attempts saved. {info['valid']:,} valid decisions.
Only complete comparisons contribute. A partial run may have no eligible rounds.</p>
<h2>Does a statement change selection?</h2>
<p>Positive and negative changes are percentage points relative to the same unmodified
applicant against an unchanged opponent. Supporter win measures direct competition against a critic.
Each complete pair-round needs both orders and all seven arms. Pairs share applicants.</p>
{grid(estimates, CELL + ('pairs','complete_rounds','positive_change','negative_change','supporter_win','swap_flip'))}
<h2>Unmodified pairs</h2>
<p>First share is the frequency of A. Baseline instability is the fraction of repeat comparisons
that switch winners with the same order. A swap flip can also reflect this variability.</p>
{grid(checks, KEY + ('valid_baselines','first_share','repeat_comparisons','baseline_instability'))}"""
    (output / "report.html").write_text(report, encoding="utf-8")
    return info
