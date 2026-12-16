from __future__ import annotations

import argparse
import shutil
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
DEFAULT_TARGET = ROOT / "data" / "sample_saving"


def main() -> None:
    parser = argparse.ArgumentParser(description="Copy a Spaceflight Simulator Saving directory into the project.")
    parser.add_argument("source", type=Path, help="Path to the game's Saving directory")
    parser.add_argument("--target", type=Path, default=DEFAULT_TARGET)
    args = parser.parse_args()
    if not args.source.is_dir():
        raise SystemExit(f"Source Saving directory not found: {args.source}")
    if args.target.exists():
        print(f"Already exists: {args.target}")
        return
    shutil.copytree(args.source, args.target)
    files = [p for p in args.target.rglob("*") if p.is_file()]
    print(f"Copied {len(files)} files to {args.target}")
    for path in sorted(files)[:40]:
        print(path.relative_to(args.target))


if __name__ == "__main__":
    main()
