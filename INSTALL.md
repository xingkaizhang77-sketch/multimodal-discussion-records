# 安装与使用

## 安装 Skill

1. 解压后确认最外层目录为：

```text
multimodal-discussion-records/
```

2. 将整个目录复制或替换到：

```text
~/.codex/skills/multimodal-discussion-records
```

3. 重启 Codex 或新建会话，然后检查环境：

```bash
python3 ~/.codex/skills/multimodal-discussion-records/scripts/validate_environment.py
```

本 Skill 只安装讨论整理规则、起始文件、PDF 模板和质量检查脚本。它不会安装、修改、升级、配置或重新打包 ARC、MCP、ASR/OCR、浏览器、模型、CLI 或其他外部工具。

## ARC 的独立关系

ARC 不是本 Skill 的依赖，也不包含在本安装包中。只有同时满足以下条件时，讨论整理流程才优先调用宿主已有 ARC：

- 启用了 physics profile；
- 任务涉及理论物理论文、arXiv/INSPIRE、编号方程上下文、引用关系或文献驱动的研究推进；
- 宿主确实提供 ARC；
- 用户没有要求禁用 ARC。

使用时必须先遵守 ARC 自身 `SKILL.md`、manual、rule 和 workflow。ARC 不可用或用户拒绝时，记录原因并回退到正式 PDF、作者/出版方原文或其他可靠一手来源。详见：

```text
references/arc-integration.md
references/tool-use-boundary.md
```

## 初始化一个讨论包

通用讨论：

```bash
python3 ~/.codex/skills/multimodal-discussion-records/scripts/init_discussion_package.py \
  /path/to/output/<discussion-slug> \
  --domain-profile general
```

物理讨论：

```bash
python3 ~/.codex/skills/multimodal-discussion-records/scripts/init_discussion_package.py \
  /path/to/output/<discussion-slug> \
  --domain-profile physics
```

初始化会创建三份起始文档、问题台账、来源表、`workflow-manifest.json` 和图像目录。它只建立结构，不代表材料已读取或内容已完成。

## 正式工作流

写作前应完成：

1. 清点并读取全部相关材料，并逐项填写 `materials.sources` 的读取、复核和覆盖说明；
2. 复核 ASR/OCR/公式/图片提取；
3. 读取本 Skill 的全部 `references/*.md`；
4. 建立显式问题、隐含问题和被点名对象清单；
5. 为每个主题决定 content mode、formal problem 和图示需求；
6. 对领域正式图登记 source/tool/rendered/used_in，并先运行图形构建；
7. 如实填写 `workflow-manifest.json`；
8. 物理任务判断 ARC 是否触发、可用和实际使用。

默认输出：

```text
discussion-record.*
discussion-brief.*
discussion-companion.*
question-ledger.md
source-map.md
workflow-manifest.json
visual-build-report.json   # 使用领域正式图时
build-report.json
quality-gate-report.json
```

三份主文档分别负责完整逻辑重构、精简理解和继续求解，不是同一正文的机械长短版。

## 正式质量门禁

低层构建命令仅用于调试：

```bash
python3 ~/.codex/skills/multimodal-discussion-records/scripts/build_discussion_package.py \
  /path/to/output/<discussion-slug>
```

正式交付必须运行：

```bash
python3 ~/.codex/skills/multimodal-discussion-records/scripts/run_quality_gate.py \
  /path/to/output/<discussion-slug>
```

门禁检查：

- workflow manifest 是否完整且与三份文档一致；
- 是否声明读取全部 Skill references；
- 显式/隐含问题和问题台账是否完整；
- record 是否包含 motivation、正式问题、讨论过程和结果状态；
- brief 是否保留最低充分的公式、代码、数据、比较或解释图；
- companion 是否完成 `问题 → 求解 → 直接答案 → 验证`；
- 公式型主题是否分别具备问题定义、机制/推导、结果和验证公式；
- 编号方程、图表、算法等被点名对象是否展示具体内容；
- physics/ARC 路由是否有真实记录；
- 领域正式图是否保留图源、由声明工具生成，并与正文引用和哈希报告一致；
- 三份 PDF 是否成功构建、可渲染、无异常空白页和结构 warning；
- 必要解释图是否具有实质图注和 55%--100% 的显式可读宽度。

失败时脚本会生成：

```text
repair-request.md
quality-gate-report.json
```

当前 agent 必须按照 `repair-request.md` 修改真实内容，然后再次运行门禁。默认不自动调用任何模型或 Codex 命令，因为 Skill 无权假定宿主的安全调用方式。

宿主已有明确、安全的修订命令时，可配置最多一次自动修订：

```bash
python3 scripts/run_quality_gate.py /path/to/output \
  --repair-command 'your-command --output {output_dir} --request {repair_request}' \
  --max-repair-attempts 1
```

这不是简单重跑构建：修订命令必须真正编辑内容。即使机器门禁通过，仍需目视检查关键 PDF 页面。

## 文档中的最低合同

### 完整记录

```markdown
<!-- content-mode: equations -->
<!-- record-role: problem -->
<!-- problem-element: motivation -->
<!-- problem-element: question -->
<!-- formal-role: problem-definition -->
<!-- formal-source: editorial-background -->
\[
  \text{定义问题的正式表达}
\]
<!-- record-role: process -->
<!-- formal-role: mechanism -->
<!-- formal-source: discussion -->
\[
  \text{机制、推理或计算关系}
\]
<!-- record-role: outcome -->
<!-- formal-role: result -->
<!-- formal-source: external-verification -->
\[
  \text{结果、诊断量或当前停止点}
\]
```

### 精简版

```markdown
<!-- content-mode: equations -->
<!-- brief-role: problem -->
<!-- formal-role: problem-definition -->
<!-- formal-source: editorial-background -->
\[
  \text{问题式}
\]
<!-- brief-role: reasoning -->
<!-- formal-role: conclusion-support -->
<!-- formal-source: discussion -->
\[
  \text{支撑结论的最短充分关系}
\]
<!-- brief-role: conclusion -->
```

### 求解型伴读

```markdown
<!-- resolution-status: complete -->
<!-- content-mode: equations -->
<!-- companion-role: problem -->
<!-- formal-role: target-definition -->
<!-- formal-source: external-verification -->
\[
  \text{well-defined 目标}
\]
<!-- companion-role: solution -->
<!-- formal-role: derivation -->
<!-- formal-source: companion-new-work -->
\[
  \text{中间推导或计算}
\]
<!-- companion-role: answer -->
<!-- answers-question: Q-topic-01 -->
<!-- formal-role: result -->
<!-- formal-source: companion-new-work -->
\[
  \text{直接答案}
\]
<!-- companion-role: verification -->
<!-- formal-role: verification -->
<!-- formal-source: companion-new-work -->
\[
  \text{检查或交叉验证}
\]
```

详细合同见 `references/`。

## 迁移旧项目

旧项目只有 `discussion-record.md` 时：

```bash
python3 scripts/build_discussion_record.py /path/to/output-dir
```

迁移旧三文档项目时可临时使用：

```bash
python3 scripts/build_discussion_package.py /path/to/output \
  --relaxed-document-contracts \
  --relaxed-companion-contract \
  --relaxed-question-ledger
```

这些参数只用于迁移，不代表达到 v2.5 正式质量标准；正式交付仍应补齐 manifest 和合同，并通过 `run_quality_gate.py`。

## 构建依赖

核心 PDF 构建需要：

- Python 3.9+；
- Pandoc；
- XeLaTeX 或 LuaLaTeX，推荐 `latexmk`；
- Poppler：`pdfinfo`、`pdftoppm`；
- Python 包 `pypdf`。

Pillow 可增强渲染空白页检查。音频转写、OCR、图片预处理、外部检索、代码执行和数据分析均为宿主可选能力。

## 物理正式图（按需）

只有需要费曼图时才检查对应 TeX 包：

```bash
kpsewhich tikz-feynman.sty
kpsewhich feynmp-auto.sty
command -v lualatex
command -v mpost
```

推荐使用 `tikz-feynman`。正式图源放在交付包的 `assets/figures/explanatory/`，运行：

```bash
python3 ~/.codex/skills/multimodal-discussion-records/scripts/render_formal_visuals.py \
  /path/to/output/<discussion-slug>
```

随后再运行完整质量门禁。该功能不安装或修改 ARC，也不执行附件中的任意 TeX；它只编译通过安全检查、带 provenance marker 的当前流程生成图源。
