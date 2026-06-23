# 执行闭环与质量门禁

## 目的

构建成功不等于内容完成。正式任务必须经过：

```text
材料预检
-> 完整读取 Skill references
-> 问题、对象与主题计划
-> 三份文档草稿
-> 严格质量门禁
-> 失败修订
-> 重新运行门禁
-> PDF 目视复核
-> 交付
```

不得把“脚本能生成 PDF”当作最终质量证明。

## `workflow-manifest.json`

正式任务必须生成 `workflow-manifest.json`。它是过程声明和质量门禁输入，不是会议内容。

`materials.sources` 必须逐项列出实际输入，而不是只用顶层布尔值宣称“全部已读”。每个相关来源记录来源 ID、标签、类型、`read_complete`、`review_complete` 和具体 `coverage_note`；被排除材料记录具体 `exclusion_reason`。

至少记录：

- 材料是否完成清点、全量读取和提取复核；
- 是否读取 Skill 的全部 reference 文件；
- 显式问题、隐含问题和被点名对象是否扫描完成；
- 每个 `topic-id` 是否属于形式问题、需要哪些 `content-mode`、是否需要解释图；
- 是否启用 physics profile；
- 是否涉及理论物理论文或 arXiv；
- ARC 是否可用、是否触发、是否使用、回退原因和证据 ID。

manifest 必须如实填写。添加 `true` 或标记但没有完成对应工作属于失败，不是修复。

## 正式质量门禁

新任务使用：

```bash
python3 scripts/run_quality_gate.py /path/to/output/<discussion-slug>
```

该脚本执行：

1. 检查 workflow manifest 与全部 Skill reference 的读取声明；
2. 检查 topic plan 与三份 Markdown 的 topic-id、formal mode 和图示决策；
3. 检查 physics profile 与 ARC 路由决定；
4. 运行 `build_discussion_package.py` 的全部文档、公式、问题台账和 PDF 合同；
5. 读取 `build-report.json`，把未解决 warning 视为失败；
6. 检查每页 PDF 是否可读取、可渲染以及是否出现空白页；
7. 写入 `quality-gate-report.json`。

门禁失败时写入 `repair-request.md` 并返回非零状态。

## 强制修订循环

第一次门禁失败后，执行者必须：

1. 阅读全部失败项；
2. 回到材料、来源和正文修复真实缺口；
3. 重新生成受影响的 Markdown；
4. 重新运行完整质量门禁；
5. 不得只添加空 marker、拉长文字或复制公式来骗过检查。

至少完成一次修订尝试后，才可以把仍无法通过的部分标为具体 blocked 状态。只要当前环境能修复，就不得带着失败报告交付。

## 可选自动 repair hook

宿主有安全、明确的生成命令时，可以让质量门禁失败后自动调用一次：

```bash
python3 scripts/run_quality_gate.py /path/to/output \
  --repair-command 'your-generator --repair {repair_request} --output {output_dir}' \
  --max-repair-attempts 1
```

脚本不内置模型、API 或 Codex 命令，也不自行生成专业内容。`--repair-command` 由宿主提供，采用参数列表执行而不经过 shell。没有 repair command 时，由当前 agent 根据 `repair-request.md` 修改后重新运行。

## 门禁能检查与不能检查的内容

机器检查可以发现：

- 流程声明和 reference 读取缺失；
- ARC 路由未执行或没有回退理由；
- topic-id、角色、问题台账和答案映射错误；
- 公式型主题缺少问题式、推导式、结果式或验证式；
- 被点名编号方程没有具体内容；
- brief 过短、过长或删除必要 formal mode；
- companion 只列方向、答案区过短或验证缺失；
- PDF 无法构建、空白、乱码或 warning 未处理。

机器检查不能证明：

- 推导在专业上必然正确；
- OCR/ASR 恢复没有语义错误；
- 图示真的最清楚；
- 外部来源之间不存在更深分歧。

因此通过脚本后仍须人工或模型目视检查代表页面，并对关键专业结论回到原始论文、代码、数据、实验或独立复算。

## 交付条件

最终交付必须同时具有：

- `build-report.json`；
- 最新状态为 `passed` 的 `quality-gate-report.json`；
- 三份主文档的 Markdown、LaTeX 和 PDF；
- 问题台账；
- 必要来源与解释图；
- 不存在尚未处理的 `repair-request.md`。


## 领域正式图阶段

当 manifest 声明 `feynman-diagram` 等领域正式图时，底层构建器会先运行 `render_formal_visuals.py`。门禁验证：

- topic plan 明确图类型和必须出现的文档；
- `visuals.items` 的 source/tool/rendered/used_in 完整；
- 费曼图源使用 `tikz-feynman` 或 `feynmp-auto`；
- 图源保留在交付包，最终文档引用生成的矢量 PDF；
- `visual-build-report.json` 状态为 passed；
- 图源与产物 SHA-256 未在构建后发生变化；
- PDF 重新构建并通过渲染检查。

该阶段失败时，`repair-request.md` 必须指向真实图源或引用缺口，不能用改 manifest、改扩展名或复制位图绕过。
