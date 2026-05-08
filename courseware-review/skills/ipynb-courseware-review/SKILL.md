---
name: ipynb-courseware-review
description: 中文 Jupyter Notebook 课件综合审查与修订副本编排器。并行调用中文校对和教学审查，补充 notebook 结构与代码讲解检查；默认只生成报告，使用 --fix-copy 时生成修订版 .ipynb 副本且不覆盖原文件。
argument-hint: "<notebook.ipynb> [--fix-copy]"
allowed-tools: ["Read", "Grep", "Glob", "Write", "Bash", "Task"]
context: fork
---

# 中文 IPyNB 课件综合审查

对中文 Jupyter Notebook 课件执行综合质量审查。默认只生成报告；只有用户显式传入 `--fix-copy` 时，才基于报告生成修订副本。

## Step 1: 解析参数与定位文件

从 `$ARGUMENTS` 中解析：

- `.ipynb` 文件路径。
- 是否包含 `--fix-copy`。

规则：

- 只接受 `.ipynb` 文件。
- 如果路径不存在，停止并说明问题。
- 如果输入不是 `.ipynb`，提示本工具只面向 Jupyter Notebook 课件。
- 不覆盖源文件。

## Step 2: 预检 notebook 结构

读取 notebook JSON，记录以下信息：

```text
File:             path/to/lecture.ipynb
Type:             Jupyter Notebook (.ipynb)
Total cells:      N
Markdown cells:   N
Code cells:       N
Error outputs:    N
Empty code cells: N
Long outputs:     N
Execution order:  normal / suspicious / missing
```

预检项目：

- 是否能作为合法 JSON 读取。
- 是否包含 `cells` 数组。
- 是否有 markdown cell 承担教学讲解。
- 是否有 code cell 缺少前后解释。
- 是否存在 `output_type = error`。
- 是否存在空 code cell。
- 是否存在过长文本输出或大量显示输出。
- `execution_count` 是否明显乱序或大面积缺失。

## Step 3: 并行审查

始终启动以下两个 agent：

- **Agent A: `ipynb-proofreader`**
  - 检查中文表达、错别字、术语一致性、Markdown 结构、代码注释和讲解文本。
  - 保存：`quality_reports/[文件名]_proofread_report.md`。

- **Agent B: `ipynb-pedagogy-reviewer`**
  - 检查教学逻辑、概念铺垫、代码-解释配比、练习设计和学生理解障碍。
  - 保存：`quality_reports/[文件名]_pedagogy_report.md`。

编排器自身补充 notebook 结构审查：

- cell 顺序是否支持课堂讲授。
- markdown cell 与 code cell 是否配合。
- 输出是否适合发布或课堂展示。
- 是否需要补充“结果解读”“课堂提问”“练习提示”。

## Step 4: 生成综合报告

保存到：`quality_reports/[文件名]_ipynb_review.md`

报告格式：

```markdown
# IPyNB 课件综合审查：[文件名]

**文件：** [path]
**类型：** Jupyter Notebook (.ipynb)
**预检：** markdown cells=N | code cells=N | error outputs=N | execution order=[状态]

## 总体结论
[可直接用于教师判断的简短结论]

## 问题汇总
| 维度 | 高 | 中 | 低 |
|------|----|----|----|
| 中文表达 | | | |
| 教学逻辑 | | | |
| 代码讲解 | | | |
| notebook 结构 | | | |

## 高优先级问题

## 中文表达问题

## 教学逻辑问题

## 代码讲解问题

## Notebook 结构问题

## 建议修改顺序

## 是否建议生成修订副本
```

## Step 5: `--fix-copy` 修订副本流程

只有存在 `--fix-copy` 时才执行。

1. 先生成 `quality_reports/[文件名]_revision_plan.md`。
2. 根据审查报告进行保守修订。
3. 生成 `原文件名_revised.ipynb`。
4. 验证修订副本仍是合法 `.ipynb` JSON。
5. 明确说明原文件未被覆盖。

允许修改：

- 中文表述、错别字、标点、标题层级。
- markdown cell 的过渡语、结果解读、课堂提示和练习说明。
- code cell 中明显不影响逻辑的中文注释。

禁止修改：

- 不擅自改变核心代码逻辑。
- 不删除原有输出。
- 不重跑 notebook。
- 不覆盖原始文件。
- 不凭空添加未经教师确认的专业结论或数据解释。

## Step 6: 返回摘要

向用户返回：

- 综合报告路径。
- 单项报告路径。
- 高优先级问题数量。
- 如果使用 `--fix-copy`，返回修订副本路径。
- 最简单的要点概括。
