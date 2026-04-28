#!/bin/bash
# 双击此文件即可自动创建虚拟环境并安装所有依赖
cd "$(dirname "$0")"

echo "========================================"
echo "  AI 视频剪辑工具 - 环境安装"
echo "========================================"
echo ""

# 1. 创建虚拟环境
if [ ! -d "venv" ]; then
    echo "▶ 创建虚拟环境..."
    python3 -m venv venv
    echo "✅ 虚拟环境已创建"
else
    echo "✅ 虚拟环境已存在，跳过创建"
fi

# 2. 激活虚拟环境
source venv/bin/activate

# 3. 升级 pip
echo ""
echo "▶ 升级 pip..."
pip install --upgrade pip -q

# 4. 安装核心依赖
echo ""
echo "▶ 安装 requirements.txt 中的依赖..."
pip install -r requirements.txt -q
echo "✅ requirements.txt 依赖安装完成"

echo ""
echo "========================================"
echo "  ✅ 安装完成！"
echo "========================================"
echo ""
echo "运行 Web UI 请执行："
echo "  source venv/bin/activate"
echo "  python webui.py"
echo ""
echo "或者直接双击 start_webui.command"
echo ""
read -p "按回车键关闭..."
