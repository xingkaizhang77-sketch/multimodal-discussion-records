# ARC 条件化集成规则

## 基本原则

ARC 是宿主环境可能提供的独立理论物理研究 Skill/插件。`multimodal-discussion-records` 不包含、不安装、不升级、不修改、不复制也不重新打包 ARC。这里只规定在物理讨论中何时优先调用它，以及如何记录调用结果。

宿主中该能力可能显示为 `arc`、`arc:arc`、ARC MCP 或 `arc-paper` CLI。实际名称和调用方式以宿主暴露的 ARC Skill 为准；调用前必须读取 ARC 自己的 `SKILL.md` 和它要求的规则、manual 或 workflow。

## 触发条件

同时满足以下条件时，ARC 路由被触发：

1. `domain_profile` 为 `physics`；
2. 当前讨论涉及理论物理论文、arXiv/INSPIRE 记录、论文全文、章节、编号方程、引用网络、研究脉络或基于文献的后续计算；
3. 用户没有明确要求不使用 ARC。

触发后先检查 ARC 是否在宿主可用，并在 `workflow-manifest.json` 中填写：

```json
{
  "physics": {"paper_or_arxiv_involved": true},
  "tools": {
    "arc": {
      "available": true,
      "triggered": true,
      "used": true,
      "user_opted_out": false,
      "decision": "说明读取了哪些论文对象以及用于哪一步",
      "evidence_ids": ["ARC-01"]
    }
  }
}
```

## 优先调用范围

ARC 可用时，以下任务优先使用 ARC，而不是先依赖搜索摘要或普通 PDF 文本抽取：

- 规范化论文标识、标题、作者和元数据；
- 获取目录、章节、编号方程和方程上下文；
- 在全文中查术语、定义、命题和推导位置；
- 读取参考文献、引用者和文献脉络；
- 对研究笔记、公式前提或计算计划做 ARC 支持的检查；
- 需要跨论文综合、领域构建、计划或计算工作流。

用户提供的本地 PDF 仍是重要原始材料；ARC 的作用是提供结构化读取、上下文、引用和交叉核验，而不是抹去本地来源身份。

## 直接查事实与 ARC 工作流的区别

ARC 自身区分 bounded factual lookup 与 workflow deliverable：

- 只查某篇论文的标题、章节、方程上下文或有限事实时，可按 ARC 对直接查事实的规则执行；
- 做笔记检查、研究综述、计划、计算、推荐、领域构建或报告时，必须遵守 ARC 的 preflight、automation mode 和相应 workflow，不能绕过。

本 Skill 不覆盖 ARC 的交互规则。若 ARC 要求选择 automation mode，必须按 ARC 规则取得选择后再调用。

## 回退顺序

以下情况允许回退：

- ARC 未安装、不可见或调用失败；
- 用户明确要求不用 ARC；
- 当前对象不是理论物理论文任务；
- ARC 无法取得该来源，但本地正式 PDF、出版社页面或作者源文件可用。

回退时按优先级使用：用户提供的正式原文、出版方/作者原始来源、结构化 PDF/TeX 解析、普通文本抽取。必须在 manifest 的 `decision` 中写明具体原因，不能只写“未使用”。

## 证据落地

ARC 输出是外部核验或派生证据，不是原讨论内容。至少记录：

- ARC 证据 ID；
- 论文标识与版本；
- 章节、方程或查询锚点；
- 该结果支持哪个 `topic-id` 和问题 ID；
- 是否又由本地原文、独立来源或复算交叉核验。

可以在 `source-map.md` 中使用 `ARC-01` 等来源 ID。关键方程仍要在文档中展示具体形式；“ARC 找到了某式”不能替代正文内容。

## 禁止事项

- 不把 ARC zip、缓存、二进制、MCP 配置或凭据放进本 Skill；
- 不修改 ARC 的规则以绕过其 preflight；
- 不因为 ARC 存在就对所有主题强制调用；
- 不把 ARC 摘要当作原论文的逐字内容；
- 不把 ARC 核验结果改写成参与者当时已经形成的共识。
