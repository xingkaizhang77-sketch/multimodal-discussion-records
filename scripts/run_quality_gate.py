#!/usr/bin/env python3
"""Run the strict multimodal-discussion-records quality gate.

The gate validates the workflow manifest, checks topic plans against all three
Markdown documents, runs the deterministic PDF builder, and audits the built
PDFs. When a gate fails it writes an actionable repair request. A host may
optionally provide a safe repair command; the gate invokes it at most the
configured number of times and then re-runs the full gate.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import re
import shlex
import shutil
import subprocess
import sys
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Optional, Sequence


TOPIC_RE = re.compile(
    r"<!--\s*topic-id:\s*([a-z0-9][a-z0-9._-]*)\s*-->\s*\n(#{1,6})\s+(.+?)\s*$",
    re.IGNORECASE | re.MULTILINE,
)
HEADING_RE = re.compile(r"^(#{1,6})\s+(.+?)\s*$", re.MULTILINE)
CONTENT_MODE_RE = re.compile(
    r"<!--\s*content-mode:\s*([a-z][a-z0-9-]*(?:\s*,\s*[a-z][a-z0-9-]*)*)\s*-->",
    re.IGNORECASE,
)
IMAGE_RE = re.compile(r"!\[[^\]]*\]\(([^)]+)\)")
IMAGE_WITH_ATTR_RE = re.compile(
    r"!\[([^\]]*)\]\(([^)]+)\)\s*(\{[^}\n]*\})?"
)
WIDTH_PERCENT_RE = re.compile(
    r"\bwidth\s*=\s*[\"']?(\d+(?:\.\d+)?)%[\"']?", re.IGNORECASE
)
PLACEHOLDER_RE = re.compile(
    r"<(?:讨论标题|整理者|核心工作线|原话|保守转写|具体|anchor|来源|文件名|区域|"
    r"讨论标题|topic|标题|日期|YYYY-MM-DD)[^>\n]*>",
    re.IGNORECASE,
)
PRIMARY_STEMS = ("discussion-record", "discussion-brief", "discussion-companion")
FORMAL_MODES = {"equations", "code", "data", "decision", "design"}
ALLOWED_PROFILES = {"general", "physics"}
ALLOWED_VISUAL_NEEDS = {"required", "not-needed"}
FORMAL_VISUAL_KINDS = {"feynman-diagram"}
FEYNMAN_TOOLS = {"tikz-feynman", "feynmp-auto"}
VALID_DOCUMENT_STEMS = set(PRIMARY_STEMS)
SOURCE_PROVENANCE_MARKER = "% generated-by: multimodal-discussion-records"


def now_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


def meaningful_chars(value: Any) -> int:
    return len(re.sub(r"\s+", "", str(value or "")))


def read_json(path: Path) -> Any:
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except FileNotFoundError:
        raise ValueError(f"missing {path.name}")
    except json.JSONDecodeError as exc:
        raise ValueError(f"{path.name} is not valid JSON: {exc}") from exc


def split_topic_blocks(text: str) -> dict[str, str]:
    matches = list(TOPIC_RE.finditer(text))
    headings = list(HEADING_RE.finditer(text))
    result: dict[str, str] = {}
    for match in matches:
        topic_id = match.group(1).lower()
        level = len(match.group(2))
        end = len(text)
        for heading in headings:
            if heading.start() < match.end():
                continue
            if len(heading.group(1)) <= level:
                end = heading.start()
                break
        result[topic_id] = text[match.start() : end]
    return result


def parse_document(path: Path) -> tuple[list[str], dict[str, set[str]], dict[str, str]]:
    text = path.read_text(encoding="utf-8", errors="replace")
    blocks = split_topic_blocks(text)
    topic_ids = list(blocks)
    modes: dict[str, set[str]] = {}
    for topic_id, block in blocks.items():
        found = CONTENT_MODE_RE.findall(block)
        if len(found) == 1:
            modes[topic_id] = {item.strip().lower() for item in found[0].split(",")}
        else:
            modes[topic_id] = set()
    return topic_ids, modes, blocks


def normalized_reference_set(values: Any) -> set[str]:
    if not isinstance(values, list):
        return set()
    normalized: set[str] = set()
    for value in values:
        item = str(value).replace("\\", "/").strip().lstrip("./")
        if item:
            normalized.add(item)
            normalized.add(Path(item).name)
    return normalized


def required_reference_files(skill_dir: Path) -> set[str]:
    required = {"SKILL.md"}
    required.update(
        f"references/{path.name}" for path in sorted((skill_dir / "references").glob("*.md"))
    )
    return required


def normalize_image_target(raw: str) -> str:
    value = raw.strip().replace("\\", "/")
    if value.startswith("<") and ">" in value:
        return value[1 : value.index(">")]
    if " \"" in value:
        value = value.split(" \"", 1)[0]
    if " '" in value:
        value = value.split(" '", 1)[0]
    return value.strip()


def safe_relative_output_path(output_dir: Path, raw: Any) -> tuple[str, Optional[Path]]:
    value = str(raw or "").strip().replace("\\", "/")
    if not value:
        return "", None
    candidate = Path(value)
    if candidate.is_absolute() or ".." in candidate.parts:
        return value, None
    resolved = (output_dir / candidate).resolve()
    try:
        resolved.relative_to(output_dir.resolve())
    except ValueError:
        return value, None
    return value, resolved


def sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def audit_visual_manifest(
    manifest: dict[str, Any],
    output_dir: Path,
    profile: str,
    record_ids: list[str],
    documents: dict[str, tuple[list[str], dict[str, set[str]], dict[str, str]]],
    plan_by_id: dict[str, dict[str, Any]],
) -> list[str]:
    issues: list[str] = []
    visuals = manifest.get("visuals")
    if not isinstance(visuals, dict):
        return ["visuals must be an object"]
    if visuals.get("scan_complete") is not True:
        issues.append("visuals.scan_complete must be true after deciding all explanatory visuals")
    raw_items = visuals.get("items")
    if not isinstance(raw_items, list):
        issues.append("visuals.items must be a list")
        raw_items = []

    embedded_by_doc: dict[str, set[str]] = {stem: set() for stem in PRIMARY_STEMS}
    embedded_by_topic_doc: dict[tuple[str, str], set[str]] = {}
    for stem in PRIMARY_STEMS:
        for topic_id, block in documents[stem][2].items():
            targets: set[str] = set()
            for _, raw, _ in IMAGE_WITH_ATTR_RE.findall(block):
                target = normalize_image_target(raw)
                targets.add(target)
                embedded_by_doc[stem].add(target)
            embedded_by_topic_doc[(topic_id, stem)] = targets

    by_id: dict[str, dict[str, Any]] = {}
    by_rendered: dict[str, dict[str, Any]] = {}
    feynman_items: list[dict[str, Any]] = []
    explanatory_root = (output_dir / "assets/figures/explanatory").resolve()

    for index, item in enumerate(raw_items):
        if not isinstance(item, dict):
            issues.append(f"visuals.items[{index}] must be an object")
            continue
        visual_id = str(item.get("visual_id", "")).strip()
        if meaningful_chars(visual_id) < 3:
            issues.append(f"visuals.items[{index}] is missing visual_id")
            continue
        if visual_id in by_id:
            issues.append(f"visuals.items contains duplicate visual_id {visual_id}")
        by_id[visual_id] = item
        topic_id = str(item.get("topic_id", "")).strip().lower()
        if topic_id not in record_ids:
            issues.append(f"visual {visual_id}: topic_id must match a document topic")
        kind = str(item.get("kind", "")).strip().lower()
        if meaningful_chars(kind) < 3:
            issues.append(f"visual {visual_id}: kind is required")
        if not isinstance(item.get("required"), bool):
            issues.append(f"visual {visual_id}: required must be true or false")
        if meaningful_chars(item.get("caption_summary")) < 8:
            issues.append(f"visual {visual_id}: caption_summary is too short")
        if item.get("review_complete") is not True:
            issues.append(f"visual {visual_id}: review_complete must be true after PDF inspection")

        rendered_rel, rendered_path = safe_relative_output_path(output_dir, item.get("rendered_path"))
        if not rendered_rel or rendered_path is None:
            issues.append(f"visual {visual_id}: rendered_path must be a safe relative path")
        else:
            try:
                rendered_path.relative_to(explanatory_root)
            except ValueError:
                issues.append(
                    f"visual {visual_id}: rendered_path must be under assets/figures/explanatory/"
                )
            if rendered_rel in by_rendered:
                issues.append(f"visuals.items contains duplicate rendered_path {rendered_rel}")
            by_rendered[rendered_rel] = item

        used_in_raw = item.get("used_in")
        if not isinstance(used_in_raw, list) or not used_in_raw:
            issues.append(f"visual {visual_id}: used_in must list at least one main document")
            used_in: set[str] = set()
        else:
            used_in = {str(value).strip() for value in used_in_raw}
            invalid = sorted(used_in - VALID_DOCUMENT_STEMS)
            if invalid:
                issues.append(
                    f"visual {visual_id}: used_in contains invalid document stems: {', '.join(invalid)}"
                )
        for stem in sorted(used_in & VALID_DOCUMENT_STEMS):
            if rendered_rel and rendered_rel not in embedded_by_doc[stem]:
                issues.append(
                    f"visual {visual_id}: {stem}.md does not embed declared rendered_path {rendered_rel}"
                )

        if kind == "feynman-diagram":
            feynman_items.append(item)
            if profile != "physics":
                issues.append(f"visual {visual_id}: Feynman diagrams require domain_profile=physics")
            tool = str(item.get("source_tool", "")).strip().lower()
            if tool not in FEYNMAN_TOOLS:
                issues.append(
                    f"visual {visual_id}: source_tool must be tikz-feynman or feynmp-auto"
                )
            source_rel, source_path = safe_relative_output_path(output_dir, item.get("source_path"))
            if not source_rel or source_path is None:
                issues.append(f"visual {visual_id}: source_path must be a safe relative .tex path")
            else:
                try:
                    source_path.relative_to(explanatory_root)
                except ValueError:
                    issues.append(
                        f"visual {visual_id}: source_path must be under assets/figures/explanatory/"
                    )
                if source_path.suffix.lower() != ".tex":
                    issues.append(f"visual {visual_id}: Feynman source_path must end in .tex")
                if not source_path.exists() or source_path.stat().st_size == 0:
                    issues.append(f"visual {visual_id}: retained Feynman source is missing or empty")
                else:
                    text = source_path.read_text(encoding="utf-8", errors="replace")
                    if SOURCE_PROVENANCE_MARKER not in text[:500]:
                        issues.append(
                            f"visual {visual_id}: source lacks the generated-by provenance marker"
                        )
                    if tool == "tikz-feynman" and (
                        "tikz-feynman" not in text
                        or ("\\feynmandiagram" not in text and "\\begin{feynman}" not in text)
                    ):
                        issues.append(
                            f"visual {visual_id}: source does not contain a tikz-feynman diagram"
                        )
                    if tool == "feynmp-auto" and (
                        "feynmp-auto" not in text
                        or "\\begin{fmffile}" not in text
                        or "\\begin{fmfgraph" not in text
                    ):
                        issues.append(
                            f"visual {visual_id}: source does not contain a feynmp-auto diagram"
                        )
            if rendered_path is not None and rendered_path.suffix.lower() != ".pdf":
                issues.append(
                    f"visual {visual_id}: final Feynman artifact must be vector PDF, not a hand-drawn raster"
                )

    for stem, targets in embedded_by_doc.items():
        for target in sorted(targets):
            if "/assets/figures/explanatory/" in f"/{target}" or target.startswith(
                "assets/figures/explanatory/"
            ):
                if target not in by_rendered:
                    issues.append(
                        f"{stem}.md embeds explanatory figure {target} but it is absent from visuals.items"
                    )

    for topic_id, entry in plan_by_id.items():
        visual_need = str(entry.get("visual_need", "")).lower()
        kinds_raw = entry.get("required_visual_kinds")
        docs_raw = entry.get("visual_required_in")
        if not isinstance(kinds_raw, list):
            issues.append(f"topic_plan {topic_id}: required_visual_kinds must be a list")
            kinds: set[str] = set()
        else:
            kinds = {str(value).strip().lower() for value in kinds_raw if str(value).strip()}
        if not isinstance(docs_raw, list):
            issues.append(f"topic_plan {topic_id}: visual_required_in must be a list")
            required_docs: set[str] = set()
        else:
            required_docs = {str(value).strip() for value in docs_raw if str(value).strip()}
        invalid_docs = sorted(required_docs - VALID_DOCUMENT_STEMS)
        if invalid_docs:
            issues.append(
                f"topic_plan {topic_id}: visual_required_in has invalid stems: {', '.join(invalid_docs)}"
            )
        if visual_need == "required":
            if not kinds:
                issues.append(
                    f"topic_plan {topic_id}: visual_need=required needs required_visual_kinds"
                )
            if not required_docs:
                issues.append(
                    f"topic_plan {topic_id}: visual_need=required needs visual_required_in"
                )
            matching = [
                item
                for item in raw_items
                if isinstance(item, dict)
                and str(item.get("topic_id", "")).strip().lower() == topic_id
                and item.get("required") is True
            ]
            for kind in sorted(kinds):
                kind_items = [
                    item for item in matching if str(item.get("kind", "")).strip().lower() == kind
                ]
                if not kind_items:
                    issues.append(
                        f"topic_plan {topic_id}: no required visual item of kind {kind} is declared"
                    )
                    continue
                for stem in sorted(required_docs & VALID_DOCUMENT_STEMS):
                    if not any(
                        str(item.get("rendered_path", "")).strip().replace("\\", "/")
                        in embedded_by_topic_doc.get((topic_id, stem), set())
                        for item in kind_items
                    ):
                        issues.append(
                            f"topic_plan {topic_id}: {stem}.md must embed a required {kind} visual"
                        )
        elif kinds or required_docs:
            issues.append(
                f"topic_plan {topic_id}: visual_need=not-needed requires empty required_visual_kinds and visual_required_in"
            )

    physics = manifest.get("physics")
    feynman_involved = physics.get("feynman_diagrams_involved") if isinstance(physics, dict) else None
    if not isinstance(feynman_involved, bool):
        issues.append("physics.feynman_diagrams_involved must be true or false")
    elif bool(feynman_items) != feynman_involved:
        issues.append(
            "physics.feynman_diagrams_involved must match whether visuals.items declares Feynman diagrams"
        )

    return issues


def audit_visual_build_report(output_dir: Path) -> list[str]:
    issues: list[str] = []
    manifest_path = output_dir / "workflow-manifest.json"
    if not manifest_path.exists():
        return issues
    try:
        manifest = read_json(manifest_path)
    except ValueError as exc:
        return [str(exc)]
    if not isinstance(manifest, dict):
        return ["workflow-manifest.json must contain an object"]
    visuals = manifest.get("visuals")
    raw_items = visuals.get("items") if isinstance(visuals, dict) else []
    formal_items = [
        item
        for item in raw_items
        if isinstance(item, dict)
        and str(item.get("kind", "")).strip().lower() in FORMAL_VISUAL_KINDS
    ]
    if not formal_items:
        return issues
    report_path = output_dir / "visual-build-report.json"
    try:
        report = read_json(report_path)
    except ValueError as exc:
        return [str(exc)]
    if not isinstance(report, dict):
        return ["visual-build-report.json must contain an object"]
    if report.get("status") != "passed":
        issues.append("visual-build-report.json latest status must be passed")
    if str(report.get("skill_version")) != "2.5.0":
        issues.append("visual-build-report.json skill_version must be 2.5.0")
    report_items_raw = report.get("items")
    report_items = {
        str(item.get("visual_id", "")).strip(): item
        for item in report_items_raw
        if isinstance(item, dict)
    } if isinstance(report_items_raw, list) else {}
    for item in formal_items:
        visual_id = str(item.get("visual_id", "")).strip()
        built = report_items.get(visual_id)
        if not built:
            issues.append(f"formal visual {visual_id} has no successful build-report entry")
            continue
        if built.get("status") != "built":
            issues.append(f"formal visual {visual_id} build status is not built")
        source_rel, source_path = safe_relative_output_path(output_dir, item.get("source_path"))
        rendered_rel, rendered_path = safe_relative_output_path(output_dir, item.get("rendered_path"))
        if source_path is None or rendered_path is None:
            continue
        if not source_path.exists() or not rendered_path.exists():
            issues.append(f"formal visual {visual_id} source or rendered artifact is missing")
            continue
        if built.get("source_path") != source_rel or built.get("rendered_path") != rendered_rel:
            issues.append(f"formal visual {visual_id} report paths do not match workflow manifest")
        if built.get("source_tool") != str(item.get("source_tool", "")).strip().lower():
            issues.append(f"formal visual {visual_id} report tool does not match workflow manifest")
        if built.get("source_sha256") != sha256_file(source_path):
            issues.append(f"formal visual {visual_id} source changed after it was rendered")
        if built.get("rendered_sha256") != sha256_file(rendered_path):
            issues.append(f"formal visual {visual_id} rendered PDF does not match its build report")
    return issues


def audit_manifest_and_sources(output_dir: Path, skill_dir: Path) -> list[str]:
    issues: list[str] = []
    manifest_path = output_dir / "workflow-manifest.json"
    try:
        manifest = read_json(manifest_path)
    except ValueError as exc:
        return [str(exc)]
    if not isinstance(manifest, dict):
        return ["workflow-manifest.json must contain a JSON object"]

    if str(manifest.get("schema_version")) != "1.1":
        issues.append("workflow-manifest.json schema_version must be 1.1")
    if str(manifest.get("skill_version")) != "2.5.0":
        issues.append("workflow-manifest.json skill_version must be 2.5.0")

    profile = str(manifest.get("domain_profile", "")).lower()
    if profile not in ALLOWED_PROFILES:
        issues.append("domain_profile must be general or physics")

    materials = manifest.get("materials")
    if not isinstance(materials, dict):
        issues.append("materials must be an object")
        materials = {}
    for key in ("inventory_complete", "all_relevant_materials_read", "extraction_review_complete"):
        if materials.get(key) is not True:
            issues.append(f"materials.{key} must be true before drafting is considered complete")

    source_rows = materials.get("sources")
    if not isinstance(source_rows, list) or not source_rows:
        issues.append("materials.sources must be a non-empty inventory of actual inputs")
        source_rows = []
    source_ids: set[str] = set()
    for index, source in enumerate(source_rows):
        if not isinstance(source, dict):
            issues.append(f"materials.sources[{index}] must be an object")
            continue
        source_id = str(source.get("source_id", "")).strip()
        if meaningful_chars(source_id) < 2:
            issues.append(f"materials.sources[{index}] is missing source_id")
        elif source_id in source_ids:
            issues.append(f"materials.sources contains duplicate source_id {source_id}")
        else:
            source_ids.add(source_id)
        if meaningful_chars(source.get("label")) < 3:
            issues.append(f"materials.sources[{index}] needs a recognizable label")
        if meaningful_chars(source.get("kind")) < 2:
            issues.append(f"materials.sources[{index}] needs a source kind")
        relevant = source.get("relevant")
        if not isinstance(relevant, bool):
            issues.append(f"materials.sources[{index}].relevant must be true or false")
            continue
        if relevant:
            if source.get("read_complete") is not True:
                issues.append(f"materials source {source_id or index}: read_complete must be true")
            if source.get("review_complete") is not True:
                issues.append(f"materials source {source_id or index}: review_complete must be true")
            if meaningful_chars(source.get("coverage_note")) < 8:
                issues.append(
                    f"materials source {source_id or index}: coverage_note must state what was read or extracted"
                )
        elif meaningful_chars(source.get("exclusion_reason")) < 8:
            issues.append(
                f"materials source {source_id or index}: irrelevant/excluded material needs a specific exclusion_reason"
            )

    read_refs = normalized_reference_set(manifest.get("references_read"))
    missing_refs: list[str] = []
    for required in sorted(required_reference_files(skill_dir)):
        if required not in read_refs and Path(required).name not in read_refs:
            missing_refs.append(required)
    if missing_refs:
        issues.append(
            "references_read does not cover all required Skill references: "
            + ", ".join(missing_refs)
        )

    questions = manifest.get("questions")
    if not isinstance(questions, dict):
        issues.append("questions must be an object")
        questions = {}
    if questions.get("explicit_scan_complete") is not True:
        issues.append("questions.explicit_scan_complete must be true")
    if questions.get("implicit_scan_complete") is not True:
        issues.append("questions.implicit_scan_complete must be true")

    named_objects = manifest.get("named_objects")
    if not isinstance(named_objects, dict) or named_objects.get("scan_complete") is not True:
        issues.append("named_objects.scan_complete must be true")

    documents: dict[str, tuple[list[str], dict[str, set[str]], dict[str, str]]] = {}
    for stem in PRIMARY_STEMS:
        path = output_dir / f"{stem}.md"
        if not path.exists():
            issues.append(f"missing {path.name}")
            continue
        text = path.read_text(encoding="utf-8", errors="replace")
        placeholders = sorted(set(PLACEHOLDER_RE.findall(text)))
        if placeholders:
            issues.append(f"{path.name} still contains starter placeholders: {', '.join(placeholders[:5])}")
        documents[stem] = parse_document(path)

    if len(documents) != len(PRIMARY_STEMS):
        return issues

    record_ids = documents["discussion-record"][0]
    for stem in PRIMARY_STEMS[1:]:
        if documents[stem][0] != record_ids:
            issues.append(f"{stem}.md topic-id order does not match discussion-record.md")

    topic_plan = manifest.get("topic_plan")
    if not isinstance(topic_plan, list) or not topic_plan:
        issues.append("topic_plan must be a non-empty list")
        topic_plan = []
    plan_by_id: dict[str, dict[str, Any]] = {}
    for index, entry in enumerate(topic_plan):
        if not isinstance(entry, dict):
            issues.append(f"topic_plan[{index}] must be an object")
            continue
        topic_id = str(entry.get("topic_id", "")).lower().strip()
        if not topic_id:
            issues.append(f"topic_plan[{index}] is missing topic_id")
            continue
        if topic_id in plan_by_id:
            issues.append(f"topic_plan contains duplicate topic_id {topic_id}")
        plan_by_id[topic_id] = entry

    if set(plan_by_id) != set(record_ids):
        issues.append(
            "topic_plan IDs must exactly match the three-document topic IDs; "
            f"plan={sorted(plan_by_id)}, documents={record_ids}"
        )

    for topic_id in record_ids:
        entry = plan_by_id.get(topic_id)
        if not entry:
            continue
        if entry.get("implicit_question_scan_complete") is not True:
            issues.append(f"topic_plan {topic_id}: implicit_question_scan_complete must be true")
        if entry.get("named_object_scan_complete") is not True:
            issues.append(f"topic_plan {topic_id}: named_object_scan_complete must be true")
        if entry.get("topic_actions_required") is not True:
            issues.append(
                f"topic_plan {topic_id}: topic_actions_required must be true for discussion-record"
            )
        if entry.get("topic_actions_review_complete") is not True:
            issues.append(
                f"topic_plan {topic_id}: topic_actions_review_complete must be true after "
                "deriving this chapter's To do list / 后续行动 table"
            )

        required_modes_raw = entry.get("required_content_modes")
        if not isinstance(required_modes_raw, list) or not required_modes_raw:
            issues.append(f"topic_plan {topic_id}: required_content_modes must be non-empty")
            required_modes: set[str] = set()
        else:
            required_modes = {str(item).lower().strip() for item in required_modes_raw}
        record_modes = documents["discussion-record"][1].get(topic_id, set())
        if not required_modes.issubset(record_modes):
            issues.append(
                f"discussion-record.md topic {topic_id} omits planned content modes: "
                + ", ".join(sorted(required_modes - record_modes))
            )
        inherited_formal = required_modes & FORMAL_MODES
        for stem in ("discussion-brief", "discussion-companion"):
            doc_modes = documents[stem][1].get(topic_id, set())
            if not inherited_formal.issubset(doc_modes):
                issues.append(
                    f"{stem}.md topic {topic_id} omits formal modes needed by the topic plan: "
                    + ", ".join(sorted(inherited_formal - doc_modes))
                )

        formal_problem = entry.get("formal_problem")
        if not isinstance(formal_problem, bool):
            issues.append(f"topic_plan {topic_id}: formal_problem must be true or false")
        if profile == "physics" and formal_problem is True and "equations" not in required_modes:
            issues.append(
                f"topic_plan {topic_id}: physics formal_problem=true requires equations mode"
            )
        if profile == "physics" and formal_problem is False and meaningful_chars(
            entry.get("formal_problem_reason")
        ) < 8:
            issues.append(
                f"topic_plan {topic_id}: explain why a physics topic does not require formal equations"
            )

        visual_need = str(entry.get("visual_need", "")).lower()
        if visual_need not in ALLOWED_VISUAL_NEEDS:
            issues.append(
                f"topic_plan {topic_id}: visual_need must be required or not-needed"
            )
        if meaningful_chars(entry.get("visual_reason")) < 8:
            issues.append(f"topic_plan {topic_id}: visual_reason is too short")
        if not isinstance(entry.get("required_visual_kinds"), list):
            issues.append(f"topic_plan {topic_id}: required_visual_kinds must be a list")
        if not isinstance(entry.get("visual_required_in"), list):
            issues.append(f"topic_plan {topic_id}: visual_required_in must be a list")
        if visual_need == "required":
            explanatory_figures: list[tuple[str, str, str, str]] = []
            for stem in PRIMARY_STEMS:
                block = documents[stem][2].get(topic_id, "")
                for alt, raw, attrs in IMAGE_WITH_ATTR_RE.findall(block):
                    target = raw.strip().replace("\\", "/")
                    if "/explanatory/" in f"/{target}":
                        explanatory_figures.append((stem, alt.strip(), target, attrs or ""))
            if not explanatory_figures:
                issues.append(
                    f"topic_plan {topic_id}: visual_need=required but no explanatory figure is embedded"
                )
            else:
                if not any(meaningful_chars(alt) >= 8 for _, alt, _, _ in explanatory_figures):
                    issues.append(
                        f"topic_plan {topic_id}: explanatory figure needs a substantive caption/alt text"
                    )
                readable_width = False
                for _, _, _, attrs in explanatory_figures:
                    match = WIDTH_PERCENT_RE.search(attrs)
                    if match and 55 <= float(match.group(1)) <= 100:
                        readable_width = True
                        break
                if not readable_width:
                    issues.append(
                        f"topic_plan {topic_id}: explanatory figure must declare a readable width "
                        "between 55% and 100%, for example {width=85%}"
                    )

    issues.extend(
        audit_visual_manifest(
            manifest, output_dir, profile, record_ids, documents, plan_by_id
        )
    )

    physics = manifest.get("physics")
    if not isinstance(physics, dict):
        issues.append("physics must be an object")
        physics = {}
    enabled = physics.get("enabled")
    if enabled is not (profile == "physics"):
        issues.append("physics.enabled must match domain_profile == physics")
    paper_involved = physics.get("paper_or_arxiv_involved")
    if not isinstance(paper_involved, bool):
        issues.append("physics.paper_or_arxiv_involved must be true or false")

    tools = manifest.get("tools")
    arc = tools.get("arc") if isinstance(tools, dict) else None
    if not isinstance(arc, dict):
        issues.append("tools.arc must be an object")
        arc = {}
    if profile == "physics" and paper_involved is True:
        if arc.get("triggered") is not True:
            issues.append("physics paper/arXiv work must set tools.arc.triggered=true")
        available = arc.get("available")
        if not isinstance(available, bool):
            issues.append("tools.arc.available must be checked and set to true or false")
        opted_out = arc.get("user_opted_out") is True
        if available is True and not opted_out:
            if arc.get("used") is not True:
                issues.append(
                    "ARC is available for a physics paper/arXiv task and must be used before fallback"
                )
            evidence_ids = arc.get("evidence_ids")
            if not isinstance(evidence_ids, list) or not any(
                meaningful_chars(value) >= 2 for value in evidence_ids
            ):
                issues.append("tools.arc.evidence_ids must record ARC-derived evidence anchors")
        elif available is False or opted_out:
            if meaningful_chars(arc.get("decision")) < 12:
                issues.append("tools.arc.decision must give the specific fallback or opt-out reason")
    if arc.get("used") is True and meaningful_chars(arc.get("decision")) < 8:
        issues.append("tools.arc.decision must summarize what ARC was used for")

    return issues


def run_builder(
    output_dir: Path,
    skill_dir: Path,
    brief_min_pages: int,
    brief_max_pages: int,
    brief_max_ratio: float,
) -> tuple[int, str]:
    command = [
        sys.executable,
        str(skill_dir / "scripts/build_discussion_package.py"),
        str(output_dir),
        "--brief-min-pages",
        str(brief_min_pages),
        "--brief-max-pages",
        str(brief_max_pages),
        "--brief-max-ratio",
        str(brief_max_ratio),
    ]
    completed = subprocess.run(
        command,
        cwd=str(output_dir),
        text=True,
        stdout=subprocess.PIPE,
        stderr=subprocess.STDOUT,
        check=False,
    )
    return completed.returncode, completed.stdout or ""


def page_has_images(page: Any) -> bool:
    try:
        resources = page.get("/Resources") or {}
        xobjects = resources.get("/XObject") or {}
        for _, obj in xobjects.get_object().items():
            if obj.get_object().get("/Subtype") == "/Image":
                return True
    except Exception:
        return False
    return False


def audit_pdf_rendering(output_dir: Path) -> list[str]:
    issues: list[str] = []
    report_path = output_dir / "build-report.json"
    try:
        report = read_json(report_path)
    except ValueError as exc:
        return [str(exc)]
    documents = report.get("documents") if isinstance(report, dict) else None
    if not isinstance(documents, dict):
        return ["build-report.json does not contain documents"]

    for stem in PRIMARY_STEMS:
        data = documents.get(stem)
        if not isinstance(data, dict):
            issues.append(f"build-report.json is missing audit data for {stem}")
            continue
        audits = data.get("document_audit") or data.get("companion_audit") or []
        if not audits:
            issues.append(f"{stem}: strict document audit is missing from build-report.json")
        for topic in audits:
            if isinstance(topic, dict) and topic.get("warnings"):
                issues.append(
                    f"{stem} topic {topic.get('id')}: unresolved quality warnings: "
                    + "; ".join(str(item) for item in topic.get("warnings", []))
                )

        pdf_path = output_dir / f"{stem}.pdf"
        if not pdf_path.exists() or pdf_path.stat().st_size == 0:
            issues.append(f"missing or empty {pdf_path.name}")
            continue
        try:
            from pypdf import PdfReader

            reader = PdfReader(str(pdf_path))
            for page_number, page in enumerate(reader.pages, start=1):
                text = re.sub(r"\s+", "", page.extract_text() or "")
                if len(text) < 8 and not page_has_images(page):
                    issues.append(f"{pdf_path.name} page {page_number} appears blank or nearly blank")
        except Exception as exc:
            issues.append(f"unable to audit {pdf_path.name} with pypdf: {exc}")

    pdftoppm = shutil.which("pdftoppm")
    if not pdftoppm:
        issues.append("pdftoppm is unavailable; full-page render audit could not run")
        return issues

    render_root = output_dir / ".quality-gate-render"
    if render_root.exists():
        shutil.rmtree(render_root)
    render_root.mkdir(parents=True)
    try:
        try:
            from PIL import Image, ImageChops
        except Exception:
            Image = None  # type: ignore
            ImageChops = None  # type: ignore
        for stem in PRIMARY_STEMS:
            pdf_path = output_dir / f"{stem}.pdf"
            stem_dir = render_root / stem
            stem_dir.mkdir()
            completed = subprocess.run(
                [pdftoppm, "-png", "-r", "72", str(pdf_path), str(stem_dir / "page")],
                cwd=str(output_dir),
                text=True,
                stdout=subprocess.PIPE,
                stderr=subprocess.STDOUT,
                check=False,
            )
            if completed.returncode != 0:
                issues.append(f"{pdf_path.name} failed full-page rendering: {completed.stdout[-500:]}")
                continue
            pages = sorted(stem_dir.glob("page-*.png"))
            if not pages:
                issues.append(f"{pdf_path.name} produced no rendered pages")
                continue
            if Image is not None and ImageChops is not None:
                for page_path in pages:
                    with Image.open(page_path).convert("RGB") as image:
                        white = Image.new("RGB", image.size, "white")
                        bbox = ImageChops.difference(image, white).getbbox()
                        if bbox is None:
                            issues.append(f"{pdf_path.name} {page_path.stem} rendered completely blank")
                            continue
                        content_area = max(1, (bbox[2] - bbox[0]) * (bbox[3] - bbox[1]))
                        page_area = max(1, image.width * image.height)
                        if content_area / page_area < 0.001:
                            issues.append(f"{pdf_path.name} {page_path.stem} rendered nearly blank")
    finally:
        shutil.rmtree(render_root, ignore_errors=True)
    return issues


def load_report(path: Path) -> dict[str, Any]:
    if not path.exists():
        return {"schema_version": "1.0", "attempts": []}
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
        if isinstance(data, dict) and isinstance(data.get("attempts"), list):
            return data
    except Exception:
        pass
    return {"schema_version": "1.0", "attempts": []}


def append_attempt(
    report_path: Path,
    *,
    status: str,
    stage: str,
    issues: list[str],
    output: str,
) -> dict[str, Any]:
    report = load_report(report_path)
    attempts = report.setdefault("attempts", [])
    attempts.append(
        {
            "attempt": len(attempts) + 1,
            "timestamp": now_iso(),
            "status": status,
            "stage": stage,
            "issues": issues,
            "command_output_tail": "\n".join(output.splitlines()[-120:]),
        }
    )
    report["generated_at"] = now_iso()
    report["status"] = status
    report["latest_stage"] = stage
    report_path.write_text(
        json.dumps(report, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
    )
    return report


def write_repair_request(path: Path, stage: str, issues: list[str]) -> None:
    lines = [
        "# 讨论整理包修订请求",
        "",
        f"质量门禁未通过，失败阶段：`{stage}`。",
        "",
        "必须修订正文、问题台账、来源映射或 workflow manifest 中的真实缺口；不要只为了通过检查而添加空标记。修订后重新运行完整质量门禁。",
        "",
        "## 需要修复",
        "",
    ]
    lines.extend(f"- {issue}" for issue in issues)
    lines.extend(
        [
            "",
            "## 修订原则",
            "",
            "- 保持三份文档的 topic-id、事实状态和问题映射一致；",
            "- 公式、代码、数据、图示和来源标记必须对应实际内容；",
            "- 若涉及物理论文且 ARC 可用，先按 ARC 自身规则读取并记录结果；",
            "- 正式领域图必须保留可编译图源，并由声明工具生成正文实际引用的产物；",
            "- 修订后重新构建并检查 PDF，而不是只修改 Markdown 标记。",
            "",
        ]
    )
    path.write_text("\n".join(lines), encoding="utf-8")


def run_repair_command(command_template: str, output_dir: Path, repair_request: Path) -> tuple[int, str]:
    formatted = command_template.replace("{output_dir}", str(output_dir)).replace(
        "{repair_request}", str(repair_request)
    )
    command = shlex.split(formatted)
    if not command:
        return 1, "repair command is empty"
    env = os.environ.copy()
    env["DISCUSSION_OUTPUT_DIR"] = str(output_dir)
    env["DISCUSSION_REPAIR_REQUEST"] = str(repair_request)
    completed = subprocess.run(
        command,
        cwd=str(output_dir),
        env=env,
        text=True,
        stdout=subprocess.PIPE,
        stderr=subprocess.STDOUT,
        check=False,
    )
    return completed.returncode, completed.stdout or ""


def gate_once(
    output_dir: Path,
    skill_dir: Path,
    brief_min_pages: int,
    brief_max_pages: int,
    brief_max_ratio: float,
) -> tuple[bool, str, list[str], str]:
    issues = audit_manifest_and_sources(output_dir, skill_dir)
    if issues:
        return False, "workflow-preflight", issues, ""

    returncode, output = run_builder(
        output_dir, skill_dir, brief_min_pages, brief_max_pages, brief_max_ratio
    )
    if returncode != 0:
        all_lines = [line.strip() for line in output.splitlines() if line.strip()]
        error_lines = [line for line in all_lines if line.startswith("ERROR:")]
        if error_lines:
            builder_issues = error_lines[-12:]
        else:
            builder_issues = all_lines[-3:] or ["builder returned a non-zero exit code"]
        return False, "build-and-contracts", builder_issues, output

    visual_issues = audit_visual_build_report(output_dir)
    if visual_issues:
        return False, "formal-visual-provenance", visual_issues, output

    pdf_issues = audit_pdf_rendering(output_dir)
    if pdf_issues:
        return False, "pdf-and-audit", pdf_issues, output
    return True, "complete", [], output


def parse_args(argv: Optional[Sequence[str]] = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser()
    parser.add_argument("output_dir", type=Path)
    parser.add_argument("--brief-min-pages", type=int, default=4)
    parser.add_argument("--brief-max-pages", type=int, default=8)
    parser.add_argument("--brief-max-ratio", type=float, default=0.5)
    parser.add_argument(
        "--repair-command",
        default=None,
        help=(
            "optional safe host command that edits the package after a failed gate; "
            "supports {output_dir} and {repair_request} placeholders"
        ),
    )
    parser.add_argument(
        "--max-repair-attempts",
        type=int,
        default=1,
        help="maximum automatic repair-command invocations; default 1",
    )
    return parser.parse_args(argv)


def main(argv: Optional[Sequence[str]] = None) -> int:
    args = parse_args(argv)
    if args.max_repair_attempts < 0:
        print("ERROR: --max-repair-attempts must be non-negative", file=sys.stderr)
        return 2
    if args.brief_min_pages < 1 or args.brief_max_pages < args.brief_min_pages:
        print("ERROR: invalid brief page bounds", file=sys.stderr)
        return 2
    if not 0 < args.brief_max_ratio <= 1:
        print("ERROR: --brief-max-ratio must be in (0, 1]", file=sys.stderr)
        return 2

    output_dir = args.output_dir.resolve()
    if not output_dir.is_dir():
        print(f"ERROR: output directory does not exist: {output_dir}", file=sys.stderr)
        return 2
    skill_dir = Path(__file__).resolve().parents[1]
    report_path = output_dir / "quality-gate-report.json"
    repair_request = output_dir / "repair-request.md"

    repairs_used = 0
    while True:
        passed, stage, issues, output = gate_once(
            output_dir,
            skill_dir,
            args.brief_min_pages,
            args.brief_max_pages,
            args.brief_max_ratio,
        )
        append_attempt(
            report_path,
            status="passed" if passed else "failed",
            stage=stage,
            issues=issues,
            output=output,
        )
        if passed:
            repair_request.unlink(missing_ok=True)
            print(f"Quality gate passed: {report_path}")
            return 0

        write_repair_request(repair_request, stage, issues)
        print(f"Quality gate failed at {stage}.", file=sys.stderr)
        for issue in issues:
            print(f"- {issue}", file=sys.stderr)
        print(f"Repair request: {repair_request}", file=sys.stderr)

        if not args.repair_command or repairs_used >= args.max_repair_attempts:
            return 1
        repairs_used += 1
        repair_code, repair_output = run_repair_command(
            args.repair_command, output_dir, repair_request
        )
        append_attempt(
            report_path,
            status="repair-command-completed" if repair_code == 0 else "repair-command-failed",
            stage="automatic-repair",
            issues=[] if repair_code == 0 else ["repair command returned non-zero"],
            output=repair_output,
        )
        if repair_code != 0:
            print(repair_output, file=sys.stderr)
            return 1


if __name__ == "__main__":
    raise SystemExit(main())
