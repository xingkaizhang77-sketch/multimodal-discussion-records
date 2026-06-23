#!/usr/bin/env python3
"""Render declared domain-formal explanatory visuals from retained source files.

The script currently enforces a strict, reproducible build path for Feynman
figures. It never edits the source files and refuses to compile arbitrary TeX:
only self-contained, agent-generated sources under
assets/figures/explanatory/ are accepted.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import re
import shutil
import subprocess
import sys
import tempfile
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Optional, Sequence

SKILL_VERSION = "2.5.0"
FORMAL_VISUAL_KINDS = {"feynman-diagram"}
FEYNMAN_TOOLS = {"tikz-feynman", "feynmp-auto"}
ALLOWED_RENDERED_SUFFIXES = {".pdf"}
SOURCE_MARKER = "% generated-by: multimodal-discussion-records"
USEPACKAGE_RE = re.compile(r"\\usepackage(?:\[[^\]]*\])?\{([^}]+)\}")
DANGEROUS_SOURCE_PATTERNS = {
    r"\\input\b": r"\input",
    r"\\include\b": r"\include",
    r"\\includegraphics\b": r"\includegraphics",
    r"\\write18\b": r"\write18",
    r"\\openin\b": r"\openin",
    r"\\openout\b": r"\openout",
    r"\\newread\b": r"\newread",
    r"\\newwrite\b": r"\newwrite",
    r"\\read\b": r"\read",
    r"\\write\b": r"\write",
    r"\\immediate\b": r"\immediate",
    r"\\directlua\b": r"\directlua",
    r"\\luaexec\b": r"\luaexec",
    r"\\catcode\b": r"\catcode",
    r"\\special\b": r"\special",
    r"\\pdfobj\b": r"\pdfobj",
    r"\\pdfxform\b": r"\pdfxform",
}
ALLOWED_PACKAGES = {
    "tikz-feynman",
    "feynmp-auto",
    "amsmath",
    "amssymb",
    "bm",
    "mathtools",
    "xcolor",
    "lmodern",
    "fontenc",
}


class VisualBuildError(RuntimeError):
    pass


def now_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


def sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def read_json(path: Path) -> Any:
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except FileNotFoundError as exc:
        raise VisualBuildError(f"missing {path.name}") from exc
    except json.JSONDecodeError as exc:
        raise VisualBuildError(f"{path.name} is not valid JSON: {exc}") from exc


def safe_output_path(output_dir: Path, raw_path: Any, *, field: str) -> tuple[str, Path]:
    value = str(raw_path or "").strip().replace("\\", "/")
    if not value:
        raise VisualBuildError(f"{field} is empty")
    candidate = Path(value)
    if candidate.is_absolute() or ".." in candidate.parts:
        raise VisualBuildError(f"{field} must be a safe relative path: {value}")
    resolved = (output_dir / candidate).resolve()
    root = output_dir.resolve()
    try:
        resolved.relative_to(root)
    except ValueError as exc:
        raise VisualBuildError(f"{field} points outside the output directory: {value}") from exc
    return value, resolved


def collect_formal_visuals(manifest: dict[str, Any]) -> list[dict[str, Any]]:
    visuals = manifest.get("visuals")
    if not isinstance(visuals, dict):
        return []
    items = visuals.get("items")
    if not isinstance(items, list):
        return []
    return [
        item
        for item in items
        if isinstance(item, dict)
        and str(item.get("kind", "")).strip().lower() in FORMAL_VISUAL_KINDS
    ]


def validate_feynman_source(source_path: Path, tool: str) -> str:
    try:
        text = source_path.read_text(encoding="utf-8")
    except UnicodeDecodeError as exc:
        raise VisualBuildError(f"formal visual source is not UTF-8: {source_path}") from exc
    if SOURCE_MARKER not in text[:500]:
        raise VisualBuildError(
            f"{source_path.name} must begin with the provenance marker {SOURCE_MARKER!r}"
        )
    if "\\documentclass" not in text or "{standalone}" not in text:
        raise VisualBuildError(
            f"{source_path.name} must be a self-contained standalone LaTeX figure"
        )
    for pattern, label in DANGEROUS_SOURCE_PATTERNS.items():
        if re.search(pattern, text):
            raise VisualBuildError(
                f"{source_path.name} contains disallowed TeX command {label}; "
                "formal figure sources must be self-contained"
            )
    packages: set[str] = set()
    for raw in USEPACKAGE_RE.findall(text):
        packages.update(part.strip() for part in raw.split(",") if part.strip())
    unsupported = sorted(packages - ALLOWED_PACKAGES)
    if unsupported:
        raise VisualBuildError(
            f"{source_path.name} uses packages outside the formal-visual allowlist: "
            + ", ".join(unsupported)
        )
    if tool == "tikz-feynman":
        if "tikz-feynman" not in packages:
            raise VisualBuildError(f"{source_path.name} does not load tikz-feynman")
        if "\\feynmandiagram" not in text and "\\begin{feynman}" not in text:
            raise VisualBuildError(
                f"{source_path.name} has no tikz-feynman diagram environment or command"
            )
    elif tool == "feynmp-auto":
        if "feynmp-auto" not in packages:
            raise VisualBuildError(f"{source_path.name} does not load feynmp-auto")
        if "\\begin{fmffile}" not in text or "\\begin{fmfgraph" not in text:
            raise VisualBuildError(
                f"{source_path.name} has no feynmp-auto fmffile/fmfgraph environment"
            )
    else:
        raise VisualBuildError(f"unsupported Feynman tool: {tool}")
    return text


def choose_command(tool: str, tex_name: str) -> tuple[list[str], str]:
    latexmk = shutil.which("latexmk")
    if not latexmk:
        raise VisualBuildError("latexmk is required to render formal visual sources")
    common = ["-interaction=nonstopmode", "-halt-on-error", "-file-line-error"]
    if tool == "tikz-feynman":
        if not shutil.which("lualatex"):
            raise VisualBuildError("lualatex is required for reliable tikz-feynman layout")
        return [latexmk, "-lualatex", *common, tex_name], "lualatex"
    if tool == "feynmp-auto":
        if not shutil.which("pdflatex"):
            raise VisualBuildError("pdflatex is required for feynmp-auto")
        if not shutil.which("mpost"):
            raise VisualBuildError("mpost is required for feynmp-auto")
        return [latexmk, "-pdf", "-shell-escape", *common, tex_name], "pdflatex+mpost"
    raise VisualBuildError(f"unsupported source tool: {tool}")


def inspect_pdf(path: Path) -> None:
    if not path.exists() or path.stat().st_size < 1000:
        raise VisualBuildError(f"formal visual renderer produced an empty or implausible PDF: {path}")
    try:
        from pypdf import PdfReader

        reader = PdfReader(str(path))
        if len(reader.pages) != 1:
            raise VisualBuildError(
                f"formal explanatory visual must render to exactly one page, got {len(reader.pages)}"
            )
        page = reader.pages[0]
        width = float(page.mediabox.width)
        height = float(page.mediabox.height)
        if width < 40 or height < 25:
            raise VisualBuildError(
                f"formal visual page is implausibly small ({width:.1f} x {height:.1f} pt)"
            )
    except ImportError:
        pass


def render_item(output_dir: Path, item: dict[str, Any], keep_temp: bool) -> dict[str, Any]:
    visual_id = str(item.get("visual_id", "")).strip()
    tool = str(item.get("source_tool", "")).strip().lower()
    if not visual_id:
        raise VisualBuildError("formal visual item is missing visual_id")
    if tool not in FEYNMAN_TOOLS:
        raise VisualBuildError(
            f"{visual_id}: source_tool must be tikz-feynman or feynmp-auto"
        )
    source_rel, source_path = safe_output_path(
        output_dir, item.get("source_path"), field=f"{visual_id}.source_path"
    )
    rendered_rel, rendered_path = safe_output_path(
        output_dir, item.get("rendered_path"), field=f"{visual_id}.rendered_path"
    )
    expected_root = (output_dir / "assets/figures/explanatory").resolve()
    for label, path in (("source_path", source_path), ("rendered_path", rendered_path)):
        try:
            path.relative_to(expected_root)
        except ValueError as exc:
            raise VisualBuildError(
                f"{visual_id}.{label} must be under assets/figures/explanatory/"
            ) from exc
    if source_path.suffix.lower() != ".tex":
        raise VisualBuildError(f"{visual_id}: formal Feynman source must be a .tex file")
    if rendered_path.suffix.lower() not in ALLOWED_RENDERED_SUFFIXES:
        raise VisualBuildError(
            f"{visual_id}: final Feynman artifact must be vector PDF, not {rendered_path.suffix}"
        )
    if not source_path.exists():
        raise VisualBuildError(f"{visual_id}: missing retained source file {source_rel}")
    validate_feynman_source(source_path, tool)

    temp_parent = output_dir / ".formal-visual-build"
    temp_parent.mkdir(parents=True, exist_ok=True)
    temp_dir_obj = tempfile.TemporaryDirectory(prefix=f"{visual_id}-", dir=str(temp_parent))
    temp_dir = Path(temp_dir_obj.name)
    try:
        copied_source = temp_dir / source_path.name
        shutil.copy2(source_path, copied_source)
        command, engine = choose_command(tool, copied_source.name)
        completed = subprocess.run(
            command,
            cwd=str(temp_dir),
            text=True,
            stdout=subprocess.PIPE,
            stderr=subprocess.STDOUT,
            check=False,
            timeout=180,
        )
        output_tail = "\n".join((completed.stdout or "").splitlines()[-120:])
        if completed.returncode != 0:
            raise VisualBuildError(
                f"{visual_id}: {tool} build failed\n{output_tail[-5000:]}"
            )
        built_pdf = temp_dir / f"{copied_source.stem}.pdf"
        inspect_pdf(built_pdf)
        rendered_path.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(built_pdf, rendered_path)
        return {
            "visual_id": visual_id,
            "topic_id": str(item.get("topic_id", "")).strip(),
            "kind": "feynman-diagram",
            "source_tool": tool,
            "engine": engine,
            "source_path": source_rel,
            "rendered_path": rendered_rel,
            "source_sha256": sha256_file(source_path),
            "rendered_sha256": sha256_file(rendered_path),
            "rendered_bytes": rendered_path.stat().st_size,
            "status": "built",
            "command": command,
            "command_output_tail": output_tail,
        }
    finally:
        if keep_temp:
            temp_dir_obj.cleanup = lambda: None  # type: ignore[method-assign]
        else:
            temp_dir_obj.cleanup()
            try:
                temp_parent.rmdir()
            except OSError:
                pass


def write_report(output_dir: Path, status: str, items: list[dict[str, Any]], issues: list[str]) -> Path:
    report_path = output_dir / "visual-build-report.json"
    payload = {
        "schema_version": "1.0",
        "skill_version": SKILL_VERSION,
        "generated_at": now_iso(),
        "status": status,
        "items": items,
        "issues": issues,
    }
    report_path.write_text(
        json.dumps(payload, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
    )
    return report_path


def parse_args(argv: Optional[Sequence[str]] = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser()
    parser.add_argument("output_dir", type=Path)
    parser.add_argument("--keep-temp", action="store_true")
    return parser.parse_args(argv)


def main(argv: Optional[Sequence[str]] = None) -> int:
    args = parse_args(argv)
    output_dir = args.output_dir.resolve()
    if not output_dir.is_dir():
        print(f"ERROR: output directory does not exist: {output_dir}", file=sys.stderr)
        return 2
    manifest_path = output_dir / "workflow-manifest.json"
    if not manifest_path.exists():
        print("No workflow-manifest.json; skipping formal visual build.")
        return 0
    try:
        manifest = read_json(manifest_path)
        if not isinstance(manifest, dict):
            raise VisualBuildError("workflow-manifest.json must contain an object")
        items = collect_formal_visuals(manifest)
        results: list[dict[str, Any]] = []
        for item in items:
            results.append(render_item(output_dir, item, args.keep_temp))
        report_path = write_report(output_dir, "passed", results, [])
        print(f"Formal visual build passed: {report_path}")
        return 0
    except (VisualBuildError, subprocess.TimeoutExpired) as exc:
        report_path = write_report(output_dir, "failed", [], [str(exc)])
        print(f"ERROR: {exc}", file=sys.stderr)
        print(f"Formal visual report: {report_path}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
