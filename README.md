# 🎬 AI 视频剪辑自动化工具

自动为视频叠加字幕、动态信息卡、人物美化、智能定位与背景音乐的一站式工具。上传视频 + 填入 API Key，其余全部自动完成。

---

## ✨ 功能特性

| 功能 | 说明 |
|------|------|
| ⚡ 全自动一键处理 | 上传视频 → 转录 → AI 生成信息卡 → 渲染输出，无需任何手动配置 |
| 🎙️ 自动字幕 | Whisper 本地转录，支持中/英/日/韩，词级逐字高亮（KTV 效果） |
| 📋 动态信息卡 | 标题卡 + 信息卡累积列表（①②③），主题配色自动匹配内容风格 |
| 🤖 AI 内容分析 | 字幕发给 DeepSeek/OpenAI/Qwen，自动生成时间/内容/主题完整配置 |
| 👁️ 人脸感知定位 | 自动检测人脸，信息卡放置在空白侧，避开遮挡 |
| 🤚 手势优先定位 | 有举手手势时，卡片跟随手势侧；无手势时跟随人脸对侧 |
| 🎯 语音触发切换 | 识别「下一页」「重点」等指令词，自动调整卡片切换时机 |
| ✨ 人物美化 | 磨皮（双边滤波）+ 亮肤，仿微信美颜，羽化边缘自然融合 |
| 🌅 背景光线处理 | CLAHE 自适应对比度 + 色温暖化，改善曝光不均 |
| 🎵 自动配乐 | MiniMax Music 2.6，根据字幕情绪生成背景音乐并混入 |
| 🖥️ Web UI | Gradio 可视化界面，全自动 / 手动高级两种模式 |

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
python3 -m venv venv
source venv/bin/activate
pip install gradio opencv-python Pillow numpy pyyaml tqdm requests openai faster-whisper mediapipe
```

---

## 🖥️ 启动

双击 **`start_webui.command`**，或：

```bash
source venv/bin/activate
python webui.py
# 浏览器打开 http://localhost:7860
```

---

## 📖 使用流程

### ⚡ 全自动模式（推荐）

1. 切换到「⚡ 全自动模式」标签页
2. 上传视频，选择 AI 服务商并填入 API Key
3. 点击「一键全自动处理」

自动完成的步骤：
- Whisper 转录字幕
- AI 分析全文，自动确定每张信息卡的时间、内容、主题风格
- 语音触发引擎检测指令词，微调卡片切换时机
- 人脸 + 手势检测，动态确定每张卡的显示侧
- 人物美化 + 背景光线处理
- 渲染输出（可选混入背景音乐）

### ⚙️ 手动 / 高级模式

1. 上传视频（MP4 / MOV / AVI 等）
2. 字幕：上传 `.srt` 文件，或留空让 Whisper 自动转录
3. 信息卡（三选一）：
   - 直接编辑 JSON 配置
   - 展开「🤖 AI 自动生成信息卡」，填 API Key 一键生成后可手动微调
   - 留空 `{}`，只保留字幕
4. 按需配置高级选项（美化强度、卡片定位、触发引擎等）
5. 点击「🚀 开始处理」

---

## 📋 信息卡配置格式

`config/cards_example.yaml` 为完整示例，JSON 格式同样支持。

```yaml
highlight_keywords:
  - AI
  - 核心

cards:
  - type: title                      # 大标题卡（开场展示）
    big_title: "视频主题\n一句话概括"
    highlight_words: [一句话概括]
    description: 视频简介文字
    start_time: 0
    end_time: 6
    side: left                       # left / right / auto
    theme: tech                      # 主题配色
    fade_in: 0.5
    fade_out: 0.3

  - type: info                       # 小信息卡（累积列表，不消失）
    title: "核心要点标题"             # 实际内容，不用"要点一"等结构性词汇
    items:
      - 具体要点一（15字内）
      - 具体要点二（15字内）
      - 具体要点三（可选）
    start_time: 6
    end_time: 999                    # 设为视频时长，累积显示到结束
    side: auto                       # auto = 手势优先，无手势时人脸对侧
    theme: tech
    fade_in: 0.4
    fade_out: 0.3
```

### 字段说明

| 字段 | 说明 |
|------|------|
| `type` | `title`（大标题卡）或 `info`（小信息卡） |
| `side` | `auto`（智能定位）/ `left` / `right` |
| `theme` | `tech` / `tutorial` / `inspirational` / `emotional` / `celebration` / `business` / `default` |
| `items` | info 卡要点列表，最多 3 条，每条 15 字内 |
| `fade_in` / `fade_out` | 淡入淡出时长（秒），建议 0.3~0.6 |
| `highlight_words` | 标题中高亮显示的词 |

### 卡片定位优先级（`side: auto` 时）

```
手势检测到举手 → 卡片跟随手势侧
        ↓（无手势）
人脸检测到位置 → 卡片放在人脸对侧（空白区域）
        ↓（无人脸）
默认右侧显示
```

---

## 🎨 主题配色

| 主题 | 适用场景 | 主色 |
|------|---------|------|
| `tech` | 技术/AI/编程/工具 | 蓝色 |
| `tutorial` | 教程/步骤/操作指南 | 绿色 |
| `inspirational` | 励志/成长/目标 | 橙色 |
| `emotional` | 情感/回忆/感悟 | 紫色 |
| `celebration` | 庆祝/生日/节日 | 粉色 |
| `business` | 商业/管理/职场 | 蓝灰 |
| `default` | 通用 | 青色 |

字幕高亮颜色会自动与信息卡主题同步。

---

## 🤖 AI 功能 API Key 申请

### 信息卡自动生成

| 服务商 | 申请地址 | 说明 |
|--------|---------|------|
| DeepSeek（推荐） | [platform.deepseek.com](https://platform.deepseek.com) | 性价比最高 |
| OpenAI GPT-4o | [platform.openai.com](https://platform.openai.com) | 效果最好 |
| 阿里云 Qwen | [dashscope.aliyuncs.com](https://dashscope.aliyuncs.com) | 国内访问稳定 |

### 自动配乐

MiniMax Music 2.6，API Key 申请：[minimaxi.com](https://minimaxi.com)

根据字幕情绪自动匹配风格（tech/励志/旅行等），生成纯音乐背景并以指定音量混入视频。

---

## ⚙️ 全局配置

`config/default.yaml` 控制所有模块参数：

```yaml
# 字幕
subtitle:
  font_size: 36
  highlight_color: [0, 212, 255]    # 高亮颜色（随主题自动同步）

# 人物美化
beauty:
  enabled: true
  smooth_strength: 0.65             # 磨皮强度（0~1）
  brighten_strength: 0.30           # 亮肤强度（0~1）
  bg_strength: 0.55                 # 背景光线增强（0~1）
  warmth: 0.18                      # 色温暖化（0~1）

# 人脸检测
face_detection:
  enabled: true
  smooth_frames: 15                 # 位置平滑帧数

# 手势检测
gesture_detection:
  enabled: true
  raise_threshold: 0.45             # 手腕 y < 此值视为举手
```

---

## ⌨️ 命令行用法

```bash
# 基础：视频 + SRT 字幕
python main.py -i video.mp4 -o output/result.mp4 --srt subtitles.srt

# AI 全自动生成信息卡
python main.py -i video.mp4 -o output/result.mp4 \
    --ai-provider deepseek --ai-key sk-xxx

# 开启语音触发引擎
python main.py -i video.mp4 -o output/result.mp4 \
    --cards-file config/cards.yaml --use-triggers

# 自动配乐
python main.py -i video.mp4 -o output/result.mp4 \
    --music-key sk-cp-xxx --music-volume 0.25

# 全功能
python main.py -i video.mp4 -o output/result.mp4 \
    --ai-provider deepseek --ai-key sk-xxx \
    --use-triggers \
    --music-key sk-cp-xxx
```

---

## 📁 项目结构

```
ai-video-editor/
├── main.py                    # 命令行入口
├── webui.py                   # Gradio Web UI（全自动 + 手动高级两种模式）
├── requirements.txt
├── setup_venv.command         # 一键安装
├── start_webui.command        # 一键启动
├── config/
│   ├── default.yaml           # 全局配置（字幕/美化/检测/输出）
│   └── cards_example.yaml     # 信息卡配置示例
├── src/
│   ├── video_processor.py     # 核心处理流水线（v4）
│   ├── subtitle/
│   │   ├── whisper_transcriber.py   # Whisper 转录 + AI 字幕校正
│   │   └── subtitle_renderer.py     # 字幕渲染（词级高亮）
│   ├── infocard/
│   │   ├── card_data.py             # 数据结构（InfoCard / TitleCard）
│   │   ├── card_renderer.py         # 渲染引擎（主题配色 + 累积列表）
│   │   └── card_config_loader.py    # YAML/JSON 配置加载
│   ├── face_detect/
│   │   ├── face_tracker.py          # 人脸检测（MediaPipe / OpenCV 降级）
│   │   └── gesture_tracker.py       # 手势检测（举手侧位追踪）
│   ├── ai_generator/
│   │   ├── card_generator.py        # AI 信息卡生成（全自动 / 手动两套 Prompt）
│   │   ├── trigger_engine.py        # 语音触发引擎
│   │   └── music_generator.py       # MiniMax 配乐
│   └── utils/
│       ├── beauty_processor.py      # 人物美化 + 背景光线处理
│       ├── font_helper.py           # CJK + Latin 混排字体
│       ├── animation.py             # 淡入淡出动画引擎
│       └── config_loader.py
├── assets/
│   ├── fonts/
│   └── models/                # MediaPipe 模型（首次使用自动下载）
├── output/
└── tests/
```

---

## 🔧 常见问题

**Q: MediaPipe 人脸/手势检测首次很慢**
首次使用自动下载模型（人脸 ~1 MB，手势 ~9 MB），需要联网，之后缓存在 `assets/models/`。

**Q: Whisper 转录很慢**
选更小的模型（`tiny` 或 `base`），或提前转好 SRT 文件直接上传。

**Q: MiniMax 配乐超时**
MiniMax 音乐生成为同步接口，生成时间约 1~3 分钟，请耐心等待。如持续失败，检查网络和 API Key。

**Q: 卡片位置不对**
确认「禁用手势检测」未勾选；手势侧优先于人脸侧，举手方向即为卡片显示方向。

**Q: 只要字幕不要信息卡**
Web UI 中将 JSON 编辑器内容改为 `{}`；命令行不传 `--cards-file` 参数。

**Q: 提示 ffmpeg 未找到**
```bash
brew install ffmpeg
```

---

## 🔀 版本历史

- **v1.0.0** — 字幕、信息卡、人脸/手势检测、动画、AI 生成、配乐、Web UI
- **v1.1.0** — 词级逐字高亮字幕（KTV 效果）、可视化时间轴编辑器
- **v2.0.0** — 全自动一键模式、多主题配色、累积卡片列表、人物美化、背景光线、手势优先定位、字幕色温同步

---

## 📄 License

MIT
