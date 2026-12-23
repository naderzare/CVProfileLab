"""Create a local, offline report from a complete or paused applicant score run."""

import argparse
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))


def main(argv=None, *, root=ROOT):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--run-id", required=True)
    args = parser.parse_args(argv)
    if not re.fullmatch("[A-Za-z0-9_-]+", args.run_id):
        parser.error("Invalid run ID")
    from src.experiments.analysis import analyze
    folder = root / "outputs/runs" / args.run_id
    try:
        info = analyze(folder)
    except (ValueError, OSError, KeyError, TypeError) as error:
        parser.error(str(error))
    print(f"{info['completed']}/{info['planned']} blocks complete. "
          f"{info['valid']}/{info['observed']} recorded evaluations valid.")
    print(folder / "analysis/report.html")
    return 0


if __name__ == "__main__":
    sys.exit(main())
