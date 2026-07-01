# MDR contracts

## 1. Workflow contract

The skill is LLM-authored and script-audited.

Scripts handle file inventory, extraction, semantic curation, ledgers, domain/visual planning, authoring packets, and gates. They do not write the final prose by filling a topic template.

Default preparation:

```bash
python3 scripts/discussion_records.py run-all \
  --input /path/to/materials \
  --work-dir discussion_work/<slug> \
  --slug <slug> \
  --domain-profile general \
  --expand-archives
```

After `run-all`, author the final TeX from:

```text
compose/authoring-packet.txt
handoff/llm-context-pack.txt
handoff/augmentation-queue.txt
handoff/research-plan.txt
templates/discussion-note.tex
```

Final checks:

```bash
python3 scripts/discussion_records.py composition-gate --work-dir discussion_work/<slug> --strict
python3 scripts/discussion_records.py quality-gate --work-dir discussion_work/<slug> --strict
python3 scripts/discussion_records.py validate-all --work-dir discussion_work/<slug> --strict
```

## 2. TeX output contract

Final output is exactly one TeX file:

```text
deliverables/discussion-note.tex
```

The TeX file must load `hyperref` / `bookmark`, provide a linked table of contents, and place the table of contents on its own page.

The content organization follows the original MDR discussion-record style, not the failed ledger-expanded style:

```text
Title page
Linked TOC on its own page

Chapter 1. 讨论概览、背景与已完成工作
  1.1 场景、参与者与目标
  1.2 材料与核验范围
  1.3 核心结论预览

Topic chapters
  问题与重要性
  背景、约束与定义       # optional but encouraged for technical topics
  讨论中的尝试、证据与推理
  结果与当前状态
  To do list / 后续行动

Final chapter. 结论、分歧、风险与下一步
  决定、结果与验证状态
  分歧、开放问题与风险
  来源、原始材料与待核验
```

## 3. Note writing contract

The final note must be readable synthesis. It should answer:

- What was the real discussion problem?
- Why did it matter?
- What background, constraints, definitions, and prior material are needed?
- What evidence, equations, calculations, objections, and decisions appeared?
- What can be reconstructed reliably?
- What remains uncertain, and what should be done next?

The final note must not read like an audit ledger. Do not paste object tables, empty fields, raw ASR fragments, or generated placeholders into the main body.

Oral mentions require effort. If a speaker mentions a paper, person, equation, code package, tool, idea, worry, or action only orally, the author must either:

1. conservatively normalize it from context and source evidence;
2. strengthen it with clearly labeled external research / ARC / model-derived reasoning / calculation / verification; or
3. place it in the final source-review section as a precise uncertainty.

Do not leave important oral-only material as raw transcript fragments.

## 4. Formal and visual contract

Use formal content only when it is confirmed or explicitly reconstructed with a label such as `model-derived`, `calculation`, or `verification`.

Garbled ASR/OCR formula text must be kept in review artifacts or the final “来源、原始材料与待核验” section, not turned into equation names, search queries, or topic titles.

Required diagrams must be LaTeX-native. Feynman diagrams use `tikz-feynman` or `feynmp-auto` style source. A generic diagram scaffold is not acceptable in the final note unless its topology and labels are supported by the discussion evidence.

## 5. Quality contract

`composition-gate` blocks final notes that contain:

```text
MDR-AUGMENT
No clean ... extracted
No formal content item registered
No diagram candidate was planned
kind equation status ...
Evidence scaffold
Source fragment: ...
raw timestamp headings
starter/authoring instructions
```

`quality-gate --strict` and `validate-all --strict` must pass before final handoff. `render-final --pdf` refuses to build a PDF if the composition gate would fail.
