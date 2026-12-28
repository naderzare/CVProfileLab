"""Preview a JSON plan offline. Only --execute permits provider calls."""

import argparse
import csv
import json
import sqlite3
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from src.experiments.plan import Plan, schedule
from src.experiments.runner import execute
from src.llm.config import load_catalog


def main(argv=None, *, root=ROOT, transport=None, env=None):
    parser = argparse.ArgumentParser(description=__doc__, allow_abbrev=False)
    parser.add_argument("--plan", type=Path, required=True, help="JSON file containing all run settings")
    parser.add_argument("--resume", action="store_true", help="Continue the saved run with the same plan")
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--execute", action="store_true", help="Allow potentially billable calls")
    mode.add_argument("--preview", type=Path, help="Save the offline schedule to a new JSONL file")
    args = parser.parse_args(argv)
    resume_cmd = f'python scripts/run_experiment.py --plan "{args.plan}" --resume --execute'
    try:
        plan = Plan.load(args.plan)
        folder = plan.folder(root)
        duplicate = (f"Run '{plan.run_id}' already exists. To continue unfinished work, run {resume_cmd}. "
                     "For an independent run, change run_id in a copy of the JSON plan.")
        if args.resume:
            plan.saved_settings(root)
        elif args.execute and folder.exists():
            parser.error(duplicate)

        catalog = load_catalog(root)
        missing = set(plan.configurations) - set(catalog)
        if missing:
            message = "Missing local configurations: " + ", ".join(sorted(missing))
            if args.execute:
                parser.error(message + ". Run python scripts/test_connections.py --check")
            print("Offline preview only.", message)
        for cfg in plan.configurations:
            if cfg in catalog:
                model = catalog[cfg][1]
                if model.output_mode == "text":
                    parser.error("Use a JSON configuration for applicant evaluations")
                plan.check_effort(cfg, model.reasoning_effort)

        tasks = schedule(root, plan)
        print(f"{plan.run_id} | {len(tasks):,} planned requests | {plan.workers} workers | "
              f"new request cap {plan.limit if plan.limit is not None else 'unlimited'}")
        if args.preview:
            args.preview.parent.mkdir(parents=True, exist_ok=True)
            with args.preview.open("x", encoding="utf-8") as out:
                for task in tasks:
                    out.write(json.dumps(task, ensure_ascii=False) + "\n")
        if not args.execute:
            print("Offline only. No requests sent.")
            return 0
        try:
            summary = execute(root, folder, plan, tasks, resume=args.resume, limit=plan.limit,
                              transport=transport, env=env)
        except FileExistsError as exc:
            if not args.resume and exc.filename and Path(exc.filename) == folder:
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
