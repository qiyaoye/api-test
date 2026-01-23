import sys
from pathlib import Path

# 添加项目根目录到 Python 路径
project_root = Path(__file__).parent.parent
sys.path.insert(0, str(project_root))

from app.tts_api import TTSAPIClient
import time
from datetime import datetime
from openpyxl import Workbook
from openpyxl.styles import Font, PatternFill, Alignment
from concurrent.futures import ThreadPoolExecutor, as_completed
import threading
import random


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
                result["文本内容"][:50] + "..." if len(result["文本内容"]) > 50 else result["文本内容"],
                result["情感控制方式"],
                result["语速"],
                result["音量"],
                result["请求时间"],
                result.get("结束时间", ""),
                "成功" if result["是否成功"] else "失败",
                result["耗时(秒)"],
                result.get("线程", ""),
                result.get("输出路径", ""),
                result["错误信息"]
            ]
            ws.append(row)
            
            # 设置新添加行的样式
            row_idx = ws.max_row
            is_success = result["是否成功"]
            success_fill = PatternFill(start_color="C6EFCE", end_color="C6EFCE", fill_type="solid")
            fail_fill = PatternFill(start_color="FFC7CE", end_color="FFC7CE", fill_type="solid")
            fill = success_fill if is_success else fail_fill
            
            for col_idx in range(1, 13):  # 12列
                cell = ws.cell(row_idx, col_idx)
                cell.fill = fill
                cell.alignment = Alignment(horizontal="left", vertical="center", wrap_text=True)
            
            # 保存工作簿
            wb.save(excel_filename)
        except Exception as e:
            with print_lock:
                print(f"⚠️  更新Excel失败: {str(e)}")


def test_tts(client, test_config, test_num, excel_filename=None, timeout=60):
    """
    测试TTS功能
    
    Args:
        client: TTSAPIClient实例
        test_config: 测试配置字典
        test_num: 测试编号
        excel_filename: Excel文件名（可选）
        timeout: 超时时间（秒），默认60秒
    
    Returns:
        测试结果字典
    """
    thread_name = threading.current_thread().name
    
    # 情感控制方式映射
    emo_method_map = {
        0: "参考音频情感",
        1: "情感音频",
        2: "情感向量",
        3: "情感文本"
    }
    
    result = {
        "测试编号": test_num,
        "文本内容": test_config["text"],
        "情感控制方式": emo_method_map.get(test_config.get("emo_control_method", 0), "未知"),
        "语速": test_config.get("duration_scale", 1.72),
        "音量": test_config.get("volume_scale", 1.0),
        "请求时间": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
        "结束时间": "",
        "是否成功": False,
        "耗时(秒)": 0,
        "线程": thread_name,
        "输出路径": "",
        "错误信息": ""
    }
    
    with print_lock:
        print(f"\n[{thread_name}] 测试 #{test_num}: 开始TTS测试")
        print(f"文本: {test_config['text'][:50]}..." if len(test_config['text']) > 50 else f"文本: {test_config['text']}")
        print(f"情感控制: {result['情感控制方式']}")
    
    start_time = time.time()
    
    try:
        # 使用线程池执行超时控制
        with ThreadPoolExecutor(max_workers=1) as executor:
            future = executor.submit(
                client.text_to_speech,
                text=test_config["text"],
                spk_audio=test_config["spk_audio"],
                emo_control_method=test_config.get("emo_control_method", 0),
                emo_audio=test_config.get("emo_audio"),
                emo_vec=test_config.get("emo_vec"),
                emo_text=test_config.get("emo_text"),
                emo_weight=test_config.get("emo_weight", 1.0),
                duration_scale=test_config.get("duration_scale", 1.72),
                volume_scale=test_config.get("volume_scale", 1.0),
                max_text_tokens_per_sentence=test_config.get("max_text_tokens_per_sentence", 120),
                output_path=test_config.get("output_path")
            )
            
            try:
                # 等待结果，设置超时
                audio_data = future.result(timeout=timeout)
            except TimeoutError:
                raise TimeoutError(f"请求超时（{timeout}秒）")
        
        end_time = time.time()
        elapsed_time = end_time - start_time
        
        result["是否成功"] = True
        result["结束时间"] = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
        result["耗时(秒)"] = round(elapsed_time, 2)
        result["输出路径"] = test_config.get("output_path", "")
        
        # 获取音频文件大小
        if test_config.get("output_path"):
            try:
                audio_size = Path(test_config["output_path"]).stat().st_size / 1024  # KB
                result["输出路径"] += f" ({audio_size:.1f}KB)"
            except:
                pass
        
        with print_lock:
            print(f"[{thread_name}] 测试 #{test_num}: 成功 ✓ (耗时: {elapsed_time:.2f}秒)")
            if test_config.get("output_path"):
                print(f"音频已保存: {test_config['output_path']}")
        
    except Exception as e:
        end_time = time.time()
        elapsed_time = end_time - start_time
        result["结束时间"] = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
        result["耗时(秒)"] = round(elapsed_time, 2)
        result["错误信息"] = str(e)
        
        with print_lock:
            print(f"[{thread_name}] 测试 #{test_num}: 失败 ✗")
            print(f"错误: {str(e)}")
    
    # 实时更新Excel
    if excel_filename:
        update_excel_realtime(result, excel_filename)
    
    return result


def run_tts_test(num_requests=20, max_workers=20, timeout=60, output_dir="temp/tts", 
                 request_interval_range=(0.1, 0.5)):
    """
    运行TTS性能测试
    
    Args:
        num_requests: 请求数量，默认20
        max_workers: 最大并发数，默认20
        timeout: 超时时间（秒），默认60秒
        output_dir: 输出目录
        request_interval_range: 请求间隔范围（秒），默认(0.1, 0.5)
    
    Returns:
        测试结果字典，包含统计信息
    """
    print("\n" + "=" * 80)
    print(f"TTS API 性能测试")
    print("=" * 80)
    print(f"请求数量: {num_requests}")
    print(f"并发数: {max_workers}")
    print(f"超时时间: {timeout}秒")
    print(f"开始时间: {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}")
    
    # 创建输出目录
    output_path = Path(output_dir)
    output_path.mkdir(parents=True, exist_ok=True)
    
    # 创建Excel文件
    timestamp = datetime.now().strftime("%Y%m%d%H%M%S")
    excel_filename = f"excel/tts_test_{max_workers}_{timestamp}.xlsx"
    
    # 创建工作簿和工作表
    wb = Workbook()
    ws = wb.active
    ws.title = "测试结果"
    
    # 设置表头
    headers = ["测试编号", "文本内容", "情感控制方式", "语速", "音量", 
               "请求时间", "结束时间", "是否成功", "耗时(秒)", "线程", "输出路径", "错误信息"]
    ws.append(headers)
    
    # 设置表头样式
    header_fill = PatternFill(start_color="4472C4", end_color="4472C4", fill_type="solid")
    header_font = Font(bold=True, color="FFFFFF")
    
    for cell in ws[1]:
        cell.fill = header_fill
        cell.font = header_font
        cell.alignment = Alignment(horizontal="center", vertical="center")
    
    # 设置列宽
    ws.column_dimensions['A'].width = 10
    ws.column_dimensions['B'].width = 40
    ws.column_dimensions['C'].width = 15
    ws.column_dimensions['D'].width = 10
    ws.column_dimensions['E'].width = 10
    ws.column_dimensions['F'].width = 20
    ws.column_dimensions['G'].width = 20
    ws.column_dimensions['H'].width = 10
    ws.column_dimensions['I'].width = 12
    ws.column_dimensions['J'].width = 20
    ws.column_dimensions['K'].width = 40
    ws.column_dimensions['L'].width = 50
    
    wb.save(excel_filename)
    print(f"Excel报告: {excel_filename}")
    print("=" * 80)
    
    # 创建客户端
    try:
        client = TTSAPIClient()
    except ValueError as e:
        print(f"初始化客户端失败: {e}")
        return None
    
    # 准备测试文本（多样化的测试场景）
    test_texts = [
        "你好，这是一段基础的测试文本。",
        "今天天气真好啊！阳光明媚，适合出去散步。",
        "这是一个较长的测试文本，用于测试TTS系统对长文本的处理能力。我们需要确保系统能够流畅地合成较长的句子，并且保持音质清晰。",
        "欢迎使用语音合成服务！",
        "人工智能技术正在改变我们的生活。",
        "请问有什么可以帮助您的吗？",
        "这真是太棒了！我非常喜欢这个功能。",
        "很抱歉，我无法理解您的意思。",
        "谢谢您的耐心等待。",
        "祝您有美好的一天！",
        "中文语音合成技术已经非常成熟了。",
        "让我们一起探索语音技术的未来。",
        "这段文字包含了一些专业术语，比如深度学习、神经网络、自然语言处理等。",
        "数字测试：一二三四五六七八九十，1234567890。",
        "标点符号测试：你好！你好？你好……你好——你好。",
    ]
    
    # 情感向量预设
    emotion_vectors = {
        "happy": [0.8, 0, 0, 0, 0, 0, 0, 0.3],      # 高兴
        "sad": [0, 0, 0.8, 0, 0, 0.5, 0, 0],        # 悲伤
        "angry": [0, 0.8, 0, 0, 0.3, 0, 0, 0],      # 愤怒
        "neutral": [0, 0, 0, 0, 0, 0, 0, 1.0],      # 平静
        "excited": [0.5, 0, 0, 0, 0, 0, 0.8, 0.2],  # 兴奋
    }
    
    # 生成测试配置
    test_configs = []
    for i in range(num_requests):
        # 循环使用测试文本
        text = test_texts[i % len(test_texts)]
        
        # 生成文件名
        timestamp_str = datetime.now().strftime("%Y%m%d%H%M%S")
        microsecond = datetime.now().microsecond
        filename = f"tts_{timestamp_str}_{microsecond:06d}_{i+1}.wav"
        output_file = output_path / filename
        
        # 随机选择配置
        configs = [
            # 基础配置（40%）
            {
                "text": text,
                "spk_audio": "data/voice.mp3",
                "emo_control_method": 0,
                "duration_scale": 1.72,
                "volume_scale": 1.0,
                "output_path": str(output_file)
            },
            # 快速语速（20%）
            {
                "text": text,
                "spk_audio": "data/voice.mp3",
                "emo_control_method": 0,
                "duration_scale": 1.2,
                "volume_scale": 1.0,
                "output_path": str(output_file)
            },
            # 慢速语速（20%）
            {
                "text": text,
                "spk_audio": "data/voice.mp3",
                "emo_control_method": 0,
                "duration_scale": 2.0,
                "volume_scale": 1.0,
                "output_path": str(output_file)
            },
            # 情感向量-高兴（10%）
            {
                "text": text,
                "spk_audio": "data/voice.mp3",
                "emo_control_method": 2,
                "emo_vec": emotion_vectors["happy"],
                "duration_scale": 1.72,
                "volume_scale": 1.0,
                "output_path": str(output_file)
            },
            # 情感向量-平静（10%）
            {
                "text": text,
                "spk_audio": "data/voice.mp3",
                "emo_control_method": 2,
                "emo_vec": emotion_vectors["neutral"],
                "duration_scale": 1.72,
                "volume_scale": 1.0,
                "output_path": str(output_file)
            }
        ]
        
        # 根据权重选择配置
        weights = [0.4, 0.2, 0.2, 0.1, 0.1]
        config = random.choices(configs, weights=weights)[0]
        test_configs.append(config)
    
    # 记录开始时间
    test_start_time = time.time()
    
    # 使用线程池执行测试
    results = []
    with ThreadPoolExecutor(max_workers=max_workers) as executor:
        futures = []
        
        with print_lock:
            print(f"\n开始提交请求，间隔范围: {request_interval_range[0]}-{request_interval_range[1]}秒")
        
        for i, config in enumerate(test_configs, 1):
            # 提交任务
            future = executor.submit(test_tts, client, config, i, excel_filename, timeout)
            futures.append(future)
            
            # 如果不是最后一个请求，添加随机延迟
            if i < len(test_configs):
                interval = random.uniform(request_interval_range[0], request_interval_range[1])
                time.sleep(interval)
        
        with print_lock:
            print(f"\n所有 {num_requests} 个请求已提交，等待执行完成...")
        
        # 等待所有任务完成
        for future in as_completed(futures):
            try:
                result = future.result()
                results.append(result)
            except Exception as e:
                with print_lock:
                    print(f"任务执行异常: {str(e)}")
    
    # 记录结束时间
    test_end_time = time.time()
    total_execution_time = test_end_time - test_start_time
    
    # 计算统计信息
    total = len(results)
    success = sum(1 for r in results if r["是否成功"])
    failed = total - success
    success_rate = (success / total * 100) if total > 0 else 0
    
    # 计算成功请求的耗时统计
    success_times = [r["耗时(秒)"] for r in results if r["是否成功"]]
    avg_time = sum(success_times) / len(success_times) if success_times else 0
    min_time = min(success_times) if success_times else 0
    max_time = max(success_times) if success_times else 0
    
    # 在Excel中添加统计汇总表
    try:
        from openpyxl import load_workbook
        wb = load_workbook(excel_filename)
        
        # 创建统计汇总工作表
        summary_ws = wb.create_sheet("统计汇总", 0)  # 插入到第一个位置
        
        # 设置标题
        summary_ws['A1'] = "TTS测试统计汇总"
        summary_ws['A1'].font = Font(bold=True, size=14, color="FFFFFF")
        summary_ws['A1'].fill = PatternFill(start_color="4472C4", end_color="4472C4", fill_type="solid")
        summary_ws['A1'].alignment = Alignment(horizontal="center", vertical="center")
        summary_ws.merge_cells('A1:B1')
        
        # 添加统计数据
        summary_data = [
            ["", ""],  # 空行
            ["测试类型", "文字转语音（TTS）"],
            ["参考音频", "data/voice.mp3"],
            ["", ""],  # 空行
            ["总请求数", total],
            ["成功请求数", success],
            ["失败请求数", failed],
            ["成功率", f"{success_rate:.1f}%"],
            ["", ""],  # 空行
            ["总执行时间", f"{total_execution_time:.2f}秒"],
            ["平均响应时间", f"{avg_time:.2f}秒" if success_times else "N/A"],
            ["最快响应时间", f"{min_time:.2f}秒" if success_times else "N/A"],
            ["最慢响应时间", f"{max_time:.2f}秒" if success_times else "N/A"],
            ["", ""],  # 空行
            ["并发数", max_workers],
            ["请求间隔", f"{request_interval_range[0]}-{request_interval_range[1]}秒（随机）"],
            ["超时时间", f"{timeout}秒"],
            ["音频保存目录", str(output_path)],
        ]
        
        for row_idx, (label, value) in enumerate(summary_data, start=2):
            summary_ws[f'A{row_idx}'] = label
            summary_ws[f'B{row_idx}'] = value
            
            # 设置标签列样式
            if label and label != "":
                summary_ws[f'A{row_idx}'].font = Font(bold=True)
                summary_ws[f'A{row_idx}'].fill = PatternFill(start_color="E7E6E6", end_color="E7E6E6", fill_type="solid")
            
            # 设置对齐方式
            summary_ws[f'A{row_idx}'].alignment = Alignment(horizontal="left", vertical="center")
            summary_ws[f'B{row_idx}'].alignment = Alignment(horizontal="left", vertical="center")
        
        # 设置列宽
        summary_ws.column_dimensions['A'].width = 20
        summary_ws.column_dimensions['B'].width = 50
        
        # 保存工作簿
        wb.save(excel_filename)
        print(f"\n已在Excel中添加统计汇总表")
    except Exception as e:
        print(f"\n添加统计汇总表失败: {str(e)}")
    
    # 关闭客户端
    client.close()
    
    # 打印测试总结
    print("\n" + "=" * 80)
    print(f"TTS测试总结")
    print("=" * 80)
    print(f"总请求数: {total}")
    print(f"成功: {success} ({success_rate:.1f}%)")
    print(f"失败: {failed} ({(failed/total*100):.1f}%)" if total > 0 else "失败: 0")
    print(f"总执行时间: {total_execution_time:.2f}秒")
    if success_times:
        print(f"平均响应时间: {avg_time:.2f}秒")
        print(f"最快响应: {min_time:.2f}秒")
        print(f"最慢响应: {max_time:.2f}秒")
        print(f"吞吐量: {success/total_execution_time:.2f} 请求/秒")
    print(f"Excel报告: {excel_filename}")
    print(f"音频保存目录: {output_path}")
    print("=" * 80)
    
    return {
        "total": total,
        "success": success,
        "failed": failed,
        "success_rate": success_rate,
        "total_execution_time": total_execution_time,
        "avg_response_time": avg_time,
        "min_response_time": min_time,
        "max_response_time": max_time,
        "excel_file": excel_filename,
        "output_dir": str(output_path),
        "results": results
    }


if __name__ == "__main__":
    # 配置测试参数
    NUM_REQUESTS = 100     # 测试20次
    MAX_WORKERS = 100      # 20并发
    TIMEOUT = 120          # 60秒超时
    OUTPUT_DIR = "temp/tts"
    REQUEST_INTERVAL = (0, 0)  # 请求间隔范围（秒）
    
    print("=" * 80)
    print("TTS API 并发性能测试")
    print("=" * 80)
    print(f"测试数量: {NUM_REQUESTS}")
    print(f"并发数: {MAX_WORKERS}")
    print(f"请求间隔: {REQUEST_INTERVAL[0]}-{REQUEST_INTERVAL[1]}秒（随机）")
    print(f"超时时间: {TIMEOUT}秒")
    print(f"开始时间: {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}")
    print("=" * 80)
    
    try:
        result = run_tts_test(
            num_requests=NUM_REQUESTS,
            max_workers=MAX_WORKERS,
            timeout=TIMEOUT,
            output_dir=OUTPUT_DIR,
            request_interval_range=REQUEST_INTERVAL
        )
        
        print("\n" + "=" * 80)
        print(f"测试完成时间: {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}")
        print("=" * 80)
        
    except Exception as e:
        print(f"\n❌ 测试失败: {e}")
        import traceback
        traceback.print_exc()
