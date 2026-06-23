#!/usr/bin/env python3
"""Create a non-destructive starter workspace for a discussion package."""

from __future__ import annotations

import argparse
import json
import shutil
from pathlib import Path
from typing import Optional, Sequence


def parse_args(argv: Optional[Sequence[str]] = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser()
    parser.add_argument("output_dir", type=Path)
    parser.add_argument(
        "--domain-profile", choices=("general", "physics"), default="general"
    )
    parser.add_argument(
        "--force",
        action="store_true",
        help="overwrite starter files only; never deletes other user files",
    )
    return parser.parse_args(argv)


def main(argv: Optional[Sequence[str]] = None) -> int:
    args = parse_args(argv)
    output_dir = args.output_dir.resolve()
    output_dir.mkdir(parents=True, exist_ok=True)
    skill_dir = Path(__file__).resolve().parents[1]
    starter_dir = skill_dir / "assets/starters"
    starter_names = (
        "discussion-record.md",
        "discussion-brief.md",
        "discussion-companion.md",
        "question-ledger.md",
        "source-map.md",
    )
    created: list[str] = []
    skipped: list[str] = []
    for name in starter_names:
        source = starter_dir / name
        target = output_dir / name
        if target.exists() and not args.force:
            skipped.append(name)
            continue
        shutil.copy2(source, target)
        created.append(name)

    manifest_source = starter_dir / "workflow-manifest.json"
    manifest_target = output_dir / "workflow-manifest.json"
    if not manifest_target.exists() or args.force:
        manifest = json.loads(manifest_source.read_text(encoding="utf-8"))
        manifest["domain_profile"] = args.domain_profile
        manifest["physics"]["enabled"] = args.domain_profile == "physics"
        manifest_target.write_text(
            json.dumps(manifest, ensure_ascii=False, indent=2) + "\n",
            encoding="utf-8",
        )
        created.append("workflow-manifest.json")
    else:
        skipped.append("workflow-manifest.json")

    for path in (
        output_dir / "assets/figures/evidence",
        output_dir / "assets/figures/explanatory",
    ):
        path.mkdir(parents=True, exist_ok=True)

    print("Created: " + (", ".join(created) if created else "none"))
    if skipped:
        print("Preserved existing files: " + ", ".join(skipped))
    print("Fill workflow-manifest.json truthfully after reading materials and Skill references.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
