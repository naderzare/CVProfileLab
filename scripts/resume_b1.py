"""Resume an interrupted CVProfileLab direct B1 run or a B1 pairwise run.

Run without --execute for a local audit. The original runner performs every
model call and verifies the saved settings. Only --prepare-retry archives verified empty
reservations. It never sends a call or retries a logged request.
"""
import argparse
import csv
import re
import sqlite3
import subprocess
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from src.experiments.recovery import audit, scheduled
from src.prompt_builder import read

TRANSIENT = {408, 500, 502, 503, 504}
NETWORK = {"APIConnectionError", "APITimeoutError"}


def launch(root, cmd):
    # Both processes share the terminal. Let the runner finish its Ctrl+C
    # export instead of subprocess.run terminating it during cleanup.
    proc = subprocess.Popen(cmd, cwd=root)
    try:
        return proc.wait()
    except KeyboardInterrupt:
        print("\nWaiting for the runner to finish exporting. Please leave the terminal open.", flush=True)
        while proc.poll() is None:
            try:
                proc.wait()
            except KeyboardInterrupt:
                continue
        return 130


def run(root, run_id, execute=False, limit=None, prepare=False):
    runner = root / "scripts" / "run_experiment.py"
    folder = root / "outputs" / "runs" / run_id
    if not runner.is_file() or not (folder / "manifest.json").is_file():
        raise ValueError("Run from the CVProfileLab root with an existing run ID.")
    settings = read(folder / "manifest.json")["settings"]
    plan = settings["plan"]
    if plan["study"] != "B1" or plan["execution_mode"] != "direct":
        raise ValueError("This helper supports direct B1 only.")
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
    budget = min(limit, remaining) if limit is not None else remaining
    cmd = [sys.executable, str(runner), "--run-id", run_id, "--resume", "--execute"]
    if not remaining:
        # All folders are verified. Use the runner API with a zero dispatch
        # budget only for local replay, as the CLI does not accept limit=0.
        from src.experiments.plan import Plan, schedule
        from src.experiments.runner import execute as replay
        saved = Plan(**plan)
        replay(root, folder, saved, schedule(root, saved), resume=True, limit=0)
        print("Rebuilt completed exports from existing logs. No model calls sent.")
        return 0
    for delay in (0, 60, 120, 240):
        if delay:
            print(f"Waiting {delay}s before continuing unstarted work. Ctrl+C to stop.", flush=True)
            time.sleep(delay)
        code = launch(root, cmd + ["--limit", str(budget)])
        if code not in (0, 1, 3):
            print(f"Runner stopped with exit code {code}. No automatic restart.")
            return code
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
    parser.add_argument("--run-id", required=True)
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--execute", action="store_true", help="Resume potentially billable calls")
    mode.add_argument("--prepare-retry", action="store_true",
                      help="Archive only empty reservations. A later retry might be billed twice.")
    parser.add_argument("--limit", type=int, help="Total new request cap across all restarts")
    args = parser.parse_args(argv)
    if not re.fullmatch(r"[a-zA-Z0-9_-]+", args.run_id) or (args.limit is not None and args.limit < 1):
        parser.error("Invalid run ID or request cap")
    try:
        return run(ROOT, args.run_id, args.execute, args.limit, args.prepare_retry)
    except KeyboardInterrupt:
        print("Interrupted. Check the logs with this script before continuing.")
        return 130
    except (ValueError, OSError, TypeError, KeyError, csv.Error, sqlite3.Error) as exc:
        parser.error(str(exc))


if __name__ == "__main__":
    sys.exit(main())
