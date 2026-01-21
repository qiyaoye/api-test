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
                result["提示词"],
                result["请求时间"],
                "成功" if result["是否成功"] else "失败",
                result["耗时(秒)"],
                result.get("线程", ""),
                result.get("图片路径", ""),
                result["错误信息"]
            ]
            ws.append(row)
            
            # 设置新添加行的样式
            row_idx = ws.max_row
            is_success = result["是否成功"]
            success_fill = PatternFill(start_color="C6EFCE", end_color="C6EFCE", fill_type="solid")
            fail_fill = PatternFill(start_color="FFC7CE", end_color="FFC7CE", fill_type="solid")
            fill = success_fill if is_success else fail_fill
            
            for col_idx in range(1, 9):  # 8列
                cell = ws.cell(row_idx, col_idx)
                cell.fill = fill
                cell.alignment = Alignment(horizontal="left", vertical="center", wrap_text=True)
            
            # 保存文件
            wb.save(excel_filename)
            wb.close()
            
        except Exception as e:
            with print_lock:
                print(f"⚠️  [警告] 实时更新Excel失败: {e}")


def execute_single_test(test_num, prompt, num_tests, excel_filename=None):
    """
    执行单次图片生成测试
    
    Args:
        test_num: 测试编号
        prompt: 提示词
        num_tests: 总测试次数
        excel_filename: Excel文件名
        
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
        print(f"\n[测试 {test_num}/{num_tests}] (线程: {threading.current_thread().name})")
        print(f"提示词: {prompt}")
    
    # 记录开始时间
    start_time = time.time()
    request_time = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    
    result = {
        "测试编号": test_num,
        "提示词": prompt,
        "请求时间": request_time,
        "是否成功": False,
        "耗时(秒)": 0,
        "错误信息": "",
        "线程": threading.current_thread().name,
        "图片路径": ""
    }
    
    try:
        # 生成图片
        with print_lock:
            print(f"[测试 {test_num}] 正在生成图片...")
        
        image_result = client.create_image(
            prompt=prompt,
            model="gemini-3-pro-image-preview"
        )
        
        # 保存图片
        saved_images = client.save_image_from_response(
            response_data=image_result,
            output_dir="temp",
            filename=f"test_{test_num}"
        )
        
        # 计算耗时
        end_time = time.time()
        elapsed_time = round(end_time - start_time, 2)
        
        result["是否成功"] = True
        result["耗时(秒)"] = elapsed_time
        result["图片路径"] = ", ".join(saved_images)
        
        with print_lock:
            print(f"✅ [测试 {test_num}] 图片生成成功: {saved_images}")
            print(f"⏱️  [测试 {test_num}] 耗时: {elapsed_time} 秒")
        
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


def test_image_generation(num_tests=10, max_workers=5):
    """
    使用线程池并发测试图片生成API性能
    
    Args:         
        num_tests: 测试次数，默认10次
        max_workers: 最大线程数，默认5
    """
    # 测试提示词列表
    test_prompts = [
        "一只戴着礼帽、长着翅膀的3D渲染小猪在充满绿色植物的快乐未来科幻城市上空飞翔",
        "一只可爱的小猫在阳光明媚的花园里追逐蝴蝶",
        "未来科幻城市的夜景，霓虹灯闪烁，飞行汽车在空中穿梭",
        "一座漂浮在云端的魔法城堡，周围有彩虹和飞鸟",
        "深海中发光的水母群，色彩斑斓，神秘美丽",
        "秋天的森林，金黄色的树叶飘落，阳光透过树林洒下",
        "宇宙中的星云，色彩绚丽，星星点点",
        "日式庭院，樱花盛开，小桥流水，宁静祥和",
        "赛博朋克风格的街道，霓虹招牌，雨后的倒影",
        "童话般的蘑菇屋，周围有精灵和小动物"
    ]
    
    print(f"开始执行 {num_tests} 次图片生成测试 (使用 {max_workers} 个线程并发)...\n")
    print("=" * 80)
    
    # 创建Excel文件（先创建空表，后续实时更新）
    timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
    excel_filename = f"excel/image_api_test_report_{timestamp}.xlsx"
    create_initial_excel(excel_filename)
    print(f"📊 已创建Excel报告文件: {excel_filename}")
    print(f"⏱️  将实时更新测试结果...\n")
    
    # 准备所有测试任务
    test_tasks = []
    for i in range(num_tests):
        prompt = test_prompts[i % len(test_prompts)]
        test_num = i + 1
        test_tasks.append((test_num, prompt, num_tests, excel_filename))
    
    # 使用线程池执行测试
    results = []
    overall_start_time = time.time()
    
    with ThreadPoolExecutor(max_workers=max_workers) as executor:
        # 提交所有任务
        future_to_test = {
            executor.submit(execute_single_test, test_num, prompt, num_tests, excel_filename): test_num
            for test_num, prompt, num_tests, excel_filename in test_tasks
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
    headers = ["测试编号", "提示词", "请求时间", "是否成功", "耗时(秒)", "线程", "图片路径", "错误信息"]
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
        'B': 60,  # 提示词
        'C': 20,  # 请求时间
        'D': 10,  # 是否成功
        'E': 12,  # 耗时
        'F': 20,  # 线程
        'G': 50,  # 图片路径
        'H': 40   # 错误信息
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
            
            # 在底部添加统计行
            ws.append([])
            ws.append(["统计信息"])
            ws.append(["总测试次数", total_tests])
            ws.append(["成功次数", successful_tests])
            ws.append(["失败次数", failed_tests])
            ws.append(["成功率", f"{success_rate:.2f}%"])
            ws.append(["平均耗时(仅成功)", f"{avg_time:.2f} 秒"])
            ws.append(["总体耗时(并发)", f"{overall_elapsed_time:.2f} 秒"])
            
            # 设置统计信息样式
            stat_start_row = ws.max_row - 6
            stat_font = Font(bold=True, size=11)
            stat_fill = PatternFill(start_color="FFF2CC", end_color="FFF2CC", fill_type="solid")
            
            for row_idx in range(stat_start_row, stat_start_row + 7):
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
    
    print("\n" + "=" * 80)
    print("📊 测试统计报告")
    print("=" * 80)
    print(f"总测试次数: {total_tests}")
    print(f"成功次数: {successful_tests} ✅")
    print(f"失败次数: {failed_tests} ❌")
    print(f"成功率: {success_rate:.2f}%")
    print("-" * 80)
    print(f"平均耗时(仅成功): {avg_time:.2f} 秒")
    if successful_times:
        print(f"最短耗时: {min_time:.2f} 秒")
        print(f"最长耗时: {max_time:.2f} 秒")
    print("-" * 80)
    print(f"总体耗时(并发执行): {overall_elapsed_time:.2f} 秒")
    if overall_elapsed_time > 0 and total_tests > 0:
        throughput = total_tests / overall_elapsed_time
        print(f"吞吐量: {throughput:.2f} 请求/秒")
    print("=" * 80)


if __name__ == "__main__":
    # 运行10次测试，使用5个线程并发
    test_image_generation(num_tests=20, max_workers=10)
