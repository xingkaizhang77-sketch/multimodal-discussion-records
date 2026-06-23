#!/usr/bin/env python3
"""Check core and optional dependencies for multimodal-discussion-records."""

from __future__ import annotations

import argparse
import importlib.util
from pathlib import Path
import shutil
import subprocess
import sys
from dataclasses import dataclass
from typing import Optional, Sequence


@dataclass(frozen=True)
class Check:
    name: str
    found: bool
    detail: str
    required: bool


def command_check(name: str, required: bool) -> Check:
    path = shutil.which(name)
    return Check(name, path is not None, path or "not found", required)


def any_command_check(label: str, names: list[str], required: bool) -> Check:
    found = [(name, shutil.which(name)) for name in names]
    match = next(((name, path) for name, path in found if path), None)
    if match:
        return Check(label, True, f"{match[0]}: {match[1]}", required)
    return Check(label, False, "none of " + ", ".join(names) + " found", required)


def module_check(label: str, module: str, required: bool) -> Check:
    found = importlib.util.find_spec(module) is not None
    return Check(label, found, module if found else f"Python module {module} not found", required)


def tex_file_check(label: str, filename: str, required: bool) -> Check:
    kpsewhich = shutil.which("kpsewhich")
    if not kpsewhich:
        return Check(label, False, "kpsewhich not found", required)
    completed = subprocess.run(
        [kpsewhich, filename],
        text=True,
        stdout=subprocess.PIPE,
        stderr=subprocess.STDOUT,
        check=False,
    )
    path = (completed.stdout or "").strip()
    return Check(label, completed.returncode == 0 and bool(path), path or "not found", required)


def feynman_toolchain_check(required: bool) -> Check:
    tikz = tex_file_check("tikz-feynman", "tikz-feynman.sty", False)
    feynmp = tex_file_check("feynmp-auto", "feynmp-auto.sty", False)
    tikz_ready = tikz.found and shutil.which("lualatex") is not None
    feynmp_ready = (
        feynmp.found
        and shutil.which("pdflatex") is not None
        and shutil.which("mpost") is not None
    )
    details = []
    if tikz_ready:
        details.append("tikz-feynman + lualatex")
    if feynmp_ready:
        details.append("feynmp-auto + pdflatex + mpost")
    return Check(
        "Feynman toolchain",
        tikz_ready or feynmp_ready,
        "; ".join(details) if details else "no complete supported toolchain found",
        required,
    )


def arc_check() -> Check:
    command = shutil.which("arc-paper")
    if command:
        return Check("ARC paper tool", True, command, False)
    candidates = sorted(
        Path.home().glob(".codex/plugins/cache/arc/arc/*/bin/arc-paper"),
        reverse=True,
    )
    if candidates:
        return Check("ARC paper tool", True, str(candidates[0]), False)
    skill_candidates = sorted(
        Path.home().glob(".codex/plugins/cache/arc/arc/*/skills/arc/SKILL.md"),
        reverse=True,
    )
    if skill_candidates:
        return Check(
            "ARC paper tool",
            True,
            f"ARC skill found at {skill_candidates[0]} (CLI not on PATH)",
            False,
        )
    return Check("ARC paper tool", False, "not installed or not visible", False)


def parse_args(argv: Optional[Sequence[str]] = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser()
    parser.add_argument(
        "--build-only",
        action="store_true",
        help="show only dependencies needed for Markdown/LaTeX/PDF build",
    )
    parser.add_argument(
        "--require-feynman-tool",
        action="store_true",
        help="treat at least one supported Feynman diagram toolchain as required",
    )
    return parser.parse_args(argv)


def main(argv: Optional[Sequence[str]] = None) -> int:
    args = parse_args(argv)
    checks = [
        command_check("pandoc", True),
        any_command_check("TeX engine", ["latexmk", "xelatex", "lualatex"], True),
        command_check("pdfinfo", True),
        command_check("pdftoppm", True),
        module_check("pypdf", "pypdf", True),
        feynman_toolchain_check(args.require_feynman_tool),
    ]
    if not args.build_only:
        checks.extend(
            [
                command_check("ffmpeg", False),
                module_check("faster-whisper", "faster_whisper", False),
                module_check("Pillow", "PIL", False),
                any_command_check(
                    "SVG converter", ["rsvg-convert", "inkscape"], False
                ),
                module_check("CairoSVG", "cairosvg", False),
                command_check("pdftotext", False),
                command_check("curl", False),
                arc_check(),
            ]
        )

    print("multimodal-discussion-records environment check")
    print("-" * 68)
    for check in checks:
        status = "OK" if check.found else ("MISSING" if check.required else "optional")
        requirement = "required" if check.required else "optional"
        print(f"{status:8} {requirement:8} {check.name:18} {check.detail}")

    missing_required = [check.name for check in checks if check.required and not check.found]
    if missing_required:
        print("\nMissing required dependencies: " + ", ".join(missing_required), file=sys.stderr)
        return 1
    print("\nCore build environment is ready.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
