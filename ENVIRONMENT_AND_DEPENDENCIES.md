# 环境与依赖说明

## 基本要求

需要：

- Codex Desktop 或支持本地 Skill 的 Codex 环境；
- Python 3；
- Pandoc；
- LaTeX 构建工具，建议包含 `latexmk`；
- Poppler PDF 工具，至少包含 `pdfinfo` 和 `pdftoppm`；
- Python 包 `pypdf`。

这些是生成 Markdown、LaTeX、PDF、执行质量门禁和检查 PDF 页面所需的核心环境。

## 推荐可选项

以下工具不是安装 Skill 的硬性依赖，但会显著提高多模态处理能力：

- `ffmpeg`：音频、视频抽取和格式转换；
- `faster-whisper`、`ctranslate2`、`PyAV`：本地语音识别；
- Whisper 模型缓存，例如 `Systran/faster-whisper-base`、`small` 或 `medium`；
- Pillow：图片处理；
- `rsvg-convert`、Inkscape 或 CairoSVG：SVG 图形转换；
- `pdftotext`：PDF 文本抽取；
- curl：必要时访问外部来源；
- ARC：理论物理论文、arXiv、INSPIRE、编号方程和引用网络相关任务的可选工具。

## 当前机器通过的检查

这台机器安装后检查结果：

```text
OK required pandoc
OK required TeX engine / latexmk
OK required pdfinfo
OK required pdftoppm
OK required pypdf
OK optional ffmpeg
OK optional faster-whisper
OK optional Pillow
OK optional SVG converter: rsvg-convert
optional CairoSVG not found
OK optional pdftotext
OK optional curl
OK optional ARC paper tool
```

CairoSVG 缺失不影响正常使用，因为已有 `rsvg-convert` 可用于 SVG 转换。

## 语音识别说明

Skill 不内置 ASR 模型权重，也不负责安装语音识别软件。它会调用宿主已有能力。

推荐本地组合：

```text
faster-whisper
ctranslate2
PyAV
ffmpeg
```

如果 `faster-whisper` 和 PyAV 可用，常见音频格式通常可以直接转写。`ffmpeg` 能提高微信语音、视频抽音频、格式转换和损坏文件处理的稳定性。

如果没有本地 ASR，仍可使用已有字幕、人工转写、外部转写结果或可用 API；低置信度词、数字、否定和发言归属必须进入待核验事项。

具体安装命令和测试方式见：

```text
LOCAL_MULTIMODAL_SETUP.md
```

## 图片与 OCR 说明

Skill 不内置 OCR 模型，也不把 OCR 结果自动当成最终事实。推荐本地工具包括：

- Pillow 和 OpenCV：图片读取、裁剪、增强、二值化；
- Tesseract 和 `pytesseract`：印刷体 OCR；
- Codex 视觉能力或专门 OCR/公式识别工具：白板、手写、公式和复杂图形。

具体安装命令、Tesseract 测试、Python OCR 示例和白板图片预处理示例见：

```text
LOCAL_MULTIMODAL_SETUP.md
```

## ARC 说明

ARC 不是本 Skill 的一部分，也不随本包分发。

当满足以下条件时，Skill 才优先调用宿主已有 ARC：

- 启用 `physics profile`；
- 任务涉及理论物理论文、arXiv/INSPIRE、编号方程上下文、引用关系或文献驱动研究推进；
- 宿主已经安装并暴露 ARC；
- 用户没有要求禁用 ARC。

ARC 不可用时，应记录回退原因，并使用正式 PDF、作者或出版方页面、DOI 页面、官方代码仓库等可靠来源。
