#!/usr/bin/env python3
"""Internal stage-1/2/3/4/5/6 engine for multimodal-discussion-records.

The implementation is intentionally local-first and conservative. It inventories
all files, builds a discussion-oriented source model, then extracts anchored
content blocks and preliminary discussion objects without running untrusted code
or calling remote ASR/OCR/VLM services.
"""
from __future__ import annotations

import argparse
import csv
import datetime as _dt
import hashlib
import json
import mimetypes
import os
import re
import shutil
import subprocess
import sys
import tarfile
import zipfile
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Dict, Iterable, Iterator, List, Optional, Tuple

from mdr_core.handoff import generate_handoff_bundle
from mdr_core.policy import MINIMAL_FALLBACK_POLICY, expected_outputs_for, load_policy, repo_root

SCHEMA_VERSION = "mdr-single-doc-v2"
TEXT_EXTS = {".txt", ".log", ".rst", ".json", ".jsonl", ".yaml", ".yml", ".csv", ".tsv"}
MD_EXTS = {".md", ".markdown"}
TEX_EXTS = {".tex", ".bib", ".sty", ".cls"}
CODE_EXTS = {".py", ".sh", ".bash", ".zsh", ".js", ".ts", ".java", ".c", ".cc", ".cpp", ".h", ".hpp", ".jl", ".m", ".r", ".rs", ".go", ".ipynb"}
DATA_EXTS = {".csv", ".tsv", ".json", ".jsonl", ".xlsx", ".xls", ".parquet", ".pkl", ".npy", ".npz"}
IMAGE_EXTS = {".png", ".jpg", ".jpeg", ".webp", ".tif", ".tiff", ".bmp", ".gif", ".heic"}
AUDIO_EXTS = {".mp3", ".wav", ".m4a", ".aac", ".flac", ".ogg", ".opus"}
VIDEO_EXTS = {".mp4", ".mov", ".mkv", ".webm", ".avi", ".m4v"}
SLIDE_EXTS = {".ppt", ".pptx", ".key", ".odp"}
ARCHIVE_EXTS = {".zip", ".tar", ".tgz", ".tar.gz", ".tar.bz2", ".tbz2"}
EXEC_EXTS = {".sh", ".bash", ".zsh", ".exe", ".dmg", ".pkg", ".app", ".bat", ".ps1", ".ipynb"}

QUESTION_RE = re.compile(r"(\?|？|为什么|如何|怎么|是否|是不是|能不能|what|why|how|whether|can we|should we)", re.I)
ACTION_RE = re.compile(r"(todo|to do|action|next step|后续|下一步|需要|请|负责|deadline|due|完成|检查|验证|实现|计算)", re.I)
DECISION_RE = re.compile(r"(decide|decided|decision|agree|agreed|结论|决定|确定|同意|采用|不采用|拒绝|rejected)", re.I)
OBJECTION_RE = re.compile(r"(but|however|objection|concern|doubt|problem|但是|不过|问题是|担心|不对|矛盾|反例)", re.I)
EQUATION_RE = re.compile(r"(\\begin\{equation\}|\\\[|\$\$|=|\\frac|\\int|\\sum|\\partial|\bEq\.?|方程|公式)")
FIGURE_RE = re.compile(r"(figure|fig\.|图|diagram|whiteboard|screenshot|板书)", re.I)
PLACEHOLDER_RE = re.compile(r"(MDR-AUGMENT|\{\{|TODO:\s*(carry out|fill|replace|write|add|complete|draft|insert))", re.I)
DOMAIN_PROFILES = ["general", "physics", "math", "code", "data", "literature", "project", "design", "policy", "medical", "legal", "finance"]
DISCUSSION_ORIGINS = ["in-discussion", "pre-read", "post-discussion", "organizer-added", "unknown"]

CMD_STAGE = {
    "inventory": "01-inventory",
    "extract": "02-extraction",
    "validate-stage12": "12-validation",
    "semantic-distill": "03-semantic-distill",
    "semantic-gate": "03-semantic-gate",
    "build-ledgers": "03-ledgers",
    "verify-domain": "04-verification",
    "validate-stage34": "34-validation",
    "diagram-plan": "04-visual-plan",
    "diagram-build": "04-visual-build",
    "prepare-note": "05-authoring-packet",
    "build-deliverables": "05-authoring-packet",
    "composition-gate": "05-composition-gate",
    "handoff": "05-llm-handoff",
    "quality-gate": "06-quality-gate",
    "render-final": "06-render",
    "validate-all": "06-policy-validation",
    "run-all": "00-pipeline",
}


def workflow_manifest_path(work_dir: Path) -> Path:
    return work_dir / "workflow-manifest.json"


def update_workflow_manifest(work_dir: Path, command: str, exit_code: int, outputs: Optional[List[Path]] = None, notes: str = "") -> None:
    try:
        work_dir.mkdir(parents=True, exist_ok=True)
        path = workflow_manifest_path(work_dir)
        policy = load_policy(work_dir)
        now = utc_now()
        if path.exists():
            manifest = json.loads(path.read_text(encoding="utf-8"))
        else:
            manifest = {"schema_version": SCHEMA_VERSION, "created_at_utc": now, "policy_version": policy.get("policy_version", "unknown"), "work_dir": str(work_dir), "events": []}
        manifest["updated_at_utc"] = now
        manifest["policy_version"] = policy.get("policy_version", manifest.get("policy_version", "unknown"))
        manifest.setdefault("events", []).append({
            "time_utc": now,
            "stage": CMD_STAGE.get(command, command),
            "command": command,
            "status": "passed" if exit_code == 0 else "failed",
            "exit_code": int(exit_code),
            "outputs": [str(x) for x in (outputs or expected_outputs_for(command, work_dir, policy))],
            "notes": notes,
        })
        path.write_text(json.dumps(manifest, ensure_ascii=False, indent=2), encoding="utf-8")
    except Exception as e:
        print(f"WARN: could not update workflow manifest: {e}", file=sys.stderr)


def utc_now() -> str:
    return _dt.datetime.now(_dt.timezone.utc).isoformat()


def sha256_file(path: Path, max_bytes: Optional[int] = None) -> Optional[str]:
    try:
        h = hashlib.sha256()
        read = 0
        with path.open("rb") as f:
            while True:
                chunk = f.read(1024 * 1024)
                if not chunk:
                    break
                h.update(chunk)
                read += len(chunk)
                if max_bytes and read >= max_bytes:
                    break
        return h.hexdigest()
    except OSError:
        return None


def classify_kind(path: Path) -> str:
    s = path.name.lower()
    ext = path.suffix.lower()
    if s.endswith(".tar.gz") or s.endswith(".tar.bz2"):
        ext = ".tar.gz" if s.endswith(".tar.gz") else ".tar.bz2"
    if ext in AUDIO_EXTS:
        return "audio"
    if ext in VIDEO_EXTS:
        return "video"
    if ext in IMAGE_EXTS:
        return "image"
    if ext == ".pdf":
        return "pdf"
    if ext in SLIDE_EXTS:
        return "slide"
    if ext in MD_EXTS:
        return "markdown"
    if ext in TEX_EXTS:
        return "latex"
    if ext in CODE_EXTS:
        return "notebook" if ext == ".ipynb" else "code"
    if ext in DATA_EXTS:
        return "data"
    if ext in TEXT_EXTS:
        return "text"
    if ext in ARCHIVE_EXTS:
        return "archive"
    return "unknown"


def infer_role(path: Path, kind: str) -> str:
    name = path.name.lower()
    if kind in {"code", "notebook"}:
        return "code"
    if kind == "data":
        return "data"
    if any(w in name for w in ["transcript", "ocr", "extracted", "rendered", "frame", "derived"]):
        return "derived"
    if any(w in name for w in ["paper", "arxiv", "reference", "ref", "manual", "doc", "spec"]):
        return "reference"
    if any(w in name for w in ["draft", "scratch", "notes", "whiteboard", "meeting", "discussion", "chat", "record"]):
        return "discussion"
    if kind in {"audio", "video", "image", "markdown", "text", "pdf", "slide"}:
        return "discussion"
    return "unknown"


def read_policy(kind: str, safety: str) -> str:
    if safety == "executable-risk":
        return "metadata-only" if kind not in {"code", "notebook"} else "extract-first"
    if kind in {"text", "markdown", "latex", "code", "data"}:
        return "read-directly"
    if kind in {"audio", "video", "image", "pdf", "slide", "notebook"}:
        return "extract-first"
    if kind == "archive":
        return "extract-first"
    return "metadata-only"


def anchor_types(kind: str) -> List[str]:
    return {
        "audio": ["timestamps"],
        "video": ["timestamps", "frames"],
        "image": ["regions"],
        "pdf": ["pages"],
        "slide": ["pages"],
        "text": ["lines"],
        "markdown": ["lines"],
        "latex": ["lines"],
        "code": ["code-lines"],
        "notebook": ["cells", "code-lines"],
        "data": ["records", "columns"],
        "archive": ["members"],
    }.get(kind, ["none"])


def iter_files(input_roots: List[Path]) -> Iterator[Path]:
    for root in input_roots:
        if root.is_file():
            yield root
        elif root.is_dir():
            for p in sorted(root.rglob("*")):
                if p.is_file() and not any(part.startswith(".") and part not in {"."} for part in p.parts):
                    yield p


def safe_expand_archives(paths: List[Path], out_dir: Path) -> List[Path]:
    out_dir.mkdir(parents=True, exist_ok=True)
    children: List[Path] = []
    for p in paths:
        kind = classify_kind(p)
        if kind != "archive":
            continue
        target = out_dir / (p.stem.replace(".", "_") + "_expanded")
        target.mkdir(parents=True, exist_ok=True)
        try:
            if zipfile.is_zipfile(p):
                with zipfile.ZipFile(p) as z:
                    for info in z.infolist():
                        dest = (target / info.filename).resolve()
                        if not str(dest).startswith(str(target.resolve())):
                            continue
                        z.extract(info, target)
            elif tarfile.is_tarfile(p):
                with tarfile.open(p) as t:
                    for m in t.getmembers():
                        dest = (target / m.name).resolve()
                        if not str(dest).startswith(str(target.resolve())):
                            continue
                        t.extract(m, target)
            children.extend([x for x in target.rglob("*") if x.is_file()])
        except Exception:
            continue
    return children


def make_inventory(args: argparse.Namespace) -> int:
    input_roots = [Path(x).expanduser().resolve() for x in args.input]
    work_dir = Path(args.work_dir).expanduser().resolve()
    inv_dir = work_dir / "inventory"
    inv_dir.mkdir(parents=True, exist_ok=True)
    files = list(iter_files(input_roots))
    expanded_children: List[Path] = []
    if args.expand_archives:
        expanded_children = safe_expand_archives(files, work_dir / "derived" / "expanded-archives")
        files.extend(expanded_children)
    seen_hash: Dict[str, str] = {}
    sources: List[Dict[str, Any]] = []
    for idx, p in enumerate(sorted(set(files)), 1):
        sid = f"S{idx:04d}"
        kind = classify_kind(p)
        mime, _ = mimetypes.guess_type(str(p))
        stat = None
        try:
            stat = p.stat()
        except OSError:
            pass
        digest = sha256_file(p) if stat and stat.st_size <= args.hash_limit_mb * 1024 * 1024 else sha256_file(p, max_bytes=args.hash_limit_mb * 1024 * 1024)
        safety = "executable-risk" if p.suffix.lower() in EXEC_EXTS else "untrusted-passive"
        status = "usable"
        duplicate_of = None
        if digest and digest in seen_hash:
            status = "duplicate"
            duplicate_of = seen_hash[digest]
        elif digest:
            seen_hash[digest] = sid
        if not stat:
            status = "unreadable"
        source = {
            "source_id": sid,
            "path": str(p),
            "original_name": p.name,
            "kind": kind,
            "mime_type": mime,
            "size_bytes": stat.st_size if stat else None,
            "sha256": digest,
            "status": status,
            "role": infer_role(p, kind) if getattr(args, "default_role", "auto") == "auto" else args.default_role,
            "discussion_origin": getattr(args, "default_origin", "unknown"),
            "read_policy": read_policy(kind, safety),
            "safety": safety,
            "parent_source_id": None,
            "duplicate_of": duplicate_of,
            "anchors_available": anchor_types(kind),
            "coverage": {"inventoried": True, "extracted": False, "reviewed": False},
            "confidence": {"provenance": "medium" if digest else "low", "readability": "medium" if status == "usable" else "low"},
            "notes": "archive-expanded child" if p in expanded_children else "",
        }
        sources.append(source)
    payload = {
        "schema_version": SCHEMA_VERSION,
        "created_at_utc": utc_now(),
        "slug": args.slug,
        "domain_profile": args.domain_profile,
        "input_roots": [str(x) for x in input_roots],
        "sources": sources,
    }
    (inv_dir / "materials-inventory.json").write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")
    write_inventory_csv(inv_dir / "materials-inventory.csv", sources)
    write_inventory_md(inv_dir / "materials-inventory.txt", payload)
    graph = {"nodes": [{"source_id": s["source_id"], "path": s["path"], "role": s["role"], "status": s["status"]} for s in sources], "edges": []}
    for s in sources:
        if s.get("duplicate_of"):
            graph["edges"].append({"from": s["source_id"], "to": s["duplicate_of"], "relation": "duplicate_of"})
        if s.get("parent_source_id"):
            graph["edges"].append({"from": s["parent_source_id"], "to": s["source_id"], "relation": "parent_of"})
    (inv_dir / "source-graph.json").write_text(json.dumps(graph, ensure_ascii=False, indent=2), encoding="utf-8")
    write_inventory_worklist(inv_dir / "review-worklist.txt", sources)
    print(f"Wrote inventory for {len(sources)} sources to {inv_dir}")
    return 0


def write_inventory_csv(path: Path, sources: List[Dict[str, Any]]) -> None:
    cols = ["source_id", "path", "kind", "status", "role", "discussion_origin", "read_policy", "safety", "duplicate_of", "size_bytes", "sha256"]
    with path.open("w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=cols)
        w.writeheader()
        for s in sources:
            w.writerow({c: s.get(c) for c in cols})


def write_inventory_md(path: Path, payload: Dict[str, Any]) -> None:
    lines = ["# Materials inventory", "", f"Slug: `{payload['slug']}`", f"Domain profile: `{payload['domain_profile']}`", "", "| source_id | kind | status | role | origin | policy | path |", "|---|---|---|---|---|---|---|"]
    for s in payload["sources"]:
        lines.append(f"| {s['source_id']} | {s['kind']} | {s['status']} | {s['role']} | {s['discussion_origin']} | {s['read_policy']} | `{s['path']}` |")
    path.write_text("\n".join(lines) + "\n", encoding="utf-8")


def write_inventory_worklist(path: Path, sources: List[Dict[str, Any]]) -> None:
    items = []
    for s in sources:
        reasons = []
        if s["status"] != "usable":
            reasons.append(f"status={s['status']}")
        if s["role"] == "unknown":
            reasons.append("role needs human classification")
        if s["discussion_origin"] == "unknown":
            reasons.append("discussion_origin needs classification")
        if s["safety"] == "executable-risk":
            reasons.append("static inspection only; do not execute")
        if reasons:
            items.append(f"- `{s['source_id']}` `{s['path']}`: " + "; ".join(reasons))
    path.write_text("# Inventory review worklist\n\n" + ("\n".join(items) if items else "No blocking inventory review items.\n"), encoding="utf-8")


def load_inventory(work_dir: Path) -> Dict[str, Any]:
    path = work_dir / "inventory" / "materials-inventory.json"
    if not path.exists():
        raise FileNotFoundError(f"missing inventory: {path}")
    return json.loads(path.read_text(encoding="utf-8"))


def run_cmd(args: List[str], timeout: int = 30, cwd: Optional[Path] = None) -> Tuple[int, str, str]:
    try:
        p = subprocess.run(args, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True, timeout=timeout, cwd=str(cwd) if cwd else None)
        return p.returncode, p.stdout, p.stderr
    except Exception as e:
        return 127, "", str(e)


def tool_available(name: str) -> bool:
    return shutil.which(name) is not None


def extract(args: argparse.Namespace) -> int:
    work_dir = Path(args.work_dir).expanduser().resolve()
    inv = load_inventory(work_dir)
    out_dir = work_dir / "extracted"
    (out_dir / "extracted-text").mkdir(parents=True, exist_ok=True)
    (out_dir / "local-asr").mkdir(parents=True, exist_ok=True)
    (out_dir / "local-ocr").mkdir(parents=True, exist_ok=True)
    (out_dir / "media-ledger").mkdir(parents=True, exist_ok=True)
    blocks_path = out_dir / "content-blocks.jsonl"
    objects_path = out_dir / "discussion-objects.jsonl"
    manifest_results: List[Dict[str, Any]] = []
    blocks: List[Dict[str, Any]] = []
    objects: List[Dict[str, Any]] = []
    block_counter = 1
    object_counter = 1
    for src in inv["sources"]:
        if src["status"] in {"duplicate", "irrelevant", "unsafe", "unreadable", "deferred"}:
            manifest_results.append({"source_id": src["source_id"], "status": "skipped", "blocks": 0, "objects": 0, "notes": f"inventory status={src['status']}"})
            continue
        p = Path(src["path"])
        before_b, before_o = len(blocks), len(objects)
        try:
            new_blocks = extract_source(src, p, out_dir, args)
            for b in new_blocks:
                b["block_id"] = f"B{block_counter:06d}"
                block_counter += 1
                blocks.append(b)
                for obj in detect_objects(b):
                    obj["object_id"] = f"O{object_counter:06d}"
                    object_counter += 1
                    objects.append(obj)
            status = "extracted" if len(blocks) > before_b else "metadata-only"
            notes = ""
        except Exception as e:
            status = "failed"
            notes = str(e)
        manifest_results.append({"source_id": src["source_id"], "status": status, "blocks": len(blocks) - before_b, "objects": len(objects) - before_o, "notes": notes})
    with blocks_path.open("w", encoding="utf-8") as f:
        for b in blocks:
            f.write(json.dumps(b, ensure_ascii=False) + "\n")
    with objects_path.open("w", encoding="utf-8") as f:
        for o in objects:
            f.write(json.dumps(o, ensure_ascii=False) + "\n")
    manifest = {
        "schema_version": SCHEMA_VERSION,
        "created_at_utc": utc_now(),
        "tools": {
            "pdftotext": tool_available("pdftotext"),
            "pdfinfo": tool_available("pdfinfo"),
            "ffprobe": tool_available("ffprobe"),
            "tesseract": tool_available("tesseract"),
            "asr_engine": args.asr_engine,
            "ocr_engine": args.ocr_engine,
            "formula_ocr_engine": args.formula_ocr_engine,
            "remote_services_called": False,
        },
        "source_results": manifest_results,
    }
    (out_dir / "extraction-manifest.json").write_text(json.dumps(manifest, ensure_ascii=False, indent=2), encoding="utf-8")
    write_extraction_worklist(out_dir / "extraction-review-worklist.txt", manifest, blocks, objects)
    print(f"Wrote {len(blocks)} content blocks and {len(objects)} preliminary objects to {out_dir}")
    return 0


def base_block(src: Dict[str, Any], anchor_type: str, anchor_value: str, modality: str, layer: str, text: str, quality: str = "medium", status: str = "extracted", flags: Optional[List[str]] = None) -> Dict[str, Any]:
    return {
        "block_id": "",
        "source_id": src["source_id"],
        "anchor": {"type": anchor_type, "value": anchor_value},
        "modality": modality,
        "layer": layer,
        "text": text.strip(),
        "quality": quality,
        "status": status,
        "review_flags": flags or [],
        "source_role": src.get("role", "unknown"),
        "discussion_origin": src.get("discussion_origin", "unknown"),
    }


def extract_source(src: Dict[str, Any], p: Path, out_dir: Path, args: argparse.Namespace) -> List[Dict[str, Any]]:
    kind = src["kind"]
    if kind in {"text", "markdown", "latex", "code"}:
        return extract_textlike(src, p, "code" if kind == "code" else "text")
    if kind == "notebook":
        return extract_notebook(src, p)
    if kind == "data":
        return extract_data(src, p)
    if kind == "pdf":
        return extract_pdf(src, p, out_dir)
    if kind in {"audio", "video"}:
        return extract_media(src, p, out_dir, args)
    if kind == "image":
        return extract_image_metadata(src, p, args)
    if kind == "slide":
        return [base_block(src, "metadata", "file", "slide", "metadata", f"Slide file requires conversion or host parser: {p.name}", "low", "needs-review", ["slide-conversion-needed"])]
    return [base_block(src, "metadata", "file", kind, "metadata", f"No direct extractor for {kind}: {p.name}", "low", "needs-review", ["unsupported-kind"])]


def read_text_lossy(p: Path, max_chars: int = 2_000_000) -> str:
    data = p.read_bytes()[:max_chars]
    for enc in ["utf-8", "utf-16", "latin-1"]:
        try:
            return data.decode(enc)
        except UnicodeDecodeError:
            pass
    return data.decode("utf-8", errors="replace")


def chunk_lines(lines: List[str], chunk_size: int = 40) -> Iterator[Tuple[int, int, str]]:
    for i in range(0, len(lines), chunk_size):
        chunk = lines[i:i + chunk_size]
        yield i + 1, i + len(chunk), "".join(chunk)


def extract_textlike(src: Dict[str, Any], p: Path, modality: str) -> List[Dict[str, Any]]:
    text = read_text_lossy(p)
    lines = text.splitlines(keepends=True)
    blocks = []
    anchor = "code-lines" if modality == "code" else "lines"
    for start, end, chunk in chunk_lines(lines):
        if chunk.strip():
            flags = []
            if src.get("safety") == "executable-risk":
                flags.append("static-inspection-only")
            blocks.append(base_block(src, anchor, f"L{start}-L{end}", modality, "extracted-text", chunk, "high", "extracted", flags))
    return blocks or [base_block(src, anchor, "empty", modality, "extracted-text", "No text extracted.", "low", "needs-review", ["empty-text"])]


def extract_notebook(src: Dict[str, Any], p: Path) -> List[Dict[str, Any]]:
    try:
        nb = json.loads(read_text_lossy(p))
    except Exception as e:
        return [base_block(src, "metadata", "file", "code", "notebook", f"Could not parse notebook: {e}", "low", "failed", ["notebook-parse-failed"])]
    blocks = []
    for idx, cell in enumerate(nb.get("cells", []), 1):
        source = cell.get("source", "")
        if isinstance(source, list):
            source = "".join(source)
        ctype = cell.get("cell_type", "unknown")
        if source.strip():
            flags = ["static-inspection-only"] if ctype == "code" else []
            blocks.append(base_block(src, "cells", f"cell {idx} ({ctype})", "code" if ctype == "code" else "text", "notebook-cell", source, "high", "extracted", flags))
    return blocks


def extract_data(src: Dict[str, Any], p: Path) -> List[Dict[str, Any]]:
    ext = p.suffix.lower()
    if ext in {".csv", ".tsv"}:
        delim = "\t" if ext == ".tsv" else ","
        rows = []
        try:
            with p.open("r", encoding="utf-8", errors="replace", newline="") as f:
                reader = csv.reader(f, delimiter=delim)
                for i, row in enumerate(reader):
                    rows.append(row)
                    if i >= 20:
                        break
            text = "Preview rows 1-20:\n" + "\n".join([delim.join(r) for r in rows])
            return [base_block(src, "records", "rows 1-20", "data", "table-preview", text, "medium", "extracted")]
        except Exception as e:
            return [base_block(src, "metadata", "file", "data", "table-preview", f"Could not preview table: {e}", "low", "failed", ["data-preview-failed"])]
    if ext in {".json", ".jsonl"}:
        return extract_textlike(src, p, "data")[:5]
    return [base_block(src, "metadata", "file", "data", "metadata", f"Data file requires specialized parser or sampling: {p.name}", "low", "needs-review", ["data-sampling-needed"])]


def extract_pdf(src: Dict[str, Any], p: Path, out_dir: Path) -> List[Dict[str, Any]]:
    txt_path = out_dir / "extracted-text" / f"{src['source_id']}.txt"
    if tool_available("pdftotext"):
        code, stdout, stderr = run_cmd(["pdftotext", "-layout", str(p), str(txt_path)], timeout=120)
        if code == 0 and txt_path.exists():
            text = txt_path.read_text(encoding="utf-8", errors="replace")
            return [base_block(src, "pages", f"extracted-text chunk {i}", "pdf", "pdf-text", chunk, "medium", "extracted") for i, (_, _, chunk) in enumerate(chunk_lines(text.splitlines(keepends=True), 60), 1) if chunk.strip()]
    try:
        import pypdf  # type: ignore
        reader = pypdf.PdfReader(str(p))
        blocks = []
        for i, page in enumerate(reader.pages, 1):
            text = page.extract_text() or ""
            if text.strip():
                blocks.append(base_block(src, "pages", f"p.{i}", "pdf", "pdf-text", text[:12000], "medium", "extracted"))
            else:
                blocks.append(base_block(src, "pages", f"p.{i}", "pdf", "pdf-text", "No text extracted from this page.", "low", "needs-review", ["pdf-page-ocr-needed"] ))
        return blocks
    except Exception as e:
        return [base_block(src, "metadata", "file", "pdf", "metadata", f"PDF text extraction unavailable: {e}", "low", "needs-review", ["pdf-extraction-needed"])]


def extract_media(src: Dict[str, Any], p: Path, out_dir: Path, args: argparse.Namespace) -> List[Dict[str, Any]]:
    blocks = extract_media_metadata(src, p, out_dir)
    if src["kind"] in {"audio", "video"} and getattr(args, "asr_engine", "off") not in {"off", "none"}:
        blocks.extend(extract_audio_transcript(src, p, out_dir, args))
    return blocks


def append_jsonl(path: Path, rows: List[Dict[str, Any]]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("a", encoding="utf-8") as f:
        for row in rows:
            f.write(json.dumps(row, ensure_ascii=False) + "\n")


def next_asr_index(path: Path) -> int:
    if not path.exists():
        return 1
    count = 0
    with path.open("r", encoding="utf-8", errors="replace") as f:
        for line in f:
            if line.strip():
                count += 1
    return count + 1


def rewrite_asr_manifest(asr_dir: Path) -> None:
    segments_path = asr_dir / "asr-segments.jsonl"
    worklist_path = asr_dir / "asr-worklist.md"
    segment_count = next_asr_index(segments_path) - 1
    work_items: List[str] = []
    if worklist_path.exists():
        for line in worklist_path.read_text(encoding="utf-8", errors="replace").splitlines():
            if line.startswith("- ") and line != "- none":
                work_items.append(line)
    manifest = {
        "stage": "local-asr",
        "generated_at": utc_now(),
        "segments": segment_count,
        "worklist": work_items,
        "remote_services_called": False,
        "format": "lecture-notes-compatible",
    }
    (asr_dir / "asr-manifest.json").write_text(json.dumps(manifest, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    if not worklist_path.exists():
        worklist_path.write_text("# ASR worklist\n\n- none\n", encoding="utf-8")


def append_asr_work_item(asr_dir: Path, item: str) -> None:
    asr_dir.mkdir(parents=True, exist_ok=True)
    worklist_path = asr_dir / "asr-worklist.md"
    if not worklist_path.exists():
        worklist_path.write_text("# ASR worklist\n\n", encoding="utf-8")
    with worklist_path.open("a", encoding="utf-8") as f:
        f.write(item.rstrip() + "\n")
    rewrite_asr_manifest(asr_dir)


def get_faster_whisper_model(args: argparse.Namespace):
    model_name = getattr(args, "asr_model_size", None) or os.environ.get("MDR_WHISPER_MODEL", "base")
    device = getattr(args, "asr_device", None) or os.environ.get("MDR_WHISPER_DEVICE", "auto")
    compute_type = getattr(args, "asr_compute_type", None) or os.environ.get("MDR_WHISPER_COMPUTE_TYPE", "int8")
    if device == "auto":
        device = "cpu"
    cache_key = (model_name, device, compute_type)
    cached = getattr(args, "_mdr_asr_model_cache", None)
    if cached and cached.get("key") == cache_key:
        return cached["model"], model_name, device, compute_type
    from faster_whisper import WhisperModel  # type: ignore
    model = WhisperModel(model_name, device=device, compute_type=compute_type)
    setattr(args, "_mdr_asr_model_cache", {"key": cache_key, "model": model})
    return model, model_name, device, compute_type


def extract_audio_transcript(src: Dict[str, Any], p: Path, out_dir: Path, args: argparse.Namespace) -> List[Dict[str, Any]]:
    """Run local ASR using the multimodal-lecture-notes output contract.

    The discussion skill consumes the returned MDR content blocks, while the
    files in extracted/local-asr mirror lecture-notes artifacts for reuse:
    asr-segments.jsonl, asr-content-blocks.jsonl, asr-manifest.json, and
    asr-worklist.md.
    """
    asr_engine = getattr(args, "asr_engine", "off")
    if asr_engine in {"auto", "whisper"}:
        asr_engine = "faster-whisper"
    asr_dir = out_dir / "local-asr"
    asr_dir.mkdir(parents=True, exist_ok=True)
    if asr_engine != "faster-whisper":
        append_asr_work_item(asr_dir, f"- {src.get('source_id')}: ASR not run; unsupported engine={asr_engine}. path={p}")
        return [base_block(src, "timestamps", "asr", src["kind"], "asr-transcript", f"Unsupported ASR engine: {asr_engine}", "low", "failed", ["asr-engine-unsupported"])]
    try:
        model, model_name, device, compute_type = get_faster_whisper_model(args)
    except Exception as e:
        append_asr_work_item(asr_dir, f"- {src.get('source_id')}: ASR not run; install faster-whisper or configure local ASR. path={p}; error={e}")
        return [base_block(src, "timestamps", "asr", src["kind"], "asr-transcript", f"faster-whisper is unavailable: {e}", "low", "failed", ["asr-missing"])]

    json_path = asr_dir / f"{src['source_id']}.transcript.json"
    txt_path = asr_dir / f"{src['source_id']}.transcript.txt"
    segments_jsonl = asr_dir / "asr-segments.jsonl"
    blocks_jsonl = asr_dir / "asr-content-blocks.jsonl"
    try:
        lang = getattr(args, "asr_language", "") or None
        vad_filter = bool(getattr(args, "asr_vad_filter", True))
        segments_iter, info = model.transcribe(str(p), language=lang, vad_filter=vad_filter)
        segments: List[Dict[str, Any]] = []
        text_lines = []
        rows: List[Dict[str, Any]] = []
        next_id = next_asr_index(segments_jsonl)
        for seg in segments_iter:
            text = (seg.text or "").strip()
            row = {"start": float(seg.start), "end": float(seg.end), "text": text}
            segments.append(row)
            text_lines.append(f"[{row['start']:.2f}-{row['end']:.2f}] {text}")
            rows.append({
                "segment_id": f"ASR-{next_id:06d}",
                "source_id": src.get("source_id"),
                "start_sec": float(seg.start),
                "end_sec": float(seg.end),
                "text": text,
                "engine": "faster-whisper",
                "confidence": "medium",
                "status": "transcribed",
                "needs_review": False,
                "notes": "",
            })
            next_id += 1
        payload = {
            "engine": "faster-whisper",
            "model": model_name,
            "device": device,
            "compute_type": compute_type,
            "language": getattr(info, "language", None),
            "language_probability": getattr(info, "language_probability", None),
            "duration": getattr(info, "duration", None),
            "segments": segments,
        }
        json_path.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")
        txt_path.write_text("\n".join(text_lines) + ("\n" if text_lines else ""), encoding="utf-8")
        append_jsonl(segments_jsonl, rows)
        blocks = []
        for i in range(0, len(segments), 20):
            chunk = segments[i:i + 20]
            if not chunk:
                continue
            text = "\n".join(f"[{s['start']:.2f}-{s['end']:.2f}] {s['text']}" for s in chunk)
            anchor = f"{chunk[0]['start']:.2f}-{chunk[-1]['end']:.2f}"
            blocks.append(base_block(src, "timestamps", anchor, src["kind"], "asr-transcript", text, "medium", "extracted", ["asr-needs-review"]))
        asr_block_rows = []
        for idx, b in enumerate(blocks, 1):
            asr_block_rows.append({
                "block_id": f"ASRBLK-{src.get('source_id')}-{idx:04d}",
                "source_id": src.get("source_id"),
                "source_path": str(p),
                "kind": src.get("kind", "audio"),
                "modality": "audio",
                "block_type": "asr-transcript",
                "anchor": b.get("anchor", {}),
                "text": b.get("text", ""),
                "text_preview": " ".join(str(b.get("text", "")).split())[:600],
                "confidence": "medium",
                "needs_review": True,
                "notes": "faster-whisper",
            })
        append_jsonl(blocks_jsonl, asr_block_rows)
        rewrite_asr_manifest(asr_dir)
        return blocks or [base_block(src, "timestamps", "asr", src["kind"], "asr-transcript", "ASR produced no speech segments.", "low", "needs-review", ["asr-empty"])]
    except Exception as e:
        append_asr_work_item(asr_dir, f"- {src.get('source_id')}: faster-whisper failed: {e}")
        return [base_block(src, "timestamps", "asr", src["kind"], "asr-transcript", f"ASR failed: {e}", "low", "failed", ["asr-failed"])]


def extract_media_metadata(src: Dict[str, Any], p: Path, out_dir: Path) -> List[Dict[str, Any]]:
    if tool_available("ffprobe"):
        code, stdout, stderr = run_cmd(["ffprobe", "-v", "error", "-show_format", "-show_streams", "-of", "json", str(p)], timeout=60)
        if code == 0:
            (out_dir / "media-ledger" / f"{src['source_id']}.ffprobe.json").write_text(stdout, encoding="utf-8")
            return [base_block(src, "timestamps", "metadata", src["kind"], "media-metadata", stdout[:12000], "medium", "metadata-only", ["asr-needed" if src["kind"] == "audio" else "asr-or-frame-review-needed"])]
    return [base_block(src, "timestamps", "metadata", src["kind"], "media-metadata", f"Media metadata only; ffprobe unavailable for {p.name}", "low", "needs-review", ["ffprobe-missing", "asr-needed"])]


def extract_image_metadata(src: Dict[str, Any], p: Path, args: argparse.Namespace) -> List[Dict[str, Any]]:
    meta = {"name": p.name, "size_bytes": p.stat().st_size if p.exists() else None}
    try:
        from PIL import Image  # type: ignore
        with Image.open(p) as im:
            meta.update({"width": im.width, "height": im.height, "mode": im.mode, "format": im.format})
    except Exception as e:
        meta["image_probe_error"] = str(e)
    blocks = [base_block(src, "regions", "whole-image", "image", "image-metadata", json.dumps(meta, ensure_ascii=False), "medium", "metadata-only", ["visual-review-needed"])]
    if args.ocr_engine != "off" and tool_available("tesseract"):
        code, stdout, stderr = run_cmd(["tesseract", str(p), "stdout", "-l", "eng"], timeout=120)
        if code == 0 and stdout.strip():
            blocks.append(base_block(src, "regions", "whole-image OCR", "image", "ocr", stdout, "low", "needs-review", ["ocr-needs-review", "formula-check-needed"] ))
    return blocks


def detect_objects(block: Dict[str, Any]) -> List[Dict[str, Any]]:
    text = block.get("text", "")
    if not text.strip():
        return []
    candidates = []
    snippets = [s.strip() for s in re.split(r"(?<=[。！？!?\n])", text) if s.strip()]
    for snip in snippets[:40]:
        otype = None
        status = "unknown"
        confidence = "medium"
        if QUESTION_RE.search(snip):
            otype, status = "question", "open"
        elif ACTION_RE.search(snip):
            otype, status = "action", "proposed"
        elif DECISION_RE.search(snip):
            otype, status = "decision", "decided"
        elif OBJECTION_RE.search(snip):
            otype, status = "objection", "proposed"
        elif EQUATION_RE.search(snip) and len(snip) < 1000:
            otype, status, confidence = "equation", "needs-review", "low"
        elif FIGURE_RE.search(snip):
            otype, status = "figure", "needs-review"
        if otype:
            candidates.append({
                "object_id": "",
                "object_type": otype,
                "text": snip[:1200],
                "source_ids": [block["source_id"]],
                "block_ids": [block["block_id"]],
                "anchors": [block["anchor"]],
                "status_hint": status,
                "confidence": confidence,
            })
    return candidates


def write_extraction_worklist(path: Path, manifest: Dict[str, Any], blocks: List[Dict[str, Any]], objects: List[Dict[str, Any]]) -> None:
    lines = ["# Extraction review worklist", ""]
    for r in manifest["source_results"]:
        if r["status"] in {"failed", "needs-review", "metadata-only"} or r["blocks"] == 0:
            lines.append(f"- `{r['source_id']}`: status={r['status']}; blocks={r['blocks']}; notes={r['notes']}")
    for b in blocks:
        if b.get("review_flags"):
            lines.append(f"- `{b['block_id']}` from `{b['source_id']}` {b['anchor']['value']}: flags={', '.join(b['review_flags'])}")
    if len(lines) == 2:
        lines.append("No extraction review items detected.")
    path.write_text("\n".join(lines) + "\n", encoding="utf-8")



def read_jsonl(path: Path) -> List[Dict[str, Any]]:
    if not path.exists():
        return []
    rows: List[Dict[str, Any]] = []
    with path.open("r", encoding="utf-8") as f:
        for line in f:
            line = line.strip()
            if line:
                try:
                    rows.append(json.loads(line))
                except json.JSONDecodeError:
                    continue
    return rows


def compact_title(text: str, fallback: str) -> str:
    t = re.sub(r"\s+", " ", text).strip()
    t = re.sub(r"^[#\-\*\d\.\)\s]+", "", t)
    if not t:
        return fallback
    if len(t) > 80:
        t = t[:77].rstrip() + "..."
    return t



# ---------------------------------------------------------------------------
# Semantic distillation: high-recall extraction is audit input, not the note.
# This layer compresses noisy ASR/OCR objects into a small curated topic map.
# ---------------------------------------------------------------------------

FILLER_FRAGMENTS = {
    "但是", "不过", "然后", "下一步", "怎么去", "怎么的", "是不是", "为什么我们",
    "这个", "那个", "只不过是", "但是这个", "但是后面", "去确定你对吧",
}
DOMAIN_TERMS_RE = re.compile(
    r"(lambda|λ|\\lambda|eff|有效|trace|迹|能量|动量|能动|stress|tensor|运动方程|方程|eom|equation|变分|variation|计算|推导|验证|文献|搜索|AI|diagram|图|费曼|feynman|propagator|vertex)",
    re.I,
)
UNCERTAIN_TERM_RE = re.compile(r"(Away|IceM|Instagram|Equage|PiG|小阳|阿姨弟|法院教|浪达\s*EFF|N3\s*方程|很冷适)", re.I)
SYMBOL_HEAVY_RE = re.compile(r"^[\W_0-9a-zA-Z\s=+\-*/^|\\.,;:()\[\]{}<>]+$")
TIMESTAMP_PREFIX_RE = re.compile(r"^\[[0-9:.\-\s]+\]\s*")

SEMANTIC_CATEGORY_ORDER = [
    "lambda-effective", "trace-stress", "equation-of-motion", "standard-form",
    "calculation-check", "formal-visuals", "ai-search", "general-review",
]
SEMANTIC_CATEGORY_TITLES = {
    "lambda-effective": "λ_eff / effective term 是如何写出的？",
    "trace-stress": "能量动量张量的 trace 项如何进入方程？",
    "equation-of-motion": "运动方程的变分与形式是否保持一致？",
    "standard-form": "结果应改写成哪一种标准方程形式？",
    "calculation-check": "哪些计算步骤需要复核或补全？",
    "formal-visuals": "哪些图示或费曼图需要重画为 LaTeX 原生源码？",
    "ai-search": "AI / 联网检索如何辅助文献探索和核验？",
    "general-review": "需要人工确认的主线问题",
}


def strip_fragment_noise(text: str) -> str:
    t = TIMESTAMP_PREFIX_RE.sub("", re.sub(r"\s+", " ", str(text or ""))).strip()
    t = re.sub(r"^[#\-*•\d\.\)\s]+", "", t).strip()
    return t


def char_signal_count(text: str) -> int:
    return len(re.findall(r"[A-Za-z0-9\u4e00-\u9fff]", text or ""))


def noise_reason_for_object(obj: Dict[str, Any]) -> str:
    raw = str(obj.get("text", ""))
    t = strip_fragment_noise(raw)
    if not t:
        return "empty-after-cleaning"
    if t in FILLER_FRAGMENTS:
        return "isolated-filler-fragment"
    if char_signal_count(t) < 5 and not DOMAIN_TERMS_RE.search(t):
        return "too-short-without-domain-signal"
    if SYMBOL_HEAVY_RE.match(t) and not DOMAIN_TERMS_RE.search(t):
        return "symbol-heavy-ocr-asr-fragment"
    if obj.get("object_type") == "equation" and obj.get("confidence") == "low" and not DOMAIN_TERMS_RE.search(t):
        return "low-confidence-equation-no-domain-context"
    if len(t) <= 12 and re.match(r"^(但是|然后|怎么|为什么|是不是|只不过|下一步)", t) and not DOMAIN_TERMS_RE.search(t):
        return "conversation-marker-not-topic"
    if len(re.findall(r"[=|¢—_]{1,}", t)) >= 2 and not DOMAIN_TERMS_RE.search(t):
        return "garbled-formula-ocr"
    return ""


def semantic_category_for_text(text: str) -> str:
    low = str(text or "").lower()
    if re.search(r"(lambda|λ|\\lambda|浪达|eff|effective|有效)", low, re.I):
        return "lambda-effective"
    if re.search(r"(trace|迹|能量|动量|能动|stress|tensor)", low, re.I):
        return "trace-stress"
    if re.search(r"(运动方程|equation of motion|eom|变分|variation|实际运动方程)", low, re.I):
        return "equation-of-motion"
    if re.search(r"(方程的形式|写成.*形式|standard|einstein|instanton|instagram|n3|标准)", low, re.I):
        return "standard-form"
    if re.search(r"(计算|推导|验证|check|derive|calculation)", low, re.I):
        return "calculation-check"
    if re.search(r"(费曼|feynman|propagator|vertex|diagram|图|造图|板书|figure)", low, re.I):
        return "formal-visuals"
    if re.search(r"(\bAI\b|人工智能|搜索|文献|arxiv|平台|联网|LLM|检索)", text or "", re.I):
        return "ai-search"
    return "general-review"


def evidence_strength_for_group(source_ids: List[str], object_count: int) -> str:
    if len(source_ids) >= 2 and object_count >= 4:
        return "strong"
    if object_count >= 2:
        return "medium"
    return "weak"


def curate_topics_from_objects(objects: List[Dict[str, Any]], max_main_topics: int = 8) -> Tuple[List[Dict[str, Any]], List[Dict[str, Any]], List[Dict[str, Any]]]:
    buckets: Dict[str, List[Dict[str, Any]]] = {k: [] for k in SEMANTIC_CATEGORY_ORDER}
    noise: List[Dict[str, Any]] = []
    term_review: List[Dict[str, Any]] = []
    for obj in objects:
        text = obj.get("text", "")
        reason = noise_reason_for_object(obj)
        if UNCERTAIN_TERM_RE.search(str(text)):
            term_review.append({
                "object_id": obj.get("object_id"),
                "raw_text": strip_fragment_noise(str(text)),
                "reason": "uncertain ASR/OCR term; keep out of titles/search queries until confirmed",
                "source_ids": obj.get("source_ids", []),
                "block_ids": obj.get("block_ids", []),
            })
        if reason:
            row = dict(obj)
            row["noise_reason"] = reason
            noise.append(row)
            continue
        category = semantic_category_for_text(text)
        buckets.setdefault(category, []).append(obj)

    topics: List[Dict[str, Any]] = []
    tidn = 1
    for category in SEMANTIC_CATEGORY_ORDER:
        group = buckets.get(category, [])
        if not group:
            continue
        # Prefer anchored questions/formal/domain objects, then longer snippets.
        group = sorted(group, key=lambda o: (
            0 if o.get("object_type") == "question" else 1,
            0 if DOMAIN_TERMS_RE.search(str(o.get("text", ""))) else 1,
            -len(str(o.get("text", ""))),
        ))
        if tidn > max_main_topics:
            for obj in group:
                row = dict(obj)
                row["discard_reason"] = "main-topic-limit; retained in audit objects/noise pool"
                noise.append(row)
            continue
        type_counts: Dict[str, int] = {}
        for o in group:
            type_counts[o.get("object_type", "unknown")] = type_counts.get(o.get("object_type", "unknown"), 0) + 1
        source_ids = sorted({sid for o in group for sid in o.get("source_ids", [])})
        block_ids = sorted({bid for o in group for bid in o.get("block_ids", [])})
        object_ids = [o.get("object_id", "") for o in group if o.get("object_id")]
        status = topic_status(type_counts, group)
        if status == "unknown" and (type_counts.get("equation") or type_counts.get("figure")):
            status = "needs-review"
        summary_bits = [strip_fragment_noise(o.get("text", "")) for o in group[:4] if strip_fragment_noise(o.get("text", ""))]
        topics.append({
            "topic_id": f"T{tidn:03d}",
            "canonical_title": SEMANTIC_CATEGORY_TITLES.get(category, f"Topic {tidn}"),
            "semantic_category": category,
            "summary": " / ".join(summary_bits)[:520] or SEMANTIC_CATEGORY_TITLES.get(category, f"Topic {tidn}"),
            "status": status if status != "unknown" else "needs-review",
            "source_ids": source_ids,
            "block_ids": block_ids,
            "object_ids": object_ids,
            "evidence_strength": evidence_strength_for_group(source_ids, len(group)),
            "needs_completion": status in {"open", "partially-resolved", "needs-evidence", "blocked", "needs-review", "unknown"} or bool(type_counts.get("action")),
            "needs_companion": False,
            "object_type_counts": type_counts,
            "notes": "Curated by semantic distillation; raw ASR/OCR fragments remain in audit/noise outputs, not in the main note.",
        })
        tidn += 1
    return topics, noise, term_review


def write_jsonl(path: Path, rows: Iterable[Dict[str, Any]]) -> None:
    with path.open("w", encoding="utf-8") as f:
        for row in rows:
            f.write(json.dumps(row, ensure_ascii=False) + "\n")


def tex_escape(text: Any) -> str:
    s = str(text if text is not None else "")
    repl = {
        "\\": r"\textbackslash{}", "&": r"\&", "%": r"\%", "$": r"\$", "#": r"\#",
        "_": r"\_", "{": r"\{", "}": r"\}", "~": r"\textasciitilde{}", "^": r"\textasciicircum{}",
    }
    return "".join(repl.get(ch, ch) for ch in s)


def write_semantic_outline_tex(path: Path, topics: List[Dict[str, Any]], noise_count: int, term_review: List[Dict[str, Any]]) -> None:
    lines = [
        r"\section*{Semantic distillation outline}",
        r"This file is an audit artifact. Only curated topics may enter the main note.",
        r"\begin{itemize}[leftmargin=*]",
        rf"\item Curated main topics: {len(topics)}",
        rf"\item Noise / demoted fragments: {noise_count}",
        rf"\item Uncertain terms requiring review: {len(term_review)}",
    ]
    for t in topics:
        lines.append(rf"\item \textbf{{{tex_escape(t.get('topic_id'))}}}: {tex_escape(t.get('canonical_title'))} ({tex_escape(t.get('status'))}, evidence {tex_escape(t.get('evidence_strength'))}).")
    lines.append(r"\end{itemize}")
    path.write_text("\n".join(lines) + "\n", encoding="utf-8")


def write_term_review_tex(path: Path, term_review: List[Dict[str, Any]]) -> None:
    lines = [r"\section*{Uncertain ASR/OCR terms}", r"These terms are evidence-review items; they must not become topic titles, equation names, or search queries until confirmed.", r"\begin{itemize}[leftmargin=*]"]
    if term_review:
        for row in term_review[:80]:
            lines.append(rf"\item \texttt{{{tex_escape(row.get('object_id'))}}}: {tex_escape(row.get('raw_text'))} -- {tex_escape(row.get('reason'))}.")
    else:
        lines.append(r"\item No uncertain term candidate detected.")
    lines.append(r"\end{itemize}")
    path.write_text("\n".join(lines) + "\n", encoding="utf-8")


def semantic_report(topics: List[Dict[str, Any]], noise: List[Dict[str, Any]], raw_count: int, max_main_topics: int, max_aug_tasks: int) -> Dict[str, Any]:
    errors: List[str] = []
    warnings: List[str] = []
    if raw_count and not topics:
        errors.append("no curated topic survived semantic distillation; do not build a final note")
    if len(topics) > max_main_topics:
        errors.append(f"too many curated topics: {len(topics)} > {max_main_topics}")
    noisy_titles = [t.get("topic_id", "") for t in topics if noise_reason_for_object({"text": t.get("canonical_title", ""), "object_type": "topic-title", "confidence": "high"})]
    if noisy_titles:
        errors.append("curated topic title failed readability gate: " + ", ".join(noisy_titles))
    aug_forecast = sum(1 for t in topics if t.get("needs_completion"))
    if aug_forecast > max_aug_tasks:
        errors.append(f"too many high-value augmentation tasks forecast: {aug_forecast} > {max_aug_tasks}")
    if raw_count and len(noise) / max(raw_count, 1) > 0.7:
        warnings.append(f"high demotion ratio: {len(noise)}/{raw_count}; inspect ASR/OCR quality and term-review before trusting details")
    if len(topics) > 12:
        warnings.append("topic count is above ordinary discussion-note range; consider --long-session only when intentional")
    return {
        "schema_version": SCHEMA_VERSION,
        "created_at_utc": utc_now(),
        "passed": not errors,
        "raw_object_count": raw_count,
        "curated_topic_count": len(topics),
        "noise_or_demoted_count": len(noise),
        "augmentation_task_forecast": aug_forecast,
        "max_main_topics": max_main_topics,
        "max_augmentation_tasks": max_aug_tasks,
        "errors": errors,
        "warnings": warnings,
    }


def semantic_distill(args: argparse.Namespace) -> int:
    work_dir = Path(args.work_dir).expanduser().resolve()
    out_dir = work_dir / "semantic"
    out_dir.mkdir(parents=True, exist_ok=True)
    policy = load_policy(work_dir)
    sp = policy.get("semantic_policy", {})
    max_main_topics = int(getattr(args, "max_main_topics", 0) or sp.get("default_max_main_topics", 8))
    max_aug_tasks = int(sp.get("max_augmentation_tasks", 12))
    objects = read_jsonl(work_dir / "extracted" / "discussion-objects.jsonl")
    topics, noise, term_review = curate_topics_from_objects(objects, max_main_topics=max_main_topics)
    payload = {
        "schema_version": SCHEMA_VERSION,
        "created_at_utc": utc_now(),
        "max_main_topics": max_main_topics,
        "topics": topics,
        "notes": "Curated topics are the only allowed source for the final note. Raw objects stay in audit outputs.",
    }
    report = semantic_report(topics, noise, len(objects), max_main_topics, max_aug_tasks)
    (out_dir / "curated-topics.json").write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")
    (out_dir / "semantic-quality-report.json").write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
    write_jsonl(out_dir / "noise-pool.jsonl", noise)
    write_jsonl(out_dir / "discarded-fragments.jsonl", noise)
    write_jsonl(out_dir / "term-review.jsonl", term_review)
    write_semantic_outline_tex(out_dir / "clean-outline.tex", topics, len(noise), term_review)
    write_term_review_tex(out_dir / "term-review.tex", term_review)
    write_semantic_repair_request(out_dir / "semantic-repair-request.txt", report)
    print(f"Wrote semantic distillation: {len(topics)} curated topic(s), {len(noise)} demoted fragment(s) to {out_dir}")
    return 0


def write_semantic_repair_request(path: Path, report: Dict[str, Any]) -> None:
    lines = ["Semantic distillation repair request", "", f"Passed: {report.get('passed')}", "", "Errors:"]
    lines += [f"- {e}" for e in report.get("errors", [])] or ["- none"]
    lines += ["", "Warnings:"]
    lines += [f"- {w}" for w in report.get("warnings", [])] or ["- none"]
    lines += ["", "Repair guidance:", "- Improve ASR/OCR or provide a glossary/sidecar metadata when many fragments are demoted.", "- Confirm uncertain terms before using them as titles, equations, or search queries.", "- Keep only 5-8 main discussion topics by default; raw fragments belong to audit/noise outputs."]
    path.write_text("\n".join(lines) + "\n", encoding="utf-8")


def semantic_gate(args: argparse.Namespace) -> int:
    work_dir = Path(args.work_dir).expanduser().resolve()
    report_path = work_dir / "semantic" / "semantic-quality-report.json"
    if not report_path.exists():
        print(f"Semantic gate failed: missing {report_path}")
        return 1
    report = json.loads(report_path.read_text(encoding="utf-8"))
    passed = bool(report.get("passed")) and (not getattr(args, "strict", False) or not report.get("warnings"))
    if passed:
        print(f"Semantic gate passed: {report_path}")
        return 0
    print(f"Semantic gate failed: {report_path}")
    for e in report.get("errors", [])[:40]:
        print("ERROR:", e)
    if getattr(args, "strict", False):
        for w in report.get("warnings", [])[:40]:
            print("WARN:", w)
    return 1


def load_curated_topics(work_dir: Path) -> List[Dict[str, Any]]:
    p = work_dir / "semantic" / "curated-topics.json"
    if not p.exists():
        return []
    try:
        return json.loads(p.read_text(encoding="utf-8")).get("topics", [])
    except Exception:
        return []


def normalize_status_for_question(status_hint: str, nearby_types: Dict[str, int]) -> str:
    if status_hint in {"open", "needs-review", "rejected", "deferred", "blocked", "unknown"}:
        return status_hint
    if nearby_types.get("decision", 0) > 0:
        return "partially-answered"
    if nearby_types.get("claim", 0) > 0:
        return "needs-evidence"
    return "open"


def topic_status(type_counts: Dict[str, int], objects: List[Dict[str, Any]]) -> str:
    hints = {o.get("status_hint", "unknown") for o in objects}
    if "blocked" in hints:
        return "blocked"
    if "rejected" in hints:
        return "rejected"
    if "deferred" in hints:
        return "deferred"
    if type_counts.get("question", 0) and not type_counts.get("decision", 0):
        return "open"
    if type_counts.get("question", 0) and type_counts.get("decision", 0):
        return "partially-resolved"
    if type_counts.get("decision", 0) and not type_counts.get("question", 0):
        return "resolved"
    if type_counts.get("objection", 0):
        return "needs-evidence"
    if type_counts.get("equation", 0) or type_counts.get("figure", 0):
        return "needs-review"
    return "unknown"


def group_objects_into_topics(objects: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
    # Conservative default: one seed topic per explicit question/action/decision cluster.
    # Heuristic grouping by first strong keyword keeps the script local-first while
    # leaving room for human refinement in topic-review-worklist.txt.
    buckets: Dict[str, List[Dict[str, Any]]] = {}
    for o in objects:
        text = o.get("text", "")
        low = text.lower()
        words = re.findall(r"[a-zA-Z_][a-zA-Z0-9_]{2,}|[\u4e00-\u9fff]{2,}", low)
        stop = {"the", "and", "for", "that", "this", "with", "from", "why", "how", "what", "是否", "为什么", "如何", "怎么", "需要", "这个", "那个"}
        key = next((w for w in words if w not in stop), None)
        if not key:
            key = o.get("object_type", "misc")
        buckets.setdefault(key, []).append(o)
    topics: List[Dict[str, Any]] = []
    for i, (key, group) in enumerate(sorted(buckets.items(), key=lambda kv: (-len(kv[1]), kv[0])), 1):
        type_counts: Dict[str, int] = {}
        for o in group:
            type_counts[o.get("object_type", "unknown")] = type_counts.get(o.get("object_type", "unknown"), 0) + 1
        seed = next((o for o in group if o.get("object_type") == "question"), group[0])
        source_ids = sorted({sid for o in group for sid in o.get("source_ids", [])})
        block_ids = sorted({bid for o in group for bid in o.get("block_ids", [])})
        object_ids = [o.get("object_id", "") for o in group if o.get("object_id")]
        status = topic_status(type_counts, group)
        evidence_strength = "strong" if len(source_ids) >= 2 and len(group) >= 3 else "medium" if len(group) >= 2 else "weak"
        needs_companion = status in {"open", "partially-resolved", "needs-evidence", "blocked", "needs-review"} or bool(type_counts.get("action"))
        topics.append({
            "topic_id": f"T{i:03d}",
            "canonical_title": compact_title(seed.get("text", ""), f"Topic {i}"),
            "summary": compact_title(seed.get("text", ""), "No summary available"),
            "status": status,
            "source_ids": source_ids,
            "block_ids": block_ids,
            "object_ids": object_ids,
            "evidence_strength": evidence_strength,
            "needs_completion": needs_companion,
            "needs_companion": needs_companion,
            "object_type_counts": type_counts,
            "notes": "Auto-grouped by conservative lexical heuristic; review before final writing."
        })
    return topics


def build_question_ledger(objects: List[Dict[str, Any]], topics: List[Dict[str, Any]], max_questions: int = 12) -> List[Dict[str, Any]]:
    """Build a compact question ledger from curated topics only.

    Raw ASR/OCR questions that were demoted by semantic distillation do not enter
    the final question ledger; they remain in extracted/discussion-objects.jsonl
    and semantic/noise-pool.jsonl.
    """
    obj_to_topic = {oid: t["topic_id"] for t in topics for oid in t.get("object_ids", [])}
    topic_counts = {t["topic_id"]: t.get("object_type_counts", {}) for t in topics}
    questions: List[Dict[str, Any]] = []
    qn = 1
    candidate_questions = []
    for o in objects:
        if o.get("object_type") != "question":
            continue
        oid = o.get("object_id", "")
        tid = obj_to_topic.get(oid)
        if not tid:
            continue
        if noise_reason_for_object(o):
            continue
        score = 0
        txt = str(o.get("text", ""))
        if DOMAIN_TERMS_RE.search(txt):
            score += 3
        if o.get("confidence") == "medium":
            score += 1
        score += min(3, len(txt) // 40)
        candidate_questions.append((score, o, tid))
    candidate_questions.sort(key=lambda row: (-row[0], row[2], row[1].get("object_id", "")))
    for _, o, tid in candidate_questions[:max_questions]:
        qstatus = normalize_status_for_question(o.get("status_hint", "unknown"), topic_counts.get(tid, {}))
        priority = "high" if qstatus in {"open", "blocked"} else "medium" if qstatus in {"partially-answered", "needs-evidence", "needs-review"} else "low"
        questions.append({
            "question_id": f"Q{qn:03d}",
            "question_type": "explicit",
            "text": compact_title(strip_fragment_noise(o.get("text", "")), f"Question {qn}"),
            "source_question_text": o.get("text", ""),
            "topic_id": tid,
            "status": qstatus,
            "source_ids": o.get("source_ids", []),
            "block_ids": o.get("block_ids", []),
            "object_ids": [o.get("object_id", "")],
            "why_it_matters": "Anchored question retained after semantic distillation.",
            "answer_pointer": [],
            "completion_priority": priority,
            "companion_priority": priority,
        })
        qn += 1
    # At most one implicit question per curated topic without an explicit question.
    topics_with_q = {q["topic_id"] for q in questions}
    for t in topics:
        tid = t.get("topic_id", "T000")
        if tid in topics_with_q or qn > max_questions:
            continue
        topic_objects = [o for o in objects if o.get("object_id") in set(t.get("object_ids", []))]
        seed = next((o for o in topic_objects if o.get("object_type") in {"objection", "action", "equation", "figure"} and not noise_reason_for_object(o)), None)
        if not seed:
            continue
        stem = "What must be verified or completed for this curated topic?"
        questions.append({
            "question_id": f"Q{qn:03d}",
            "question_type": "implicit",
            "text": f"{stem} Evidence: {compact_title(strip_fragment_noise(seed.get('text', '')), 'fragment')}",
            "source_question_text": seed.get("text", ""),
            "topic_id": tid,
            "status": "open",
            "source_ids": seed.get("source_ids", []),
            "block_ids": seed.get("block_ids", []),
            "object_ids": [seed.get("object_id", "")],
            "why_it_matters": "Inferred narrowly from a curated topic that lacks a clean explicit question.",
            "answer_pointer": [],
            "completion_priority": "medium",
            "companion_priority": "medium",
        })
        topics_with_q.add(tid)
        qn += 1
    return questions


def write_topic_map_md(path: Path, topics: List[Dict[str, Any]]) -> None:
    lines = ["# Topic map", "", "| topic_id | title | status | evidence | needs completion | sources |", "|---|---|---|---|---|---|"]
    for t in topics:
        lines.append(f"| {t['topic_id']} | {t['canonical_title']} | {t['status']} | {t['evidence_strength']} | {t.get('needs_completion', t.get('needs_companion'))} | {', '.join(t['source_ids'])} |")
    path.write_text("\n".join(lines) + "\n", encoding="utf-8")


def write_question_ledger_md(path: Path, questions: List[Dict[str, Any]]) -> None:
    lines = ["# Question ledger", "", "| question_id | type | question | topic | status | priority | sources |", "|---|---|---|---|---|---|---|"]
    for q in questions:
        lines.append(f"| {q['question_id']} | {q['question_type']} | {q['text']} | {q['topic_id']} | {q['status']} | {q.get('completion_priority', q.get('companion_priority'))} | {', '.join(q['source_ids'])} |")
    path.write_text("\n".join(lines) + "\n", encoding="utf-8")


def build_ledgers(args: argparse.Namespace) -> int:
    work_dir = Path(args.work_dir).expanduser().resolve()
    out_dir = work_dir / "aligned"
    out_dir.mkdir(parents=True, exist_ok=True)
    policy = load_policy(work_dir)
    sp = policy.get("semantic_policy", {})
    max_questions = int(sp.get("max_main_questions", 12))
    objects = read_jsonl(work_dir / "extracted" / "discussion-objects.jsonl")
    if not objects:
        print("No extracted discussion objects found. Run extract first or add discussion-objects.jsonl.")
    curated_path = work_dir / "semantic" / "curated-topics.json"
    if curated_path.exists():
        topics = load_curated_topics(work_dir)
    else:
        # Developer/debug fallback only; normal run-all always performs semantic-distill first.
        topics = group_objects_into_topics(objects)
    questions = build_question_ledger(objects, topics, max_questions=max_questions)
    topic_payload = {"schema_version": SCHEMA_VERSION, "created_at_utc": utc_now(), "topics": topics}
    q_payload = {"schema_version": SCHEMA_VERSION, "created_at_utc": utc_now(), "questions": questions}
    (out_dir / "topic-map.json").write_text(json.dumps(topic_payload, ensure_ascii=False, indent=2), encoding="utf-8")
    (out_dir / "question-ledger.json").write_text(json.dumps(q_payload, ensure_ascii=False, indent=2), encoding="utf-8")
    write_topic_map_md(out_dir / "topic-map.txt", topics)
    write_question_ledger_md(out_dir / "question-ledger.txt", questions)
    write_status_ledgers(out_dir, topics, objects)
    write_action_ledger(out_dir / "action-ledger.txt", objects, topics)
    write_topic_review_worklist(out_dir / "topic-review-worklist.txt", topics, questions)
    print(f"Wrote {len(topics)} topics and {len(questions)} questions to {out_dir}")
    return 0


def write_status_ledgers(out_dir: Path, topics: List[Dict[str, Any]], objects: List[Dict[str, Any]]) -> None:
    payload = {"schema_version": SCHEMA_VERSION, "created_at_utc": utc_now(), "statuses": [{"topic_id": t["topic_id"], "status": t["status"], "evidence_strength": t["evidence_strength"], "needs_completion": t.get("needs_completion", t.get("needs_companion", False))} for t in topics]}
    (out_dir / "status-ledger.json").write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")
    lines = ["# Status ledger", "", "| topic | status | evidence | needs completion | reason |", "|---|---|---|---|---|"]
    for t in topics:
        lines.append(f"| {t['topic_id']} | {t['status']} | {t['evidence_strength']} | {t.get('needs_completion', t.get('needs_companion'))} | {t.get('notes','')} |")
    (out_dir / "status-ledger.txt").write_text("\n".join(lines) + "\n", encoding="utf-8")


def write_action_ledger(path: Path, objects: List[Dict[str, Any]], topics: List[Dict[str, Any]]) -> None:
    obj_to_topic = {oid: t["topic_id"] for t in topics for oid in t.get("object_ids", [])}
    lines = ["# Action ledger", "", "| object_id | topic | action text | status | sources |", "|---|---|---|---|---|"]
    found = False
    for o in objects:
        if o.get("object_type") == "action":
            found = True
            lines.append(f"| {o.get('object_id','')} | {obj_to_topic.get(o.get('object_id',''), 'T000')} | {compact_title(o.get('text',''), 'action')} | {o.get('status_hint','unknown')} | {', '.join(o.get('source_ids', []))} |")
    if not found:
        lines.append("| — | — | No action objects extracted. | — | — |")
    path.write_text("\n".join(lines) + "\n", encoding="utf-8")


def write_topic_review_worklist(path: Path, topics: List[Dict[str, Any]], questions: List[Dict[str, Any]]) -> None:
    lines = ["# Topic review worklist", ""]
    for t in topics:
        if t["status"] in {"unknown", "needs-review", "needs-evidence", "blocked"} or t["evidence_strength"] in {"none", "weak"}:
            lines.append(f"- `{t['topic_id']}` {t['canonical_title']}: status={t['status']}; evidence={t['evidence_strength']}; review grouping, status, and completion route.")
    for q in questions:
        if q["status"] in {"unknown", "needs-review", "needs-evidence", "blocked"}:
            lines.append(f"- `{q['question_id']}` {q['text']}: status={q['status']}; verify whether this is answered, open, or blocked.")
    if len(lines) == 2:
        lines.append("No topic review items detected.")
    path.write_text("\n".join(lines) + "\n", encoding="utf-8")


PHYSICS_RE = re.compile(r"(lagrangian|hamiltonian|action|field|qft|eft|graviton|cosmology|zeta|\bzeta\b|\bphi\b|\bsigma\b|correlator|propagator|feynman|de sitter|inflation|reheating|gauge|metric|curvature|\bR\[|\\int|\\partial|\\zeta|\\phi|\\sigma)", re.I)
MATH_RE = re.compile(r"(theorem|lemma|proof|derive|derivation|equation|formula|integral|matrix|tensor|方程|公式|推导|证明|张量|积分)", re.I)
CODE_RE = re.compile(r"(script|python|notebook|cli|repo|github|package|function|class|test|代码|脚本|仓库|函数|测试)", re.I)
DATA_RE = re.compile(r"(csv|dataset|data|table|score|t-test|p-value|variance|mean|数据|表格|统计|方差|平均)", re.I)
LIT_RE = re.compile(r"(paper|arxiv|doi|section|equation number|citation|reference|inspire|文献|论文|引用|第.*节)", re.I)
LEGAL_MED_FIN_RE = re.compile(r"(legal|law|medical|diagnosis|finance|investment|法律|医疗|诊断|金融|投资)", re.I)


def infer_profiles(text: str) -> List[str]:
    profiles = []
    if PHYSICS_RE.search(text): profiles.append("physics")
    if MATH_RE.search(text): profiles.append("math")
    if CODE_RE.search(text): profiles.append("code")
    if DATA_RE.search(text): profiles.append("data")
    if LIT_RE.search(text): profiles.append("literature")
    if LEGAL_MED_FIN_RE.search(text):
        if re.search(r"legal|law|法律", text, re.I): profiles.append("legal")
        if re.search(r"medical|diagnosis|医疗|诊断", text, re.I): profiles.append("medical")
        if re.search(r"finance|investment|金融|投资", text, re.I): profiles.append("finance")
    if not profiles:
        profiles.append("general")
    return sorted(set(profiles))


def formal_kind_for_object(o: Dict[str, Any], text: str) -> Optional[str]:
    ot = o.get("object_type")
    if ot == "equation": return "equation"
    if ot == "figure": return "figure"
    if ot == "table": return "table"
    if ot == "code-ref": return "code"
    if ot == "data-ref": return "dataset"
    if LIT_RE.search(text): return "citation"
    if CODE_RE.search(text): return "code"
    if DATA_RE.search(text): return "dataset"
    if MATH_RE.search(text) or PHYSICS_RE.search(text): return "derivation" if re.search(r"derive|推导|证明|proof", text, re.I) else "equation"
    return None


def verify_domain(args: argparse.Namespace) -> int:
    work_dir = Path(args.work_dir).expanduser().resolve()
    out_dir = work_dir / "verification"
    out_dir.mkdir(parents=True, exist_ok=True)
    topic_payload = json.loads((work_dir / "aligned" / "topic-map.json").read_text(encoding="utf-8")) if (work_dir / "aligned" / "topic-map.json").exists() else {"topics": []}
    q_payload = json.loads((work_dir / "aligned" / "question-ledger.json").read_text(encoding="utf-8")) if (work_dir / "aligned" / "question-ledger.json").exists() else {"questions": []}
    objects = read_jsonl(work_dir / "extracted" / "discussion-objects.jsonl")
    obj_by_id = {o.get("object_id", ""): o for o in objects}
    domain_topics = []
    formal_items = []
    fid = 1
    for t in topic_payload.get("topics", []):
        topic_objects = [obj_by_id[oid] for oid in t.get("object_ids", []) if oid in obj_by_id]
        text = "\n".join([t.get("canonical_title", ""), t.get("summary", "")] + [o.get("text", "") for o in topic_objects])
        profiles = infer_profiles(text)
        risk = "high" if any(p in {"medical", "legal", "finance"} for p in profiles) else "medium" if t.get("status") in {"open", "needs-evidence", "needs-review", "blocked", "partially-resolved"} else "low"
        verification_route = []
        if "literature" in profiles: verification_route.append("source-check")
        if "physics" in profiles or "math" in profiles: verification_route.append("derivation-check")
        if "code" in profiles: verification_route.append("static-code-review")
        if "data" in profiles: verification_route.append("data-reproducibility-check")
        if not verification_route: verification_route.append("record-only")
        domain_topics.append({
            "topic_id": t["topic_id"],
            "profiles": profiles,
            "risk": risk,
            "verification_route": verification_route,
            "arc_recommended": "literature" in profiles or "physics" in profiles,
            "notes": "Auto-routed by lexical/domain heuristic; human review recommended for high-risk or formal topics."
        })
        for o in topic_objects:
            kind = formal_kind_for_object(o, o.get("text", ""))
            if not kind:
                continue
            status = "needs-source" if kind == "citation" else "needs-execution" if kind in {"code", "dataset"} else "needs-derivation" if kind in {"equation", "derivation"} else "needs-human-review"
            item_risk = "high" if risk == "high" or status in {"needs-source", "needs-derivation", "needs-execution"} else "medium"
            formal_items.append({
                "formal_id": f"F{fid:03d}",
                "topic_id": t["topic_id"],
                "kind": kind,
                "content_preview": compact_title(o.get("text", ""), kind),
                "source_ids": o.get("source_ids", []),
                "block_ids": o.get("block_ids", []),
                "verification_status": status,
                "risk": item_risk,
                "notes": "Formal item extracted from discussion object; verify before final claims."
            })
            fid += 1
    report = {"schema_version": SCHEMA_VERSION, "created_at_utc": utc_now(), "topics": domain_topics, "questions_total": len(q_payload.get("questions", []))}
    formal = {"schema_version": SCHEMA_VERSION, "created_at_utc": utc_now(), "items": formal_items}
    (out_dir / "domain-profile-report.json").write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
    (out_dir / "formal-content-register.json").write_text(json.dumps(formal, ensure_ascii=False, indent=2), encoding="utf-8")
    write_domain_profile_md(out_dir / "domain-profile-report.txt", domain_topics)
    write_formal_register_md(out_dir / "formal-content-register.txt", formal_items)
    write_source_verification_worklist(out_dir / "source-verification-worklist.txt", domain_topics, formal_items)
    write_arc_routing_plan(out_dir / "arc-routing-plan.txt", domain_topics, arc_available=args.arc_available)
    write_domain_risk_ledger(out_dir / "domain-risk-ledger.txt", domain_topics, formal_items)
    print(f"Wrote domain verification report for {len(domain_topics)} topics and {len(formal_items)} formal items to {out_dir}")
    return 0


def write_domain_profile_md(path: Path, rows: List[Dict[str, Any]]) -> None:
    lines = ["# Domain profile report", "", "| topic | profiles | risk | verification route | ARC recommended |", "|---|---|---|---|---|"]
    for r in rows:
        lines.append(f"| {r['topic_id']} | {', '.join(r['profiles'])} | {r['risk']} | {', '.join(r['verification_route'])} | {r['arc_recommended']} |")
    path.write_text("\n".join(lines) + "\n", encoding="utf-8")


def write_formal_register_md(path: Path, items: List[Dict[str, Any]]) -> None:
    lines = ["# Formal content register", "", "| formal_id | topic | kind | status | risk | preview | sources |", "|---|---|---|---|---|---|---|"]
    for it in items:
        lines.append(f"| {it['formal_id']} | {it['topic_id']} | {it['kind']} | {it['verification_status']} | {it['risk']} | {it['content_preview']} | {', '.join(it['source_ids'])} |")
    if not items:
        lines.append("| — | — | — | — | — | No formal content detected. | — |")
    path.write_text("\n".join(lines) + "\n", encoding="utf-8")


def write_source_verification_worklist(path: Path, domain_topics: List[Dict[str, Any]], formal_items: List[Dict[str, Any]]) -> None:
    lines = ["# Source verification worklist", ""]
    for r in domain_topics:
        if "source-check" in r["verification_route"]:
            lines.append(f"- `{r['topic_id']}` requires literature/source verification.")
    for it in formal_items:
        if it["verification_status"] in {"needs-source", "needs-derivation", "needs-execution", "needs-human-review"}:
            lines.append(f"- `{it['formal_id']}` topic `{it['topic_id']}` kind={it['kind']} status={it['verification_status']}: {it['content_preview']}")
    if len(lines) == 2:
        lines.append("No source verification items detected.")
    path.write_text("\n".join(lines) + "\n", encoding="utf-8")


def write_arc_routing_plan(path: Path, domain_topics: List[Dict[str, Any]], arc_available: bool = False) -> None:
    lines = ["# ARC routing plan", "", f"ARC available: `{arc_available}`", ""]
    any_arc = False
    for r in domain_topics:
        if r.get("arc_recommended"):
            any_arc = True
            status = "available" if arc_available else "manual-needed"
            lines.append(f"- `{r['topic_id']}` profiles={', '.join(r['profiles'])}: ARC status `{status}`; use for paper/search/equation/citation verification when the local environment provides ARC.")
    if not any_arc:
        lines.append("No ARC-dependent topics detected.")
    path.write_text("\n".join(lines) + "\n", encoding="utf-8")


def write_domain_risk_ledger(path: Path, domain_topics: List[Dict[str, Any]], formal_items: List[Dict[str, Any]]) -> None:
    lines = ["# Domain risk ledger", ""]
    for r in domain_topics:
        if r["risk"] == "high":
            lines.append(f"- HIGH `{r['topic_id']}` profiles={', '.join(r['profiles'])}; routes={', '.join(r['verification_route'])}")
    for it in formal_items:
        if it["risk"] == "high":
            lines.append(f"- HIGH `{it['formal_id']}` topic `{it['topic_id']}` kind={it['kind']} status={it['verification_status']}: {it['content_preview']}")
    if len(lines) == 2:
        lines.append("No high-risk domain items detected.")
    path.write_text("\n".join(lines) + "\n", encoding="utf-8")



# ---------------------------------------------------------------------------
# Diagram planning/building: formal visuals stay source-traceable and LaTeX-native
# ---------------------------------------------------------------------------

FEYNMAN_CONTEXT_RE = re.compile(r"(feynman|费曼|propagator|vertex|interaction|diagram|图|散射|loop|self[- ]?energy|传播子|顶点)", re.I)
FLOW_CONTEXT_RE = re.compile(r"(pipeline|workflow|flow|architecture|流程|架构|关系图|结构图|因果|dependency|依赖)", re.I)


def load_visual_plan(work_dir: Path) -> Dict[str, Any]:
    path = work_dir / "visuals" / "diagram-plan.json"
    if path.exists():
        return json.loads(path.read_text(encoding="utf-8"))
    return {"schema_version": SCHEMA_VERSION, "created_at_utc": utc_now(), "diagrams": []}


def diagrams_for_topic(topic_id: str, payloads: Dict[str, Any]) -> List[Dict[str, Any]]:
    return [d for d in payloads.get("diagram_plan", {}).get("diagrams", []) if d.get("topic_id") == topic_id]


def detect_diagram_candidates(payloads: Dict[str, Any]) -> List[Dict[str, Any]]:
    topics, questions, objects, formal_items = topic_lookup(payloads)
    obj_by_id = {o.get("object_id", ""): o for o in objects}
    candidates: List[Dict[str, Any]] = []
    did = 1
    for t in topics:
        tid = t.get("topic_id", "T000")
        topic_objects = [obj_by_id[oid] for oid in t.get("object_ids", []) if oid in obj_by_id]
        text = "\n".join([t.get("canonical_title", ""), t.get("summary", "")] + [o.get("text", "") for o in topic_objects])
        formal_for_this = [f for f in formal_items if f.get("topic_id") == tid]
        kind = None
        reason = ""
        if FEYNMAN_CONTEXT_RE.search(text) and (PHYSICS_RE.search(text) or "feynman" in text.lower() or "费曼" in text):
            kind = "feynman"
            reason = "Physics/formal discussion mentions Feynman/propagator/vertex/diagram context."
        elif any(o.get("object_type") == "figure" for o in topic_objects) or FLOW_CONTEXT_RE.search(text):
            kind = "tikz-flow"
            reason = "Discussion mentions a figure/diagram/flow/architecture that should be redrawn as a formal source when used."
        elif formal_for_this and any(f.get("kind") in {"equation", "derivation"} for f in formal_for_this) and "physics" in infer_profiles(text):
            kind = "tikz-formal"
            reason = "Physics/formal derivation may benefit from a compact explanatory diagram."
        if not kind:
            continue
        candidates.append({
            "diagram_id": f"D{did:03d}",
            "topic_id": tid,
            "diagram_type": kind,
            "required": kind in {"feynman", "tikz-flow"},
            "build_tool": "tikz-feynman" if kind == "feynman" else "tikz",
            "status": "planned",
            "reason": reason,
            "source_ids": sorted({sid for o in topic_objects for sid in o.get("source_ids", [])}),
            "block_ids": sorted({bid for o in topic_objects for bid in o.get("block_ids", [])}),
            "context_preview": compact_title(text, "diagram context"),
            "source_tex": f"visuals/figures/D{did:03d}.tex",
            "notes": "Generated from evidence heuristics; review labels and topology against sources before final use."
        })
        did += 1
    return candidates


def write_diagram_plan_md(path: Path, diagrams: List[Dict[str, Any]]) -> None:
    lines = ["# Diagram plan", "", "| diagram | topic | type | required | tool | status | reason |", "|---|---|---|---|---|---|---|"]
    for d in diagrams:
        lines.append(f"| {d.get('diagram_id')} | {d.get('topic_id')} | {d.get('diagram_type')} | {d.get('required')} | {d.get('build_tool')} | {d.get('status')} | {d.get('reason')} |")
    if not diagrams:
        lines.append("| — | — | — | — | — | no diagram candidate detected | — |")
    path.write_text("\n".join(lines) + "\n", encoding="utf-8")


def diagram_plan(args: argparse.Namespace) -> int:
    work_dir = Path(args.work_dir).expanduser().resolve()
    out_dir = work_dir / "visuals"
    out_dir.mkdir(parents=True, exist_ok=True)
    payloads = load_stage_payloads(work_dir)
    diagrams = detect_diagram_candidates(payloads)
    payload = {"schema_version": SCHEMA_VERSION, "created_at_utc": utc_now(), "diagrams": diagrams}
    (out_dir / "diagram-plan.json").write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")
    write_diagram_plan_md(out_dir / "diagram-plan.txt", diagrams)
    print(f"Wrote diagram plan with {len(diagrams)} candidate(s) to {out_dir}")
    return 0


def feynman_input_tex(diagram: Dict[str, Any]) -> str:
    title = tex_escape(diagram.get("diagram_id", "D000"))
    return rf"""
\begin{{tikzpicture}}
\begin{{feynman}}
  \vertex (i1) at (-2, 1) {{$p_1$}};
  \vertex (i2) at (-2,-1) {{$p_2$}};
  \vertex (v)  at ( 0, 0) {{}};
  \vertex (o1) at ( 2, 1) {{$k_1$}};
  \vertex (o2) at ( 2,-1) {{$k_2$}};
  \diagram* {{
    (i1) -- [fermion] (v) -- [fermion] (o1),
    (i2) -- [fermion] (v) -- [fermion] (o2),
  }};
\end{{feynman}}
\node[align=center, text width=6cm] at (0,-1.8) {{Evidence scaffold {title}. Review topology/labels against sources.}};
\end{{tikzpicture}}
""".strip() + "\n"


def tikz_flow_input_tex(diagram: Dict[str, Any]) -> str:
    title = tex_escape(diagram.get("diagram_id", "D000"))
    return rf"""
\begin{{tikzpicture}}[node distance=1.2cm, box/.style={{draw, rounded corners, align=center, minimum width=2.2cm, minimum height=0.8cm}}, >={{Stealth}}]
  \node[box] (a) {{Question}};
  \node[box, right=of a] (b) {{Evidence}};
  \node[box, right=of b] (c) {{Reasoning}};
  \node[box, right=of c] (d) {{Status}};
  \draw[->] (a) -- (b);
  \draw[->] (b) -- (c);
  \draw[->] (c) -- (d);
  \node[align=center, text width=7cm, below=0.7cm of b] {{Evidence scaffold {title}; replace labels with source-specific content before final use.}};
\end{{tikzpicture}}
""".strip() + "\n"


def feynman_tex(diagram: Dict[str, Any], input_name: str) -> str:
    context = tex_escape(diagram.get("context_preview", "diagram context"))
    return rf"""\documentclass[tikz,border=2mm]{{standalone}}
\usepackage{{tikz-feynman}}
\begin{{document}}
\input{{{input_name}}}
% Context preview: {context}
\end{{document}}
"""


def tikz_flow_tex(diagram: Dict[str, Any], input_name: str) -> str:
    context = tex_escape(diagram.get("context_preview", "diagram context"))
    return rf"""\documentclass[tikz,border=2mm]{{standalone}}
\usetikzlibrary{{arrows.meta,positioning}}
\begin{{document}}
\input{{{input_name}}}
% Context preview: {context}
\end{{document}}
"""


def build_one_diagram_source(diagram: Dict[str, Any], figures_dir: Path) -> Path:
    figures_dir.mkdir(parents=True, exist_ok=True)
    did = diagram.get("diagram_id", "D000")
    input_path = figures_dir / f"{did}.input.tex"
    out = figures_dir / f"{did}.tex"
    if diagram.get("diagram_type") == "feynman":
        input_path.write_text(feynman_input_tex(diagram), encoding="utf-8")
        out.write_text(feynman_tex(diagram, input_path.name), encoding="utf-8")
    else:
        input_path.write_text(tikz_flow_input_tex(diagram), encoding="utf-8")
        out.write_text(tikz_flow_tex(diagram, input_path.name), encoding="utf-8")
    return out



def try_compile_tex(tex: Path, timeout: int = 120) -> Tuple[str, Optional[Path], str]:
    if tool_available("latexmk"):
        cmd = ["latexmk", "-pdf", "-interaction=nonstopmode", "-halt-on-error", tex.name]
    elif tool_available("pdflatex"):
        cmd = ["pdflatex", "-interaction=nonstopmode", "-halt-on-error", tex.name]
    else:
        return "skipped", None, "No latexmk/pdflatex available."
    code, stdout, stderr = run_cmd(cmd, cwd=tex.parent, timeout=timeout)
    pdf = tex.with_suffix(".pdf")
    if code == 0 and pdf.exists() and pdf.stat().st_size > 0:
        return "compiled", pdf, stdout + "\n" + stderr
    return "failed", pdf if pdf.exists() else None, stdout + "\n" + stderr


def diagram_build(args: argparse.Namespace) -> int:
    work_dir = Path(args.work_dir).expanduser().resolve()
    visuals = work_dir / "visuals"
    figures = visuals / "figures"
    visuals.mkdir(parents=True, exist_ok=True)
    plan = load_visual_plan(work_dir)
    diagrams = plan.get("diagrams", [])
    results: List[Dict[str, Any]] = []
    for d in diagrams:
        tex = build_one_diagram_source(d, figures)
        status = "source-built"
        pdf_path = None
        compile_log = ""
        if getattr(args, "compile", False):
            status, pdf, compile_log = try_compile_tex(tex)
            pdf_path = str(pdf.relative_to(work_dir)) if pdf else None
            (tex.with_suffix(".compile.log")).write_text(compile_log, encoding="utf-8")
        results.append({
            "diagram_id": d.get("diagram_id"),
            "topic_id": d.get("topic_id"),
            "diagram_type": d.get("diagram_type"),
            "required": d.get("required", False),
            "build_tool": d.get("build_tool"),
            "source_tex": str(tex.relative_to(work_dir)),
            "pdf": pdf_path,
            "status": status,
            "review_required": True,
            "notes": "LaTeX-native scaffold created from evidence hints; review before treating as final diagram."
        })
    report = {"schema_version": SCHEMA_VERSION, "created_at_utc": utc_now(), "compile_requested": bool(getattr(args, "compile", False)), "results": results}
    (visuals / "visual-build-report.json").write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
    write_visual_build_report_md(visuals / "visual-build-report.txt", report)
    print(f"Built {len(results)} diagram source(s) in {figures}")
    return 0


def write_visual_build_report_md(path: Path, report: Dict[str, Any]) -> None:
    lines = ["# Visual build report", "", f"Compile requested: `{report.get('compile_requested')}`", "", "| diagram | topic | type | required | status | source | pdf | review |", "|---|---|---|---|---|---|---|---|"]
    for r in report.get("results", []):
        lines.append(f"| {r.get('diagram_id')} | {r.get('topic_id')} | {r.get('diagram_type')} | {r.get('required')} | {r.get('status')} | `{r.get('source_tex')}` | {r.get('pdf') or '—'} | {r.get('review_required')} |")
    if not report.get("results"):
        lines.append("| — | — | — | — | no diagram source needed | — | — | — |")
    path.write_text("\n".join(lines) + "\n", encoding="utf-8")


# ---------------------------------------------------------------------------
# Stage 5/6: deliverable generation and final quality gate
# ---------------------------------------------------------------------------


def load_stage_payloads(work_dir: Path) -> Dict[str, Any]:
    """Load the common Stage 1--4 payloads needed by Stage 5/6."""
    payloads: Dict[str, Any] = {}
    json_files = {
        "inventory": work_dir / "inventory" / "materials-inventory.json",
        "topic_map": work_dir / "aligned" / "topic-map.json",
        "question_ledger": work_dir / "aligned" / "question-ledger.json",
        "status_ledger": work_dir / "aligned" / "status-ledger.json",
        "semantic_report": work_dir / "semantic" / "semantic-quality-report.json",
        "curated_topics": work_dir / "semantic" / "curated-topics.json",
        "domain_report": work_dir / "verification" / "domain-profile-report.json",
        "formal_register": work_dir / "verification" / "formal-content-register.json",
    }
    missing = []
    for key, path in json_files.items():
        if path.exists():
            payloads[key] = json.loads(path.read_text(encoding="utf-8"))
        else:
            missing.append(str(path))
            payloads[key] = {}
    payloads["content_blocks"] = read_jsonl(work_dir / "extracted" / "content-blocks.jsonl")
    payloads["objects"] = read_jsonl(work_dir / "extracted" / "discussion-objects.jsonl")
    diagram_plan_path = work_dir / "visuals" / "diagram-plan.json"
    diagram_build_path = work_dir / "visuals" / "visual-build-report.json"
    payloads["diagram_plan"] = json.loads(diagram_plan_path.read_text(encoding="utf-8")) if diagram_plan_path.exists() else {"diagrams": []}
    payloads["visual_build_report"] = json.loads(diagram_build_path.read_text(encoding="utf-8")) if diagram_build_path.exists() else {"results": []}
    payloads["missing_inputs"] = missing
    return payloads


def topic_lookup(payloads: Dict[str, Any]) -> Tuple[List[Dict[str, Any]], List[Dict[str, Any]], List[Dict[str, Any]], List[Dict[str, Any]]]:
    topics = payloads.get("topic_map", {}).get("topics", [])
    questions = payloads.get("question_ledger", {}).get("questions", [])
    objects = payloads.get("objects", [])
    formal_items = payloads.get("formal_register", {}).get("items", [])
    return topics, questions, objects, formal_items


def objects_for_topic(topic: Dict[str, Any], objects: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
    ids = set(topic.get("object_ids", []))
    return [o for o in objects if o.get("object_id") in ids]


def questions_for_topic(topic_id: str, questions: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
    return [q for q in questions if q.get("topic_id") == topic_id]


def formal_for_topic(topic_id: str, formal_items: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
    return [f for f in formal_items if f.get("topic_id") == topic_id]


def bullet_lines(items: Iterable[str], empty: str = "No anchored item extracted.") -> List[str]:
    vals = [x.strip() for x in items if x and x.strip()]
    if not vals:
        return [f"- {empty}"]
    return [f"- {x}" for x in vals]


def summarize_sources(topic: Dict[str, Any]) -> str:
    srcs = topic.get("source_ids") or []
    blks = topic.get("block_ids") or []
    bits = []
    if srcs:
        bits.append("sources " + ", ".join(srcs[:8]))
    if blks:
        bits.append("blocks " + ", ".join(blks[:8]))
    return "; ".join(bits) if bits else "source evidence weak / missing"



def is_open_like_status(status: str) -> bool:
    return status in {"open", "blocked", "needs-evidence", "needs-review", "partially-answered", "partially-resolved"}


def decision_objects(objects: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
    return [o for o in objects if o.get("object_type") == "decision"]


def action_objects(objects: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
    return [o for o in objects if o.get("object_type") == "action"]


def topic_needs_augmentation(topic: Dict[str, Any], qs: List[Dict[str, Any]], fis: List[Dict[str, Any]], diagrams: List[Dict[str, Any]]) -> Tuple[bool, List[str]]:
    reasons: List[str] = []
    if is_open_like_status(topic.get("status", "")) or topic.get("needs_completion", topic.get("needs_companion")):
        reasons.append("topic is unresolved or continuation-worthy")
    open_qs = [q.get("question_id", "") for q in qs if is_open_like_status(q.get("status", "")) or q.get("completion_priority", q.get("companion_priority")) in {"high", "medium"}]
    if open_qs:
        reasons.append("open/high-priority questions: " + ", ".join(x for x in open_qs if x))
    formal_need = [f.get("formal_id", "") for f in fis if f.get("verification_status") in {"needs-source", "needs-derivation", "needs-execution", "needs-human-review"}]
    if formal_need:
        reasons.append("formal completion/check needed: " + ", ".join(x for x in formal_need if x))
    required_diagrams = [d.get("diagram_id", "") for d in diagrams if d.get("required")]
    if required_diagrams:
        reasons.append("diagram review/build needed: " + ", ".join(x for x in required_diagrams if x))
    return bool(reasons), reasons


def tex_itemize(items: Iterable[str], empty: str = "No anchored item extracted.") -> List[str]:
    vals = [str(x).strip() for x in items if x and str(x).strip()]
    if not vals:
        vals = [empty]
    lines = [r"\begin{itemize}[leftmargin=*]"]
    lines += [rf"\item {tex_escape(x)}" for x in vals]
    lines.append(r"\end{itemize}")
    return lines


def render_brief_appendix(payloads: Dict[str, Any]) -> List[str]:
    # Deprecated: final brief is authored in deliverables/discussion-note.tex.
    # Kept only to avoid breaking external imports.
    return []


def render_topic_section(topic: Dict[str, Any], payloads: Dict[str, Any]) -> List[str]:
    # Deprecated: scripts must not auto-expand topic ledgers into final prose.
    return []


def render_discussion_note(payloads: Dict[str, Any]) -> str:
    raise RuntimeError(
        "Script-authored final notes are disabled. Run prepare-note, then author "
        "deliverables/discussion-note.tex from compose/authoring-packet.txt and "
        "templates/discussion-note.tex."
    )


def write_augmentation_worklist(path: Path, payloads: Dict[str, Any]) -> None:
    topics, questions, objects, formal_items = topic_lookup(payloads)
    lines = ["# Augmentation worklist", "", "Use these tasks while authoring `deliverables/discussion-note.tex`. The final note must contain labeled content or a precise remaining-gap explanation, never an `MDR-AUGMENT` marker.", "", "| Topic | Why completion is needed | Suggested route |", "|---|---|---|"]
    found = False
    for t in topics:
        tid = t.get("topic_id", "T000")
        qs = questions_for_topic(tid, questions)
        fis = formal_for_topic(tid, formal_items)
        diags = diagrams_for_topic(tid, payloads)
        needs_aug, reasons = topic_needs_augmentation(t, qs, fis, diags)
        if not needs_aug:
            continue
        found = True
        profiles = []
        for row in payloads.get("domain_report", {}).get("topics", []):
            if row.get("topic_id") == tid:
                profiles = row.get("profiles", [])
                break
        route = "web/ARC/literature search + model-derived calculation" if any(p in {"physics", "math", "literature"} for p in profiles) else "model-derived reasoning; use web if factual/current claims are needed"
        lines.append(f"| {tid} | {'; '.join(reasons)} | {route} |")
    if not found:
        lines.append("| — | No augmentation marker required by the current ledgers. | — |")
    path.write_text("\n".join(lines) + "\n", encoding="utf-8")


def write_topic_writing_plan(path: Path, payloads: Dict[str, Any]) -> None:
    topics, questions, objects, formal_items = topic_lookup(payloads)
    lines = ["# Topic writing plan", "", "| Topic | Suggested record placement | Completion/calculation | Visuals | Notes |", "|---|---|---|---|---|"]
    for t in topics:
        tid = t.get("topic_id")
        qs = questions_for_topic(tid, questions)
        fis = formal_for_topic(tid, formal_items)
        diags = diagrams_for_topic(tid, payloads)
        needs_aug, reasons = topic_needs_augmentation(t, qs, fis, diags)
        visual = ", ".join(d.get("diagram_id", "") for d in diags) if diags else "none"
        formal = ", ".join(f.get("formal_id", "") for f in fis) if fis else "none"
        lines.append(f"| {tid} | topic chapter or final source-review section | {'required' if needs_aug else 'not required'} ({formal}) | {visual} | status `{t.get('status','unknown')}`; {'; '.join(reasons) if reasons else 'no extra completion required'} |")
    if not topics:
        lines.append("| — | no topics | no completion | none | run semantic curation first |")
    path.write_text("\n".join(lines) + "\n", encoding="utf-8")


def archive_legacy_deliverables(out_dir: Path) -> List[str]:
    archived: List[str] = []
    legacy_names = ["discussion-record.md", "discussion-brief.md", "discussion-companion.md"]
    legacy_dir = out_dir / "_legacy_three_doc"
    for name in legacy_names:
        p = out_dir / name
        if not p.exists():
            continue
        legacy_dir.mkdir(parents=True, exist_ok=True)
        target = legacy_dir / name
        if target.exists():
            target = legacy_dir / f"{p.stem}-{_dt.datetime.now().strftime('%Y%m%d%H%M%S')}{p.suffix}"
        shutil.move(str(p), str(target))
        archived.append(str(target))
    return archived


def write_authoring_packet(path: Path, payloads: Dict[str, Any]) -> None:
    # Write the low-noise packet that the LLM should use to author the note.
    # This packet is intentionally prose-oriented. It is not a final document.
    topics, questions, objects, formal_items = topic_lookup(payloads)
    inventory = payloads.get("inventory", {}) if isinstance(payloads.get("inventory"), dict) else {}
    sources = inventory.get("sources", []) if isinstance(inventory, dict) else []
    diagrams = payloads.get("diagram_plan", {}).get("diagrams", []) if isinstance(payloads.get("diagram_plan"), dict) else []
    term_rows = read_jsonl(path.parent.parent / "semantic" / "term-review.jsonl")
    noise_rows = read_jsonl(path.parent.parent / "semantic" / "noise-pool.jsonl")
    lines: List[str] = [
        "MDR authoring packet",
        "====================",
        "",
        "Purpose: help the LLM author a readable, clean Chinese LaTeX discussion note. This is not the final note.",
        "",
        "Core rule: scripts provide evidence and guardrails; the LLM writes the prose. Do not paste ledger rows, raw ASR/OCR fragments, object IDs, or placeholder instructions into the final TeX.",
        "",
        "Final user-facing file:",
        "  deliverables/discussion-note.tex",
        "",
        "Required writing style:",
        "  - Write coherent paragraphs, not field dumps.",
        "  - Use the original MDR chapter organization: overview chapter, real topic chapters, final conclusion/risk/source-review chapter.",
        "  - Each topic chapter must explain problem/importance, background/constraints, evidence/reasoning, status, and concrete to-do list.",
        "  - If evidence is weak, say so as a natural remaining-gap statement; do not create a fake derivation.",
        "  - Chapter 1 carries the compressed overview; the final chapter carries decisions, risks, sources, and review items.",
        "  - Oral mentions need editorial effort: normalize/contextualize/verify them or place them in the final source-review section.",
        "  - No MDR-AUGMENT, No clean..., kind equation status..., Evidence scaffold, generic p1/p2/k1/k2 diagrams, or raw timestamp-title fragments may appear in final TeX.",
        "",
        "Material coverage summary:",
        f"  - Inventoried sources: {len(sources)}",
        f"  - Curated topic hints: {len(topics)}",
        f"  - Ledgered questions: {len(questions)}",
        f"  - Formal items requiring review: {len(formal_items)}",
        f"  - Diagram candidates: {len(diagrams)}",
        f"  - Demoted/noise fragments: {len(noise_rows)}",
        f"  - Uncertain term rows: {len(term_rows)}",
        "",
        "Recommended final TeX structure:",
        "  Chapter 1. 讨论概览、背景与已完成工作",
        "    1.1 场景、参与者与目标",
        "    1.2 材料与核验范围",
        "    1.3 核心结论预览",
        "  Chapter 2..N. Real topic chapters",
        "    问题与重要性 / 背景、约束与定义 / 讨论中的尝试、证据与推理 / 结果与当前状态 / To do list",
        "  Final chapter. 结论、分歧、风险与下一步",
        "    决定、结果与验证状态 / 分歧、开放问题与风险 / 来源、原始材料与待核验",
        "",
        "Curated topic hints for the author:",
    ]
    if not topics:
        lines.append("  - No curated topics survived. Do not author a final note; repair extraction or glossary first.")
    for t in topics:
        tid = t.get("topic_id", "T000")
        role = "main-candidate"
        if t.get("semantic_category") in {"formal-visuals", "general-review"}:
            role = "source-review-candidate"
        if t.get("evidence_strength") == "weak" and t.get("semantic_category") not in {"lambda-effective", "trace-stress"}:
            role = "review-candidate"
        qs = questions_for_topic(tid, questions)
        fis = formal_for_topic(tid, formal_items)
        tos = objects_for_topic(t, objects)
        clean_snips=[]
        for o in tos:
            if noise_reason_for_object(o):
                continue
            s=strip_fragment_noise(o.get("text", ""))
            if s and len(s) > 3:
                clean_snips.append(f"{o.get('object_type','object')} [{','.join(o.get('source_ids', []))}/{','.join(o.get('block_ids', []))}]: {s}")
            if len(clean_snips) >= 5:
                break
        lines += [
            "",
            f"{tid} — {t.get('canonical_title','Untitled topic')}  ({role})",
            f"  status: {t.get('status','unknown')}; evidence: {t.get('evidence_strength','unknown')}; sources: {', '.join(t.get('source_ids', [])) or 'unknown'}",
            f"  author summary hint: {t.get('summary','')}",
        ]
        if qs:
            lines.append("  candidate questions:")
            for q in qs[:4]:
                lines.append(f"    - {q.get('text','')}  [{q.get('question_id','')}, {q.get('status','')}]" )
        if clean_snips:
            lines.append("  usable evidence snippets (paraphrase, do not dump):")
            for s in clean_snips:
                lines.append(f"    - {s}")
        if fis:
            lines.append("  formal items: treat as review targets unless formula text is confirmed:")
            for f in fis[:6]:
                lines.append(f"    - {f.get('formal_id')}: {f.get('kind')} / {f.get('verification_status')} / {f.get('risk')} — {f.get('content_preview')}")
        if not clean_snips and not qs and not fis:
            lines.append("  author decision: likely exclude from main body; mention only as source-review gap if important.")
    if term_rows:
        lines += ["", "Uncertain terms/formulas to keep out of main claims unless confirmed:"]
        for row in term_rows[:30]:
            lines.append(f"  - {row.get('raw_text')}  ({row.get('reason')})")
    if diagrams:
        lines += ["", "Diagram candidates:"]
        for d in diagrams:
            lines.append(f"  - {d.get('diagram_id')}: topic {d.get('topic_id')} / {d.get('diagram_type')} / required={d.get('required')} / reason={d.get('reason')}")
            lines.append("    Only include if the topology/labels are supported by evidence. Generic scaffold diagrams must stay out of the final note.")
    lines += [
        "",
        "Authoring checklist before running composition-gate:",
        "  [ ] The final TeX begins from templates/discussion-note.tex or has equivalent hyperref/TOC structure.",
        "  [ ] The line '% MDR-AUTHORED-NOTE' is present near the top of deliverables/discussion-note.tex.",
        "  [ ] Main body reads as prose and does not expose machine ledger language.",
        "  [ ] Chapter 1 has a compact overview and core conclusion preview, not a raw question/action dump.",
        "  [ ] All external/model-derived additions are explicitly labeled.",
        "  [ ] Final TeX has no MDR-AUGMENT or empty-template phrases.",
        "",
    ]
    path.write_text("\n".join(lines), encoding="utf-8")


def write_note_starter_tex(path: Path, payloads: Dict[str, Any]) -> None:
    topics, questions, objects, formal_items = topic_lookup(payloads)
    topic_lines = []
    for t in topics[:8]:
        role = "main candidate" if t.get("semantic_category") not in {"formal-visuals", "general-review"} else "source-review candidate"
        topic_lines.append(f"% - {tex_escape(t.get('topic_id'))}: {tex_escape(t.get('canonical_title'))} ({tex_escape(role)}, evidence {tex_escape(t.get('evidence_strength'))})")
    hints = "\n".join(topic_lines) if topic_lines else "% - No topic hints; repair semantic curation first."
    tex = "% MDR-NOTE-STARTER -- not final\n"
    tex += "% Copy structure from templates/discussion-note.tex and write the final note at:\n"
    tex += "%   deliverables/discussion-note.tex\n"
    tex += "% The final file must contain: % MDR-AUTHORED-NOTE\n"
    tex += "% It must not contain MDR-AUGMENT, No clean..., or ledger dumps.\n\n"
    tex += "% templates/discussion-note.tex is the style template. This starter is deliberately not final.\n"
    tex += "% Authoring hints:\n" + hints + "\n"
    path.write_text(tex, encoding="utf-8")


def prepare_note(args: argparse.Namespace) -> int:
    # Prepare LLM authoring materials; do not machine-write the final note.
    work_dir = Path(args.work_dir).expanduser().resolve()
    out_dir = work_dir / "deliverables"
    compose_dir = work_dir / "compose"
    out_dir.mkdir(parents=True, exist_ok=True)
    compose_dir.mkdir(parents=True, exist_ok=True)
    archived = archive_legacy_deliverables(out_dir)
    payloads = load_stage_payloads(work_dir)
    sem = payloads.get("semantic_report", {}) if isinstance(payloads.get("semantic_report"), dict) else {}
    if not sem or not sem.get("passed"):
        diag = out_dir / "semantic-blocked-final-note.txt"
        diag.write_text("Final TeX note blocked by semantic gate. Repair ASR/OCR, glossary, or topic curation before authoring the final note.\n", encoding="utf-8")
        print(f"Refusing to prepare final authoring before semantic gate passes; see {diag}")
        return 1
    write_authoring_packet(compose_dir / "authoring-packet.txt", payloads)
    write_note_starter_tex(compose_dir / "note-starter.tex", payloads)
    write_augmentation_worklist(compose_dir / "augmentation-worklist.txt", payloads)
    write_topic_writing_plan(compose_dir / "topic-writing-plan.txt", payloads)
    note_path = out_dir / "discussion-note.tex"
    status = "authored-note-present" if note_path.exists() else "authoring-required"
    instruction = out_dir / "WRITE_FINAL_NOTE.txt"
    instruction.write_text(
        "Authoring required. Read compose/authoring-packet.txt and templates/discussion-note.tex, "
        "then write a clean prose-based final note to deliverables/discussion-note.tex. "
        "Do not paste machine ledger rows or MDR-AUGMENT placeholders into the final note.\n",
        encoding="utf-8",
    )
    topics, questions, objects, formal_items = topic_lookup(payloads)
    manifest = {
        "schema_version": SCHEMA_VERSION,
        "created_at_utc": utc_now(),
        "contract": "single-tex-document-llm-authored-script-audited",
        "main_output": str(note_path),
        "status": status,
        "brief_location": "Chapter 1 core preview and final conclusion chapter; no separate brief file",
        "separate_companion": "removed; useful companion work is integrated as labeled calculation/verification/remaining-gap prose",
        "archived_legacy_deliverables": archived,
        "authoring_inputs": [str(compose_dir / "authoring-packet.txt"), str(compose_dir / "note-starter.tex"), "templates/discussion-note.tex"],
        "deliverables": [
            {"kind": "discussion-note", "path": str(note_path), "status": status, "notes": "final note must be authored by LLM/human and pass composition-gate; scripts do not auto-write topic prose"}
        ],
        "topic_hints": [t.get("topic_id") for t in topics],
        "question_hint_count": len(questions),
        "formal_hint_count": len(formal_items),
        "warnings": list(payloads.get("missing_inputs", [])),
    }
    (out_dir / "deliverable-manifest.json").write_text(json.dumps(manifest, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"Prepared authoring packet in {compose_dir}; final TeX authoring required at {note_path}")
    return 0


def build_deliverables(args: argparse.Namespace) -> int:
    # Compatibility alias: prepare authoring materials, not a machine-written note.
    return prepare_note(args)

FINAL_FORBIDDEN_PATTERNS: List[Tuple[str, re.Pattern[str], str]] = [
    ("mdr_augment_marker", re.compile(r"MDR-AUGMENT", re.I), "final TeX contains an unresolved MDR-AUGMENT marker"),
    ("empty_template_phrase", re.compile(r"No clean .*?extracted|No formal content item|No diagram candidate|No open question registered", re.I), "final TeX exposes empty machine-template language"),
    ("ledger_dump_language", re.compile(r"kind\s+(equation|figure|code)\s+status|Evidence scaffold|Source fragment:|object_id|discussion-objects", re.I), "final TeX exposes ledger/debug language instead of readable prose"),
    ("generic_diagram_scaffold", re.compile(r"Evidence scaffold|\\node[\s\S]{0,160}\bp1\b[\s\S]{0,160}\bp2\b[\s\S]{0,160}\bk1\b[\s\S]{0,160}\bk2\b|Review topology/labels", re.I), "final TeX appears to include a generic diagram scaffold"),
    ("raw_timestamp_heading", re.compile(r"\\(?:sub)*section\{[^}]*\[[0-9:.\-\s]+\]", re.I), "final TeX uses raw ASR/OCR timestamp fragments as headings"),
    ("note_starter_marker", re.compile(r"MDR-NOTE-STARTER|AUTHORING_REQUIRED|WRITE_FINAL_NOTE", re.I), "starter/authoring instructions were copied into final TeX"),
    ("style_template_hint", re.compile(r"Write a concise|Write 3--6|Readable topic title|Do not dump raw questions|Include only confirmed", re.I), "style-template hints were copied into final TeX instead of replaced by authored prose"),
]


def run_composition_checks(work_dir: Path, strict: bool = False) -> Dict[str, Any]:
    deliver_dir = work_dir / "deliverables"
    note_path = deliver_dir / "discussion-note.tex"
    payloads = load_stage_payloads(work_dir)
    errors: List[str] = []
    warnings: List[str] = []
    note_text = note_path.read_text(encoding="utf-8") if note_path.exists() else ""
    if not note_path.exists():
        errors.append("missing deliverables/discussion-note.tex; author the final TeX note from compose/authoring-packet.txt")
    if note_text:
        if "% MDR-AUTHORED-NOTE" not in note_text and "\\MDRAuthoredNote" not in note_text:
            errors.append("final TeX must contain the authoring marker `% MDR-AUTHORED-NOTE` near the top")
        if "hyperref" not in note_text:
            errors.append("final TeX must load hyperref for linked navigation")
        if "\\tableofcontents" not in note_text:
            errors.append("final TeX missing required linked table of contents")
        if "\\clearpage" not in note_text[note_text.find("\\tableofcontents"): note_text.find("\\chapter", note_text.find("\\tableofcontents")) if "\\chapter" in note_text[note_text.find("\\tableofcontents"):] else len(note_text)]:
            errors.append("table of contents must be separated onto its own page")
        required_markers = ["讨论概览", "材料与核验范围", "核心结论预览", "问题与重要性", "讨论中的尝试", "结果与当前状态", "To do list", "结论、分歧、风险与下一步"]
        missing_markers = [m for m in required_markers if m not in note_text]
        if missing_markers:
            errors.append("final TeX does not follow the original MDR discussion-record organization; missing: " + ", ".join(missing_markers))
        for key, pattern, msg in FINAL_FORBIDDEN_PATTERNS:
            if pattern.search(note_text):
                errors.append(msg)
        raw_anchor_count = len(re.findall(r"\[[0-9]+(?:\.[0-9]+)?\s*-\s*[0-9]+(?:\.[0-9]+)?\]", note_text))
        if raw_anchor_count > 8:
            warnings.append(f"final TeX contains {raw_anchor_count} raw time anchors; move most raw transcript anchors to source logs")
        machine_ids = len(re.findall(r"\b[OFBQ][0-9]{3,}\b", note_text))
        if machine_ids > 25:
            warnings.append(f"final TeX exposes many machine IDs ({machine_ids}); keep IDs sparse and move detailed ledgers to audit files")
        prose_chars = len(re.sub(r"\\[a-zA-Z]+(?:\[[^]]*\])?(?:\{[^}]*\})?", " ", note_text))
        if prose_chars < 900:
            errors.append("final TeX appears too short to be a readable discussion note")
        main_subsections = len(re.findall(r"\\subsection\{", note_text))
        if main_subsections > 10:
            warnings.append(f"final TeX has {main_subsections} subsections; keep main reading path compact and move audit details to appendices")
        bad_heading_re = re.compile(r"\\subsection\{[^}]*?(哪些图示|需要人工确认|哪些计算步骤需要复核|MDR|augmentation|worklist)[^}]*\}")
        if bad_heading_re.search(note_text):
            warnings.append("workflow/review buckets appear as main subsections; move them to the final source-review or remaining-work section")
        overview_pos = note_text.find("核心结论预览")
        final_pos = note_text.find("结论、分歧、风险与下一步")
        overview_and_final = note_text[overview_pos:] if overview_pos >= 0 else note_text
        if final_pos >= 0:
            overview_and_final += note_text[final_pos:]
        question_like = len(re.findall(r"Q[0-9]{3,}|\\item .*?(为什么|怎么|是否|是不是|能不能|what|why|how)", overview_and_final, re.I))
        if question_like > 16:
            warnings.append(f"overview/final chapters look like a raw question dump ({question_like} question-like items)")
    sem = payloads.get("semantic_report", {}) if isinstance(payloads.get("semantic_report"), dict) else {}
    if not sem or not sem.get("passed"):
        errors.append("semantic gate has not passed; final note cannot be trusted")
    passed = not errors and (not strict or not warnings)
    return {
        "created_at_utc": utc_now(),
        "strict": strict,
        "passed": passed,
        "errors": errors,
        "warnings": warnings,
        "checked_file": str(note_path),
        "contract": "llm-authored-script-audited-tex-note",
    }


def write_composition_report_txt(path: Path, report: Dict[str, Any]) -> None:
    lines = [
        "Composition quality report",
        "==========================",
        "",
        f"Passed: {report.get('passed')}",
        f"Strict: {report.get('strict')}",
        "",
        "Errors:",
    ]
    errs = report.get("errors", [])
    lines += [f"- {e}" for e in errs] if errs else ["- None"]
    lines += ["", "Warnings:"]
    warns = report.get("warnings", [])
    lines += [f"- {w}" for w in warns] if warns else ["- None"]
    lines += ["", "Repair direction:", "- Re-author the final TeX as prose using compose/authoring-packet.txt.", "- Keep audit rows out of the main reading path.", "- Put uncertain ASR/OCR terms in the final 来源、原始材料与待核验 section or leave a precise remaining-gap statement.", "- Re-run composition-gate before quality-gate/render-final.", ""]
    path.write_text("\n".join(lines), encoding="utf-8")


def composition_gate(args: argparse.Namespace) -> int:
    work_dir = Path(args.work_dir).expanduser().resolve()
    quality_dir = work_dir / "quality"
    quality_dir.mkdir(parents=True, exist_ok=True)
    report = run_composition_checks(work_dir, strict=args.strict)
    (quality_dir / "composition-quality-report.json").write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
    write_composition_report_txt(quality_dir / "composition-quality-report.txt", report)
    if report.get("passed"):
        print(f"Composition gate passed: {quality_dir / 'composition-quality-report.json'}")
        return 0
    print(f"Composition gate failed: {quality_dir / 'composition-quality-report.json'}")
    for e in report.get("errors", [])[:40]:
        print("ERROR:", e)
    for w in report.get("warnings", [])[:40]:
        print("WARN:", w)
    return 1


def run_quality_gate(args: argparse.Namespace) -> int:
    work_dir = Path(args.work_dir).expanduser().resolve()
    quality_dir = work_dir / "quality"
    quality_dir.mkdir(parents=True, exist_ok=True)
    payloads = load_stage_payloads(work_dir)
    topics, questions, objects, formal_items = topic_lookup(payloads)
    deliver_dir = work_dir / "deliverables"
    note_path = deliver_dir / "discussion-note.tex"
    manifest_path = deliver_dir / "deliverable-manifest.json"
    note_text = note_path.read_text(encoding="utf-8") if note_path.exists() else ""
    gates: Dict[str, Dict[str, Any]] = {}

    def gate(name: str, errors: List[str], warnings: Optional[List[str]] = None) -> None:
        gates[name] = {"passed": not errors and (not args.strict or not (warnings or [])), "errors": errors, "warnings": warnings or []}

    gate("input-completeness", [f"missing {m}" for m in payloads.get("missing_inputs", [])])
    missing_deliverables = [str(p) for p in [note_path, manifest_path] if not p.exists()]
    gate("single-document-existence", [f"missing {p}" for p in missing_deliverables])

    comp = run_composition_checks(work_dir, strict=args.strict)
    gate("composition-readability", list(comp.get("errors", [])), list(comp.get("warnings", [])))

    legacy_existing = [str(deliver_dir / name) for name in ["discussion-record.md", "discussion-brief.md", "discussion-companion.md"] if (deliver_dir / name).exists()]
    gate("legacy-three-doc-removal", [], [f"legacy deliverable should not be final output: {p}" for p in legacy_existing])

    structure_errors = []
    if note_text:
        required_markers = ["讨论概览", "材料与核验范围", "核心结论预览", "问题与重要性", "讨论中的尝试", "结果与当前状态", "To do list", "结论、分歧、风险与下一步"]
        structure_errors = [f"missing original MDR organization marker: {m}" for m in required_markers if m not in note_text]
    gate("original-mdr-record-organization", structure_errors)

    tex_contract_errors = []
    if note_text:
        if "hyperref" not in note_text:
            tex_contract_errors.append("TeX note must load hyperref for linked navigation")
        if "\\tableofcontents" not in note_text:
            tex_contract_errors.append("TeX note must include a linked table of contents")
        if "\\clearpage" not in note_text[note_text.find("\\tableofcontents"): note_text.find("\\chapter", note_text.find("\\tableofcontents")) if "\\chapter" in note_text[note_text.find("\\tableofcontents"):] else len(note_text)]:
            tex_contract_errors.append("table of contents must be on its own page with clearpage separation")
    gate("tex-navigation-contract", tex_contract_errors)

    sem = payloads.get("semantic_report", {}) if isinstance(payloads.get("semantic_report"), dict) else {}
    sem_errors = []
    sem_warnings = []
    if not sem:
        sem_errors.append("semantic-quality-report.json missing; final note cannot bypass semantic distillation")
    elif not sem.get("passed"):
        sem_errors.extend(sem.get("errors", []) or ["semantic gate did not pass"])
    sem_warnings.extend(sem.get("warnings", []) if isinstance(sem, dict) else [])
    gate("semantic-gate", sem_errors, sem_warnings)

    # Final notes are LLM-authored syntheses. Curated topics/questions/formal rows
    # are authoring hints and audit ledgers, not mandatory visible IDs in the main
    # reading path. Readability is enforced by composition-gate above.
    gate("synthesis-not-ledger-dump", [], [])

    diagram_plan_payload = payloads.get("diagram_plan", {"diagrams": []})
    build_results = {r.get("diagram_id"): r for r in payloads.get("visual_build_report", {}).get("results", [])}
    d_errors: List[str] = []
    d_warnings: List[str] = []
    for d in diagram_plan_payload.get("diagrams", []):
        did = d.get("diagram_id", "")
        res = build_results.get(did)
        if d.get("required") and not res:
            d_errors.append(f"{did} required diagram has no build result")
            continue
        if res:
            source_rel = res.get("source_tex", "")
            source_path = work_dir / source_rel if source_rel else None
            if d.get("required") and (not source_path or not source_path.exists()):
                d_errors.append(f"{did} required diagram source missing: {source_rel}")
            if did and did in note_text and d.get("diagram_type") == "feynman" and res.get("build_tool") not in {"tikz-feynman", "feynmp-auto"}:
                d_errors.append(f"{did} feynman diagram does not use tikz-feynman/feynmp-auto")
    gate("diagram-source-coverage", d_errors, d_warnings)

    placeholder_errors: List[str] = []
    if note_text and PLACEHOLDER_RE.search(note_text):
        placeholder_errors.append("discussion-note.tex contains MDR-AUGMENT or generated placeholder markers")
    gate("augmentation-placeholder-sanity", placeholder_errors, [])

    all_errors = [e for g in gates.values() for e in g["errors"]]
    all_warnings = [w for g in gates.values() for w in g["warnings"]]
    passed = not all_errors and (not args.strict or not all_warnings)
    report = {"created_at_utc": utc_now(), "strict": args.strict, "passed": passed, "contract": "single-document", "errors": all_errors, "warnings": all_warnings, "gates": gates}
    (quality_dir / "final-quality-report.json").write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
    write_quality_report_md(quality_dir / "final-quality-report.txt", report)
    write_repair_request(quality_dir / "repair-request.txt", report)
    # Refresh the low-token handoff after gate results so repair context includes current failures.
    try:
        generate_handoff_bundle(work_dir, payloads)
    except Exception as exc:
        print(f"WARN: could not refresh handoff bundle after quality gate: {exc}", file=sys.stderr)
    if passed:
        print(f"Final quality gate passed: {quality_dir / 'final-quality-report.json'}")
        return 0
    print(f"Final quality gate failed: {quality_dir / 'final-quality-report.json'}")
    for e in all_errors[:40]: print("ERROR:", e)
    for w in all_warnings[:40]: print("WARN:", w)
    return 1

def write_quality_report_md(path: Path, report: Dict[str, Any]) -> None:
    lines = ["# Final quality report", "", f"Passed: `{report.get('passed')}`", f"Strict: `{report.get('strict')}`", "", "## Gates", "", "| Gate | Passed | Errors | Warnings |", "|---|---|---:|---:|"]
    for name, g in report.get("gates", {}).items():
        lines.append(f"| {name} | `{g.get('passed')}` | {len(g.get('errors', []))} | {len(g.get('warnings', []))} |")
    lines += ["", "## Errors", ""]
    lines += bullet_lines(report.get("errors", []), "No blocking errors.")
    lines += ["", "## Warnings", ""]
    lines += bullet_lines(report.get("warnings", []), "No warnings.")
    path.write_text("\n".join(lines) + "\n", encoding="utf-8")


def write_repair_request(path: Path, report: Dict[str, Any]) -> None:
    lines = ["# Repair request", ""]
    if report.get("passed"):
        lines.append("No blocking repair is required. Review warnings if any.")
    else:
        lines += ["## Blocking issues", ""]
        lines += bullet_lines(report.get("errors", []), "No blocking errors.")
        lines += ["", "## Non-blocking warnings", ""]
        lines += bullet_lines(report.get("warnings", []), "No warnings.")
        lines += ["", "## Suggested repair loop", "", "1. Fix missing Stage 1–4 inputs if reported.", "2. Re-run `diagram-plan` / `diagram-build` if visual or Feynman sources are missing.", "3. Re-run `prepare-note` after ledgers, verification, or visual files change.", "4. Re-author `deliverables/discussion-note.tex` from `compose/authoring-packet.txt`; do not paste ledger rows or placeholders.", "5. Run `composition-gate --strict`, then `quality-gate --strict` before final handoff.", ""]
    path.write_text("\n".join(lines) + "\n", encoding="utf-8")



def build_handoff(args: argparse.Namespace) -> int:
    """Generate low-token LLM handoff files from the current audit artifacts."""
    work_dir = Path(args.work_dir).expanduser().resolve()
    payloads = load_stage_payloads(work_dir)
    manifest = generate_handoff_bundle(work_dir, payloads)
    print(f"Wrote LLM handoff bundle with {manifest.get('task_count', 0)} task(s) to {work_dir / 'handoff'}")
    return 0


def render_final(args: argparse.Namespace) -> int:
    work_dir = Path(args.work_dir).expanduser().resolve()
    deliver_dir = work_dir / "deliverables"
    rendered = work_dir / "rendered"
    rendered.mkdir(parents=True, exist_ok=True)
    src = deliver_dir / "discussion-note.tex"
    if not src.exists():
        print(f"Cannot render; missing {src}")
        return 1
    comp = run_composition_checks(work_dir, strict=True)
    if not comp.get("passed"):
        quality_dir = work_dir / "quality"
        quality_dir.mkdir(parents=True, exist_ok=True)
        (quality_dir / "composition-quality-report.json").write_text(json.dumps(comp, ensure_ascii=False, indent=2), encoding="utf-8")
        write_composition_report_txt(quality_dir / "composition-quality-report.txt", comp)
        print("Cannot render final PDF because composition-gate would fail; see quality/composition-quality-report.txt")
        return 1
    combined = rendered / "discussion-note.tex"
    shutil.copyfile(src, combined)
    if args.pdf:
        # Chinese notes should prefer XeLaTeX; latexmk is used when available.
        if tool_available("latexmk"):
            cmd = ["latexmk", "-xelatex", "-interaction=nonstopmode", "-halt-on-error", combined.name]
        elif tool_available("xelatex"):
            cmd = ["xelatex", "-interaction=nonstopmode", "-halt-on-error", combined.name]
        elif tool_available("pdflatex"):
            cmd = ["pdflatex", "-interaction=nonstopmode", "-halt-on-error", combined.name]
        else:
            print(f"Wrote TeX to {combined}; no TeX engine found, PDF not rendered.")
            return 0
        code, stdout, stderr = run_cmd(cmd, cwd=rendered, timeout=240)
        (rendered / "latex-build.log").write_text(stdout + "\n" + stderr, encoding="utf-8")
        pdf = rendered / "discussion-note.pdf"
        if code != 0 or not pdf.exists() or pdf.stat().st_size == 0:
            print(f"PDF render failed; see {rendered / 'latex-build.log'}")
            return 1
        print(f"Wrote {pdf}")
        return 0
    print(f"Wrote TeX to {combined}")
    return 0


def validate_stage34(args: argparse.Namespace) -> int:
    work_dir = Path(args.work_dir).expanduser().resolve()
    required = [
        work_dir / "aligned" / "topic-map.json",
        work_dir / "aligned" / "question-ledger.json",
        work_dir / "aligned" / "status-ledger.json",
        work_dir / "verification" / "domain-profile-report.json",
        work_dir / "verification" / "formal-content-register.json",
    ]
    errors: List[str] = []
    warnings: List[str] = []
    for pth in required:
        if not pth.exists():
            errors.append(f"missing {pth}")
    if not errors:
        topics = json.loads(required[0].read_text(encoding="utf-8")).get("topics", [])
        questions = json.loads(required[1].read_text(encoding="utf-8")).get("questions", [])
        domain = json.loads(required[3].read_text(encoding="utf-8")).get("topics", [])
        formal = json.loads(required[4].read_text(encoding="utf-8")).get("items", [])
        topic_ids = {t.get("topic_id") for t in topics}
        domain_ids = {d.get("topic_id") for d in domain}
        if topic_ids != domain_ids:
            errors.append("domain profile report does not cover exactly the topic map topics")
        for t in topics:
            if not t.get("source_ids"):
                errors.append(f"{t.get('topic_id')} lacks source_ids")
            if t.get("status") in {"unknown", "needs-review", "needs-evidence", "blocked"}:
                warnings.append(f"{t.get('topic_id')} status={t.get('status')}")
        curated_object_ids = {oid for t in topics for oid in t.get("object_ids", [])}
        eligible_questions = [
            o for o in read_jsonl(work_dir / "extracted" / "discussion-objects.jsonl")
            if o.get("object_type") == "question"
            and o.get("object_id") in curated_object_ids
            and not noise_reason_for_object(o)
        ]
        ledger_object_ids = {oid for q in questions for oid in q.get("object_ids", [])}
        missing_questions = [o.get("object_id") for o in eligible_questions if o.get("object_id") not in ledger_object_ids]
        if missing_questions:
            errors.append("question-ledger misses curated explicit question objects: " + ", ".join(missing_questions[:20]))
        if args.strict and not formal:
            warnings.append("strict mode: no formal content registered; confirm this is truly a non-formal discussion")
    report = {"created_at_utc": utc_now(), "strict": args.strict, "errors": errors, "warnings": warnings, "passed": not errors and (not args.strict or not warnings)}
    report_path = work_dir / "stage34-validation-report.json"
    report_path.write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
    if report["passed"]:
        print(f"Stage 3/4 validation passed: {report_path}")
        return 0
    print(f"Stage 3/4 validation failed: {report_path}")
    for e in errors: print("ERROR:", e)
    for w in warnings[:40]: print("WARN:", w)
    return 1


def validate_stage12(args: argparse.Namespace) -> int:
    work_dir = Path(args.work_dir).expanduser().resolve()
    inv_path = work_dir / "inventory" / "materials-inventory.json"
    ext_path = work_dir / "extracted" / "extraction-manifest.json"
    blocks_path = work_dir / "extracted" / "content-blocks.jsonl"
    objects_path = work_dir / "extracted" / "discussion-objects.jsonl"
    errors: List[str] = []
    warnings: List[str] = []
    if not inv_path.exists():
        errors.append(f"missing {inv_path}")
    else:
        inv = json.loads(inv_path.read_text(encoding="utf-8"))
        ids = set()
        for s in inv.get("sources", []):
            for key in ["source_id", "path", "kind", "status", "role", "discussion_origin", "read_policy", "coverage"]:
                if key not in s:
                    errors.append(f"source missing {key}: {s}")
            if s.get("source_id") in ids:
                errors.append(f"duplicate source_id {s.get('source_id')}")
            ids.add(s.get("source_id"))
            if s.get("role") == "unknown":
                warnings.append(f"{s.get('source_id')} role unknown")
            if s.get("discussion_origin") == "unknown":
                warnings.append(f"{s.get('source_id')} discussion_origin unknown")
    if ext_path.exists():
        manifest = json.loads(ext_path.read_text(encoding="utf-8"))
        if not blocks_path.exists():
            errors.append(f"missing {blocks_path}")
        if not objects_path.exists():
            warnings.append(f"missing {objects_path}")
        for r in manifest.get("source_results", []):
            if r.get("status") in {"failed"}:
                warnings.append(f"extraction failed for {r.get('source_id')}: {r.get('notes')}")
    elif args.strict:
        errors.append(f"missing {ext_path}")
    report = {"created_at_utc": utc_now(), "strict": args.strict, "errors": errors, "warnings": warnings, "passed": not errors and (not args.strict or not any("unknown" in w for w in warnings))}
    report_path = work_dir / "stage12-validation-report.json"
    report_path.write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
    if report["passed"]:
        print(f"Stage 1/2 validation passed: {report_path}")
        return 0
    print(f"Stage 1/2 validation failed: {report_path}")
    for e in errors:
        print("ERROR:", e)
    for w in warnings[:20]:
        print("WARN:", w)
    return 1


def write_policy_compliance_md(path: Path, report: Dict[str, Any]) -> None:
    lines = [
        "# Policy compliance report",
        "",
        f"Passed: `{report.get('passed')}`",
        f"Strict: `{report.get('strict')}`",
        f"Policy: `{report.get('policy_version')}`",
        "",
        "## Missing required outputs",
        "",
    ]
    lines += bullet_lines(report.get("missing_required_outputs", []), "No required output is missing.")
    lines += ["", "## Errors", ""]
    lines += bullet_lines(report.get("errors", []), "No policy errors.")
    lines += ["", "## Warnings", ""]
    lines += bullet_lines(report.get("warnings", []), "No policy warnings.")
    path.write_text("\n".join(lines) + "\n", encoding="utf-8")



def validate_all(args: argparse.Namespace) -> int:
    """One compact policy validator for the single-document thin-router skill."""
    work_dir = Path(args.work_dir).expanduser().resolve()
    policy = load_policy(work_dir)
    quality_dir = work_dir / "quality"
    quality_dir.mkdir(parents=True, exist_ok=True)
    errors: List[str] = []
    warnings: List[str] = []
    missing_required: List[str] = []

    for cmd in policy.get("stage_order", []):
        for out in expected_outputs_for(cmd, work_dir, policy):
            # repair-request.txt is expected to exist regardless of pass/fail.
            if not out.exists():
                missing_required.append(str(out))
    if missing_required:
        errors.extend(f"missing required output: {x}" for x in missing_required)

    payloads = load_stage_payloads(work_dir)
    topics, questions, objects, formal_items = topic_lookup(payloads)
    note_path = work_dir / "deliverables" / "discussion-note.tex"
    note_text = note_path.read_text(encoding="utf-8") if note_path.exists() else ""
    if not note_path.exists():
        errors.append("single-document output missing: deliverables/discussion-note.tex")
    if note_text:
        required_markers = ["讨论概览", "材料与核验范围", "核心结论预览", "问题与重要性", "讨论中的尝试", "结果与当前状态", "To do list", "结论、分歧、风险与下一步"]
        missing_markers = [m for m in required_markers if m not in note_text]
        if missing_markers:
            errors.append("discussion-note.tex lacks original MDR organization markers: " + ", ".join(missing_markers))
    if note_text and ("hyperref" not in note_text or "\\tableofcontents" not in note_text):
        errors.append("discussion-note.tex lacks linked table-of-contents TeX contract")
    sem = payloads.get("semantic_report", {}) if isinstance(payloads.get("semantic_report"), dict) else {}
    if not sem or not sem.get("passed"):
        errors.append("semantic gate has not passed; final TeX note cannot be trusted")

    legacy_names = ["discussion-record.md", "discussion-brief.md", "discussion-companion.md"]
    for name in legacy_names:
        legacy = work_dir / "deliverables" / name
        if legacy.exists():
            warnings.append(f"legacy three-document output still exists and should not be final: {legacy}")

    comp = run_composition_checks(work_dir, strict=args.strict)
    errors.extend(comp.get("errors", []))
    warnings.extend(comp.get("warnings", []))

    # Curated topics/questions/formal rows are retained in audit artifacts. The
    # final note is allowed to merge or omit weak/review-only ledger IDs when the
    # prose remains clear and Appendix coverage summarizes the omission.
    build_results = {r.get("diagram_id"): r for r in payloads.get("visual_build_report", {}).get("results", [])}
    for d in payloads.get("diagram_plan", {}).get("diagrams", []):
        did = d.get("diagram_id", "")
        if d.get("required") and did not in build_results:
            errors.append(f"{did} required diagram missing from visual build report")
        res = build_results.get(did)
        if res:
            source = work_dir / res.get("source_tex", "")
            if d.get("required") and not source.exists():
                errors.append(f"{did} diagram source file missing: {source}")
    if note_text and PLACEHOLDER_RE.search(note_text):
        errors.append("discussion-note.tex contains MDR-AUGMENT or placeholder markers")

    passed = not errors and (not args.strict or not warnings)
    report = {
        "created_at_utc": utc_now(),
        "strict": args.strict,
        "passed": passed,
        "policy_version": policy.get("policy_version", "unknown"),
        "contract": "single-document",
        "missing_required_outputs": missing_required,
        "errors": errors,
        "warnings": warnings,
    }
    (quality_dir / "policy-compliance-report.json").write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
    write_policy_compliance_md(quality_dir / "policy-compliance-report.txt", report)
    if passed:
        print(f"Policy validation passed: {quality_dir / 'policy-compliance-report.json'}")
        return 0
    print(f"Policy validation failed: {quality_dir / 'policy-compliance-report.json'}")
    for e in errors[:60]:
        print("ERROR:", e)
    for w in warnings[:60]:
        print("WARN:", w)
    return 1


def run_pipeline(args: argparse.Namespace) -> int:
    """Run the whole MDR workflow from a short CLI entry point."""
    work_dir = Path(args.work_dir).expanduser().resolve()
    steps: List[Tuple[str, Any, argparse.Namespace]] = [
        ("inventory", make_inventory, argparse.Namespace(input=args.input, work_dir=str(work_dir), slug=args.slug, domain_profile=args.domain_profile, expand_archives=args.expand_archives, hash_limit_mb=args.hash_limit_mb, default_origin=args.default_origin, default_role=args.default_role)),
        ("extract", extract, argparse.Namespace(work_dir=str(work_dir), asr_engine=args.asr_engine, asr_model_size=args.asr_model_size, asr_device=args.asr_device, asr_compute_type=args.asr_compute_type, asr_language=args.asr_language, asr_vad_filter=args.asr_vad_filter, ocr_engine=args.ocr_engine, formula_ocr_engine=args.formula_ocr_engine)),
        ("validate-stage12", validate_stage12, argparse.Namespace(work_dir=str(work_dir), strict=args.strict)),
        ("semantic-distill", semantic_distill, argparse.Namespace(work_dir=str(work_dir), max_main_topics=args.max_main_topics)),
        ("semantic-gate", semantic_gate, argparse.Namespace(work_dir=str(work_dir), strict=args.strict)),
        ("build-ledgers", build_ledgers, argparse.Namespace(work_dir=str(work_dir))),
        ("verify-domain", verify_domain, argparse.Namespace(work_dir=str(work_dir), arc_available=args.arc_available)),
        ("diagram-plan", diagram_plan, argparse.Namespace(work_dir=str(work_dir))),
        ("diagram-build", diagram_build, argparse.Namespace(work_dir=str(work_dir), compile=args.compile_visuals)),
        ("validate-stage34", validate_stage34, argparse.Namespace(work_dir=str(work_dir), strict=args.strict)),
        ("prepare-note", prepare_note, argparse.Namespace(work_dir=str(work_dir))),
        ("handoff", build_handoff, argparse.Namespace(work_dir=str(work_dir))),
    ]
    if args.pdf:
        print("WARN: --pdf is ignored by run-all until deliverables/discussion-note.tex is authored and composition-gate passes. Run render-final --pdf afterwards.")
    last_rc = 0
    for cmd, func, ns in steps:
        print(f"\n=== MDR {cmd} ===")
        rc = int(func(ns))
        update_workflow_manifest(work_dir, cmd, rc, notes="run-all")
        last_rc = rc
        if rc != 0 and not args.continue_on_error:
            print(f"Stopping at {cmd}; pass --continue-on-error to keep drafting after a failed gate.")
            return rc
    return last_rc



LEGACY_LAYOUT_FILES = [
    "references/workflow-contract.md",
    "references/note-writing-contract.md",
    "references/formal-visual-contract.md",
    "references/quality-contract.md",
    "references/01-material-inventory-source-model.md",
    "references/02-multimodal-extraction-correction.md",
    "references/03-question-ledger-topic-status.md",
    "references/04-domain-adaptation-verification.md",
    "references/05-deliverable-writing-contracts.md",
    "references/06-build-render-quality-gate.md",
    "docs/SKILL-stage12-router-patch.md",
    "docs/SKILL-stage34-router-patch.md",
    "docs/SKILL-stage56-router-patch.md",
    "docs/MIGRATION-single-document.md",
    "scripts/inventory_discussion_materials.py",
    "scripts/extract_discussion_materials.py",
    "scripts/build_discussion_ledgers.py",
    "scripts/verify_discussion_domain.py",
    "scripts/build_discussion_deliverables.py",
    "scripts/build_discussion_visuals.py",
    "scripts/quality_gate_discussion_package.py",
    "templates/discussion-record.md",
    "templates/discussion-brief.md",
    "templates/discussion-companion.md",
    "templates/discussion-note.md",
    "templates/topic-section.md",
    "schemas/materials-inventory.schema.json",
    "schemas/extraction-manifest.schema.json",
    "schemas/content-block.schema.json",
    "schemas/discussion-object.schema.json",
    "schemas/topic-map.schema.json",
    "schemas/question-ledger.schema.json",
    "schemas/formal-content-register.schema.json",
    "schemas/diagram-plan.schema.json",
    "schemas/visual-build-report.schema.json",
    "schemas/deliverable-manifest.schema.json",
    "schemas/final-quality-report.schema.json",
    "schemas/workflow-manifest.schema.json",
]


def compact_layout(args: argparse.Namespace) -> int:
    """Archive legacy prompt-surface files after installing the compact single-document layout.

    This command is intentionally conservative: without --apply it only prints what
    would be moved. With --apply, files are moved to docs/archive/compact-layout-<timestamp>/.
    The runtime pipeline is not weakened because scripts/discussion_records.py, the
    policy config, templates, and bundled schema remain in place.
    """
    root = Path(args.repo_root).expanduser().resolve() if args.repo_root else repo_root()
    archive = root / "docs" / "archive" / ("compact-layout-" + _dt.datetime.now().strftime("%Y%m%d-%H%M%S"))
    found = [root / rel for rel in LEGACY_LAYOUT_FILES if (root / rel).exists()]
    if not found:
        print("No legacy layout files found.")
        return 0
    if not args.apply:
        print("Legacy layout files that can be archived:")
        for path in found:
            print("-", path.relative_to(root))
        print("Run again with --apply to move them under docs/archive/.")
        return 0
    archive.mkdir(parents=True, exist_ok=True)
    for path in found:
        rel = path.relative_to(root)
        dest = archive / rel
        dest.parent.mkdir(parents=True, exist_ok=True)
        shutil.move(str(path), str(dest))
        print(f"archived {rel} -> {dest.relative_to(root)}")
    print(f"Archived {len(found)} legacy files under {archive.relative_to(root)}")
    return 0


def doctor(_: argparse.Namespace) -> int:
    tools = ["pdftotext", "pdfinfo", "ffprobe", "ffmpeg", "tesseract", "latexmk", "xelatex", "pdflatex", "kpsewhich"]
    policy = load_policy()
    print("multimodal-discussion-records single-document doctor")
    print(f"Python: {sys.version.split()[0]}")
    if policy.get("policy_missing"):
        print(f"Policy: MISSING ({policy.get('policy_error', 'unknown error')})")
    else:
        print(f"Policy: OK {policy.get('policy_version', 'unknown')} at {policy.get('_policy_path', 'unknown path')}")
    for t in tools:
        print(f"{t}: {'OK' if tool_available(t) else 'missing'}")
    if tool_available("kpsewhich"):
        for pkg in ["tikz-feynman.sty", "feynmp-auto.sty"]:
            code, stdout, stderr = run_cmd(["kpsewhich", pkg], timeout=10)
            print(f"{pkg}: {'OK' if code == 0 and stdout.strip() else 'missing'}")
    print("Remote ASR/OCR/VLM calls: disabled by default")
    print("Final contract: deliverables/discussion-note.tex only; original MDR chapter organization; linked TOC on its own page; LLM-authored prose, script-audited")
    print("Compact layout: one public CLI, semantic distillation, authoring packet, composition gate, TeX-only final note")
    return 0


def add_inventory_args(parser: argparse.ArgumentParser) -> None:
    parser.add_argument("--input", action="append", required=True, help="input file or directory; repeatable")
    parser.add_argument("--work-dir", required=True)
    parser.add_argument("--slug", required=True)
    parser.add_argument("--domain-profile", default="general", choices=DOMAIN_PROFILES)
    parser.add_argument("--expand-archives", action="store_true")
    parser.add_argument("--hash-limit-mb", type=int, default=2048)
    parser.add_argument("--default-origin", default="unknown", choices=DISCUSSION_ORIGINS, help="applied when no sidecar metadata is provided")
    parser.add_argument("--default-role", default="auto", choices=["auto", "discussion", "reference", "draft", "evidence", "code", "data", "derived", "unknown"], help="auto infers from filename/kind")


def build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(description="multimodal-discussion-records thin-router CLI")
    sub = p.add_subparsers(dest="cmd", required=True)
    d = sub.add_parser("doctor")
    d.set_defaults(func=doctor)

    inv = sub.add_parser("inventory")
    add_inventory_args(inv)
    inv.set_defaults(func=make_inventory)

    ex = sub.add_parser("extract")
    ex.add_argument("--work-dir", required=True)
    ex.add_argument("--asr-engine", default="off", choices=["off", "none", "auto", "faster-whisper", "whisper"])
    ex.add_argument("--asr-model-size", default="base")
    ex.add_argument("--asr-device", default="auto")
    ex.add_argument("--asr-compute-type", default="int8")
    ex.add_argument("--asr-language", default="")
    ex.add_argument("--asr-vad-filter", action="store_true", default=True)
    ex.add_argument("--ocr-engine", default="auto", choices=["off", "auto", "tesseract"])
    ex.add_argument("--formula-ocr-engine", default="off")
    ex.set_defaults(func=extract)

    sem = sub.add_parser("semantic-distill", help="compress noisy extraction into curated main topics before ledger/note writing")
    sem.add_argument("--work-dir", required=True)
    sem.add_argument("--max-main-topics", type=int, default=0, help="default comes from policy; ordinary discussions should stay near 5-8 topics")
    sem.set_defaults(func=semantic_distill)

    semg = sub.add_parser("semantic-gate", help="fail early if curated topics are noisy, too many, or unreadable")
    semg.add_argument("--work-dir", required=True)
    semg.add_argument("--strict", action="store_true")
    semg.set_defaults(func=semantic_gate)

    led = sub.add_parser("build-ledgers")
    led.add_argument("--work-dir", required=True)
    led.set_defaults(func=build_ledgers)

    ver = sub.add_parser("verify-domain")
    ver.add_argument("--work-dir", required=True)
    ver.add_argument("--arc-available", action="store_true", help="mark ARC as available in routing plan; no remote calls are made by this script")
    ver.set_defaults(func=verify_domain)

    dplan = sub.add_parser("diagram-plan")
    dplan.add_argument("--work-dir", required=True)
    dplan.set_defaults(func=diagram_plan)

    dbuild = sub.add_parser("diagram-build")
    dbuild.add_argument("--work-dir", required=True)
    dbuild.add_argument("--compile", action="store_true", help="try to compile generated LaTeX diagram sources when a local TeX toolchain is available")
    dbuild.set_defaults(func=diagram_build)

    prep = sub.add_parser("prepare-note", help="prepare LLM authoring packet; does not machine-write final prose")
    prep.add_argument("--work-dir", required=True)
    prep.set_defaults(func=prepare_note)

    bdel = sub.add_parser("build-deliverables", help="compatibility alias for prepare-note; final TeX must be authored separately")
    bdel.add_argument("--work-dir", required=True)
    bdel.set_defaults(func=build_deliverables)

    hand = sub.add_parser("handoff", help="generate low-token LLM context pack, augmentation queue, and research plan")
    hand.add_argument("--work-dir", required=True)
    hand.set_defaults(func=build_handoff)

    cg = sub.add_parser("composition-gate", help="audit final TeX for readability; blocks ledger dumps, placeholders, and scaffold diagrams")
    cg.add_argument("--work-dir", required=True)
    cg.add_argument("--strict", action="store_true")
    cg.set_defaults(func=composition_gate)

    qg = sub.add_parser("quality-gate")
    qg.add_argument("--work-dir", required=True)
    qg.add_argument("--strict", action="store_true")
    qg.set_defaults(func=run_quality_gate)

    rf = sub.add_parser("render-final")
    rf.add_argument("--work-dir", required=True)
    rf.add_argument("--pdf", action="store_true", help="also compile a discussion-note PDF with a local TeX engine when available")
    rf.set_defaults(func=render_final)

    val34 = sub.add_parser("validate-stage34")
    val34.add_argument("--work-dir", required=True)
    val34.add_argument("--strict", action="store_true")
    val34.set_defaults(func=validate_stage34)

    val = sub.add_parser("validate-stage12")
    val.add_argument("--work-dir", required=True)
    val.add_argument("--strict", action="store_true")
    val.set_defaults(func=validate_stage12)

    vall = sub.add_parser("validate-all")
    vall.add_argument("--work-dir", required=True)
    vall.add_argument("--strict", action="store_true")
    vall.set_defaults(func=validate_all)

    compact = sub.add_parser("compact-layout", help="archive legacy prompt-heavy files after installing the compact layout")
    compact.add_argument("--repo-root", default="", help="repository root; defaults to the parent of scripts/")
    compact.add_argument("--apply", action="store_true", help="move legacy files into docs/archive instead of just listing them")
    compact.set_defaults(func=compact_layout)

    run = sub.add_parser("run-all", help="run the standard MDR preparation pipeline through authoring packet generation")
    add_inventory_args(run)
    run.add_argument("--asr-engine", default="off", choices=["off", "none", "auto", "faster-whisper", "whisper"])
    run.add_argument("--asr-model-size", default="base")
    run.add_argument("--asr-device", default="auto")
    run.add_argument("--asr-compute-type", default="int8")
    run.add_argument("--asr-language", default="")
    run.add_argument("--asr-vad-filter", action="store_true", default=True)
    run.add_argument("--ocr-engine", default="auto", choices=["off", "auto", "tesseract"])
    run.add_argument("--formula-ocr-engine", default="off")
    run.add_argument("--arc-available", action="store_true")
    run.add_argument("--max-main-topics", type=int, default=0, help="semantic distillation topic cap; default from policy")
    run.add_argument("--strict", action="store_true", help="make validation warnings block the pipeline")
    run.add_argument("--continue-on-error", action="store_true", help="continue after a failed gate to produce draft artifacts")
    run.add_argument("--compile-visuals", action="store_true", help="try compiling generated LaTeX diagram sources during run-all")
    run.add_argument("--pdf", action="store_true", help="compile single discussion-note PDF at the end when a TeX engine is available")
    run.set_defaults(func=run_pipeline)
    return p


def main(argv: Optional[List[str]] = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)
    rc = int(args.func(args))
    work_dir_value = getattr(args, "work_dir", None)
    if work_dir_value and getattr(args, "cmd", "") != "run-all":
        update_workflow_manifest(Path(work_dir_value).expanduser().resolve(), args.cmd, rc)
    return rc


if __name__ == "__main__":
    raise SystemExit(main())
