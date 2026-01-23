import os
import requests
from requests.adapters import HTTPAdapter
from typing import Optional, Dict, Any, List
from pathlib import Path
from dotenv import load_dotenv
import time
import base64
import re

# 加载环境变量
load_dotenv()


class WarfoxChatClient:
    """Warfox API客户端 - 支持多图生图和图生视频"""
    
    def __init__(self, api_key: Optional[str] = None, base_url: Optional[str] = None):
        """
        初始化API客户端
        
        Args:
            api_key: API密钥（可选，默认从环境变量 WARFOX_API_KEY 读取）
            base_url: API基础URL（可选，默认从环境变量 WARFOX_API_BASE_URL 读取）
        """
        self.api_key = api_key or os.getenv('WARFOX_API_KEY')
        self.base_url = (base_url or os.getenv('WARFOX_API_BASE_URL', 'https://api.example.com')).rstrip('/')
        
        if not self.api_key:
            raise ValueError("需要提供 API key，请在 .env 文件中设置 WARFOX_API_KEY")
        
        # 创建会话对象，使用连接池
        self.session = requests.Session()
        adapter = HTTPAdapter(pool_connections=100, pool_maxsize=100, pool_block=False)
        self.session.mount('http://', adapter)
        self.session.mount('https://', adapter)
    
    def create_image(
        self,
        prompt: str,
        reference_images: List[str],
        model: str = "gemini-3-pro-image-preview",
        aspect_ratio: str = "16:9",
        image_size: str = "2K",
        timeout: Optional[int] = None
    ) -> Dict[str, Any]:
        """
        多图生图 - 使用多张参考图生成新图片
        
        Args:
            prompt: 图片生成提示词，例如："图1的小猫和图2的人在海边玩耍"
            reference_images: 参考图片路径列表，例如: ["data/test1.png", "data/test2.jpg"]
            model: 模型名称，默认 "gemini-3-pro-image-preview"
            aspect_ratio: 图片宽高比，默认 "16:9"
            image_size: 图片尺寸，默认 "2K"
        
        Returns:
            包含生成结果的字典
        """
        url = f"{self.base_url}/v1beta/models/{model}:generateContent"
        
        # 构建消息parts列表
        parts = [{"text": prompt}]
        
        # 添加参考图片
        for image_path in reference_images:
            if image_path.startswith(('http://', 'https://')):
                # 图片URL
                img_response = self.session.get(image_path, timeout=30)
                img_response.raise_for_status()
                image_data = img_response.content
                mime_type = img_response.headers.get('Content-Type', 'image/png').split(';')[0].strip()
            else:
                # 本地文件路径
                image_file = Path(image_path)
                if not image_file.exists():
                    raise FileNotFoundError(f"图片文件不存在: {image_path}")
                
                with open(image_file, 'rb') as f:
                    image_data = f.read()
                mime_type = self._get_mime_type(image_file)
            
            base64_data = base64.b64encode(image_data).decode('utf-8')
            parts.append({
                "inline_data": {
                    "mime_type": mime_type,
                    "data": base64_data
                }
            })
        
        # 构建请求体
        payload = {
            "contents": [{"parts": parts}],
            "generationConfig": {
                "responseModalities": ["TEXT", "IMAGE"],
                "imageConfig": {
                    "aspectRatio": aspect_ratio,
                    "imageSize": image_size
                }
            }
        }
        
        # 发送请求
        headers = {"Content-Type": "application/json"}
        params = {"key": self.api_key}
        
        # 设置超时时间（如果未指定，使用默认值600秒）
        request_timeout = timeout if timeout is not None else 600
        
        response = self.session.post(url, json=payload, params=params, headers=headers, timeout=request_timeout)
        response.raise_for_status()
        
        return response.json()
    
    def save_image(
        self,
        response_data: Dict[str, Any],
        output_dir: str = "temp",
        filename: Optional[str] = None
    ) -> List[str]:
        """
        保存生成的图片到本地
        
        Args:
            response_data: create_image() 返回的响应数据
            output_dir: 输出目录，默认 "temp"
            filename: 自定义文件名（不含扩展名），默认使用时间戳
        
        Returns:
            保存的图片文件路径列表
        """
        saved_files = []
        output_path = Path(output_dir)
        output_path.mkdir(parents=True, exist_ok=True)
        
        candidates = response_data.get('candidates', [])
        if not candidates:
            raise ValueError("响应中没有找到候选结果")
        
        for idx, candidate in enumerate(candidates):
            parts = candidate.get('content', {}).get('parts', [])
            image_count = 0
            
            for part in parts:
                base64_data = None
                mime_type = 'image/png'
                
                # 解析不同格式的图片数据
                if 'inlineData' in part:
                    inline_data = part['inlineData']
                    mime_type = inline_data.get('mimeType', 'image/png')
                    base64_data = inline_data.get('data', '')
                elif 'text' in part:
                    # 检查 Markdown 格式的图片
                    text_content = part['text']
                    pattern = r'!\[.*?\]\(data:image/([^;]+);base64,([^\)]+)\)'
                    matches = re.findall(pattern, text_content)
                    
                    for match_mime, match_data in matches:
                        mime_type = f'image/{match_mime}'
                        base64_data = match_data
                        
                        # 保存图片
                        self._save_image_file(base64_data, mime_type, output_path, 
                                             filename, idx, image_count, saved_files)
                        image_count += 1
                    continue
                
                if base64_data:
                    self._save_image_file(base64_data, mime_type, output_path, 
                                         filename, idx, image_count, saved_files)
                    image_count += 1
        
        if not saved_files:
            raise ValueError("响应中没有找到图片数据")
        
        return saved_files
    
    def create_video(
        self,
        prompt: str,
        image_path: Optional[str] = None,
        model: str = "sora-2-pro",
        seconds: Optional[int] = None,
        duration: Optional[int] = None,
        size: Optional[str] = None,
        width: Optional[int] = None,
        height: Optional[int] = None
    ) -> Dict[str, Any]:
        """
        创建视频生成任务 - 支持文生视频和图生视频
        
        Args:
            prompt: 视频生成提示词，例如："让他跳舞"
            image_path: 参考图片路径（本地文件或URL），可选。如果提供则为图生视频，否则为文生视频
            model: 模型名称，默认 "sora-2-pro"
            seconds: 视频时长（秒），例如：8。如果未提供，将使用 duration 参数
            duration: 视频时长（秒），默认 8。如果提供了 seconds，则忽略此参数
            size: 视频尺寸，例如："1280x720" 或 "16:9"。如果提供，则忽略 width/height
            width: 视频宽度，默认 1280。仅在未提供 size 时使用
            height: 视频高度，默认 720。仅在未提供 size 时使用
        
        Returns:
            包含视频任务信息的字典，包含任务ID等
        """
        url = f"{self.base_url}/v1/video/generations"
        
        # 确定时长参数（优先使用 seconds，其次 duration）
        video_duration = seconds if seconds is not None else (duration if duration is not None else 8)
        
        # 构建JSON请求体
        payload = {
            'model': model,
            'prompt': prompt,
            'seconds': str(video_duration)  # API通常期望字符串格式
        }
        
        # 确定尺寸参数（优先使用 size，其次 width/height）
        # 注意：sora-2 模型推荐使用 1280x720，不支持 1920x1080
        if size:
            video_size = size
        else:
            # 默认使用 sora 模型推荐的尺寸
            video_width = width if width is not None else 1280
            video_height = height if height is not None else 720
            video_size = f"{video_width}x{video_height}"
        
        # 处理图片（图生视频）
        headers = {
            'Authorization': f'Bearer {self.api_key}'
        }
        
        if image_path:
            if image_path.startswith(('http://', 'https://')):
                # 图片URL - 使用 JSON 格式
                payload['size'] = video_size
                payload['image'] = image_path
                headers['Content-Type'] = 'application/json'
                response = self.session.post(url, json=payload, headers=headers, timeout=300)
            else:
                # 本地文件 - 使用 multipart/form-data 格式
                image_file = Path(image_path)
                if not image_file.exists():
                    raise FileNotFoundError(f"图片文件不存在: {image_path}")
                
                # 构建 multipart/form-data 数据
                data = {
                    'model': model,
                    'prompt': prompt,
                    'seconds': str(video_duration),
                    'size': video_size
                }
                
                # 准备文件上传
                with open(image_file, 'rb') as f:
                    files = {
                        'image': (image_file.name, f, self._get_mime_type(image_file))
                    }
                    response = self.session.post(url, data=data, files=files, headers=headers, timeout=300)
        else:
            # 文生视频 - 使用 JSON 格式
            payload['size'] = video_size
            headers['Content-Type'] = 'application/json'
            response = self.session.post(url, json=payload, headers=headers, timeout=300)
        
        # 详细的错误处理
        try:
            response.raise_for_status()
        except requests.HTTPError as e:
            print(f"请求失败 - 状态码: {response.status_code}")
            print(f"请求URL: {url}")
            print(f"请求体: {payload}")
            try:
                error_detail = response.json()
                print(f"错误详情: {error_detail}")
            except:
                print(f"响应内容: {response.text}")
            raise
        
        return response.json()
    
    def get_video_status(self, video_id: str) -> Dict[str, Any]:
        """
        查询视频任务状态
        
        Args:
            video_id: 视频任务ID（从 create_video() 返回的 id）
        
        Returns:
            包含视频任务详细信息的字典，包含状态、进度等信息
        """
        url = f"{self.base_url}/v1/video/generations/{video_id}"
        headers = {'Authorization': f'Bearer {self.api_key}'}
        
        response = self.session.get(url, headers=headers)
        response.raise_for_status()
        
        return response.json()
    
    def download_video(
        self,
        video_id: str,
        output_dir: str = "temp",
        filename: Optional[str] = None,
        wait_for_completion: bool = True,
        check_interval: int = 5,
        timeout: int = 600
    ) -> str:
        """
        下载生成的视频
        
        Args:
            video_id: 视频任务ID
            output_dir: 输出目录，默认 "temp"
            filename: 自定义文件名（不含扩展名），默认使用任务ID
            wait_for_completion: 是否等待视频生成完成，默认 True
            check_interval: 轮询检查间隔（秒），默认 5
            timeout: 超时时间（秒），默认 600（10分钟）
        
        Returns:
            下载后的视频文件路径
        """
        # 等待视频生成完成
        status_info = None
        if wait_for_completion:
            start_time = time.time()
            print(f"等待视频生成完成 (任务ID: {video_id})...")
            
            while True:
                if time.time() - start_time > timeout:
                    raise TimeoutError(f"等待视频生成超时 ({timeout}秒)")
                
                status_info = self.get_video_status(video_id)
                status = status_info.get('status', '')
                progress = status_info.get('progress', '0')
                
                elapsed_time = int(time.time() - start_time)
                print(f"状态: {status}, 进度: {progress}% (已等待: {elapsed_time}秒)")
                
                if status == 'completed':
                    print("视频生成完成！")
                    break
                elif status == 'failed':
                    raise ValueError(f"视频生成失败: {status_info.get('error', '未知错误')}")
                
                time.sleep(check_interval)
        
        # 下载视频
        output_path = Path(output_dir)
        output_path.mkdir(parents=True, exist_ok=True)
        
        if not filename:
            filename = video_id.replace(':', '_').replace('/', '_')
        
        file_path = output_path / f"{filename}.mp4"
        
        print(f"开始下载视频到: {file_path}")
        
        # 尝试从状态响应中获取下载URL，如果没有则使用默认端点
        if not status_info:
            status_info = self.get_video_status(video_id)
        download_url = status_info.get('url') or status_info.get('video_url')
        
        if download_url:
            # 使用状态响应中的下载URL
            url = download_url
            headers = {'Authorization': f'Bearer {self.api_key}'}
        else:
            # 使用默认的下载端点
            url = f"{self.base_url}/v1/video/generations/{video_id}/content"
            headers = {'Authorization': f'Bearer {self.api_key}'}
        
        response = self.session.get(url, headers=headers, stream=True)
        response.raise_for_status()
        
        # 保存文件
        total_size = int(response.headers.get('content-length', 0))
        downloaded_size = 0
        
        with open(file_path, 'wb') as f:
            for chunk in response.iter_content(chunk_size=8192):
                if chunk:
                    f.write(chunk)
                    downloaded_size += len(chunk)
                    if total_size > 0:
                        progress = (downloaded_size / total_size) * 100
                        print(f"下载进度: {progress:.1f}%", end='\r')
        
        response.close()
        print(f"\n视频下载完成: {file_path}")
        return str(file_path)
    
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
    
    def _save_image_file(self, base64_data: str, mime_type: str, output_path: Path,
                         filename: Optional[str], idx: int, image_count: int, 
                         saved_files: List[str]):
        """保存单张图片文件"""
        # 清理 base64 字符串
        base64_data = base64_data.strip()
        if base64_data.startswith('data:'):
            base64_data = base64_data.split(',', 1)[1] if ',' in base64_data else base64_data
        
        # 确定文件扩展名
        extension = '.png'
        if 'jpeg' in mime_type.lower() or 'jpg' in mime_type.lower():
            extension = '.jpg'
        elif 'webp' in mime_type.lower():
            extension = '.webp'
        elif 'gif' in mime_type.lower():
            extension = '.gif'
        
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
        print(f"图片已保存到: {file_path}")
    
    def close(self):
        """关闭会话和连接池"""
        if hasattr(self, 'session'):
            self.session.close()
    
    def __enter__(self):
        """支持上下文管理器"""
        return self
    
    def __exit__(self, exc_type, exc_val, exc_tb):
        """退出上下文管理器时自动关闭连接池"""
        self.close()
        return False


if __name__ == "__main__":
    # 测试示例
    client = WarfoxChatClient()
    output_dir = "temp/warfox"
    
    # ========== 测试1: 多图生图 ==========
    try:
        print("=" * 50)
        print("测试1: 多图生图")
        print("=" * 50)
        
        image_response = client.create_image(
            prompt="图1的小猫和图2的人在海边玩耍",
            reference_images=["data/test1.png", "data/test2.jpg"],
            aspect_ratio="9:16",
            image_size="2K"
        )
        
        saved_images = client.save_image(
            response_data=image_response,
            output_dir=output_dir,
            filename="multi_image"
        )
        print(f"\n✅ 图片已保存: {saved_images}\n")
        
    except Exception as e:
        print(f"\n❌ 多图生图测试失败: {e}\n")
        import traceback
        traceback.print_exc()
    
    # # ========== 测试2: 图生视频 ==========
    # try:
    #     print("=" * 50)
    #     print("测试2: 图生视频 (sora-2-pro, 1080p, 8s)")
    #     print("=" * 50)
        
    #     video_result = client.create_video(
    #         prompt="让他跳舞",
    #         image_path="data/test2.jpg",
    #         model="sora-2-pro",
    #         duration=8,
    #         size="1280x720"  # sora-2 模型推荐尺寸
    #     )
        
    #     print(f"\n✅ 视频任务创建成功！")
    #     print(f"📋 任务ID: {video_result.get('id')}")
    #     print(f"📊 状态: {video_result.get('status')}\n")
        
    #     video_path = client.download_video(
    #         video_id=video_result['id'],
    #         output_dir=output_dir,
    #         filename="sora2pro_video",
    #         wait_for_completion=True,
    #         check_interval=5,
    #         timeout=600
    #     )
    #     print(f"\n✅ 视频已保存: {video_path}\n")
        
    # except Exception as e:
    #     print(f"\n❌ 图生视频测试失败: {e}\n")
    #     import traceback
    #     traceback.print_exc()
    
    # client.close()
