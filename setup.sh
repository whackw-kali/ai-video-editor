#!/bin/bash
# AI 视频剪辑工具 - 一键环境搭建脚本
set -e

echo "=== AI 视频剪辑自动化工具 - 环境搭建 ==="

# 检查 Python 版本
python3 --version

# 创建虚拟环境
if [ ! -d "venv" ]; then
    echo "[1/4] 创建虚拟环境..."
    python3 -m venv venv
else
    echo "[1/4] 虚拟环境已存在，跳过"
fi

# 激活
source venv/bin/activate

# 升级 pip
echo "[2/4] 升级 pip..."
pip install --upgrade pip -q

# 安装依赖
echo "[3/4] 安装依赖（可能需要几分钟）..."
pip install -r requirements.txt

# 检查 ffmpeg
echo "[4/4] 检查 ffmpeg..."
if command -v ffmpeg &> /dev/null; then
    echo "  ✅ ffmpeg 已安装: $(ffmpeg -version 2>&1 | head -1)"
else
    echo "  ⚠️  未找到 ffmpeg，音频合并功能将跳过"
    echo "  macOS 安装: brew install ffmpeg"
    echo "  Ubuntu 安装: sudo apt install ffmpeg"
fi

echo ""
echo "=== 环境搭建完成 ==="
echo "运行测试: source venv/bin/activate && python tests/test_pipeline.py"
echo "处理视频: python main.py --input your_video.mp4 --output output/result.mp4 --demo-cards"
