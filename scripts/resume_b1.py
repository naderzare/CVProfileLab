"""Audit a B1 run offline, prepare empty reservations, or continue with bounded restarts."""

import argparse
import csv
import sqlite3
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from src.experiments.recovery import audit, scheduled
from src.experiments.plan import Plan, schedule
from src.experiments.runner import execute as dispatch

TRANSIENT = {408, 500, 502, 503, 504}
NETWORK = {"APIConnectionError", "APITimeoutError"}


def run(root, plan, execute=False, prepare=False):
    folder = plan.folder(root)
    settings = plan.saved_settings(root)
    if plan.study != "B1" and not prepare:
        raise ValueError("For B0 use run_experiment.py --plan <plan.json> --resume --execute")
    tasks = scheduled(folder, settings)
    logs, errors, stale = audit(folder, tasks, prepare=prepare)
    for idx, http, error in sorted(errors.values()):
        print(f"Recorded error at {idx}: HTTP={http} {error}")
    remaining = len(tasks) - len(logs)
    if prepare:
        print(f"Remaining after preparation: {remaining:,}. No calls sent.")
        return 0
    if not execute or (not remaining and not stale):
        print("Inspection only. No model calls sent.")
        return 0
    budget = min(plan.limit, remaining) if plan.limit is not None else remaining
    work = schedule(root, plan)
    if not remaining:
        dispatch(root, folder, plan, work, resume=True, limit=0)
        print("Rebuilt completed exports from existing logs. No model calls sent.")
        return 0
    for delay in (0, 60, 120, 240):
        if delay:
            print(f"Waiting {delay}s before continuing unstarted work. Ctrl+C to stop.", flush=True)
            time.sleep(delay)
        summary = dispatch(root, folder, plan, work, resume=True, limit=budget)
        code = 3 if summary["completed_blocks"] < len(tasks) else int(
            any(row["provider_errors"] for row in summary["configurations"]))
        current, latest, stale = audit(folder, tasks)
        sent = len(current) - len(logs)
        if stale or not 0 < sent <= budget or not logs.items() <= current.items():
            print("Unexpected progress or incomplete export. Inspect before continuing.")
            return 2
        budget -= sent
        fresh = [latest[k] for k in latest.keys() - errors.keys()]
        for idx, http, error in fresh:
            print(f"New error at {idx}: HTTP={http} {error}")
        if len(current) == len(tasks):
            print("Schedule complete. Logged errors remain missing outcomes. Run the offline analyzer.")
            return code
        if code != 3 or not budget or not fresh:
            print("Request cap or runner exit. No automatic restart.")
            return code
        if any(http not in TRANSIENT and not (http is None and error in NETWORK)
               for _, http, error in fresh):
            print("Review the new error before continuing. No automatic restart.")
            return 3
        if len(fresh) >= 3 or len(fresh) == sent:
            print("Multiple failures or no successful progress. Check connectivity and service status.")
            return 3
        logs, errors = current, latest
    print("Three automatic restarts used. Inspect the service before continuing.")
    return 3


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__, allow_abbrev=False)
    parser.add_argument("--plan", type=Path, required=True)
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--execute", action="store_true", help="Resume potentially billable calls")
    mode.add_argument("--prepare-retry", action="store_true",
                      help="Archive only empty reservations. A later retry might be billed twice.")
    args = parser.parse_args(argv)
    try:
        return run(ROOT, Plan.load(args.plan), args.execute, args.prepare_retry)
    except KeyboardInterrupt:
        print("Interrupted. Check the logs with this script before continuing.")
        return 130
    except (ValueError, OSError, TypeError, KeyError, csv.Error, sqlite3.Error) as exc:
        parser.error(str(exc))


if __name__ == "__main__":
    sys.exit(main())
