# API 测试框架

这是一个用于测试多种 AI API（图片生成、视频生成、文本聊天）的 Python 测试框架。支持并发测试、性能分析和 Excel 报告导出。

## 📋 目录

- [功能特性](#功能特性)
- [项目结构](#项目结构)
- [快速开始](#快速开始)
- [配置说明](#配置说明)
- [使用指南](#使用指南)
- [测试套件](#测试套件)

## ✨ 功能特性

- **多 API 支持**
  - 视频生成 API（VEO 3.1、SORA 系列）
  - 图片生成 API（Gemini 系列）
  - 文本聊天 API
  
- **性能测试**
  - 支持多线程并发测试
  - 实时记录响应时间
  - 自动生成性能报告
  
- **报告系统**
  - Excel 格式测试报告
  - 自动统计成功率、平均耗时
  - 彩色标记成功/失败状态
  
- **便捷功能**
  - 自动图片/视频下载
  - 参考图片支持
  - 环境变量配置

## 📁 项目结构

```
api-test/
├── app/                      # 核心代码
│   ├── ApiClient.py          # 视频 API 客户端
│   ├── apiClient_warfox.py   # Warfox API 客户端（Gemini 兼容）
│   ├── testApi.py            # 视频 API 测试套件
│   ├── testImageApi.py       # 图片 API 测试套件
│   └── testWarfoxApi.py      # Warfox API 测试套件
├── data/                     # 测试数据（测试图片）
│   ├── test1.png             # 测试图片 1
│   ├── test2.jpg             # 测试图片 2
│   ├── a.png                 # 参考图片 a
│   ├── b.png                 # 参考图片 b
│   └── c.jpg                 # 参考图片 c
├── excel/                    # Excel 测试报告（自动生成，不提交）
├── temp/                     # 临时文件（生成的图片/视频，不提交）
├── .env                      # 环境变量配置（需要创建）
├── env.example               # 环境变量配置模板
├── main.py                   # 主入口示例
├── pyproject.toml            # 项目配置
└── README.md                 # 本文档
```

## 🚀 快速开始

### 1. 环境要求

- Python 3.14+
- pip 或 uv（推荐）

### 2. 安装依赖

使用 uv（推荐，更快）：

```bash
# 安装 uv（如果未安装）- 推荐使用官方安装脚本
# Windows
powershell -ExecutionPolicy ByPass -c "irm https://astral.sh/uv/install.ps1 | iex"

# macOS/Linux
curl -LsSf https://astral.sh/uv/install.sh | sh

# 同步依赖
uv sync
```

或使用传统 pip：

```bash
pip install -r requirements.txt
```

依赖包：
- `requests` - HTTP 请求
- `python-dotenv` - 环境变量加载
- `openpyxl` - Excel 报告生成

### 3. 配置 API 密钥

复制环境变量模板并填写你的 API 密钥：

```bash
cp env.example .env
```

编辑 `.env` 文件，填入你的 API 配置：

```env
# 视频 API 配置（VEO/SORA 模型）
VIDEO_API_KEY=your_video_api_key_here
VIDEO_API_BASE_URL=https://api.example.com

# Warfox API 配置（Gemini 兼容格式）
WARFOX_API_KEY=your_warfox_api_key_here
WARFOX_API_BASE_URL=https://api.example.com
```

### 4. 运行示例

```bash
# 运行简单示例
python main.py

# 或运行测试套件
python -m app.testApi          # 视频生成测试
python -m app.testImageApi     # 图片生成测试
python -m app.testWarfoxApi    # Warfox API 测试
```

## ⚙️ 配置说明

### 环境变量

在 `.env` 文件中配置以下变量：

| 变量名 | 说明 | 示例 |
|--------|------|------|
| `VIDEO_API_KEY` | 视频 API 密钥 | `sk-xxx` |
| `VIDEO_API_BASE_URL` | 视频 API 基础 URL | `https://api.example.com` |
| `WARFOX_API_KEY` | Warfox API 密钥 | `sk-xxx` |
| `WARFOX_API_BASE_URL` | Warfox API 基础 URL | `https://api.example.com` |

### 测试参数

在各测试文件的 `__main__` 部分可以调整：

```python
# 测试次数和并发数
test_video_generation(
    num_tests=20,      # 总测试次数
    max_workers=10     # 最大并发线程数
)
```

## 📖 使用指南

### 基础用法

#### 1. 视频生成

```python
from app.ApiClient import VideoAPIClient

with VideoAPIClient() as client:
    # 创建视频任务
    result = client.create_video(
        model="veo3.1",
        prompt="小猫打工",
        seconds="8",
        input_reference="data/test1.png",  # 参考图片
        size="16x9"
    )
    
    # 下载视频（自动等待生成完成）
    video_path = client.download_video(
        video_id=result['id'],
        output_dir="temp",
        wait_for_completion=True
    )
    print(f"视频已保存: {video_path}")
```

#### 2. 图片生成

```python
from app.ApiClient import VideoAPIClient

with VideoAPIClient() as client:
    # 生成图片
    result = client.create_image(
        prompt="一只可爱的小猫",
        model="gemini-3-pro-image-preview"
    )
    
    # 保存图片
    images = client.save_image_from_response(
        response_data=result,
        output_dir="temp",
        filename="cute_cat"
    )
    print(f"图片已保存: {images}")
```

#### 3. 多图参考生成

```python
from app.apiClient_warfox import WarfoxChatClient

with WarfoxChatClient() as client:
    # 使用多张参考图生成
    result = client.create_image(
        prompt="图1的小猫和图2的人在海边玩耍",
        model="gemini-3-pro-image-preview",
        reference_images=["data/test1.png", "data/test2.jpg"],
        generation_config={
            "imageConfig": {
                "aspectRatio": "16:9",  # 宽高比
                "imageSize": "2K"        # 分辨率
            }
        }
    )
    
    # 保存图片
    images = client.save_image(
        response_data=result,
        output_dir="temp",
        filename="beach_scene"
    )
```

## 🧪 测试套件

### 1. 视频生成性能测试

```bash
python -m app.testApi
```

**功能：**
- 测试 VEO 3.1 模型视频生成
- 支持图生视频
- 并发测试性能
- 自动下载生成的视频
- 生成 Excel 测试报告

**配置：**
```python
# 在 app/testApi.py 底部修改
test_video_generation(
    num_tests=20,      # 测试 20 次
    max_workers=10     # 10 个线程并发
)
```

**输出：**
- Excel 报告：`excel/video_api_test_report_YYYYMMDD_HHMMSS.xlsx`
- 视频文件：`temp/test1_1.mp4`, `temp/test2_2.mp4` 等

### 2. 图片生成性能测试

```bash
python -m app.testImageApi
```

**功能：**
- 测试 Gemini 图片生成 API
- 使用预设提示词列表
- 并发测试
- 生成 Excel 报告

**配置：**
```python
test_image_generation(
    num_tests=20,      # 测试 20 次
    max_workers=10     # 10 个线程并发
)
```

**输出：**
- Excel 报告：`excel/image_api_test_report_YYYYMMDD_HHMMSS.xlsx`
- 图片文件：`temp/test_1.png`, `temp/test_2.png` 等

### 3. Warfox API 测试（多图参考）

```bash
python -m app.testWarfoxApi
```

**功能：**
- 测试 Gemini 多图参考生成
- 支持 2K/4K 分辨率配置
- 模拟真实用户请求间隔
- 详细的性能统计

**配置：**
```python
run_model_test(
    model_name="gemini-3-pro-image-preview",
    num_requests=20,           # 请求数量
    max_workers=20,            # 最大并发数
    timeout=600,               # 超时时间（秒）
    request_interval_range=(0.5, 1)  # 请求间隔（秒）
)
```

**输出：**
- Excel 报告：`excel/warfox_modelname_workers_timestamp.xlsx`
- 图片文件：`temp/warfox/i2i/timestamp_*.png`

## 📊 测试报告

### Excel 报告内容

每个测试会生成 Excel 报告，包含：

1. **测试详情表**
   - 测试编号
   - 提示词/图片
   - 请求时间
   - 成功/失败状态（彩色标记）
   - 耗时（秒）
   - 线程信息
   - 输出路径
   - 错误信息

2. **统计汇总**
   - 总测试次数
   - 成功/失败次数
   - 成功率
   - 平均响应时间
   - 最快/最慢响应时间
   - 总执行时间

### 报告位置

所有 Excel 报告自动保存在 `excel/` 目录下，按时间戳命名：

```
excel/
├── video_api_test_report_20260121_153901.xlsx
├── image_api_test_report_20260121_154230.xlsx
└── warfox_gemini-3-pro-image-preview_20_20260121155032.xlsx
```

## 🔧 常见问题

### 1. API 密钥错误

**问题：** `ValueError: VIDEO_API_KEY 未设置`

**解决：**
- 确保已创建 `.env` 文件
- 检查 `.env` 文件中的 API 密钥是否正确填写
- 确保没有多余的空格或引号

### 2. 模块导入错误

**问题：** `ModuleNotFoundError: No module named 'requests'`

**解决：**
```bash
# 使用 uv
uv sync

# 或使用 pip
pip install requests python-dotenv openpyxl
```

### 3. 测试超时

**问题：** 视频生成测试经常超时

**解决：**
- 增加超时时间（在测试代码中修改 `timeout` 参数）
- 减少并发数（降低 `max_workers`）
- 检查网络连接

### 4. Excel 文件无法打开

**问题：** 生成的 Excel 文件损坏

**解决：**
- 确保 `openpyxl` 版本为 3.1.0+
- 等待测试完全完成后再打开文件
- 检查是否有其他程序占用文件

## 📝 开发说明

### 添加新的测试

1. 在 `app/` 目录创建新的测试文件
2. 导入相应的 API 客户端
3. 编写测试函数
4. 使用 `ThreadPoolExecutor` 实现并发
5. 使用 `openpyxl` 生成报告

示例结构：

```python
from concurrent.futures import ThreadPoolExecutor
from app.ApiClient import VideoAPIClient

def execute_single_test(test_num, config):
    with VideoAPIClient() as client:
        # 执行测试逻辑
        result = client.some_api_call(**config)
        return result

def run_test_suite(num_tests=10, max_workers=5):
    with ThreadPoolExecutor(max_workers=max_workers) as executor:
        futures = [executor.submit(execute_single_test, i, config) 
                   for i in range(num_tests)]
        results = [f.result() for f in futures]
    
    # 生成报告
    generate_excel_report(results)
```

### 目录规范

- `data/` - 仅存放测试数据（图片等）
- `excel/` - 自动生成的测试报告（不提交到 Git）
- `temp/` - 临时文件（生成的图片/视频，不提交）
- `debug_curl/` - 调试文件（不提交）
- `.cursor/` - IDE 配置（不提交）

## 🤝 贡献

欢迎提交 Issue 和 Pull Request！

## 📄 许可

本项目仅供学习和测试使用。

## 📮 联系

如有问题，请提交 Issue。
