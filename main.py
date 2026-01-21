from app.ApiClient import VideoAPIClient
import os
import time


def main():
    """主程序 - 演示如何使用VideoAPIClient创建视频"""
    
    # 从环境变量获取API密钥，或者直接设置
    api_key = os.getenv('VIDEO_API_KEY', 'your-api-key-here')
    base_url = os.getenv('VIDEO_API_BASE_URL', 'https://api.example.com')
    
    # 创建API客户端（使用上下文管理器自动关闭连接）
    with VideoAPIClient(api_key=api_key, base_url=base_url) as client:
        try:
            # 创建视频任务
            result = client.create_video(
                model="sora-2",                    # 或 "sora-2-pro"
                prompt="小猫打工",                  # 视频生成提示词
                seconds="8",                        # 视频时长（秒）
                input_reference="./reference.jpg",  # 参考图片路径
                size="1280x720",                    # 视频尺寸
                watermark="false",                  # 是否添加水印
                private="false"                     # 是否私有
            )
            
            print("视频任务创建成功！")
            print(f"任务ID: {result['id']}")
            print(f"状态: {result['status']}")
            print(f"进度: {result['progress']}")
            print(f"模型: {result['model']}")
            print(f"时长: {result['seconds']}秒")
            print(f"尺寸: {result['size']}")
            print(f"创建时间: {result['created_at']}")
            
            # 查询视频任务状态
            video_id = result['id']
            print(f"\n正在查询任务状态...")
            status = client.get_video_status(video_id)
            
            print(f"\n任务状态详情:")
            print(f"  - ID: {status['id']}")
            print(f"  - 状态: {status['status']}")
            print(f"  - 进度: {status['progress']}%")
            
            if status['status'] == 'completed':
                print(f"  - 视频URL: {status.get('video_url', 'N/A')}")
                print(f"  - 下载链接: {status.get('url', 'N/A')}")
                print(f"  - 完成时间: {status.get('completed_at', 'N/A')}")
            
        except FileNotFoundError as e:
            print(f"错误: {e}")
        except Exception as e:
            print(f"操作失败: {e}")


def example_with_optional_params():
    """示例：使用所有可选参数创建视频"""
    api_key = os.getenv('VIDEO_API_KEY', 'your-api-key-here')
    base_url = os.getenv('VIDEO_API_BASE_URL', 'https://api.example.com')
    
    with VideoAPIClient(api_key=api_key, base_url=base_url) as client:
        result = client.create_video(
            model="sora-2-pro",
            prompt="小猫打工",
            seconds="10",
            input_reference="./reference.jpg",
            size="1280x720",
            watermark="false",
            private="false",
            character_url="https://filesystem.site/cdn/20251030/example.mp4",
            character_timestamps="1,3"
        )
        print("视频任务已创建:", result)


def example_poll_status():
    """示例：轮询查询视频任务状态直到完成"""
    api_key = os.getenv('VIDEO_API_KEY', 'your-api-key-here')
    base_url = os.getenv('VIDEO_API_BASE_URL', 'https://api.example.com')
    
    with VideoAPIClient(api_key=api_key, base_url=base_url) as client:
        # 创建视频任务
        result = client.create_video(
            model="sora-2",
            prompt="小猫打工",
            seconds="8",
            input_reference="./reference.jpg",
            size="1280x720"
        )
        
        task_id = result['id']
        print(f"任务已创建: {task_id}")
        
        # 轮询查询状态
        max_attempts = 60  # 最多查询60次
        attempt = 0
        
        while attempt < max_attempts:
            status = client.get_video_status(task_id)
            progress = status.get('progress', 0)
            current_status = status.get('status', 'unknown')
            
            print(f"[{attempt + 1}/{max_attempts}] 状态: {current_status}, 进度: {progress}%")
            
            if current_status == 'completed':
                print(f"✅ 视频生成完成！")
                print(f"视频URL: {status.get('video_url')}")
                break
            elif current_status == 'failed':
                print(f"❌ 视频生成失败")
                break
            
            # 等待5秒后再次查询
            time.sleep(5)
            attempt += 1
        
        if attempt >= max_attempts:
            print("⚠️ 查询超时")


if __name__ == "__main__":
    main()
