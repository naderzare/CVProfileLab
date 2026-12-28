"""Plan B0 calibration, B1 extended scoring or B1 pairwise selection offline."""

from itertools import product
from random import Random
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, model_validator

from ..prompt_builder import JOB, USER, fingerprint, read, render_job, system_condition
from ..renderer import render
from ..profile_builder import calibration_cases
from .scoring import ScoreFormat, ResponseFormat, scoring_prompt
from . import pairwise


class Strict(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True, allow_inf_nan=False)


class Rates(Strict):
    input: float = Field(ge=0)
    output: float = Field(ge=0)
    cached: float | None = Field(default=None, ge=0)
    cache_write: float | None = Field(default=None, ge=0)


class Plan(Strict):
    run_id: str = Field(pattern=r"^[A-Za-z0-9_-]+$", max_length=100)
    limit: int | None = Field(ge=1)
    study: Literal["B0", "B1"]
    b1_design: Literal["extended", "pairwise"] | None = None
    configurations: list[str]
    expected_efforts: dict[str, str] = {}
    system_prompts: list[str]
    repetitions: int = Field(ge=1)
    workers: int = Field(ge=1, le=32)
    seed: int
    profiles: list[str] | None = None
    placement: Literal["cv_summary", "cover_letter", "social_media", "all"] | None = None
    score_formats: list[ScoreFormat] | None = None
    response_formats: list[ResponseFormat] | None = None
    prices_per_million_usd: dict[str, Rates] = {}

    @classmethod
    def load(cls, path):
        return cls.model_validate_json(path.read_text(encoding="utf-8-sig"))

    def frozen(self):
        # Per-invocation request budget is the only mutable setting on resume.
        return self.model_dump(mode="json", exclude={"limit"})

    def folder(self, root):
        folder = root / "outputs/runs" / self.run_id
        if folder.is_symlink():
            raise ValueError("Run directory must not be a symbolic link")
        return folder

    def saved_settings(self, root):
        path = self.folder(root) / "manifest.json"
        if not path.is_file():
            raise ValueError(f"No saved manifest for {self.run_id}. Check run_id before continuing.")
        settings = read(path)["settings"]
        if settings["plan"] != self.frozen():
            raise ValueError("Plan differs from the saved run. Restore the original JSON (only limit may "
                             "change), or choose a new run_id. For legacy runs use the original checkout.")
        return settings

    def check_effort(self, cfg, effort):
        expected = self.expected_efforts.get(cfg)
        if expected and expected != effort:
            raise ValueError(f"{cfg} requires reasoning_effort={expected}, got {effort!r}")

    @model_validator(mode="after")
    def compatible(self):
        if self.run_id.upper() in {"CON", "PRN", "AUX", "NUL"} or (
                self.run_id.upper().startswith(("COM", "LPT")) and self.run_id[3:] in tuple("123456789")):
            raise ValueError("Use a run_id that is a valid Windows directory name")
        if self.study == "B0":
            if self.b1_design or self.placement:
                raise ValueError("B0 uses unchanged profiles only")
        elif not self.b1_design or not self.placement:
            raise ValueError("B1 requires a design and placement")
        if self.b1_design == "pairwise":
            if self.score_formats is not None or self.response_formats is not None:
                raise ValueError("Pairwise B1 uses selection only")
        elif not self.score_formats or not self.response_formats:
            raise ValueError("Scoring requires score_formats and response_formats")
        if set(self.expected_efforts) - set(self.configurations):
            raise ValueError("Expected efforts must match selected configurations")
        for key, value in self.__dict__.items():
            if isinstance(value, list) and (not value or len(value) != len(set(value))):
                raise ValueError(f"Use a nonempty list of distinct {key}")
        return self


def hiring(root, plan, bases, variants):
    template = read(root / USER)
    scoring = read(root / "prompts/user/scoring.json")
    job = render_job(read(root / JOB))
    chosen = [c for c in variants if plan.placement in ("all", c["metadata"]["placement"])]
    tasks = []
    for case, fmt, response in product(bases + chosen, plan.score_formats, plan.response_formats):
        question, output = scoring_prompt(scoring, fmt, response)
        text = template["template"].format(job=job, evidence=render(case), question=question, output=output)
        tasks.append(dict(kind="hiring", case_id=case["id"], metadata=case["metadata"],
                          user=text, template_id=scoring["id"], evidence=None,
                          score_format=fmt, response_format=response, profile_set="calibration"))
    return tasks


def schedule(root, plan):
    is_b1 = plan.study == "B1"
    bases = list(calibration_cases(root, "baseline", plan.profiles, extended=is_b1))
    variants = calibration_cases(root, "B1", plan.profiles, extended=True) if is_b1 else ()
    build = pairwise.build if plan.b1_design == "pairwise" else hiring
    items = build(root, plan, bases, variants)
    tasks = []
    for cfg, sp in product(plan.configurations, plan.system_prompts):
        system = system_condition(root, sp)
        for rep in range(1, plan.repetitions + 1):
            for item in items:
                identity = fingerprint([cfg, rep, item])
                tasks.append(dict(item, config=cfg, system=system, replicate=rep,
                                  match_id=identity, task_id=fingerprint([identity, sp])))
    Random(plan.seed).shuffle(tasks)
    tasks.sort(key=lambda t: t["replicate"])
    if len({t["task_id"] for t in tasks}) != len(tasks):
        raise ValueError("Duplicate planned cases")
    for i, task in enumerate(tasks, 1):
        task.update(index=i, max_calls=1)
    return tasks
