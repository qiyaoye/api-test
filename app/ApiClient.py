import os
import requests
from typing import Optional, Dict, Any
from pathlib import Path
from dotenv import load_dotenv
from urllib.parse import urlparse
import time
import base64

# 加载环境变量
load_dotenv()


class VideoAPIClient:
    """视频API客户端 - 支持VEO和SORA系列模型的视频创建API"""
    
    def __init__(self, api_key: Optional[str] = None, base_url: Optional[str] = None):
        """
        初始化API客户端
        
        Args:
            api_key: Bearer token认证密钥（可选，默认从环境变量 VIDEO_API_KEY 读取）
            base_url: API基础URL（可选，默认从环境变量 VIDEO_API_BASE_URL 读取）
        
        Raises:
            ValueError: 当未提供 api_key 且环境变量中也未设置时
        """
        # 优先使用传入的参数，否则从环境变量读取
        self.api_key = api_key or os.getenv('VIDEO_API_KEY')
        self.base_url = (base_url or os.getenv('VIDEO_API_BASE_URL', 'https://api.example.com')).rstrip('/')
        if not self.api_key:
            raise ValueError(
                "API key is required. Please provide it via:\n"
                "1. The 'api_key' parameter, or\n"
                "2. Set the 'VIDEO_API_KEY' environment variable in .env file"
            )
        
        self.session = requests.Session()
        self.session.headers.update({
            'Authorization': f'Bearer {self.api_key}'
        })
    
    def create_image(
        self,
        prompt: str,
        model: str = "gemini-3-pro-image-preview",
        response_modalities: list = None
    ) -> Dict[str, Any]:
        """
        使用Gemini模型生成图片
        
        Args:
            prompt: 图片生成提示词，例如："一只戴着礼帽的飞猪在未来科幻城市上空飞翔"
            model: 模型名称，默认 "gemini-3-pro-image-preview"
            response_modalities: 响应模式列表，默认 ["TEXT", "IMAGE"]
        
        Returns:
            包含生成结果的字典，格式：
            {
                "candidates": [
                    {
                        "content": {
                            "parts": [
                                {"text": "..."},
                                {"inlineData": {"mimeType": "image/png", "data": "base64编码的图片"}}
                            ]
                        }
                    }
                ]
            }
        
        Raises:
            requests.RequestException: 当API请求失败时
        """
        if response_modalities is None:
            response_modalities = ["TEXT", "IMAGE"]
        
        # 构建请求URL
        url = f"{self.base_url}/v1beta/models/{model}:generateContent"
        
        # 构建请求体
        payload = {
            "contents": [
                {
                    "role": "user",
                    "parts": [
                        {
                            "text": prompt
                        }
                    ]
                }
            ],
            "generationConfig": {
                "responseModalities": response_modalities
            }
        }
        
        # 构建查询参数（key作为query参数）
        params = {
            "key": self.api_key
        }
        
        # 设置请求头（这个API使用query参数传key，不需要Authorization header）
        headers = {
            "Content-Type": "application/json"
        }
        
        # 发送POST请求（不使用session，因为这个API不需要Bearer token）
        response = requests.post(url, json=payload, params=params, headers=headers)
        
        # 检查响应状态
        try:
            response.raise_for_status()
        except requests.HTTPError as e:
            # 打印详细的错误信息
            print(f"请求失败 - 状态码: {response.status_code}")
            print(f"响应内容: {response.text}")
            # 将响应内容包含在异常中
            try:
                error_data = response.json()
                error_msg = f"响应内容: {error_data}"
            except:
                error_msg = f"响应内容: {response.text}"
            raise requests.HTTPError(error_msg, response=response) from e
        
        return response.json()
    
    def save_image_from_response(
        self,
        response_data: Dict[str, Any],
        output_dir: str = "temp",
        filename: Optional[str] = None
    ) -> list:
        """
        从Gemini图片生成响应中保存图片到本地
        
        Args:
            response_data: create_image() 方法返回的响应数据
            output_dir: 输出目录，默认为 "temp"
            filename: 自定义文件名（不含扩展名），默认使用时间戳
        
        Returns:
            保存的图片文件路径列表
        
        Raises:
            ValueError: 当响应中没有找到图片数据时
        """
        saved_files = []
        
        # 创建输出目录
        output_path = Path(output_dir)
        output_path.mkdir(parents=True, exist_ok=True)
        
        # 解析响应数据
        candidates = response_data.get('candidates', [])
        if not candidates:
            raise ValueError("响应中没有找到候选结果")
        
        # 遍历所有候选结果
        for idx, candidate in enumerate(candidates):
            content = candidate.get('content', {})
            parts = content.get('parts', [])
            
            # 查找图片数据
            image_count = 0
            for part in parts:
                if 'inlineData' in part:
                    inline_data = part['inlineData']
                    mime_type = inline_data.get('mimeType', 'image/png')
                    base64_data = inline_data.get('data', '')
                    
                    if base64_data:
                        # 确定文件扩展名
                        extension = '.png'
                        if 'jpeg' in mime_type or 'jpg' in mime_type:
                            extension = '.jpg'
                        elif 'webp' in mime_type:
                            extension = '.webp'
                        
                        # 确定文件名
                        if filename:
                            file_name = f"{filename}_{idx}_{image_count}{extension}"
                        else:
                            timestamp = time.strftime("%Y%m%d_%H%M%S")
                            file_name = f"image_{timestamp}_{idx}_{image_count}{extension}"
                        
                        file_path = output_path / file_name
                        
                        # 解码并保存图片
                        image_data = base64.b64decode(base64_data)
                        with open(file_path, 'wb') as f:
                            f.write(image_data)
                        
                        saved_files.append(str(file_path))
                        image_count += 1
                        print(f"图片已保存到: {file_path}")
        
        if not saved_files:
            raise ValueError("响应中没有找到图片数据")
        
        return saved_files
    
    def create_video(
        self,
        model: str,
        prompt: str,
        seconds: str,
        input_reference: str,
        size: str,
        watermark: str = "false",
        private: Optional[str] = None,
        character_url: Optional[str] = None,
        character_timestamps: Optional[str] = None
    ) -> Dict[str, Any]:
        """
        创建视频任务（兼容VEO和SORA系列模型）
        
        Args:
            model: 模型名称
                - VEO系列: "veo3", "veo3.1", "veo3.1-pro", "veo2", "veo2-fast"
                - SORA系列: "sora-2", "sora-2-pro", "sora-2-all" 等
            prompt: 视频生成提示词，例如："小猫打工"
            seconds: 视频时长（秒），例如："8"
            input_reference: 参考图片的本地文件路径
            size: 视频尺寸，例如："16x9"（VEO推荐）或 "1280x720"（SORA推荐）
            watermark: 是否添加水印，默认 "false"
            private: 是否私有（SORA模型可选参数）
            character_url: 角色视频URL（SORA模型可选参数）
            character_timestamps: 角色时间戳，例如："1,3"（SORA模型可选参数）
        
        Returns:
            包含视频任务信息的字典:
            {
                "id": "任务ID",
                "object": "video",
                "model": "模型名称",
                "status": "queued",
                "progress": "0",
                "created_at": "时间戳",
                "seconds": "视频时长",
                "size": "视频尺寸"
            }
        
        Raises:
            FileNotFoundError: 当参考图片文件不存在时
            requests.RequestException: 当API请求失败时
        """
        # 验证文件是否存在
        image_path = Path(input_reference)
        if not image_path.exists():
            raise FileNotFoundError(f"参考图片文件不存在: {input_reference}")
        
        # 构建multipart/form-data数据（必需参数）
        data = {
            'model': model,
            'prompt': prompt,
            'seconds': seconds,
            'size': size,
            'watermark': watermark
        }
        
        # 添加可选参数（仅当提供时才添加，主要用于SORA模型）
        if private is not None:
            data['private'] = private
        if character_url is not None:
            data['character_url'] = character_url
        if character_timestamps is not None:
            data['character_timestamps'] = character_timestamps
        
        # 准备文件上传
        with open(image_path, 'rb') as f:
            files = {
                'input_reference': (image_path.name, f, self._get_mime_type(image_path))
            }
            
            # 发送POST请求
            url = f"{self.base_url}/v1/videos"
            response = self.session.post(url, data=data, files=files)
        
        # 检查响应状态
        try:
            response.raise_for_status()
        except requests.HTTPError as e:
            # 打印详细的错误信息
            print(f"请求失败 - 状态码: {response.status_code}")
            print(f"响应内容: {response.text}")
            # 将响应内容包含在异常中
            try:
                error_data = response.json()
                error_msg = f"响应内容: {error_data}"
            except:
                error_msg = f"响应内容: {response.text}"
            raise requests.HTTPError(error_msg, response=response) from e
        
        return response.json()
    
    def _get_mime_type(self, file_path: Path) -> str:
        """根据文件扩展名返回MIME类型"""
        extension = file_path.suffix.lower()
        mime_types = {
            '.jpg': 'image/jpeg',
            '.jpeg': 'image/jpeg',
            '.png': 'image/png',
            '.gif': 'image/gif',
            '.webp': 'image/webp',
            '.bmp': 'image/bmp'
        }
        return mime_types.get(extension, 'application/octet-stream')
    
    def get_video_status(self, video_id: str) -> Dict[str, Any]:
        """
        查询视频任务状态
        
        Args:
            video_id: 视频任务ID，例如："veo3:1764641537-2ArndoqwgL"
        
        Returns:
            包含视频任务详细信息的字典:
            {
                "id": "任务ID",
                "url": "视频下载URL",
                "size": "视频尺寸",
                "model": "模型名称",
                "object": "video",
                "status": "任务状态 (queued/processing/completed/failed)",
                "seconds": "视频时长",
                "progress": "完成进度 (0-100)",
                "video_url": "视频播放URL",
                "created_at": "创建时间戳",
                "completed_at": "完成时间戳"
            }
        
        Raises:
            requests.HTTPError: 当任务不存在或API请求失败时
        """
        url = f"{self.base_url}/v1/videos/{video_id}"
        response = self.session.get(url)
        response.raise_for_status()
        return response.json()
    
    def download_video(
        self, 
        video_id: str, 
        output_dir: str = "temp",
        filename: Optional[str] = None,
        wait_for_completion: bool = True,
        check_interval: int = 5,
        timeout: Optional[int] = None
    ) -> str:
        """
        下载生成的视频到指定文件夹
        
        Args:
            video_id: 视频任务ID
            output_dir: 输出目录，默认为 "temp"
            filename: 自定义文件名（不含扩展名），默认使用视频ID
            wait_for_completion: 是否等待视频生成完成，默认 True
            check_interval: 轮询检查间隔（秒），默认 5 秒
            timeout: 超时时间（秒），默认 None（无限等待，直到完成或失败）
        
        Returns:
            下载后的视频文件路径
        
        Raises:
            TimeoutError: 当设置了超时时间且等待超时时
            ValueError: 当视频生成失败或URL不可用时
            requests.RequestException: 当下载失败时
        """
        # 等待视频生成完成
        if wait_for_completion:
            start_time = time.time()
            print(f"等待视频生成完成 (任务ID: {video_id})...")
            
            while True:
                # 只有设置了超时时间才检查超时
                if timeout is not None and time.time() - start_time > timeout:
                    raise TimeoutError(f"等待视频生成超时 ({timeout}秒)")
                
                status_info = self.get_video_status(video_id)
                status = status_info.get('status', '')
                progress = status_info.get('progress', '0')
                
                # 计算已等待时间
                elapsed_time = int(time.time() - start_time)
                print(f"状态: {status}, 进度: {progress}% (已等待: {elapsed_time}秒)")
                
                if status == 'completed':
                    print("视频生成完成！")
                    break
                elif status == 'failed':
                    raise ValueError(f"视频生成失败: {status_info.get('error', '未知错误')}")
                
                time.sleep(check_interval)
        else:
            status_info = self.get_video_status(video_id)
            if status_info.get('status') != 'completed':
                raise ValueError(f"视频尚未完成生成，当前状态: {status_info.get('status')}")
        
        # 获取视频下载URL
        video_url = status_info.get('url') or status_info.get('video_url')
        if not video_url:
            raise ValueError("无法获取视频下载URL")
        
        # 创建输出目录
        output_path = Path(output_dir)
        output_path.mkdir(parents=True, exist_ok=True)
        
        # 确定文件名和扩展名
        if not filename:
            filename = video_id.replace(':', '_').replace('/', '_')
        
        # 从URL中获取扩展名，如果无法获取则使用 .mp4
        parsed_url = urlparse(video_url)
        url_path = Path(parsed_url.path)
        extension = url_path.suffix if url_path.suffix else '.mp4'
        
        # 构建完整的文件路径
        file_path = output_path / f"{filename}{extension}"
        
        # 下载视频
        print(f"开始下载视频到: {file_path}")
        response = self.session.get(video_url, stream=True)
        response.raise_for_status()
        
        # 获取文件大小用于显示进度
        total_size = int(response.headers.get('content-length', 0))
        
        # 保存文件
        downloaded_size = 0
        with open(file_path, 'wb') as f:
            for chunk in response.iter_content(chunk_size=8192):
                if chunk:
                    f.write(chunk)
                    downloaded_size += len(chunk)
                    if total_size > 0:
                        progress = (downloaded_size / total_size) * 100
                        print(f"下载进度: {progress:.1f}%", end='\r')
        
        print(f"\n视频下载完成: {file_path}")
        return str(file_path)
    
    def close(self):
        """关闭会话"""
        self.session.close()
    
    def __enter__(self):
        """上下文管理器入口"""
        return self
    
    def __exit__(self, exc_type, exc_val, exc_tb):
        """上下文管理器退出"""
        self.close()


if __name__ == "__main__":
    # 测试示例 - 从环境变量读取配置
    # 请确保在 .env 文件中配置了 VIDEO_API_KEY 和 VIDEO_API_BASE_URL
    
    try:
        client = VideoAPIClient()  # 从环境变量读取配置
        
        # 示例1: 使用Gemini生成图片
        print("=" * 50)
        print("示例1: 使用Gemini生成图片")
        print("=" * 50)
        image_result = client.create_image(
            prompt="一只戴着礼帽、长着翅膀的3D渲染小猪在充满绿色植物的快乐未来科幻城市上空飞翔",
            model="gemini-3-pro-image-preview"
        )
        print("图片生成响应:", image_result)
        
        # 保存生成的图片
        saved_images = client.save_image_from_response(
            response_data=image_result,
            output_dir="temp",
            filename="gemini_image"
        )
        print(f"生成的图片已保存: {saved_images}")
        
        # print("\n" + "=" * 50)
        # print("示例2: 使用VEO 3.1模型生成视频")
        # print("=" * 50)
        # video_result = client.create_video(
        #     model="veo3.1",
        #     prompt="小猫打工",
        #     seconds="8",
        #     input_reference="data/test2.jpg",
        #     size="16x9"
        # )
        # print("创建任务:", video_result)
        
        # 示例3: 使用SORA模型（带额外参数）
        # print("=" * 50)
        # print("示例3: 使用SORA模型")
        # print("=" * 50)
        # result = client.create_video(
        #     model="sora-2-all",
        #     prompt="跟随镜头：男子被击飞摔落到地上，在地上翻滚2周",
        #     seconds="8",
        #     input_reference="data/test2.jpg",
        #     size="1280x720",
        #     private="false",
        #     character_url="https://example.com/character.mp4",  # 可选
        #     character_timestamps="1,3"  # 可选
        # )
        # print("创建任务:", result)
        
        # 获取任务ID
        # task_id = video_result['id']
        
        # # 下载视频到 temp 文件夹（自动等待生成完成，无超时限制）
        # video_path = client.download_video(
        #     video_id=task_id,
        #     output_dir="temp",
        #     wait_for_completion=True,
        #     check_interval=5
        #     # timeout=600  # 可选：设置超时时间（秒），默认None为无限等待
        # )
        # print(f"视频已保存到: {video_path}")
        
        client.close()
    except ValueError as e:
        print(f"配置错误: {e}")
        print("\n请创建 .env 文件并配置以下环境变量：")
        print("VIDEO_API_KEY=your_api_key_here")
        print("VIDEO_API_BASE_URL=https://api.example.com")
    except TimeoutError as e:
        print(f"超时错误: {e}")
    except Exception as e:
        print(f"发生错误: {e}")