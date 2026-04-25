# 🎬 AI 视频剪辑自动化工具

自动为视频叠加字幕、动态信息卡、人脸感知定位、AI 生成内容与背景音乐的一站式工具。

---

## ✨ 功能特性

| 功能 | 说明 |
|------|------|
| 🎙️ 自动字幕 | Whisper 本地转录，支持中/英/日/韩，词级时间戳 |
| 📋 动态信息卡 | 标题卡 + 信息卡，支持淡入淡出动画 |
| 👁️ 人脸感知定位 | 自动检测人脸，信息卡避开遮挡区域 |
| 🤚 手势检测 | 举手时信息卡自动上移 |
| 🤖 AI 生成信息卡 | 字幕发给 DeepSeek/OpenAI/Qwen，自动返回配置 |
| 🎯 语音触发切换 | 识别"下一页""重点"等指令词，自动切换卡片 |
| 🎵 自动配乐 | MiniMax Music 2.6，根据字幕情绪生成背景音乐 |
| 🖥️ Web UI | Gradio 可视化界面，无需写代码 |

---

## 🚀 安装

### 环境要求

- Python 3.10+
- ffmpeg（音视频合并必需）

```bash
brew install ffmpeg   # macOS
```

### 方式一：双击安装（推荐）

在 Finder 中打开 `ai-video-editor` 文件夹，双击 **`setup_venv.command`**，自动完成虚拟环境创建和依赖安装。

### 方式二：手动安装

```bash
cd ~/claudeMov/ai-video-editor

# 创建虚拟环境
python3 -m venv venv
source venv/bin/activate

# 安装依赖
pip install gradio opencv-python Pillow numpy pyyaml tqdm requests openai faster-whisper mediapipe
```

---

## 🖥️ 启动

### 方式一：双击启动

双击 **`start_webui.command`**，浏览器自动打开 `http://localhost:7860`。

### 方式二：命令行

```bash
source venv/bin/activate
python webui.py
```

---

## 📖 Web UI 使用流程

1. **上传视频** — 支持 MP4 / MOV / AVI 等格式
2. **字幕** — 上传 `.srt` 文件，或留空让 Whisper 自动转录
3. **信息卡** — 三种方式（任选其一）：
   - 直接编辑 JSON 配置
   - 展开「🤖 AI 自动生成信息卡」，填入 API Key 后一键生成
   - 留空跳过，只保留字幕
4. **可选功能**（按需开启）：
   - 🎯 语音触发引擎：自动识别"下一页""重点"等指令词
   - 🎵 自动配乐：填入 MiniMax API Key 后启用
5. 点击「🚀 开始处理」，右侧查看结果

---

## ⌨️ 命令行用法

```bash
# 基础：视频 + SRT 字幕
python main.py -i video.mp4 -o output/result.mp4 --srt subtitles.srt

# 使用信息卡配置文件
python main.py -i video.mp4 -o output/result.mp4 \
    --cards-file config/cards_example.yaml

# AI 自动生成信息卡
python main.py -i video.mp4 -o output/result.mp4 \
    --ai-provider deepseek --ai-key sk-xxx

# 开启语音触发引擎
python main.py -i video.mp4 -o output/result.mp4 \
    --cards-file config/cards.yaml --use-triggers

# 自动配乐
python main.py -i video.mp4 -o output/result.mp4 \
    --music-key sk-cp-xxx --music-volume 0.25

# 全功能组合
python main.py -i video.mp4 -o output/result.mp4 \
    --ai-provider deepseek --ai-key sk-xxx \
    --use-triggers \
    --music-key sk-cp-xxx
```

---

## 📋 信息卡配置格式

`config/cards_example.yaml` 为完整示例，JSON 格式同样支持。

```yaml
highlight_keywords:
  - AI
  - 重点

cards:
  - type: title                      # 大标题卡（左侧全高型）
    big_title: "视频主题\n副标题"
    highlight_words: [副标题]
    label: "INTRO"
    description: 描述文字
    start_time: 0
    end_time: 6
    side: left                       # left / right / auto
    fade_in: 0.5
    fade_out: 0.3

  - type: info                       # 小信息卡（可多张堆叠）
    title: "核心要点"
    subtitle: "说明文字"
    start_time: 6
    end_time: 15
    side: auto                       # auto = 人脸感知自动左/右
    fade_in: 0.4
    fade_out: 0.3
```

| 字段 | 说明 |
|------|------|
| `type` | `title`（大标题卡）或 `info`（小信息卡） |
| `side` | `auto`（人脸感知）/ `left` / `right` |
| `fade_in` / `fade_out` | 淡入淡出时长（秒），建议 0.3~0.6 |
| `highlight_words` | 标题中高亮显示的词（青色） |

---

## 🤖 AI 功能 API Key 申请

### 信息卡自动生成

| 服务商 | 申请地址 | 命令行参数 |
|--------|---------|-----------|
| DeepSeek（推荐，性价比高） | [platform.deepseek.com](https://platform.deepseek.com) | `--ai-provider deepseek` |
| OpenAI GPT-4o | [platform.openai.com](https://platform.openai.com) | `--ai-provider openai` |
| 阿里云 Qwen | [dashscope.aliyuncs.com](https://dashscope.aliyuncs.com) | `--ai-provider qwen` |

### 自动配乐

MiniMax Music 2.6，API Key 申请：[minimaxi.com](https://minimaxi.com)

根据字幕情绪自动匹配风格（生日/教程/技术/励志/旅行等），生成纯音乐背景并混入视频。

---

## ⚙️ 全局配置

`config/default.yaml` 控制字幕样式、检测灵敏度等：

```yaml
subtitle:
  font_size: 32
  bg_alpha: 0.6                      # 字幕背景透明度
  highlight_color: [0, 212, 255]     # 高亮颜色（青色 #00D4FF）

face_detection:
  enabled: true
  smooth_frames: 15                  # 平滑帧数，越大越稳定

gesture_detection:
  enabled: true
  raise_threshold: 0.45             # 手腕 y < 此值视为举手
```

---

## 📁 项目结构

```
ai-video-editor/
├── main.py                    # 命令行入口
├── webui.py                   # Gradio Web UI
├── requirements.txt           # 依赖列表
├── setup_venv.command         # 一键安装（双击运行）
├── start_webui.command        # 一键启动（双击运行）
├── config/
│   ├── default.yaml           # 全局配置
│   └── cards_example.yaml     # 信息卡配置示例
├── src/
│   ├── video_processor.py     # 核心处理流水线
│   ├── subtitle/
│   │   ├── whisper_transcriber.py   # Whisper 转录
│   │   └── subtitle_renderer.py     # 字幕渲染
│   ├── infocard/
│   │   ├── card_data.py             # 数据结构
│   │   ├── card_renderer.py         # 渲染引擎
│   │   └── card_config_loader.py    # YAML/JSON 配置加载
│   ├── face_detect/
│   │   ├── face_tracker.py          # 人脸检测（MediaPipe / OpenCV 自动降级）
│   │   └── gesture_tracker.py       # 手势检测（MediaPipe Tasks API）
│   ├── ai_generator/
│   │   ├── card_generator.py        # AI 信息卡生成
│   │   ├── trigger_engine.py        # 语音触发引擎
│   │   └── music_generator.py       # MiniMax 配乐
│   └── utils/
│       ├── font_helper.py           # CJK+Latin 混排字体
│       ├── animation.py             # 淡入淡出动画引擎
│       └── config_loader.py
├── assets/
│   ├── fonts/                 # 字体文件
│   └── models/                # MediaPipe 模型（首次使用自动下载）
├── output/                    # 输出视频目录
└── tests/                     # 测试脚本
```

---

## 🔧 常见问题

**Q: `ModuleNotFoundError: No module named 'gradio'`**
先激活虚拟环境：
```bash
source venv/bin/activate
```

**Q: MediaPipe 人脸/手势检测首次慢**
首次使用自动下载模型文件（人脸 ~1MB，手势 ~9MB），需联网，之后缓存在 `assets/models/`。

**Q: Whisper 转录很慢**
选更小的模型（`tiny` 或 `base`），或提前转好 SRT 文件直接上传。

**Q: 提示 ffmpeg 未找到**
```bash
brew install ffmpeg
```

**Q: 只要字幕不要信息卡**
Web UI 中将 JSON 编辑器清空填 `{}`；命令行不传 `--cards-file` 参数。

---

## 🔀 版本历史

- **v1.0.0** — 完整功能首版：字幕、信息卡、人脸/手势检测、动画、AI 生成、配乐、Web UI
- **v1.1.0** — 词级逐字高亮字幕（KTV 效果）、可视化时间轴编辑器 *(开发中)*

---

## 📄 License

MIT
