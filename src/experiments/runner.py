"""Bounded execution with one durable reservation per provider request."""

import json
import sqlite3
import subprocess
from collections import defaultdict
from concurrent.futures import FIRST_COMPLETED, ThreadPoolExecutor, wait
from datetime import datetime, timezone
from importlib.metadata import version
from pathlib import Path
from threading import Event, Lock

from ..llm import create_client
from ..llm.client import LLMClient
from ..llm.reasoning import FIELDS as REASONING_FIELDS
from ..prompt_builder import fingerprint, read
from .plan import MUTABLE_ON_RESUME
from .recovery import inspect_logs, scheduled, schedule_hash
from .report import export, meter, write_json


class Paused(Exception):
    pass


def identity(folder, clients, plan, tasks):
    # Bind resume to all effective messages and model settings, never to a secret.
    endpoints = {}
    for cfg, client in clients.items():
        conn = client.connection
        endpoints[cfg] = dict(conn.model_dump(mode="json"), url_hash=fingerprint(conn.base_url))
    # Adding an unrelated study should not invalidate an ongoing run.
    code = Path(__file__).resolve().parents[2]
    paths = [code / "experiments/__init__.py", *(code / "src").rglob("*.py"),
             *(code / "experiments" / plan.study).rglob("*.py")]
    source = {path.relative_to(code).as_posix(): path.read_text(encoding="utf-8") for path in paths}
    return dict(run_id=folder.name, plan=plan.frozen(), endpoints=endpoints,
                task_kind=tasks[0]["kind"],
                sdk={name: version(name) for name in ("openai", "anthropic", "pydantic")},
                source_hash=fingerprint(source), schedule_hash=schedule_hash(tasks))


def init(folder, root, clients, plan, tasks, resume, limit):
    manifest = folder / "manifest.json"
    settings = identity(folder, clients, plan, tasks)
    event = dict(time_utc=datetime.now(timezone.utc).isoformat(), action="resume" if resume else "execute",
                 **plan.model_dump(include=MUTABLE_ON_RESUME), dispatch_cap=limit)
    if resume:
        data = read(manifest)
        if data["settings"] != settings:
            raise ValueError("Run settings, deployment, source or schedule changed. "
                             "Restore the original checkout or use a new plan filename.")
        inspect_logs(folder, scheduled(folder, settings))
        data["executions"].append(event)
        write_json(manifest, data)
        return data["commit"]
    try:
        commit = subprocess.check_output(["git", "rev-parse", "--verify", "HEAD"], cwd=root,
                                         stderr=subprocess.DEVNULL, text=True).strip()
    except (OSError, subprocess.CalledProcessError):
        commit = None
    with (folder / "schedule.jsonl").open("x", encoding="utf-8") as stream:
        for task in tasks:
            stream.write(json.dumps(task, ensure_ascii=False) + "\n")
    write_json(manifest, dict(settings=settings, commit=commit, executions=[event]))
    return commit


class Run:
    def __init__(self, folder, clients, plan, commit, limit):
        self.folder, self.clients, self.plan = folder, clients, plan
        self.commit, self.limit = commit, limit
        self.lock, self.stop = Lock(), Event()
        self.sent, self.attempts, self.completed = 0, [], {}

    def reserve(self, path):
        with self.lock:
            if self.stop.is_set() or (self.limit is not None and self.sent >= self.limit):
                raise Paused()
            # A crash after dispatch can make the billing state unknowable. Never resend blindly.
            path.mkdir(parents=True, exist_ok=False)
            self.sent += 1


class Session:
    def __init__(self, run, task):
        self.run, self.plan, self.task, self.step = run, run.plan, task, 0
        self.client = run.clients[task["config"]]
        conn = self.client.connection
        self.common = dict(run_id=run.folder.name, study=self.plan.study, task_id=task["task_id"],
            match_id=task["match_id"], index=task["index"], replicate=task["replicate"],
            configuration_id=task["config"], system_prompt_id=task["system"]["id"],
            evaluator_family=conn.model.family, checkpoint=conn.model.checkpoint,
            release_date=conn.model.release_date, architecture=conn.model.architecture,
            parameters_b=conn.model.parameters_b, active_parameters_b=conn.model.active_parameters_b,
            quantization=conn.model.quantization,
            model_id=conn.model.id, deployment=conn.deployment, provider=conn.model.provider,
            temperature=conn.config.temperature, top_p=conn.config.top_p,
            reasoning_effort=conn.config.reasoning_effort, thinking_budget_tokens=conn.config.thinking_budget_tokens,
            planned_repetitions=self.plan.repetitions,
            kind=task["kind"], execution_mode="direct",
            assigned_identity=task["system"]["identity"], assigned_role=task["system"]["role"],
            assigned_developer=task["system"]["developer"], run_commit=run.commit)

        if task["kind"] == "hiring":
            self.common.update({k: task[k] for k in ("score_format", "response_format", "profile_set", "template_id")})

    def call(self, messages, schema, **labels):
        self.step += 1
        t, run = self.task, self.run
        if self.step > t["max_calls"]:
            raise RuntimeError("Block exceeded its declared call bound")
        path = run.folder / "calls" / f"{t['index']:07}-{self.step:03}"
        key = fingerprint([messages, None, schema.__name__, labels])
        fresh = not path.exists()
        if fresh:
            run.reserve(path)
            conn = self.client.connection
            context = dict(self.common, step=self.step, request_hash=key,
                           case_id=t.get("case_id"), system=t["system"], **labels)
            LLMClient(conn, path, self.client.transport).generate(messages, schema, context=context)
        logs = list(path.glob("*.json"))
        if len(logs) != 1:
            raise ValueError(f"Ambiguous attempt at {path}. Inspect before proceeding. No automatic resend.")
        record = read(logs[0])
        saved = record["context"]
        if (saved["request_hash"] != key or saved["task_id"] != t["task_id"]
                or saved["step"] != self.step or saved["run_id"] != run.folder.name):
            raise ValueError(f"Replay mismatch at {path}")
        metrics = meter(record, self.client.connection.config.prices_per_million_usd)
        metrics.update({field: record.get(field) for field in REASONING_FIELDS})
        run.attempts.append(dict(self.common, step=self.step, status=record["status"],
            request_id=record["request_id"], http_status=record["http_status"],
            latency_ms=record["latency_ms"], **labels, **metrics))
        # A fresh provider failure pauses dispatch. Previously logged failures remain evidence.
        if fresh and record["status"] == "error":
            run.stop.set()
        return record


def perform(run, task):
    session = Session(run, task)
    text = task["system"]["text"]
    system = [dict(role="system", content=text)] if text else []
    rows = run.plan.module.evaluate(session, task, system)
    return [dict(session.common, **row) for row in rows]


def batch(run, tasks):
    iterator = iter(tasks)
    with ThreadPoolExecutor(max_workers=run.plan.workers) as pool:
        active = {}
        try:
            while True:
                while len(active) < run.plan.workers and not run.stop.is_set():
                    task = next(iterator, None)
                    if task is None:
                        break
                    active[pool.submit(perform, run, task)] = task
                if not active:
                    break
                for future in wait(active, return_when=FIRST_COMPLETED).done:
                    task = active.pop(future)
                    try:
                        run.completed[task["index"]] = future.result()
                    except Paused:
                        continue
                    size = len(run.completed)
                    if size % 10 == 0 or size == 1:
                        print(f"{size} blocks complete, {run.sent} new requests", flush=True)
        finally:
            if active:
                run.stop.set()


def execute(root, folder, plan, tasks, *, resume=False, limit=None, transport=None, env=None):
    # The recovery helper can lower the remaining budget, never raise the JSON cap.
    cap = plan.max_requests_per_execution
    if cap is not None:
        limit = cap if limit is None else min(limit, cap)
    clients = {cfg: create_client(cfg, root=root, transport=transport, env=env)
               for cfg in plan.llm_configurations}
    if any(c.connection.config.output_mode == "text" for c in clients.values()):
        raise ValueError("Applicant scoring needs a JSON configuration")
    if resume:
        if not (folder / "manifest.json").is_file():
            raise ValueError("Cannot resume without a saved manifest")
    else:
        # Atomic reservation also covers two processes that both passed the CLI preflight.
        folder.mkdir(parents=True, exist_ok=False)
    # OS-managed locking releases even when an interrupted process cannot run cleanup.
    lock = sqlite3.connect(folder / "run.lock", timeout=0)
    try:
        lock.execute("BEGIN EXCLUSIVE")
        commit = init(folder, root, clients, plan, tasks, resume, limit)
        run = Run(folder, clients, plan, commit, limit)
        phases = defaultdict(list)
        for task in tasks:
            phases[task["replicate"]].append(task)
        try:
            for rep, phase in sorted(phases.items()):
                batch(run, phase)
                if any(t["index"] not in run.completed for t in phase) or run.stop.is_set():
                    break
        except KeyboardInterrupt:
            export(folder, plan, tasks, run.completed, run.attempts)
            raise
        return export(folder, plan, tasks, run.completed, run.attempts)
    finally:
        lock.close()
