"""LLM handoff artifacts for multimodal-discussion-records.

These files intentionally summarize the large audit artifacts into a small,
actionable context pack. Full ledgers remain authoritative; handoff/* is the
low-token working surface for post-discussion research, derivation, calculation,
and formal diagram repair.
"""
from __future__ import annotations

import json
from pathlib import Path
from typing import Any, Dict, Iterable, List, Tuple

OPEN_LIKE = {"open", "blocked", "needs-evidence", "needs-review", "partially-answered", "partially-resolved"}
FORMAL_NEEDS = {"needs-source", "needs-derivation", "needs-execution", "needs-human-review"}
HIGH_PRIORITY = {"high", "medium"}


def _compact(text: str, limit: int = 180) -> str:
    text = " ".join(str(text or "").split())
    if len(text) <= limit:
        return text
    return text[: max(0, limit - 1)].rstrip() + "…"


def _topics(payloads: Dict[str, Any]) -> List[Dict[str, Any]]:
    return payloads.get("topic_map", {}).get("topics", []) if isinstance(payloads.get("topic_map"), dict) else []


def _questions(payloads: Dict[str, Any]) -> List[Dict[str, Any]]:
    return payloads.get("question_ledger", {}).get("questions", []) if isinstance(payloads.get("question_ledger"), dict) else []


def _objects(payloads: Dict[str, Any]) -> List[Dict[str, Any]]:
    return payloads.get("objects", []) or []


def _formal_items(payloads: Dict[str, Any]) -> List[Dict[str, Any]]:
    return payloads.get("formal_register", {}).get("items", []) if isinstance(payloads.get("formal_register"), dict) else []


def _domain_rows(payloads: Dict[str, Any]) -> List[Dict[str, Any]]:
    return payloads.get("domain_report", {}).get("topics", []) if isinstance(payloads.get("domain_report"), dict) else []


def _diagrams(payloads: Dict[str, Any]) -> List[Dict[str, Any]]:
    return payloads.get("diagram_plan", {}).get("diagrams", []) if isinstance(payloads.get("diagram_plan"), dict) else []


def _questions_for(tid: str, questions: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
    return [q for q in questions if q.get("topic_id") == tid]


def _formal_for(tid: str, formal_items: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
    return [f for f in formal_items if f.get("topic_id") == tid]


def _diagrams_for(tid: str, diagrams: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
    return [d for d in diagrams if d.get("topic_id") == tid]


def _objects_for(topic: Dict[str, Any], objects: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
    object_ids = set(topic.get("object_ids", []) or [])
    return [o for o in objects if o.get("object_id") in object_ids]


def _profiles_for(tid: str, domain_rows: List[Dict[str, Any]]) -> List[str]:
    for row in domain_rows:
        if row.get("topic_id") == tid:
            return list(row.get("profiles", []) or [])
    return []


def _needs_for_topic(topic: Dict[str, Any], qs: List[Dict[str, Any]], fis: List[Dict[str, Any]], diags: List[Dict[str, Any]]) -> Tuple[bool, List[str]]:
    reasons: List[str] = []
    if topic.get("status") in OPEN_LIKE or topic.get("needs_completion") or topic.get("needs_companion"):
        reasons.append("topic status requires continuation or review")
    qids = [q.get("question_id", "") for q in qs if q.get("status") in OPEN_LIKE or q.get("completion_priority", q.get("companion_priority")) in HIGH_PRIORITY]
    if qids:
        reasons.append("open/high-priority questions: " + ", ".join(x for x in qids if x))
    fids = [f.get("formal_id", "") for f in fis if f.get("verification_status") in FORMAL_NEEDS]
    if fids:
        reasons.append("formal verification/derivation needed: " + ", ".join(x for x in fids if x))
    dids = [d.get("diagram_id", "") for d in diags if d.get("required")]
    if dids:
        reasons.append("required diagram source/review: " + ", ".join(x for x in dids if x))
    return bool(reasons), reasons


def _task_type(profiles: List[str], reasons: List[str]) -> str:
    reason_text = " ".join(reasons).lower()
    if "diagram" in reason_text:
        return "diagram"
    if any(p in {"literature"} for p in profiles):
        return "external-research"
    if any(p in {"physics", "math"} for p in profiles) and any(k in reason_text for k in ["formal", "derivation", "verification"]):
        return "model-derivation"
    if any(p in {"data"} for p in profiles):
        return "calculation"
    if any(p in {"code"} for p in profiles):
        return "code-inspection"
    if "open" in reason_text or "source" in reason_text:
        return "external-research"
    return "model-derivation"


def _suggested_queries(topic: Dict[str, Any], qs: List[Dict[str, Any]], profiles: List[str]) -> List[str]:
    title = topic.get("canonical_title") or topic.get("summary") or topic.get("topic_id")
    questions = [_compact(q.get("text", ""), 120) for q in qs[:2] if q.get("text")]
    base = _compact(" ".join([str(title)] + questions), 180)
    queries: List[str] = []
    if any(p in {"physics", "math", "literature"} for p in profiles):
        queries += [f"arXiv {base}", f"{base} derivation", f"{base} review"]
    elif any(p in {"code"} for p in profiles):
        queries += [f"official documentation {base}", f"repository {base}"]
    elif any(p in {"data"} for p in profiles):
        queries += [f"{base} dataset method", f"{base} calculation"]
    else:
        queries += [base, f"{base} background"]
    return [q for q in queries if q.strip()][:4]


def build_augmentation_tasks(payloads: Dict[str, Any]) -> List[Dict[str, Any]]:
    topics = _topics(payloads)
    questions = _questions(payloads)
    objects = _objects(payloads)
    formal_items = _formal_items(payloads)
    domain_rows = _domain_rows(payloads)
    diagrams = _diagrams(payloads)
    tasks: List[Dict[str, Any]] = []
    for topic in topics:
        tid = topic.get("topic_id", "T000")
        qs = _questions_for(tid, questions)
        fis = _formal_for(tid, formal_items)
        diags = _diagrams_for(tid, diagrams)
        needs, reasons = _needs_for_topic(topic, qs, fis, diags)
        if not needs:
            continue
        profiles = _profiles_for(tid, domain_rows)
        topic_objects = _objects_for(topic, objects)
        evidence = []
        for obj in topic_objects[:8]:
            evidence.append({
                "object_id": obj.get("object_id"),
                "object_type": obj.get("object_type"),
                "source_ids": obj.get("source_ids", []),
                "block_ids": obj.get("block_ids", []),
                "text": _compact(obj.get("text", ""), 220),
            })
        target = f"deliverables/discussion-note.tex#{tid}"
        task_type = _task_type(profiles, reasons)
        label = "external-research" if task_type in {"external-research", "citation-check"} else "model-derived"
        if task_type == "calculation":
            label = "calculation"
        if task_type == "diagram":
            label = "verification"
        tasks.append({
            "task_id": f"A{len(tasks)+1:03d}",
            "topic_id": tid,
            "task_type": task_type,
            "required_output_label": label,
            "target_section": target,
            "question": _compact("; ".join(q.get("text", "") for q in qs if q.get("text")) or topic.get("canonical_title", ""), 260),
            "minimal_context": _compact(topic.get("summary") or topic.get("canonical_title") or "", 360),
            "reasons": reasons,
            "profiles": profiles,
            "evidence_anchors": evidence,
            "suggested_queries": _suggested_queries(topic, qs, profiles),
            "completion_rule": "Use this task while authoring the final TeX note. The final note must contain labeled content or a precise remaining-gap explanation, not an MDR-AUGMENT marker. Do not rewrite discussion evidence as if external/model-derived material was said in the meeting.",
        })
    return tasks


def _quality_snapshot(work_dir: Path) -> Dict[str, Any]:
    path = work_dir / "quality" / "final-quality-report.json"
    if not path.exists():
        return {"available": False}
    try:
        report = json.loads(path.read_text(encoding="utf-8"))
        return {
            "available": True,
            "passed": report.get("passed"),
            "errors": report.get("errors", [])[:20],
            "warnings": report.get("warnings", [])[:30],
        }
    except Exception as exc:  # pragma: no cover - defensive
        return {"available": False, "error": str(exc)}


def write_llm_context_pack(path: Path, work_dir: Path, payloads: Dict[str, Any], tasks: List[Dict[str, Any]]) -> None:
    topics = _topics(payloads)
    questions = _questions(payloads)
    inventory = payloads.get("inventory", {}) if isinstance(payloads.get("inventory"), dict) else {}
    sources = inventory.get("sources", []) if isinstance(inventory, dict) else []
    diagrams = _diagrams(payloads)
    qsnap = _quality_snapshot(work_dir)
    lines: List[str] = [
        "# MDR LLM context pack",
        "",
        "Purpose: use this small handoff file together with compose/authoring-packet.txt when authoring or repairing the note.",
        "",
        "## Goal and non-negotiables",
        "",
        "- Final document: `deliverables/discussion-note.tex` only; it must be LLM/human authored and pass composition-gate.",
        "- Use the original MDR chapter organization: overview chapter, real topic chapters, and final conclusion/risk/source-review chapter.",
        "- Author the final TeX prose yourself from the packet; do not paste raw ledger rows or MDR-AUGMENT markers.",
        "- Use labeled external research, model-derived derivation, calculation, verification, or remaining-gap text where completion is needed.",
        "- Keep discussion evidence separate from pre-read, post-discussion, external, and model-derived material.",
        "- Required formal diagrams must have LaTeX-native source; Feynman diagrams use `tikz-feynman`/`feynmp-auto` style source.",
        "",
        "## Material coverage summary",
        "",
        f"- Inventoried sources: `{len(sources)}`",
        f"- Topics: `{len(topics)}`",
        f"- Questions: `{len(questions)}`",
        f"- Diagram candidates: `{len(diagrams)}`",
        f"- Missing Stage 1–4 inputs: `{len(payloads.get('missing_inputs', []))}`",
        "",
        "| Source | Kind | Role | Origin | Coverage | Path |",
        "|---|---|---|---|---|---|",
    ]
    for src in sources[:20]:
        lines.append(f"| `{src.get('source_id')}` | {src.get('kind')} | {src.get('role')} | {src.get('discussion_origin')} | {src.get('coverage')} | `{_compact(src.get('path',''), 80)}` |")
    if len(sources) > 20:
        lines.append(f"| … | … | … | … | … | {len(sources)-20} more source(s); inspect `inventory/materials-inventory.txt` only if needed. |")
    if not sources:
        lines.append("| — | — | — | — | — | no inventory loaded |")
    lines += [
        "",
        "## Topic repair surface",
        "",
        "| Topic | Status | Need | Minimal context |",
        "|---|---|---|---|",
    ]
    task_by_topic = {t["topic_id"]: t for t in tasks}
    for topic in topics:
        tid = topic.get("topic_id", "T000")
        need = task_by_topic.get(tid, {}).get("task_type", "none")
        lines.append(f"| `{tid}` | `{topic.get('status','unknown')}` | `{need}` | {_compact(topic.get('summary') or topic.get('canonical_title') or '', 180)} |")
    if not topics:
        lines.append("| — | — | — | no topic map loaded |")
    lines += [
        "",
        "## Unresolved augmentation queue",
        "",
    ]
    if tasks:
        for task in tasks:
            lines += [
                f"### {task['task_id']} — {task['topic_id']} `{task['task_type']}`",
                "",
                f"- Target: `{task['target_section']}`",
                f"- Required label: `{task['required_output_label']}`",
                f"- Question: {task['question']}",
                f"- Context: {task['minimal_context']}",
                "- Reasons:",
            ]
            lines += [f"  - {r}" for r in task.get("reasons", [])]
            lines += ["- Suggested queries:"]
            lines += [f"  - {q}" for q in task.get("suggested_queries", [])]
            anchors = task.get("evidence_anchors", [])[:5]
            lines += ["- Evidence anchors:"]
            if anchors:
                for anchor in anchors:
                    lines.append(f"  - `{anchor.get('object_id')}` `{anchor.get('object_type')}` sources `{', '.join(anchor.get('source_ids', []))}`: {_compact(anchor.get('text',''), 160)}")
            else:
                lines.append("  - no object-level evidence anchor extracted; inspect source ledgers before asserting facts")
            lines.append("")
    else:
        lines.append("No unresolved augmentation task was detected by the current ledgers.")
    lines += [
        "",
        "## Current quality snapshot",
        "",
    ]
    if qsnap.get("available"):
        lines += [f"- Quality report available: passed `{qsnap.get('passed')}`", "- Errors:"]
        lines += [f"  - {x}" for x in qsnap.get("errors", [])] or ["  - none"]
        lines += ["- Warnings:"]
        lines += [f"  - {x}" for x in qsnap.get("warnings", [])] or ["  - none"]
    else:
        lines.append("- No quality report was available when this handoff was generated. Run `quality-gate --strict` after repairs.")
    lines.append("")
    path.write_text("\n".join(lines), encoding="utf-8")


def write_augmentation_queue(path_json: Path, path_md: Path, tasks: List[Dict[str, Any]]) -> None:
    payload = {"schema_version": "mdr-augmentation-queue-v1", "tasks": tasks}
    path_json.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")
    lines = ["# Augmentation queue", "", "Process these tasks instead of rereading the full artifact tree.", "", "| Task | Topic | Type | Label | Target | Reason |", "|---|---|---|---|---|---|"]
    if tasks:
        for t in tasks:
            reason = _compact("; ".join(t.get("reasons", [])), 180)
            lines.append(f"| `{t['task_id']}` | `{t['topic_id']}` | `{t['task_type']}` | `{t['required_output_label']}` | `{t['target_section']}` | {reason} |")
    else:
        lines.append("| — | — | — | — | — | no augmentation task detected |")
    lines += ["", "## Detail", ""]
    for t in tasks:
        lines += [
            f"### {t['task_id']} — {t['topic_id']}",
            "",
            f"- Question: {t['question']}",
            f"- Minimal context: {t['minimal_context']}",
            f"- Suggested queries: {', '.join(t.get('suggested_queries', [])) or 'none'}",
            f"- Completion rule: {t['completion_rule']}",
            "",
        ]
    path_md.write_text("\n".join(lines), encoding="utf-8")


def write_research_plan(path_json: Path, path_md: Path, tasks: List[Dict[str, Any]]) -> None:
    research_tasks = [t for t in tasks if t.get("task_type") in {"external-research", "citation-check", "model-derivation", "calculation", "diagram", "code-inspection"}]
    payload = {"schema_version": "mdr-research-plan-v1", "tasks": research_tasks}
    path_json.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")
    lines = [
        "# Research and completion plan",
        "",
        "Use web/literature search when the task depends on factual, current, bibliographic, or source-specific information. Use model-derived reasoning/calculation for derivations that can be checked locally. Record the result in the relevant topic section or the final 来源、原始材料与待核验 section with an explicit label.",
        "",
    ]
    if not research_tasks:
        lines += ["No research/completion task was detected.", ""]
    by_type: Dict[str, List[Dict[str, Any]]] = {}
    for t in research_tasks:
        by_type.setdefault(t.get("task_type", "other"), []).append(t)
    for typ, rows in sorted(by_type.items()):
        lines += [f"## {typ}", "", "| Task | Topic | Query seeds | Output label |", "|---|---|---|---|"]
        for t in rows:
            lines.append(f"| `{t['task_id']}` | `{t['topic_id']}` | {_compact('; '.join(t.get('suggested_queries', [])), 220)} | `{t['required_output_label']}` |")
        lines.append("")
    path_md.write_text("\n".join(lines), encoding="utf-8")


def generate_handoff_bundle(work_dir: Path, payloads: Dict[str, Any]) -> Dict[str, Any]:
    out_dir = work_dir / "handoff"
    out_dir.mkdir(parents=True, exist_ok=True)
    tasks = build_augmentation_tasks(payloads)
    write_llm_context_pack(out_dir / "llm-context-pack.txt", work_dir, payloads, tasks)
    write_augmentation_queue(out_dir / "augmentation-queue.json", out_dir / "augmentation-queue.txt", tasks)
    write_research_plan(out_dir / "research-plan.json", out_dir / "research-plan.txt", tasks)
    manifest = {
        "schema_version": "mdr-handoff-v1",
        "task_count": len(tasks),
        "outputs": [
            "handoff/llm-context-pack.txt",
            "handoff/augmentation-queue.json",
            "handoff/augmentation-queue.txt",
            "handoff/research-plan.json",
            "handoff/research-plan.txt",
        ],
    }
    (out_dir / "handoff-manifest.json").write_text(json.dumps(manifest, ensure_ascii=False, indent=2), encoding="utf-8")
    return manifest
