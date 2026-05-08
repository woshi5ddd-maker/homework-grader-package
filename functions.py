import datetime
import hashlib
import socket
import uuid
import getpass

# 第一阶段：记录开始时间（必须放在Notebook第一个单元格）
def init_tracker():

    global start_time, device_id
    start_time = datetime.datetime.now()
    
    # 生成简易设备指纹（不可修改）
    host = socket.gethostname()[:6]              # 截取主机名前6位
    user = getpass.getuser()[:4]                 # 截取用户名前4位
    mac = hex(uuid.getnode())[-6:]               # 取MAC地址末6位
    device_id = hashlib.md5(f"{host}{user}{mac}".encode()).hexdigest()[:8]
    
    print("【作业追踪已启动】请完成所有练习后执行最后单元格提交")
def submit_assignment():
    try:
        start_time  # 检查是否从头运行
    except NameError:
        raise RuntimeError("请从第一个单元格开始完整运行整个Notebook！")

    # 记录提交时间
    end_time = datetime.datetime.now()
    time_cost = (end_time - start_time).total_seconds()

    # 输入验证
    name = input("请输入姓名（中文）：").strip()
    if not all('\u4e00' <= c <= '\u9fff' for c in name):
        raise ValueError("必须使用中文姓名")
    
    student_id = input("请输入学号（13位数字）：").strip()
    if len(student_id) != 13 or not student_id.isdigit():
        raise ValueError("学号格式错误")

    # 生成提交报告
    print("\n=== 作业提交凭证 ===")
    print(f"姓名: {name}")
    print(f"学号: {student_id}")
    print(f"总耗时: {time_cost:.2f}秒")
    print(f"设备指纹: {device_id}")
    print("====================")
