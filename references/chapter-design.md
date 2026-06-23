# 章节设计与三文档主题对齐

## 完整记录的默认骨架

```markdown
# 讨论概览、背景与已完成工作

## 场景、参与者与目标
## 讨论前已完成的工作
## 材料与核验范围
## 核心结论预览

<!-- topic-id: topic-one -->
# <核心工作线一>

<!-- content-mode: prose -->
<!-- record-role: problem -->
## 问题与重要性

<!-- record-role: context -->
## 背景、约束与定义

<!-- record-role: process -->
## 讨论中的尝试、证据与推理

<!-- record-role: outcome -->
## 结果与当前状态

<!-- record-role: topic-actions -->
## To do list / 后续行动

| 动机 | 任务 | 目的 | 负责人 | 期限 | 完成标准 |
|---|---|---|---|---|---|

# 结论、分歧、风险与下一步

## 决定、结果与验证状态
## 分歧、开放问题与风险
## 下一步行动与完成标准
## 问题到行动的逻辑链

\appendix

# 来源、原始材料与待核验
```

第一章不要再拆成多个行政章节。每个核心主题章最后一节都要是 topic-level `To do list / 后续行动` 表格，说明本主题之后要做什么、为什么做、谁负责、何时完成和怎样判定完成；负责人和期限未知时写“待确认”，留给用户后续补填。决定、风险、跨主题行动和逻辑链通常放在最后一章的小节，作为汇总而不是替代各章行动表。来源、原图和待核验项合并为一个附录章。

`process` 是完整记录主体；不能用大量背景和结论摘要替代讨论如何推进。

## 精简版的默认骨架

```markdown
# 核心结论与问题地图

<!-- topic-id: topic-one -->
# <核心工作线一>

<!-- content-mode: prose -->
<!-- brief-role: problem -->
## 问题

<!-- brief-role: reasoning -->
## 最短充分逻辑与证据

<!-- brief-role: conclusion -->
## 结论、状态与未解决点

# 下一步优先级
```

精简版不机械复刻完整记录的行政章节，但核心主题保持相同 `topic-id` 和顺序。`reasoning` 必须保留支撑结论的最低正式内容，不能只剩结论与待办。

## 伴读的默认骨架

```markdown
# 阅读说明、证据边界与问题地图

<!-- topic-id: topic-one -->
# <核心工作线一>

<!-- resolution-status: complete -->
<!-- content-mode: prose -->

<!-- companion-role: problem -->
## 原讨论问题与可回答版本

<!-- companion-role: foundations -->
## 定义、输入、假设与必要背景

<!-- companion-role: solution -->
## 解答、推导或实际执行

<!-- companion-role: answer -->
## 答案、结果或推荐

<!-- answers-question: Q-topic-one-01 -->
<直接答案>

<!-- companion-role: verification -->
## 验证、适用范围与不确定性

<!-- companion-role: comparison -->
## 与原讨论的差异

<!-- companion-role: remaining -->
## 真正剩余的部分

# 跨主题综合
```

不同主题可以替换可见小节名称，但隐藏角色不能省略。问题定义之后必须实际执行求解；后续路线只能记录已经给出答案后仍然剩余的工作。

## 主题标记

```markdown
<!-- topic-id: lowercase-ascii-id -->
# 标题
```

规则：

- ID 只用小写英文字母、数字、点、下划线和连字符；
- ID 在每份 Markdown 中唯一；
- 三份文档的 ID 集合和顺序相同；
- 标记紧邻对应标题；
- 标记不会进入 PDF；
- 行政章节和附录不加主题标记。

## 何时新增一级章节

只有满足以下至少一项，才新增核心章节：

- 有独立问题、输入、方法和结果；
- 可以被单独阅读并形成逻辑闭环；
- 使用不同数据、系统、论证框架或责任链；
- 与其他主题合并会显著损害理解。

材料清单、术语表、状态汇总、风险、来源、行动项和逻辑链通常只做小节。

## 章节数量

多数任务的正文顶层章节应收敛到 3--7 章。材料非常少时可以更少，真正存在多条独立工作线时可以更多。章节数量是逻辑结果，不是机械指标。
