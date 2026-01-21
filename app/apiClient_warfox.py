import os
import requests
from requests.adapters import HTTPAdapter
from typing import Optional, Dict, Any, List
from pathlib import Path
from dotenv import load_dotenv
import time
import base64
import re
import json
from datetime import datetime

# 加载环境变量
load_dotenv()


class WarfoxChatClient:
    """Warfox文本聊天API客户端 - 兼容Gemini API格式"""
    
    def __init__(self, api_key: Optional[str] = None, base_url: Optional[str] = None):
        """
        初始化API客户端
        
        Args:
            api_key: API密钥（可选，默认从环境变量 WARFOX_API_KEY 读取）
            base_url: API基础URL（可选，默认从环境变量 WARFOX_API_BASE_URL 读取）
        
        Raises:
            ValueError: 当未提供 api_key 且环境变量中也未设置时
        """
        # 优先使用传入的参数，否则从环境变量读取
        self.api_key = api_key or os.getenv('WARFOX_API_KEY')
        self.base_url = (base_url or os.getenv('WARFOX_API_BASE_URL', 'https://api.example.com')).rstrip('/')
        
        if not self.api_key:
            raise ValueError(
                "API key is required. Please provide it via:\n"
                "1. The 'api_key' parameter, or\n"
                "2. Set the 'WARFOX_API_KEY' environment variable in .env file"
            )
        
        # 创建会话对象，使用连接池复用TCP连接
        self.session = requests.Session()
        
        # 配置HTTP适配器（连接池）
        adapter = HTTPAdapter(
            pool_connections=100,  # 连接池数量（支持高并发）
            pool_maxsize=100,      # 连接池最大连接数
            pool_block=False       # 连接池满时不阻塞，而是创建新连接
        )
        
        # 将适配器挂载到session
        self.session.mount('http://', adapter)
        self.session.mount('https://', adapter)
    
    def chat(
        self,
        message: str,
        model: str = "gemini-2.5-pro",
        generation_config: Optional[Dict[str, Any]] = None,
        contents: Optional[List[Dict[str, Any]]] = None
    ) -> Dict[str, Any]:
        """
        使用Warfox提供的Gemini兼容API进行文本聊天
        
        Args:
            message: 用户消息文本，例如："你好，请介绍一下你自己"
            model: 模型名称，默认 "gemini-2.5-pro"
                   可选模型: "gemini-2.5-pro", "gemini-2.0-flash", "gemini-1.5-pro" 等
            generation_config: 生成配置（可选），例如：
                {
                    "temperature": 0.7,
                    "maxOutputTokens": 2048,
                    "topP": 0.9,
                    "topK": 40
                }
            contents: 完整的对话历史（可选），如果提供则忽略 message 参数
                格式: [
                    {"role": "user", "parts": [{"text": "消息1"}]},
                    {"role": "model", "parts": [{"text": "回复1"}]},
                    {"role": "user", "parts": [{"text": "消息2"}]}
                ]
        
        Returns:
            包含生成结果的字典，格式：
            {
                "candidates": [
                    {
                        "content": {
                            "parts": [{"text": "AI的回复内容"}],
                            "role": "model"
                        },
                        "finishReason": "STOP",
                        "safetyRatings": [...]
                    }
                ],
                "usageMetadata": {
                    "promptTokenCount": 10,
                    "candidatesTokenCount": 20,
                    "totalTokenCount": 30
                }
            }
        
        Raises:
            requests.RequestException: 当API请求失败时
        """
        # 构建请求URL
        url = f"{self.base_url}/v1beta/models/{model}:generateContent"
        
        # 构建请求体
        if contents is None:
            contents = [
                {
                    "role": "user",
                    "parts": [
                        {
                            "text": message
                        }
                    ]
                }
            ]
        
        payload = {
            "contents": contents
        }
        
        # 添加生成配置（如果提供）
        if generation_config is not None:
            payload["generationConfig"] = generation_config
        
        # 构建查询参数（key作为query参数）
        params = {
            "key": self.api_key
        }
        
        # 设置请求头
        headers = {
            "Content-Type": "application/json"
        }
        
        # 发送POST请求
        response = self.session.post(url, json=payload, params=params, headers=headers)
        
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
                error_msg = f"API错误: {error_data}"
            except:
                error_msg = f"API错误: {response.text}"
            raise requests.HTTPError(error_msg, response=response) from e
        
        return response.json()
    
    def extract_text(self, response_data: Dict[str, Any]) -> str:
        """
        从Warfox聊天响应中提取文本内容
        
        Args:
            response_data: chat() 方法返回的响应数据
        
        Returns:
            提取的文本内容
        
        Raises:
            ValueError: 当响应中没有找到文本内容时
        """
        try:
            candidates = response_data.get('candidates', [])
            if not candidates:
                raise ValueError("响应中没有找到候选结果")
            
            # 获取第一个候选结果
            first_candidate = candidates[0]
            content = first_candidate.get('content', {})
            parts = content.get('parts', [])
            
            # 提取所有文本部分
            texts = []
            for part in parts:
                if 'text' in part:
                    texts.append(part['text'])
            
            if not texts:
                raise ValueError("响应中没有找到文本内容")
            
            return ''.join(texts)
        except Exception as e:
            raise ValueError(f"解析响应失败: {str(e)}")
    
    def create_image(
        self,
        prompt: str,
        model: str = "gemini-3-pro-image-preview",
        response_modalities: Optional[List[str]] = None,
        reference_images: Optional[List[str]] = None,
        generation_config: Optional[Dict[str, Any]] = None
    ) -> Dict[str, Any]:
        """
        使用Warfox提供的Gemini兼容API生成图片（支持文生图和图生图）
        
        Args:
            prompt: 图片生成提示词，例如："一只戴着礼帽的飞猪在未来科幻城市上空飞翔"
            model: 模型名称，默认 "gemini-3-pro-image-preview"
                   可选模型: "gemini-3-pro-image-preview", "gemini-2.5-flash-image" 等
            response_modalities: 响应模式列表，默认 ["TEXT", "IMAGE"]
            reference_images: 参考图片路径列表（可选），用于图生图
                - 支持本地文件路径，例如: ["image1.png", "image2.jpg"]
                - 支持图片URL，例如: ["https://example.com/image.jpg"]
                - 支持混合使用本地路径和URL
                - 如果提供，将进行图生图；否则为纯文生图
            generation_config: 生成配置（可选），例如：
                {
                    "imageConfig": {
                        "aspectRatio": "9:16",  # 图片宽高比
                        "imageSize": "2k"       # 图片尺寸
                    }
                }
        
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
        
        使用示例:
            # 文生图
            response = client.create_image(
                prompt="一只可爱的猫咪",
                model="gemini-2.5-flash-image"
            )
            
            # 图生图（单张参考图）
            response = client.create_image(
                prompt="把这个人物放到海边",
                model="gemini-2.5-flash-image",
                reference_images=["person.png"]
            )
            
            # 图生图（多张参考图）
            response = client.create_image(
                prompt="把这两张图片里的人物合成到一起，在海边跳舞",
                model="gemini-2.5-flash-image",
                reference_images=["person1.png", "person2.jpg"]
            )
        
        Raises:
            FileNotFoundError: 当参考图片文件不存在时
            requests.RequestException: 当API请求失败时
        """
        if response_modalities is None:
            response_modalities = ["TEXT", "IMAGE"]
        
        # 构建请求URL
        url = f"{self.base_url}/v1beta/models/{model}:generateContent"
        
        # 构建消息parts列表
        parts = []
        
        # 添加文本提示词
        parts.append({
            "text": prompt
        })
        
        # 如果提供了参考图片，添加到parts中
        if reference_images:
            for image_path in reference_images:
                # 判断是URL还是本地文件路径
                if image_path.startswith(('http://', 'https://')):
                    # 图片URL - 需要下载并转换为base64（使用连接池）
                    try:
                        img_response = self.session.get(image_path, timeout=30)
                        img_response.raise_for_status()
                        image_data = img_response.content
                        
                        # 从Content-Type获取MIME类型
                        content_type = img_response.headers.get('Content-Type', 'image/png')
                        mime_type = content_type.split(';')[0].strip()
                        
                        # 编码为base64
                        base64_data = base64.b64encode(image_data).decode('utf-8')
                        
                        parts.append({
                            "inline_data": {
                                "mime_type": mime_type,
                                "data": base64_data
                            }
                        })
                    except Exception as e:
                        raise ValueError(f"无法加载图片URL '{image_path}': {str(e)}")
                else:
                    # 本地文件路径
                    image_file = Path(image_path)
                    if not image_file.exists():
                        raise FileNotFoundError(f"参考图片文件不存在: {image_path}")
                    
                    # 读取图片并转换为base64
                    mime_type = self._get_mime_type(image_file)
                    with open(image_file, 'rb') as f:
                        image_data = f.read()
                        base64_data = base64.b64encode(image_data).decode('utf-8')
                    
                    parts.append({
                        "inline_data": {
                            "mime_type": mime_type,
                            "data": base64_data
                        }
                    })
        
        # 构建请求体
        gen_config = {
            "responseModalities": response_modalities
        }
        
        # 添加额外的生成配置（如果提供）
        if generation_config:
            gen_config.update(generation_config)
        

       
        payload = {
            "contents": [
                {
                    "parts": parts
                }
            ],
            "generationConfig": gen_config
        }
        
        # 构建查询参数（key作为query参数）
        params = {
            "key": self.api_key
        }
        
        # 设置请求头
        headers = {
            "Content-Type": "application/json"
        }
        
        # 生成curl命令用于调试
        self._save_curl_command_for_image(url, payload, params, headers)
        
        # 发送POST请求
        response = self.session.post(url, json=payload, params=params, headers=headers)
        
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
                error_msg = f"API错误: {error_data}"
            except:
                error_msg = f"API错误: {response.text}"
            raise requests.HTTPError(error_msg, response=response) from e
        
        return response.json()
    
    def save_image(
        self,
        response_data: Dict[str, Any],
        output_dir: str = "temp",
        filename: Optional[str] = None
    ) -> List[str]:
        """
        从Warfox图片生成响应中保存图片到本地
        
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
                # 兼容多种格式：inlineData、直接的 image 字段、以及 Markdown 格式的文本
                base64_data = None
                mime_type = 'image/png'
                
                if 'inlineData' in part:
                    # 标准 Gemini 格式
                    inline_data = part['inlineData']
                    mime_type = inline_data.get('mimeType', 'image/png')
                    base64_data = inline_data.get('data', '')
                elif 'image' in part:
                    # gemini-3-pro-image-preview 可能使用的格式
                    image_data = part['image']
                    if isinstance(image_data, str):
                        # 直接是 base64 字符串
                        base64_data = image_data
                        mime_type = 'image/png'
                    elif isinstance(image_data, dict):
                        # 字典格式
                        base64_data = image_data.get('data', '') or image_data.get('bytes', '')
                        mime_type = image_data.get('mimeType', 'image/png')
                elif 'text' in part:
                    # 检查文本中是否包含 Markdown 格式的图片
                    text_content = part['text']
                    # 匹配 Markdown 图片格式: ![image](data:image/xxx;base64,...)
                    markdown_image_pattern = r'!\[.*?\]\(data:image/([^;]+);base64,([^\)]+)\)'
                    matches = re.findall(markdown_image_pattern, text_content)
                    
                    if matches:
                        # 找到 Markdown 格式的图片，提取所有匹配项
                        for match_mime, match_data in matches:
                            try:
                                # 确定 MIME 类型和扩展名
                                mime_type = f'image/{match_mime}'
                                base64_data = match_data
                                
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
                                    file_name = f"warfox_image_{timestamp}_{idx}_{image_count}{extension}"
                                
                                file_path = output_path / file_name
                                
                                # 解码并保存图片
                                image_data = base64.b64decode(base64_data)
                                with open(file_path, 'wb') as f:
                                    f.write(image_data)
                                
                                saved_files.append(str(file_path))
                                image_count += 1
                                print(f"图片已保存到: {file_path}")
                                
                            except Exception as e:
                                print(f"警告: 从 Markdown 文本中保存图片失败 - {str(e)}")
                                continue
                        # 如果已经处理了 Markdown 图片，继续下一个 part
                        continue
                    else:
                        # 文本中没有图片，跳过
                        continue
                
                if base64_data:
                    try:
                        # 清理 base64 字符串（移除可能的前缀和空白字符）
                        base64_data = base64_data.strip()
                        if base64_data.startswith('data:'):
                            # 移除 data:image/png;base64, 前缀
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
                            file_name = f"warfox_image_{timestamp}_{idx}_{image_count}{extension}"
                        
                        file_path = output_path / file_name
                        
                        # 解码并保存图片
                        image_data = base64.b64decode(base64_data)
                        with open(file_path, 'wb') as f:
                            f.write(image_data)
                        
                        saved_files.append(str(file_path))
                        image_count += 1
                        print(f"图片已保存到: {file_path}")
                        
                    except Exception as e:
                        print(f"警告: 保存图片失败 - {str(e)}")
                        # 如果是 base64 解码错误，尝试打印前100个字符用于调试
                        if len(base64_data) > 0:
                            print(f"Base64 数据预览: {base64_data[:100]}...")
                        continue
        
        if not saved_files:
            raise ValueError("响应中没有找到图片数据")
        
        return saved_files
    
    def chat_stream(
        self,
        message: str,
        model: str = "gemini-2.5-pro",
        generation_config: Optional[Dict[str, Any]] = None,
        contents: Optional[List[Dict[str, Any]]] = None
    ):
        """
        使用Warfox提供的Gemini兼容API进行流式文本聊天
        
        Args:
            message: 用户消息文本
            model: 模型名称，默认 "gemini-2.5-pro"
            generation_config: 生成配置（可选）
            contents: 完整的对话历史（可选）
        
        Yields:
            生成的文本片段
        
        Raises:
            requests.RequestException: 当API请求失败时
        """
        # 构建请求URL（流式端点）
        url = f"{self.base_url}/v1beta/models/{model}:streamGenerateContent"
        
        # 构建请求体
        if contents is None:
            contents = [
                {
                    "role": "user",
                    "parts": [
                        {
                            "text": message
                        }
                    ]
                }
            ]
        
        payload = {
            "contents": contents
        }
        
        # 添加生成配置（如果提供）
        if generation_config is not None:
            payload["generationConfig"] = generation_config
        
        # 构建查询参数
        params = {
            "key": self.api_key,
            "alt": "sse"  # 使用SSE格式
        }
        
        # 设置请求头
        headers = {
            "Content-Type": "application/json"
        }
        
        # 发送POST请求（流式）
        response = self.session.post(url, json=payload, params=params, headers=headers, stream=True)
        
        # 检查响应状态
        try:
            response.raise_for_status()
        except requests.HTTPError as e:
            print(f"请求失败 - 状态码: {response.status_code}")
            print(f"响应内容: {response.text}")
            raise
        
        # 解析SSE流
        import json
        for line in response.iter_lines():
            if line:
                line = line.decode('utf-8')
                if line.startswith('data: '):
                    data_str = line[6:]  # 移除 'data: ' 前缀
                    try:
                        data = json.loads(data_str)
                        # 提取文本内容
                        candidates = data.get('candidates', [])
                        if candidates:
                            content = candidates[0].get('content', {})
                            parts = content.get('parts', [])
                            for part in parts:
                                if 'text' in part:
                                    yield part['text']
                    except json.JSONDecodeError:
                        continue
    
    def create_video(
        self,
        prompt: str,
        model: str = "sora-2",
        input_reference: Optional[str] = None,
        seconds: str = "4",
        size: str = "720x1280",
        watermark: Optional[str] = None,
        private: Optional[str] = None,
        character_url: Optional[str] = None,
        character_timestamps: Optional[str] = None,
        use_bearer_auth: bool = True,
        stream: bool = False
    ) -> Dict[str, Any]:
        """
        创建视频任务（图生视频/文生视频）- OpenAI兼容的视频生成接口
        
        注意: veo3.1 系列模型使用不同的 API 格式（/v1/chat/completions），会自动检测并切换
        
        API 端点说明:
        - sora-2 系列: 使用 OpenAI 兼容的 /v1/videos 端点（multipart/form-data）
          参考文档: https://platform.openai.com/docs/api-reference/videos/create
        - veo3.1 系列: 使用 /v1/chat/completions 端点（JSON格式，OpenAI Chat Completions格式）
        
        Args:
            prompt: 视频生成提示词（必需），例如："A calico cat playing a piano on stage"
            model: 模型名称（可选），默认 "sora-2"
                - sora-2 系列: "sora-2", "sora-2-pro", "sora-2-all" (使用 /v1/videos)
                - veo3 系列: "veo3", "veo3.1", "veo3.1-pro" (使用 /v1/chat/completions)
            input_reference: 参考图片的本地文件路径或图片URL（可选）
                - 如果提供，则为图生视频 (Image-to-Video)
                - 如果不提供，则为文生视频 (Text-to-Video)
                - veo3.1: 支持本地文件路径（会自动转换为base64）或图片URL
            seconds: 视频时长（可选），默认 "4"
                - OpenAI标准允许值: "4", "8", "12"
            size: 视频尺寸（可选），默认 "720x1280"
                - OpenAI标准允许值: "720x1280", "1280x720", "1024x1792", "1792x1024"
            watermark: 是否添加水印（可选，Warfox特有参数，仅sora-2支持）
            private: 是否私有（可选，Warfox特有参数，仅sora-2支持）
            character_url: 角色视频URL（可选，Warfox特有参数，仅sora-2支持）
            character_timestamps: 角色时间戳，例如："1,3"（可选，Warfox特有参数，仅sora-2支持）
            use_bearer_auth: 是否使用Bearer token认证（默认True，符合OpenAI标准）
            stream: 是否使用流式响应（默认False，仅veo3.1支持）
        
        Returns:
            包含视频任务信息的字典:
            - sora-2 格式:
                {
                    "id": "任务ID",
                    "object": "video",
                    "model": "模型名称",
                    "status": "queued",
                    "progress": 0,
                    "created_at": 时间戳,
                    "size": "视频尺寸",
                    "seconds": "视频时长"
                }
            - veo3.1 格式（chat/completions响应）:
                {
                    "id": "chatcmpl-xxx",
                    "object": "chat.completion",
                    "created": 时间戳,
                    "model": "veo3.1",
                    "choices": [{
                        "index": 0,
                        "message": {
                            "role": "assistant",
                            "content": "视频任务ID或相关信息"
                        },
                        "finish_reason": "stop"
                    }]
                }
                注意: veo3.1 的响应中，视频任务ID可能在 message.content 中，需要使用 
                extract_video_id_from_veo3_response() 方法提取
        
        使用示例:
            # veo3.1 图生视频（使用本地图片）
            response = client.create_video(
                prompt="让他跳舞",
                model="veo3.1",
                input_reference="data/test1.png",
                use_bearer_auth=True
            )
            video_id = client.extract_video_id_from_veo3_response(response)
            video_path = client.download_video(video_id, use_bearer_auth=True)
            
            # veo3.1 图生视频（使用图片URL）
            response = client.create_video(
                prompt="让他跳舞",
                model="veo3.1",
                input_reference="https://example.com/image.jpg",
                use_bearer_auth=True
            )
            
            # sora-2 图生视频（原有格式）
            response = client.create_video(
                prompt="A cat playing piano",
                model="sora-2",
                input_reference="data/test1.png",
                seconds="8",
                size="1280x720",
                use_bearer_auth=True
            )
            video_path = client.download_video(response['id'], use_bearer_auth=True)
        
        Raises:
            FileNotFoundError: 当参考图片文件不存在时
            requests.RequestException: 当API请求失败时
        """
        # 检测是否为 veo3 系列模型
        if self._is_veo3_model(model):
            return self._create_video_veo3(
                prompt=prompt,
                model=model,
                input_reference=input_reference,
                stream=stream,
                use_bearer_auth=use_bearer_auth
            )
        else:
            # sora-2 系列使用原有的 /v1/videos API
            return self._create_video_sora2(
                prompt=prompt,
                model=model,
                input_reference=input_reference,
                seconds=seconds,
                size=size,
                watermark=watermark,
                private=private,
                character_url=character_url,
                character_timestamps=character_timestamps,
                use_bearer_auth=use_bearer_auth
            )
    
    def _create_video_sora2(
        self,
        prompt: str,
        model: str,
        input_reference: Optional[str],
        seconds: str,
        size: str,
        watermark: Optional[str],
        private: Optional[str],
        character_url: Optional[str],
        character_timestamps: Optional[str],
        use_bearer_auth: bool
    ) -> Dict[str, Any]:
        """
        sora-2 系列模型的视频创建方法（使用 OpenAI 兼容的 /v1/videos API）
        
        参考文档: https://platform.openai.com/docs/api-reference/videos/create
        
        接口格式: POST /v1/videos
        请求格式: multipart/form-data
        认证方式: Authorization: Bearer token (OpenAI标准)
        
        示例请求（curl格式）:
            curl https://api.openai.com/v1/videos \\
              -H "Authorization: Bearer $OPENAI_API_KEY" \\
              -F "model=sora-2" \\
              -F "prompt=A calico cat playing a piano on stage" \\
              -F "input_reference=@image.png"  # 可选，图生视频
              -F "seconds=8" \\
              -F "size=1280x720"
        """
        url = f"{self.base_url}/v1/videos"
        
        # 构建表单数据（OpenAI标准参数）
        data = {
            'model': model,
            'prompt': prompt,
            'seconds': seconds,
            'size': size
        }
        
        # 添加Warfox特有的可选参数（如果提供）
        if watermark is not None:
            data['watermark'] = watermark
        if private is not None:
            data['private'] = private
        if character_url is not None:
            data['character_url'] = character_url
        if character_timestamps is not None:
            data['character_timestamps'] = character_timestamps
        
        # 构建认证参数
        if use_bearer_auth:
            headers = {
                'Authorization': f'Bearer {self.api_key}'
            }
            params = None
        else:
            headers = {}
            params = {
                'key': self.api_key
            }
        
        # 如果提供了参考图片，则为图生视频
        if input_reference:
            image_path = Path(input_reference)
            if not image_path.exists():
                raise FileNotFoundError(f"参考图片文件不存在: {input_reference}")
            
            # 使用multipart/form-data上传文件
            with open(image_path, 'rb') as f:
                files = {
                    'input_reference': (image_path.name, f, self._get_mime_type(image_path))
                }
                
                # 发送multipart/form-data请求（增加超时时间，因为上传图片和创建任务可能需要时间）
                upload_headers = {k: v for k, v in headers.items() if k.lower() != 'content-type'}
                response = self.session.post(url, data=data, files=files, headers=upload_headers, params=params, timeout=300)  # 5分钟超时
        else:
            # 文生视频，不需要上传图片
            try:
                response = self.session.post(url, data=data, headers=headers, params=params, timeout=300)  # 5分钟超时
            except requests.RequestException:
                # 如果multipart失败，尝试JSON格式
                json_headers = headers.copy()
                json_headers['Content-Type'] = 'application/json'
                response = self.session.post(url, json=data, headers=json_headers, params=params, timeout=300)  # 5分钟超时
        
        # 检查响应状态
        try:
            response.raise_for_status()
        except requests.HTTPError as e:
            print(f"请求失败 - 状态码: {response.status_code}")
            print(f"请求URL: {response.url}")
            
            if response.status_code == 502:
                print("⚠️  502 Bad Gateway - 这通常是服务器端的问题，可能原因：")
                print("   1. 服务器暂时不可用或正在维护")
                print("   2. 网关/代理服务器配置问题")
                print("   3. 请求超时或服务器处理时间过长")
                print("   建议：稍后重试或联系API服务提供商")
            
            try:
                error_data = response.json()
                error_msg = f"API错误: {error_data}"
            except:
                error_text = response.text[:500] if len(response.text) > 500 else response.text
                error_msg = f"API错误: {error_text}"
            
            raise requests.HTTPError(error_msg, response=response) from e
        
        return response.json()
    
    def _create_video_veo3(
        self,
        prompt: str,
        model: str,
        input_reference: Optional[str],
        stream: bool,
        use_bearer_auth: bool
    ) -> Dict[str, Any]:
        """veo3 系列模型的视频创建方法（使用 /v1/chat/completions）"""
        url = f"{self.base_url}/v1/chat/completions"
        
        # 构建消息内容
        content = []
        
        # 如果提供了参考图片，添加图片到消息中
        if input_reference:
            # 判断是URL还是本地文件路径
            if input_reference.startswith(('http://', 'https://')):
                # 图片URL
                image_url = input_reference
            else:
                # 本地文件路径，转换为base64 data URL
                image_url = self._image_to_data_url(input_reference)
            
            content.append({
                "type": "image_url",
                "image_url": {
                    "url": image_url
                }
            })
        
        # 添加文本提示词
        content.append({
            "type": "text",
            "text": prompt
        })
        
        # 构建请求体（OpenAI Chat Completions 格式）
        payload = {
            "model": model,
            "stream": stream,
            "messages": [
                {
                    "role": "user",
                    "content": content
                }
            ]
        }
        
        # 构建认证参数
        if use_bearer_auth:
            headers = {
                'Authorization': f'Bearer {self.api_key}',
                'Content-Type': 'application/json'
            }
            params = None
        else:
            headers = {
                'Content-Type': 'application/json'
            }
            params = {
                'key': self.api_key
            }
        
        # 发送POST请求（增加超时时间，因为创建视频任务可能需要处理图片和初始化任务）
        response = self.session.post(url, json=payload, headers=headers, params=params, timeout=300)  # 5分钟超时
        
        # 检查响应状态
        try:
            response.raise_for_status()
        except requests.HTTPError as e:
            print(f"请求失败 - 状态码: {response.status_code}")
            print(f"请求URL: {response.url}")
            
            try:
                error_data = response.json()
                error_msg = f"API错误: {error_data}"
            except:
                error_text = response.text[:500] if len(response.text) > 500 else response.text
                error_msg = f"API错误: {error_text}"
            
            raise requests.HTTPError(error_msg, response=response) from e
        
        return response.json()
    
    def _save_curl_command_for_image(self, url: str, payload: Dict[str, Any], params: Dict[str, str], headers: Dict[str, str]):
        """
        保存curl命令到文件，用于调试图片生成请求
        
        Args:
            url: 请求URL
            payload: 请求体（包含图片base64数据）
            params: 查询参数
            headers: 请求头
        """
        try:
            # 创建调试目录
            debug_dir = Path("debug_curl")
            debug_dir.mkdir(exist_ok=True)
            
            # 生成时间戳文件名
            timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
            curl_file = debug_dir / f"image_request_{timestamp}.sh"
            json_file = debug_dir / f"image_payload_{timestamp}.json"
            
            # 保存payload到JSON文件（用于调试，包含完整数据）
            with open(json_file, 'w', encoding='utf-8') as f:
                json.dump(payload, f, ensure_ascii=False, indent=2)
            
            # 构建完整URL（带查询参数）
            from urllib.parse import urlencode
            full_url = f"{url}?{urlencode(params)}"
            
            # 创建一个不包含图片base64数据的简化payload（用于curl命令显示）
            simplified_payload = {
                "contents": [],
                "generationConfig": payload.get("generationConfig", {})
            }
            
            # 简化parts，移除base64数据
            for content in payload.get("contents", []):
                simplified_parts = []
                for part in content.get("parts", []):
                    if "text" in part:
                        simplified_parts.append({"text": part["text"]})
                    elif "inline_data" in part:
                        simplified_parts.append({
                            "inline_data": {
                                "mime_type": part["inline_data"].get("mime_type", ""),
                                "data": "[BASE64_IMAGE_DATA]"
                            }
                        })
                simplified_payload["contents"].append({"parts": simplified_parts})
            
            # 生成curl命令
            curl_command = f"""#!/bin/bash
# 图片生成API请求 - {timestamp}
# 完整payload数据保存在: {json_file}

curl -X POST '{full_url}' \\
  -H 'Content-Type: application/json' \\
  -d '{json.dumps(simplified_payload, ensure_ascii=False)}'

# 注意：
# 1. 实际请求中的图片数据已被替换为 [BASE64_IMAGE_DATA] 占位符
# 2. 完整的请求数据（包含base64图片）保存在 {json_file}
# 3. generationConfig 配置如下：
#    {json.dumps(payload.get('generationConfig', {}), ensure_ascii=False, indent=4)}
"""
            
            # 保存curl命令
            with open(curl_file, 'w', encoding='utf-8') as f:
                f.write(curl_command)
            
            # 设置文件为可执行（仅Unix系统）
            try:
                os.chmod(curl_file, 0o755)
            except:
                pass
            
            print(f"\n[调试] curl命令已保存到: {curl_file}")
            print(f"[调试] 完整payload已保存到: {json_file}")
            print(f"[调试] generationConfig: {json.dumps(payload.get('generationConfig', {}), ensure_ascii=False)}")
            
        except Exception as e:
            print(f"[警告] 保存curl命令失败: {e}")
    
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
    
    def _is_veo3_model(self, model: str) -> bool:
        """判断是否为 veo3 系列模型（使用 chat/completions API）"""
        veo3_models = ['veo3', 'veo3.1', 'veo3.1-pro']
        return any(veo3_model in model.lower() for veo3_model in veo3_models)
    
    def extract_video_id_from_veo3_response(self, response_data: Dict[str, Any]) -> Optional[str]:
        """
        从 veo3.1 的 chat/completions 响应中提取视频任务ID
        
        veo3.1 响应格式示例:
        {
            "choices": [{
                "message": {
                    "content": "> 任务ID: `veo3.1:4f7a8d5a-4dc4-4efe-8f9b-55a45a0b1052`\n..."
                }
            }]
        }
        
        Args:
            response_data: create_video() 方法返回的响应数据（veo3.1格式）
        
        Returns:
            视频任务ID（格式: veo3.1:xxxx-xxxx-xxxx-xxxx-xxxx），如果未找到则返回 None
        """
        try:
            choices = response_data.get('choices', [])
            if choices:
                message = choices[0].get('message', {})
                content = message.get('content', '')
                
                if isinstance(content, str):
                    # 使用正则表达式从 Markdown 文本中提取任务ID
                    # 匹配格式: veo3.1:xxxx-xxxx-xxxx-xxxx-xxxx 或 veo3:xxxx-xxxx-xxxx-xxxx-xxxx
                    # 可能在反引号中: `veo3.1:xxxx-xxxx-xxxx-xxxx-xxxx`
                    import re
                    
                    # 匹配 veo3 或 veo3.1 开头的任务ID（包含冒号和UUID格式）
                    pattern = r'(?:任务ID[：:]\s*)?`?(veo3(?:\.\d+)?:[a-f0-9\-]+)`?'
                    match = re.search(pattern, content, re.IGNORECASE)
                    if match:
                        video_id = match.group(1)
                        return video_id
                    
                    # 如果没有找到，尝试更宽松的匹配：直接匹配 veo3: 或 veo3.1: 开头的字符串
                    pattern2 = r'(veo3(?:\.\d+)?:[a-f0-9\-]{8,})'
                    match2 = re.search(pattern2, content, re.IGNORECASE)
                    if match2:
                        video_id = match2.group(1)
                        return video_id
                    
                    # 尝试解析JSON字符串（如果content是JSON格式）
                    try:
                        import json
                        content_json = json.loads(content)
                        if isinstance(content_json, dict):
                            video_id = content_json.get('id') or content_json.get('video_id')
                            if video_id:
                                return video_id
                    except:
                        pass
                
                # 尝试从响应中直接获取（某些API可能直接返回）
                video_id = response_data.get('id')
                if video_id and 'chatcmpl' not in str(video_id).lower():
                    return video_id
        except Exception as e:
            print(f"警告: 提取视频ID失败 - {str(e)}")
            import traceback
            traceback.print_exc()
        
        return None
    
    def _image_to_data_url(self, image_path: str) -> str:
        """
        将本地图片文件转换为 base64 data URL
        
        Args:
            image_path: 图片文件路径
            
        Returns:
            base64 data URL，格式: data:image/png;base64,...
        """
        image_file = Path(image_path)
        if not image_file.exists():
            raise FileNotFoundError(f"图片文件不存在: {image_path}")
        
        mime_type = self._get_mime_type(image_file)
        
        with open(image_file, 'rb') as f:
            image_data = f.read()
            base64_data = base64.b64encode(image_data).decode('utf-8')
        
        return f"data:{mime_type};base64,{base64_data}"
    
    def get_video_status(
        self,
        video_id: str,
        use_bearer_auth: bool = False
    ) -> Dict[str, Any]:
        """
        查询视频任务状态
        
        Args:
            video_id: 视频任务ID，例如："sora-2:1764641537-2ArndoqwgL"
            use_bearer_auth: 是否使用Bearer token认证（默认False，使用query参数传key）
        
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
        
        # 构建认证参数
        if use_bearer_auth:
            headers = {
                'Authorization': f'Bearer {self.api_key}'
            }
            params = None
        else:
            headers = {}
            params = {
                'key': self.api_key
            }
        
        response = self.session.get(url, headers=headers, params=params)
        
        try:
            response.raise_for_status()
        except requests.HTTPError as e:
            print(f"请求失败 - 状态码: {response.status_code}")
            print(f"响应内容: {response.text}")
            try:
                error_data = response.json()
                error_msg = f"API错误: {error_data}"
            except:
                error_msg = f"API错误: {response.text}"
            raise requests.HTTPError(error_msg, response=response) from e
        
        return response.json()
    
    def get_video_content(
        self,
        video_id: str,
        use_bearer_auth: bool = False
    ) -> requests.Response:
        """
        获取已完成视频任务的视频文件内容（视频文件流）
        
        此接口会代理返回视频文件流，适用于已完成的任务。
        
        Args:
            video_id: 视频任务ID，例如："sora-2:1764641537-2ArndoqwgL"
            use_bearer_auth: 是否使用Bearer token认证（默认False，使用query参数传key）
        
        Returns:
            requests.Response 对象，包含视频文件流
            - 可以通过 response.content 获取字节内容
            - 可以通过 response.iter_content() 迭代获取内容块
            - response.headers 包含 Content-Type、Content-Length 等信息
        
        Raises:
            requests.HTTPError: 当任务不存在、未完成或API请求失败时
        """
        url = f"{self.base_url}/v1/videos/{video_id}/content"
        
        # 构建认证参数
        if use_bearer_auth:
            headers = {
                'Authorization': f'Bearer {self.api_key}'
            }
            params = None
        else:
            headers = {}
            params = {
                'key': self.api_key
            }
        
        response = self.session.get(url, headers=headers, params=params, stream=True)
        
        try:
            response.raise_for_status()
        except requests.HTTPError as e:
            print(f"请求失败 - 状态码: {response.status_code}")
            # 对于流式响应，尝试读取错误信息（但限制大小）
            try:
                # 只读取前1KB来检查是否是JSON错误
                error_preview = response.content[:1024] if hasattr(response, 'content') else b''
                try:
                    import json
                    error_data = json.loads(error_preview.decode('utf-8', errors='ignore'))
                    error_msg = f"API错误: {error_data}"
                except:
                    error_msg = f"API错误: {error_preview.decode('utf-8', errors='ignore')[:500]}"
            except:
                error_msg = f"API错误: HTTP {response.status_code}"
            response.close()  # 关闭连接
            raise requests.HTTPError(error_msg, response=response) from e
        
        return response
    
    def download_video(
        self,
        video_id: str,
        output_dir: str = "temp",
        filename: Optional[str] = None,
        wait_for_completion: bool = True,
        check_interval: int = 5,
        timeout: Optional[int] = None,
        use_bearer_auth: bool = False,
        use_content_api: bool = True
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
            use_bearer_auth: 是否使用Bearer token认证（默认False，使用query参数传key）
            use_content_api: 是否使用 /content 接口下载（默认True），False则使用URL下载
        
        Returns:
            下载后的视频文件路径
        
        Raises:
            TimeoutError: 当设置了超时时间且等待超时时
            ValueError: 当视频生成失败或URL不可用时
            requests.RequestException: 当下载失败时
        """
        from urllib.parse import urlparse
        
        # 等待视频生成完成
        if wait_for_completion:
            start_time = time.time()
            print(f"等待视频生成完成 (任务ID: {video_id})...")
            
            while True:
                # 只有设置了超时时间才检查超时
                if timeout is not None and time.time() - start_time > timeout:
                    raise TimeoutError(f"等待视频生成超时 ({timeout}秒)")
                
                status_info = self.get_video_status(video_id, use_bearer_auth=use_bearer_auth)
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
            status_info = self.get_video_status(video_id, use_bearer_auth=use_bearer_auth)
            if status_info.get('status') != 'completed':
                raise ValueError(f"视频尚未完成生成，当前状态: {status_info.get('status')}")
        
        # 创建输出目录
        output_path = Path(output_dir)
        output_path.mkdir(parents=True, exist_ok=True)
        
        # 确定文件名和扩展名
        if not filename:
            filename = video_id.replace(':', '_').replace('/', '_')
        
        # 确定文件扩展名
        extension = '.mp4'  # 默认扩展名
        if use_content_api:
            # 尝试从 Content-Type 获取扩展名
            try:
                content_response = self.get_video_content(video_id, use_bearer_auth=use_bearer_auth)
                content_type = content_response.headers.get('Content-Type', '')
                if 'mp4' in content_type.lower():
                    extension = '.mp4'
                elif 'webm' in content_type.lower():
                    extension = '.webm'
                elif 'mov' in content_type.lower():
                    extension = '.mov'
                content_response.close()  # 关闭连接，稍后会重新请求
            except:
                pass  # 如果获取失败，使用默认扩展名
        
        # 构建完整的文件路径
        file_path = output_path / f"{filename}{extension}"
        
        # 下载视频
        print(f"开始下载视频到: {file_path}")
        
        if use_content_api:
            # 使用 /content 接口下载
            response = self.get_video_content(video_id, use_bearer_auth=use_bearer_auth)
        else:
            # 使用URL下载
            video_url = status_info.get('url') or status_info.get('video_url')
            if not video_url:
                raise ValueError("无法获取视频下载URL")
            
            # 从URL中获取扩展名
            parsed_url = urlparse(video_url)
            url_path = Path(parsed_url.path)
            if url_path.suffix:
                extension = url_path.suffix
                file_path = output_path / f"{filename}{extension}"
            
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
        
        response.close()  # 关闭连接
        print(f"\n视频下载完成: {file_path}")
        return str(file_path)
    
    def close(self):
        """
        关闭会话和连接池
        
        在不再需要使用客户端时调用此方法以释放资源。
        注意：关闭后，客户端将无法再使用。
        """
        if hasattr(self, 'session'):
            self.session.close()
    
    def __enter__(self):
        """支持上下文管理器（with语句）"""
        return self
    
    def __exit__(self, exc_type, exc_val, exc_tb):
        """退出上下文管理器时自动关闭连接池"""
        self.close()
        return False


if __name__ == "__main__":
    # 测试示例 - 从环境变量读取配置
    # 请确保在 .env 文件中配置了 WARFOX_API_KEY 和 WARFOX_API_BASE_URL
    
    client = WarfoxChatClient()  # 从环境变量读取配置
    
    # ========== 示例1: 文生图（纯文本生成图片） ==========
    # try:
    #     print("=" * 50)
    #     print("示例1: 文生图（纯文本生成图片）")
    #     print("=" * 50)
        
    #     image_response = client.create_image(
    #         prompt="一只戴着礼帽、长着翅膀的3D渲染小猪在充满绿色植物的快乐未来科幻城市上空飞翔",
    #         model="gemini-3-pro-image-preview"
    #     )
    #     print("图片生成完成，正在保存...")
        
    #     # 保存响应 JSON 到文件
    #     import json
    #     output_dir = "temp/warfox"
    #     Path(output_dir).mkdir(parents=True, exist_ok=True)
    #     json_filename = f"{output_dir}/warfox_response_{time.strftime('%Y%m%d_%H%M%S')}.json"
    #     with open(json_filename, 'w', encoding='utf-8') as f:
    #         json.dump(image_response, f, ensure_ascii=False, indent=2)
    #     print(f"响应 JSON 已保存到: {json_filename}")
        
    #     # 保存生成的图片
    #     saved_images = client.save_image(
    #         response_data=image_response,
    #         output_dir=output_dir,
    #         filename="warfox_text_to_image"
    #     )
    #     print(f"\n✅ 图片已保存: {saved_images}")
        
    # except Exception as e:
    #     print(f"\n❌ 文生图测试失败: {e}")
    #     import traceback
    #     traceback.print_exc()
    
    # ========== 示例1-2: 图生图（基于参考图生成） ==========
    # try:
    #     print("\n" + "=" * 50)
    #     print("示例1-2: 图生图（基于参考图生成）")
    #     print("=" * 50)
        
    #     # 单张参考图示例
    #     image_response = client.create_image(
    #         prompt="把这个人物放到海边，阳光明媚的场景",
    #         model="gemini-2.5-flash-image",
    #         reference_images=["data/test1.png"]
    #     )
    #     print("图片生成完成，正在保存...")
        
    #     # 保存生成的图片
    #     output_dir = "temp/warfox"
    #     saved_images = client.save_image(
    #         response_data=image_response,
    #         output_dir=output_dir,
    #         filename="warfox_image_to_image_single"
    #     )
    #     print(f"\n✅ 图片已保存: {saved_images}")
        
    # except Exception as e:
    #     print(f"\n❌ 图生图测试失败: {e}")
    #     import traceback
    #     traceback.print_exc()
    
    #========== 示例1-3: 多张参考图合成 ==========
    try:
        print("\n" + "=" * 50)
        print("示例1-3: 多张参考图合成（2K 16:9）")
        print("=" * 50)
        
        # 多张参考图示例（类似curl命令的用法）
        # 设置2K分辨率(1440x2560)，9:16竖屏
        image_response = client.create_image(
            prompt="图1的小猫和图2的人在海边玩耍",
            model="gemini-3-pro-image-preview",
            reference_images=["data/test1.png", "data/test2.jpg"],
            generation_config={
                "imageConfig": {
                    "aspectRatio": "16:9",       # 宽高比 9:16
                    "imageSize": "2K"            # 2k分辨率
                }
            }
        )
        print("图片生成完成，正在保存...")
        
        # 保存生成的图片
        output_dir = "temp/warfox"
        saved_images = client.save_image(
            response_data=image_response,
            output_dir=output_dir,
            filename="warfox_image_to_image_multi_2k_9x16"
        )
        print(f"\n✅ 图片已保存: {saved_images}")
        print(f"📐 分辨率: 2K (1440x2560), 宽高比: 9:16")
        
    except Exception as e:
        print(f"\n❌ 多张参考图合成测试失败: {e}")
        import traceback
        traceback.print_exc()
    
    # ========== 示例2: 图生视频 ==========
    # try:
    #     print("\n" + "=" * 50)
    #     print("示例2: 图生视频")
    #     print("=" * 50)
        
    #     reference_image = "data/test2.jpg"  # 使用指定的图片路径
    #     output_dir = "temp/warfox"  # 独立的输出目录变量
    #     # model = "veo3.1"  # 使用 veo3.1 模型
    #     model = "sora-2"  # 使用 sora-2 模型
        
    #     video_result = client.create_video(
    #         prompt="让他跳舞",  # 中文提示词
    #         model=model,
    #         input_reference=reference_image,
    #         seconds="8",  # veo3.1 可能不支持此参数，但保留以兼容
    #         size="1280x720",  # veo3.1 可能不支持此参数，但保留以兼容
    #         use_bearer_auth=True  # Warfox API需要Bearer token认证（Authorization header）
    #     )
    #     print(f"视频任务创建成功！")
    #     print(f"响应数据: {video_result}")
        
    #     # veo3.1 使用 chat/completions API，响应格式不同
    #     if client._is_veo3_model(model):
    #         # 从 veo3.1 响应中提取视频ID
    #         video_id = client.extract_video_id_from_veo3_response(video_result)
    #         if video_id:
    #             print(f"提取的视频任务ID: {video_id}")
                
    #             # 下载视频（自动等待完成，超时时间5分钟）
    #             video_path = client.download_video(
    #                 video_id=video_id,
    #                 output_dir=output_dir,
    #                 filename="warfox_veo31_video",
    #                 wait_for_completion=True,
    #                 check_interval=5,
    #                 timeout=300,  # 超时时间：5分钟（300秒）
    #                 use_bearer_auth=True  # Warfox API需要Bearer token认证（Authorization header）
    #             )
    #             print(f"\n✅ 视频已保存: {video_path}")
    #         else:
    #             print("⚠️  无法从响应中提取视频ID，请检查响应格式")
    #             print(f"完整响应: {video_result}")
    #     else:
    #         # sora-2 格式的响应
    #         print(f"任务ID: {video_result.get('id')}")
    #         print(f"状态: {video_result.get('status')}")
    #         print(f"进度: {video_result.get('progress')}%")
            
    #         # 下载视频（自动等待完成，超时时间5分钟）
    #         video_path = client.download_video(
    #             video_id=video_result['id'],
    #             output_dir=output_dir,
    #             filename="warfox_video",
    #             wait_for_completion=True,
    #             check_interval=5,
    #             timeout=300,  # 超时时间：5分钟（300秒）
    #             use_bearer_auth=True  # Warfox API需要Bearer token认证（Authorization header）
    #         )
    #         print(f"\n✅ 视频已保存: {video_path}")
        
    # except Exception as e:
    #     print(f"\n❌ 图生视频测试失败: {e}")
    #     import traceback
    #     traceback.print_exc()
