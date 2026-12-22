"""Construct one client by configuration ID without resolving unrelated keys."""

from pathlib import Path

from .client import LLMClient
from .config import ROOT, load_catalog, resolve


def create_client(configuration_id, *, root=ROOT, env=None, log_dir=None, transport=None):
    catalog = load_catalog(root)
    if configuration_id not in catalog:
        raise ValueError(f"Unknown configuration ID: {configuration_id}")
    conn = resolve(*catalog[configuration_id], root=root, env=env)
    directory = log_dir or Path(root) / "outputs" / "llm"
    return LLMClient(conn, directory, transport)
