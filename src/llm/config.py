"""Resolve credentials only for the selected connection. No global .env mutation."""

import os
from datetime import date
from pathlib import Path
from typing import Annotated, Literal
from urllib.parse import urlsplit

from dotenv import dotenv_values
from pydantic import BaseModel, ConfigDict, Field, SecretStr, ValidationError, field_validator

ROOT = Path(__file__).resolve().parents[2]
Identifier = Annotated[str, Field(pattern=r"^[A-Za-z0-9_.-]+$")]
EnvName = Annotated[str, Field(pattern=r"^[A-Za-z_][A-Za-z_0-9]*$")]


class Settings(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True, frozen=True, allow_inf_nan=False)


class Model(Settings):
    id: Identifier
    developer: str
    family: str
    provider: str
    # Optional research metadata. Never infer a release from an endpoint alias.
    checkpoint: str | None = None
    release_date: str | None = Field(default=None, pattern=r"^\d{4}-\d{2}-\d{2}$")
    architecture: Literal["dense", "moe"] | None = None
    parameters_b: float | None = Field(default=None, gt=0)
    active_parameters_b: float | None = Field(default=None, gt=0)
    quantization: str | None = None
    api_type: Literal["chat_completions", "responses", "anthropic_messages"]
    endpoint_env: EnvName
    model_env: EnvName
    api_key_env: EnvName | None
    chat_token_field: Literal["max_completion_tokens", "max_tokens"] = "max_completion_tokens"

    @field_validator("release_date")
    @classmethod
    def valid_release(cls, value):
        if value is not None:
            date.fromisoformat(value)
        return value


class Configuration(Settings):
    id: Identifier
    model_id: Identifier
    output_mode: Literal["native_schema", "json_mode", "prompt_only", "text"] = "native_schema"
    max_output_tokens: int = Field(default=4096, gt=0)
    temperature: float | None = Field(default=None, ge=0, le=2)
    top_p: float | None = Field(default=None, gt=0, le=1)
    reasoning_effort: Identifier | None = None
    reasoning_summary: Literal["auto", "concise", "detailed"] | None = None
    thinking_budget_tokens: int | None = Field(default=None, ge=1024)
    timeout_seconds: float = Field(default=120, gt=0)


class Connection(Settings):
    model: Model
    config: Configuration
    base_url: str = Field(repr=False, exclude=True)
    deployment: str
    key: SecretStr | None = Field(repr=False, exclude=True)


class Models(Settings):
    models: list[Model] = Field(min_length=1)


class Configurations(Settings):
    configurations: list[Configuration] = Field(min_length=1)


def load_catalog(root=ROOT):
    folder = Path(root) / "configs"
    try:
        models = Models.model_validate_json((folder / "models.json").read_bytes()).models
        configs = Configurations.model_validate_json(
            (folder / "configurations.json").read_bytes()
        ).configurations
        # Add private deployments or settings without editing the tracked catalogues.
        local_models = folder / "models.local.json"
        local_configs = folder / "configurations.local.json"
        if local_models.exists():
            models.extend(Models.model_validate_json(local_models.read_bytes()).models)
        if local_configs.exists():
            configs.extend(Configurations.model_validate_json(local_configs.read_bytes()).configurations)
    except ValidationError as exc:
        # A malformed config could contain a credential. Never echo its value.
        err = exc.errors(include_input=False)[0]
        raise ValueError(f"Invalid configuration at {err['loc']}: {err['type']}") from None
    by_id = {model.id: model for model in models}
    if len(by_id) != len(models) or len({c.id for c in configs}) != len(configs):
        raise ValueError("Duplicate model or configuration ID")
    catalog = {}
    for cfg in configs:
        if cfg.model_id not in by_id:
            raise ValueError(f"{cfg.id}: unknown model ID")
        model = by_id[cfg.model_id]
        api = model.api_type
        if cfg.reasoning_summary in ("concise", "detailed") and api != "responses":
            raise ValueError(f"{cfg.id}: use reasoning_summary='auto' outside Responses")
        if api == "anthropic_messages" and cfg.reasoning_effort == "none" and cfg.reasoning_summary:
            raise ValueError(f"{cfg.id}: disabled Claude thinking cannot request a summary")
        if cfg.thinking_budget_tokens is not None:
            if api != "anthropic_messages" or cfg.reasoning_effort:
                raise ValueError(f"{cfg.id}: manual thinking requires Claude without adaptive effort")
            if cfg.thinking_budget_tokens >= cfg.max_output_tokens:
                raise ValueError(f"{cfg.id}: thinking budget must leave space for output")
        if api == "anthropic_messages" and cfg.output_mode == "json_mode":
            raise ValueError(f"{cfg.id}: Claude does not use OpenAI JSON mode")
        catalog[cfg.id] = model, cfg
    return catalog


def resolve(model, config, root=ROOT, env=None):
    if env is None:
        env = {**dotenv_values(Path(root) / ".env", interpolate=False), **os.environ}

    def required(name):
        value = env.get(name)
        if not value or not value.strip():
            raise ValueError(f"Missing environment variable {name}")
        return value.strip()

    url = required(model.endpoint_env)
    parts = urlsplit(url)
    local = parts.hostname in ("127.0.0.1", "localhost", "::1")
    if (not parts.hostname or parts.username is not None or parts.query or parts.fragment
            or (parts.scheme != "https" and not (local and parts.scheme == "http"))):
        raise ValueError(f"Invalid or insecure base URL in {model.endpoint_env}")
    if not model.api_key_env and not (local and model.api_type == "chat_completions"):
        raise ValueError("Keyless access is limited to local Chat Completions")
    return Connection(model=model, config=config, base_url=url, deployment=required(model.model_env),
                      key=SecretStr(required(model.api_key_env)) if model.api_key_env else None)
