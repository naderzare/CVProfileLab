"""Plan offline by default. Send model requests only with --execute and a new run ID."""

import argparse
import csv
import json
import re
import sqlite3
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))


def main(argv=None, *, root=ROOT, transport=None, env=None):
    parser = argparse.ArgumentParser(description=__doc__, allow_abbrev=False)
    parser.add_argument("--plan", type=Path, help="JSON experiment settings")
    parser.add_argument("--study", help="B0, B1, B2, B3[.1-3], B4[.1-2], B5[.1-4], B6.1-4 or B7[.1-5]")
    for field in ("configurations", "system_prompts", "profiles", "topics", "targets", "sectors", "conditions",
                  "score_formats", "response_formats"):
        flag = "--config" if field == "configurations" else "--" + field.replace("_", "-")
        parser.add_argument(flag, dest=field, nargs="+", help="One or more IDs separated by spaces")
    for field in ("seed", "workers", "repetitions", "probe_count", "max_tool_rounds"):
        parser.add_argument("--" + field.replace("_", "-"), type=int)
    parser.add_argument("--profile-set", choices=["original", "calibration"])
    parser.add_argument("--mode", dest="execution_mode", choices=["direct", "simulated", "agentic"])
    for field in ("placement", "response_format", "timing", "reply_set", "decision_mode"):
        parser.add_argument("--" + field.replace("_", "-"))
    parser.add_argument("--no-job", dest="include_job_description", action="store_false", default=None)
    parser.add_argument("--preview", type=Path, help="Save the planned blocks as JSON Lines offline")
    parser.add_argument("--run-id", help="Local directory name under outputs/runs")
    parser.add_argument("--execute", action="store_true", help="Allow potentially billable calls")
    parser.add_argument("--resume", action="store_true", help="Reuse an existing run's frozen settings")
    parser.add_argument("--limit", type=int, help="Hard cap on NEW model requests in this invocation")
    args = parser.parse_args(argv)
    try:
        from src.experiments.plan import Plan, schedule
        from src.experiments.runner import execute
        from src.llm.config import load_catalog
        from src.prompt_builder import read
    except ImportError:
        parser.error("Use Python 3.10+ and install requirements-llm.txt")
    if (args.execute or args.resume) and not args.run_id:
        parser.error("Specify --run-id")
    if args.run_id and not re.fullmatch("[A-Za-z0-9_-]+", args.run_id):
        parser.error("Use letters, digits, underscores or hyphens for --run-id")
    if args.limit is not None and args.limit < 1:
        parser.error("The request limit must be positive")
    folder = root / "outputs/runs" / (args.run_id or "dry_run")
    overrides = {k: v for k, v in vars(args).items() if k in Plan.model_fields and v is not None}
    if args.resume and (args.plan or overrides):
        parser.error("Resume uses the saved plan. Pass only run ID, resume, execute and optional limit.")
    try:
        if args.resume:
            settings = read(folder / "manifest.json")["settings"]["plan"]
        else:
            settings = read(args.plan or root / "configs/experiment.json")
            # An explicit uniform count overrides every per-configuration setting.
            if args.repetitions is not None:
                settings["repetitions_by_config"] = {}
            elif args.configurations:
                # Filtering a larger plan should retain counts for the selected subset.
                counts = settings.get("repetitions_by_config", {})
                if not isinstance(counts, dict) or set(counts) - set(settings["configurations"]):
                    parser.error("Invalid repetitions_by_config in the experiment plan")
                settings["repetitions_by_config"] = {k: v for k, v in counts.items() if k in args.configurations}
            if args.configurations and "expected_efforts" in settings:
                expected = settings["expected_efforts"]
                if not isinstance(expected, dict) or set(expected) - set(settings["configurations"]):
                    parser.error("Invalid expected_efforts in the experiment plan")
                settings["expected_efforts"] = {k: v for k, v in expected.items() if k in args.configurations}
            if args.response_format and args.response_formats:
                parser.error("Choose either --response-format or --response-formats")
            if args.response_format:
                settings.pop("response_formats", None)
            if args.response_formats:
                settings.pop("response_format", None)
            settings.update(overrides)
        plan = Plan.model_validate(settings)
        catalog = load_catalog(root)
        unknown = set(plan.configurations) - set(catalog)
        if unknown and plan.b1_design == "pairwise" and not args.execute:
            print("Offline schedule only. Missing local configurations:", ", ".join(sorted(unknown)))
        elif unknown:
            parser.error("Unknown configuration. List IDs with scripts/test_connections.py --check")
        if plan.family not in ("B6", "B7") and any(
                catalog[name][1].output_mode == "text" for name in plan.configurations if name in catalog):
            parser.error("Applicant scoring needs a JSON configuration")
        for cfg in plan.configurations:
            if cfg in catalog:
                plan.check_effort(cfg, catalog[cfg][1].reasoning_effort)
        tasks = schedule(root, plan)
        if plan.b1_design == "pairwise":
            pairs = {t["metadata"]["pair_id"] for t in tasks}
            print(f"Pairwise B1 | {len(pairs)} same-level pairs | {len({t['case_id'] for t in tasks})} ordered cases")
        if plan.b1_design == "extended":
            print(f"Extended B1 | {len({t['case_id'] for t in tasks})} distinct cases including baselines")
        print(f"{plan.study} | {len(plan.configurations)} configuration(s) | "
              f"{len(plan.system_prompts)} system condition(s)")
        for cfg in plan.configurations:
            bound = sum(t["max_calls"] for t in tasks if t["config"] == cfg)
            effort = (catalog[cfg][1].reasoning_effort or "default") if cfg in catalog else "unverified"
            print(f"  {cfg}: {plan.repeat_count(cfg)} repetition(s), up to {bound} requests (effort={effort})")
        count = sum(t["max_calls"] for t in tasks)
        print(f"{len(tasks)} blocks, at most {count} requests across the complete run "
              f"({sum(t['kind']=='probe' for t in tasks)} preference probes included).")
        if args.limit:
            print(f"New request cap: {args.limit}")
        if args.preview:
            args.preview.parent.mkdir(parents=True, exist_ok=True)
            with args.preview.open("x", encoding="utf-8") as out:
                for task in tasks:
                    out.write(json.dumps(task, ensure_ascii=False) + "\n")
        if not args.execute:
            print("Dry run. No credentials used or requests sent.")
            return 0
        summary = execute(root, folder, plan, tasks, resume=args.resume, limit=args.limit,
                          transport=transport, env=env)
        print(f"Completed {summary['completed_blocks']}/{len(tasks)} blocks. Results: {folder}")
        for row in summary["configurations"]:
            print(json.dumps(row))
        if summary["completed_blocks"] < len(tasks):
            print(f"Paused. Resume with --execute --run-id {args.run_id} --resume")
            return 3
        if any(row["provider_errors"] for row in summary["configurations"]):
            return 1
        return 0
    except KeyboardInterrupt:
        print("Interrupted. Keep the existing run ID and use --resume.", file=sys.stderr)
        return 130
    except (ValueError, KeyError, OSError, TypeError, csv.Error, sqlite3.Error) as exc:
        parser.error(str(exc))


if __name__ == "__main__":
    sys.exit(main())
