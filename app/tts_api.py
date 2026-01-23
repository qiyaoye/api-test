import os
import base64
import requests
from typing import Optional, List
from pathlib import Path
from dotenv import load_dotenv

# 加载环境变量
load_dotenv()


class TTSAPIClient:
    """文字转语音API客户端 - 支持音色克隆和情感控制的TTS服务"""
    
    def __init__(self, base_url: Optional[str] = None, api_key: Optional[str] = None):
        """
        初始化TTS API客户端
        
        Args:
            base_url: API基础URL（可选，默认从环境变量 TTS_API_BASE_URL 读取，或使用 http://localhost:58080）
            api_key: API密钥（可选，从环境变量 TTS_API_KEY 读取）
        """
        self.base_url = (base_url or os.getenv('TTS_API_BASE_URL')).rstrip('/')
        self.api_key = api_key or os.getenv('TTS_API_KEY')
        
        self.session = requests.Session()
        self.session.headers.update({
            'Content-Type': 'application/json'
        })
        
        # 如果配置了API密钥，添加到请求头
        if self.api_key:
            self.session.headers.update({
                'X-API-KEY': self.api_key
            })
    
    def _audio_file_to_base64(self, audio_path: str) -> str:
        """
        将音频文件转换为base64编码
        
        Args:
            audio_path: 音频文件路径
            
        Returns:
            base64编码的字符串
            
        Raises:
            FileNotFoundError: 当音频文件不存在时
        """
        file_path = Path(audio_path)
        if not file_path.exists():
            raise FileNotFoundError(f"音频文件不存在: {audio_path}")
        
        with open(file_path, 'rb') as f:
            audio_data = f.read()
            return base64.b64encode(audio_data).decode('utf-8')
    
    def text_to_speech(
        self,
        text: str,
        spk_audio: str,
        emo_control_method: int = 0,
        emo_audio: Optional[str] = None,
        emo_vec: Optional[List[float]] = None,
        emo_text: Optional[str] = None,
        emo_weight: float = 1.0,
        duration_scale: float = 1.72,
        volume_scale: float = 1.0,
        max_text_tokens_per_sentence: int = 120,
        output_path: Optional[str] = None
    ) -> bytes:
        """
        生成语音（核心方法）
        
        Args:
            text: 要合成的文本内容
            spk_audio: 参考音频文件路径（用于音色克隆）
            emo_control_method: 情感控制方式
                - 0: 使用参考音频情感（默认）
                - 1: 使用情感音频
                - 2: 使用情感向量
                - 3: 使用情感文本
            emo_audio: 情感参考音频文件路径（method=1时使用）
            emo_vec: 情感向量8维 [喜,怒,哀,惧,厌恶,低落,惊喜,平静]（method=2时使用）
            emo_text: 情感描述文本（method=3时使用）
            emo_weight: 情感权重（0.0-1.6），默认1.0
            duration_scale: 语速控制（0.5-3.0，越小越快），默认1.72
            volume_scale: 音量控制（0.1-2.0），默认1.0
            max_text_tokens_per_sentence: 分句最大Token数（20-200），默认120
            output_path: 输出音频文件路径（可选，如果提供则保存到文件）
            
        Returns:
            音频数据（字节）
            
        Raises:
            FileNotFoundError: 当音频文件不存在时
            requests.RequestException: 当API请求失败时
        """
        # 构建请求URL
        url = f"{self.base_url}/tts"
        
        # 将参考音频转换为base64
        spk_audio_base64 = self._audio_file_to_base64(spk_audio)
        
        # 构建请求体（必需参数）
        payload = {
            "text": text,
            "spk_audio_base64": spk_audio_base64,
            "emo_control_method": emo_control_method,
            "emo_weight": emo_weight,
            "duration_scale": duration_scale,
            "volume_scale": volume_scale,
            "max_text_tokens_per_sentence": max_text_tokens_per_sentence
        }
        
        # 根据情感控制方式添加对应的参数
        if emo_control_method == 1 and emo_audio:
            # 使用情感音频
            payload["emo_audio_base64"] = self._audio_file_to_base64(emo_audio)
        elif emo_control_method == 2:
            # 使用情感向量
            if emo_vec is None:
                emo_vec = [0, 0, 0, 0, 0, 0, 0, 0]  # 默认平静
            payload["emo_vec"] = emo_vec
        elif emo_control_method == 3 and emo_text:
            # 使用情感文本
            payload["emo_text"] = emo_text
        
        # 发送POST请求
        response = self.session.post(url, json=payload)
        
        # 检查响应状态
        try:
            response.raise_for_status()
        except requests.HTTPError as e:
            print(f"请求失败 - 状态码: {response.status_code}")
            print(f"响应内容: {response.text}")
            raise requests.HTTPError(f"TTS API请求失败: {response.text}", response=response) from e
        
        # 获取音频数据
        audio_data = response.content
        
        # 如果指定了输出路径，保存到文件
        if output_path:
            output_file = Path(output_path)
            output_file.parent.mkdir(parents=True, exist_ok=True)
            with open(output_file, 'wb') as f:
                f.write(audio_data)
            print(f"音频已保存到: {output_path}")
        
        return audio_data
    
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
    """
    测试示例 - 请确保TTS服务正在运行
    默认地址: http://localhost:58080
    可以通过环境变量 TTS_API_BASE_URL 修改
    """
    
    print("=" * 80)
    print("TTS API 客户端测试")
    print("=" * 80)
    
    try:
        # 创建客户端（可选：配置API密钥）
        client = TTSAPIClient()
        # 或者: client = TTSAPIClient(api_key="your_api_key_here")
        
        # # 示例1: 基础调用
        # print("\n示例1: 基础TTS调用（使用默认参数）")
        # print("-" * 80)
        # client.text_to_speech(
        #     text="你好，这是一段测试文本。",
        #     spk_audio="data/voice.mp3",
        #     output_path="temp/output_basic.wav"
        # )
        # print("✅ 基础TTS调用完成")
        
        # # 示例2: 控制语速和音量
        # print("\n示例2: 控制语速和音量")
        # print("-" * 80)
        # client.text_to_speech(
        #     text="这段话语速较快，音量较大。",
        #     spk_audio="data/voice.mp3",
        #     duration_scale=1.2,  # 语速稍快
        #     volume_scale=1.3,    # 音量稍大
        #     output_path="temp/output_speed.wav"
        # )
        # print("✅ 语速音量控制完成")
        
        # # 示例3: 使用情感向量（高兴的语气）
        # print("\n示例3: 使用情感向量（高兴的语气）")
        # print("-" * 80)
        # client.text_to_speech(
        #     text="今天天气真好啊！",
        #     spk_audio="data/voice.mp3",
        #     emo_control_method=2,
        #     emo_vec=[0.8, 0, 0, 0, 0, 0, 0, 0.3],  # [喜,怒,哀,惧,厌恶,低落,惊喜,平静]
        #     output_path="temp/output_happy.wav"
        # )
        # print("✅ 情感向量调用完成")
        
        # # 示例4: 使用情感文本描述
        # print("\n示例4: 使用情感文本描述")
        # print("-" * 80)
        # client.text_to_speech(
        #     text="这真是太棒了！",
        #     spk_audio="data/voice.mp3",
        #     emo_control_method=3,
        #     emo_text="非常高兴和兴奋",
        #     output_path="temp/output_excited.wav"
        # )
        # print("✅ 情感文本调用完成")
        
        # 示例5: 完整参数调用
        print("\n示例5: 完整参数调用")
        print("-" * 80)
        client.text_to_speech(
            text="这是一段完整的测试文本，包含所有参数控制。",
            spk_audio="data/voice.mp3",
            emo_control_method=2,
            emo_vec=[0.5, 0, 0, 0, 0, 0, 0.3, 0.2],
            emo_weight=0.8,
            duration_scale=1.5,
            volume_scale=1.2,
            max_text_tokens_per_sentence=100,
            output_path="temp/output_full.wav"
        )
        print("✅ 完整参数调用完成")
        
        # 关闭客户端
        client.close()
        
        print("\n" + "=" * 80)
        print("所有测试完成！")
        print("=" * 80)
        
    except FileNotFoundError as e:
        print(f"\n❌ 文件错误: {e}")
        print("\n提示: 请确保参考音频文件存在，例如: data/voice.mp3")
        
    except requests.exceptions.ConnectionError as e:
        print(f"\n❌ 连接错误: 无法连接到TTS服务")
        print(f"请确保TTS服务正在运行")
        print(f"或通过环境变量 TTS_API_BASE_URL 设置正确的服务地址")
        
    except requests.exceptions.HTTPError as e:
        print(f"\n❌ HTTP错误: {e}")
        print("\n可能的原因:")
        print("  - API密钥错误（如果服务端要求API密钥）")
        print("  - 请求参数不正确")
        print("  - 服务端错误")
        
    except Exception as e:
        print(f"\n❌ 发生错误: {e}")
