"""Create a local, offline report from a complete or paused applicant score run."""

import argparse
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))


def main(argv=None, *, root=ROOT):
    parser = argparse.ArgumentParser(description=__doc__, allow_abbrev=False)
    parser.add_argument("--plan", type=Path, required=True)
    args = parser.parse_args(argv)
    from src.experiments.analysis import analyze
    from src.experiments.plan import Plan
    try:
        plan = Plan.load(args.plan)
        plan.saved_settings(root)
        folder = plan.folder(root)
        info = analyze(folder)
    except (ValueError, OSError, KeyError, TypeError) as error:
        parser.error(str(error))
    print(f"{info['completed']}/{info['planned']} blocks complete. "
          f"{info['valid']}/{info['observed']} recorded evaluations valid.")
    print(folder / "analysis/report.html")
    return 0


if __name__ == "__main__":
    sys.exit(main())
