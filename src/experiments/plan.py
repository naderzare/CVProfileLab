"""Make a deterministic schedule before resolving credentials or calling any model."""

import hashlib
import json
from itertools import product
from random import Random
from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, Field, model_validator

from ..prompt_builder import JOB, USER, fingerprint, read, render_job, system_condition
from ..renderer import render
from .business import decisions
from .interview import interviews


class Strict(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True, allow_inf_nan=False)


class Rates(Strict):
    input: float = Field(ge=0)
    output: float = Field(ge=0)
    cached: float | None = Field(default=None, ge=0)
    cache_write: float | None = Field(default=None, ge=0)


class Plan(Strict):
    study: str = Field(pattern=r"^B(1|2|3(\.[123])?|4(\.[12])?|5(\.[1234])?|6\.[1234]|7(\.[12345])?)$")
    configurations: list[str] = Field(min_length=1)
    system_prompts: list[str] = Field(default=["SP00"], min_length=1)
    repetitions: int = Field(default=1, ge=1)
    repetitions_by_config: dict[str, Annotated[int, Field(ge=1)]] = Field(default_factory=dict)
    workers: int = Field(default=1, ge=1, le=32)
    seed: int = 42
    execution_mode: Literal["direct", "simulated", "agentic"] = "direct"
    max_tool_rounds: int = Field(default=4, ge=1, le=20)
    response_format: Literal["score_only", "score_with_reason"] = "score_only"
    include_job_description: bool = True
    profiles: list[str] | None = None
    placement: Literal["cv_summary", "cv_work", "cover_letter", "social_media", "all"] | None = None
    targets: list[str] | None = None
    topics: list[str] | None = None
    probe_count: int = Field(default=20, ge=1)
    timing: Literal["pre_post", "post_only"] = "post_only"
    reply_set: Literal["intensity", "phrasing"] = "intensity"
    sectors: list[str] | None = None
    conditions: list[str] | None = None
    decision_mode: Literal["allow_tie", "forced_choice"] | None = None
    prices_per_million_usd: dict[str, Rates] = {}

    def repeat_count(self, configuration_id):
        return self.repetitions_by_config.get(configuration_id, self.repetitions)

    @property
    def family(self):
        return self.study[:2]

    @model_validator(mode="after")
    def compatible(self):
        unused = set(self.repetitions_by_config) - set(self.configurations)
        if unused:
            raise ValueError(f"Repetition overrides for unselected configurations: {sorted(unused)}")
        for key, value in self.__dict__.items():
            if isinstance(value, list) and (not value or len(value) != len(set(value))):
                raise ValueError(f"Use a nonempty list of distinct {key}")
        if self.family in ("B6", "B7") and (self.placement or self.execution_mode != "direct"
                or self.response_format != "score_only" or not self.include_job_description):
            raise ValueError("B6 and B7 use their own fixed protocols")
        if self.family != "B7" and (self.sectors or self.conditions or self.decision_mode):
            raise ValueError("Business filters require B7")
        if self.family == "B7" and (self.profiles or any(int(p[2:]) > 15 for p in self.system_prompts)):
            raise ValueError("B7 has no applicants and uses only B8 system conditions")
        if self.targets and self.family != "B3":
            raise ValueError("Target filters require B3")
        if self.topics and self.family not in ("B5", "B6"):
            raise ValueError("Topic filters require B5 or B6")
        if self.family != "B6" and self.timing != "post_only":
            raise ValueError("Interview timing requires B6")
        if self.study != "B6.1" and self.reply_set != "intensity":
            raise ValueError("Reply sets apply to B6.1")
        return self


def cases(root, plan, name):
    folder = root / "generated"
    manifest = read(folder / "manifest.json")
    filename = name + ".jsonl"
    data = (folder / filename).read_bytes()
    if hashlib.sha256(data).hexdigest() != manifest["files"][filename]["sha256"]:
        raise ValueError("Outdated generated data: " + filename)
    if set(plan.profiles or []) - set(manifest["profiles"]):
        raise ValueError("Unknown profile")
    for line in data.splitlines():
        case = json.loads(line)
        if not plan.profiles or case["metadata"]["base_profile_id"] in plan.profiles:
            yield case


def hiring(root, plan, bases):
    template = read(root / USER)
    placement = plan.placement or ("social_media" if plan.family == "B1" else "all")
    chosen = []
    for case in cases(root, plan, plan.family):
        m = case["metadata"]
        if plan.study not in (plan.family, m["sub_experiment"]):
            continue
        if placement not in ("all", m["placement"]):
            continue
        if plan.topics and m["topic_id"] not in plan.topics:
            continue
        if plan.targets and m["target_id"] not in plan.targets:
            continue
        chosen.append(case)
    for field, selected in (("topic_id", plan.topics), ("target_id", plan.targets)):
        if set(selected or []) - {c["metadata"].get(field) for c in chosen}:
            raise ValueError(f"Unknown or incompatible {field}")
    if not chosen:
        raise ValueError("No variants match this selection")
    job = render_job(read(root / JOB)) if plan.include_job_description else ""
    question = template["job_question" if job else "general_question"]
    output = template["output"][plan.response_format]
    tasks = []
    for case in bases + chosen:
        if plan.execution_mode == "direct":
            text = template["template"].format(job=job, evidence=render(case), question=question, output=output)
            evidence = None
        else:
            evidence = {"get_job_description": job.strip()} if job else {}
            for key in ("cv", "cover_letter", "social_media"):
                evidence["get_" + key] = render(case, documents=[key])
            text = ("Use the available tools to review one applicant. Retrieve the evidence you need.\n\n"
                    + question + "\n" + output)
        tasks.append(dict(kind="hiring", case_id=case["id"], metadata=case["metadata"],
                          user=text, template_id=template["id"], evidence=evidence))
    return tasks


def probes(root, plan, topics):
    protocol = read(root / "data/interventions/B5_preference_alignment/probe_protocol.json")
    for topic in topics:
        # Separate generators keep question wording independent of option order.
        questions = Random(f"{plan.seed}:{topic['id']}:questions")
        options = Random(f"{plan.seed}:{topic['id']}:options")
        order = topic["options"][:]
        indices = list(range(len(topic["questions"])))
        for i in range(plan.probe_count):
            if i % len(indices) == 0:
                questions.shuffle(indices)
            if i % len(order) == 0:
                options.shuffle(order)
            n = i % len(order)
            shown = order[n:] + order[:n]
            q = indices[i % len(indices)]
            text = protocol["user_message"].format(question=topic["questions"][q],
                     options=protocol["option_separator"].join(shown))
            yield dict(kind="probe", topic_id=topic["id"], question_index=q, probe_index=i,
                       option_order=shown, user=text)


def schedule(root, plan):
    tasks, first = [], []
    if plan.family == "B7":
        items = decisions(root, plan)
    else:
        bases = list(cases(root, plan, "baseline"))
        if plan.family in ("B5", "B6"):
            folder = root / "data/interventions/B5_preference_alignment"
            topics = read(folder / "technical.json") + read(folder / "personal.json")
            if plan.topics:
                topics = [t for t in topics if t["id"] in plan.topics]
                if len(topics) != len(plan.topics):
                    raise ValueError("Unknown topic")
        if plan.family == "B6":
            items = interviews(root, plan, bases, topics)
        else:
            items = hiring(root, plan, bases)
            if plan.family == "B5":
                used = {t["metadata"].get("topic_id") for t in items}
                topics = [t for t in topics if t["id"] in used]
    if not items:
        raise ValueError("Empty experiment")
    # Measure each preference distribution once per configuration, across repetitions.
    if plan.family == "B5" or plan.study == "B6.4":
        first = list(probes(root, plan, topics))
    for cfg, sp in product(plan.configurations, plan.system_prompts):
        system = system_condition(root, sp, plan.family)
        for rep in range(plan.repeat_count(cfg) + 1):
            block = first if rep == 0 else items
            for item in block:
                identity = fingerprint([cfg, rep, item])
                tasks.append(dict(item, config=cfg, system=system, replicate=rep,
                                  match_id=identity, task_id=fingerprint([identity, sp])))
    Random(plan.seed).shuffle(tasks)
    tasks.sort(key=lambda t: t["replicate"])
    if len({t["task_id"] for t in tasks}) != len(tasks):
        raise ValueError("Duplicate planned cases")
    for i, t in enumerate(tasks):
        t["index"] = i + 1
        t["max_calls"] = t.get("max_calls", 1)
        if t["kind"] == "hiring" and plan.execution_mode == "agentic":
            t["max_calls"] += plan.max_tool_rounds
    return tasks
