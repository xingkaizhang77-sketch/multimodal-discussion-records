# 图示、公式、代码、表格与正式表达

## 基本原则

正式内容不是装饰，也不是只有伴读才需要。它在三份文档中的深度不同：

- 完整记录：足以看懂讨论对象、会中方法和当前结果；
- 精简版：保留理解结论所需的最小充分对象；
- 伴读：形成从定义/输入到求解、答案和验证的完整链条。

由 `content-mode` 声明当前主题需要哪些内容。声明后必须实际展示；不需要时不要为了模板强行加入。

## 图片分类

### 原始证据图

放入 `assets/figures/evidence/`：白板、手稿、截图、扫描页、现场照片和需要保留来源形态的视觉材料。可做旋转、透视矫正、合理裁剪、对比度增强和隐私遮挡，但不得改变内容。

完整记录中同一张全尺寸原图通常只出现一次，优先放附录。精简版和伴读默认不嵌入原始证据图。

### 解释性图

放入 `assets/figures/explanatory/`：重绘图、时间线、流程图、状态机、数据流、架构图、论证图、因果图、决策树、比较图、数据图和关键局部裁剪。

正文和伴读优先使用解释性图。精简版只在图明显降低阅读成本时使用。

## 图示触发条件

出现以下信息结构时，默认考虑解释性图：

- 三步以上过程或多阶段时间线；
- 多个组件、角色、变量或系统之间的关系；
- 多条论据共同支持或反对一个结论；
- 多个方案按多项标准比较；
- 因果链、依赖链或风险传播；
- 数据趋势、分布、误差或组间差异；
- 空间、层级、网络或几何关系；
- 原始白板过于凌乱，重绘显著提高理解。

不因用户上传图片就自动放入正文。图形不增加理解时，用清楚文字、表格或正式表达替代。

## 每幅图的最低要求

每幅图应有自动图号、图注、节点/箭头/坐标含义、来源性质、相邻正文解释和适用范围。只有文件名、空白框、整段正文装框、无图例关系或纯装饰不算有效图。

## 公式与符号

一旦问题依赖公式，公式就不能被当作可选装饰。

### 完整记录

`content-mode: equations` 至少应展示：

1. 问题中的目标、定义或待判断关系；
2. 讨论实际依赖的机制、变换、近似、诊断量或关键中间关系；
3. 当前结果、条件化结果、物理/工程判据或准确停止点。

分别使用：

```markdown
<!-- formal-role: problem-definition -->
<!-- formal-role: mechanism -->
<!-- formal-role: result -->
```

不要求把会后完整推导倒灌进记录，但不能只放一个结构示意式，让读者不知道讨论在算什么。

### 精简版

至少保留定义问题和支撑结论的核心关系。使用：

```markdown
<!-- formal-role: problem-definition -->
<!-- formal-role: conclusion-support -->
```

可以省略机械中间步，但不能把公式型主题压缩成纯文字标签。

### 伴读

至少覆盖目标/定义、基本关系、中间推导、最终结果和检查。使用：

```markdown
<!-- formal-role: target-definition -->
<!-- formal-role: derivation -->
<!-- formal-role: result -->
<!-- formal-role: verification -->
```

不能用一个比例、类比或示意式替代完整链条。

### 公式来源角色

每个 `formal-role` 块必须紧邻声明公式来源：

```markdown
<!-- formal-source: discussion -->
<!-- formal-source: material-recovered -->
<!-- formal-source: editorial-background -->
<!-- formal-source: external-verification -->
<!-- formal-source: companion-new-work -->
```

- `discussion`：会中明确写出或说出；
- `material-recovered`：由白板、图片、代码或原文恢复并规范化；
- `editorial-background`：为使 record/brief 可理解而补充的标准定义或背景；
- `external-verification`：由正式来源核验；
- `companion-new-work`：伴读本轮新增推导、计算或分析，只能在 companion 中作为新增结果使用。

标记不能替代来源说明和具体公式。

### 通用检查

- 新符号首次出现时定义；
- 类型、单位、维数、范围和索引清楚；
- 输入、输出、参数、常量和随机量区分；
- 等式、定义、近似、比例、上界和启发式关系区分；
- 假设、初始条件、边界条件和适用范围写出；
- 省略项、误差量级和近似阶数说明；
- 每个关键公式解释为何出现、如何得到、怎样用于结果；
- 结果经过独立检查或来源核对。

physics profile 下，`formal_problem: true` 的主题不得把 `content-mode` 改成 `prose` 来回避这些要求。

编号方程一旦在某份文档中被引用，应在该文档附近展示具体形式，并在显示公式前使用：

```markdown
<!-- covers-equation: <编号或标识> -->
```

无法取得时使用 `equation-unavailable` 并说明影响。不能依靠未取得内容的编号得出结论。

默认 Markdown 数学语法：行内 `\(...\)`，独立公式 `\[...\]`。整份文档保持一致。正文引用使用语义标签，不手写最终编号。

## 代码与伪代码

出现实现细节时写清语言/版本/环境、输入输出、关键接口、状态与异常、算法步骤、复杂度、测试和已知失败模式。区分实际运行、静态分析和伪代码。未运行的代码不得写成已验证。

完整记录展示会中实际讨论或检查的关键代码；精简版保留输入输出和关键算法/接口；伴读在可行时给出可运行实现和最小测试。

## 数据与实验

至少说明来源、样本/选择规则、单位、预处理、关键统计量或图表、误差/不确定性和结果支持范围。精简版可只保留少量决定结论的数字，但不能省略口径。

## 决策与设计

决策型内容应说明目标、约束、评价标准、候选方案、权衡和推荐。设计型内容应说明结构、流程、规范、边缘场景和验证方式。表格、图或正式规范能显著提高理解时应使用。

## 可选形式对象标记

对于机器难以自动识别但确实存在的结构化内容，可以在对应对象前使用：

```markdown
<!-- formal-object: data-summary -->
<!-- formal-object: decision-comparison -->
<!-- formal-object: design-spec -->
<!-- formal-object: source-synthesis -->
<!-- formal-object: algorithm -->
<!-- formal-object: test-result -->
```

标记不能替代实际内容，只帮助构建报告识别。标记应紧邻具体表格、摘要、规范、算法或测试结果。

## 表格与文件

表格适合来源映射、方案比较、状态/风险/行动、参数/指标和原表述对照。列名写清含义与单位，宽表优先拆分或转置。

技术图优先 SVG/PDF，照片使用 JPG/PNG；Markdown 只用相对路径；SVG 进入 PDF 时需要稳定 fallback；不引用临时目录、缓存、附件地址或易失链接。所有正式对象都应在最终 PDF 中检查。
## 解释图的 PDF 可读尺寸

当 topic plan 设为 `visual_need: required` 时，至少一幅 `assets/figures/explanatory/` 图必须：

- 有能说明图中关系的实质图注或 alt text；
- 在 Markdown 中显式设置 `width=55%` 到 `width=100%`；
- 通常优先使用 `{width=75%}` 到 `{width=90%}`，避免高 DPI 图片按原始物理尺寸缩成小图；
- 在正文中解释读图顺序、关键节点或曲线，而不是只说“见图”。

示例：

```markdown
![从输入、约束到结果的机制链，箭头标出信息流与验证点](assets/figures/explanatory/mechanism.svg){width=85%}
```

质量门禁会检查解释图路径、图注和显式宽度；它仍不能替代最终 PDF 的目视检查。


## 解释图清单与领域正式图

所有进入三份主文档的 `assets/figures/explanatory/` 图都必须登记在 `workflow-manifest.json` 的 `visuals.items`，记录 `visual_id`、`topic_id`、图类型、是否必需、生成工具、源文件、最终产物、使用文档、图注摘要和目视复核状态。

普通流程图、结构图和数据图可以采用通用工具；图本身承载专业语义时，必须遵守 `domain-native-visuals.md`。特别是费曼图：

- 使用 `tikz-feynman` 或 `feynmp-auto`；
- 保留自包含 `.tex` 图源；
- 生成矢量 PDF；
- Markdown 实际引用生成 PDF；
- 不用普通线条 PNG/JPG 代替；
- 由 `render_formal_visuals.py` 生成 `visual-build-report.json`，质量门禁核对图源与产物哈希。

若某主题的图在 record 和 brief 中都不可缺少，应在 topic plan 中明确：

```json
{
  "visual_need": "required",
  "required_visual_kinds": ["<图类型>"],
  "visual_required_in": ["discussion-record", "discussion-brief"]
}
```

不能只把 `visual_need` 设为 required，却让图仅存在于目录中而没有进入声明的正文。
