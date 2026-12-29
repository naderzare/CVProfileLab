"""Inspect a JSON plan offline. Both --execute and --resume can send billable requests."""

import argparse
import csv
import json
import sqlite3
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from experiments import studies
from src.experiments.plan import Plan, schedule
from src.experiments.recovery import audit, scheduled
from src.experiments.runner import execute
from src.llm.config import load_catalog


def main(argv=None, *, root=ROOT, transport=None, env=None):
    parser = argparse.ArgumentParser(description=__doc__, allow_abbrev=False,
                                     epilog="Available studies: " + ", ".join(studies()))
    parser.add_argument("--plan", type=Path, required=True, help="JSON plan. Its filename names the run")
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--execute", action="store_true", help="Start a new run")
    mode.add_argument("--resume", action="store_true", help="Continue an existing run")
    mode.add_argument("--preview", action="store_true", help="Save the offline schedule under outputs/previews/")
    mode.add_argument("--status", action="store_true", help="Inspect saved progress offline")
    mode.add_argument("--prepare-retry", action="store_true",
                      help="Archive empty reservations offline. A later resume may incur duplicate charges")
    args = parser.parse_args(argv)
    resume_cmd = f'python scripts/run_experiment.py --plan "{args.plan}" --resume'
    try:
        plan = Plan.load(args.plan)
        folder = plan.folder(root)
        if args.status or args.prepare_retry:
            tasks = scheduled(folder, plan.saved_settings(root))
            print(f"{plan.run_id} | {plan.study} | Offline only. No requests sent.")
            _, errors, _ = audit(folder, tasks, prepare=args.prepare_retry)
            for index, http, error in sorted(errors.values()):
                print(f"Recorded error at {index}: HTTP={http} {error}")
            return 0
        duplicate = (f"Run '{plan.run_id}' already exists. To continue unfinished work, run {resume_cmd}. "
                     "For an independent run, copy the plan to a new filename.")
        if args.resume:
            plan.saved_settings(root)
        elif args.execute and folder.exists():
            parser.error(duplicate)

        catalog = load_catalog(root)
        for cfg in plan.llm_configurations:
            if cfg not in catalog:
                parser.error(f"Unknown LLM configuration {cfg!r}. Check configs/llm_configurations.json")
            if catalog[cfg][1].output_mode == "text":
                parser.error("Use a JSON configuration for applicant evaluations")

        tasks = schedule(root, plan)
        cap = plan.max_requests_per_execution
        print(f"{plan.run_id} | {plan.study} | {len(tasks):,} planned requests | {plan.workers} workers | "
              f"new request cap {cap if cap is not None else 'unlimited'}")
        if args.preview:
            preview = root / "outputs/previews" / f"{plan.run_id}.jsonl"
            preview.parent.mkdir(parents=True, exist_ok=True)
            with preview.open("x", encoding="utf-8") as out:
                for task in tasks:
                    out.write(json.dumps(task, ensure_ascii=False) + "\n")
            print(preview)
        if not (args.execute or args.resume):
            print("Offline only. No requests sent.")
            return 0
        try:
            summary = execute(root, folder, plan, tasks, resume=args.resume,
                              transport=transport, env=env)
        except FileExistsError as exc:
            if args.execute and exc.filename and Path(exc.filename) == folder:
                parser.error(duplicate)
            raise
        print(f"Completed {summary['completed_blocks']}/{len(tasks)}. Results in {folder}")
        if summary["completed_blocks"] < len(tasks):
            print(f"Paused. Continue with {resume_cmd}")
            return 3
        return int(any(row["provider_errors"] for row in summary["configurations"]))
    except KeyboardInterrupt:
        print(f"Interrupted. Inspect saved work before continuing with {resume_cmd}", file=sys.stderr)
        return 130
    except (ValueError, KeyError, OSError, TypeError, csv.Error, sqlite3.Error) as exc:
        parser.error(str(exc))


if __name__ == "__main__":
    sys.exit(main())
