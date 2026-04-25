# AI 视频剪辑自动化工具 — 架构设计文档

> 目标：输入一段带人声的录制视频，自动输出：底部同步字幕 + 左右侧动态信息卡 + 人脸/手势智能定位。

---

## 一、完整技术栈选型

### 1.1 核心依赖矩阵

| 层级 | 功能 | 选型 | 选型理由 |
|------|------|------|----------|
| **语音识别** | 语音 → 带时间轴字幕 | `faster-whisper` (CTranslate2) | 无需 PyTorch，CPU 推理快 3-5x，支持中英文 |
| **视频处理** | 逐帧读写、音频合并 | `opencv-python` + `ffmpeg` | OpenCV 做帧处理，ffmpeg 做音频合并，稳定可靠 |
| **图像合成** | 字幕/信息卡渲染 | `Pillow` (PIL) | 支持 RGBA 透明叠加、圆角矩形、中英混排 |
| **人脸检测** | 人脸位置 → 信息卡左/右定位 | `mediapipe` Face Detection | 实时帧级检测，CPU 可用，无需 GPU |
| **手势检测** | 举手 → 信息卡上移 | `mediapipe` Hands | 21 关键点，手腕高度判断举手 |
| **字体引擎** | 中英文混排 | 双字体策略（DualFont） | Latin 用 DejaVuSans，CJK 用 DroidSansFallback，逐字符切换 |
| **配置驱动** | 信息卡样式/时序 | `pyyaml` + JSON | 无需改代码，直接编辑配置文件 |
| **动画引擎** | 淡入/淡出过渡 | 自研 AnimationEngine | ease-in/out 曲线，每卡独立 alpha |
| **Web 前端** | 可视化操作界面 | `gradio` | 5分钟搭界面，支持视频上传/预览/下载 |

### 1.2 技术架构图

```
┌─────────────────────────────────────────────────────────┐
│                    输入层                                 │
│   用户视频 (.mp4/.mov)  +  可选 SRT 字幕                  │
└────────────────────────┬────────────────────────────────┘
                         │
          ┌──────────────▼──────────────┐
          │       Whisper 转录层         │
          │  faster-whisper (base/small) │
          │  → [{start, end, text}, ...] │
          └──────────────┬──────────────┘
                         │
┌────────────────────────▼────────────────────────────────┐
│                   逐帧处理引擎                             │
│                 VideoProcessor                           │
│                                                         │
│  ┌────────────┐  ┌──────────────┐  ┌────────────────┐  │
│  │ 人脸检测   │  │  手势检测    │  │  动画引擎      │  │
│  │ FaceTracker│  │GestureTracker│  │AnimationEngine │  │
│  │ → face_side│  │→gesture_off  │  │→ alpha 系数    │  │
│  └─────┬──────┘  └──────┬───────┘  └───────┬────────┘  │
│        │                │                  │           │
│  ┌─────▼────────────────▼──────────────────▼────────┐  │
│  │              渲染合成层                            │  │
│  │  SubtitleRenderer  +  InfoCardRenderer           │  │
│  │  (Pillow RGBA 叠加 + DualFont 中英混排)           │  │
│  └───────────────────────────────────────────────────┘  │
└────────────────────────┬────────────────────────────────┘
                         │
          ┌──────────────▼──────────────┐
          │     ffmpeg 音频合并层        │
          │  视频帧流 + 原始音轨 → 输出  │
          └──────────────┬──────────────┘
                         │
                  ┌──────▼──────┐
                  │  输出视频    │
                  │  .mp4 文件  │
                  └─────────────┘
```

---

## 二、分阶段开发计划

### 阶段 1：环境与骨架（Day 1）✅

- 创建项目目录结构
- 配置 `.gitignore`、`README.md`
- 安装核心依赖（whisper / opencv / mediapipe / PIL）
- 写 `config/default.yaml` 统一管理所有参数

**验收标准**：`python main.py --help` 可以运行

---

### 阶段 2：最小原型（Day 2-3）✅

**2.1 字幕层**
- `whisper_transcriber.py`：视频 → `[{start, end, text}]` 列表
- `subtitle_renderer.py`：底部深色条 + 白色中文 + 关键词青色高亮

**2.2 静态信息卡**
- `card_data.py`：InfoCard / TitleCard 数据结构
- `card_renderer.py`：深色圆角矩形 + 标题 + 副标题 + 青色标签

**验收标准**：输入视频 → 输出带字幕和固定信息卡的新视频

---

### 阶段 3：智能定位（Day 4-5）✅

**3.1 人脸检测**
- MediaPipe 检测人脸中心 x 坐标
- 人脸在左 → 信息卡放右；人脸在右 → 信息卡放左
- 平滑 15 帧，防止位置抖动

**3.2 手势检测**
- MediaPipe Hands 检测手腕 y 坐标
- 举手（手腕 y < 45% 画面高）→ 信息卡整体上移 18%
- 平滑 10 帧防抖

**3.3 字幕优化**
- DualFont 中英混排引擎
- 自动断行、关键词分段高亮

**验收标准**：信息卡随人脸位置实时切换左右

---

### 阶段 4：扩展功能（Day 6-7）✅

| 功能 | 实现 |
|------|------|
| 动态配置加载 | `card_config_loader.py`，YAML/JSON 定义所有卡片，无需改代码 |
| 淡入/淡出动画 | `AnimationEngine`，每卡独立 fade_in/fade_out，ease-in/out 曲线 |
| Gradio Web UI | `webui.py`，上传视频、编辑 JSON、实时进度条、下载结果 |

---

### 阶段 5：后续扩展（规划中）

- **语音指令触发**：Whisper 识别特定关键词（如"下一页"）自动切换信息卡
- **自动配乐**：根据视频情绪（AudioCraft / Suno API）生成背景音乐
- **AI 自动生成信息卡**：把字幕文本发给 LLM，让 GPT 自动提炼关键点生成卡片配置
- **特效层**：转场、放大、高亮圈（OpenCV 特效）
- **批量处理**：命令行批量处理多个视频

---

## 三、可直接运行的 Python 代码骨架

### 3.1 主入口 `main.py`

```python
# 安装: pip install faster-whisper opencv-python mediapipe Pillow pyyaml
import argparse, sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).parent))

from src.utils.config_loader import load_config
from src.subtitle.whisper_transcriber import transcribe_video
from src.infocard.card_config_loader import load_cards_from_file
from src.video_processor import VideoProcessor

def main():
    parser = argparse.ArgumentParser(description="AI 视频剪辑自动化工具")
    parser.add_argument("--input",   "-i", required=True,  help="输入视频路径")
    parser.add_argument("--output",  "-o", required=True,  help="输出视频路径")
    parser.add_argument("--cards",   "-c", default=None,   help="信息卡 YAML/JSON 配置文件")
    parser.add_argument("--srt",           default=None,   help="SRT 字幕文件（跳过 Whisper）")
    args = parser.parse_args()

    config = load_config()

    # 1. 字幕
    segs = (load_subtitles_from_srt(args.srt) if args.srt
            else transcribe_video(args.input, model_size="base", language="zh"))

    # 2. 信息卡
    cards, keywords = load_cards_from_file(args.cards) if args.cards else ([], [])

    # 3. 处理
    VideoProcessor(config).process(
        input_path=args.input,
        output_path=args.output,
        subtitle_segments=segs,
        cards=cards,
        highlight_keywords=keywords,
    )

if __name__ == "__main__":
    main()
```

### 3.2 核心处理循环（VideoProcessor 简化版）

```python
import cv2
from src.subtitle.subtitle_renderer import SubtitleRenderer
from src.infocard.card_renderer import InfoCardRenderer
from src.face_detect.face_tracker import FaceTracker
from src.face_detect.gesture_tracker import GestureTracker
from src.utils.animation import AnimationEngine

cap    = cv2.VideoCapture("input.mp4")
fps, W, H = cap.get(5), int(cap.get(3)), int(cap.get(4))

sub_r   = SubtitleRenderer(config, W, H)
card_r  = InfoCardRenderer(config, W, H)
face_t  = FaceTracker(config)
gest_t  = GestureTracker(config)
anim    = AnimationEngine()
writer  = cv2.VideoWriter("out_noaudio.mp4", cv2.VideoWriter_fourcc(*"mp4v"), fps, (W,H))

face_side, gesture_offset = "left", 0

while True:
    ret, frame = cap.read()
    if not ret: break
    t = cap.get(cv2.CAP_PROP_POS_MSEC) / 1000

    # 每 5 帧做一次检测（性能优化）
    if int(t * fps) % 5 == 0:
        face_side      = face_t.process_frame(frame)      # "left" / "right"
        gesture_offset = gest_t.process_frame(frame)      # 0 或 正整数像素

    # 字幕
    text = sub_r.get_active_subtitle(subtitles, t)
    if text:
        frame = sub_r.render_frame(frame, text)

    # 信息卡（含淡入淡出）
    active = [c for c in cards if c.start_time <= t <= c.end_time]
    alphas = {id(c): anim.get_alpha(c, t) for c in active}
    frame  = card_r.render_frame_multi(frame, active, face_side, alphas, gesture_offset)

    writer.write(frame)

cap.release(); writer.release()
# 最后用 ffmpeg 合并音频
```

### 3.3 信息卡配置文件（`config/my_cards.yaml`）

```yaml
highlight_keywords: [GPT, AI, 重点]

cards:
  - type: title          # 大标题卡
    big_title: "今天讲什么？\n核心是这三层"
    highlight_words: [三层]
    label: "INTRO"
    description: 从字幕节奏到画面调度
    start_time: 0
    end_time: 5
    side: left
    fade_in: 0.5
    fade_out: 0.3

  - type: info           # 小信息卡（自动人脸定位）
    title: "第一层：字幕节奏"
    subtitle: "精准贴合讲述内容"
    start_time: 5
    end_time: 12
    side: auto           # auto = 人脸检测决定左/右
    fade_in: 0.4
    fade_out: 0.3
```

### 3.4 启动 Web UI

```bash
pip install gradio
python webui.py
# → 浏览器打开 http://localhost:7860
```

---

## 四、项目目录结构

```
ai-video-editor/
│
├── main.py                     # CLI 主入口
├── webui.py                    # Gradio Web UI
├── setup.sh                    # 一键环境搭建
├── requirements.txt
├── README.md
├── .gitignore
│
├── config/
│   ├── default.yaml            # 全局默认配置（字幕/信息卡/检测/输出）
│   └── cards_example.yaml      # 信息卡配置示例（可直接复制修改）
│
├── src/
│   ├── video_processor.py      # 核心处理引擎（帧循环 + 模块调度）
│   │
│   ├── subtitle/
│   │   ├── whisper_transcriber.py   # faster-whisper 转录，支持缓存
│   │   └── subtitle_renderer.py    # 底部字幕条渲染（中英混排/高亮）
│   │
│   ├── infocard/
│   │   ├── card_data.py             # InfoCard / TitleCard 数据结构
│   │   ├── card_renderer.py         # 圆角卡片渲染（含 alpha 动画参数）
│   │   └── card_config_loader.py   # YAML/JSON 动态加载信息卡配置
│   │
│   ├── face_detect/
│   │   ├── face_tracker.py          # MediaPipe 人脸检测，输出 face_side
│   │   └── gesture_tracker.py      # MediaPipe Hands，输出 gesture_offset
│   │
│   └── utils/
│       ├── config_loader.py         # YAML 配置加载 + 深度合并
│       ├── font_helper.py           # DualFont 双字体引擎（中英混排）
│       └── animation.py             # 淡入/淡出动画引擎（ease 曲线）
│
├── assets/
│   ├── fonts/                  # 放置自定义字体文件
│   └── templates/              # 信息卡模板图片（可选）
│
├── tests/
│   ├── test_pipeline.py        # 合成视频全流程测试（无需真实视频）
│   └── process_birthday_v2.py  # 真实视频处理示例
│
└── output/                     # 输出文件目录
    ├── .subtitle_cache/        # Whisper 转录缓存（避免重复转录）
    └── *.mp4                   # 输出视频
```

---

## 五、关键设计决策说明

### 5.1 为什么每 5 帧才做一次人脸/手势检测？

全帧检测对 30fps 视频意味着每秒 30 次 MediaPipe 推理，CPU 压力大。
实测每 5 帧检测一次（6fps 检测频率）配合平滑滤波，视觉上完全流畅。

### 5.2 为什么用双字体策略（DualFont）？

PIL 没有内置字体回退机制。单一 CJK 字体缺 ASCII 字符（"GPT" 显示方块），
单一 Latin 字体缺汉字。DualFont 逐字符判断 Unicode 范围，自动切换字体。

### 5.3 为什么字幕用 OpenCV 逐帧写而不用 MoviePy？

MoviePy 的字幕叠加是全局操作，无法做逐帧动态效果（字幕 alpha 过渡）。
OpenCV 逐帧写入配合 Pillow RGBA 合成，可以做到帧级别的透明度控制。

### 5.4 信息卡配置为什么用 YAML 而不是硬编码？

满足"无需改代码"的核心需求。内容创作者只需编辑 YAML 文件，
配合语言模型自动生成配置，未来可做到全自动信息卡生成。

---

## 六、快速开始

```bash
# 1. 克隆项目
cd ~/claudeMov/ai-video-editor

# 2. 安装依赖
bash setup.sh

# 3. 激活环境
source venv/bin/activate

# 4a. CLI 模式（提供 SRT）
python main.py \
  --input  your_video.mp4 \
  --output output/result.mp4 \
  --srt    subtitles.srt \
  --cards  config/cards_example.yaml

# 4b. CLI 模式（自动 Whisper 转录）
python main.py \
  --input  your_video.mp4 \
  --output output/result.mp4 \
  --cards  config/cards_example.yaml

# 4c. Web UI 模式
python webui.py
# → http://localhost:7860
```
