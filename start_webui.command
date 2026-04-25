#!/bin/bash
# 双击此文件启动 Web UI
cd "$(dirname "$0")"

echo "========================================"
echo "  AI 视频剪辑工具 - 启动 Web UI"
echo "========================================"

# 检查虚拟环境是否存在
if [ ! -d "venv" ]; then
    echo ""
    echo "❌ 未找到虚拟环境，请先双击运行 setup_venv.command"
    echo ""
    read -p "按回车键关闭..."
    exit 1
fi

# 激活虚拟环境
source venv/bin/activate

echo ""
echo "▶ 启动中..."
echo "▶ 浏览器将自动打开 http://localhost:7860"
echo "▶ 关闭此窗口即可停止服务"
echo ""

# 自动打开浏览器（延迟2秒等服务启动）
(sleep 2 && open http://localhost:7860) &

# 启动服务
python webui.py
