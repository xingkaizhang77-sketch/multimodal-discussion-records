# 本地语音识别与图片/OCR 环境配置

本 Skill 不自带 ASR/OCR 模型和二进制工具。下面说明的是推荐的本地环境配置，安装后 Codex 才能在处理讨论材料时更稳定地读取音频、视频、图片、白板和扫描件。

## macOS 推荐安装

### 1. 系统工具

使用 Homebrew：

```bash
brew install ffmpeg poppler pandoc librsvg tesseract tesseract-lang
```

作用：

- `ffmpeg`：音频/视频解码、抽音频、格式转换；
- `poppler`：PDF 文本和页面渲染工具；
- `pandoc`：Markdown、LaTeX、PDF 构建；
- `librsvg`：提供 `rsvg-convert`，用于 SVG 转换；
- `tesseract`、`tesseract-lang`：本地 OCR，适合印刷体和部分清晰图片。

LaTeX 建议安装 MacTeX 或 BasicTeX，并确保 `latexmk` 可用。

### 2. Python 包

建议使用虚拟环境：

```bash
python3 -m venv .venv
source .venv/bin/activate
python -m pip install --upgrade pip
pip install -r requirements-build.txt
pip install -r requirements-optional.txt
pip install pytesseract opencv-python
```

其中：

- `faster-whisper`、`ctranslate2`、`PyAV`：本地语音识别；
- `Pillow`：图片读取和 PDF 页面检查；
- `pytesseract`：Python 调用 Tesseract OCR；
- `opencv-python`：图片旋转、裁剪、增强、二值化等预处理。

如果不使用虚拟环境，也可以装到 Codex 当前使用的 Python 环境中，但要确认 Codex 运行时能 import 到这些包。

## 语音识别配置

### 推荐组合

```text
ffmpeg
faster-whisper
ctranslate2
PyAV
```

安装 Python 包：

```bash
pip install faster-whisper ctranslate2 av
```

第一次使用某个 Whisper 模型时，`faster-whisper` 通常会自动下载模型到 Hugging Face 缓存。常用模型：

```text
Systran/faster-whisper-base
Systran/faster-whisper-small
Systran/faster-whisper-medium
```

模型选择建议：

| 模型 | 速度 | 准确率 | 适用情况 |
|---|---|---|---|
| `base` | 快 | 一般 | 快速预览、清晰普通话 |
| `small` | 中 | 较好 | 一般讨论录音 |
| `medium` | 慢 | 更好 | 术语多、噪声多、中英混杂 |

### 最小测试

可以用 Python 测试本地 ASR 是否可用：

```python
from faster_whisper import WhisperModel

model = WhisperModel("Systran/faster-whisper-base", device="cpu", compute_type="int8")
segments, info = model.transcribe("test-audio.m4a", language="zh")
print(info.language, info.language_probability)
print("".join(segment.text for segment in segments))
```

如果这段代码能输出文字，说明本地语音识别链路基本可用。

### 常见问题

- 音频打不开：先用 `ffmpeg` 转成 WAV。
- 微信语音或视频抽音频失败：确认 `ffmpeg` 在命令行可用。
- 转写术语错误：保留低置信度标记，并回听原音频校正人名、公式、数字和否定词。
- 没有模型缓存：保持联网让 `faster-whisper` 首次下载模型，或提前把模型放到本地 Hugging Face 缓存。

## 图片、白板和 OCR 配置

### 能力分层

图片处理通常分三层：

1. 图片读取和预处理：Pillow、OpenCV；
2. 印刷体 OCR：Tesseract 或其他 OCR 引擎；
3. 白板、手写公式、复杂图形理解：通常需要 Codex 的视觉能力、专门 OCR/公式识别工具，或人工复核。

本 Skill 会要求回看原图、标记低置信度和冲突项；不会把 OCR 结果自动当成最终事实。

### Tesseract OCR

macOS 安装：

```bash
brew install tesseract tesseract-lang
pip install pytesseract pillow opencv-python
```

测试：

```bash
tesseract --list-langs
```

常见语言包：

```text
eng
chi_sim
chi_tra
```

Python 测试：

```python
from PIL import Image
import pytesseract

img = Image.open("whiteboard.jpg")
text = pytesseract.image_to_string(img, lang="chi_sim+eng")
print(text)
```

Tesseract 更适合清晰印刷体、截图和扫描件；对白板、潦草手写、复杂公式通常不可靠。

### 图片预处理

对白板和手稿，OCR 前可以用 OpenCV 做简单增强：

```python
import cv2

img = cv2.imread("whiteboard.jpg")
gray = cv2.cvtColor(img, cv2.COLOR_BGR2GRAY)
gray = cv2.medianBlur(gray, 3)
_, bw = cv2.threshold(gray, 0, 255, cv2.THRESH_BINARY + cv2.THRESH_OTSU)
cv2.imwrite("whiteboard-clean.png", bw)
```

然后对 `whiteboard-clean.png` 做 OCR 或人工复核。

### 中文手写和公式

中文手写、白板公式和物理推导通常不能只依赖 Tesseract。推荐策略：

- 使用 Codex 视觉能力直接读图；
- 对关键区域裁剪、放大、增强后再识别；
- 对公式手动复核，必要时用论文、笔记或上下文校正；
- 把无法确认的符号、上下标、正负号、数字和发言归属放入待核验事项。

如果接收方愿意安装更重的 OCR 方案，可以考虑 PaddleOCR、EasyOCR 或公式识别工具，但这些不是本 Skill 的固定依赖，也不应写成所有用户必须安装。

## 安装后检查

运行 Skill 自带检查：

```bash
python3 scripts/validate_environment.py
```

该脚本会检查核心构建工具、PDF 工具、`faster-whisper`、Pillow、SVG 转换器、`pdftotext`、curl 和 ARC 可用性。OCR 引擎可能需要用上面的 Tesseract 测试命令单独确认。

## 重要边界

- 不要把私密录音、图片、手稿或内部材料发送到外部 OCR/ASR 服务，除非用户明确授权。
- ASR/OCR 是派生证据，不能替代原始材料。
- 关键术语、数字、否定词、公式、上下标、单位和发言归属必须回到原始材料复核。
- 工具不可用时，不要臆造内容；应在最终记录中标记待核验。
