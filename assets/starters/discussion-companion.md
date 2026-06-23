---
title: "<讨论标题>讨论伴读"
date: "YYYY-MM-DD"
author: "<整理者>"
toc: true
---

# 阅读说明、证据边界与问题地图

说明本文件与完整讨论记录的区别、读取的材料、核验范围、主题依赖，以及哪些结论来自原讨论、材料事实、外部来源或本伴读新增分析。

列出关键问题 ID 和被点名对象覆盖情况。引用编号方程时，在具体显示公式前使用 `covers-equation`；无法取得时使用 `equation-unavailable` 并说明影响。

<!-- topic-id: topic-one -->
# <核心工作线一>

<!-- resolution-status: complete -->
<!-- content-mode: prose -->

<!-- companion-role: problem -->
## 原讨论问题与可回答版本

本章问题 ID：`Q-topic-one-01`。

写清原问题、重构后的问题、范围、输入输出和成功标准。

<!-- companion-role: foundations -->
## 定义、输入、假设与必要背景

只写完成解答所需的定义、数据、约束、来源和条件。

<!-- companion-role: solution -->
## 解答、推导或实际执行

这是本章主体。实际执行推导、计算、数据分析、代码检查、文献综合、方案比较或设计工作，不要只列方法和下一步。

<!-- companion-role: answer -->
## 答案、结果或推荐

<!-- answers-question: Q-topic-one-01 -->
给出该问题的直接答案、条件化答案或精确停止结论。

<!-- companion-role: verification -->
## 验证、适用范围与不确定性

给出独立检查、特例、反例、测试、稳健性或来源交叉核验。

<!-- companion-role: comparison -->
## 与原讨论的差异

| 原讨论表述或直觉 | 问题 | 本伴读得到的更准确结果 | 支持与检查 |
|---|---|---|---|

<!-- companion-role: remaining -->
## 真正剩余的部分

只有本轮确实无法完成的局部内容才写在这里。若状态不是 `complete`，加入具体 `stopping-reason`。

<!-- topic-id: topic-two -->
# <核心工作线二>

<!-- resolution-status: partial -->
<!-- stopping-reason: <具体缺失项或无法越过的步骤> -->
<!-- content-mode: equations, sources -->

<!-- companion-role: problem -->
## 原讨论问题与可回答版本

本章问题 ID：`Q-topic-two-01`。

<!-- formal-role: target-definition -->
<!-- formal-source: editorial-background -->
展示目标量、正式问题、输入和成功标准。

<!-- companion-role: foundations -->
## 定义、输入、假设与必要背景

<!-- companion-role: solution -->
## 解答、推导或实际执行

<!-- formal-role: derivation -->
<!-- formal-source: companion-new-work -->
完成决定答案的中间推导、计算或形式分析，而不是只写路线。

<!-- companion-role: answer -->
## 答案、结果或推荐

<!-- answers-question: Q-topic-two-01 -->

<!-- formal-role: result -->
<!-- formal-source: companion-new-work -->
写出直接答案、条件化结果和准确停止点。

<!-- companion-role: verification -->
## 验证、适用范围与不确定性

<!-- formal-role: verification -->
<!-- formal-source: external-verification -->
展示量纲、极限、特例、独立推导、数值代入或来源交叉核验中的至少一种。

<!-- companion-role: comparison -->
## 与原讨论的差异

<!-- companion-role: remaining -->
## 真正剩余的部分

# 跨主题综合

说明各主题答案之间的依赖、共同假设、冲突、可合并结论，以及已经回答后仍值得继续推进的少量工作。
