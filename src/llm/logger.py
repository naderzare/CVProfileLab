"""Write one inspectable JSON record per attempt. Never persist HTTP headers."""

import json
import os
import re
from pathlib import Path

SENSITIVE = {"authorization", "proxy-authorization", "api-key", "x-api-key", "api_key",
             "password", "access_token", "refresh_token", "cookie", "set-cookie"}


def redact(value, secret):
    """Also handle credentials echoed by a gateway in an error response."""
    if isinstance(value, dict):
        return {redact(k, secret): "[redacted]" if k.lower() in SENSITIVE else redact(v, secret)
                for k, v in value.items()}
    if isinstance(value, list):
        return [redact(item, secret) for item in value]
    if isinstance(value, str):
        if secret:
            value = value.replace(secret, "[redacted]")
        return re.sub(r"(?i)\bBearer\s+[^\s\"']+", "Bearer [redacted]", value)
    return value


def save(result, directory: Path, secret, base_url):
    record = redact(result.model_dump(mode="json"), secret)
    # Some server errors include a full request URL.
    record = redact(record, base_url.rstrip("/"))
    filename = directory / (result.request_id + ".json")
    with open(filename, "x", encoding="utf-8", newline="\n",
              opener=lambda path, flags: os.open(path, flags, 0o600)) as stream:
        json.dump(record, stream, ensure_ascii=False, indent=2, allow_nan=False)
        stream.write("\n")
