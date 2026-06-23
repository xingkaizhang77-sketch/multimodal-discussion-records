# multimodal-discussion-records

`multimodal-discussion-records` is a Codex Skill for turning multimodal discussion materials into a structured research or project discussion package.

It is designed for research discussions, group meetings, technical reviews, project retrospectives, design reviews, literature discussions, and mixed-topic collaboration. It works with materials such as audio, images, whiteboards, handwritten drafts, text notes, PDFs, code, and data.

## What It Produces

By default the Skill produces three coordinated deliverables:

- `discussion-record`: a complete Chinese discussion record reorganized by logic and topic, not by raw timeline;
- `discussion-brief`: a shorter version that preserves the minimum necessary formal content, definitions, formulas, data, code, comparisons, or diagrams;
- `discussion-companion`: a solution-oriented companion that continues from unclear or blocked discussion questions toward derivations, calculations, analysis, implementation, verification, an answer, or a precise stopping point.

The documents share the same evidence base, topic order, `topic-id` mapping, question ledger, and status distinctions.

## Key Features

- Multimodal evidence handling: audio, images, whiteboards, notes, PDFs, code, and data.
- Strict status separation: proposal, tendency, decision, execution, verification, rejection, pause, and open issue.
- Source tracing for participants, claims, equations, decisions, and action items.
- Logical reconstruction around motivation, real question, reasoning process, result status, and next actions.
- Required topic-level `To do list / 后续行动` tables at the end of every core topic chapter.
- Formula, code, data, decision, design, and source-content modes triggered by the actual discussion.
- Domain-native formal visuals: professional diagrams that carry formal meaning must keep reproducible sources and compiled vector outputs.
- Feynman diagrams, when genuinely needed, must use `tikz-feynman` or `feynmp-auto`; hand-drawn PNG/JPG substitutes are rejected by the quality gate.
- Optional `physics profile` for stricter physics problem definitions, formulas, derivations, interpretation, limits, and verification.
- Conditional ARC integration for theoretical physics papers, arXiv/INSPIRE, numbered equations, and citation-driven research workflows.
- A workflow manifest and strict quality gate for checking material coverage, topic mapping, document contracts, PDF builds, and repair loops.

## Repository Layout

```text
.
├── SKILL.md
├── INSTALL.md
├── CHANGELOG.md
├── ENVIRONMENT_AND_DEPENDENCIES.md
├── USAGE_EXAMPLES.md
├── SHARING_NOTES.md
├── agents/
├── assets/
│   ├── starters/
│   └── templates/
├── references/
├── scripts/
├── requirements-build.txt
└── requirements-optional.txt
```

## Install

Clone or download this repository, then copy the whole repository directory to:

```text
~/.codex/skills/multimodal-discussion-records
```

Then restart Codex or start a new conversation.

Run the environment check:

```bash
python3 ~/.codex/skills/multimodal-discussion-records/scripts/validate_environment.py
```

See [INSTALL.md](INSTALL.md) for detailed setup and workflow instructions.

## Minimal Usage

```text
Use multimodal-discussion-records to process the audio, whiteboard photos, notes,
PDFs, code, and data in ./materials/discussion/.

Generate discussion-record, discussion-brief, and discussion-companion.
If the material is physics-related, enable physics profile. If arXiv papers or
numbered equations are involved and ARC is available, use ARC according to its
own rules.
```

More examples are in [USAGE_EXAMPLES.md](USAGE_EXAMPLES.md).

## Environment

Core build dependencies include Python 3, Pandoc, LaTeX/latexmk, Poppler PDF tools, and `pypdf`.

Optional but useful tools include `ffmpeg`, `faster-whisper`, Pillow, SVG converters, `pdftotext`, curl, and ARC.

See [ENVIRONMENT_AND_DEPENDENCIES.md](ENVIRONMENT_AND_DEPENDENCIES.md).

For concrete local ASR/OCR setup commands, see [LOCAL_MULTIMODAL_SETUP.md](LOCAL_MULTIMODAL_SETUP.md).

For domain-native formal visuals and Feynman diagram requirements, see [references/domain-native-visuals.md](references/domain-native-visuals.md).

## Important Boundaries

This repository contains the Skill rules, scripts, templates, and references. It does not include:

- ASR/OCR model weights;
- ARC itself;
- LaTeX, Pandoc, Poppler, ffmpeg, or browser tooling;
- API keys, credentials, caches, or user data;
- real discussion materials.

Missing optional tools should be handled by fallback, low-confidence marking, or explicit repair notes.

## License

No open-source license has been selected yet. See [LICENSE](LICENSE).
