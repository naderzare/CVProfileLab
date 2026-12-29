"""Inspect single-call schedules and reservations while holding the run lock."""

import csv
import hashlib
import json
import re
import sqlite3
from uuid import uuid4

from ..evaluation.prompt_builder import read


def schedule_hash(tasks):
    """Stream the same canonical JSON as fingerprint(list(tasks)) for large schedules."""
    digest = hashlib.sha256(b"[")
    for i, task in enumerate(tasks):
        if i:
            digest.update(b",")
        digest.update(json.dumps(task, ensure_ascii=False, sort_keys=True, separators=(",", ":")).encode())
    digest.update(b"]")
    return digest.hexdigest()


def scheduled(folder, settings):
    tasks = {}
    kind = settings["task_kind"]

    def records():
        with (folder / "schedule.jsonl").open(encoding="utf-8-sig") as stream:
            for i, line in enumerate(stream, 1):
                task = json.loads(line)
                if task["index"] != i or task["max_calls"] != 1 or task["kind"] != kind:
                    raise ValueError(f"Unexpected direct schedule at block {i}")
                tasks[i] = task["task_id"]
                yield task

    if schedule_hash(records()) != settings["schedule_hash"] or not tasks:
        raise ValueError("Schedule does not match the manifest")
    return tasks


def check_exports(folder, tasks, logs):
    # A clean shutdown is not guaranteed. Exports may be absent or lag the logs.
    # Never dispatch if they provide evidence that a saved call has disappeared.
    stale = False
    for name in ("attempts.csv", "results.csv", "results.jsonl"):
        path = folder / name
        if not path.exists():
            stale = True
            continue
        seen = set()
        with path.open(encoding="utf-8-sig", newline="") as stream:
            records = (json.loads(line) for line in stream) if name.endswith("jsonl") else csv.DictReader(stream)
            for row in records:
                i = int(row["index"])
                if (i in seen or i not in logs or logs[i] != row["request_id"]
                        or row["task_id"] != tasks[i]):
                    raise ValueError(f"Ambiguous {name} entry at {i}. Check for duplicate or missing logs.")
                seen.add(i)
        stale |= len(seen) != len(logs)
    path = folder / "summary.json"
    if not path.exists():
        return True
    info = read(path)
    study = read(folder / "manifest.json")["settings"]["plan"]["study"]
    if (info["study"] != study or info["planned_blocks"] != len(tasks)
            or max(info["completed_blocks"], info["attempts"]) > len(logs)):
        raise ValueError("Summary indicates missing logs or a different schedule")
    return stale or min(info["completed_blocks"], info["attempts"]) != len(logs)


def inspect_logs(folder, tasks, *, prepare=False):
    logs, errors, request_ids, empty = {}, {}, set(), []
    valid = 0
    calls = folder / "calls"
    if calls.is_symlink():
        raise ValueError("Unexpected calls directory link")
    for path in calls.iterdir() if calls.exists() else ():
        match = re.fullmatch(r"(\d{7})-001", path.name)
        if not match or int(match[1]) not in tasks or path.is_symlink() or not path.is_dir():
            raise ValueError(f"Unexpected call path {path}")
        i = int(match[1])
        files = list(path.iterdir())
        if not files:
            empty.append(path)
            continue
        if len(files) != 1 or files[0].suffix != ".json" or files[0].is_symlink():
            raise ValueError(f"Ambiguous reservation at {path}. No automatic resend.")
        record = read(files[0])
        ctx, rid = record["context"], record["request_id"]
        if (ctx["run_id"] != folder.name or ctx["index"] != i or ctx["step"] != 1
                or ctx["task_id"] != tasks[i] or not ctx.get("request_hash")
                or not rid or rid in request_ids or record["status"] in ("pending", None, "")):
            raise ValueError(f"Call identity or status mismatch at {path}")
        logs[i] = rid
        request_ids.add(rid)
        valid += record["status"] == "ok"
        if record["status"] == "error":
            errors[rid] = (i, record.get("http_status"), record.get("error"))
    stale = check_exports(folder, tasks, logs)
    print(f"Saved {len(logs):,}/{len(tasks):,} ({len(logs)/len(tasks):.1%}) | valid {valid:,} | "
          f"invalid {len(logs)-valid-len(errors):,} | errors {len(errors):,} | "
          f"empty {len(empty)} | unstarted {len(tasks)-len(logs)-len(empty):,}", flush=True)
    if stale:
        print("Exports lag the logs. Resume will regenerate them from saved responses.")
    if empty:
        print("Empty reservations:", ", ".join(p.name for p in empty))
        if not prepare:
            raise ValueError("Ambiguous attempts may already be billed. Inspect before using "
                             "scripts/run_experiment.py --plan <plan.json> --prepare-retry")
        archive = folder / "interrupted" / uuid4().hex
        archive.mkdir(parents=True)
        for path in empty:
            if any(path.iterdir()):
                raise ValueError(f"Reservation changed at {path}")
            path.rename(archive / path.name)
        print(f"Archived {len(empty)} empty reservations at {archive}. Retrying may incur duplicate charges.")
    return logs, errors, stale


def audit(folder, tasks, *, prepare=False):
    lock = sqlite3.connect((folder / "run.lock").resolve().as_uri() + "?mode=rw", uri=True, timeout=0)
    try:
        lock.execute("BEGIN EXCLUSIVE")
        return inspect_logs(folder, tasks, prepare=prepare)
    finally:
        lock.close()
