"""Load a named JSON plan and schedule independent, single-call evaluations."""

import re
from itertools import product
from pathlib import Path
from random import Random

from pydantic import BaseModel, ConfigDict, Field, PrivateAttr, model_validator

from experiments import load_study
from ..evaluation.prompt_builder import fingerprint, read, system_condition

MUTABLE_ON_RESUME = {"workers", "max_requests_per_execution"}


class Plan(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True, allow_inf_nan=False)
    study: str
    llm_configurations: list[str] = Field(min_length=1)
    repetitions: int = Field(ge=1)
    seed: int
    workers: int = Field(ge=1, le=32)
    max_requests_per_execution: int | None = Field(ge=1)
    study_parameters: dict
    _name: str = PrivateAttr(default="")
    _module: object = PrivateAttr()
    _params: BaseModel = PrivateAttr()

    @model_validator(mode="after")
    def validate_study(self):
        if len(set(self.llm_configurations)) != len(self.llm_configurations):
            raise ValueError("Use distinct LLM configuration IDs")
        self._module = load_study(self.study)
        self._params = self._module.Parameters.model_validate(self.study_parameters)
        return self

    @classmethod
    def load(cls, path):
        path = Path(path)
        name = path.stem
        if (path.suffix.lower() != ".json" or not re.fullmatch(r"[\w-][\w .-]{0,99}", name)
                or name.endswith((" ", ".")) or
                re.fullmatch(r"CON|PRN|AUX|NUL|(?:COM|LPT)[1-9]", name.split(".")[0], re.I)):
            raise ValueError("Choose a valid plan filename such as trial-01.json")
        plan = cls.model_validate_json(path.read_text(encoding="utf-8-sig"))
        plan._name = name
        return plan

    @property
    def module(self):
        return self._module

    @property
    def params(self):
        return self._params

    @property
    def run_id(self):
        if not self._name:
            raise ValueError("Use Plan.load(path) to identify a run by its JSON filename")
        return self._name

    def frozen(self):
        return self.model_dump(mode="json", exclude=MUTABLE_ON_RESUME)

    def folder(self, root):
        folder = root / "outputs/runs" / self.run_id
        if folder.is_symlink():
            raise ValueError("Run directory must not be a symbolic link")
        return folder

    def saved_settings(self, root):
        path = self.folder(root) / "manifest.json"
        if not path.is_file():
            raise ValueError(f"No saved manifest for {self.run_id}. Check the filename or start with --execute.")
        settings = read(path)["settings"]
        if settings.get("run_id") != self.run_id or settings["plan"] != self.frozen():
            raise ValueError("Plan differs from the saved run. Restore the original filename and JSON. "
                             f"Only {', '.join(sorted(MUTABLE_ON_RESUME))} may change. "
                             "For an independent run use a new filename. For older runs use the original checkout.")
        return settings


def schedule(root, plan):
    items = list(plan.module.build(root, plan.params))
    if not items:
        raise ValueError("Study produced no cases")
    if len({item["kind"] for item in items}) != 1:
        raise ValueError("A study must produce a single task kind")
    tasks = []
    for cfg, sp in product(plan.llm_configurations, plan.params.system_prompts):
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
