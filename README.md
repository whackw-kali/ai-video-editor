# 🎬 AI 视频剪辑自动化工具

自动为视频叠加字幕、动态信息卡、人物美化、智能定位与背景音乐的一站式工具。上传视频 + 填入 API Key，其余全部自动完成。

---

## ✨ 功能特性

| 功能 | 说明 |
|------|------|
| ⚡ 全自动一键处理 | 上传视频 → 转录 → AI 生成信息卡 → 渲染输出，无需任何手动配置 |
| 🎙️ 自动字幕 | Whisper 本地转录，支持中/英/日/韩，词级逐字高亮（KTV 效果） |
| 📋 动态信息卡 | 标题卡 + 结构卡 + 触发卡双层系统，支持累积列表（①②③） |
| 🤖 AI 内容分析 | 字幕发给 DeepSeek/OpenAI/Qwen，自动生成时间/内容/主题完整配置 |
| 👁️ 人脸感知定位 | 自动检测人脸，信息卡放置在空白侧，避开遮挡 |
| 🤚 手势优先定位 | 有举手手势时，卡片跟随手势侧；无手势时跟随人脸对侧 |
| 🎯 语音触发切换 | 识别「下一页」「重点」等指令词，自动调整卡片切换时机 |
| 🎨 风格联动 | 模板 + 字体 + 动效 + 字幕高亮色整片联动，一键切科技/商业/知识/情绪/播客风格 |
| 🧭 自动风格推荐 | 根据字幕内容 + 视频背景亮度/主色，自动推荐更合适的整片风格 |
| 🧠 自动模板匹配 | 不手选模板时，也会按人物/数据/步骤/引用等语义自动分配卡片模板 |
| ✂️ 智能节奏优化 | 识别长停顿 / 长静音 / 明显重说，预处理后再重算字幕和卡片时间线 |
| 🔎 质量自检 + 自动修正 | 输出前自动检查答案行、颜色冲突、时长过短等问题，并先尝试修正常见问题 |
| ✨ 人物美化 | 磨皮（双边滤波）+ 亮肤，仿微信美颜，羽化边缘自然融合 |
| 🌅 背景光线处理 | CLAHE 自适应对比度 + 色温暖化，改善曝光不均 |
| 🎵 自动配乐 | MiniMax Music 2.6，根据字幕情绪生成背景音乐并混入 |
| 🔁 快速重生成 | 自动模式下修改风格/密度/策略后，可直接按当前偏好重生成下一版 |
| 🖥️ Web UI | Gradio 可视化界面，全自动 / 手动高级两种模式，并支持自动结果导入手动微调 |

---

## 🚀 安装

### 环境要求

- Python 3.10+
- ffmpeg（音视频合并必需）
- 建议使用项目虚拟环境：`/Users/june/claudeMov/ai-video-editor/venv`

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
pip install -r requirements.txt
```

### 依赖说明

项目核心 Python 依赖由 [requirements.txt](/Users/june/claudeMov/ai-video-editor/requirements.txt) 管理，主要包括：

- `faster-whisper` / `openai-whisper`
  本地字幕转录、词级时间戳、碎段合并
- `gradio`
  Web UI
- `opencv-python` / `mediapipe`
  人脸检测、手势检测、画面分析、视频逐帧处理
- `Pillow`
  卡片、标题、字幕的图形绘制
- `moviepy` / `imageio-ffmpeg`
  预处理和部分视频拼接辅助
- `openai` / `requests`
  调用 DeepSeek / OpenAI / Qwen / MiniMax 等外部 API
- `torch`
  Whisper / 相关推理依赖

首次运行还需要：
- `ffmpeg`
  音视频合成、编码输出、部分剪辑收尾
- MediaPipe 模型文件
  首次使用手势 / 人脸检测时自动下载并缓存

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
3. 选择输出平台、视觉风格，以及卡片密度 / 表达强度 / 自动策略
4. 点击「一键全自动处理」

自动完成的步骤：
- Whisper 转录字幕
- AI 分析全文，自动确定每张信息卡的时间、内容、主题风格
- 自动模板匹配：人物 / 数据 / 步骤 / 引用等会自动落到更合适的卡片模板
- 语音触发引擎检测指令词，微调卡片切换时机
- 人脸 + 手势检测，动态确定每张卡的显示侧
- 人物美化 + 背景光线处理
- 渲染输出（可选混入背景音乐）

自动模式新增能力：
- **智能节奏优化**：关闭 / 自然 / 紧凑；先去掉长停顿、长静音、明显重说，再重算整条时间线
- **切口转场修复**：当预处理产生切口时，自动补轻转场，减少口播跳切突兀感
- **卡片密度**：精简 / 标准 / 丰富
- **表达强度**：稳重 / 平衡 / 抓眼
- **自动策略**：保守 / 平衡 / 积极
- **按当前偏好重生成**：看完一版后，直接切换偏好再出下一版
- **自动结果导入手动编辑区**：把本次生成的卡片 JSON 一键导入高级模式继续细调
- **质检报告**：生成后展示质量评分、问题清单，以及已自动修复的常见项

### ⚙️ 手动 / 高级模式

1. 上传视频（MP4 / MOV / AVI 等）
2. 字幕：上传 `.srt` 文件，或留空让 Whisper 自动转录
3. 信息卡（三选一）：
   - 直接编辑 JSON 配置
   - 展开「🤖 AI 自动生成信息卡」，填 API Key 一键生成后可手动微调
   - 留空 `{}`，只保留字幕
4. 按需配置高级选项（美化强度、卡片定位、触发引擎等）
5. 点击「🚀 开始处理」

高级模式当前可做：
- 直接编辑卡片 JSON
- AI 生成卡片后再手动改
- 可视化时间轴拖拽调整卡片时机
- 从全自动模式导入本次生成的卡片配置，继续微调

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
| `style` | `list` / `quote` / `stats` / `highlight` / `steps` |
| `template` | 可选模板名，留空时系统会自动匹配更合适的模板 |
| `animation_preset` | 可选动效 preset，留空时由模板 / 风格 / 层级自动决定 |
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

## 🔄 核心工作流

这套工具的主流程不是“先转字幕，再硬贴卡片”，而是一条完整的视频包装流水线：

```text
原视频
  ↓
（可选）智能节奏优化
  - 删除长静音 / 长停顿 / 明显重说
  - 必要时自动补轻转场
  ↓
Whisper 转录 + 字幕后处理
  - 词级时间戳
  - 过短碎段合并
  - 已知人名 / 品牌 / 术语纠错
  ↓
AI 内容分析
  - 生成标题卡 / 结构卡 / 提示卡
  - 推断主题、风格、模板 hint、答案行
  ↓
Trigger 对齐与自动修正
  - 首次提及优先
  - 防剧透保护
  - 手势 / 指向语义 / 人脸侧联动
  - QA 自动修正常见问题
  ↓
视觉层装配
  - 风格推荐 / 风格 preset
  - 模板 / 字体 / 动效 / 自适应配色
  - 平台画布（YouTube / 抖音 / 视频号 / Instagram）
  ↓
逐帧渲染输出
  - 字幕
  - 标题卡 / 结构卡 / 提示卡
  - 人物美化 / 背景光线
  - 背景音乐（可选）
  ↓
成片 + 质检报告 + 时间线预览
```

工作流的关键原则：
- **先剪后算**：如果启用智能节奏优化，后续字幕、卡片、手势、风格判断都基于剪后时间线重新计算
- **先自动修、再质检报**：会先尝试补答案行、延长过短 trigger、拉开字幕颜色，再给出报告
- **优先避免剧透**：当 trigger 没有可靠锚点时，宁可少出，也不提前泄露信息

---

## 🧠 大模型用在哪里

这个项目不是“所有环节都靠大模型”，而是**本地识别 + 规则策略 + 大模型增强**的混合架构。

### 使用大模型的环节

1. **AI 信息卡生成**
- 文件：[src/ai_generator/card_generator.py](/Users/june/claudeMov/ai-video-editor/src/ai_generator/card_generator.py)
- 能力：
  - 根据字幕全文生成标题卡 / 结构卡 / 提示卡
  - 提炼主题、关键结论、答案行
  - 根据用户偏好调整卡片密度、表达强度、自动策略
- 支持：
  - DeepSeek
  - OpenAI
  - Qwen

2. **AI 配乐生成**
- 文件：[src/ai_generator/music_generator.py](/Users/june/claudeMov/ai-video-editor/src/ai_generator/music_generator.py)
- 能力：
  - 根据字幕情绪和内容调用 MiniMax Music 生成背景音乐

### 不使用大模型、而是本地完成的环节

- Whisper / Faster-Whisper 字幕转录
- 人脸检测、手势检测、指向判断
- 智能节奏优化（静音 / 停顿 / 重说检测）
- Trigger 对齐、防剧透、时机和侧位策略
- 风格推荐、模板匹配、背景自适应配色
- 卡片渲染、字幕渲染、人物美化、光线处理

### 为什么这样设计

- **成本可控**：高频视频处理环节尽量本地完成，不把每一帧和每一个策略判断都交给 API
- **稳定可复现**：时机、手势、布局、渲染这些环节更适合确定性规则
- **大模型只做高价值理解**：把 API 成本集中在“理解字幕内容、生成卡片内容、补充配乐创意”这些最值钱的地方

---

## 🏗️ 技术架构

整体是“策略层 + 模板层 + 渲染层”的结构，不是单一脚本堆逻辑。

## 🛠️ 关键技术栈

从实现层看，这个项目的关键技术不是单一模型，而是一条组合流水线：

- **字幕识别**
  - Faster-Whisper / Whisper
- **视觉分析**
  - OpenCV
  - MediaPipe
- **视频预处理与后处理**
  - FFmpeg
  - MoviePy
  - imageio-ffmpeg
- **视觉渲染**
  - Pillow
  - OpenCV
- **AI 内容理解**
  - DeepSeek / OpenAI / Qwen
- **AI 配乐**
  - MiniMax Music
- **交互界面**
  - Gradio

可以把它理解成：

`Whisper + MediaPipe + OpenCV + Pillow + FFmpeg + 大模型 API + Gradio`

共同组成的 AI 视频包装系统。

### 1. 入口层

- [main.py](/Users/june/claudeMov/ai-video-editor/main.py)
  命令行入口，适合脚本化批处理、自动化流水线
- [webui.py](/Users/june/claudeMov/ai-video-editor/webui.py)
  Gradio 界面入口，适合一键自动处理和轻量微调

### 2. 预处理与识别层

- `src/subtitle/whisper_transcriber.py`
  负责 Whisper 转录、词级时间戳、碎段合并、词典纠错
- `src/face_detect/face_tracker.py`
  负责人物区域估计，提供避脸定位依据
- `src/face_detect/gesture_tracker.py`
  负责举手 / 指向侧位判断
- `src/utils/video_preprocessor.py`
  负责长静音、长停顿、重说检测与预剪辑、转场修复

### 3. 内容理解与策略层

- `src/ai_generator/card_generator.py`
  负责 AI 卡片生成、自动模式 Prompt、风格偏好注入
- `src/ai_generator/trigger_time_aligner.py`
  负责 trigger 卡对齐到真实提及时刻，过滤脏答案 / 指向残片 / 泛话
- `src/ai_generator/trigger_engine.py`
  负责语音触发词与切换时机微调
- `src/utils/style_recommender.py`
  根据字幕语义 + 视频背景，自动推荐最合适风格并给出自适应品牌色
- `src/utils/template_matcher.py`
  按人物 / 公司 / 概念 / 数据 / 步骤 / 引用等语义自动选模板
- `src/utils/card_qa.py`
  对答案行、时长、颜色冲突、布局风险等做输出前质检

### 4. 视觉系统层

- `src/infocard/card_renderer.py`
  核心卡片渲染器，负责标题卡 / 结构卡 / 提示卡
- `src/utils/font_presets.py`
  字体方案注册与映射
- `src/utils/animation_presets.py`
  动效方案注册与映射
- `src/utils/style_presets.py`
  整片风格 preset，联动模板 / 字体 / 动效 / 字幕颜色
- `assets/templates/cards/`
  卡片模板资产（人物卡、对比卡、公司卡、概念卡等）
- `assets/templates/styles/`
  整片风格资产（tech / business / knowledge / emotional / podcast）

### 5. 渲染与输出层

- `src/video_processor.py`
  串联全部模块：预处理、字幕、AI 卡片、手势/人脸、画布、逐帧渲染、音频合成
- `src/utils/beauty_processor.py`
  人物美化与背景光线增强
- `ffmpeg`
  负责音频拼接、编码输出、必要的平台适配收尾

### 6. 架构示意

```mermaid
flowchart TD
  A["输入视频 / Input Video"]

  subgraph P["预处理与识别层"]
    B["智能节奏优化\n长静音 / 长停顿 / 重说 / 转场修复"]
    C["Whisper 转录 + 字幕后处理\n词级时间戳 / 碎段合并 / 词典纠错"]
    D["人脸 / 手势分析\nFaceTracker + GestureTracker"]
  end

  subgraph S["内容理解与策略层"]
    E["AI 卡片生成\n标题卡 / 结构卡 / 提示卡"]
    F["Trigger 对齐与自动修正\n首次提及优先 / 防剧透 / QA Auto Fix"]
    G["风格推荐与模板匹配\nStyle Recommender + Template Matcher"]
  end

  subgraph V["视觉系统层"]
    H["风格 / 模板 / 字体 / 动效 / 配色\nStyle Presets + Card Templates + Font Presets + Animation Presets"]
  end

  subgraph R["渲染与输出层"]
    I["VideoProcessor 逐帧渲染\n标题卡 / 结构卡 / 提示卡 / 字幕 / 美化 / 光线"]
    J["FFmpeg 音频合成与编码输出"]
    K["质检报告 + 时间线预览"]
  end

  A --> B
  A --> D
  B --> C
  C --> E
  C --> F
  D --> F
  E --> F
  F --> G
  G --> H
  H --> I
  C --> I
  D --> I
  I --> J
  I --> K
```

---

## 🎨 主题配色

| 主题 | 适用场景 | 主色 |
|------|---------|------|
| `tech` | 技术/AI/编程/工具 | 蓝色 |
| `knowledge` | 知识/观点/解读 | 青蓝 |
| `emotional` | 情感/感悟/人物故事 | 暖橙 / 柔和暖色 |
| `podcast` | 口播 / 访谈 / 聊天 | 冷灰蓝 |
| `business` | 商业/管理/职场 | 蓝灰 |
| `default` | 通用 | 青色 |

字幕高亮颜色会自动与信息卡主题同步。

---

## 🧩 模板 / 字体 / 动效 / 风格

当前系统已经支持四层联动：

1. **模板**：卡片表面、间距、标签、圆角、边框
2. **字体 preset**：标题 / 正文 / 数字 / 引用 / 大标题的整套字体系
3. **动效 preset**：结构卡、触发卡、标题卡使用不同出场语言
4. **整片风格 preset**：模板 + 字体 + 动效 + 字幕高亮色整体联动

当前内置整片风格：

- `auto`
- `tech`
- `business`
- `knowledge`
- `emotional`
- `podcast`

当前内置卡片模板示例：

- `tech_glass`
- `business_dark`
- `knowledge_board`
- `quote_editorial`
- `stats_bold`
- `steps_minimal`

说明：
- 如果你不手动指定 `template`，系统会根据卡片语义自动匹配
- 如果你选择整片风格，模板会优先在该风格模板族内分配
- 如果你选择 `auto` 风格，系统会先推荐最适合这条视频的风格，再结合视频背景做自适应配色

---

## 🤖 AI 功能 API Key 申请

### 信息卡自动生成

| 服务商 | 申请地址 | 说明 |
|--------|---------|------|
| DeepSeek（推荐） | [platform.deepseek.com](https://platform.deepseek.com) | 性价比最高 |
| OpenAI GPT-4o / GPT-4.1 | [platform.openai.com](https://platform.openai.com) | 效果稳定，复杂内容理解较强 |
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

# 指定整片风格 preset
python main.py -i video.mp4 -o output/result.mp4 \
    --ai-provider deepseek --ai-key sk-xxx \
    --style-preset tech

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

# 启用智能节奏优化（先去停顿 / 重说，再重算字幕和卡片）
python main.py -i video.mp4 -o output/result.mp4 \
    --ai-provider deepseek --ai-key sk-xxx \
    --preprocess natural --preprocess-transition auto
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
│   ├── video_processor.py     # 核心处理流水线（预处理 / AI / 渲染 / 输出）
│   ├── subtitle/
│   │   ├── whisper_transcriber.py   # Whisper 转录 + 字幕后处理 / 词典纠错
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
│       ├── video_preprocessor.py    # 智能节奏优化（静音/重说/切口）
│       ├── font_helper.py           # CJK + Latin 混排字体
│       ├── animation.py             # 动画引擎
│       ├── animation_presets.py     # 动效 preset 注册
│       ├── font_presets.py          # 字体 preset 注册
│       ├── style_presets.py         # 整片风格联动
│       ├── style_recommender.py     # 自动风格推荐 + 背景自适应配色
│       ├── template_matcher.py      # 自动模板匹配
│       ├── card_qa.py               # 卡片质量自检 + 风险报告 + 常见问题自动修正
│       └── config_loader.py
├── assets/
│   ├── fonts/
│   │   └── presets/                 # 字体 preset 定义
│   ├── animations/
│   │   └── presets/                 # 动效 preset 定义
│   ├── templates/
│   │   ├── cards/                   # 卡片模板
│   │   └── styles/                  # 整片风格模板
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
- **v2.1.0** — 模板系统、字体 preset、动效 preset、整片风格联动、自动模板匹配、自动模式偏好开关、重生成与自动结果导入微调
- **v2.2.0** — 自动风格推荐、背景自适应配色、智能节奏优化、质检报告与常见问题自动修正、工作流与架构文档补全

---

## 📄 License

MIT
