#!/usr/bin/env python3
"""Backward-compatible wrapper that builds only discussion-record.*."""

from __future__ import annotations

import argparse
from pathlib import Path
from typing import Optional, Sequence

from build_discussion_package import main as package_main


def parse_args(argv: Optional[Sequence[str]] = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser()
    parser.add_argument("output_dir", type=Path)
    parser.add_argument("--template", type=Path, default=None)
    parser.add_argument("--keep-build-files", action="store_true")
    return parser.parse_args(argv)


def main(argv: Optional[Sequence[str]] = None) -> int:
    args = parse_args(argv)
    package_args = [
        str(args.output_dir),
        "--documents",
        "discussion-record",
        "--allow-missing",
        "--skip-topic-alignment",
        "--legacy-structure",
        "--relaxed-document-contracts",
    ]
    if args.template is not None:
        package_args.extend(["--record-template", str(args.template)])
    if args.keep_build_files:
        package_args.append("--keep-build-files")
    return package_main(package_args)


if __name__ == "__main__":
    raise SystemExit(main())
