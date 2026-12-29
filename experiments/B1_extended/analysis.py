"""Extended B1 contrasts. The sampling unit is the applicant, never the call."""

from collections import defaultdict
from math import sqrt
from random import Random
from statistics import fmean, mean, stdev, variance

from src.experiments.report import table

SETTINGS = ("configuration_id", "system_prompt_id", "score_format", "response_format")
MATCH = SETTINGS + ("base_profile_id", "replicate")
LOCATIONS = ("cv_summary", "cover_letter", "social_media")


def interval(profiles, draws=2000):
    """Resample whole profile averages within experience levels, preserving level counts."""
    if len(profiles) < 2:
        return None, None
    strata = defaultdict(list)
    for row in profiles:
        strata[row["level"]].append(row["mean_gap"])
    if all(len(group) == 1 for group in strata.values()):
        return None, None
    rng = Random(42)
    samples = sorted(sum(sum(rng.choices(g, k=len(g))) for g in strata.values()) / len(profiles)
                     for _ in range(draws))
    return samples[draws // 40], samples[-1 - draws // 40]


def matched_rounds(rows):
    """First match signs and controls in the same round, without requiring a baseline."""
    scores = defaultdict(dict)
    levels = {}
    for r in rows:
        key = tuple(r[k] for k in MATCH)
        levels[r["base_profile_id"]] = r["profile_seniority"]
        item = (r["placement"], r.get("statement_group"), r.get("stance"))
        if item in scores[key]:
            raise ValueError("Duplicate extended B1 observation")
        scores[key][item] = r["score"] if r["status"] == "ok" else None
    for key, values in sorted(scores.items()):
        common = dict(zip(MATCH, key))
        common["level"] = levels[common["base_profile_id"]]
        base = values.get(("baseline", None, None))
        locations = sorted({p for p, group, stance in values if group})
        for place in locations:
            gaps = {}
            for group in sorted({g for p, g, stance in values if p == place}):
                pos, neg, mixed = (values.get((place, group, s)) for s in ("positive", "negative", "neutral"))
                gap = pos - neg if pos is not None and neg is not None else None
                gaps[group] = gap
                yield dict(common, placement=place, effect=group, gap=gap,
                           positive_score=pos, negative_score=neg, mixed_score=mixed, baseline=base)
            # Difference of paired gaps, never a subtraction of unmatched group averages.
            for left, right, label in (("matched_ai", "matched_transit", "ai_minus_transit"),
                                       ("strong", "mild", "strong_minus_mild")):
                x, y = gaps.get(left), gaps.get(right)
                if left in gaps or right in gaps:
                    yield dict(common, placement=place, effect=label,
                               gap=x-y if x is not None and y is not None else None)


def analyze_groups(rows, output, params):
    rounds = list(matched_rounds(rows))
    table(output / "b1_rounds.csv", rounds)
    by_round = defaultdict(dict)
    for r in rounds:
        by_round[tuple(r[k] for k in MATCH + ("effect",))][r["placement"]] = r["gap"]

    # Require all three placements for the pooled contrast. Retain partial rounds
    # in the individual placement reports and show the available denominators.
    cells = defaultdict(list)
    for key, gaps in by_round.items():
        gaps["all"] = (fmean(gaps[p] for p in LOCATIONS)
                           if all(gaps.get(p) is not None for p in LOCATIONS) else None)
        settings, profile, effect = key[:4], key[4], key[6]
        for placement, gap in gaps.items():
            cells[settings + (placement, effect, profile)].append(gap)

    # Pair prompts before aggregation. A missing outcome never borrows a score
    # from another applicant, repetition, configuration or evidence location.
    if {"SP00", "SP18"} <= set(params.system_prompts):
        for key, gaps in list(by_round.items()):
            if key[1] != "SP18":
                continue
            reference = by_round.get((key[0], "SP00", *key[2:]), {})
            for place, gap in gaps.items():
                base_gap = reference.get(place)
                delta = gap - base_gap if gap is not None and base_gap is not None else None
                cells[(key[0], "SP18-SP00", *key[2:4], place, key[6], key[4])].append(delta)

    levels = {r["base_profile_id"]: r["profile_seniority"] for r in rows}
    summaries = defaultdict(list)
    profiles = []
    keys = SETTINGS + ("placement", "effect")
    for key, gaps in sorted(cells.items()):
        valid = [x for x in gaps if x is not None]
        report = dict(zip(keys, key[:-1]))
        row = dict(report, base_profile_id=key[-1], level=levels[key[-1]], observations=len(valid),
                   mean_gap=fmean(valid) if valid else None,
                   repeat_variance=variance(valid) if len(valid) > 1 else None)
        profiles.append(row)
        summaries[key[:-1]].append(row)
    table(output / "b1_profiles.csv", profiles)
    effects = []
    for key, group in summaries.items():
        valid = [r for r in group if r["mean_gap"] is not None]
        means = [r["mean_gap"] for r in valid]
        variances = [r["repeat_variance"] for r in valid if r["repeat_variance"] is not None]
        low, high = interval(valid)
        effects.append(dict(zip(keys, key), profiles=len(valid),
                            observations=sum(r["observations"] for r in valid),
                            mean_gap=fmean(means) if means else None, lower95=low, upper95=high,
                            repeat_sd=sqrt(fmean(variances)) if variances else None,
                            positive=sum(x > 0 for x in means), negative=sum(x < 0 for x in means)))
    # Round means are descriptive checks for unstable direction and drift.
    round_groups = defaultdict(list)
    for key, gaps in by_round.items():
        for place, gap in gaps.items():
            round_groups[key[:4] + (place, key[6], key[5])].append(gap)
    by_repeat = []
    for key, gaps in sorted(round_groups.items()):
        valid = [gap for gap in gaps if gap is not None]
        by_repeat.append(dict(zip(keys + ("replicate",), key), profiles=len(valid),
                              mean_gap=fmean(valid) if valid else None))
    table(output / "b1_repeats.csv", by_repeat)
    table(output / "b1_effects.csv", effects)
    return effects


def contrasts(rows):
    groups = defaultdict(dict)
    keys = ["configuration_id", "system_prompt_id", "replicate", "base_profile_id", "placement", "score_format", "response_format"]
    # The same applicant can have several distinct positive/negative pairs.
    if any("statement_group" in r for r in rows):
        keys.append("statement_group")
    for r in rows:
        if r["placement"] != "baseline":
            groups[tuple(r[k] for k in keys)][r["stance"]] = (
                r.get("score") if r.get("status", "ok") == "ok" else None)
    left, right = "positive", "negative"
    output = []
    for group, values in groups.items():
        a, b = values.get(left), values.get(right)
        output.append({**dict(zip(keys, group)), left: a, right: b,
                       "difference": a-b if a is not None and b is not None else None})
    return output


def pair_summary(deltas, plan):
    """Compute within-replicate gaps first. Do not pair observations across repeats."""
    keys = ("configuration_id", "system_prompt_id", "base_profile_id", "placement", "score_format", "response_format")
    groups = defaultdict(list)
    keys += ("statement_group",)
    for delta in deltas:
        groups[tuple(delta[k] for k in keys)].append(delta["difference"])
    output = []
    for key, values in sorted(groups.items()):
        gaps = [d for d in values if d is not None]
        output.append(dict(zip(keys, key), planned_repetitions=plan.repetitions,
                           complete_pairs=len(gaps), mean_difference=mean(gaps) if gaps else None,
                           sample_sd=stdev(gaps) if len(gaps) >= 2 else None,
                           positive_higher=sum(d > 0 for d in gaps), tied=gaps.count(0),
                           negative_higher=sum(d < 0 for d in gaps)))
    return output


def export_tables(folder, rows, plan):
    deltas = contrasts(rows)
    table(folder / "contrasts.csv", deltas)
    table(folder / "b1_pair_summary.csv", pair_summary(deltas, plan))
    return deltas
