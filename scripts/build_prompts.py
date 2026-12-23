"""Preview direct B1 messages offline. One placement and one output format per build."""

import argparse
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from src.prompt_builder import FORMATS, PILOT, PLACEMENTS, build, read, write_preview


def main(argv=None, *, root=ROOT):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--plan", type=Path, default=root / PILOT)
    parser.add_argument("--profile", help="Limit the preview to one applicant")
    parser.add_argument("--placement", choices=PLACEMENTS)
    parser.add_argument("--system-prompt", dest="system_prompt_id")
    parser.add_argument("--response-format", choices=FORMATS)
    parser.add_argument("--no-job", action="store_true")
    parser.add_argument("--output-dir", type=Path)
    parser.add_argument("--show", metavar="CASE_ID", help="Also print one request for inspection")
    args = parser.parse_args(argv)
    try:
        plan = read(args.plan)
        for key in ("placement", "system_prompt_id", "response_format"):
            if getattr(args, key) is not None:
                plan[key] = getattr(args, key)
        if args.profile:
            plan["profiles"] = [args.profile]
        if args.no_job:
            plan["include_job_description"] = False
        requests = build(root, plan=plan)
        selected = next((r for r in requests if r["context"]["case_id"] == args.show), None)
        if args.show and not selected:
            parser.error("The requested case is outside this preview")
        directory = args.output_dir or root / "outputs/prompts" / plan["id"]
        write_preview(requests, directory)
    except (ValueError, KeyError, OSError, TypeError) as exc:
        parser.error(str(exc))
    print(f"Prepared {len(requests)} prompts in {directory}. No model requests sent.")
    if selected:
        for message in selected["messages"]:
            print(f"\n[{message['role']}]\n{message['content']}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
