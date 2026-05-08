"""
作业提交凭证提取工具

从 Jupyter Notebook 文件中提取作业提交凭证信息。

使用方法:
    python extract_credential.py <notebook_path>
    python extract_credential.py --dir <directory>
"""

import json
import re
import sys
from pathlib import Path
from dataclasses import dataclass
from typing import Optional
import argparse


@dataclass
class SubmissionCredential:
    """作业提交凭证数据类"""
    name: Optional[str] = None
    student_id: Optional[str] = None
    duration: Optional[float] = None
    device_fingerprint: Optional[str] = None
    raw_text: Optional[str] = None
    found: bool = False


def extract_credential_from_output(output_text: str) -> SubmissionCredential:
    """
    从输出文本中提取凭证信息。

    Args:
        output_text: 单元格输出文本

    Returns:
        SubmissionCredential 对象
    """
    credential = SubmissionCredential()

    # 检查是否包含凭证标记
    if "=== 作业提交凭证 ===" not in output_text:
        return credential

    credential.found = True
    credential.raw_text = output_text

    # 提取姓名
    name_match = re.search(r"姓名[：:]\s*(.+)", output_text)
    if name_match:
        credential.name = name_match.group(1).strip()

    # 提取学号
    id_match = re.search(r"学号[：:]\s*(\d+)", output_text)
    if id_match:
        credential.student_id = id_match.group(1).strip()

    # 提取总耗时
    duration_match = re.search(r"总耗时[：:]\s*([\d.]+)\s*秒", output_text)
    if duration_match:
        credential.duration = float(duration_match.group(1))

    # 提取设备指纹
    fingerprint_match = re.search(r"设备指纹[：:]\s*(\w+)", output_text)
    if fingerprint_match:
        credential.device_fingerprint = fingerprint_match.group(1).strip()

    return credential


def extract_credential_from_notebook(notebook_path: str) -> SubmissionCredential:
    """
    从 Jupyter Notebook 文件中提取作业提交凭证。

    凭证通常在最后一个代码单元格的输出中。

    Args:
        notebook_path: .ipynb 文件路径

    Returns:
        SubmissionCredential 对象
    """
    try:
        with open(notebook_path, 'r', encoding='utf-8') as f:
            notebook = json.load(f)
    except Exception as e:
        print(f"读取文件失败: {e}")
        return SubmissionCredential()

    cells = notebook.get('cells', [])

    # 从后向前查找包含凭证的单元格
    for cell in reversed(cells):
        if cell.get('cell_type') != 'code':
            continue

        outputs = cell.get('outputs', [])
        for output in outputs:
            # 处理 stream 类型输出 (stdout/stderr)
            if output.get('output_type') == 'stream':
                text_list = output.get('text', [])
                if isinstance(text_list, list):
                    output_text = ''.join(text_list)
                else:
                    output_text = str(text_list)

                credential = extract_credential_from_output(output_text)
                if credential.found:
                    return credential

            # 处理 execute_result 类型输出
            elif output.get('output_type') == 'execute_result':
                data = output.get('data', {})
                if 'text/plain' in data:
                    output_text = data['text/plain']
                    if isinstance(output_text, list):
                        output_text = ''.join(output_text)

                    credential = extract_credential_from_output(output_text)
                    if credential.found:
                        return credential

    return SubmissionCredential()


def extract_credentials_from_directory(directory: str) -> dict[str, SubmissionCredential]:
    """
    从目录中所有 .ipynb 文件提取凭证。

    Args:
        directory: 目录路径

    Returns:
        字典，键为文件名，值为 SubmissionCredential 对象
    """
    results = {}
    dir_path = Path(directory)

    for notebook_file in dir_path.glob("*.ipynb"):
        # 跳过检查点文件
        if '.ipynb_checkpoints' in str(notebook_file):
            continue

        credential = extract_credential_from_notebook(str(notebook_file))
        results[notebook_file.name] = credential

    return results


def print_credential(filename: str, credential: SubmissionCredential):
    """打印单个凭证信息"""
    print(f"\n{'='*50}")
    print(f"文件: {filename}")
    print(f"{'='*50}")

    if not credential.found:
        print("⚠️  未找到作业提交凭证")
        return

    print(f"姓名: {credential.name or '未填写'}")
    print(f"学号: {credential.student_id or '未填写'}")
    print(f"总耗时: {credential.duration:.2f}秒" if credential.duration else "总耗时: 未记录")
    print(f"设备指纹: {credential.device_fingerprint or '未记录'}")


def check_fingerprint_duplicates(credentials: dict[str, SubmissionCredential]) -> dict[str, list[str]]:
    """
    检查设备指纹重复情况。

    Args:
        credentials: 文件名到凭证的映射

    Returns:
        指纹到文件名列表的映射（仅包含重复的）
    """
    fingerprint_map = {}

    for filename, cred in credentials.items():
        if cred.found and cred.device_fingerprint:
            fp = cred.device_fingerprint
            if fp not in fingerprint_map:
                fingerprint_map[fp] = []
            fingerprint_map[fp].append(filename)

    # 只返回有重复的
    return {fp: files for fp, files in fingerprint_map.items() if len(files) > 1}


def check_info_consistency(filename: str, credential: SubmissionCredential) -> str:
    """
    检查文件名与凭证信息一致性。

    Args:
        filename: 文件名（格式：学号-姓名.ipynb 或 姓名-学号.ipynb）
        credential: 凭证信息

    Returns:
        一致性状态描述
    """
    if not credential.found:
        return "无凭证"

    # 从文件名提取学号和姓名
    basename = Path(filename).stem  # 去除扩展名

    # 尝试匹配 "学号-姓名" 或 "姓名-学号" 格式
    match = re.match(r'(\d+)-(.+)', basename)
    if match:
        file_id, file_name = match.groups()
    else:
        match = re.match(r'(.+)-(\d+)', basename)
        if match:
            file_name, file_id = match.groups()
        else:
            return "文件名格式不符"

    issues = []

    if credential.student_id and credential.student_id != file_id:
        issues.append(f"学号不符(文件:{file_id}, 凭证:{credential.student_id})")

    if credential.name and credential.name != file_name:
        issues.append(f"姓名不符(文件:{file_name}, 凭证:{credential.name})")

    if issues:
        return "不一致: " + "; ".join(issues)

    return "一致"


def generate_summary_table(credentials: dict[str, SubmissionCredential]) -> None:
    """生成汇总表格"""
    print("\n" + "="*80)
    print("凭证提取汇总表")
    print("="*80)

    # 表头
    print(f"{'文件名':<30} {'姓名':<10} {'学号':<15} {'耗时(秒)':<10} {'设备指纹':<12} {'一致性':<15}")
    print("-"*80)

    for filename, cred in sorted(credentials.items()):
        if cred.found:
            consistency = check_info_consistency(filename, cred)
            print(f"{filename:<30} {cred.name or '-':<10} {cred.student_id or '-':<15} "
                  f"{cred.duration or '-':<10} {cred.device_fingerprint or '-':<12} {consistency:<15}")
        else:
            print(f"{filename:<30} {'-':<10} {'-':<15} {'-':<10} {'-':<12} {'无凭证':<15}")

    # 检查设备指纹重复
    duplicates = check_fingerprint_duplicates(credentials)
    if duplicates:
        print("\n" + "!"*80)
        print("⚠️  设备指纹重复警报（可能存在代做）")
        print("!"*80)
        for fp, files in duplicates.items():
            print(f"设备指纹 {fp}: {', '.join(files)}")


def main():
    # 修复 Windows 控制台编码
    import sys
    if sys.platform == 'win32':
        sys.stdout.reconfigure(encoding='utf-8')

    parser = argparse.ArgumentParser(description="提取 Jupyter Notebook 作业提交凭证")
    parser.add_argument("notebook", nargs="?", help="单个 notebook 文件路径")
    parser.add_argument("--dir", "-d", help="目录路径，提取目录下所有 notebook 的凭证")
    parser.add_argument("--json", "-j", action="store_true", help="以 JSON 格式输出")
    parser.add_argument("--check-duplicates", "-c", action="store_true",
                       help="仅检查设备指纹重复情况")

    args = parser.parse_args()

    if args.dir:
        credentials = extract_credentials_from_directory(args.dir)

        if args.json:
            # JSON 输出
            output = {}
            for filename, cred in credentials.items():
                output[filename] = {
                    "found": cred.found,
                    "name": cred.name,
                    "student_id": cred.student_id,
                    "duration": cred.duration,
                    "device_fingerprint": cred.device_fingerprint,
                    "consistency": check_info_consistency(filename, cred) if cred.found else "无凭证"
                }
            print(json.dumps(output, ensure_ascii=False, indent=2))
        elif args.check_duplicates:
            # 仅显示重复指纹
            duplicates = check_fingerprint_duplicates(credentials)
            if duplicates:
                print("设备指纹重复情况:")
                for fp, files in duplicates.items():
                    print(f"  {fp}: {files}")
            else:
                print("未发现设备指纹重复")
        else:
            # 生成汇总表
            generate_summary_table(credentials)

    elif args.notebook:
        credential = extract_credential_from_notebook(args.notebook)
        print_credential(args.notebook, credential)
    else:
        parser.print_help()


if __name__ == "__main__":
    main()
