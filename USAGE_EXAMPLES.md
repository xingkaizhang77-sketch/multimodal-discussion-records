# 使用示例

## 通用讨论整理

```text
使用 multimodal-discussion-records 整理 ./materials/discussion/ 中的录音、白板照片、草稿、PDF、代码和数据。

请生成三份文件：
1. discussion-record：按逻辑顺序重组完整讨论，说明 motivation、问题定义、讨论过程、结果状态、分歧、风险和下一步；
2. discussion-brief：保留必要公式、定义、数据或图示的精简版；
3. discussion-companion：把讨论中卡住或不完整的问题继续推导、计算、核验或分析，给出答案、条件化结论或精确停止点。

不要把原始白板照片放进正文解释位置；需要时放入附录或重绘为解释图。
```

## 物理讨论

```text
使用 multimodal-discussion-records，并启用 physics profile。

材料包含讨论录音、白板照片、论文 PDF 和代码。请整理出：
- 完整讨论记录；
- 精简版；
- 求解型伴读。

要求把问题正式化，补足必要的物理记号、定义、方程、推导步骤、近似条件、单位、极限情况和验证。涉及 arXiv 论文、编号方程或引用关系时，如果 ARC 可用，请优先使用 ARC；如果不可用，请记录回退原因。
```

## 软件或工程复盘

```text
使用 multimodal-discussion-records 整理这次技术评审。

重点区分：
- 提议、倾向、决定、执行、验证、否定和暂缓；
- 参与者观点、依据、异议和回应；
- 代码、接口、数据流、状态机、测试和风险；
- 行动项、负责人、依赖、期限和完成标准。

如果需要图，请优先重绘架构图、流程图、状态机图或依赖图，并把图放到 assets/figures/explanatory/。
```

## 项目复盘或产品讨论

```text
使用 multimodal-discussion-records 整理项目复盘材料。

请把讨论按问题链组织，而不是按时间线机械转写。完整记录要说明为什么讨论、问题是什么、有哪些证据、形成了什么决定、哪些只是倾向、还有哪些风险和下一步。

伴读文件中不要扩写成泛泛方法论，只处理本次讨论里有来源依据的问题。
```

## 安装后环境检查

```bash
python3 ~/.codex/skills/multimodal-discussion-records/scripts/validate_environment.py
```

## 初始化输出目录

通用任务：

```bash
python3 ~/.codex/skills/multimodal-discussion-records/scripts/init_discussion_package.py \
  ./output/my-discussion \
  --domain-profile general
```

物理任务：

```bash
python3 ~/.codex/skills/multimodal-discussion-records/scripts/init_discussion_package.py \
  ./output/my-physics-discussion \
  --domain-profile physics
```

## 正式质量门禁

```bash
python3 ~/.codex/skills/multimodal-discussion-records/scripts/run_quality_gate.py \
  ./output/my-discussion
```

如果生成 `repair-request.md`，需要先修正文档和资源，再重新运行质量门禁。
