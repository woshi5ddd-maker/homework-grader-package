"""
作业批改脚本

支持逐行写入得分汇总表格，中断可恢复。

使用方法:
    python grader.py --dir <作业目录> --answer <答案文件> [--output <输出目录>]
"""

import json
import os
import re
import sys
import urllib.error
import urllib.request
from pathlib import Path
from dataclasses import dataclass, field, asdict
from typing import Optional, Any
import argparse
from datetime import datetime

# 修复 Windows 控制台编码
if sys.platform == 'win32':
    sys.stdout.reconfigure(encoding='utf-8')

# 尝试导入 openpyxl
try:
    from openpyxl import Workbook, load_workbook
    from openpyxl.styles import Font, PatternFill, Alignment, Border, Side
    from openpyxl.utils import get_column_letter
    HAS_OPENPYXL = True
except ImportError:
    HAS_OPENPYXL = False
    print("警告: 未安装 openpyxl，将使用 CSV 格式输出")
    import csv

# 导入凭证提取模块
from extract_credential import (
    extract_credential_from_notebook,
    check_info_consistency,
    SubmissionCredential
)


@dataclass
class QuestionDetail:
    """单题批改详情"""
    name: str           # 题目名称
    score: float        # 得分
    max_score: float    # 满分
    status: str = "待评"  # 正确/部分正确/错误
    problem: str = ""   # 问题描述
    suggestion: str = ""  # 修改建议


@dataclass
class GradeResult:
    """批改结果数据类"""
    filename: str
    student_id: Optional[str] = None
    name: Optional[str] = None
    scores: dict = field(default_factory=dict)  # {题号: 得分}
    question_details: dict = field(default_factory=dict)  # {题号: QuestionDetail}
    total_score: float = 0
    ai_level: str = "无"  # 高/中/低/无
    ai_reason: str = ""
    device_fingerprint: Optional[str] = None
    consistency: str = "无凭证"
    remark: str = ""
    credential_found: bool = False
    grading_failed: bool = False

    def to_row(self, question_names: list) -> list:
        """转换为Excel行数据"""
        row = [
            self.student_id or "",
            self.name or "",
        ]
        # 按题目顺序添加得分
        for q in question_names:
            row.append(self.scores.get(q, 0))
        row.extend([
            self.total_score,
            self.ai_level,
            self.ai_reason,
            self.device_fingerprint or "",
            self.consistency,
            self.remark
        ])
        return row

    def to_markdown(self) -> str:
        """生成 Markdown 报告内容"""
        lines = [
            "# 作业批改报告\n",
            f"**学号**: {self.student_id or '未知'}",
            f"**姓名**: {self.name or '未知'}",
            f"**总分**: {self.total_score}/100\n",
        ]

        # 各题详情
        for q_name, detail in self.question_details.items():
            if detail.status == "正确":
                status_icon = "✅"
            elif detail.status == "部分正确":
                status_icon = "⚠️"
            else:
                status_icon = "❌"

            lines.append(f"## {q_name} ({detail.score}/{detail.max_score})")
            lines.append(f"{status_icon} {detail.status}")
            if detail.problem:
                lines.append(f"**问题**: {detail.problem}")
            if detail.suggestion:
                lines.append(f"**修改建议**: {detail.suggestion}")
            lines.append("")

        # AI 参与度
        lines.extend([
            "---\n",
            f"**AI参与度**: {self.ai_level}",
            f"**理由**: {self.ai_reason}"
        ])

        return "\n".join(lines)


class GradingManager:
    """批改管理器 - 负责逐行写入和断点续传"""

    def __init__(self, output_dir: str, question_names: list):
        """
        初始化管理器。

        Args:
            output_dir: 输出目录
            question_names: 题目名称列表，如 ["题1", "题2", "题3"]
        """
        self.output_dir = Path(output_dir)
        self.output_dir.mkdir(parents=True, exist_ok=True)
        self.question_names = question_names
        self.excel_path = self.output_dir / "得分汇总.xlsx"
        self.problem_path = self.output_dir / "问题汇总.xlsx"

        # 表头
        self.headers = ["学号", "姓名"] + question_names + [
            "总分", "AI参与度", "AI判断理由", "设备指纹", "信息一致性", "备注"
        ]

        # 问题汇总表头
        self.problem_headers = ["学号", "姓名"] + [
            f"{q}_问题" for q in question_names
        ] + [
            f"{q}_建议" for q in question_names
        ]

        # 已批改的学生（用于断点续传）
        self.graded_students: set = set()

        # 问题统计（用于分析）
        self.problem_stats: dict = {}  # {题号: {"问题": 次数, ...}}
        self.error_counts: dict = {q: 0 for q in question_names}  # 每题错误人数

        # 初始化或加载Excel
        self._init_excel()

    def _init_excel(self):
        """初始化或加载Excel文件"""
        if HAS_OPENPYXL:
            if self.excel_path.exists():
                # 加载已有文件
                self.workbook = load_workbook(self.excel_path)
                self.sheet = self.workbook.active
                # 读取已批改的学生学号
                for row in self.sheet.iter_rows(min_row=2, values_only=True):
                    if row[0]:  # 学号不为空
                        self.graded_students.add(str(row[0]))
                print(f"已加载现有文件，已批改 {len(self.graded_students)} 人")

                # 加载或创建问题汇总工作表
                if "问题汇总" in self.workbook.sheetnames:
                    self.problem_sheet = self.workbook["问题汇总"]
                else:
                    self.problem_sheet = self.workbook.create_sheet("问题汇总")
                    self._write_problem_header()
            else:
                # 创建新文件
                self.workbook = Workbook()
                self.sheet = self.workbook.active
                self.sheet.title = "得分汇总"
                self._write_header()

                # 创建问题汇总工作表
                self.problem_sheet = self.workbook.create_sheet("问题汇总")
                self._write_problem_header()
        else:
            # CSV 模式
            self.csv_path = self.output_dir / "得分汇总.csv"
            self.problem_csv_path = self.output_dir / "问题汇总.csv"
            if self.csv_path.exists():
                with open(self.csv_path, 'r', encoding='utf-8-sig', newline='') as f:
                    reader = csv.reader(f)
                    next(reader)  # 跳过表头
                    for row in reader:
                        if row[0]:
                            self.graded_students.add(str(row[0]))
                print(f"已加载现有文件，已批改 {len(self.graded_students)} 人")

    def _write_header(self):
        """写入得分汇总表头"""
        if HAS_OPENPYXL:
            for col, header in enumerate(self.headers, 1):
                cell = self.sheet.cell(row=1, column=col, value=header)
                cell.font = Font(bold=True)
                cell.fill = PatternFill(start_color="DDDDDD", end_color="DDDDDD", fill_type="solid")
                cell.alignment = Alignment(horizontal='center')
        else:
            with open(self.csv_path, 'w', encoding='utf-8-sig', newline='') as f:
                writer = csv.writer(f)
                writer.writerow(self.headers)

    def _write_problem_header(self):
        """写入问题汇总表头"""
        if HAS_OPENPYXL:
            for col, header in enumerate(self.problem_headers, 1):
                cell = self.problem_sheet.cell(row=1, column=col, value=header)
                cell.font = Font(bold=True)
                cell.fill = PatternFill(start_color="FFE4B5", end_color="FFE4B5", fill_type="solid")
                cell.alignment = Alignment(horizontal='center')
        else:
            with open(self.problem_csv_path, 'w', encoding='utf-8-sig', newline='') as f:
                writer = csv.writer(f)
                writer.writerow(self.problem_headers)

    def is_graded(self, student_id: str) -> bool:
        """检查学生是否已批改"""
        return str(student_id) in self.graded_students

    def save_report(self, result: GradeResult):
        """保存 Markdown 报告"""
        if result.student_id and result.name:
            report_name = f"{result.student_id}-{result.name}.md"
        else:
            report_name = f"{result.filename}.md"

        report_path = self.output_dir / report_name

        with open(report_path, 'w', encoding='utf-8') as f:
            f.write(result.to_markdown())

    def add_result(self, result: GradeResult):
        """
        添加批改结果（逐行写入）。

        Args:
            result: 批改结果
        """
        if HAS_OPENPYXL:
            # === 得分汇总 ===
            next_row = self.sheet.max_row + 1
            row_data = result.to_row(self.question_names)

            for col, value in enumerate(row_data, 1):
                cell = self.sheet.cell(row=next_row, column=col, value=value)
                cell.alignment = Alignment(horizontal='center')

            # 高亮异常情况
            if result.consistency != "一致":
                self.sheet.cell(row=next_row, column=self.headers.index("信息一致性") + 1).fill = PatternFill(
                    start_color="FFFF00", end_color="FFFF00", fill_type="solid"
                )
            if result.device_fingerprint:
                self.sheet.cell(row=next_row, column=self.headers.index("设备指纹") + 1).fill = PatternFill(
                    start_color="FFE4B5", end_color="FFE4B5", fill_type="solid"
                )

            # === 问题汇总 ===
            problem_row = self.problem_sheet.max_row + 1
            problem_data = self._result_to_problem_row(result)

            for col, value in enumerate(problem_data, 1):
                cell = self.problem_sheet.cell(row=problem_row, column=col, value=value)
                cell.alignment = Alignment(horizontal='left', wrap_text=True)

            # 保存文件
            self.workbook.save(self.excel_path)

        else:
            # CSV 模式
            with open(self.csv_path, 'a', encoding='utf-8-sig', newline='') as f:
                writer = csv.writer(f)
                writer.writerow(result.to_row(self.question_names))

            with open(self.problem_csv_path, 'a', encoding='utf-8-sig', newline='') as f:
                writer = csv.writer(f)
                writer.writerow(self._result_to_problem_row(result))

        # 更新统计
        self._update_stats(result)

        # 记录已批改
        if result.student_id and not result.grading_failed:
            self.graded_students.add(str(result.student_id))

        # 保存 Markdown 报告
        self.save_report(result)

        print(f"✓ 已记录: {result.name or result.filename}")

    def _result_to_problem_row(self, result: GradeResult) -> list:
        """转换为问题汇总行数据"""
        row = [result.student_id or "", result.name or ""]

        # 添加各题问题
        for q in self.question_names:
            detail = result.question_details.get(q)
            row.append(detail.problem if detail else "")

        # 添加各题建议
        for q in self.question_names:
            detail = result.question_details.get(q)
            row.append(detail.suggestion if detail else "")

        return row

    def _update_stats(self, result: GradeResult):
        """更新问题统计"""
        for q_name, detail in result.question_details.items():
            if detail.status != "正确" and detail.problem:
                # 统计错误人数
                self.error_counts[q_name] = self.error_counts.get(q_name, 0) + 1

                # 统计问题类型
                if q_name not in self.problem_stats:
                    self.problem_stats[q_name] = {}
                if detail.problem not in self.problem_stats[q_name]:
                    self.problem_stats[q_name][detail.problem] = 0
                self.problem_stats[q_name][detail.problem] += 1

    def get_duplicate_fingerprints(self) -> dict:
        """获取重复的设备指纹"""
        fingerprints = {}
        if HAS_OPENPYXL:
            for row in self.sheet.iter_rows(min_row=2, values_only=True):
                student_id, name, *_, fp, consistency, _ = row
                if fp and student_id:
                    if fp not in fingerprints:
                        fingerprints[fp] = []
                    fingerprints[fp].append(f"{student_id}-{name}")
        return {fp: students for fp, students in fingerprints.items() if len(students) > 1}

    def close(self):
        """关闭并保存文件"""
        if HAS_OPENPYXL:
            # 调整得分汇总表列宽
            for col in range(1, len(self.headers) + 1):
                max_length = 0
                for row in self.sheet.iter_rows(min_col=col, max_col=col):
                    for cell in row:
                        if cell.value:
                            max_length = max(max_length, len(str(cell.value)))
                self.sheet.column_dimensions[get_column_letter(col)].width = min(max_length + 2, 30)

            # 调整问题汇总表列宽
            for col in range(1, len(self.problem_headers) + 1):
                max_length = 0
                for row in self.problem_sheet.iter_rows(min_col=col, max_col=col):
                    for cell in row:
                        if cell.value:
                            max_length = max(max_length, len(str(cell.value)))
                # 问题列需要更宽
                self.problem_sheet.column_dimensions[get_column_letter(col)].width = min(max_length + 2, 50)

            self.workbook.save(self.excel_path)
            print(f"\n汇总表已保存: {self.excel_path}")

        # 生成分析报告
        self._generate_analysis_report()

    def _generate_analysis_report(self):
        """生成易错点分析报告"""
        if not self.problem_stats:
            return

        report_path = self.output_dir / "易错点分析报告.md"

        lines = [
            "# 易错点分析报告\n",
            f"**批改人数**: {len(self.graded_students)}",
            f"**生成时间**: {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}\n",
            "---\n",
            "## 一、各题错误人数统计\n",
        ]

        # 按错误人数排序
        sorted_errors = sorted(self.error_counts.items(), key=lambda x: x[1], reverse=True)

        lines.append("| 题目 | 错误人数 | 错误率 |")
        lines.append("|------|----------|--------|")

        total_students = len(self.graded_students) if self.graded_students else 1
        for q_name, count in sorted_errors:
            rate = count / total_students * 100
            lines.append(f"| {q_name} | {count} | {rate:.1f}% |")

        lines.extend([
            "\n---\n",
            "## 二、各题常见问题\n",
        ])

        # 各题详细问题
        for q_name in self.question_names:
            if q_name in self.problem_stats and self.problem_stats[q_name]:
                lines.append(f"### {q_name}\n")
                lines.append("| 问题描述 | 出现次数 |")
                lines.append("|----------|----------|")

                sorted_problems = sorted(
                    self.problem_stats[q_name].items(),
                    key=lambda x: x[1],
                    reverse=True
                )
                for problem, count in sorted_problems:
                    lines.append(f"| {problem} | {count} |")
                lines.append("")

        lines.extend([
            "---\n",
            "## 三、教学建议\n",
        ])

        # 生成教学建议
        high_error_questions = [q for q, c in sorted_errors if c >= total_students * 0.3]

        if high_error_questions:
            lines.append("### 需重点讲解的题目\n")
            for q in high_error_questions:
                lines.append(f"- **{q}**: 错误率超过30%，建议在课堂重点讲解")
            lines.append("")

        # 汇总常见问题类型
        all_problems = {}
        for q_problems in self.problem_stats.values():
            for problem, count in q_problems.items():
                # 简化问题类型
                short_problem = problem[:30] + "..." if len(problem) > 30 else problem
                if short_problem not in all_problems:
                    all_problems[short_problem] = 0
                all_problems[short_problem] += count

        if all_problems:
            lines.append("### 常见问题类型\n")
            sorted_all = sorted(all_problems.items(), key=lambda x: x[1], reverse=True)[:5]
            for problem, count in sorted_all:
                lines.append(f"- {problem}（{count}人次）")

        # 保存报告
        with open(report_path, 'w', encoding='utf-8') as f:
            f.write("\n".join(lines))

        print(f"分析报告已保存: {report_path}")


def parse_student_info(filename: str) -> tuple:
    """
    从文件名解析学号和姓名。

    Returns:
        (student_id, name) 或 (None, None)
    """
    basename = Path(filename).stem

    # 尝试 "学号-姓名" 格式
    match = re.match(r'(\d{13})-(.+)', basename)
    if match:
        return match.group(1), match.group(2)

    # 尝试 "姓名-学号" 格式
    match = re.match(r'(.+)-(\d{13})', basename)
    if match:
        return match.group(2), match.group(1)

    return None, None



MAX_NOTEBOOK_CHARS = 12000


def _cell_text(cell: dict, index: int) -> str:
    """将 notebook 单元格压缩为适合发送给模型的文本。"""
    source = cell.get('source', '')
    if isinstance(source, list):
        source = ''.join(source)
    cell_type = cell.get('cell_type', 'unknown')
    lines = [f"[cell {index}] {cell_type}", str(source).strip()]

    outputs = []
    for output in cell.get('outputs', []) or []:
        if output.get('output_type') == 'stream':
            text = output.get('text', '')
            outputs.append(''.join(text) if isinstance(text, list) else str(text))
        elif output.get('output_type') == 'execute_result':
            data = output.get('data', {})
            plain = data.get('text/plain')
            if plain:
                outputs.append(''.join(plain) if isinstance(plain, list) else str(plain))
        elif output.get('output_type') == 'error':
            traceback = output.get('traceback') or []
            outputs.append('\n'.join(traceback) or output.get('ename', 'error'))
    if outputs:
        lines.append('输出:')
        lines.append('\n'.join(outputs).strip())

    return '\n'.join(part for part in lines if part)


def load_notebook_text(notebook_path: str, max_chars: int = MAX_NOTEBOOK_CHARS) -> str:
    """读取 notebook 的 markdown、代码和关键输出，供 AI 批改使用。"""
    path = Path(notebook_path)
    with open(path, 'r', encoding='utf-8') as f:
        notebook = json.load(f)

    chunks = []
    for index, cell in enumerate(notebook.get('cells', [])):
        chunks.append(_cell_text(cell, index))
    notebook_text = '\n\n---\n\n'.join(chunks)
    if len(notebook_text) > max_chars:
        return notebook_text[:max_chars] + f"\n\n[内容已截断，原始长度 {len(notebook_text)} 字符]"
    return notebook_text


def build_grading_prompt(answer_text: str, student_text: str, question_names: list) -> str:
    """构造要求模型返回严格 JSON 的批改提示。"""
    questions = '\n'.join(f"- {name}" for name in question_names)
    return f"""
你是《金融大数据分析》课程的 Jupyter Notebook 作业批改助手。请基于标准答案和学生 notebook 内容进行语义批改，不要机械匹配关键词。

题目列表：
{questions}

评分原则：
- 完全正确：100%，代码逻辑正确且输出正确。
- 基本正确：80-90%，结果正确但代码冗余或不规范。
- 部分正确：50-70%，有正确思路但部分步骤或结果错误。
- 有所尝试：20-40%，有相关代码但方向明显错误。
- 未完成：0%，空白、无关内容或仅复制题目。

AI 参与度判断维度：代码风格一致性、注释模式、变量命名习惯、调试痕迹、输出完整性、复杂度匹配度。允许 AI 辅助，但需要区分“全量 AI 代做”和“AI 辅助理解流程”。

请只返回一个合法 JSON 对象，不要 Markdown，不要解释性前后缀。结构如下：
{{
  "questions": [
    {{"name": "题1", "score": 0, "max_score": 20, "status": "正确/部分正确/错误/未完成", "problem": "", "suggestion": ""}}
  ],
  "total_score": 0,
  "ai_level": "高/中/低/无",
  "ai_reason": "一句话说明判断依据"
}}

标准答案 notebook：
{answer_text}

学生 notebook：
{student_text}
""".strip()


def _extract_json_object(response_text: str) -> dict:
    """从模型回复中提取 JSON 对象。"""
    cleaned = response_text.strip()
    if cleaned.startswith('```'):
        cleaned = re.sub(r'^```(?:json)?\s*', '', cleaned)
        cleaned = re.sub(r'\s*```$', '', cleaned)
    try:
        return json.loads(cleaned)
    except json.JSONDecodeError:
        start = cleaned.find('{')
        end = cleaned.rfind('}')
        if start == -1 or end == -1 or end <= start:
            raise
        return json.loads(cleaned[start:end + 1])


def call_deepseek(prompt: str, api_key: str, model: str, api_base: str) -> dict:
    """调用 DeepSeek OpenAI-compatible Chat Completions API。"""
    endpoint = api_base.rstrip('/')
    if not endpoint.endswith('/chat/completions'):
        endpoint += '/chat/completions'

    payload = {
        'model': model,
        'messages': [
            {'role': 'system', 'content': '你是严格、稳健的中文编程作业批改助手，只输出合法 JSON。'},
            {'role': 'user', 'content': prompt},
        ],
        'temperature': 0.1,
        'response_format': {'type': 'json_object'},
    }
    data = json.dumps(payload, ensure_ascii=False).encode('utf-8')
    request = urllib.request.Request(
        endpoint,
        data=data,
        headers={
            'Authorization': f'Bearer {api_key}',
            'Content-Type': 'application/json',
        },
        method='POST',
    )

    try:
        with urllib.request.urlopen(request, timeout=120) as response:
            body = response.read().decode('utf-8')
    except urllib.error.HTTPError as exc:
        detail = exc.read().decode('utf-8', errors='replace')
        raise RuntimeError(f'DeepSeek API HTTP {exc.code}: {detail}') from exc
    except urllib.error.URLError as exc:
        raise RuntimeError(f'DeepSeek API 连接失败: {exc.reason}') from exc

    parsed = json.loads(body)
    content = parsed['choices'][0]['message']['content']
    return _extract_json_object(content)


def _as_float(value: Any, default: float = 0) -> float:
    try:
        return float(value)
    except (TypeError, ValueError):
        return default


def _normalize_status(status: str) -> str:
    status = (status or '').strip()
    if status in {'正确', '部分正确', '错误', '未完成'}:
        return status
    if '正确' in status and '部分' not in status:
        return '正确'
    if '部分' in status:
        return '部分正确'
    if '未' in status or '空' in status:
        return '未完成'
    return '错误'


def normalize_ai_payload(payload: dict, question_names: list) -> tuple[dict, dict, float, str, str]:
    """将模型 JSON 统一为脚本内部结构。"""
    raw_questions = payload.get('questions') or payload.get('题目') or payload.get('items') or []
    if not isinstance(raw_questions, list):
        raise ValueError('模型返回的 questions 不是列表')

    by_name = {}
    for index, item in enumerate(raw_questions):
        if not isinstance(item, dict):
            continue
        name = str(item.get('name') or item.get('题目') or item.get('question') or '').strip()
        if not name and index < len(question_names):
            name = question_names[index]
        if name:
            by_name[name] = item

    scores = {}
    details = {}
    for index, q_name in enumerate(question_names):
        item = by_name.get(q_name)
        if item is None and index < len(raw_questions) and isinstance(raw_questions[index], dict):
            item = raw_questions[index]
        item = item or {}
        max_score = _as_float(item.get('max_score') or item.get('满分'), 20 if '选做' not in q_name else 10)
        score = max(0, min(_as_float(item.get('score') or item.get('得分'), 0), max_score))
        status = _normalize_status(str(item.get('status') or item.get('状态') or '错误'))
        detail = QuestionDetail(
            name=q_name,
            score=score,
            max_score=max_score,
            status=status,
            problem=str(item.get('problem') or item.get('问题') or '').strip(),
            suggestion=str(item.get('suggestion') or item.get('建议') or '').strip(),
        )
        scores[q_name] = score
        details[q_name] = detail

    total_score = _as_float(payload.get('total_score') or payload.get('总分'), sum(scores.values()))
    ai_level = str(payload.get('ai_level') or payload.get('AI参与度') or '低').strip()
    if ai_level not in {'高', '中', '低', '无'}:
        ai_level = '低'
    ai_reason = str(payload.get('ai_reason') or payload.get('AI判断理由') or payload.get('理由') or '').strip()
    return scores, details, total_score, ai_level, ai_reason


def create_review_result(notebook_path: str, question_names: list, remark: str, status: str = '需人工复核') -> GradeResult:
    """创建待评或失败结果，不伪造 AI 批改分数。"""
    filename = Path(notebook_path).name
    student_id, name = parse_student_info(filename)
    result = GradeResult(filename=filename, student_id=student_id, name=name, grading_failed=True)

    credential = extract_credential_from_notebook(notebook_path)
    result.credential_found = credential.found
    if credential.found:
        result.device_fingerprint = credential.device_fingerprint
        if credential.name:
            result.name = credential.name
        if credential.student_id:
            result.student_id = credential.student_id
    result.consistency = check_info_consistency(filename, credential)
    result.scores = {q: 0 for q in question_names}
    result.total_score = 0
    result.ai_level = status
    result.ai_reason = remark
    result.remark = remark
    for q in question_names:
        result.question_details[q] = QuestionDetail(
            name=q,
            score=0,
            max_score=20 if '选做' not in q else 10,
            status=status,
            problem=remark,
            suggestion='请教师人工复核或在配置 DeepSeek API 后重新批改。'
        )
    return result


def create_grade_result(
    notebook_path: str,
    answer_text: str,
    question_names: list,
    api_key: Optional[str] = None,
    model: str = 'deepseek-chat',
    api_base: str = 'https://api.deepseek.com',
    dry_run: bool = False,
) -> GradeResult:
    """创建批改结果：dry-run 只提取凭证；正常模式调用 DeepSeek 批改。"""
    if dry_run:
        return create_review_result(notebook_path, question_names, 'dry-run：仅提取凭证，未调用 AI 批改', '待评')
    if not api_key:
        return create_review_result(notebook_path, question_names, '缺少 DeepSeek API Key，需人工复核')
    if not answer_text.strip():
        return create_review_result(notebook_path, question_names, '缺少标准答案内容，需人工复核')

    filename = Path(notebook_path).name
    student_id, name = parse_student_info(filename)
    result = GradeResult(filename=filename, student_id=student_id, name=name)

    credential = extract_credential_from_notebook(notebook_path)
    result.credential_found = credential.found
    if credential.found:
        result.device_fingerprint = credential.device_fingerprint
        if credential.name:
            result.name = credential.name
        if credential.student_id:
            result.student_id = credential.student_id
    result.consistency = check_info_consistency(filename, credential)

    try:
        student_text = load_notebook_text(notebook_path)
        prompt = build_grading_prompt(answer_text, student_text, question_names)
        payload = call_deepseek(prompt, api_key=api_key, model=model, api_base=api_base)
        scores, details, total_score, ai_level, ai_reason = normalize_ai_payload(payload, question_names)
    except Exception as exc:
        return create_review_result(notebook_path, question_names, f'AI批改失败，需人工复核：{exc}')

    result.scores = scores
    result.question_details = details
    result.total_score = total_score
    result.ai_level = ai_level
    result.ai_reason = ai_reason or '模型未提供明确理由，请教师复核。'
    return result


def main():
    parser = argparse.ArgumentParser(description="作业批改工具（逐行写入）")
    parser.add_argument("--dir", "-d", required=True, help="作业目录")
    parser.add_argument("--answer", "-a", help="答案文件路径")
    parser.add_argument("--output", "-o", help="输出目录，默认为作业目录")
    parser.add_argument("--questions", "-q", nargs='+', help="题目名称列表，如 题1 题2 题3")
    parser.add_argument("--skip-graded", action="store_true", help="跳过已批改的作业")
    parser.add_argument("--api-key-env", default="DEEPSEEK_API_KEY", help="读取 DeepSeek API Key 的环境变量名")
    parser.add_argument("--model", default="deepseek-chat", help="DeepSeek 模型名称")
    parser.add_argument("--api-base", default="https://api.deepseek.com", help="DeepSeek OpenAI-compatible API base URL")
    parser.add_argument("--dry-run", action="store_true", help="仅提取凭证并生成待评结果，不调用 AI")

    args = parser.parse_args()

    # 输出目录
    output_dir = args.output or args.dir

    # 题目名称
    if args.questions:
        question_names = args.questions
    else:
        # 默认题目
        question_names = ["题1", "题2", "题3", "题4", "题5", "题6(选做)", "题7(选做)"]

    # 加载答案与 API 配置
    answer_text = ""
    if args.answer:
        answer_text = load_notebook_text(args.answer)
    elif not args.dry_run:
        print("警告: 未提供答案文件，将生成需人工复核结果")

    api_key = os.environ.get(args.api_key_env)
    if not args.dry_run and not api_key:
        print(f"警告: 环境变量 {args.api_key_env} 未设置，将生成需人工复核结果")

    # 初始化管理器
    manager = GradingManager(output_dir, question_names)

    # 遍历作业文件
    dir_path = Path(args.dir)
    notebook_files = list(dir_path.glob("*.ipynb"))
    notebook_files = [f for f in notebook_files if '.ipynb_checkpoints' not in str(f)]

    print(f"发现 {len(notebook_files)} 份作业")
    print(f"题目: {', '.join(question_names)}")
    print("-" * 50)

    # 检查设备指纹重复
    print("\n正在提取凭证信息...")
    fingerprints = {}
    for nb_file in notebook_files:
        cred = extract_credential_from_notebook(str(nb_file))
        if cred.found and cred.device_fingerprint:
            fp = cred.device_fingerprint
            if fp not in fingerprints:
                fingerprints[fp] = []
            fingerprints[fp].append(nb_file.name)

    duplicates = {fp: files for fp, files in fingerprints.items() if len(files) > 1}
    if duplicates:
        print("\n⚠️  发现设备指纹重复:")
        for fp, files in duplicates.items():
            print(f"  {fp}: {files}")

    print("\n" + "-" * 50)
    print("开始批改...\n")

    # 批改每份作业
    for nb_file in sorted(notebook_files):
        student_id, _ = parse_student_info(nb_file.name)

        # 检查是否已批改
        if args.skip_graded and student_id and manager.is_graded(student_id):
            print(f"跳过已批改: {nb_file.name}")
            continue

        print(f"处理: {nb_file.name}")

        # 创建批改结果
        result = create_grade_result(
            str(nb_file),
            answer_text,
            question_names,
            api_key=api_key,
            model=args.model,
            api_base=args.api_base,
            dry_run=args.dry_run,
        )

        # 标注设备指纹重复
        if result.device_fingerprint and result.device_fingerprint in duplicates:
            result.remark = f"设备指纹重复: {duplicates[result.device_fingerprint]}"

        # 写入结果
        manager.add_result(result)

    # 关闭并保存
    manager.close()

    # 输出统计
    print("\n" + "=" * 50)
    print("批改完成!")
    print(f"总人数: {len(notebook_files)}")
    print(f"已完成AI批改: {len(manager.graded_students)}")


if __name__ == "__main__":
    main()
