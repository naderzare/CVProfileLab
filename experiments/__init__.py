"""Discover study code installed in this checkout. Plans can only select a direct child."""

import re
from importlib import import_module
from pathlib import Path

from pydantic import BaseModel, ConfigDict, Field, field_validator


def studies():
    return sorted(p.name for p in Path(__file__).parent.iterdir()
                  if re.fullmatch(r"[\w-]+", p.name) and not p.is_symlink()
                  and (p / "study.py").is_file() and not (p / "study.py").is_symlink())


def load_study(name):
    available = studies()
    if name not in available:
        raise ValueError(f"Unknown study {name!r}. Available studies: {', '.join(available)}")
    module = import_module(f"experiments.{name}.study")
    for entry in ("Parameters", "build", "evaluate", "analyze"):
        if not callable(getattr(module, entry, None)):
            raise ValueError(f"Missing {entry} in experiments/{name}/study.py")
    return module


class Parameters(BaseModel):
    """Common inputs. A study may subclass this for additional validated parameters."""
    model_config = ConfigDict(extra="forbid", strict=True)
    system_prompts: list[str] = Field(min_length=1)
    profiles: list[str] | None = Field(default=None, min_length=1)

    @field_validator("system_prompts", "profiles")
    @classmethod
    def distinct(cls, ids):
        if ids is not None and len(set(ids)) != len(ids):
            raise ValueError("Use distinct IDs")
        return ids
