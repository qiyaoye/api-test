import sys
from pathlib import Path

# 添加项目根目录到 Python 路径
project_root = Path(__file__).parent.parent
sys.path.insert(0, str(project_root))

from app.ApiClient import VideoAPIClient
import time
from datetime import datetime
from openpyxl import Workbook
from openpyxl.styles import Font, PatternFill, Alignment
import os
from concurrent.futures import ThreadPoolExecutor, as_completed
import threading


# 线程锁，用于保护打印输出和Excel写入
print_lock = threading.Lock()
excel_lock = threading.Lock()


def update_excel_realtime(result, excel_filename):
    """
    实时更新Excel文件
    
    Args:
        result: 测试结果字典
        excel_filename: Excel文件名
    """
    from openpyxl import load_workbook
    
    with excel_lock:
        try:
            # 加载现有的工作簿
            wb = load_workbook(excel_filename)
            ws = wb.active
            
            # 添加数据行
            row = [
                result["测试编号"],
                result["图片"],
                result["提示词"],
                result["请求时间"],
                "成功" if result["是否成功"] else "失败",
                result["耗时(秒)"],
                result.get("生成耗时(秒)", 0),
                result.get("线程", ""),
                result.get("任务ID", ""),
                result.get("视频路径", ""),
                result["错误信息"]
            ]
            ws.append(row)
            
            # 设置新添加行的样式
            row_idx = ws.max_row
            is_success = result["是否成功"]
            success_fill = PatternFill(start_color="C6EFCE", end_color="C6EFCE", fill_type="solid")
            fail_fill = PatternFill(start_color="FFC7CE", end_color="FFC7CE", fill_type="solid")
            fill = success_fill if is_success else fail_fill
            
            for col_idx in range(1, 12):  # 11列
                cell = ws.cell(row_idx, col_idx)
                cell.fill = fill
                cell.alignment = Alignment(horizontal="left", vertical="center", wrap_text=True)
            
            # 保存文件
            wb.save(excel_filename)
            wb.close()
            
        except Exception as e:
            with print_lock:
                print(f"⚠️  [警告] 实时更新Excel失败: {e}")


def execute_single_test(test_num, config, num_tests, excel_filename=None):
    """
    执行单次测试
    
    Args:
        test_num: 测试编号
        config: 测试配置
        num_tests: 总测试次数
        
    Returns:
        测试结果字典
    """
    # 为每个线程创建独立的API客户端
    try:
        client = VideoAPIClient()
    except ValueError as e:
        with print_lock:
            print(f"❌ [线程 {threading.current_thread().name}] API客户端初始化失败: {e}")
        return None
    
    with print_lock:
        print(f"\n[测试 {test_num}/{num_tests}] 使用 {config['name']} (线程: {threading.current_thread().name})")
        print(f"图片: {config['image']}")
        print(f"提示词: {config['prompt']}")
    
    # 记录开始时间
    start_time = time.time()
    request_time = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    
    result = {
        "测试编号": test_num,
        "图片": config['name'],
        "提示词": config['prompt'],
        "请求时间": request_time,
        "是否成功": False,
        "耗时(秒)": 0,
        "生成耗时(秒)": 0,
        "错误信息": "",
        "线程": threading.current_thread().name,
        "视频路径": ""
    }
    
    try:
        # 创建视频任务
        with print_lock:
            print(f"[测试 {test_num}] 正在创建视频任务...")
        
        video_result = client.create_video(
            model="veo3.1",
            prompt=config['prompt'],
            seconds="8",
            input_reference=config['image'],
            size="16x9",
            watermark="false"
        )
        
        task_id = video_result.get('id')
        
        # 计算创建任务耗时
        create_end_time = time.time()
        create_elapsed_time = round(create_end_time - start_time, 2)
        
        with print_lock:
            print(f"✅ [测试 {test_num}] 任务创建成功: {task_id}")
            print(f"⏱️  [测试 {test_num}] 创建耗时: {create_elapsed_time} 秒")
            print(f"[测试 {test_num}] 开始等待视频生成并下载...")
        
        # 下载视频（会自动等待生成完成，最多等待1200秒）
        video_path = client.download_video(
            video_id=task_id,
            output_dir="temp",
            filename=f"{config['name']}_{test_num}",
            wait_for_completion=True,
            check_interval=5,
            timeout=1200  # 20分钟超时
        )
        
        # 计算总耗时（包括生成和下载）
        end_time = time.time()
        total_elapsed_time = round(end_time - start_time, 2)
        generation_time = round(end_time - create_end_time, 2)
        
        result["是否成功"] = True
        result["耗时(秒)"] = total_elapsed_time
        result["生成耗时(秒)"] = generation_time
        result["任务ID"] = task_id
        result["视频路径"] = video_path
        
        with print_lock:
            print(f"✅ [测试 {test_num}] 视频下载完成: {video_path}")
            print(f"⏱️  [测试 {test_num}] 总耗时: {total_elapsed_time} 秒 (生成: {generation_time} 秒)")
        
    except FileNotFoundError as e:
        end_time = time.time()
        elapsed_time = round(end_time - start_time, 2)
        result["耗时(秒)"] = elapsed_time
        result["错误信息"] = f"文件不存在: {str(e)}"
        
        with print_lock:
            print(f"❌ [测试 {test_num}] 文件错误: {e}")
    
    except TimeoutError as e:
        end_time = time.time()
        elapsed_time = round(end_time - start_time, 2)
        result["耗时(秒)"] = elapsed_time
        result["错误信息"] = f"超时失败(>1200秒): {str(e)}"
        
        with print_lock:
            print(f"❌ [测试 {test_num}] 超时失败: {e}")
        
    except Exception as e:
        end_time = time.time()
        elapsed_time = round(end_time - start_time, 2)
        result["耗时(秒)"] = elapsed_time
        
        # 尝试提取API响应的详细错误信息
        error_msg = str(e)
        if "响应内容:" in error_msg:
            # 提取响应内容部分
            result["错误信息"] = error_msg.split("响应内容: ", 1)[1]
        else:
            result["错误信息"] = error_msg
        
        with print_lock:
            print(f"❌ [测试 {test_num}] 请求失败: {result['错误信息']}")
    
    finally:
        # 关闭客户端
        client.close()
    
    with print_lock:
        print(f"[测试 {test_num}] 完成")
        print("-" * 80)
    
    # 实时更新Excel
    if excel_filename and result is not None:
        update_excel_realtime(result, excel_filename)
    
    return result


def test_video_generation(num_tests=4, max_workers=2):
    """
    使用线程池并发测试视频生成API性能（含视频下载）
    
    Args:         
        num_tests: 测试次数，默认4次
        max_workers: 最大线程数，默认2（因为需要等待视频生成）
    """
    # 测试配置
    test_configs = [
        {
            "image": "data/test1.png",
            "prompt": "跟随镜头：小猫撒娇卖萌",
            "name": "test1"
        },
        {
            "image": "data/test2.jpg",
            "prompt": "跟随镜头：男子被击飞摔落到地上，在地上翻滚2周",
            "name": "test2"
        }
    ]
    
    print(f"开始执行 {num_tests} 次视频生成测试 (使用 {max_workers} 个线程并发)...\n")
    print("=" * 80)
    
    # 创建Excel文件（先创建空表，后续实时更新）
    timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
    excel_filename = f"excel/video_api_test_report_{timestamp}.xlsx"
    create_initial_excel(excel_filename)
    print(f"📊 已创建Excel报告文件: {excel_filename}")
    print(f"⏱️  将实时更新测试结果...\n")
    
    # 准备所有测试任务
    test_tasks = []
    for i in range(num_tests):
        config = test_configs[i % 2]
        test_num = i + 1
        test_tasks.append((test_num, config, num_tests, excel_filename))
    
    # 使用线程池执行测试
    results = []
    overall_start_time = time.time()
    
    with ThreadPoolExecutor(max_workers=max_workers) as executor:
        # 提交所有任务
        future_to_test = {
            executor.submit(execute_single_test, test_num, config, num_tests, excel_filename): test_num
            for test_num, config, num_tests, excel_filename in test_tasks
        }
        
        # 收集结果
        for future in as_completed(future_to_test):
            test_num = future_to_test[future]
            try:
                result = future.result()
                if result is not None:
                    results.append(result)
            except Exception as e:
                with print_lock:
                    print(f"❌ [测试 {test_num}] 线程执行异常: {e}")
    
    overall_elapsed_time = round(time.time() - overall_start_time, 2)
    
    # 按测试编号排序结果
    results.sort(key=lambda x: x["测试编号"])
    
    # 更新Excel报告的统计信息
    print("\n" + "=" * 80)
    print(f"所有测试完成! 总耗时: {overall_elapsed_time} 秒")
    print("正在更新Excel统计信息...")
    update_excel_statistics(excel_filename, results, overall_elapsed_time)
    
    # 打印统计信息
    print_statistics(results, overall_elapsed_time)


def create_initial_excel(excel_filename):
    """
    创建初始的Excel文件（只有表头）
    
    Args:
        excel_filename: Excel文件名
    """
    wb = Workbook()
    ws = wb.active
    ws.title = "测试结果"
    
    # 设置表头
    headers = ["测试编号", "图片", "提示词", "请求时间", "是否成功", "总耗时(秒)", "生成耗时(秒)", "线程", "任务ID", "视频路径", "错误信息"]
    ws.append(headers)
    
    # 设置表头样式
    header_font = Font(bold=True, color="FFFFFF", size=12)
    header_fill = PatternFill(start_color="4472C4", end_color="4472C4", fill_type="solid")
    header_alignment = Alignment(horizontal="center", vertical="center")
    
    for cell in ws[1]:
        cell.font = header_font
        cell.fill = header_fill
        cell.alignment = header_alignment
    
    # 调整列宽
    column_widths = {
        'A': 10,  # 测试编号
        'B': 10,  # 图片
        'C': 40,  # 提示词
        'D': 20,  # 请求时间
        'E': 10,  # 是否成功
        'F': 12,  # 总耗时
        'G': 12,  # 生成耗时
        'H': 20,  # 线程
        'I': 30,  # 任务ID
        'J': 40,  # 视频路径
        'K': 40   # 错误信息
    }
    
    for col, width in column_widths.items():
        ws.column_dimensions[col].width = width
    
    # 保存文件
    wb.save(excel_filename)
    wb.close()


def update_excel_statistics(excel_filename, results, overall_elapsed_time):
    """
    更新Excel文件的统计信息部分
    
    Args:
        excel_filename: Excel文件名
        results: 测试结果列表
        overall_elapsed_time: 总体耗时（秒）
    """
    from openpyxl import load_workbook
    
    with excel_lock:
        try:
            wb = load_workbook(excel_filename)
            ws = wb.active
            
            # 计算统计信息
            total_tests = len(results)
            successful_tests = sum(1 for r in results if r["是否成功"])
            failed_tests = total_tests - successful_tests
            success_rate = (successful_tests / total_tests * 100) if total_tests > 0 else 0
            
            successful_times = [r["耗时(秒)"] for r in results if r["是否成功"]]
            avg_time = sum(successful_times) / len(successful_times) if successful_times else 0
            
            generation_times = [r.get("生成耗时(秒)", 0) for r in results if r["是否成功"] and r.get("生成耗时(秒)", 0) > 0]
            avg_generation_time = sum(generation_times) / len(generation_times) if generation_times else 0
            
            # 在底部添加统计行
            ws.append([])
            ws.append(["统计信息"])
            ws.append(["总测试次数", total_tests])
            ws.append(["成功次数", successful_tests])
            ws.append(["失败次数", failed_tests])
            ws.append(["成功率", f"{success_rate:.2f}%"])
            ws.append(["平均总耗时(仅成功)", f"{avg_time:.2f} 秒"])
            ws.append(["平均生成耗时(仅成功)", f"{avg_generation_time:.2f} 秒"])
            ws.append(["总体耗时(并发)", f"{overall_elapsed_time:.2f} 秒"])
            
            # 设置统计信息样式
            # 找到统计信息的起始行（数据行数 + 空行 + 标题行）
            stat_start_row = ws.max_row - 7
            stat_font = Font(bold=True, size=11)
            stat_fill = PatternFill(start_color="FFF2CC", end_color="FFF2CC", fill_type="solid")
            
            for row_idx in range(stat_start_row, stat_start_row + 8):
                for col_idx in range(1, 3):
                    cell = ws.cell(row_idx, col_idx)
                    cell.font = stat_font
                    cell.fill = stat_fill
                    cell.alignment = Alignment(horizontal="left", vertical="center")
            
            # 保存文件
            wb.save(excel_filename)
            wb.close()
            
            print(f"✅ Excel报告已更新: {excel_filename}")
            
        except Exception as e:
            print(f"⚠️  [警告] 更新Excel统计信息失败: {e}")


def generate_excel_report(results, overall_elapsed_time=0):
    """
    生成Excel测试报告
    
    Args:
        results: 测试结果列表
        overall_elapsed_time: 总体耗时（秒）
    """
    # 创建工作簿
    wb = Workbook()
    ws = wb.active
    ws.title = "测试结果"
    
    # 设置表头
    headers = ["测试编号", "图片", "提示词", "请求时间", "是否成功", "总耗时(秒)", "生成耗时(秒)", "线程", "任务ID", "视频路径", "错误信息"]
    ws.append(headers)
    
    # 设置表头样式
    header_font = Font(bold=True, color="FFFFFF", size=12)
    header_fill = PatternFill(start_color="4472C4", end_color="4472C4", fill_type="solid")
    header_alignment = Alignment(horizontal="center", vertical="center")
    
    for cell in ws[1]:
        cell.font = header_font
        cell.fill = header_fill
        cell.alignment = header_alignment
    
    # 填充数据
    for result in results:
        row = [
            result["测试编号"],
            result["图片"],
            result["提示词"],
            result["请求时间"],
            "成功" if result["是否成功"] else "失败",
            result["耗时(秒)"],
            result.get("生成耗时(秒)", 0),
            result.get("线程", ""),
            result.get("任务ID", ""),
            result.get("视频路径", ""),
            result["错误信息"]
        ]
        ws.append(row)
    
    # 设置数据行样式
    success_fill = PatternFill(start_color="C6EFCE", end_color="C6EFCE", fill_type="solid")
    fail_fill = PatternFill(start_color="FFC7CE", end_color="FFC7CE", fill_type="solid")
    
    for row_idx in range(2, len(results) + 2):
        # 根据成功/失败设置行颜色（第5列是"是否成功"）
        is_success = ws.cell(row_idx, 5).value == "成功"
        fill = success_fill if is_success else fail_fill
        
        for col_idx in range(1, len(headers) + 1):
            cell = ws.cell(row_idx, col_idx)
            cell.fill = fill
            cell.alignment = Alignment(horizontal="left", vertical="center", wrap_text=True)
    
    # 调整列宽
    column_widths = {
        'A': 10,  # 测试编号
        'B': 10,  # 图片
        'C': 40,  # 提示词
        'D': 20,  # 请求时间
        'E': 10,  # 是否成功
        'F': 12,  # 总耗时
        'G': 12,  # 生成耗时
        'H': 20,  # 线程
        'I': 30,  # 任务ID
        'J': 40,  # 视频路径
        'K': 40   # 错误信息
    }
    
    for col, width in column_widths.items():
        ws.column_dimensions[col].width = width
    
    # 添加统计信息
    total_tests = len(results)
    successful_tests = sum(1 for r in results if r["是否成功"])
    failed_tests = total_tests - successful_tests
    success_rate = (successful_tests / total_tests * 100) if total_tests > 0 else 0
    
    successful_times = [r["耗时(秒)"] for r in results if r["是否成功"]]
    avg_time = sum(successful_times) / len(successful_times) if successful_times else 0
    
    generation_times = [r.get("生成耗时(秒)", 0) for r in results if r["是否成功"] and r.get("生成耗时(秒)", 0) > 0]
    avg_generation_time = sum(generation_times) / len(generation_times) if generation_times else 0
    
    # 在底部添加统计行
    ws.append([])
    ws.append(["统计信息"])
    ws.append(["总测试次数", total_tests])
    ws.append(["成功次数", successful_tests])
    ws.append(["失败次数", failed_tests])
    ws.append(["成功率", f"{success_rate:.2f}%"])
    ws.append(["平均总耗时(仅成功)", f"{avg_time:.2f} 秒"])
    ws.append(["平均生成耗时(仅成功)", f"{avg_generation_time:.2f} 秒"])
    ws.append(["总体耗时(并发)", f"{overall_elapsed_time:.2f} 秒"])
    
    # 设置统计信息样式
    stat_start_row = len(results) + 3
    stat_font = Font(bold=True, size=11)
    stat_fill = PatternFill(start_color="FFF2CC", end_color="FFF2CC", fill_type="solid")
    
    for row_idx in range(stat_start_row, stat_start_row + 8):
        for col_idx in range(1, 3):
            cell = ws.cell(row_idx, col_idx)
            cell.font = stat_font
            cell.fill = stat_fill
            cell.alignment = Alignment(horizontal="left", vertical="center")
    
    # 保存文件
    timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
    filename = f"excel/video_api_test_report_{timestamp}.xlsx"
    wb.save(filename)
    
    print(f"✅ Excel报告已生成: {filename}")


def print_statistics(results, overall_elapsed_time=0):
    """
    打印测试统计信息
    
    Args:
        results: 测试结果列表
        overall_elapsed_time: 总体耗时（秒）
    """
    total_tests = len(results)
    successful_tests = sum(1 for r in results if r["是否成功"])
    failed_tests = total_tests - successful_tests
    success_rate = (successful_tests / total_tests * 100) if total_tests > 0 else 0
    
    successful_times = [r["耗时(秒)"] for r in results if r["是否成功"]]
    avg_time = sum(successful_times) / len(successful_times) if successful_times else 0
    min_time = min(successful_times) if successful_times else 0
    max_time = max(successful_times) if successful_times else 0
    
    generation_times = [r.get("生成耗时(秒)", 0) for r in results if r["是否成功"] and r.get("生成耗时(秒)", 0) > 0]
    avg_generation_time = sum(generation_times) / len(generation_times) if generation_times else 0
    min_generation_time = min(generation_times) if generation_times else 0
    max_generation_time = max(generation_times) if generation_times else 0
    
    print("\n" + "=" * 80)
    print("📊 测试统计报告")
    print("=" * 80)
    print(f"总测试次数: {total_tests}")
    print(f"成功次数: {successful_tests} ✅")
    print(f"失败次数: {failed_tests} ❌")
    print(f"成功率: {success_rate:.2f}%")
    print("-" * 80)
    print(f"平均总耗时(仅成功): {avg_time:.2f} 秒")
    if successful_times:
        print(f"最短总耗时: {min_time:.2f} 秒")
        print(f"最长总耗时: {max_time:.2f} 秒")
    print("-" * 80)
    print(f"平均生成耗时(仅成功): {avg_generation_time:.2f} 秒")
    if generation_times:
        print(f"最短生成耗时: {min_generation_time:.2f} 秒")
        print(f"最长生成耗时: {max_generation_time:.2f} 秒")
    print("-" * 80)
    print(f"总体耗时(并发执行): {overall_elapsed_time:.2f} 秒")
    if overall_elapsed_time > 0 and total_tests > 0:
        throughput = total_tests / overall_elapsed_time
        print(f"吞吐量: {throughput:.2f} 请求/秒")
    print("=" * 80)


if __name__ == "__main__":
    # 运行4次测试，使用2个线程并发（因为需要等待视频生成，时间较长）
    # 如果只想快速测试创建任务，可以增加 num_tests 和 max_workers
    test_video_generation(num_tests=20, max_workers=10)
