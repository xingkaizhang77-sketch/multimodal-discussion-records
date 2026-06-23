#!/usr/bin/env python3
"""Build the three-document multimodal discussion package.

Expected default Markdown sources in <output-dir>:
  discussion-record.md
  discussion-brief.md
  discussion-companion.md

The legacy stem discussion-learning-note is accepted only when explicitly selected.
Produces matching .tex and .pdf files plus build-report.json.
"""

from __future__ import annotations

import argparse
import json
import math
import re
import shutil
import subprocess
import sys
import unicodedata
from collections import Counter
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Iterable, Optional, Sequence


IMAGE_RE = re.compile(r"!\[[^\]]*\]\(([^)]+)\)")
RAW_TEX_LEAK_RE = re.compile(r"(\\frac|\\pi|\\begin\{|\\\(|\\\[|\$\$?[^$]+\$\$?)")
HEADING_RE = re.compile(r"^(#{1,6})\s+(.+?)\s*$", re.MULTILINE)
TOPIC_RE = re.compile(
    r"<!--\s*topic-id:\s*([a-z0-9][a-z0-9._-]*)\s*-->\s*\n(#{1,6})\s+(.+?)\s*$",
    re.IGNORECASE | re.MULTILINE,
)
COMPANION_ROLE_RE = re.compile(
    r"<!--\s*companion-role:\s*([a-z][a-z0-9-]*)\s*-->", re.IGNORECASE
)
RECORD_ROLE_RE = re.compile(
    r"<!--\s*record-role:\s*([a-z][a-z0-9-]*)\s*-->", re.IGNORECASE
)
BRIEF_ROLE_RE = re.compile(
    r"<!--\s*brief-role:\s*([a-z][a-z0-9-]*)\s*-->", re.IGNORECASE
)
ANSWERS_QUESTION_RE = re.compile(
    r"<!--\s*answers-question:\s*([A-Za-z0-9][A-Za-z0-9._:-]*)\s*-->",
    re.IGNORECASE,
)
FORMAL_OBJECT_RE = re.compile(
    r"<!--\s*formal-object:\s*([a-z][a-z0-9-]*)\s*-->", re.IGNORECASE
)
PROBLEM_ELEMENT_RE = re.compile(
    r"<!--\s*problem-element:\s*([a-z][a-z0-9-]*)\s*-->", re.IGNORECASE
)
FORMAL_ROLE_RE = re.compile(
    r"<!--\s*formal-role:\s*([a-z][a-z0-9-]*)\s*-->", re.IGNORECASE
)
FORMAL_SOURCE_RE = re.compile(
    r"<!--\s*formal-source:\s*([a-z][a-z0-9-]*)\s*-->", re.IGNORECASE
)
RESOLUTION_STATUS_RE = re.compile(
    r"<!--\s*resolution-status:\s*([a-z][a-z0-9-]*)\s*-->", re.IGNORECASE
)
STOPPING_REASON_RE = re.compile(
    r"<!--\s*stopping-reason:\s*(.+?)\s*-->", re.IGNORECASE | re.DOTALL
)
CONTENT_MODE_RE = re.compile(
    r"<!--\s*content-mode:\s*([a-z][a-z0-9-]*(?:\s*,\s*[a-z][a-z0-9-]*)*)\s*-->",
    re.IGNORECASE,
)
DISPLAY_MATH_RE = re.compile(r"\\\[(.*?)\\\]|\$\$(.*?)\$\$", re.DOTALL)
FENCED_CODE_RE = re.compile(r"^```[^\n]*\n.*?^```\s*$", re.MULTILINE | re.DOTALL)
MARKDOWN_TABLE_RE = re.compile(
    r"^\s*\|.*\|\s*$\n^\s*\|(?:\s*:?-{3,}:?\s*\|)+\s*$",
    re.MULTILINE,
)
CITATION_RE = re.compile(
    r"\[@[A-Za-z0-9_.:-]+(?:[^]]*)?\]|https?://|\[[^]\n]+\]\([^)]+\)",
    re.IGNORECASE,
)
NUMERIC_EVIDENCE_RE = re.compile(
    r"(?<![A-Za-z])(?:\d+(?:\.\d+)?%|\d+(?:\.\d+)?\s*(?:ms|s|min|h|KB|MB|GB|TB|Hz|kHz|MHz|GHz|m|cm|mm|kg|g|A|V|W|K|°C))\b",
    re.IGNORECASE,
)
NAMED_EQUATION_RE = re.compile(
    r"(?:\bEq(?:uation)?\b\.?\s*[（(]?([A-Za-z0-9][A-Za-z0-9._:-]*)[）)]?"
    r"|(?:方程|公式|式)\s*[（(]?([0-9]+(?:\.[0-9A-Za-z]+)*)[）)]?)",
    re.IGNORECASE,
)
COVERS_EQUATION_RE = re.compile(
    r"<!--\s*covers-equation:\s*([A-Za-z0-9][A-Za-z0-9._:-]*)\s*-->",
    re.IGNORECASE,
)
UNAVAILABLE_EQUATION_RE = re.compile(
    r"<!--\s*equation-unavailable:\s*([A-Za-z0-9][A-Za-z0-9._:-]*)\s*-->",
    re.IGNORECASE,
)
RECORD_REQUIRED_ROLES = ("problem", "process", "outcome", "topic-actions")
RECORD_ALLOWED_ROLES = {"problem", "context", "process", "outcome", "topic-actions"}
TOPIC_ACTION_COLUMNS = ("动机", "任务", "目的", "负责人", "期限", "完成标准")
EMPTY_ACTION_VALUES = {"", "-", "—", "无", "n/a", "na", "none", "null", "tbd", "todo"}
GENERIC_ACTION_TASKS = {
    "继续研究",
    "进一步研究",
    "继续推进",
    "后续处理",
    "待办",
    "todo",
    "tbd",
}
BRIEF_REQUIRED_ROLES = ("problem", "reasoning", "conclusion")
BRIEF_ALLOWED_ROLES = {"problem", "reasoning", "conclusion"}
COMPANION_REQUIRED_ROLES = ("problem", "solution", "answer", "verification")
COMPANION_ALLOWED_ROLES = {
    "problem",
    "foundations",
    "solution",
    "answer",
    "verification",
    "comparison",
    "remaining",
}
RESOLUTION_STATUSES = {"complete", "partial", "blocked", "frontier"}
CONTENT_MODES = {
    "equations",
    "code",
    "data",
    "decision",
    "design",
    "sources",
    "prose",
    "none",
}
FORMAL_OBJECT_TYPES = {
    "data-summary",
    "decision-comparison",
    "design-spec",
    "source-synthesis",
    "algorithm",
    "test-result",
}
PROBLEM_ELEMENTS = {"motivation", "question", "significance", "success-criterion"}
FORMAL_ROLES = {
    "problem-definition",
    "mechanism",
    "result",
    "conclusion-support",
    "target-definition",
    "derivation",
    "verification",
}
FORMAL_SOURCES = {
    "discussion",
    "material-recovered",
    "editorial-background",
    "external-verification",
    "companion-new-work",
}
QUESTION_KINDS = {"explicit", "implicit"}
QUESTION_LEDGER_STATUSES = {
    "answered",
    "partially-answered",
    "record-only",
    "out-of-scope",
    "blocked",
}
QUESTION_LEDGER_COMPANION_YES = {"是", "yes", "y", "true", "1"}
QUESTION_LEDGER_COMPANION_NO = {"否", "no", "n", "false", "0"}
QUESTION_ID_RE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._:-]*$")
MANUAL_NUMBERED_HEADING_RE = re.compile(
    r"^#{1,6}\s+(?:第[一二三四五六七八九十百]+[章节]|附录\s*[A-Z0-9一二三四五六七八九十]+|[0-9]+(?:\.[0-9]+)*[.、)]\s+)",
    re.MULTILINE,
)
DUPLICATE_NUMBER_TEXT_RE = re.compile(
    r"(^|\n)#{1,6}\s+[0-9]+(?:\.[0-9]+)*\s+[0-9]+[.、)]\s+|图\s*[0-9]+[：:]\s*图\s*[0-9]+[：:]|表\s*[0-9]+[：:]\s*表\s*[0-9]+[：:]"
)
BAD_REFERENCE_LOG_RE = re.compile(
    r"Reference `[^']+' undefined|There were undefined references|Label `[^']+' multiply defined|Unicode character .* not set up|Missing character:"
)
OVERFULL_RE = re.compile(r"Overfull \\hbox \(([0-9]+(?:\.[0-9]+)?)pt too wide\)")
BAD_PDF_TEXT_RE = re.compile(
    r"(�|\?\?|图\s*[0-9]+[：:]\s*图\s*[0-9]+[：:]|表\s*[0-9]+[：:]\s*表\s*[0-9]+[：:])"
)
TEMP_PARTS = {"/tmp/", "/var/folders/", ".codex/attachments", "RWTemp", "Caches"}
EXT_TO_TYPES = {
    ".png": {"png"},
    ".jpg": {"jpeg"},
    ".jpeg": {"jpeg"},
    ".svg": {"svg"},
    ".pdf": {"pdf"},
}
OLD_OVERVIEW_HEADINGS = {"讨论概览与核心结论", "背景、材料与已完成工作"}
OLD_TAIL_HEADINGS = {
    "形成的决定、结果与验证状态",
    "分歧、风险和开放问题",
    "分歧、风险与开放问题",
    "下一步行动与执行计划",
    "问题到行动的逻辑链",
}
OLD_APPENDIX_HEADINGS = {
    "原始图片与现场材料",
    "待核验与未解决事项",
    "来源、术语与补充技术材料",
}


@dataclass(frozen=True)
class DocumentSpec:
    stem: str
    kind: str
    template_name: str
    required: bool = True


@dataclass
class BuildResult:
    spec: DocumentSpec
    md_path: Path
    tex_path: Path
    pdf_path: Path
    pages: int
    images: list[Path]
    topics: list[tuple[str, str]]
    companion_audit: Optional[list[dict[str, object]]] = None
    document_audit: Optional[list[dict[str, object]]] = None


@dataclass(frozen=True)
class QuestionLedgerRow:
    question_id: str
    question_kind: str
    original: str
    inclusion_rationale: str
    source_anchor: str
    topic_id: str
    in_companion: bool
    answer_location: str
    status: str
    incomplete_reason: str


PRIMARY_DOCUMENTS = (
    "discussion-record",
    "discussion-brief",
    "discussion-companion",
)

DOCUMENT_SPECS = {
    "discussion-record": DocumentSpec("discussion-record", "record", "discussion-record.tex"),
    "discussion-brief": DocumentSpec("discussion-brief", "brief", "discussion-brief.tex"),
    "discussion-companion": DocumentSpec(
        "discussion-companion", "companion", "discussion-record.tex"
    ),
    # Backward-compatible stem used by version 2.0.0. It is not built by default.
    "discussion-learning-note": DocumentSpec(
        "discussion-learning-note", "companion", "discussion-record.tex", required=False
    ),
}


def fail(message: str) -> None:
    print(f"ERROR: {message}", file=sys.stderr)
    raise SystemExit(1)


def run(cmd: list[str], cwd: Path, *, capture: bool = False) -> subprocess.CompletedProcess[str]:
    try:
        return subprocess.run(
            cmd,
            cwd=str(cwd),
            text=True,
            stdout=subprocess.PIPE if capture else None,
            stderr=subprocess.STDOUT if capture else None,
            check=True,
        )
    except subprocess.CalledProcessError as exc:
        if capture and exc.stdout:
            print("\n".join(exc.stdout.splitlines()[-100:]), file=sys.stderr)
        fail(f"command failed: {' '.join(cmd)}")


def normalize_text(text: str) -> str:
    text = text.lstrip("\ufeff")
    text = unicodedata.normalize("NFC", text)
    banned = {"\u00ad", "\u200b", "\u200c", "\u200d", "\ufeff", "\ufffe", "\uffff"}
    out: list[str] = []
    for ch in text:
        if ch in banned:
            continue
        if unicodedata.category(ch) == "Cc" and ch not in "\n\t\r":
            continue
        out.append(ch)
    return "".join(out).replace("\r\n", "\n").replace("\r", "\n")


def normalize_markdown(md_path: Path) -> str:
    original = md_path.read_text(encoding="utf-8", errors="replace")
    if "\ufffd" in original:
        fail(f"{md_path.name} contains Unicode replacement character U+FFFD")
    normalized = normalize_text(original)
    if normalized != original:
        md_path.write_text(normalized, encoding="utf-8")
    return normalized


def yaml_title(text: str) -> str:
    yaml = re.match(r"---\n(.*?)\n---\n", text, re.S)
    if not yaml:
        return ""
    match = re.search(r"^title:\s*(.+?)\s*$", yaml.group(1), re.M)
    return match.group(1).strip().strip('"\'') if match else ""


def headings(text: str) -> list[tuple[int, str]]:
    return [(len(m.group(1)), m.group(2).strip()) for m in HEADING_RE.finditer(text)]


def parse_topics(text: str, md_path: Path) -> list[tuple[str, str]]:
    found = [(m.group(1).lower(), m.group(3).strip()) for m in TOPIC_RE.finditer(text)]
    counts = Counter(topic_id for topic_id, _ in found)
    duplicates = [topic_id for topic_id, count in counts.items() if count > 1]
    if duplicates:
        fail(f"{md_path.name} has duplicate topic-id values: {', '.join(duplicates)}")
    return found



def split_topic_blocks(text: str) -> list[tuple[str, str, str]]:
    matches = list(TOPIC_RE.finditer(text))
    blocks: list[tuple[str, str, str]] = []
    all_headings = list(HEADING_RE.finditer(text))
    for match in matches:
        topic_level = len(match.group(2))
        end = len(text)
        for heading in all_headings:
            if heading.start() < match.end():
                continue
            if len(heading.group(1)) <= topic_level:
                end = heading.start()
                break
        blocks.append(
            (match.group(1).lower(), match.group(3).strip(), text[match.start() : end])
        )
    return blocks


def meaningful_chars(text: str) -> int:
    text = re.sub(r"<!--.*?-->", "", text, flags=re.DOTALL)
    text = re.sub(r"^#{1,6}\s+", "", text, flags=re.MULTILINE)
    text = re.sub(r"[`*_>|#-]", "", text)
    return len(re.sub(r"\s+", "", text))


def equation_units(text: str) -> int:
    units = 0
    for match in DISPLAY_MATH_RE.finditer(text):
        body = (match.group(1) or match.group(2) or "").strip()
        if not body:
            continue
        # One display block may contain an aligned multi-line derivation.
        line_breaks = len(re.findall(r"\\\\(?:\[[^\]]*\])?", body))
        relation_lines = sum(
            1
            for line in body.splitlines()
            if re.search(r"(?:=|:=|\\equiv|\\approx|\\sim|\\to|\\leq?|\\geq?)", line)
        )
        units += max(1, line_breaks + 1, relation_lines)
    return units


def marker_sections(
    block: str, pattern: re.Pattern[str]
) -> tuple[list[str], dict[str, str]]:
    matches = list(pattern.finditer(block))
    roles = [match.group(1).lower() for match in matches]
    sections: dict[str, str] = {}
    for index, match in enumerate(matches):
        end = matches[index + 1].start() if index + 1 < len(matches) else len(block)
        sections[match.group(1).lower()] = block[match.end() : end]
    return roles, sections


def role_sections(block: str) -> tuple[list[str], dict[str, str]]:
    return marker_sections(block, COMPANION_ROLE_RE)


def parse_content_modes(md_path: Path, topic_id: str, block: str) -> list[str]:
    mode_matches = CONTENT_MODE_RE.findall(block)
    if len(mode_matches) != 1:
        fail(f"{md_path.name} topic {topic_id}: require exactly one content-mode marker")
    modes = [item.strip().lower() for item in mode_matches[0].split(",")]
    bad_modes = sorted(set(modes) - CONTENT_MODES)
    if bad_modes:
        fail(f"{md_path.name} topic {topic_id}: unknown content-mode values: {', '.join(bad_modes)}")
    if len(modes) != len(set(modes)):
        fail(f"{md_path.name} topic {topic_id}: duplicate content-mode values")
    if "none" in modes and len(modes) > 1:
        fail(f"{md_path.name} topic {topic_id}: content-mode none cannot be combined")
    return modes


def equation_coverage_audit(
    md_path: Path,
    topic_id: str,
    block: str,
    modes: Sequence[str],
) -> dict[str, object]:
    named_equations = sorted(
        {
            first or second
            for first, second in NAMED_EQUATION_RE.findall(block)
            if first or second
        }
    )
    covered_equations = {match.group(1) for match in COVERS_EQUATION_RE.finditer(block)}
    unavailable_equations = {
        match.group(1) for match in UNAVAILABLE_EQUATION_RE.finditer(block)
    }
    overlap = sorted(covered_equations & unavailable_equations)
    if overlap:
        fail(
            f"{md_path.name} topic {topic_id}: equations cannot be both covered and unavailable: "
            + ", ".join(overlap)
        )
    if named_equations:
        missing_coverage = sorted(
            set(named_equations) - covered_equations - unavailable_equations
        )
        if missing_coverage:
            fail(
                f"{md_path.name} topic {topic_id}: numbered equations are named without "
                f"covers-equation or equation-unavailable markers: {', '.join(missing_coverage)}"
            )
        if covered_equations and "equations" not in modes:
            fail(
                f"{md_path.name} topic {topic_id}: reproduced numbered equations require "
                "content-mode equations"
            )
        for marker in COVERS_EQUATION_RE.finditer(block):
            nearby = block[marker.end() : marker.end() + 1200]
            if not DISPLAY_MATH_RE.search(nearby):
                fail(
                    f"{md_path.name} topic {topic_id}: covers-equation {marker.group(1)} "
                    "must be followed by its displayed equation"
                )
    return {
        "named_equations": named_equations,
        "covered_equations": sorted(covered_equations),
        "unavailable_equations": sorted(unavailable_equations),
    }


def structured_content_counts(text: str) -> dict[str, int]:
    return {
        "equation_units": equation_units(text),
        "code_blocks": len(FENCED_CODE_RE.findall(text)),
        "tables": len(MARKDOWN_TABLE_RE.findall(text)),
        "images": len(IMAGE_RE.findall(text)),
        "citations_or_links": len(CITATION_RE.findall(text)),
        "numeric_evidence": len(NUMERIC_EVIDENCE_RE.findall(text)),
        "formal_objects": len(FORMAL_OBJECT_RE.findall(text)),
    }


def validate_formal_object_markers(md_path: Path, topic_id: str, block: str) -> list[str]:
    objects = [value.lower() for value in FORMAL_OBJECT_RE.findall(block)]
    bad = sorted(set(objects) - FORMAL_OBJECT_TYPES)
    if bad:
        fail(f"{md_path.name} topic {topic_id}: unknown formal-object values: {', '.join(bad)}")
    return objects


def warn_for_weak_mode_support(
    md_path: Path,
    topic_id: str,
    modes: Sequence[str],
    text: str,
) -> list[str]:
    counts = structured_content_counts(text)
    objects = set(validate_formal_object_markers(md_path, topic_id, text))
    warnings: list[str] = []
    if "data" in modes and not (
        counts["tables"]
        or counts["images"]
        or counts["numeric_evidence"] >= 2
        or "data-summary" in objects
    ):
        warnings.append("data mode has no detectable table, figure, numeric summary, or data-summary marker")
    if "decision" in modes and not (
        counts["tables"] or "decision-comparison" in objects
    ):
        warnings.append("decision mode has no detectable comparison table or decision-comparison marker")
    if "design" in modes and not (
        counts["images"]
        or counts["tables"]
        or counts["code_blocks"]
        or "design-spec" in objects
    ):
        warnings.append("design mode has no detectable diagram, table, code, or design-spec marker")
    if "sources" in modes and not (
        counts["citations_or_links"] or "source-synthesis" in objects
    ):
        warnings.append("sources mode has no detectable citation/link or source-synthesis marker")
    for warning in warnings:
        print(f"WARNING: {md_path.name} topic {topic_id}: {warning}", file=sys.stderr)
    return warnings


def validate_role_sequence(
    md_path: Path,
    topic_id: str,
    roles: Sequence[str],
    allowed: set[str],
    required: Sequence[str],
    label: str,
) -> None:
    unknown = sorted(set(roles) - allowed)
    if unknown:
        fail(f"{md_path.name} topic {topic_id}: unknown {label} values: {', '.join(unknown)}")
    duplicates = sorted(role for role, count in Counter(roles).items() if count > 1)
    if duplicates:
        fail(f"{md_path.name} topic {topic_id}: duplicate {label} values: {', '.join(duplicates)}")
    missing = [role for role in required if role not in roles]
    if missing:
        fail(f"{md_path.name} topic {topic_id}: missing {label} markers: {', '.join(missing)}")
    positions = {role: roles.index(role) for role in roles}
    required_positions = [positions[role] for role in required]
    if required_positions != sorted(required_positions):
        fail(
            f"{md_path.name} topic {topic_id}: required {label} values must appear in order "
            + " -> ".join(required)
        )


def validate_problem_elements(
    md_path: Path, topic_id: str, problem_section: str
) -> dict[str, int]:
    elements, sections = marker_sections(problem_section, PROBLEM_ELEMENT_RE)
    unknown = sorted(set(elements) - PROBLEM_ELEMENTS)
    if unknown:
        fail(
            f"{md_path.name} topic {topic_id}: unknown problem-element values: "
            + ", ".join(unknown)
        )
    duplicates = sorted(value for value, count in Counter(elements).items() if count > 1)
    if duplicates:
        fail(
            f"{md_path.name} topic {topic_id}: duplicate problem-element values: "
            + ", ".join(duplicates)
        )
    missing = [value for value in ("motivation", "question") if value not in elements]
    if missing:
        fail(
            f"{md_path.name} topic {topic_id}: problem section must explicitly separate "
            "motivation and the real question using problem-element markers; missing "
            + ", ".join(missing)
        )
    counts = {value: meaningful_chars(sections[value]) for value in elements}
    if counts.get("motivation", 0) < 20:
        fail(f"{md_path.name} topic {topic_id}: motivation is too short")
    if counts.get("question", 0) < 25:
        fail(f"{md_path.name} topic {topic_id}: formal problem/question is too short")
    return counts


def validate_topic_actions(
    md_path: Path, topic_id: str, action_section: str
) -> dict[str, object]:
    action_chars = meaningful_chars(action_section)
    if action_chars < 35:
        fail(
            f"{md_path.name} topic {topic_id}: topic-actions section is too short; "
            "include the topic-level to-do list or explicitly state that no action was assigned"
        )

    lines = [line.strip() for line in action_section.splitlines() if line.strip()]
    table_header = ""
    header_index = -1
    for index, line in enumerate(lines[:-1]):
        if line.startswith("|") and lines[index + 1].startswith("|"):
            table_header = line
            header_index = index
            break
    if not table_header:
        fail(
            f"{md_path.name} topic {topic_id}: topic-actions must be shown as a Markdown table"
        )

    normalized_header = re.sub(r"\s+", "", table_header)
    missing_columns = [column for column in TOPIC_ACTION_COLUMNS if column not in normalized_header]
    if missing_columns:
        fail(
            f"{md_path.name} topic {topic_id}: topic-actions table is missing columns: "
            + ", ".join(missing_columns)
        )

    header_cells = [cell.strip() for cell in table_header.strip("|").split("|")]
    column_indices: dict[str, int] = {}
    for column in TOPIC_ACTION_COLUMNS:
        for cell_index, cell in enumerate(header_cells):
            if column == re.sub(r"\s+", "", cell):
                column_indices[column] = cell_index
                break
    if set(column_indices) != set(TOPIC_ACTION_COLUMNS):
        fail(
            f"{md_path.name} topic {topic_id}: topic-actions table must use the required "
            "columns exactly enough to map row values"
        )

    body_rows: list[list[str]] = []
    for line in lines[header_index + 2 :]:
        if not line.startswith("|"):
            break
        cells = [cell.strip() for cell in line.strip("|").split("|")]
        if len(cells) < len(header_cells):
            fail(
                f"{md_path.name} topic {topic_id}: topic-actions row has too few cells; "
                "fill 动机、任务、目的、负责人、期限、完成标准"
            )
        body_rows.append(cells)
    if not body_rows:
        fail(
            f"{md_path.name} topic {topic_id}: topic-actions table needs at least one body row"
        )

    meaningful_rows = 0
    for row_number, cells in enumerate(body_rows, start=1):
        values = {
            column: cells[index].strip()
            for column, index in column_indices.items()
            if index < len(cells)
        }
        if all(value.lower() in EMPTY_ACTION_VALUES for value in values.values()):
            continue
        meaningful_rows += 1
        for column, value in values.items():
            if value.lower() in EMPTY_ACTION_VALUES:
                fail(
                    f"{md_path.name} topic {topic_id}: topic-actions row {row_number} "
                    f"has an empty {column} cell"
                )
            if "<" in value or ">" in value:
                fail(
                    f"{md_path.name} topic {topic_id}: topic-actions row {row_number} "
                    "still contains placeholder angle brackets"
                )
        task = values.get("任务", "")
        no_action = "未形成明确行动项" in task
        if task.strip().lower() in GENERIC_ACTION_TASKS:
            fail(
                f"{md_path.name} topic {topic_id}: topic-actions row {row_number} "
                "task is too generic; state the concrete next action or write 未形成明确行动项"
            )
        if not no_action and meaningful_chars(task) < 8:
            fail(
                f"{md_path.name} topic {topic_id}: topic-actions row {row_number} "
                "task is too short to be actionable"
            )
        if values.get("负责人", "").lower() in EMPTY_ACTION_VALUES:
            fail(
                f"{md_path.name} topic {topic_id}: topic-actions row {row_number} "
                "负责人 must be filled with an explicit owner or 待确认"
            )
        if values.get("期限", "").lower() in EMPTY_ACTION_VALUES:
            fail(
                f"{md_path.name} topic {topic_id}: topic-actions row {row_number} "
                "期限 must be filled with an explicit date/condition or 待确认"
            )
        if no_action and (values.get("负责人") != "待确认" or values.get("期限") != "待确认"):
            fail(
                f"{md_path.name} topic {topic_id}: a no-action row must keep 负责人 and 期限 as 待确认"
            )
    if meaningful_rows == 0:
        fail(
            f"{md_path.name} topic {topic_id}: topic-actions table contains no meaningful row"
        )
    return {
        "topic_action_characters": action_chars,
        "topic_action_columns": list(TOPIC_ACTION_COLUMNS),
        "topic_action_rows": meaningful_rows,
    }


def validate_formal_chain(
    md_path: Path,
    topic_id: str,
    block: str,
    required_locations: dict[str, str],
    sections: dict[str, str],
) -> dict[str, object]:
    role_matches = list(FORMAL_ROLE_RE.finditer(block))
    roles = [match.group(1).lower() for match in role_matches]
    bad_roles = sorted(set(roles) - FORMAL_ROLES)
    if bad_roles:
        fail(
            f"{md_path.name} topic {topic_id}: unknown formal-role values: "
            + ", ".join(bad_roles)
        )
    duplicates = sorted(value for value, count in Counter(roles).items() if count > 1)
    if duplicates:
        fail(
            f"{md_path.name} topic {topic_id}: duplicate formal-role values: "
            + ", ".join(duplicates)
        )
    sources = [value.lower() for value in FORMAL_SOURCE_RE.findall(block)]
    bad_sources = sorted(set(sources) - FORMAL_SOURCES)
    if bad_sources:
        fail(
            f"{md_path.name} topic {topic_id}: unknown formal-source values: "
            + ", ".join(bad_sources)
        )

    missing_roles = [role for role in required_locations if role not in roles]
    if missing_roles:
        fail(
            f"{md_path.name} topic {topic_id}: equations mode is missing formal-role markers: "
            + ", ".join(missing_roles)
        )

    for role, section_name in required_locations.items():
        section_roles = [
            value.lower() for value in FORMAL_ROLE_RE.findall(sections[section_name])
        ]
        if role not in section_roles:
            fail(
                f"{md_path.name} topic {topic_id}: formal-role {role} must appear in "
                f"the {section_name} section"
            )

    role_audit: list[dict[str, object]] = []
    for index, match in enumerate(role_matches):
        role = match.group(1).lower()
        end = role_matches[index + 1].start() if index + 1 < len(role_matches) else len(block)
        segment = block[match.end() : end]
        segment_sources = [value.lower() for value in FORMAL_SOURCE_RE.findall(segment)]
        if role in required_locations:
            if not DISPLAY_MATH_RE.search(segment):
                fail(
                    f"{md_path.name} topic {topic_id}: formal-role {role} must be followed "
                    "by a displayed formula before the next formal-role marker"
                )
            if not segment_sources:
                fail(
                    f"{md_path.name} topic {topic_id}: formal-role {role} must declare "
                    "formal-source before its displayed formula"
                )
        role_audit.append({"role": role, "sources": segment_sources})
    return {
        "formal_roles": roles,
        "formal_sources": sources,
        "formal_role_audit": role_audit,
    }


def validate_record_contract(md_path: Path, text: str) -> list[dict[str, object]]:
    blocks = split_topic_blocks(text)
    if not blocks:
        fail(f"{md_path.name}: no topic-id markers found for record contract")
    audit: list[dict[str, object]] = []
    for topic_id, title, block in blocks:
        roles, sections = marker_sections(block, RECORD_ROLE_RE)
        validate_role_sequence(
            md_path,
            topic_id,
            roles,
            RECORD_ALLOWED_ROLES,
            RECORD_REQUIRED_ROLES,
            "record-role",
        )
        positions = {role: roles.index(role) for role in roles}
        if "context" in positions and not (
            positions["problem"] < positions["context"] < positions["process"]
        ):
            fail(f"{md_path.name} topic {topic_id}: context must be between problem and process")
        if not positions["outcome"] < positions["topic-actions"]:
            fail(f"{md_path.name} topic {topic_id}: topic-actions must follow outcome")
        modes = parse_content_modes(md_path, topic_id, block)
        problem_element_audit = validate_problem_elements(
            md_path, topic_id, sections["problem"]
        )
        topic_action_audit = validate_topic_actions(
            md_path, topic_id, sections["topic-actions"]
        )
        problem_chars = meaningful_chars(sections["problem"])
        process_chars = meaningful_chars(sections["process"])
        outcome_chars = meaningful_chars(sections["outcome"])
        topic_chars = meaningful_chars(block)
        if problem_chars < 35:
            fail(f"{md_path.name} topic {topic_id}: problem section is too short")
        if process_chars < 100:
            fail(
                f"{md_path.name} topic {topic_id}: process section is too short; "
                "reconstruct the discussion reasoning instead of listing headings"
            )
        if outcome_chars < 35:
            fail(f"{md_path.name} topic {topic_id}: outcome section is too short")
        if topic_chars >= 700 and (process_chars + outcome_chars) / max(topic_chars, 1) < 0.38:
            fail(
                f"{md_path.name} topic {topic_id}: process plus outcome occupy less than 38% "
                "of the topic; background may be dominating the discussion record"
            )
        eq_audit = equation_coverage_audit(md_path, topic_id, block, modes)
        counts = structured_content_counts(block)
        formal_chain_audit: dict[str, object] = {}
        if "equations" in modes:
            process_units = equation_units(sections["process"] + sections["outcome"])
            if counts["equation_units"] < 3 or process_units < 2:
                fail(
                    f"{md_path.name} topic {topic_id}: equations mode needs at least three "
                    "formal units: problem definition, mechanism/process, and result/diagnostic"
                )
            formal_chain_audit = validate_formal_chain(
                md_path,
                topic_id,
                block,
                {
                    "problem-definition": "problem",
                    "mechanism": "process",
                    "result": "outcome",
                },
                sections,
            )
            if "companion-new-work" in formal_chain_audit.get("formal_sources", []):
                fail(
                    f"{md_path.name} topic {topic_id}: formal-source companion-new-work "
                    "is reserved for discussion-companion; record may add conservative "
                    "background or verification, but must not silently import new solving"
                )
        if "code" in modes and len(
            FENCED_CODE_RE.findall(sections["process"] + sections["outcome"])
        ) < 1:
            fail(
                f"{md_path.name} topic {topic_id}: code mode requires code or pseudocode "
                "in process/outcome"
            )
        warnings = warn_for_weak_mode_support(md_path, topic_id, modes, block)
        audit.append(
            {
                "id": topic_id,
                "title": title,
                "roles": roles,
                "content_modes": modes,
                "problem_characters": problem_chars,
                "process_characters": process_chars,
                "outcome_characters": outcome_chars,
                "problem_elements": problem_element_audit,
                "topic_actions": topic_action_audit,
                **counts,
                **eq_audit,
                **formal_chain_audit,
                "warnings": warnings,
            }
        )
    return audit


def validate_brief_contract(md_path: Path, text: str) -> list[dict[str, object]]:
    blocks = split_topic_blocks(text)
    if not blocks:
        fail(f"{md_path.name}: no topic-id markers found for brief contract")
    audit: list[dict[str, object]] = []
    for topic_id, title, block in blocks:
        roles, sections = marker_sections(block, BRIEF_ROLE_RE)
        validate_role_sequence(
            md_path,
            topic_id,
            roles,
            BRIEF_ALLOWED_ROLES,
            BRIEF_REQUIRED_ROLES,
            "brief-role",
        )
        modes = parse_content_modes(md_path, topic_id, block)
        problem_chars = meaningful_chars(sections["problem"])
        reasoning_chars = meaningful_chars(sections["reasoning"])
        conclusion_chars = meaningful_chars(sections["conclusion"])
        if problem_chars < 20:
            fail(f"{md_path.name} topic {topic_id}: problem section is too short")
        if reasoning_chars < 45:
            fail(
                f"{md_path.name} topic {topic_id}: reasoning section is too short; "
                "concise does not mean removing the supporting logic"
            )
        if conclusion_chars < 25:
            fail(f"{md_path.name} topic {topic_id}: conclusion section is too short")
        eq_audit = equation_coverage_audit(md_path, topic_id, block, modes)
        counts = structured_content_counts(block)
        formal_chain_audit: dict[str, object] = {}
        if "equations" in modes:
            reasoning_units = equation_units(sections["reasoning"] + sections["conclusion"])
            if counts["equation_units"] < 2 or reasoning_units < 1:
                fail(
                    f"{md_path.name} topic {topic_id}: equations mode must retain at least "
                    "a problem-defining formula and a formula that supports the conclusion"
                )
            formal_chain_audit = validate_formal_chain(
                md_path,
                topic_id,
                block,
                {
                    "problem-definition": "problem",
                    "conclusion-support": "reasoning",
                },
                sections,
            )
            if "companion-new-work" in formal_chain_audit.get("formal_sources", []):
                fail(
                    f"{md_path.name} topic {topic_id}: formal-source companion-new-work "
                    "is reserved for discussion-companion; brief must summarize supported "
                    "content rather than introduce new solving"
                )
        if "code" in modes and len(
            FENCED_CODE_RE.findall(sections["reasoning"] + sections["conclusion"])
        ) < 1:
            fail(
                f"{md_path.name} topic {topic_id}: code mode requires compact code or "
                "pseudocode in reasoning/conclusion"
            )
        warnings = warn_for_weak_mode_support(md_path, topic_id, modes, block)
        audit.append(
            {
                "id": topic_id,
                "title": title,
                "roles": roles,
                "content_modes": modes,
                "problem_characters": problem_chars,
                "reasoning_characters": reasoning_chars,
                "conclusion_characters": conclusion_chars,
                **counts,
                **eq_audit,
                **formal_chain_audit,
                "warnings": warnings,
            }
        )
    return audit


def validate_companion_contract(md_path: Path, text: str) -> list[dict[str, object]]:
    blocks = split_topic_blocks(text)
    if not blocks:
        fail(f"{md_path.name}: no topic-id markers found for companion contract")

    audit: list[dict[str, object]] = []
    for topic_id, title, block in blocks:
        roles, sections = role_sections(block)
        unknown = sorted(set(roles) - COMPANION_ALLOWED_ROLES)
        if unknown:
            fail(f"{md_path.name} topic {topic_id}: unknown companion-role values: {', '.join(unknown)}")
        duplicates = sorted(role for role, count in Counter(roles).items() if count > 1)
        if duplicates:
            fail(f"{md_path.name} topic {topic_id}: duplicate companion-role values: {', '.join(duplicates)}")
        missing = [role for role in COMPANION_REQUIRED_ROLES if role not in roles]
        if missing:
            fail(f"{md_path.name} topic {topic_id}: missing companion-role markers: {', '.join(missing)}")
        positions = {role: roles.index(role) for role in roles}
        required_positions = [positions[role] for role in COMPANION_REQUIRED_ROLES]
        if required_positions != sorted(required_positions):
            fail(
                f"{md_path.name} topic {topic_id}: required roles must appear in order "
                "problem -> solution -> answer -> verification"
            )
        if "foundations" in positions and not (
            positions["problem"] < positions["foundations"] < positions["solution"]
        ):
            fail(f"{md_path.name} topic {topic_id}: foundations must be between problem and solution")
        for tail_role in ("comparison", "remaining"):
            if tail_role in positions and positions[tail_role] < positions["verification"]:
                fail(f"{md_path.name} topic {topic_id}: {tail_role} must follow verification")

        statuses = [value.lower() for value in RESOLUTION_STATUS_RE.findall(block)]
        if len(statuses) != 1:
            fail(f"{md_path.name} topic {topic_id}: require exactly one resolution-status marker")
        status = statuses[0]
        if status not in RESOLUTION_STATUSES:
            fail(
                f"{md_path.name} topic {topic_id}: invalid resolution-status {status}; "
                f"expected one of {sorted(RESOLUTION_STATUSES)}"
            )
        stopping_reasons = [reason.strip() for reason in STOPPING_REASON_RE.findall(block)]
        if status != "complete":
            if len(stopping_reasons) != 1 or meaningful_chars(stopping_reasons[0]) < 12:
                fail(
                    f"{md_path.name} topic {topic_id}: status {status} requires one specific "
                    "stopping-reason marker"
                )
        elif stopping_reasons:
            fail(f"{md_path.name} topic {topic_id}: complete status must not include stopping-reason")

        modes = parse_content_modes(md_path, topic_id, block)

        solution_chars = meaningful_chars(sections["solution"])
        answer_chars = meaningful_chars(sections["answer"])
        verification_chars = meaningful_chars(sections["verification"])
        topic_chars = meaningful_chars(block)
        if solution_chars < 180:
            fail(
                f"{md_path.name} topic {topic_id}: solution section is too short "
                f"({solution_chars} meaningful characters); execute the method instead of listing it"
            )
        if answer_chars < 45:
            fail(f"{md_path.name} topic {topic_id}: answer section is too short or not substantive")
        if verification_chars < 60:
            fail(f"{md_path.name} topic {topic_id}: verification section is too short")
        if topic_chars >= 900 and (solution_chars + answer_chars) / max(topic_chars, 1) < 0.34:
            fail(
                f"{md_path.name} topic {topic_id}: solution plus answer occupy less than 34% "
                "of the topic; diagnosis and planning may not dominate the companion"
            )

        eq_audit = equation_coverage_audit(md_path, topic_id, block, modes)
        eq_units = equation_units(block)
        covered_equations = set(eq_audit["covered_equations"])
        formal_chain_audit: dict[str, object] = {}
        if "equations" in modes:
            required_units = max(4, len(covered_equations) + 3)
            solution_units = equation_units(sections["solution"] + sections["answer"])
            if eq_units < required_units or solution_units < 3:
                fail(
                    f"{md_path.name} topic {topic_id}: equations mode needs a self-contained "
                    f"formal chain (found {eq_units} equation units, {solution_units} in solution/answer; "
                    f"need at least {required_units} total and 3 in solution/answer)"
                )
            formal_chain_audit = validate_formal_chain(
                md_path,
                topic_id,
                block,
                {
                    "target-definition": "problem",
                    "derivation": "solution",
                    "result": "answer",
                    "verification": "verification",
                },
                sections,
            )
        code_blocks = len(FENCED_CODE_RE.findall(sections["solution"] + sections["answer"]))
        if "code" in modes and code_blocks < 1:
            fail(f"{md_path.name} topic {topic_id}: code mode requires code or pseudocode in solution/answer")

        all_answer_markers = [value for value in ANSWERS_QUESTION_RE.findall(block)]
        answer_markers = [value for value in ANSWERS_QUESTION_RE.findall(sections["answer"])]
        if len(all_answer_markers) != len(answer_markers):
            fail(
                f"{md_path.name} topic {topic_id}: answers-question markers must appear "
                "inside the companion answer section"
            )
        if not answer_markers:
            fail(
                f"{md_path.name} topic {topic_id}: answer section must contain at least "
                "one answers-question marker"
            )
        duplicate_questions = sorted(
            value for value, count in Counter(answer_markers).items() if count > 1
        )
        if duplicate_questions:
            fail(
                f"{md_path.name} topic {topic_id}: duplicate answers-question markers: "
                + ", ".join(duplicate_questions)
            )
        missing_from_problem = [
            value for value in answer_markers if value not in sections["problem"]
        ]
        if missing_from_problem:
            fail(
                f"{md_path.name} topic {topic_id}: answered question IDs must also be "
                "listed in the problem section: " + ", ".join(missing_from_problem)
            )
        warnings = warn_for_weak_mode_support(md_path, topic_id, modes, block)

        audit.append(
            {
                "id": topic_id,
                "title": title,
                "resolution_status": status,
                "content_modes": modes,
                "roles": roles,
                "solution_characters": solution_chars,
                "answer_characters": answer_chars,
                "verification_characters": verification_chars,
                "equation_units": eq_units,
                **eq_audit,
                **formal_chain_audit,
                "code_blocks": code_blocks,
                "answered_questions": answer_markers,
                "warnings": warnings,
            }
        )
    return audit


def split_markdown_table_row(line: str) -> list[str]:
    stripped = line.strip()
    if not stripped.startswith("|") or not stripped.endswith("|"):
        return []
    return [cell.strip() for cell in stripped.strip("|").split("|")]


def is_markdown_separator_row(cells: Sequence[str]) -> bool:
    return bool(cells) and all(re.fullmatch(r":?-{3,}:?", cell.strip()) for cell in cells)


def normalize_question_header(header: str) -> str:
    compact = re.sub(r"[\s_`*]+", "", header.strip().lower())
    aliases = {
        "问题id": "question_id",
        "questionid": "question_id",
        "qid": "question_id",
        "id": "question_id",
        "问题类型": "question_kind",
        "类型": "question_kind",
        "questionkind": "question_kind",
        "kind": "question_kind",
        "原始表述": "original",
        "问题": "original",
        "question": "original",
        "original": "original",
        "纳入依据": "inclusion_rationale",
        "识别依据": "inclusion_rationale",
        "inclusionrationale": "inclusion_rationale",
        "rationale": "inclusion_rationale",
        "来源锚点": "source_anchor",
        "来源": "source_anchor",
        "source": "source_anchor",
        "anchor": "source_anchor",
        "sourceanchor": "source_anchor",
        "topic-id": "topic_id",
        "topicid": "topic_id",
        "topic": "topic_id",
        "进入伴读": "in_companion",
        "是否进入伴读": "in_companion",
        "companion": "in_companion",
        "incompanion": "in_companion",
        "回答位置": "answer_location",
        "answerlocation": "answer_location",
        "location": "answer_location",
        "状态": "status",
        "status": "status",
        "未完全回答原因": "incomplete_reason",
        "原因": "incomplete_reason",
        "reason": "incomplete_reason",
        "incompletereason": "incomplete_reason",
    }
    return aliases.get(compact, compact)


def parse_question_ledger(ledger_path: Path) -> list[QuestionLedgerRow]:
    text = normalize_text(ledger_path.read_text(encoding="utf-8", errors="replace"))
    if "\ufffd" in text:
        fail(f"{ledger_path.name} contains Unicode replacement character U+FFFD")

    lines = text.splitlines()
    required = {
        "question_id",
        "question_kind",
        "original",
        "inclusion_rationale",
        "source_anchor",
        "topic_id",
        "in_companion",
        "answer_location",
        "status",
        "incomplete_reason",
    }

    for index, line in enumerate(lines):
        header_cells = split_markdown_table_row(line)
        if not header_cells:
            continue
        normalized = [normalize_question_header(cell) for cell in header_cells]
        if "question_id" not in normalized or "topic_id" not in normalized:
            continue
        if index + 1 >= len(lines):
            fail(f"{ledger_path.name}: question table missing separator row")
        separator = split_markdown_table_row(lines[index + 1])
        if not is_markdown_separator_row(separator):
            fail(f"{ledger_path.name}: question table header must be followed by a Markdown separator row")
        missing = sorted(required - set(normalized))
        if missing:
            fail(f"{ledger_path.name}: question table missing required columns: {', '.join(missing)}")
        header_index = {name: normalized.index(name) for name in required}
        rows: list[QuestionLedgerRow] = []
        for row_line in lines[index + 2 :]:
            cells = split_markdown_table_row(row_line)
            if not cells:
                break
            if is_markdown_separator_row(cells):
                continue
            while len(cells) < len(header_cells):
                cells.append("")

            companion_raw = cells[header_index["in_companion"]].strip().lower()
            if companion_raw in QUESTION_LEDGER_COMPANION_YES:
                in_companion = True
            elif companion_raw in QUESTION_LEDGER_COMPANION_NO:
                in_companion = False
            else:
                fail(
                    f"{ledger_path.name}: question row has invalid 进入伴读 value "
                    f"{cells[header_index['in_companion']]!r}; expected 是/否 or yes/no"
                )

            rows.append(
                QuestionLedgerRow(
                    question_id=cells[header_index["question_id"]].strip(),
                    question_kind=cells[header_index["question_kind"]].strip().lower(),
                    original=cells[header_index["original"]].strip(),
                    inclusion_rationale=cells[
                        header_index["inclusion_rationale"]
                    ].strip(),
                    source_anchor=cells[header_index["source_anchor"]].strip(),
                    topic_id=cells[header_index["topic_id"]].strip().lower(),
                    in_companion=in_companion,
                    answer_location=cells[header_index["answer_location"]].strip(),
                    status=cells[header_index["status"]].strip().lower(),
                    incomplete_reason=cells[header_index["incomplete_reason"]].strip(),
                )
            )
        if not rows:
            fail(f"{ledger_path.name}: question table has no question rows")
        return rows

    fail(f"{ledger_path.name}: no question table found; expected columns including 问题 ID and topic-id")


def validate_question_ledger(output_dir: Path, results: Sequence[BuildResult]) -> list[dict[str, object]]:
    ledger_path = output_dir / "question-ledger.md"
    if not ledger_path.exists():
        fail("missing question-ledger.md")

    rows = parse_question_ledger(ledger_path)
    topic_ids = {topic_id for result in results for topic_id, _ in result.topics}
    companion_result = next(
        (result for result in results if result.spec.kind == "companion"), None
    )
    if companion_result is None or companion_result.companion_audit is None:
        fail("question-ledger validation requires a strictly validated discussion-companion")

    answer_topic_map: dict[str, str] = {}
    topic_resolution: dict[str, str] = {}
    for topic in companion_result.companion_audit:
        topic_id = str(topic["id"])
        topic_resolution[topic_id] = str(topic["resolution_status"])
        for question_id in topic.get("answered_questions", []):
            question_id = str(question_id)
            if question_id in answer_topic_map:
                fail(
                    f"discussion-companion.md: answers-question {question_id} appears in "
                    "more than one topic"
                )
            answer_topic_map[question_id] = topic_id

    counts = Counter(row.question_id for row in rows)
    duplicates = sorted(question_id for question_id, count in counts.items() if count > 1)
    if duplicates:
        fail(f"{ledger_path.name}: duplicate question IDs: {', '.join(duplicates)}")
    ledger_ids = {row.question_id for row in rows}
    unknown_answer_markers = sorted(set(answer_topic_map) - ledger_ids)
    if unknown_answer_markers:
        fail(
            "discussion-companion.md contains answers-question markers not present in "
            f"question-ledger.md: {', '.join(unknown_answer_markers)}"
        )

    entering_statuses = {"answered", "partially-answered", "blocked"}
    non_entering_statuses = {"record-only", "out-of-scope"}
    audit: list[dict[str, object]] = []
    for row in rows:
        if not row.question_id or not QUESTION_ID_RE.fullmatch(row.question_id):
            fail(f"{ledger_path.name}: invalid question ID {row.question_id!r}")
        if row.question_kind not in QUESTION_KINDS:
            fail(
                f"{ledger_path.name}: {row.question_id} invalid 问题类型 "
                f"{row.question_kind!r}; expected one of {sorted(QUESTION_KINDS)}"
            )
        minimum_rationale = 8 if row.question_kind == "implicit" else 4
        if meaningful_chars(row.inclusion_rationale) < minimum_rationale:
            fail(
                f"{ledger_path.name}: {row.question_id} needs a substantive 纳入依据; "
                "implicit questions must explain the repeated concern, dependency, "
                "or logical gap"
            )
        if meaningful_chars(row.original) < 4:
            fail(f"{ledger_path.name}: {row.question_id} missing substantive 原始表述")
        if meaningful_chars(row.source_anchor) < 2:
            fail(f"{ledger_path.name}: {row.question_id} missing 来源锚点")
        if row.topic_id not in topic_ids:
            fail(f"{ledger_path.name}: {row.question_id} references unknown topic-id {row.topic_id!r}")
        if row.status not in QUESTION_LEDGER_STATUSES:
            fail(
                f"{ledger_path.name}: {row.question_id} invalid status {row.status!r}; "
                f"expected one of {sorted(QUESTION_LEDGER_STATUSES)}"
            )

        mapped_topic = answer_topic_map.get(row.question_id)
        if row.status in entering_statuses:
            if not row.in_companion:
                fail(f"{ledger_path.name}: {row.question_id} status {row.status} must enter companion")
            if meaningful_chars(row.answer_location) < 3:
                fail(f"{ledger_path.name}: {row.question_id} status {row.status} needs 回答位置")
            if mapped_topic is None:
                fail(
                    f"{ledger_path.name}: {row.question_id} is {row.status} but has no "
                    "answers-question marker in a companion answer section"
                )
            if mapped_topic != row.topic_id:
                fail(
                    f"{ledger_path.name}: {row.question_id} belongs to topic {row.topic_id} "
                    f"but is answered under topic {mapped_topic}"
                )
        elif row.status in non_entering_statuses:
            if row.in_companion:
                fail(
                    f"{ledger_path.name}: {row.question_id} status {row.status} should not "
                    "be marked 进入伴读=是"
                )
            if mapped_topic is not None:
                fail(
                    f"{ledger_path.name}: {row.question_id} status {row.status} must not have "
                    "an answers-question marker"
                )

        if row.status in {"partially-answered", "blocked", "out-of-scope"}:
            if meaningful_chars(row.incomplete_reason) < 8:
                fail(
                    f"{ledger_path.name}: {row.question_id} status {row.status} needs a "
                    "specific 未完全回答原因"
                )
        if row.status in {"answered", "record-only"} and meaningful_chars(row.incomplete_reason) > 0:
            fail(
                f"{ledger_path.name}: {row.question_id} status {row.status} should not have "
                "未完全回答原因"
            )
        if row.status in {"partially-answered", "blocked"}:
            resolution = topic_resolution.get(row.topic_id)
            if resolution == "complete":
                fail(
                    f"{ledger_path.name}: {row.question_id} is {row.status} but companion "
                    f"topic {row.topic_id} declares resolution-status complete"
                )

        audit.append(
            {
                "id": row.question_id,
                "question_kind": row.question_kind,
                "inclusion_rationale": row.inclusion_rationale,
                "topic_id": row.topic_id,
                "status": row.status,
                "in_companion": row.in_companion,
                "answer_location": row.answer_location,
                "answer_marker_topic": mapped_topic,
            }
        )
    return audit


def validate_markdown_structure(
    spec: DocumentSpec, md_path: Path, text: str, *, legacy_structure: bool = False
) -> None:
    doc_headings = headings(text)
    h1 = [title for level, title in doc_headings if level == 1]
    title = yaml_title(text)
    if title and h1 and h1[0] == title:
        fail(f"{md_path.name}: document title is duplicated as a top-level heading")

    yaml = re.match(r"---\n(.*?)\n---\n", text, re.S)
    body_text = text[yaml.end() :] if yaml else text
    if spec.kind in {"record", "companion"} and len(body_text.strip()) > 2500 and len(h1) < 2:
        fail(f"{md_path.name}: long document must use multiple top-level chapters")
    if MANUAL_NUMBERED_HEADING_RE.search(text):
        fail(f"{md_path.name}: heading contains a manual number/chapter/appendix prefix")
    if re.search(r"!\[(?:图|表)\s*[0-9]+[：:]", text):
        fail(f"{md_path.name}: image/table caption contains a manual number prefix")
    if re.search(r"\\eqref\{(?:sec|chap|fig|tab|app):", text):
        fail(f"{md_path.name}: equation reference points to a non-equation label")
    if DUPLICATE_NUMBER_TEXT_RE.search(text):
        fail(f"{md_path.name}: possible duplicate numbering pattern found")

    if spec.kind == "record" and not legacy_structure:
        if OLD_OVERVIEW_HEADINGS.issubset(set(h1)):
            fail(
                f"{md_path.name}: merge '讨论概览与核心结论' and "
                "'背景、材料与已完成工作' into one first chapter"
            )
        tail_count = sum(1 for heading in h1 if heading in OLD_TAIL_HEADINGS)
        if tail_count >= 2:
            fail(
                f"{md_path.name}: merge decision/status, risks, actions and logic chain "
                "under one final chapter"
            )
        appendix_count = sum(1 for heading in h1 if heading in OLD_APPENDIX_HEADINGS)
        if appendix_count >= 2:
            fail(
                f"{md_path.name}: merge raw materials, unresolved items and sources "
                "under one appendix chapter"
            )

    if spec.kind == "brief":
        if "\\appendix" in text:
            fail(f"{md_path.name}: concise version must not contain a full appendix")
        if len(h1) > 10:
            fail(f"{md_path.name}: concise version has too many top-level sections ({len(h1)})")


def detect_file_type(path: Path) -> str:
    suffix = path.suffix.lower()
    if suffix == ".svg":
        text = path.read_text(encoding="utf-8", errors="ignore").lstrip()
        return "svg" if text.startswith("<svg") or "<svg" in text[:500] else "unknown"
    if suffix == ".pdf":
        with path.open("rb") as handle:
            return "pdf" if handle.read(5) == b"%PDF-" else "unknown"
    with path.open("rb") as handle:
        head = handle.read(16)
    if head.startswith(b"\x89PNG\r\n\x1a\n"):
        return "png"
    if head.startswith(b"\xff\xd8\xff"):
        return "jpeg"
    return "unknown"


def extract_image_target(raw: str) -> str:
    # Pandoc image targets may include a quoted title after whitespace.
    target = raw.strip()
    if target.startswith("<") and ">" in target:
        return target[1 : target.index(">")]
    return target.split()[0].strip("<>")


def validate_markdown_images(
    spec: DocumentSpec, md_path: Path, output_dir: Path
) -> list[Path]:
    text = md_path.read_text(encoding="utf-8")
    paths: list[Path] = []
    relative_targets: list[str] = []
    for raw in IMAGE_RE.findall(text):
        target = extract_image_target(raw)
        if re.match(r"^[a-zA-Z][a-zA-Z0-9+.-]*:", target):
            fail(f"{md_path.name}: image uses URL or absolute URI: {target}")
        if target.startswith("/"):
            fail(f"{md_path.name}: image uses an absolute path: {target}")
        if any(part in target for part in TEMP_PARTS):
            fail(f"{md_path.name}: image path looks temporary: {target}")
        normalized_target = target.replace("\\", "/")
        if spec.kind in {"brief", "companion"} and "/evidence/" in f"/{normalized_target}":
            role = "concise version" if spec.kind == "brief" else "discussion companion"
            fail(f"{md_path.name}: {role} may not embed raw evidence images: {target}")
        path = (md_path.parent / target).resolve()
        try:
            path.relative_to(output_dir.resolve())
        except ValueError:
            fail(f"{md_path.name}: image points outside output directory: {target}")
        if not path.exists():
            fail(f"{md_path.name}: image does not exist: {target}")
        if path.stat().st_size == 0:
            fail(f"{md_path.name}: image is zero bytes: {target}")
        ftype = detect_file_type(path)
        allowed = EXT_TO_TYPES.get(path.suffix.lower())
        if not allowed or ftype not in allowed:
            fail(f"{md_path.name}: image extension/type mismatch: {target} detected={ftype}")
        paths.append(path)
        relative_targets.append(normalized_target)

    duplicate_targets = [target for target, count in Counter(relative_targets).items() if count > 1]
    duplicate_evidence = [target for target in duplicate_targets if "/evidence/" in f"/{target}"]
    if duplicate_evidence:
        fail(
            f"{md_path.name}: full-size evidence images must appear only once: "
            + ", ".join(duplicate_evidence)
        )
    return paths


def convert_svg(svg: Path, pdf: Path, output_dir: Path) -> None:
    rsvg = shutil.which("rsvg-convert")
    if rsvg:
        run([rsvg, "-f", "pdf", "-o", str(pdf), str(svg)], cwd=output_dir)
        return
    inkscape = shutil.which("inkscape")
    if inkscape:
        run([inkscape, str(svg), "--export-type=pdf", f"--export-filename={pdf}"], cwd=output_dir)
        return
    try:
        import cairosvg  # type: ignore
    except Exception:
        cairosvg = None
    if cairosvg is not None:
        cairosvg.svg2pdf(url=str(svg), write_to=str(pdf))
        return
    fail(
        f"SVG figure needs a PDF fallback but rsvg-convert, Inkscape and CairoSVG are unavailable: {svg}"
    )


def prepare_markdown_for_latex(spec: DocumentSpec, md_path: Path, output_dir: Path) -> Path:
    text = md_path.read_text(encoding="utf-8")
    changed = False

    def repl(match: re.Match[str]) -> str:
        nonlocal changed
        raw_markup = match.group(0)
        raw_target = match.group(1)
        target = extract_image_target(raw_target)
        if not target.lower().endswith(".svg"):
            return raw_markup
        svg = md_path.parent / target
        pdf = svg.with_suffix(".pdf")
        if not pdf.exists():
            convert_svg(svg, pdf, output_dir)
        if not pdf.exists() or pdf.stat().st_size == 0:
            fail(f"failed to create SVG PDF fallback: {pdf}")
        changed = True
        return raw_markup.replace(target, str(Path(target).with_suffix(".pdf")), 1)

    latex_text = IMAGE_RE.sub(repl, text)
    temp_md = output_dir / f".{spec.stem}-latex.md"
    temp_md.write_text(latex_text if changed else text, encoding="utf-8")
    return temp_md


def build_latex(
    spec: DocumentSpec,
    output_dir: Path,
    template: Path,
    md_for_latex: Path,
    source_text: str,
) -> tuple[Path, Path]:
    tex_path = output_dir / f"{spec.stem}.tex"
    pdf_path = output_dir / f"{spec.stem}.pdf"
    pandoc = shutil.which("pandoc")
    if not pandoc:
        fail("pandoc not found")

    cmd = [
        pandoc,
        md_for_latex.name,
        "-f",
        "markdown+tex_math_single_backslash+pipe_tables+implicit_figures+link_attributes+raw_tex+citations",
        "--template",
        str(template),
    ]
    if spec.kind != "brief":
        cmd.append("--top-level-division=chapter")
    bib = output_dir / "references.bib"
    if bib.exists() and "[@" in source_text:
        cmd.extend(["--citeproc", "--bibliography", bib.name, "--metadata", "link-citations=true"])
    cmd.extend(["-o", tex_path.name])
    run(cmd, cwd=output_dir)

    latexmk = shutil.which("latexmk")
    if latexmk:
        run(
            [
                latexmk,
                "-xelatex",
                "-interaction=nonstopmode",
                "-halt-on-error",
                "-file-line-error",
                tex_path.name,
            ],
            cwd=output_dir,
            capture=True,
        )
    else:
        xelatex = shutil.which("xelatex") or shutil.which("lualatex")
        if not xelatex:
            fail("latexmk/xelatex/lualatex not found")
        for _ in range(3):
            run(
                [xelatex, "-interaction=nonstopmode", "-halt-on-error", tex_path.name],
                cwd=output_dir,
                capture=True,
            )

    log_path = output_dir / f"{spec.stem}.log"
    log_text = log_path.read_text(encoding="utf-8", errors="ignore") if log_path.exists() else ""
    bad_log = BAD_REFERENCE_LOG_RE.search(log_text)
    if bad_log:
        fail(f"{spec.stem}: LaTeX quality check failed: {bad_log.group(0)}")
    excessive_overfull = [float(value) for value in OVERFULL_RE.findall(log_text) if float(value) > 8.0]
    if excessive_overfull:
        fail(
            f"{spec.stem}: LaTeX has an overfull box wider than 8pt "
            f"(max {max(excessive_overfull):.1f}pt)"
        )
    if not pdf_path.exists() or pdf_path.stat().st_size == 0:
        fail(f"{spec.stem}: PDF was not created or is empty")
    return tex_path, pdf_path


def inspect_pdf(
    spec: DocumentSpec, output_dir: Path, pdf_path: Path, raster_image_count: int
) -> int:
    pages = 0
    pdfinfo = shutil.which("pdfinfo")
    if pdfinfo:
        info = run([pdfinfo, str(pdf_path)], cwd=output_dir, capture=True).stdout or ""
        match = re.search(r"Pages:\s+(\d+)", info)
        if not match or int(match.group(1)) < 1:
            fail(f"{spec.stem}: PDF has no pages")
        pages = int(match.group(1))

    pdftoppm = shutil.which("pdftoppm")
    if pdftoppm:
        render_dir = output_dir / f".{spec.stem}-pdf-render-check"
        render_dir.mkdir(exist_ok=True)
        last_page = str(pages or 1)
        run(
            [
                pdftoppm,
                "-png",
                "-r",
                "90",
                "-f",
                "1",
                "-l",
                last_page,
                str(pdf_path),
                str(render_dir / "page"),
            ],
            cwd=output_dir,
        )
        rendered = sorted(render_dir.glob("page-*.png"))
        if not rendered or any(path.stat().st_size == 0 for path in rendered):
            fail(f"{spec.stem}: PDF pages did not render")

    try:
        from pypdf import PdfReader
    except Exception:
        PdfReader = None  # type: ignore
    if PdfReader:
        reader = PdfReader(str(pdf_path))
        if not pages:
            pages = len(reader.pages)
        text = "\n".join(page.extract_text() or "" for page in reader.pages)
        bad_text = BAD_PDF_TEXT_RE.search(text)
        if bad_text:
            fail(f"{spec.stem}: PDF text quality check failed: {bad_text.group(0)}")
        if RAW_TEX_LEAK_RE.search(text):
            fail(f"{spec.stem}: PDF text appears to contain raw TeX source")
        xobject_images = 0
        for page in reader.pages:
            resources = page.get("/Resources") or {}
            xobjs = resources.get("/XObject") or {}
            try:
                items = xobjs.get_object().items()
            except Exception:
                items = []
            for _, obj in items:
                try:
                    if obj.get_object().get("/Subtype") == "/Image":
                        xobject_images += 1
                except Exception:
                    pass
        if raster_image_count and xobject_images < raster_image_count:
            fail(
                f"{spec.stem}: PDF image count lower than Markdown raster references: "
                f"{xobject_images} < {raster_image_count}"
            )
    if pages < 1:
        fail(f"{spec.stem}: unable to determine a valid PDF page count")
    return pages


def clean_build_files(output_dir: Path, stems: Iterable[str]) -> None:
    suffixes = [
        ".aux",
        ".log",
        ".out",
        ".toc",
        ".fls",
        ".fdb_latexmk",
        ".synctex.gz",
        ".xdv",
        ".bcf",
        ".run.xml",
        ".bbl",
        ".blg",
    ]
    for stem in stems:
        for suffix in suffixes:
            path = output_dir / f"{stem}{suffix}"
            if path.is_file():
                path.unlink()
        temp_md = output_dir / f".{stem}-latex.md"
        if temp_md.is_file():
            temp_md.unlink()
        render_dir = output_dir / f".{stem}-pdf-render-check"
        if render_dir.exists():
            shutil.rmtree(render_dir)


def validate_topic_alignment(results: Sequence[BuildResult]) -> None:
    if len(results) < 2:
        return
    baseline = next((result for result in results if result.spec.kind == "record"), results[0])
    if not baseline.topics:
        fail(f"{baseline.md_path.name}: no topic-id markers found")
    base_ids = [topic_id for topic_id, _ in baseline.topics]
    for result in results:
        if result is baseline:
            continue
        if not result.topics:
            fail(f"{result.md_path.name}: no topic-id markers found")
        ids = [topic_id for topic_id, _ in result.topics]
        if ids != base_ids:
            fail(
                f"topic-id order mismatch between {baseline.md_path.name} and {result.md_path.name}: "
                f"{base_ids} != {ids}"
            )
        # Titles may be shortened or reframed for the brief or companion.
        # Stable topic IDs, not identical wording, define cross-document alignment.

    record = next((result for result in results if result.spec.kind == "record"), None)
    brief = next((result for result in results if result.spec.kind == "brief"), None)
    if record and brief and record.document_audit and brief.document_audit:
        record_modes = {
            str(item["id"]): set(item.get("content_modes", []))
            for item in record.document_audit
        }
        brief_modes = {
            str(item["id"]): set(item.get("content_modes", []))
            for item in brief.document_audit
        }
        for topic_id in base_ids:
            required_modes = record_modes.get(topic_id, set()) - {"prose", "none", "sources"}
            missing = sorted(required_modes - brief_modes.get(topic_id, set()))
            if missing:
                fail(
                    f"discussion-brief.md topic {topic_id}: content-mode omits formal modes "
                    f"needed by the full record: {', '.join(missing)}"
                )


def validate_brief_length(
    results: Sequence[BuildResult], min_pages: int, max_pages: int, max_ratio: float
) -> None:
    brief = next((result for result in results if result.spec.kind == "brief"), None)
    if brief is None:
        return
    record = next((result for result in results if result.spec.kind == "record"), None)
    substantial_package = bool(
        (record and record.pages >= 8)
        or len(brief.topics) >= 3
    )
    effective_minimum = min_pages if substantial_package else min(2, min_pages)
    if brief.pages < effective_minimum:
        fail(
            f"discussion-brief.pdf is {brief.pages} pages; this package requires at least "
            f"{effective_minimum}. Preserve the shortest sufficient reasoning, equations, "
            "data, comparisons, and state summary instead of collapsing it into an abstract."
        )
    if brief.pages > max_pages:
        fail(
            f"discussion-brief.pdf is {brief.pages} pages; default maximum is {max_pages}. "
            "Compress content or override --brief-max-pages explicitly."
        )
    if record and record.pages >= 12:
        ratio_limit = max(1, math.ceil(record.pages * max_ratio))
        if brief.pages > ratio_limit:
            fail(
                f"discussion-brief.pdf is {brief.pages} pages, exceeding "
                f"{max_ratio:.0%} of the {record.pages}-page full record ({ratio_limit} pages)"
            )


def write_build_report(
    output_dir: Path,
    results: Sequence[BuildResult],
    question_audit: Optional[list[dict[str, object]]] = None,
) -> None:
    visual_report: Optional[dict[str, Any]] = None
    visual_report_path = output_dir / "visual-build-report.json"
    if visual_report_path.exists():
        try:
            loaded = json.loads(visual_report_path.read_text(encoding="utf-8"))
            if isinstance(loaded, dict):
                visual_report = loaded
        except Exception:
            visual_report = {"status": "unreadable"}
    payload = {
        "generated_at": datetime.now(timezone.utc).isoformat(),
        "question_ledger_audit": question_audit,
        "formal_visuals": visual_report,
        "documents": {
            result.spec.stem: {
                "kind": result.spec.kind,
                "pages": result.pages,
                "image_references": len(result.images),
                "topics": [
                    {"id": topic_id, "title": title} for topic_id, title in result.topics
                ],
                "document_audit": result.document_audit,
                "companion_audit": result.companion_audit,
            }
            for result in results
        },
    }
    (output_dir / "build-report.json").write_text(
        json.dumps(payload, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
    )


def parse_args(argv: Optional[Sequence[str]] = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser()
    parser.add_argument("output_dir", type=Path)
    parser.add_argument(
        "--documents",
        nargs="+",
        choices=sorted(DOCUMENT_SPECS),
        default=list(PRIMARY_DOCUMENTS),
        help="document stems to build",
    )
    parser.add_argument("--allow-missing", action="store_true")
    parser.add_argument("--skip-topic-alignment", action="store_true")
    parser.add_argument("--brief-min-pages", type=int, default=4)
    parser.add_argument("--brief-max-pages", type=int, default=8)
    parser.add_argument("--brief-max-ratio", type=float, default=0.5)
    parser.add_argument("--record-template", type=Path, default=None)
    parser.add_argument("--brief-template", type=Path, default=None)
    parser.add_argument("--keep-build-files", action="store_true")
    parser.add_argument(
        "--skip-formal-visual-build",
        action="store_true",
        help="skip rendering manifest-declared domain-formal visuals (debug/migration only)",
    )
    parser.add_argument("--legacy-structure", action="store_true", help=argparse.SUPPRESS)
    parser.add_argument(
        "--relaxed-document-contracts",
        action="store_true",
        help="skip v2.5 record/brief role and content-mode checks for migrating older documents",
    )
    parser.add_argument(
        "--relaxed-companion-contract",
        action="store_true",
        help="skip companion role/status/content checks for migrating older documents",
    )
    parser.add_argument(
        "--relaxed-question-ledger",
        action="store_true",
        help="skip question-ledger.md coverage checks for migrating older documents",
    )
    return parser.parse_args(argv)


def main(argv: Optional[Sequence[str]] = None) -> int:
    args = parse_args(argv)
    if args.brief_min_pages < 1:
        fail("--brief-min-pages must be at least 1")
    if args.brief_max_pages < 1:
        fail("--brief-max-pages must be at least 1")
    if args.brief_min_pages > args.brief_max_pages:
        fail("--brief-min-pages cannot exceed --brief-max-pages")
    if not 0 < args.brief_max_ratio <= 1:
        fail("--brief-max-ratio must be in (0, 1]")

    output_dir = args.output_dir.resolve()
    if not output_dir.exists() or not output_dir.is_dir():
        fail(f"output directory does not exist: {output_dir}")

    skill_dir = Path(__file__).resolve().parents[1]
    if not args.skip_formal_visual_build and (output_dir / "workflow-manifest.json").exists():
        visual_command = [
            sys.executable,
            str(skill_dir / "scripts/render_formal_visuals.py"),
            str(output_dir),
        ]
        visual_completed = subprocess.run(
            visual_command,
            cwd=str(output_dir),
            text=True,
            stdout=subprocess.PIPE,
            stderr=subprocess.STDOUT,
            check=False,
        )
        if visual_completed.returncode != 0:
            fail(
                "formal visual build failed before document build:\n"
                + "\n".join((visual_completed.stdout or "").splitlines()[-120:])
            )
        if visual_completed.stdout:
            print(visual_completed.stdout.rstrip())

    record_template = args.record_template or skill_dir / "assets/templates/discussion-record.tex"
    brief_template = args.brief_template or skill_dir / "assets/templates/discussion-brief.tex"
    for template in {record_template, brief_template}:
        if not template.exists():
            fail(f"missing template: {template}")

    selected_specs = [DOCUMENT_SPECS[stem] for stem in args.documents]
    results: list[BuildResult] = []
    built_stems: list[str] = []

    for spec in selected_specs:
        md_path = output_dir / f"{spec.stem}.md"
        if not md_path.exists():
            if args.allow_missing:
                print(f"Skipping missing {md_path.name}")
                continue
            fail(f"missing {md_path}")
        text = normalize_markdown(md_path)
        validate_markdown_structure(
            spec, md_path, text, legacy_structure=args.legacy_structure
        )
        topics = parse_topics(text, md_path)
        document_audit = None
        companion_audit = None
        if not args.relaxed_document_contracts:
            if spec.kind == "record":
                document_audit = validate_record_contract(md_path, text)
            elif spec.kind == "brief":
                document_audit = validate_brief_contract(md_path, text)
        if spec.kind == "companion" and not args.relaxed_companion_contract:
            companion_audit = validate_companion_contract(md_path, text)
        images = validate_markdown_images(spec, md_path, output_dir)
        md_for_latex = prepare_markdown_for_latex(spec, md_path, output_dir)
        template = brief_template if spec.kind == "brief" else record_template
        tex_path, pdf_path = build_latex(spec, output_dir, template, md_for_latex, text)
        raster_count = sum(
            1 for path in images if path.suffix.lower() in {".png", ".jpg", ".jpeg"}
        )
        pages = inspect_pdf(spec, output_dir, pdf_path, raster_count)
        results.append(
            BuildResult(
                spec=spec,
                md_path=md_path,
                tex_path=tex_path,
                pdf_path=pdf_path,
                pages=pages,
                images=images,
                topics=topics,
                companion_audit=companion_audit,
                document_audit=document_audit,
            )
        )
        built_stems.append(spec.stem)
        print(f"Built {pdf_path} ({pages} pages)")

    if not results:
        fail("no documents were built")
    if not args.skip_topic_alignment:
        validate_topic_alignment(results)
        validate_brief_length(
            results,
            args.brief_min_pages,
            args.brief_max_pages,
            args.brief_max_ratio,
        )
    question_audit = None
    if not args.relaxed_question_ledger and not args.allow_missing:
        question_audit = validate_question_ledger(output_dir, results)
    write_build_report(output_dir, results, question_audit)

    if not args.keep_build_files:
        clean_build_files(output_dir, built_stems)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
