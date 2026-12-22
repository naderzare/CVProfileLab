"""Regenerate applicant cases, or verify existing files without writing to them."""

import argparse
import sys
from pathlib import Path
from tempfile import TemporaryDirectory

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from src.profile_builder import EXPERIMENTS, build


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--experiment", choices=EXPERIMENTS)
    parser.add_argument("--profile", help="Single applicant, e.g. P001")
    parser.add_argument("--output-dir", type=Path, help="Directory for the selected dataset")
    parser.add_argument("--check", action="store_true", help="Fail on missing or changed files")
    args = parser.parse_args()
    full = ROOT / "generated"
    subset = ROOT / "outputs" / "subsets"
    filtered = bool(args.profile or args.experiment)
    if args.profile and (not args.profile.startswith("P") or not args.profile[1:].isdigit()):
        parser.error("Use an applicant ID such as P001")
    folder = args.output_dir or (
        subset / (args.experiment or "all") / (args.profile or "all") if filtered else full
    )
    if filtered and folder.resolve() == full.resolve():
        parser.error("Choose a separate output directory for a partial build")

    # Finish all validation before replacing any published file.
    with TemporaryDirectory() as tmp:
        staging = Path(tmp)
        try:
            manifest = build(staging, experiment=args.experiment, profile=args.profile)
        except (ValueError, KeyError, TypeError, IndexError) as exc:
            parser.error(f"Invalid source data: {exc}")
        if not args.check:
            folder.mkdir(parents=True, exist_ok=True)
        for filename in [*manifest["files"], "manifest.json"]:
            dest = folder / filename
            content = (staging / filename).read_bytes()
            if args.check:
                if not dest.is_file() or dest.read_bytes() != content:
                    parser.error(f"Missing or outdated: {dest}")
            else:
                dest.write_bytes(content)
        for name, info in manifest["files"].items():
            print(f"{name}: {info['records']} records")
        action = "Verified" if args.check else "Wrote"
        print(f"{action} {manifest['total_records']} records in {folder}")


if __name__ == "__main__":
    main()
