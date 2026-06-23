# Changelog

## 2.5.1-local — Domain-native visuals plus topic-level action tables

- 保留 v2.5.0 的 domain-native formal visuals、Feynman 图源、矢量 PDF 和 `visual-build-report.json` 规则。
- 合并 v2.4.1 的 `discussion-record` 主题行动表规则：每个核心主题章必须以 `To do list / 后续行动` 小节收尾。
- 行动表固定包含 `动机 | 任务 | 目的 | 负责人 | 期限 | 完成标准`；未明确的负责人和期限写“待确认”，不得补造承诺。
- 构建审计检查行动表有效行、空列、占位符、泛泛任务和负责人/期限占位。
- 质量门禁要求每个 `topic_plan` 设置 `topic_actions_required=true` 且 `topic_actions_review_complete=true`。

## 2.5.0 — Domain-native formal visuals and reproducible figure provenance

### 专业图示不再只检查“有图”

- 新增 `references/domain-native-visuals.md`，把解释图区分为普通图和承载专业语义的领域正式图。
- 所有正文解释图必须登记到 `workflow-manifest.json` 的 `visuals.items`，记录图类型、生成工具、源文件、最终产物、使用文档、图注摘要和目视复核状态。
- topic plan 新增 `required_visual_kinds` 与 `visual_required_in`，可以明确某类图必须出现在 record、brief 或 companion 的哪些文档中。
- 保持通用核心，不写入某个固定过程、粒子、论文或公式。

### 费曼图硬性合同

- physics profile 下，费曼图只能使用 `tikz-feynman` 或 `feynmp-auto`。
- 必须保留自包含 `.tex` 图源和 provenance marker，最终正文引用由图源生成的矢量 PDF。
- 禁止用普通线条 PNG/JPG 作为正式费曼图；无效候选拓扑若需要展示，也必须使用同一专业工具并在图注中说明无效原因。
- manifest 新增 `physics.feynman_diagrams_involved`，机器门禁核对它与实际图示清单一致。

### 可执行图形构建与证明

- 新增 `scripts/render_formal_visuals.py`：在隔离目录中编译受 allowlist 约束的正式图源，并生成 `visual-build-report.json`。
- 报告保存图源与产物 SHA-256、工具、引擎和构建状态；门禁验证文件在构建后没有被替换。
- `build_discussion_package.py` 在三文档构建前自动生成正式图，并把图形报告写入 `build-report.json`。
- `run_quality_gate.py` 新增图源、工具、正文引用、使用文档、矢量产物和哈希一致性检查。
- `validate_environment.py` 新增 Feynman 工具链检测和 `--require-feynman-tool`。

### 安全与交付

- 正式图渲染拒绝交付包外路径、外部文件包含、任意 TeX 读写、Lua 执行和其他危险命令。
- `feynmp-auto` 仅在源码通过安全检查后启用必要的 shell escape。
- 输出合同、安装说明、环境说明、physics profile、质量清单和修订请求同步更新。

## 2.4.0 — Physics-ready general workflow and executable quality gate

### 通用核心与可选物理画像

- 保持 Skill 的核心对象为讨论材料、问题、证据和三层交付，不写入某次讨论、某篇论文或固定 topic。
- 新增 `references/physics-domain-profile.md`：物理讨论可启用更严格的正式问题、公式链、物理意义、适用条件、极限和验证要求。
- 公式型完整记录不再只检查“出现过公式”，而是分别要求问题定义、机制/过程和结果/诊断表达。
- 公式型精简版必须保留问题定义和支撑结论的最短充分正式关系。
- 公式型伴读必须包含目标定义、中间推导、直接结果和验证表达。
- 新增 `formal-source`，区分讨论原话、材料恢复、整理者背景补充、外部核验和伴读新增工作；record/brief 禁止把 `companion-new-work` 静默写入讨论历史。

### discussion-record 的问题重构

- 新增 `problem-element: motivation | question | significance | success-criterion`。
- 每个核心主题必须至少明确 motivation 和 real question，不能只写主题名或背景概括。
- 问题台账新增 `问题类型` 与 `纳入依据`，支持有来源锚点的 `explicit` 与 `implicit` 问题。
- 隐含问题只允许从反复讨论、关键决策逻辑或被点名对象中识别，不得由整理者凭空扩题。
- 被点名的方程、图、表、算法、函数、数据或文献结论继续要求具体覆盖。

### 条件化 ARC 路由

- 新增 `references/arc-integration.md`，明确 ARC 是独立可选工具，而不是本 Skill 的依赖或组成部分。
- 当启用 physics profile，且任务涉及理论物理论文、arXiv/INSPIRE、编号方程上下文、引用关系或文献驱动研究推进时，若 ARC 可用且用户未拒绝，则优先按 ARC 自身规则调用。
- ARC 不可用或用户拒绝时，必须记录可核查的回退原因，再使用本地正式 PDF、作者/出版方原文或其他可靠一手来源。
- 安装包不复制、修改、升级、配置或重新打包 ARC、MCP、CLI、缓存或凭据。

### 可执行质量门禁与修订闭环

- 新增 `workflow-manifest.json`，记录材料读取、reference 读取、显式/隐含问题扫描、被点名对象扫描、topic plan、physics profile、图示决定和 ARC 路由。
- `materials.sources` 逐项记录实际输入、读取状态、复核状态、覆盖说明或排除理由，避免只用一个“全部已读”布尔值代替材料审计。
- 新增 `scripts/init_discussion_package.py`，初始化通用或物理讨论包。
- 新增 `scripts/run_quality_gate.py`，作为正式交付入口；它调用底层构建器并检查 manifest、三文档合同、问题映射、公式链、brief 篇幅、warning、PDF 页面和全页渲染。
- 失败时生成 `repair-request.md` 和失败报告；当前 agent 必须修订真实内容并再次运行。
- 支持可选 `--repair-command` 安全 hook，最多调用指定次数；Skill 本身不假定 Codex/模型命令，也不会伪装成可以自主重写。
- 通过后生成 `quality-gate-report.json`，但仍保留人工专业复核与 PDF 目视检查要求。
- `visual_need=required` 的解释图必须提供实质图注和 55%--100% 的显式宽度，降低高 DPI 图片在 PDF 中缩得过小的风险。

### 环境与起始文件

- `validate_environment.py` 增加宿主 ARC 可用性提示，但不安装或配置 ARC。
- 更新三份主文档、问题台账和 workflow manifest 起始文件。
- 更新安装说明、构建环境、输出合同、证据规则、领域适配、图形/正式内容、伴读 rubric 和质量清单。

## 2.3.0 — Discussion-centered, tool-neutral contracts

### 明确工作对象与工具边界

- 明确 Skill 的工作对象是讨论材料、问题、证据与三层文档，不是任何外部研究工具或插件的包装层。
- 新增 `references/tool-use-boundary.md`：宿主已有 ASR、OCR、检索、代码、数据或领域工具只按需调用；Skill 不安装、修改、升级、配置或重新打包它们。
- 安装包边界新增检查要求：不得包含外部插件目录、模型权重、缓存、访问凭据或宿主配置。

### 加强完整记录与精简版

- 新增 `references/discussion-reconstruction-contract.md`。
- 完整记录每个主题新增 `record-role: problem -> process -> outcome` 合同，确保正文按问题和推理重组，而不是机械时间线。
- 精简版每个主题新增 `brief-role: problem -> reasoning -> conclusion` 合同，确保精简不等于删除支撑结论的逻辑。
- `content-mode` 扩展到三份主文档；公式、代码、数据、决策与设计等正式内容按主题需要动态触发。
- 精简版必须继承完整记录中理解结论所需的正式模式；例如完整记录声明公式是必要内容时，精简版不能退化成纯文字标签。

### 问题到答案的精确映射

- 新增 `answers-question: Q-...` 标记，必须位于伴读对应主题的 `answer` 区域。
- 构建脚本验证问题 ID、topic-id、答案区和问题台账状态的一致性。
- `blocked` 问题现在仍必须进入伴读：完成可行前置工作、写出条件化结论与准确停止点，而不是从伴读中排除。

### 构建与质量检查

- 构建脚本新增完整记录与精简版合同审计，并写入 `build-report.json`。
- 三份文档都检查编号方程是否展示具体形式或明确标记 unavailable。
- 公式型完整记录要求至少覆盖问题关系与过程/结果关系；公式型精简版至少保留一条支撑结论的具体关系；伴读继续要求自包含求解链。
- 新增数据、决策、设计和来源模式的结构化内容提示，以及可选 `formal-object` 标记。
- `question-ledger.md` 的 `answered`、`partially-answered`、`blocked` 状态与伴读答案标记建立机器可检查映射。
- 新增 `--relaxed-document-contracts`，仅用于迁移旧项目。
- 新增 `assets/starters/question-ledger.md` 与 `assets/starters/source-map.md`。


## 2.2.0 — Solution-oriented companion

### 从“校正路线”改为“完成解答”

- `discussion-companion` 的默认终点改为答案、结果、推荐或条件化结论，而不是问题诊断、阅读路线或下一步计划。
- 明确规定：问题 well-defined 只是起点；在材料、来源和工具允许时，必须继续推导、计算、分析数据、检查代码、综合文献、比较方案或形成设计。
- 新增允许停止的具体条件；部分完成时必须写出精确停止点，不能用“比较难”或“需要进一步研究”代替工作。

### 形式内容与被点名对象

- 新增关键对象覆盖规则：影响答案的编号方程、定理、图表、算法、函数、数据、标准条款或文献结论必须展示实质内容。
- `content-mode: equations` 的主题必须包含可自包含的正式链条，而不能只放结构示意式。
- 新增 `covers-equation` 覆盖标记；正文点名编号方程时，构建脚本要求展示对应公式。
- 对确实无法取得的编号方程支持 `equation-unavailable`，但必须明确缺口，不能继续把编号当作证据。
- 公式密集主题要求覆盖目标、基本关系、中间步骤、最终结果和检查；非公式主题继续按数据、代码、决策、设计、来源或纯论证模式自适应。

### 机器可检查的伴读合同

- 新增 `references/companion-solution-contract.md`。
- 每个伴读主题必须声明 `resolution-status` 和 `content-mode`。
- 每个主题必须包含 `problem -> solution -> answer -> verification` 隐藏角色标记。
- 构建脚本检查角色顺序、解答占比、答案与验证的实质长度、部分完成的停止原因，以及公式/代码模式的最低正式内容。
- `build-report.json` 记录每个主题的完成状态、内容模式、角色、公式单元和代码块。
- 新增 `--relaxed-companion-contract`，仅用于迁移旧文档；新任务不得依赖此选项。
- 修复 Pandoc 高亮代码块缺少 `Shaded` 定义导致的 LaTeX 构建失败。
- 收窄 PDF 文本异常检测，避免把小数和后续数字误判为重复章节编号。

### 通用性

- 所有新规则都以“问题是否需要某种正式内容”为触发条件，没有把任何具体学科、论文、公式或实验写入核心规则。
- 更新起始模板、章节设计、领域适配、证据管理、输出合同和质量检查清单。

## 2.1.0 — General-purpose revision

### 修复过拟合

- 删除针对任何具体物理问题、公式或论文的固定规则与示例。
- Skill 现在明确以“讨论内容处理”为对象，不以某个学科 topic 为对象。
- 所有专业质量检查改为条件化启用：只有材料实际包含公式、实验、数据、代码、系统设计、决策或论证时，才加载相应检查项。

### 通用校正深化版

- 默认第三份文件改名为 `discussion-companion.*`。
- 校正深化版根据主题自适应为理论解释、实验设计、数据分析、软件实现、决策分析、论证重建或创意迭代说明。
- 新增 `references/domain-adaptation.md`，提供概念/理论、实验/数据、软件/工程、项目/决策、文献/论证、创意/设计等画像。
- 新增通用的 `references/companion-rubric.md`，不要求固定公式或领域概念。
- 仍支持显式构建旧文件名 `discussion-learning-note.*`。

### 章节与篇幅

- 保留三层输出：完整记录、精简版、校正深化版。
- 第一章合并概览、背景、材料与已完成工作。
- 只有真正独立的核心工作线使用一级章节。
- 决定、风险、开放问题、行动与逻辑链合并为最后一章的小节。
- 精简版默认 4--8 页，且不嵌入原始证据照片。

### 图形与结构化内容

- 图形触发改为内容驱动：流程、架构、因果、方案关系、论证结构或数据趋势在有助于理解时绘制。
- 不再规定某种特定学科图形。
- 公式、代码、数据、表格和决策建议分别使用条件化质量门槛。

### 构建

- `build_discussion_package.py` 默认构建：
  - `discussion-record.*`
  - `discussion-brief.*`
  - `discussion-companion.*`
- 更新安装说明、起始模板、输出合同与质量检查清单。

## 2.0.0

- 引入三层交付、章节收敛、精简版和校正学习版。
- 该版本的部分规则过度绑定一次实验中的具体技术主题，已在 2.1.0 中移除。
