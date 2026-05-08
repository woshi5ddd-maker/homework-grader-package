# AI驱动的 Jupyter Notebook 教学与作业批改工具包

面向金融科技及相关数据科学课程的 AI 辅助教学代码包。仓库包含示例课件、作业追踪模块、AI 批改 Skill 与 Jupyter Notebook 课件审查 Skill；批改脚本通过 DeepSeek OpenAI-compatible API 对学生 notebook 进行语义批改，生成个性化反馈、AI 参与度判定和设备指纹异常提示。

> 说明：本仓库用于公开展示 AI 应用案例的核心代码与示例，不包含完整 6 章课程资源、真实学生作业、真实批改结果或任何 API Key。

## 功能特性

- **交互式课件示例**：提供 Jupyter Notebook 课件样例，展示 Markdown、代码、图表和 RISE 幻灯片元数据的结合方式。
- **作业提交追踪**：`functions.py` 记录开始时间，提交时验证中文姓名和 13 位学号，并生成基于主机名、用户名和 MAC 片段的 MD5 设备指纹。
- **DeepSeek 语义批改**：`grader.py` 读取标准答案和学生 notebook，调用 DeepSeek API 进行逐题语义批改，而不是机械关键词匹配。
- **AI 参与度判定**：从代码风格、注释模式、变量命名、调试痕迹、输出完整性和复杂度匹配度等维度区分“AI 代做”和“AI 辅助”。
- **批量输出报告**：逐行写入 Excel/CSV，生成个人 Markdown 报告、问题汇总和易错点分析报告，支持断点续传。
- **课件审查 Skill**：`courseware-review/` 提供 notebook 中文校对、教学法审查和综合审查编排器。

## 安装要求

- Python 3.8+
- Jupyter Notebook / JupyterLab
- DeepSeek API Key（教师端运行 AI 批改时通过环境变量提供）
- Claude Code（使用 Skill 工作流时需要）
- Python 依赖：`openpyxl` 可选；未安装时自动回退 CSV 输出

```bash
pip install openpyxl
```

## 快速开始

### 1. 在学生 notebook 中嵌入作业追踪

将 `functions.py` 复制到学生 notebook 同目录，在每个 notebook 的第一个代码单元格和最后一个代码单元格分别添加：

```python
# 第一个代码单元格
from functions import init_tracker, submit_assignment
init_tracker()

# ... 学生完成作业 ...

# 最后一个代码单元格
submit_assignment()
```

### 2. 配置 DeepSeek API Key

Windows PowerShell：

```powershell
$env:DEEPSEEK_API_KEY="你的DeepSeek API Key"
```

Windows CMD：

```cmd
set DEEPSEEK_API_KEY=你的DeepSeek API Key
```

macOS / Linux：

```bash
export DEEPSEEK_API_KEY="你的DeepSeek API Key"
```

不要把 API Key 写入代码、notebook、README 或提交记录。

### 3. 运行凭证检查或批改

```bash
# 仅提取凭证并检查重复设备指纹
python homework-grader/scripts/extract_credential.py --dir "学生作业目录" --check-duplicates

# 完整 AI 批改，默认读取 DEEPSEEK_API_KEY
python homework-grader/scripts/grader.py --dir "学生作业目录" --answer "答案.ipynb"

# 无 API 测试：只提取凭证并生成待评结果
python homework-grader/scripts/grader.py --dir "学生作业目录" --answer "答案.ipynb" --dry-run

# 指定模型或环境变量名
python homework-grader/scripts/grader.py --dir "学生作业目录" --answer "答案.ipynb" --model deepseek-chat --api-key-env DEEPSEEK_API_KEY
```

### 4. 使用 Claude Code Skill（可选）

将 `homework-grader/` 和 `courseware-review/skills/*` 配置为 Claude Code Skill 后，可通过 Skill 工作流触发批改或课件审查。

```bash
/homework-grader --dir "学生作业目录" --answer "答案.ipynb"
/ipynb-proofread "课件.ipynb"
/ipynb-pedagogy-review "课件.ipynb"
/ipynb-courseware-review "课件.ipynb" --fix-copy
```

## 输出文件

| 文件                       | 格式        | 内容                          |
| ------------------------ | --------- | --------------------------- |
| `学号-姓名.md`               | Markdown  | 每位学生的逐题诊断、得分、修改建议、AI 参与度判定  |
| `得分汇总.xlsx` / `得分汇总.csv` | Excel/CSV | 各题得分、总分、AI 等级、设备指纹、信息一致性和备注 |
| `问题汇总.xlsx` / `问题汇总.csv` | Excel/CSV | 各题问题与修改建议                   |
| `易错点分析报告.md`             | Markdown  | 各题错误率排序、高频问题汇总、教学建议         |

## 失败与复核机制

- 缺少 API Key、API 请求失败、模型未返回合法 JSON 或缺少标准答案时，脚本不会伪造 AI 批改结果。
- 失败作业会写入“需人工复核”状态和原因，教师可配置好 API 后重新批改。
- `--dry-run` 只用于公开演示和流程测试，不代表完成 AI 批改。
- AI 批改结果用于辅助教师复核，不建议完全替代人工判断。

## 评分原则

AI 批改采用语义理解而非机械关键词匹配：

- **完全正确 (100%)**：代码逻辑正确，输出正确。
- **基本正确 (80-90%)**：结果正确但代码冗余或不规范。
- **部分正确 (50-70%)**：有正确思路，部分步骤正确。
- **有所尝试 (20-40%)**：有相关代码但方向错误。
- **未完成 (0%)**：空白、无关内容或仅复制题目。

## AI 参与度判定维度

| 维度      | 说明                    |
| ------- | --------------------- |
| 代码风格一致性 | 缩进、空格、命名风格是否过于统一      |
| 注释模式    | 注释是否模式化或模板化           |
| 变量命名习惯  | 命名是否过于规范或与题目过于吻合      |
| 调试痕迹    | 是否有注释掉的旧代码、print 调试语句 |
| 输出完整性   | 输出是否完整，是否有错误后修正痕迹     |
| 复杂度匹配度  | 代码复杂度是否与题目要求和学生水平匹配   |

## 目录结构

```text
homework-grader-package/
├── README.md
├── .gitignore
├── functions.py                         # 作业追踪模块，嵌入学生 notebook
├── Jupyter notebook课件示例.ipynb          # 已清除输出的公开课件示例
├── homework-grader/                     # Claude Code Skill：批改系统
│   ├── SKILL.md                         # Skill 定义与批改工作流合约
│   ├── references/
│   │   └── rubric-template.md           # 评分标准模板
│   └── scripts/
│       ├── grader.py                    # DeepSeek 批改、逐行写入、断点续传
│       └── extract_credential.py        # 凭证提取、信息一致性和设备指纹检查
└── courseware-review/                   # Notebook 课件审查 Skill 集
    ├── skills/
    │   ├── ipynb-proofread/SKILL.md
    │   ├── ipynb-pedagogy-review/SKILL.md
    │   └── ipynb-courseware-review/SKILL.md
    └── agents/
        ├── ipynb-proofreader.md
        └── ipynb-pedagogy-reviewer.md
```

## 课件审查工具说明

### Courseware Review — AI驱动的 Jupyter Notebook 课件审查工具集

基于 Claude Code 多 Agent 协作的 Jupyter Notebook 课件审查优化工具。它通过中文校对 Agent、教学法审查 Agent 和综合编排 Skill，对 `.ipynb` 课件进行文字质量、教学逻辑、代码讲解和课堂节奏检查。

## 核心理念

本工具集与作业批改系统形成同一套教学改进闭环：**教师主导设计 → AI 辅助审查 → 教师审核修改 → AI 再审查**。教师保留教学设计和专业判断权，AI 负责发现表达、结构和教学节奏中的潜在问题。

## 工具概览

| 工具                        | 调用方式                                                     | 审查维度                                                         |
| ------------------------- | -------------------------------------------------------- | ------------------------------------------------------------ |
| `ipynb-proofread`         | `/ipynb-proofread <notebook.ipynb>`                      | 中文表达、错别字、术语一致性、Markdown 结构、代码注释和讲解文本                         |
| `ipynb-pedagogy-review`   | `/ipynb-pedagogy-review <notebook.ipynb>`                | 学习路径、概念铺垫、代码-解释配比、练习设计、学生理解障碍和课堂节奏                           |
| `ipynb-courseware-review` | `/ipynb-courseware-review <notebook.ipynb> [--fix-copy]` | 综合编排器：并行调用校对与教学审查，汇总 notebook 结构检查；显式传入 `--fix-copy` 时生成修订副本 |

## 目录结构

```text
courseware-review/
├── README.md
├── skills/
│   ├── ipynb-proofread/
│   │   └── SKILL.md                  # Notebook 中文校对审查
│   ├── ipynb-pedagogy-review/
│   │   └── SKILL.md                  # Notebook 教学法审查
│   └── ipynb-courseware-review/
│       └── SKILL.md                  # Notebook 综合审查与修订副本编排器
└── agents/
    ├── ipynb-proofreader.md          # 中文表达、错字、术语和讲解文本审查 Agent
    └── ipynb-pedagogy-reviewer.md    # 教学逻辑、学习路径和课堂节奏审查 Agent
```

## 使用方式

### 单维度审查

```bash
# 仅检查中文表达、错别字、术语一致性和代码讲解文本
/ipynb-proofread lecture.ipynb

# 仅检查教学设计、学习路径和课堂节奏
/ipynb-pedagogy-review lecture.ipynb
```

### 综合审查

```bash
# 并行启动中文校对和教学法审查，生成综合报告
/ipynb-courseware-review lecture.ipynb

# 在不覆盖源文件的前提下生成修订副本
/ipynb-courseware-review lecture.ipynb --fix-copy
```

## 输出结果

- `quality_reports/[文件名]_proofread_report.md`：中文校对报告。
- `quality_reports/[文件名]_pedagogy_report.md`：教学审查报告。
- `quality_reports/[文件名]_ipynb_review.md`：综合审查报告。
- `原文件名_revised.ipynb`：仅在显式传入 `--fix-copy` 时生成，且不覆盖源文件。

## 适用场景

- Jupyter Notebook 课件发布前的文字、术语和结构检查。
- 课前检查代码单元和讲解文本是否互相支撑。
- 检查课堂讲授路径是否符合“问题引入 → 概念解释 → 示例代码 → 结果解读 → 练习巩固”。
- 配合作业批改系统形成“教学 → 发现问题 → AI 审查 → 修改课件 → 再教学”的持续优化闭环。

## 注意

- 本工具集当前面向 Jupyter Notebook (`.ipynb`) 课件，不面向 `.tex`、`.qmd` 或 PPT 文件。
- 默认只生成审查报告，不修改源 notebook。
- 只有显式传入 `--fix-copy` 时才生成修订副本，且不会覆盖原文件。
- 审查结果用于辅助教师改课件，最终教学判断仍由教师完成。

## 公开提交前检查

```bash
python -m py_compile functions.py homework-grader/scripts/extract_credential.py homework-grader/scripts/grader.py
python homework-grader/scripts/extract_credential.py "Jupyter notebook课件示例.ipynb"
python homework-grader/scripts/grader.py --dir "." --answer "Jupyter notebook课件示例.ipynb" --output "__tmp_dryrun" --dry-run
```

公开仓库前应确认：

- notebook 无真实学生输出、姓名、学号和设备指纹。
- 仓库无 `.env`、API Key、token、真实学生作业和真实批改结果。
- `__pycache__/`、`*.pyc`、临时批改输出已删除或被 `.gitignore` 排除。
- 如果本目录位于上级仓库的 `outputs/**` 下，需要移动到独立仓库，或使用 `git add -f` 强制添加目标目录。

## 许可证

MIT License

## 致谢

本项目借助 Claude Code 进行工作流编排与代码组织，核心批改能力通过 DeepSeek API 提供。仓库公开版本仅保留教学案例所需的匿名化示例与工具代码。
