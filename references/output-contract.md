# 输出合同：三层讨论交付包

## 默认目录

```text
output/<discussion-slug>/
├── workflow-manifest.json
├── discussion-record.md
├── discussion-record.tex
├── discussion-record.pdf
├── discussion-brief.md
├── discussion-brief.tex
├── discussion-brief.pdf
├── discussion-companion.md
├── discussion-companion.tex
├── discussion-companion.pdf
├── question-ledger.md
├── references.bib                 # 使用外部资料时
├── source-map.md                  # 来源复杂时
├── visual-build-report.json       # 使用领域正式图时
├── build-report.json
├── quality-gate-report.json
└── assets/
    └── figures/
        ├── evidence/
        └── explanatory/
```

可保留转写、OCR、证据 JSONL 等中间证据，但它们不是三份主要阅读成品。最终目录不得保留 `repair-request.md`、临时渲染目录和构建垃圾。

## 三份文档职责

| 文件 | 首要目标 | 对讨论历史的处理 | 外部知识 | 图片策略 |
|---|---|---|---|---|
| `discussion-record` | 忠实、完整、按逻辑重组并让专业读者看懂问题 | 可重组、规范化和补必要背景，不改变原讨论状态 | 明确标注的背景补全或核验 | 正文用必要解释图，原图集中附录 |
| `discussion-brief` | 快速理解问题、最短充分理由、结论和行动 | 强压缩和去重，不倒灌 companion 新答案 | 只保留支撑核心结论的最少内容 | 默认禁用原始证据图，解释图从严 |
| `discussion-companion` | 把讨论中卡住的问题继续推进到答案或精确停止点 | 可重写问题并独立完成求解 | 使用与主题匹配的可靠来源和工具 | 优先重绘图、数据图、结构图，不放原始照片 |

三份文档中的事实、讨论状态、topic-id 和问题映射不能矛盾。

## workflow manifest

`workflow-manifest.json` 是正式质量门禁的输入。它至少记录：

- Skill 版本和 domain profile；
- 材料清点、全量读取和提取复核状态；
- `materials.sources` 中每份实际输入的读取、复核、覆盖说明或排除理由；
- 已读取的 Skill reference 文件；
- 显式问题、隐含问题和被点名对象扫描；
- 每个主题的 formal problem、required content modes、visual need、必需图类型和使用文档；
- `visuals.items` 中每幅解释图的图源、生成工具、产物、用途和复核状态；
- physics profile、paper/arXiv 与费曼图状态；
- ARC 可用性、触发、使用、拒绝/回退原因和证据 ID。

它是过程审计，不是会议正文。不得虚假勾选。

## 主题对齐

核心议题通过稳定 `topic-id` 对齐：

```markdown
<!-- topic-id: model-evaluation -->
# 模型评估方案
```

三份文档的 ID 和顺序相同；标题可按读者目的重述。manifest 的 `topic_plan` 必须与它们完全对应。

## 内容模式

每个主题声明：

```markdown
<!-- content-mode: equations, sources -->
```

允许值：`equations`、`code`、`data`、`decision`、`design`、`sources`、`prose`、`none`。manifest 中计划为必要的 formal mode 必须进入 record，并在 brief 与 companion 中保留相应最低充分内容。

physics profile 下，`formal_problem: true` 的主题必须包含 `equations`。

## 完整记录角色

```markdown
<!-- record-role: problem -->
<!-- record-role: context -->       # 可选
<!-- record-role: process -->
<!-- record-role: outcome -->
<!-- record-role: topic-actions -->
```

`problem` 中还要使用：

```markdown
<!-- problem-element: motivation -->
<!-- problem-element: question -->
```

`topic-actions` 必须是每个核心主题章的最后一节，并用 Markdown 表格展示 `动机 | 任务 | 目的 | 负责人 | 期限 | 完成标准`。负责人和期限只有原讨论明确指定时填写，否则写“待确认”；最后一章的总行动汇总不能替代各 topic 的行动表。

## 精简版角色

```markdown
<!-- brief-role: problem -->
<!-- brief-role: reasoning -->
<!-- brief-role: conclusion -->
```

## 伴读角色

```markdown
<!-- resolution-status: complete -->
<!-- content-mode: equations, sources -->
<!-- companion-role: problem -->
<!-- companion-role: foundations -->     # 可选
<!-- companion-role: solution -->
<!-- companion-role: answer -->
<!-- companion-role: verification -->
<!-- companion-role: comparison -->      # 可选
<!-- companion-role: remaining -->       # 可选
```

## 公式正式角色与来源

公式型主题使用：

- record：`problem-definition`、`mechanism`、`result`；
- brief：`problem-definition`、`conclusion-support`；
- companion：`target-definition`、`derivation`、`result`、`verification`。

每个正式角色后声明 `formal-source` 并展示具体公式。见 `visuals-and-formal-content.md`。

## 问题台账

`question-ledger.md` 同时覆盖显式与隐含问题：

```markdown
| 问题 ID | 问题类型 | 原始表述 | 纳入依据 | 来源锚点 | topic-id | 进入伴读 | 回答位置 | 状态 | 未完全回答原因 |
|---|---|---|---|---|---|---|---|---|---|
```

问题类型：

- `explicit`：参与者直接提出；
- `implicit`：反复关注、逻辑依赖或行动所隐含的问题，必须说明纳入依据。

状态：

- `answered`；
- `partially-answered`；
- `blocked`；
- `record-only`；
- `out-of-scope`。

进入伴读的问题必须在对应 `answer` 区使用：

```markdown
<!-- answers-question: Q-topic-01 -->
```

随后给出直接答案、条件化答案或精确停止结论。


## 图示来源合同

所有被三份主文档引用的解释图都登记在 `visuals.items`。普通解释图可以没有 TeX 图源，但仍要记录生成工具、最终文件和使用文档。领域正式图必须同时保留可编辑源文件和最终产物。费曼图只接受 `tikz-feynman` 或 `feynmp-auto` 源文件，并由 `render_formal_visuals.py` 生成矢量 PDF。详见 `domain-native-visuals.md`。

## 页面目标

- record：由材料复杂度决定，通过章节合并、去重和图像管理控制；
- brief：默认 4--8 页；大型包或三个以上主题默认不得少于 4 页，也不得超过 record 一半；
- companion：由求解深度决定，不设默认上限。

若极小讨论不足以支持 4 页，构建脚本允许较低最低页数；不得为了凑页复制内容。

## 单一证据基础

每份 LaTeX/PDF 只由对应 Markdown 确定性生成。三份 Markdown 共享来源、主题、问题、术语和事实状态；不人工维护 Markdown 与 LaTeX 两套正文。

## 构建和质量报告

`visual-build-report.json` 记录领域正式图的生成工具、图源与产物 SHA-256；`build-report.json` 记录 PDF 页数、主题、角色、content mode、公式角色、问题映射、图示构建摘要和 warning。它们不能单独证明专业内容正确。

`quality-gate-report.json` 记录 workflow preflight、构建、PDF 审计和修订尝试。最终状态必须为 `passed`。

## 文件命名与兼容性

新任务使用 `discussion-record.*`、`discussion-brief.*` 和 `discussion-companion.*`。旧 `discussion-learning-note.*` 仅保留显式兼容入口。安装包和正式交付压缩包都只包含一个顶层目录。
