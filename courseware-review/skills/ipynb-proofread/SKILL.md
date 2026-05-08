---
name: ipynb-proofread
description: 对中文 Jupyter Notebook 课件进行只读校对审查。检查中文表达、错别字、术语一致性、Markdown 标题层级、代码注释和讲解文本；只生成报告，不修改源文件。适用于用户要求“校对 notebook”“检查中文表达”“看看有没有错别字”“课件发布前文字检查”等场景。
argument-hint: "<notebook.ipynb>"
allowed-tools: ["Read", "Grep", "Glob", "Write", "Task"]
---

# 中文 IPyNB 课件校对

对指定 `.ipynb` 课件执行只读中文校对，生成结构化报告。不要修改源 notebook。

## 执行步骤

1. **定位文件**
   - `$ARGUMENTS` 必须指向一个 `.ipynb` 文件。
   - 如果只给出文件名，优先在当前目录及常见课件目录中查找。
   - 如果找不到文件，向用户说明缺少路径，不猜测文件位置。

2. **读取 notebook 结构**
   - 识别 `markdown cell`、`code cell` 和输出内容。
   - 记录 cell index、cell 类型、标题文本、关键代码片段和错误输出。
   - 审查时以 cell 为定位单位，必要时补充标题或代码片段。

3. **启动 `ipynb-proofreader` agent**，重点检查：
   - 中文表达：病句、口语化、指代不清、句子过长。
   - 错别字与标点：错字、漏字、重复词、中英文标点混用不当。
   - 术语一致性：同一概念前后名称不一致，中英文术语混用无说明。
   - Markdown 结构：标题层级跳跃、列表结构混乱、重点提示不突出。
   - 代码讲解文本：注释过少、讲解与代码不匹配、输出结果缺少解释。
   - notebook 文字质量：过长输出说明、空泛总结、缺少过渡语。

4. **生成报告**
   - 保存到 `quality_reports/[文件名]_proofread_report.md`。
   - 报告必须列出问题位置、当前文本、建议改法、类别和严重程度。

5. **禁止直接修改源文件**
   - 本 skill 只负责校对报告。
   - 如需生成修订副本，使用 `/ipynb-courseware-review <notebook.ipynb> --fix-copy`。

## 报告摘要

向用户返回：

- 问题总数。
- 高优先级问题数量。
- 主要问题类别。
- 是否建议进入修订副本流程。
