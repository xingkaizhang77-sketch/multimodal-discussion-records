# 构建、依赖与运行环境

## 安装包边界

安装包只包含规则、模板、起始文件、构建/质量脚本和轻量依赖说明。它不会安装、修改、升级或重新打包 ARC、MCP、检索系统、模型、浏览器、ASR/OCR 工具或其他宿主能力。

## 核心依赖

Markdown -> LaTeX -> PDF 与严格门禁需要：

- Python 3.9+；
- Pandoc；
- TeX Live / MacTeX，包含 XeLaTeX 或 LuaLaTeX，推荐 `latexmk`；
- Poppler：`pdfinfo`、`pdftoppm`；
- Python 包 `pypdf`；
- Python 包 Pillow 推荐用于全页渲染空白检测，但缺少时仍可执行文本检查。

安装 Python 构建依赖：

```bash
pip install -r requirements-build.txt
```

环境检查：

```bash
python3 scripts/validate_environment.py
python3 scripts/validate_environment.py --build-only
```

环境检查会把 ARC 作为可选能力探测，但不会安装或配置它。

## 初始化工作区

```bash
python3 scripts/init_discussion_package.py /path/to/output --domain-profile general
python3 scripts/init_discussion_package.py /path/to/output --domain-profile physics
```

脚本不覆盖现有文件，除非显式使用 `--force`。初始化后的模板和 manifest 必须根据真实材料改写。

## 低层构建命令

```bash
python3 scripts/build_discussion_package.py /path/to/output
```

主要参数：

```text
--brief-min-pages N       大型包默认最低 4
--brief-max-pages N       默认最高 8
--brief-max-ratio R       record >= 12 页时默认最高 0.5
--documents STEM [...]    只构建指定文档
--allow-missing           仅迁移或调试
--skip-topic-alignment    仅旧项目迁移
--keep-build-files        保留 LaTeX 中间文件用于调试
--relaxed-document-contracts
--relaxed-companion-contract
--relaxed-question-ledger
```

新任务不得依赖 relaxed 选项。

## 正式质量门禁

正式任务运行：

```bash
python3 scripts/run_quality_gate.py /path/to/output
```

它检查 workflow manifest、reference 读取、topic plan、physics/ARC 路由、三份文档合同、问题台账、公式链、brief 篇幅、PDF warning、每页文本和全页渲染。

失败时生成：

```text
repair-request.md
quality-gate-report.json
```

当前 agent 修订后再次运行同一命令。成功后 `repair-request.md` 自动删除，quality report 最新状态为 `passed`。

宿主有安全生成命令时可选择一次自动修订：

```bash
python3 scripts/run_quality_gate.py /path/to/output \
  --repair-command 'generator --repair {repair_request} --output {output_dir}' \
  --max-repair-attempts 1
```

脚本使用参数列表执行命令，不经过 shell；它不内置模型/API，也不会自己编造专业内容。

## 可选宿主能力

按任务可用：

- 音频/视频解码、ASR、说话人辅助；
- OCR、公式识别、图片旋转、裁剪、透视矫正和 SVG 转换；
- 网页、论文、标准、官方文档、代码和数据检索；
- 代码执行、数据分析、测试、图表和可复现计算；
- ARC：理论物理论文、arXiv/INSPIRE、方程上下文、引用和研究工作流。

这些能力不随 Skill 捆绑。ARC 的条件化调用见 `arc-integration.md`。

## 构建后目视检查

脚本通过后仍需：

1. 查看目录页、每个核心主题首页、公式/表格/图片密集页；
2. 查看 brief 全部页面；
3. 查看 companion 的问题、推导、答案和验证代表页；
4. 检查章节层级、空白、裁切、表格、图注、公式和引用；
5. 对关键专业结论回到原始论文、代码、数据、实验或独立复算。

`build-report.json` 和 `quality-gate-report.json` 是结构与过程审计，不是专业正确性证明。

## 领域正式图构建环境

普通讨论包不需要额外图形依赖。只有 manifest 声明正式费曼图时，要求 TeX 环境提供下列其中一套：

- 推荐：`tikz-feynman` + LuaLaTeX；
- 可选：`feynmp-auto` + pdfLaTeX + MetaPost (`mpost`)。

检查：

```bash
kpsewhich tikz-feynman.sty
kpsewhich feynmp-auto.sty
command -v lualatex
command -v mpost
```

独立构建正式图：

```bash
python3 scripts/render_formal_visuals.py /path/to/output
```

三文档构建器会自动先运行该脚本。图源必须是当前整理流程生成的自包含文件；不要把附件里的不可信 TeX 直接交给渲染脚本。
