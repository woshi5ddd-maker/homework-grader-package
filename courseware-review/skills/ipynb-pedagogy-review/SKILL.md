---
name: ipynb-pedagogy-review
description: 对中文 Jupyter Notebook 课件进行只读教学审查。检查学习路径、概念铺垫、代码-解释配比、练习设计、学生理解障碍和课堂节奏；只生成报告，不修改源文件。适用于用户要求“审查教学逻辑”“看看学生能不能学懂”“优化 notebook 课件结构”等场景。
argument-hint: "<notebook.ipynb>"
allowed-tools: ["Read", "Grep", "Glob", "Write", "Task"]
---

# 中文 IPyNB 课件教学审查

对指定 `.ipynb` 课件进行整体教学质量审查，重点看学生是否能沿着 notebook 的结构逐步学懂。不要修改源 notebook。

## 执行步骤

1. **定位文件**
   - `$ARGUMENTS` 必须指向一个 `.ipynb` 文件。
   - 如果未提供文件，询问用户要审查哪份 notebook。

2. **解析课程结构**
   - 按 cell 顺序提取标题、讲解段落、代码单元、输出和练习。
   - 标记主要章节、概念首次出现位置、示例代码位置和练习位置。
   - 注意 `execution_count` 是否暗示执行顺序混乱。

3. **启动 `ipynb-pedagogy-reviewer` agent**，重点检查：
   - 是否先提出问题或应用动机，再进入概念和代码。
   - 是否存在概念解释不足、直接上代码、学生难以跟上的跳跃。
   - code cell 前后是否有输入、步骤、输出和结果含义说明。
   - 示例是否从简单到复杂，是否有足够的结果解读。
   - 是否安排练习、思考题或课堂停顿点。
   - 是否存在连续理论讲解过长、连续代码过长、缺少小结的问题。

4. **生成报告**
   - 保存到 `quality_reports/[文件名]_pedagogy_report.md`。
   - 报告必须包含整体判断、模式检查、关键证据和优先修改建议。

5. **禁止直接修改源文件**
   - 本 skill 只负责教学审查报告。
   - 如需生成修订副本，使用 `/ipynb-courseware-review <notebook.ipynb> --fix-copy`。

## 报告摘要

向用户返回：

- 教学结构总体判断。
- 最影响学生理解的 3-5 个问题。
- 是否建议补充讲解、调整顺序或增加练习。
