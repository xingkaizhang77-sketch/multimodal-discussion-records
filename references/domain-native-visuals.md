# 领域原生图示与可追溯图源

## 定位

解释图不只要“看起来像图”，还要使用该领域能够承载正式语义的表示方法。流程图、论证图和普通结构图可以使用通用矢量工具；当图本身是一种专业记号时，应优先使用该领域的原生语言或工具，并保留可编辑、可复现的图源。

这条规则由内容类型触发，不要求每个讨论都画图，也不把某次讨论的具体过程、粒子、论文或公式写进 Skill。

## 图示分级

### 普通解释图

包括流程、依赖、因果、架构、时间线、比较和一般数据图。可以使用 SVG、绘图脚本、Mermaid、Graphviz、TikZ、Matplotlib 或其他合适工具。最终图需清楚、可读、有图注，并登记在 `workflow-manifest.json` 的 `visuals.items` 中。

### 领域正式图

当图中的线型、顶点、箭头、连线、结点、符号或拓扑本身具有领域含义时，它是正式内容，而不是装饰。示例类别包括场论相互作用图、量子线路、张量网络、交换图、能级图、晶格/布里渊区图和实验光路。此类图应采用能够明确表达这些语义的领域原生工具；不能用普通画线位图冒充正式图。

manifest 中使用：

```json
{
  "visual_id": "VIS-01",
  "topic_id": "topic-one",
  "kind": "<领域图类型>",
  "required": true,
  "source_tool": "<生成工具>",
  "source_path": "assets/figures/explanatory/<name>.tex",
  "rendered_path": "assets/figures/explanatory/<name>.pdf",
  "used_in": ["discussion-record", "discussion-brief"],
  "caption_summary": "图中对象、关系和读图方式的简要说明",
  "review_complete": true
}
```

`source_path` 和 `rendered_path` 必须位于交付包内。正文必须引用 `rendered_path`，而不是另存的手工位图。

## 费曼图的硬性合同

当 physics profile 中需要展示费曼图时：

1. `kind` 必须为 `feynman-diagram`；
2. `source_tool` 只能是 `tikz-feynman` 或 `feynmp-auto`；
3. 图源必须是交付包内的自包含 `.tex` 文件；
4. 图源开头保留：

   ```tex
   % generated-by: multimodal-discussion-records
   ```

5. 图源应使用 `standalone` 文档类，最终生成矢量 PDF；
6. Markdown/PDF 实际引用该 PDF，不得改用手工绘制 PNG/JPG；
7. 外腿种类、传播子线型、顶点、箭头方向、动量、通道或贡献标签按当前问题需要清楚标注；
8. 不同粒子或自由度不能仅靠位置暗示，应以标签、线型或箭头语义区分；
9. 图注和相邻正文说明“这张图表达什么、为什么允许或不允许、它如何进入公式或结论”；
10. 若展示无效候选图，也必须由同一专业工具生成并明确标注其无效原因。通常优先使用一张正确主图，再用正文或表格解释被排除的结构，避免粗糙红叉图。

`workflow-manifest.json` 中还必须：

```json
{
  "physics": {
    "feynman_diagrams_involved": true
  },
  "topic_plan": [
    {
      "visual_need": "required",
      "required_visual_kinds": ["feynman-diagram"],
      "visual_required_in": ["discussion-record", "discussion-brief"]
    }
  ]
}
```

`visual_required_in` 由内容职责决定；并非每幅图都必须进入三份文档，但声明需要的文档必须实际引用专业生成产物。

## 构建与来源证明

运行：

```bash
python3 scripts/render_formal_visuals.py /path/to/output
```

脚本会：

- 读取 manifest 中的正式图声明；
- 拒绝交付包外路径和不自包含的 TeX；
- 核对 `tikz-feynman` / `feynmp-auto` 源码结构；
- 在隔离临时目录编译；
- 将最终 PDF 写入声明位置；
- 记录源文件与产物 SHA-256 到 `visual-build-report.json`；
- 清理临时构建目录。

`build_discussion_package.py` 会在构建三份文档前自动调用该脚本。质量门禁会验证图源、工具、文档引用、报告哈希与最终产物是否一致。

## 安全边界

正式图源由当前整理流程生成，不从附件中直接执行。渲染脚本拒绝外部文件包含、任意读写、Lua 执行和其他危险 TeX 命令。`feynmp-auto` 的 shell escape 仅在源码通过 allowlist 检查后启用；不可信附件中的 TeX、宏或代码不能进入此路径。

## 人工目视检查

机器可以证明“图源存在、由指定工具编译、正文引用了对应产物”，但不能证明图的物理含义正确。最终仍需检查：

- 外腿、箭头、粒子种类和动量标签是否正确；
- 拓扑与当前过程、阶数和相互作用顶点是否一致；
- 图与正文公式、图注和结论是否一致；
- PDF 中尺寸、线宽、标签和留白是否适合阅读；
- 没有把示意图、被排除结构或高阶贡献误写成实际主结果。
