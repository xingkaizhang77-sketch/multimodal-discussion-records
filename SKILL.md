---
name: multimodal-discussion-records
description: Build one highly readable, source-traceable Chinese LaTeX discussion record from multimodal discussion materials. Scripts inventory/extract/audit; the LLM/human authors the final prose in the original MDR discussion-record organization.
---
# multimodal-discussion-records

Use this skill for research discussions, project meetings, whiteboards, chats, notes, PDFs, slides, code, datasets, and references that must become **one clean Chinese LaTeX discussion record**.

## Final output

The final user-facing source is exactly one TeX document:

```text
deliverables/discussion-note.tex
```

Do not produce a Markdown note. Do not produce separate `discussion-record.md`, `discussion-brief.md`, or `discussion-companion.md` final files. Follow the original MDR discussion-record organization, now implemented as a TeX template.

The TeX document must:

- load `hyperref` / `bookmark`;
- include a linked `\tableofcontents`;
- put the table of contents on its own page;
- use the original MDR chapter structure: overview -> topic chapters -> conclusion/risk/next steps.

The starting template is:

```text
templates/discussion-note.tex
```

## Core principle

This skill is **LLM-authored, script-audited**.

Scripts prepare inventories, source coverage, extracted objects, curated topic hints, uncertain term lists, diagram candidates, authoring packets, and quality gates. Scripts must not auto-fill the final prose from ledger fields. The final TeX must be a readable discussion record, not a machine-expanded report.

## Standard workflow

Prepare the audit and authoring materials:

```bash
python3 scripts/discussion_records.py doctor
python3 scripts/discussion_records.py run-all \
  --input /path/to/materials \
  --work-dir discussion_work/<slug> \
  --slug <slug> \
  --domain-profile general \
  --expand-archives
```

Then read the compact authoring surface:

```text
compose/authoring-packet.txt
handoff/llm-context-pack.txt
handoff/augmentation-queue.txt
handoff/research-plan.txt
templates/discussion-note.tex
```

Write the final note yourself as clean TeX:

```text
deliverables/discussion-note.tex
```

The final TeX must contain this marker near the top:

```tex
% MDR-AUTHORED-NOTE
```

Before final handoff:

```bash
python3 scripts/discussion_records.py composition-gate --work-dir discussion_work/<slug> --strict
python3 scripts/discussion_records.py quality-gate --work-dir discussion_work/<slug> --strict
python3 scripts/discussion_records.py validate-all --work-dir discussion_work/<slug> --strict
```

Only after those pass, render if desired:

```bash
python3 scripts/discussion_records.py render-final --work-dir discussion_work/<slug> --pdf
```

If a strict gate fails, return `quality/repair-request.txt` or `quality/composition-quality-report.txt` instead of claiming completion.

## Required document organization

Use the same content organization as the original MDR examples:

```text
Title page
Linked table of contents on its own page

Chapter 1. 讨论概览、背景与已完成工作
  1.1 场景、参与者与目标
  1.2 材料与核验范围
  1.3 核心结论预览

Chapter 2..N. One real discussion topic per chapter
  x.1 问题与重要性
  x.2 背景、约束与定义       # include when needed
  x.3 讨论中的尝试、证据与推理
  x.4 结果与当前状态
  x.5 To do list / 后续行动

Final chapter. 结论、分歧、风险与下一步
  决定、结果与验证状态
  分歧、开放问题与风险
  来源、原始材料与待核验
```

## Writing rules

- Main topic chapters should be real research/project topics, not workflow buckets or raw ASR fragments.
- Keep the style close to the original MDR record: compact overview, narrative topic chapters, explicit status, and concrete to-do tables.
- Oral mentions need real editorial effort. People, papers, tools, equations, packages, research directions, worries, and next actions mentioned orally must be conservatively normalized, contextualized, and either integrated into the topic narrative or placed in the final source/review section. Do not merely quote raw ASR.
- Treat ASR/OCR as noisy. Low-confidence fragments, isolated filler phrases, and uncertain terms go to review, not main claims.
- Never paste `MDR-AUGMENT`, `No clean ...`, `kind equation status ...`, raw `Source fragment: ...`, or generic diagram scaffolds into the final TeX.
- External research, ARC results, LLM-derived reasoning, calculations, and verification may be used to strengthen oral-only material, but label them clearly and never rewrite them as original discussion consensus.
- Open questions remain open unless an anchored decision, check, calculation, or clearly labeled post-discussion result changes them.
- Required formal diagrams must have LaTeX-native source. Feynman-style diagrams use `tikz-feynman` or `feynmp-auto` style sources, with TikZ fallback. Do not include a generic p1/p2/k1/k2 scaffold unless the topology and labels are supported by evidence.
- Do not execute untrusted code or notebooks. Remote ASR/OCR/VLM services are off by default unless the user explicitly requests them and the environment supports them.

## Compact references

Read only when customizing or debugging:

```text
references/contracts.md
configs/discussion-records-policy.json
```
