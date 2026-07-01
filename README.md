# multimodal-discussion-records

This repository mirrors the currently loaded Codex skill
`multimodal-discussion-records`.

The skill turns multimodal discussion materials into one readable, source-traceable
Chinese LaTeX discussion record. It is intentionally:

- LLM-authored: the final prose is written by a human or LLM author.
- Script-audited: local scripts inventory, extract, curate, prepare authoring
  packets, and enforce quality gates.
- Single-output: the final user-facing document is
  `deliverables/discussion-note.tex`.

## Repository Layout

```text
SKILL.md                              # Codex skill prompt and operating contract
configs/discussion-records-policy.json # Machine-readable workflow policy
references/contracts.md               # Compact human-readable contracts
schemas/mdr-artifacts.schema.json      # Artifact schema bundle
scripts/discussion_records.py          # Public CLI entry point
scripts/mdr_core/                      # Workflow engine, handoff, policy loading
templates/discussion-note.tex          # Final TeX starting template
templates/tikz-*.tex                   # LaTeX-native diagram templates
tests/smoke/                           # Tiny sample input and expected files list
```

## Quick Start

Check the local environment:

```bash
python3 scripts/discussion_records.py doctor
```

Run the preparation pipeline:

```bash
python3 scripts/discussion_records.py run-all \
  --input /path/to/materials \
  --work-dir discussion_work/example \
  --slug example \
  --domain-profile general \
  --expand-archives
```

Then author the final TeX file yourself from:

```text
discussion_work/example/compose/authoring-packet.txt
discussion_work/example/handoff/llm-context-pack.txt
discussion_work/example/handoff/augmentation-queue.txt
discussion_work/example/handoff/research-plan.txt
templates/discussion-note.tex
```

The final file must be:

```text
discussion_work/example/deliverables/discussion-note.tex
```

Before handoff, run:

```bash
python3 scripts/discussion_records.py composition-gate --work-dir discussion_work/example --strict
python3 scripts/discussion_records.py quality-gate --work-dir discussion_work/example --strict
python3 scripts/discussion_records.py validate-all --work-dir discussion_work/example --strict
```

Render a PDF when a local TeX toolchain is available:

```bash
python3 scripts/discussion_records.py render-final --work-dir discussion_work/example --pdf
```

## Install As A Codex Skill

Clone this repository into your Codex skills directory:

```bash
git clone https://github.com/xingkaizhang77-sketch/multimodal-discussion-records.git \
  ~/.codex/skills/multimodal-discussion-records
```

Or update an existing installation:

```bash
cd ~/.codex/skills/multimodal-discussion-records
git pull
```

See `INSTALL.md` and `ENVIRONMENT_AND_DEPENDENCIES.md` for environment details.

## Contract Summary

The final note must use the original MDR organization:

1. Title page and linked table of contents on its own page.
2. Chapter 1: overview, background, completed work, material scope, and core conclusions.
3. One chapter per real discussion topic.
4. Final chapter: conclusions, disagreements, risks, next steps, and source review.

Do not produce final Markdown deliverables. Do not paste raw ASR/OCR fragments,
ledger rows, placeholders, `MDR-AUGMENT`, or generic diagram scaffolds into the
final TeX.
