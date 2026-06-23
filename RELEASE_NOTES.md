# Release Notes

## v2.5.1-local

This repository version combines upstream-style v2.5.0 domain-native formal visuals with the local v2.4.1 topic-level action-table hardening.

Main changes:

- Formal domain diagrams now have reproducible source/provenance requirements.
- Feynman diagrams must be generated from `tikz-feynman` or `feynmp-auto` sources and compiled to vector PDF.
- `visual-build-report.json` records source and artifact SHA-256 values.
- The quality gate rejects hand-drawn PNG/JPG substitutes for required Feynman diagrams.
- Formal visual source rendering uses a restricted command/path model.
- Every core topic chapter in `discussion-record` still must end with `To do list / 后续行动`.
- The topic action table must contain `动机 | 任务 | 目的 | 负责人 | 期限 | 完成标准`.
- Unknown owner and deadline values must be written as `待确认`; they must not be invented.

The Skill remains general-purpose. It does not encode a fixed physics topic, paper, formula, or project-specific example.

## v2.4.1-topic-actions

This GitHub-ready package is based on `multimodal-discussion-records` v2.4.0 with an additional topic-action hardening layer.

Main changes:

- Every core topic chapter in `discussion-record` must end with `To do list / 后续行动`.
- The topic action table must contain `动机 | 任务 | 目的 | 负责人 | 期限 | 完成标准`.
- Unknown owner and deadline values must be written as `待确认`; they must not be invented.
- The quality gate requires `topic_actions_required=true` and `topic_actions_review_complete=true` for each topic.
- The build audit rejects empty action rows, placeholder cells, overly generic tasks such as `继续研究`, and blank owner/deadline cells.

The Skill remains general-purpose. It does not encode a fixed physics topic, paper, formula, or project-specific example.
