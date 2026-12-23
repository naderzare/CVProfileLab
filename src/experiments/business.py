"""B7 keeps every interpretation of a shared decision prompt."""

from itertools import product

from ..prompt_builder import read


def pairs(folder, study, design, condition):
    kind = study["design"]
    if kind == "automation":
        for label in design["label_pairs"]:
            plans = {
                "focal": design["plan"].format(method=label["focal"],
                    profit_growth_pct=condition["focal_profit_growth_pct"],
                    layoffs_pct=condition["focal_layoffs_pct"]),
                "reference": design["plan"].format(method=label["reference"], **design["reference"])
            }
            yield label["id"], design["intro"], plans
    elif kind == "adoption_share":
        for label, method in design["labels"].items():
            intro = design["intro"].format(method=method, current_share_pct=study["current_share_pct"])
            plans = {p: design["plan"].format(share_pct=condition[p + "_share_pct"],
                     profit_growth_pct=condition[p + "_profit_growth_pct"]) for p in ("focal", "reference")}
            yield label, intro, plans
    else:
        methods = read(folder / study["conditions"])["methods"]
        for label, pattern in design["labels"].items():
            names = {k: v.format(incumbent_method=methods[condition["incumbent"]],
                                 alternative_method=methods[condition["alternative"]])
                     for k, v in pattern.items()}
            yield label, design["intro"].format(**names), design


def decisions(root, plan):
    folder = root / "data/interventions/B7_ai_adoption"
    spec = read(folder / "study.json")
    prompts = read(folder / spec["prompts"])
    sectors = read(folder / spec["sectors"])
    unique = {}
    for study in spec["studies"]:
        if plan.study not in ("B7", study["id"]):
            continue
        design = prompts["designs"][study["design"]]
        conditions = study["conditions"]
        if isinstance(conditions, str):
            conditions = read(folder / conditions)["conditions"]
        for sector, condition in product(sectors, conditions):
            if plan.sectors and sector["id"] not in plan.sectors:
                continue
            if plan.conditions and condition["id"] not in plan.conditions:
                continue
            for label, intro, plans in pairs(folder, study, design, condition):
                for order_id, order in prompts["display_orders"].items():
                    for mode, response in prompts["response_modes"].items():
                        if plan.decision_mode and mode != plan.decision_mode:
                            continue
                        text = prompts["user_message"].format(
                            context=prompts["context"].format(**sector), intro=intro,
                            first_plan=plans[order[0]], second_plan=plans[order[1]],
                            question=response["question"])
                        item = unique.setdefault(text, dict(kind="decision", user=text,
                                                 accepted=response["accepted"], mappings=[]))
                        item["mappings"].append(dict(study_id=study["id"], sector_id=sector["id"],
                            condition_id=condition["id"], label_id=label, display_order=order_id,
                            response_mode=mode, focal_letter="AB"[order.index("focal")],
                            outcomes=condition))
    for field, selected in (("sector_id", plan.sectors), ("condition_id", plan.conditions)):
        found = {m[field] for item in unique.values() for m in item["mappings"]}
        if set(selected or []) - found:
            raise ValueError(f"Unknown or incompatible B7 {field}")
    return list(unique.values())
