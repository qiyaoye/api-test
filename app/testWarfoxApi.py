import sys
from pathlib import Path

# 添加项目根目录到 Python 路径
project_root = Path(__file__).parent.parent
sys.path.insert(0, str(project_root))

from app.apiClient_warfox import WarfoxChatClient
import time
from datetime import datetime
from openpyxl import Workbook
from openpyxl.styles import Font, PatternFill, Alignment
from concurrent.futures import ThreadPoolExecutor, as_completed, TimeoutError as FutureTimeoutError
import threading
import signal
import random
import json
import requests


# 线程锁，用于保护打印输出和Excel写入
print_lock = threading.Lock()
excel_lock = threading.Lock()

# 全局变量用于优雅关闭
shutdown_event = threading.Event()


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
                result["功能类型"],
                result["模型名称"],
                result["提示词"],
                result["请求时间"],
                result.get("结束时间", ""),
                "成功" if result["是否成功"] else "失败",
                result["耗时(秒)"],
                result.get("线程", ""),
                result.get("输出路径", ""),
                result["错误信息"]
            ]
            ws.append(row)
            
            # 保存工作簿
            wb.save(excel_filename)
        except Exception as e:
            print(f"更新Excel失败: {str(e)}")


def test_chat(client, test_config, test_num, excel_filename=None):
    """
    测试文本聊天功能
    
    Args:
        client: WarfoxChatClient实例
        test_config: 测试配置字典
        test_num: 测试编号
        excel_filename: Excel文件名（可选）
    
    Returns:
        测试结果字典
    """
    thread_name = threading.current_thread().name
    
    result = {
        "测试编号": test_num,
        "功能类型": "文本聊天",
        "模型名称": test_config.get("model", "gemini-3-pro-preview"),
        "提示词": test_config["message"],
        "请求时间": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
        "结束时间": "",
        "是否成功": False,
        "耗时(秒)": 0,
        "线程": thread_name,
        "输出路径": "",
        "错误信息": ""
    }
    
    with print_lock:
        print(f"\n[{thread_name}] 测试 #{test_num}: 开始文本聊天测试")
        print(f"提示词: {test_config['message']}")
        print(f"模型: {test_config.get('model', 'gemini-3-pro-preview')}")
    
    try:
        start_time = time.time()
        
        # 发送聊天请求
        response = client.chat(
            message=test_config["message"],
            model=test_config.get("model", "gemini-3-pro-preview"),
            generation_config=test_config.get("generation_config")
        )
        
        # 提取文本
        text = client.extract_text(response)
        
        end_time = time.time()
        elapsed_time = end_time - start_time
        
        result["是否成功"] = True
        result["结束时间"] = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
        result["耗时(秒)"] = round(elapsed_time, 2)
        result["输出路径"] = f"回复长度: {len(text)} 字符"
        
        with print_lock:
            print(f"[{thread_name}] 测试 #{test_num}: 成功 ✓ (耗时: {elapsed_time:.2f}秒)")
            print(f"AI回复: {text[:100]}..." if len(text) > 100 else f"AI回复: {text}")
        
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


def test_image(client, test_config, test_num, excel_filename=None, timeout=300):
    """
    测试图片生成功能（支持多图参考生成）
    
    Args:
        client: WarfoxChatClient实例
        test_config: 测试配置字典
        test_num: 测试编号
        excel_filename: Excel文件名（可选）
        timeout: 超时时间（秒），默认300秒（5分钟）
    
    Returns:
        测试结果字典
    """
    thread_name = threading.current_thread().name
    
    # 构建参考图片信息（用于显示）
    ref_images_info = ""
    if test_config.get("reference_images"):
        ref_images_info = f" [参考图片: {len(test_config['reference_images'])}张]"
    
    result = {
        "测试编号": test_num,
        "功能类型": "多图参考生成" if test_config.get("reference_images") else "图片生成",
        "模型名称": test_config.get("model", "gemini-2.5-flash-image"),
        "提示词": test_config["prompt"] + ref_images_info,
        "请求时间": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
        "结束时间": "",
        "是否成功": False,
        "耗时(秒)": 0,
        "线程": thread_name,
        "输出路径": "",
        "错误信息": ""
    }
    
    with print_lock:
        print(f"\n[{thread_name}] 测试 #{test_num}: 开始多图参考生成测试")
        print(f"提示词: {test_config['prompt'][:50]}..." if len(test_config['prompt']) > 50 else f"提示词: {test_config['prompt']}")
        if test_config.get("reference_images"):
            print(f"参考图片: {test_config['reference_images']}")
        print(f"模型: {test_config.get('model', 'gemini-2.5-flash-image')}")
    
    start_time = time.time()
    
    try:
        # 从generation_config中提取参数
        generation_config = test_config.get("generation_config", {})
        image_config = generation_config.get("imageConfig", {})
        aspect_ratio = image_config.get("aspectRatio", "16:9")
        image_size = image_config.get("imageSize", "2K")
        
        # 使用线程池执行超时控制
        with ThreadPoolExecutor(max_workers=1) as executor:
            # 将超时时间传递给create_image方法，确保HTTP请求层面也有超时控制
            # 添加5秒缓冲时间，确保future.result超时前HTTP请求已超时
            http_timeout = timeout + 5 if timeout else 605
            
            future = executor.submit(
                client.create_image,
                prompt=test_config["prompt"],
                reference_images=test_config.get("reference_images", []),
                model=test_config.get("model", "gemini-2.5-flash-image"),
                aspect_ratio=aspect_ratio,
                image_size=image_size,
                timeout=http_timeout
            )
            
            try:
                # 等待结果，设置超时
                response = future.result(timeout=timeout)
            except FutureTimeoutError:
                # future.result超时，尝试取消future
                future.cancel()
                raise TimeoutError(f"请求超时（{timeout}秒）")
            except requests.Timeout as e:
                # HTTP请求超时
                future.cancel()
                raise TimeoutError(f"HTTP请求超时（{timeout}秒）: {str(e)}")
            except Exception as e:
                # 其他异常，检查是否包含超时信息
                if "timeout" in str(e).lower():
                    future.cancel()
                    raise TimeoutError(f"请求超时（{timeout}秒）: {str(e)}")
                raise
        
        # 保存图片
        saved_images = client.save_image(
            response_data=response,
            output_dir=test_config.get("output_dir", "temp"),
            filename=f"{test_config.get('filename_prefix', 'warfox_test')}_{test_num}"
        )
        
        end_time = time.time()
        elapsed_time = end_time - start_time
        
        result["是否成功"] = True
        result["结束时间"] = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
        result["耗时(秒)"] = round(elapsed_time, 2)
        result["输出路径"] = ", ".join(saved_images)
        
        with print_lock:
            print(f"[{thread_name}] 测试 #{test_num}: 成功 ✓ (耗时: {elapsed_time:.2f}秒)")
            print(f"图片已保存: {len(saved_images)} 张")
        
    except Exception as e:
        end_time = time.time()
        elapsed_time = end_time - start_time
        result["结束时间"] = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
        result["耗时(秒)"] = round(elapsed_time, 2)
        result["错误信息"] = str(e)
        
        # 尝试保存失败响应的JSON内容
        error_response_data = None
        error_json_path = None
        
        try:
            # 检查异常链，因为ThreadPoolExecutor可能会包装异常
            exceptions_to_check = [e]
            if hasattr(e, '__cause__') and e.__cause__:
                exceptions_to_check.append(e.__cause__)
            if hasattr(e, '__context__') and e.__context__:
                exceptions_to_check.append(e.__context__)
            
            # 遍历异常链查找HTTP错误
            http_error = None
            for exc in exceptions_to_check:
                if isinstance(exc, requests.HTTPError) and hasattr(exc, 'response') and exc.response is not None:
                    http_error = exc
                    break
            
            if http_error:
                # 找到HTTP错误，提取响应内容
                try:
                    error_response_data = http_error.response.json()
                except (ValueError, json.JSONDecodeError):
                    # 如果不是JSON格式，保存为文本
                    error_response_data = {
                        "status_code": http_error.response.status_code,
                        "headers": dict(http_error.response.headers),
                        "text": http_error.response.text
                    }
            else:
                # 检查是否有响应对象（即使不是HTTPError）
                for exc in exceptions_to_check:
                    if hasattr(exc, 'response') and exc.response is not None:
                        try:
                            error_response_data = exc.response.json()
                            break
                        except (ValueError, json.JSONDecodeError, AttributeError):
                            try:
                                error_response_data = {
                                    "status_code": getattr(exc.response, 'status_code', None),
                                    "text": getattr(exc.response, 'text', str(exc))
                                }
                                break
                            except:
                                pass
            
            # 如果有响应数据，保存为JSON文件
            if error_response_data:
                error_output_dir = Path(test_config.get("output_dir", "temp")) / "error_responses"
                error_output_dir.mkdir(parents=True, exist_ok=True)
                
                timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
                error_json_filename = f"error_{test_num}_{timestamp}.json"
                error_json_path = error_output_dir / error_json_filename
                
                # 添加额外的错误信息到JSON中
                error_json_data = {
                    "test_num": test_num,
                    "error_message": str(e),
                    "error_type": type(e).__name__,
                    "timestamp": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
                    "elapsed_time": round(elapsed_time, 2),
                    "request_config": {
                        "prompt": test_config.get("prompt", ""),
                        "model": test_config.get("model", "gemini-2.5-flash-image"),
                        "reference_images": test_config.get("reference_images", [])
                    },
                    "response_data": error_response_data
                }
                
                with open(error_json_path, 'w', encoding='utf-8') as f:
                    json.dump(error_json_data, f, ensure_ascii=False, indent=2)
                
                result["错误信息"] = f"{str(e)} [响应已保存: {error_json_path}]"
                
                with print_lock:
                    print(f"[{thread_name}] 测试 #{test_num}: 失败 ✗")
                    print(f"错误: {str(e)}")
                    print(f"错误响应已保存到: {error_json_path}")
            else:
                with print_lock:
                    print(f"[{thread_name}] 测试 #{test_num}: 失败 ✗")
                    print(f"错误: {str(e)}")
        except Exception as save_error:
            # 如果保存JSON失败，不影响主流程
            with print_lock:
                print(f"[{thread_name}] 测试 #{test_num}: 失败 ✗")
                print(f"错误: {str(e)}")
                print(f"⚠️  保存错误响应失败: {save_error}")
    
    # 实时更新Excel
    if excel_filename:
        update_excel_realtime(result, excel_filename)
    
    return result


def run_model_test(model_name, num_requests=20, max_workers=20, timeout=300, output_base_dir="temp/warfox", 
                   request_interval_range=(1, 5)):
    """
    运行单个模型的性能测试
    
    Args:
        model_name: 模型名称
        num_requests: 请求数量，默认20
        max_workers: 最大并发数，默认20
        timeout: 超时时间（秒），默认300秒（5分钟）
        output_base_dir: 输出基础目录
        request_interval_range: 请求间隔范围（秒），默认(1, 5)，表示1-5秒随机间隔
    
    Returns:
        测试结果字典，包含统计信息
    """
    print("\n" + "=" * 80)
    print(f"开始测试模型: {model_name}")
    print("=" * 80)
    print(f"请求数量: {num_requests}")
    print(f"并发数: {max_workers}")
    print(f"超时时间: {timeout}秒")
    print(f"开始时间: {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}")
    
    # 创建图生图专用的输出目录
    output_dir = Path(output_base_dir) / "i2i"
    output_dir.mkdir(parents=True, exist_ok=True)
    
    # 创建Excel文件
    timestamp = datetime.now().strftime("%Y%m%d%H%M%S")
    excel_filename = f"excel/warfox_{model_name.replace(':', '_').replace('/', '_')}_{max_workers}_{timestamp}.xlsx"
    
    # 创建工作簿和工作表
    wb = Workbook()
    ws = wb.active
    ws.title = "测试结果"
    
    # 设置表头
    headers = ["测试编号", "功能类型", "模型名称", "提示词", "请求时间", "结束时间", "是否成功", 
               "耗时(秒)", "线程", "输出路径", "错误信息"]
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
    ws.column_dimensions['B'].width = 12
    ws.column_dimensions['C'].width = 30
    ws.column_dimensions['D'].width = 50
    ws.column_dimensions['E'].width = 20
    ws.column_dimensions['F'].width = 20
    ws.column_dimensions['G'].width = 10
    ws.column_dimensions['H'].width = 12
    ws.column_dimensions['I'].width = 20
    ws.column_dimensions['J'].width = 60
    ws.column_dimensions['K'].width = 50
    
    wb.save(excel_filename)
    print(f"Excel报告: {excel_filename}")
    print("=" * 80)
    
    # 创建客户端
    try:
        client = WarfoxChatClient()
    except ValueError as e:
        print(f"初始化客户端失败: {e}")
        return None
    
    # 准备多图参考生成的测试提示词和参考图片
    # 使用项目中已有的图片作为参考图
    reference_images = ["data/a.png", "data/b.png", "data/c.jpg"]  # 可以根据实际文件调整
    
    # 图片生成配置：16:9横屏，2K分辨率
    image_generation_config = {
        "imageConfig": {
            "aspectRatio": "16:9",  # 16:9横屏
            "imageSize": "2K"       # 2K分辨率
        }
    }
    
    test_prompts = [
        "中景镜头： 图二角色收回目光，不再看图一角色，而是重新拿起一本奏折，低头翻阅。御书房再次陷入长时间的沉默，气氛却比之前更加凝重。图一角色则像雕塑一样保持着躬身的姿势，等待着最终的裁决。场景提示: 图二角色在前景低头看奏折，图一角色在背景中保持着躬身的姿势。两人之间隔着宽大的书桌和摇曳的烛火。画面构图稳定，但烛火投下的长长阴影在地面和墙壁上不安地舞动，暗示着表面的平静之下暗流涌动。图三场景仅供参考场景内容，禁止沿用构图。",
        
        "中景镜头： 图二角色从门口走进来，步伐沉稳但略带疲惫。图一角色立刻低下头，躬身行礼，姿态恭敬标准。镜头保持静止，观察着两人之间因地位差异而产生的空间距离和紧张气氛。场景提示: 图二角色位于画面的左侧，占据主导位置，身体大部分被光照亮。图一角色在画面的右侧，身体微微前倾，大部分处于阴影中。两人之间是空旷的、铺着地毯的地面。背景是巨大的龙纹屏风，在烛光下闪烁着金色的光泽。图三场景仅供参考场景内容，禁止沿用构图。",
        
        "中景镜头： 图二角色收回目光，不再看图一角色，而是重新拿起一本奏折，低头翻阅。御书房再次陷入长时间的沉默，气氛却比之前更加凝重。图一角色则像雕塑一样保持着躬身的姿势，等待着最终的裁决。场景提示: 图二角色在前景低头看奏折，图一角色在背景中保持着躬身的姿势。两人之间隔着宽大的书桌和摇曳的烛火。画面构图稳定，但烛火投下的长长阴影在地面和墙壁上不安地舞动，暗示着表面的平静之下暗流涌动。图三场景仅供参考场景内容，禁止沿用构图。",
        
        "近景镜头： 图二角色放下手中的奏折，身体向图一角色的方向靠近，越过书桌，压低了声音。这个动作打破了两人之间的物理距离，带来了强烈的压迫感。场景提示: 图二角色的半身像位于画面左侧，图一角色的后背和肩膀位于画面右侧。图二角色身体前倾，凑近图一角色。两人之间的空间被极度压缩。光线从侧后方打来，勾勒出两人身体的边缘光，大部分面部细节都隐藏在阴影里。图三场景仅供参考场景内容，禁止沿用构图。",
        
        "近景镜头： 图一角色的脸部侧写。图一角色的眼睛突然睁大，瞳孔收缩，流露出极度的震惊和难以置信。图一角色的嘴唇微微张开，呼吸变得急促。核心情感是自我认知的瞬间崩塌。场景提示: 图一角色的半身像位于画面右侧，脸部朝向左方。背景是模糊的书架轮廓。一束锐利的光线从侧面打在图一角色的脸颊上，使其一半脸沉浸在光明中，另一半则隐没于深邃的阴影里，形成强烈的明暗对比。空气中的尘埃在光束中清晰可见。图二场景仅供参考场景内容，禁止沿用构图。"
    ]
    
    # 生成测试配置（循环使用提示词，都使用相同的参考图片）
    test_configs = []
    for i in range(num_requests):
        prompt = test_prompts[i % len(test_prompts)]
        # 生成时间戳格式的文件名（yyyyMMddHHmmss）
        timestamp = datetime.now().strftime("%Y%m%d%H%M%S")
        # 添加微秒以避免并发时的文件名冲突
        microsecond = datetime.now().microsecond
        filename = f"{timestamp}_{microsecond:06d}"
        
        test_configs.append({
            "type": "image",
            "prompt": prompt,
            "model": model_name,
            "reference_images": reference_images,  # 添加参考图片
            "generation_config": image_generation_config,  # 添加图片配置
            "output_dir": str(output_dir),
            "filename_prefix": filename
        })
    
    # 记录开始时间
    test_start_time = time.time()
    
    # 使用线程池执行测试，模拟真实用户请求间隔
    results = []
    with ThreadPoolExecutor(max_workers=max_workers) as executor:
        futures = []
        
        with print_lock:
            print(f"\n开始提交请求，间隔范围: {request_interval_range[0]}-{request_interval_range[1]}秒")
        
        for i, config in enumerate(test_configs, 1):
            # 提交任务
            future = executor.submit(test_image, client, config, i, excel_filename, timeout)
            futures.append(future)
            
            # 如果不是最后一个请求，添加随机延迟
            if i < len(test_configs):
                interval = random.uniform(request_interval_range[0], request_interval_range[1])
                with print_lock:
                    print(f"已提交请求 {i}/{num_requests}，等待 {interval:.2f}秒 后提交下一个...")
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
        summary_ws['A1'] = "测试统计汇总"
        summary_ws['A1'].font = Font(bold=True, size=14, color="FFFFFF")
        summary_ws['A1'].fill = PatternFill(start_color="4472C4", end_color="4472C4", fill_type="solid")
        summary_ws['A1'].alignment = Alignment(horizontal="center", vertical="center")
        summary_ws.merge_cells('A1:B1')
        
        # 添加统计数据
        summary_data = [
            ["", ""],  # 空行
            ["模型名称", model_name],
            ["测试类型", "多图参考生成（图生图）"],
            ["参考图片", str(reference_images)],
            ["目标分辨率", "2K (2560x1440) 16:9横屏"],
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
            ["图片保存目录", str(output_dir)],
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
    
    # 打印测试总结
    print("\n" + "=" * 80)
    print(f"测试总结 - {model_name}")
    print("=" * 80)
    print(f"总请求数: {total}")
    print(f"成功: {success} ({success_rate:.1f}%)")
    print(f"失败: {failed} ({(failed/total*100):.1f}%)" if total > 0 else "失败: 0")
    print(f"总执行时间: {total_execution_time:.2f}秒")
    if success_times:
        print(f"平均响应时间: {avg_time:.2f}秒")
        print(f"最快响应: {min_time:.2f}秒")
        print(f"最慢响应: {max_time:.2f}秒")
    print(f"Excel报告: {excel_filename}")
    print(f"图片保存目录: {output_dir}")
    print("=" * 80)
    
    return {
        "model": model_name,
        "total": total,
        "success": success,
        "failed": failed,
        "success_rate": success_rate,
        "total_execution_time": total_execution_time,
        "avg_response_time": avg_time,
        "min_response_time": min_time,
        "max_response_time": max_time,
        "excel_file": excel_filename,
        "output_dir": str(output_dir),
        "results": results
    }


if __name__ == "__main__":
    # 配置测试参数
    MODELS_TO_TEST = [
        "gemini-3-pro-image-preview"  # 只测试这一个模型
    ]

    
    NUM_REQUESTS = 20  # 每个模型测试20次
    MAX_WORKERS = 20   # 20并发
    TIMEOUT = 600      # 10分钟超时
    OUTPUT_BASE_DIR = "temp/warfox"  # 输出基础目录
    REQUEST_INTERVAL = (0, 0)  # 请求间隔范围（秒），模拟真实用户行为
    
    print("=" * 80)
    print("Warfox API 多图参考生成性能测试")
    print("=" * 80)
    print(f"测试模型: {', '.join(MODELS_TO_TEST)}")
    print(f"测试类型: 多图参考生成（图生图）")
    print(f"参考图片: a.png, b.png, c.jpg")
    print(f"每个模型请求数: {NUM_REQUESTS}")
    print(f"并发数: {MAX_WORKERS}")
    print(f"请求间隔: {REQUEST_INTERVAL[0]}-{REQUEST_INTERVAL[1]}秒（随机）")
    print(f"超时时间: {TIMEOUT}秒")
    print(f"总体开始时间: {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}")
    print("=" * 80)
    
    # 存储所有模型的测试结果
    all_results = []
    
    # 逐个模型测试
    for model in MODELS_TO_TEST:
        try:
            result = run_model_test(
                model_name=model,
                num_requests=NUM_REQUESTS,
                max_workers=MAX_WORKERS,
                timeout=TIMEOUT,
                output_base_dir=OUTPUT_BASE_DIR,
                request_interval_range=REQUEST_INTERVAL
            )
            if result:
                all_results.append(result)
        except Exception as e:
            print(f"\n❌ 模型 {model} 测试失败: {e}")
            import traceback
            traceback.print_exc()
    
    # 打印总体测试总结
    print("\n" + "=" * 80)
    print("总体测试总结")
    print("=" * 80)
    
    for result in all_results:
        print(f"\n模型: {result['model']}")
        print(f"  成功率: {result['success_rate']:.1f}% ({result['success']}/{result['total']})")
        print(f"  总执行时间: {result['total_execution_time']:.2f}秒")
        print(f"  平均响应时间: {result['avg_response_time']:.2f}秒")
        print(f"  响应时间范围: {result['min_response_time']:.2f}秒 ~ {result['max_response_time']:.2f}秒")
        print(f"  Excel报告: {result['excel_file']}")
        print(f"  图片目录: {result['output_dir']}")
    
    print("\n" + "=" * 80)
    print(f"全部测试完成时间: {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}")
    print("=" * 80)
