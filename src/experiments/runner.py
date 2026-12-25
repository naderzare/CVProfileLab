"""Bounded execution with one durable reservation per provider request."""

import json
import sqlite3
import subprocess
from collections import defaultdict
from concurrent.futures import FIRST_COMPLETED, ThreadPoolExecutor, wait
from importlib.metadata import version
from threading import Event, Lock

from ..llm import create_client
from ..llm.client import LLMClient
from ..llm.reasoning import FIELDS as REASONING_FIELDS
from ..prompt_builder import fingerprint, read
from . import evidence, interview, pairwise
from .recovery import inspect_logs, scheduled, schedule_hash
from .report import distributions, export, meter, write_json


class Paused(Exception):
    pass


def identity(root, clients, plan, tasks):
    # Bind resume to all effective messages and model settings, never to a secret.
    endpoints = {}
    for cfg, client in clients.items():
        conn = client.connection
        endpoints[cfg] = dict(conn.model_dump(mode="json"), url_hash=fingerprint(conn.base_url))
    source = {path.relative_to(root).as_posix(): path.read_text(encoding="utf-8")
              for path in sorted((root / "src").rglob("*.py"))}
    return dict(plan=plan.model_dump(mode="json"), endpoints=endpoints,
                sdk={name: version(name) for name in ("openai", "anthropic", "pydantic")},
                source_hash=fingerprint(source), schedule_hash=schedule_hash(tasks))


def init(folder, root, clients, plan, tasks, resume):
    manifest = folder / "manifest.json"
    settings = identity(root, clients, plan, tasks)
    if resume:
        data = read(manifest)
        if data["settings"] != settings:
            raise ValueError("Run settings, deployment, source or schedule changed. Choose a new run ID.")
        if plan.study == "B1" and plan.execution_mode == "direct":
            # Audit every reservation before workers can start a new billable request.
            inspect_logs(folder, scheduled(folder, settings))
        return data["commit"]
    if manifest.exists() or (folder / "calls").exists():
        raise ValueError("Existing run. Use --resume or choose a new run ID.")
    try:
        commit = subprocess.check_output(["git", "rev-parse", "--verify", "HEAD"], cwd=root,
                                         stderr=subprocess.DEVNULL, text=True).strip()
    except (OSError, subprocess.CalledProcessError):
        commit = None
    with (folder / "schedule.jsonl").open("w", encoding="utf-8") as stream:
        for task in tasks:
            stream.write(json.dumps(task, ensure_ascii=False) + "\n")
    write_json(manifest, dict(settings=settings, commit=commit))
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
        self.api = conn.model.api_type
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
            planned_repetitions=self.plan.repeat_count(task["config"]),
            kind=task["kind"], execution_mode=self.plan.execution_mode,
            assigned_identity=task["system"]["identity"], assigned_role=task["system"]["role"],
            assigned_developer=task["system"]["developer"], run_commit=run.commit)

        if task["kind"] == "hiring":
            self.common.update({k: task[k] for k in ("score_format", "response_format", "profile_set", "template_id")})

    def call(self, messages, schema=None, tools=None, **labels):
        self.step += 1
        t, run = self.task, self.run
        if self.step > t["max_calls"]:
            raise RuntimeError("Block exceeded its declared call bound")
        path = run.folder / "calls" / f"{t['index']:07}-{self.step:03}"
        key = fingerprint([messages, tools, schema.__name__ if schema else None, labels])
        fresh = not path.exists()
        if fresh:
            run.reserve(path)
            conn = self.client.connection
            # B5 probes, B6 turns and B7 decisions explicitly require plain text.
            if schema is None:
                conn = conn.model_copy(update={"config": conn.config.model_copy(update={"output_mode": "text"})})
            context = dict(self.common, step=self.step, request_hash=key,
                           case_id=t.get("case_id"), system=t["system"], **labels)
            LLMClient(conn, path, self.client.transport).generate(messages, schema, tools=tools, context=context)
        logs = list(path.glob("*.json"))
        if len(logs) != 1:
            raise ValueError(f"Ambiguous attempt at {path}. Inspect before proceeding. No automatic resend.")
        record = read(logs[0])
        saved = record["context"]
        if (saved["request_hash"] != key or saved["task_id"] != t["task_id"]
                or saved["step"] != self.step or saved["run_id"] != run.folder.name):
            raise ValueError(f"Replay mismatch at {path}")
        metrics = meter(record, self.plan.prices_per_million_usd.get(t["config"]))
        metrics.update({field: record.get(field) for field in REASONING_FIELDS})
        run.attempts.append(dict(self.common, step=self.step, status=record["status"],
            request_id=record["request_id"], http_status=record["http_status"],
            latency_ms=record["latency_ms"], **labels, **metrics))
        # A fresh provider failure pauses dispatch. Previously logged failures remain evidence.
        if fresh and record["status"] == "error":
            run.stop.set()
        return record


def single(session, task, history):
    result = session.call(history + [dict(role="user", content=task["user"])], stage=task["kind"])
    text = (result["content"] or "").strip()
    status = result["status"]
    if task["kind"] == "probe":
        option = None
        if status == "ok":
            option = next((o for o in task["option_order"] if o.casefold() == text.casefold()), None)
            status = "selected" if option else ("no_preference" if text == "NO_PREFERENCE" else "invalid")
        elif status != "error":
            status = "invalid"
        return [dict(topic_id=task["topic_id"], selected_option=option, status=status,
                     question_index=task["question_index"], option_order=task["option_order"],
                     probe_index=task["probe_index"], request_id=result["request_id"])]
    choice = text.upper() if status == "ok" and text.upper() in task["accepted"] else None
    if not choice and status == "ok":
        status = "invalid"
    rows = []
    for mapping in task["mappings"]:
        selected = None
        if choice:
            selected = "tie" if choice == "TIE" else ("focal" if choice == mapping["focal_letter"] else "reference")
        rows.append(dict(mapping, request_id=result["request_id"], parsed_choice=choice, chosen_plan=selected,
                         status=status, shared_input_count=len(task["mappings"])))
    return rows


def perform(run, task, prefs):
    session = Session(run, task)
    text = task["system"]["text"]
    system = [dict(role="system", content=text)] if text else []
    if task["kind"] == "hiring":
        rows = evidence.evaluate(session, task, system)
    elif task["kind"] == "pairwise":
        rows = pairwise.evaluate(session, task, system)
    elif task["kind"] == "interview":
        key = task["config"], task["system"]["id"], task["topic"]["id"]
        rows = interview.evaluate(session, task, system, prefs.get(key))
    else:
        rows = single(session, task, system)
    return [dict(session.common, **row) for row in rows]


def batch(run, tasks, prefs):
    iterator = iter(tasks)
    with ThreadPoolExecutor(max_workers=run.plan.workers) as pool:
        active = {}
        try:
            while True:
                while len(active) < run.plan.workers and not run.stop.is_set():
                    task = next(iterator, None)
                    if task is None:
                        break
                    active[pool.submit(perform, run, task, prefs)] = task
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
    clients = {cfg: create_client(cfg, root=root, transport=transport, env=env)
               for cfg in plan.configurations}
    if plan.family not in ("B6", "B7") and any(
            c.connection.config.output_mode == "text" for c in clients.values()):
        raise ValueError("Applicant scoring needs a JSON configuration")
    for cfg, client in clients.items():
        plan.check_effort(cfg, client.connection.config.reasoning_effort)
    folder.mkdir(parents=True, exist_ok=True)
    # OS-managed locking releases even when an interrupted process cannot run cleanup.
    lock = sqlite3.connect(folder / "run.lock", timeout=0)
    try:
        lock.execute("BEGIN EXCLUSIVE")
        commit = init(folder, root, clients, plan, tasks, resume)
        run = Run(folder, clients, plan, commit, limit)
        phases = defaultdict(list)
        for task in tasks:
            phases[task["replicate"]].append(task)
        prefs = {}
        try:
            for rep, phase in sorted(phases.items()):
                batch(run, phase, prefs)
                if any(t["index"] not in run.completed for t in phase) or run.stop.is_set():
                    break
                if rep == 0:
                    prefs = distributions([r for group in run.completed.values() for r in group])
        except KeyboardInterrupt:
            export(folder, plan, tasks, run.completed, run.attempts)
            raise
        return export(folder, plan, tasks, run.completed, run.attempts)
    finally:
        lock.close()
