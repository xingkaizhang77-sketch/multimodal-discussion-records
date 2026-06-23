# 物理领域画像

## 定位

核心 Skill 仍然是通用讨论整理器；当材料属于理论物理、实验物理、数值物理、场论、引力、凝聚态、粒子、宇宙学或相近领域时，启用 `domain_profile: physics`。该画像只规定物理讨论需要达到的表达与核验标准，不保存任何固定课题、论文或公式答案。

## 物理讨论中的真实问题识别

物理讨论经常以“这个项是不是有问题”“为什么会这样”“能不能类比”“这里该怎么算”等口语形式出现。整理前必须把这些话重建为可判断的问题，并区分：

- 动机：现有计算、直觉、观测、模型或文献哪里出现困难；
- 对象：作用量、态、算符、可观测量、相关函数、谱、响应、数据或实验设置；
- 正式问题：要求证明、计算、比较、诊断或解释什么；
- 条件：近似、规范、边界、初态、尺度、能区、对称性、参数区间和 conventions；
- 物理意义：答案会改变哪种解释、计算路线或可观测预言；
- 成功标准：什么公式、数值、谱性质、极限、图像或实验判据算回答完成。

反复围绕但没有被说成完整问句的关注点，也应保守地登记为 `implicit` 问题，并说明纳入依据。不能凭整理者兴趣制造新课题。

## `discussion-record` 的物理最低标准

完整记录不是逐字稿，也不是只有结论的技术摘要。每个正式物理主题应形成：

```text
motivation
-> formal problem statement
-> definitions, assumptions and physical meaning
-> discussion attempts, objections and calculations
-> result/status and what was not completed
```

若 `formal_problem: true`，`content-mode` 必须包含 `equations`。公式不是装饰，至少要有：

1. 定义问题或目标量的公式；
2. 表达讨论所依赖机制、变换、近似、诊断量或关键中间步骤的公式；
3. 表达当前结果、条件化结果、物理判据或准确停止点的公式。

对应使用：

```markdown
<!-- formal-role: problem-definition -->
<!-- formal-role: mechanism -->
<!-- formal-role: result -->
```

每个正式公式块还要声明来源角色：

```markdown
<!-- formal-source: discussion -->
<!-- formal-source: material-recovered -->
<!-- formal-source: editorial-background -->
<!-- formal-source: external-verification -->
```

其中 `editorial-background` 允许补充标准定义和必要背景，但不能把它写成会中已经推导完成的结果。会后独立求解只能进入 companion，不能倒灌进 record。

## `discussion-brief` 的物理最低标准

精简版可以省略机械中间步、原始白板和完整来源登记，但不能删除使物理问题可识别的正式对象。公式型主题至少保留：

- 问题定义或目标量；
- 支撑当前结论的核心关系、诊断量、结果或条件。

使用：

```markdown
<!-- formal-role: problem-definition -->
<!-- formal-role: conclusion-support -->
```

读者读完后应知道“算的是什么、用什么关系判断、当前得到了什么”，而不只是看到一组概念名词。

## `discussion-companion` 的物理最低标准

伴读要从 well-defined 问题继续到可辩护答案。公式型主题至少覆盖：

```text
target / formal definition
-> assumptions and starting equations
-> decisive derivation or calculation
-> direct result
-> dimensional, limiting, symmetry, numerical or source check
```

使用：

```markdown
<!-- formal-role: target-definition -->
<!-- formal-role: derivation -->
<!-- formal-role: result -->
<!-- formal-role: verification -->
```

伴读新增推导使用：

```markdown
<!-- formal-source: companion-new-work -->
```

引用论文编号方程时必须展示具体形式和上下文，不能只写编号。若原文无法取得，必须使用 `equation-unavailable` 并明确它阻断了哪一步。

## 符号与物理一致性检查

按适用情况检查：

- conventions、signature、Fourier 约定、归一化和单位；
- 场、算符、态、指标、表示和规范选择；
- 初始条件、边界条件、约束和零模；
- 量纲、尺度、极限、对称性和守恒量；
- 等式、近似、比例、schematic relation 与物理类比；
- perturbative / non-perturbative、on-shell / off-shell、gauge-dependent / gauge-invariant；
- 可观测量与中间变量是否混淆；
- 文献公式是否使用相同定义和版本。

不要求每个主题都覆盖全部项目，只覆盖会改变答案的部分。

## 图示触发

以下情况通常需要解释性图，而不是只贴原白板：

- 多个相互作用、贡献或通道共同组成结果；
- 约束、变量消元、场重定义或计算流程有多步依赖；
- 不同尺度、极限、自由度或物理层级容易混淆；
- 论文中的图、公式和文字需要重建关系；
- 实验装置、信号链、误差传播或数据处理流程影响结论。

是否需要图必须记录在 `workflow-manifest.json` 的 `topic_plan[].visual_need` 中。需要图时使用 `assets/figures/explanatory/`，不能用原始白板充当唯一解释图。

## 与 ARC 的关系

涉及理论物理论文、arXiv/INSPIRE、编号方程上下文、引用关系或跨论文综合时，按 `arc-integration.md` 处理。ARC 是宿主可选的优先工具，不是安装包依赖，也不得被本 Skill 修改或重新打包。

## 场论与其他正式物理图示

物理图示如果只是通用流程或概念关系，可使用普通矢量图；如果线型、顶点、箭头或拓扑具有正式物理含义，就应使用领域原生工具并保留图源。

费曼图属于硬性正式图类型：

- `workflow-manifest.json` 设置 `physics.feynman_diagrams_involved: true`；
- topic plan 的 `required_visual_kinds` 包含 `feynman-diagram`；
- 使用 `tikz-feynman` 或 `feynmp-auto` 生成；
- 图源与矢量 PDF 保留在 `assets/figures/explanatory/`；
- 正文引用生成 PDF，不引用手工位图；
- 图中按问题需要标出外腿种类、传播子、箭头、顶点、动量、通道或贡献；
- 若排除候选拓扑，优先用正文/表格说明；确需画出时也使用同一专业工具并明确标注无效原因。

详细合同和安全构建方式见 `domain-native-visuals.md`。
