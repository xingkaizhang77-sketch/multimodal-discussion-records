# 分享说明

## 可以分享什么

可以分享：

- `multimodal-discussion-records-v2.4.0-install.zip`；
- `.sha256` 校验文件；
- `INSTALL.md`；
- `CHANGELOG.md`；
- `ENVIRONMENT_AND_DEPENDENCIES.md`；
- `USAGE_EXAMPLES.md`；
- 本说明文件。

## 不应包含什么

不要把以下内容放进分享包：

- 真实讨论材料、录音、图片、论文批注或私有代码；
- Codex 会话历史；
- API key、token、cookie、账户配置或 SSH key；
- ARC 插件目录、MCP 缓存、模型权重或浏览器配置；
- 本地构建缓存、临时 HTML/PDF/TeX 文件；
- 个人路径下的私密文件。

## 接收方需要知道的边界

这个 Skill 是 Codex 的本地规则包，不是独立应用程序。

它本身不包含：

- ASR/OCR 模型；
- ARC；
- LaTeX 发行版；
- Pandoc；
- Poppler；
- ffmpeg；
- 图形转换器；
- 外部数据库或论文访问权限。

如果接收方缺少这些工具，Skill 仍能读取和整理可访问材料，但语音识别、PDF 构建、图形转换、理论物理论文核验等能力会降级。

## 给接收方的建议

接收方安装后应先运行：

```bash
python3 ~/.codex/skills/multimodal-discussion-records/scripts/validate_environment.py
```

如果要处理语音，建议安装并测试：

```text
ffmpeg
faster-whisper
ctranslate2
PyAV
```

如果要处理理论物理论文、arXiv 方程和引用关系，建议另行安装或启用 ARC。

## 版本核验

接收方收到 zip 后可以核验：

```bash
shasum -a 256 -c multimodal-discussion-records-v2.4.0-install.zip.sha256
```

如果 `.sha256` 中的文件名和实际文件名不一致，可以手动比较：

```bash
shasum -a 256 multimodal-discussion-records-v2.4.0-install.zip
```

## 一句话介绍

`multimodal-discussion-records` 用于把录音、白板、草稿、PDF、代码和数据等多模态讨论材料整理成三层交付：完整逻辑讨论记录、保留必要正式内容的精简版，以及继续推导和核验问题的求解型伴读。它尤其适合研究讨论、组会、技术评审和项目复盘。
