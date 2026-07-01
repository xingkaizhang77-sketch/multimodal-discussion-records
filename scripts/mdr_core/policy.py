"""Policy loading for multimodal-discussion-records.

The JSON file in configs/ is the single source of truth. This module only owns
lookup, validation-friendly fallback reporting, and path expansion.
"""
from __future__ import annotations

import json
import os
from pathlib import Path
from typing import Any, Dict, List, Optional

MINIMAL_FALLBACK_POLICY: Dict[str, Any] = {
    "schema_version": "mdr-policy-missing",
    "policy_version": "missing-policy-fallback",
    "policy_missing": True,
    "policy_error": "configs/discussion-records-policy.json not found",
    "stage_order": [],
    "default_outputs": {},
    "document_contract": {"mode": "single-document", "main_output": "deliverables/discussion-note.tex"},
    "open_like_question_statuses": ["open", "blocked", "needs-evidence", "needs-review", "partially-answered", "partially-resolved"],
    "high_attention_topic_statuses": ["open", "blocked", "needs-evidence", "partially-resolved"],
}


def repo_root() -> Path:
    """Return repository root for either scripts/ or scripts/mdr_core layouts."""
    here = Path(__file__).resolve()
    for candidate in [here.parent, *here.parents]:
        if (candidate / "configs" / "discussion-records-policy.json").exists() or (candidate / "SKILL.md").exists():
            return candidate
    return here.parents[2]


def load_policy(work_dir: Optional[Path] = None) -> Dict[str, Any]:
    """Load execution policy from config; return a tiny failure marker if missing."""
    candidates: List[Path] = []
    env = os.environ.get("MDR_POLICY")
    if env:
        candidates.append(Path(env).expanduser())
    if work_dir:
        candidates.append(work_dir / "configs" / "discussion-records-policy.json")
        candidates.append(work_dir / "discussion-records-policy.json")
    candidates.append(repo_root() / "configs" / "discussion-records-policy.json")
    for candidate in candidates:
        try:
            if candidate.exists():
                data = json.loads(candidate.read_text(encoding="utf-8"))
                data.setdefault("_policy_path", str(candidate))
                return data
        except Exception as exc:
            fallback = dict(MINIMAL_FALLBACK_POLICY)
            fallback["policy_error"] = f"could not read {candidate}: {exc}"
            return fallback
    return dict(MINIMAL_FALLBACK_POLICY)


def expected_outputs_for(cmd: str, work_dir: Path, policy: Optional[Dict[str, Any]] = None) -> List[Path]:
    policy = policy or load_policy(work_dir)
    rels = policy.get("default_outputs", {}).get(cmd, [])
    return [work_dir / r for r in rels]
