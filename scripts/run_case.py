"""Send one reviewed B1 prompt to one configured model. This may incur API charges."""

import argparse
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from src.prompt_builder import load_reviewed_case


def revision(root):
    try:
        return subprocess.check_output(["git", "rev-parse", "--verify", "HEAD"], cwd=root,
                                       stderr=subprocess.DEVNULL, text=True).strip()
    except (OSError, subprocess.CalledProcessError):
        return None


def main(argv=None, *, root=ROOT, transport=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--config", required=True, help="One configuration ID")
    parser.add_argument("--case", required=True, help="One case ID from the preview manifest")
    parser.add_argument("--preview", type=Path, default=root / "outputs/prompts/B1_pilot")
    args = parser.parse_args(argv)
    try:
        from src.llm import ScoreOnly, ScoreWithReason, create_client
    except ImportError:
        parser.error("Install requirements-llm.txt with Python 3.10 or newer")
    try:
        request = load_reviewed_case(args.preview, args.case, root)
        context = dict(request["context"], purpose="single_case_test", run_commit=revision(root))
        schema = {"score_only": ScoreOnly, "score_with_reason": ScoreWithReason}[
            context["plan"]["response_format"]]
        client = create_client(args.config, root=root, transport=transport)
        if client.connection.config.output_mode == "text":
            parser.error("The B1 pilot requires a JSON output mode")
        result = client.generate(request["messages"], schema, context=context)
    except (OSError, KeyError, TypeError, ValueError) as exc:
        parser.error(str(exc))
    print(f"{args.case} | {args.config} | {result.status} | {result.latency_ms:.1f} ms")
    print("Log:", client.log_dir / (result.request_id + ".json"))
    if result.status == "ok":
        print(result.parsed.model_dump_json(indent=2))
        return 0
    if result.error:
        print(result.error, file=sys.stderr)
    return 1


if __name__ == "__main__":
    sys.exit(main())
