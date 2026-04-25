#!/usr/bin/env python3
"""
AI 视频剪辑自动化工具 - Gradio Web UI
运行: python webui.py
浏览器打开: http://localhost:7860
"""
import sys
import json
import shutil
import tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))

import gradio as gr
from src.utils.config_loader import load_config
from src.infocard.card_config_loader import load_cards_from_file, load_cards_from_json_str
from src.subtitle.whisper_transcriber import load_subtitles_from_srt
from src.video_processor import VideoProcessor

OUTPUT_DIR = Path(__file__).parent / "output"
OUTPUT_DIR.mkdir(exist_ok=True)

# ── 默认信息卡 JSON（UI 编辑器初始值）──────────────────────────────────
DEFAULT_CARDS_JSON = json.dumps({
    "highlight_keywords": ["GPT", "AI", "剪辑"],
    "cards": [
        {
            "type": "title",
            "big_title": "视频标题\n副标题",
            "highlight_words": ["副标题"],
            "label": "INTRO",
            "description": "在这里输入描述文字",
            "start_time": 0,
            "end_time": 5,
            "side": "left",
            "fade_in": 0.5,
            "fade_out": 0.3
        },
        {
            "type": "info",
            "title": "第一个要点",
            "subtitle": "补充说明文字",
            "start_time": 5,
            "end_time": 12,
            "side": "auto",
            "fade_in": 0.4,
            "fade_out": 0.3
        }
    ]
}, ensure_ascii=False, indent=2)


# ── AI 生成信息卡 ─────────────────────────────────────────────────────
def _get_path(f) -> str:
    """兼容 Gradio 新旧版本：新版返回字符串路径，旧版返回文件对象"""
    if f is None:
        return None
    return f if isinstance(f, str) else f.name


def ai_generate_cards(
    srt_file,
    video_file,
    ai_provider: str,
    ai_api_key: str,
    ai_extra_instruction: str,
    whisper_model: str,
    whisper_lang: str,
    progress=gr.Progress(),
) -> tuple[str, str]:
    """调用 AI 根据字幕自动生成信息卡 JSON"""
    if not ai_api_key.strip():
        return DEFAULT_CARDS_JSON, "❌ 请填写 AI API Key"

    srt_path   = _get_path(srt_file)
    video_path = _get_path(video_file)

    # 获取字幕
    subtitle_segments = []
    progress(0.1, desc="获取字幕...")

    if srt_path is not None:
        try:
            subtitle_segments = load_subtitles_from_srt(srt_path)
        except Exception as e:
            return DEFAULT_CARDS_JSON, f"❌ SRT 加载失败: {e}"
    elif video_path is not None:
        try:
            from src.subtitle.whisper_transcriber import transcribe_video
            cache_dir = str(OUTPUT_DIR / ".subtitle_cache")
            progress(0.2, desc="Whisper 转录中...")
            subtitle_segments = transcribe_video(
                video_path,
                model_size=whisper_model,
                language=whisper_lang if whisper_lang != "auto" else None,
                cache_dir=cache_dir,
            )
        except Exception as e:
            return DEFAULT_CARDS_JSON, f"❌ Whisper 转录失败: {e}"
    else:
        return DEFAULT_CARDS_JSON, "❌ 请先上传视频或 SRT 文件"

    if not subtitle_segments:
        return DEFAULT_CARDS_JSON, "❌ 未获取到字幕内容"

    progress(0.5, desc=f"调用 {ai_provider} 生成信息卡...")

    try:
        from src.ai_generator.card_generator import AICardGenerator
        gen = AICardGenerator(
            provider=ai_provider,
            api_key=ai_api_key.strip(),
        )
        yaml_save_path = str(OUTPUT_DIR / "ai_generated_cards.yaml")
        cards, keywords, yaml_text = gen.generate_and_parse(
            subtitle_segments,
            extra_instruction=ai_extra_instruction.strip(),
            save_yaml_to=yaml_save_path,
        )

        # 转成 JSON 字符串填入编辑器
        import yaml as _yaml
        data = _yaml.safe_load(yaml_text)
        json_str = json.dumps(data, ensure_ascii=False, indent=2)

        progress(1.0, desc="✅ 生成完成")
        msg = (
            f"✅ AI 已生成 {len(cards)} 张信息卡\n"
            f"📝 关键词: {', '.join(keywords)}\n"
            f"💾 YAML 已保存: {yaml_save_path}\n"
            f"\n⬇ 已自动填入下方「信息卡配置」编辑器，可直接修改后处理视频"
        )
        return json_str, msg

    except Exception as e:
        import traceback
        return DEFAULT_CARDS_JSON, f"❌ AI 生成失败:\n{traceback.format_exc()}"


# ── 主视频处理函数 ─────────────────────────────────────────────────────
def process_video(
    video_file,
    srt_file,
    cards_json: str,
    whisper_model: str,
    whisper_lang: str,
    disable_face: bool,
    disable_gesture: bool,
    use_trigger_engine: bool,
    enable_music: bool,
    music_api_key: str,
    music_volume: float,
    progress=gr.Progress(),
):
    """Gradio 主处理函数"""
    if video_file is None:
        return None, "❌ 请先上传视频文件"

    # 兼容 Gradio 新版（返回字符串路径）和旧版（返回文件对象）
    video_path = _get_path(video_file)
    srt_path   = _get_path(srt_file)

    config = load_config()
    if disable_face:
        config["face_detection"]["enabled"] = False
    if disable_gesture:
        config["gesture_detection"]["enabled"] = False

    progress(0.05, desc="加载配置...")

    # ── 加载字幕 ────────────────────────────────────────────────────────
    subtitle_segments = []
    if srt_path is not None:
        try:
            subtitle_segments = load_subtitles_from_srt(srt_path)
            progress(0.15, desc=f"已加载 {len(subtitle_segments)} 段字幕")
        except Exception as e:
            return None, f"❌ SRT 文件加载失败: {e}"
    else:
        try:
            from src.subtitle.whisper_transcriber import transcribe_video
            cache_dir = str(OUTPUT_DIR / ".subtitle_cache")
            progress(0.10, desc=f"Whisper 转录中（{whisper_model} 模型）...")
            subtitle_segments = transcribe_video(
                video_path,
                model_size=whisper_model,
                language=whisper_lang if whisper_lang != "auto" else None,
                cache_dir=cache_dir,
            )
            progress(0.25, desc=f"转录完成，{len(subtitle_segments)} 段")
        except Exception as e:
            return None, f"⚠️ Whisper 转录失败（{e}），将跳过字幕继续处理"

    # ── 加载信息卡 ───────────────────────────────────────────────────────
    cards = []
    keywords = []
    try:
        if cards_json.strip():
            cards, keywords = load_cards_from_json_str(cards_json)
    except Exception as e:
        return None, f"❌ 信息卡 JSON 解析失败: {e}"

    # ── 关键词触发引擎（可选）──────────────────────────────────────────
    trigger_report = ""
    if use_trigger_engine and subtitle_segments and cards:
        try:
            from src.ai_generator.trigger_engine import TriggerEngine
            engine = TriggerEngine()
            events = engine.scan(subtitle_segments)
            if events:
                cards = engine.apply_triggers(events, cards, subtitle_segments)
                trigger_report = f"\n🎯 触发引擎: 检测到 {len(events)} 个语音指令词"
                engine.print_report(events)
        except Exception as e:
            trigger_report = f"\n⚠️ 触发引擎异常（已跳过）: {e}"

    progress(0.30, desc="开始处理视频帧...")

    # ── 处理视频 ─────────────────────────────────────────────────────────
    output_path = str(OUTPUT_DIR / f"output_{Path(video_path).stem}.mp4")

    def on_progress(pct, msg):
        progress(0.30 + pct * 0.55, desc=msg)

    try:
        processor = VideoProcessor(config)
        processor.process(
            input_path=video_path,
            output_path=output_path,
            subtitle_segments=subtitle_segments,
            cards=cards,
            highlight_keywords=keywords or None,
            progress_callback=on_progress,
        )
    except Exception as e:
        import traceback
        return None, f"❌ 视频处理失败:\n{traceback.format_exc()}"

    # ── 自动配乐（可选）──────────────────────────────────────────────────
    music_report = ""
    if enable_music and music_api_key.strip():
        try:
            from src.ai_generator.music_generator import MusicGenerator
            import cv2

            progress(0.88, desc="🎵 生成背景音乐中...")

            # 获取视频时长
            cap = cv2.VideoCapture(video_path)
            fps = cap.get(cv2.CAP_PROP_FPS) or 30.0
            total_f = int(cap.get(cv2.CAP_PROP_FRAME_COUNT))
            cap.release()
            video_duration = total_f / fps

            music_gen = MusicGenerator(api_key=music_api_key.strip())
            music_path = str(OUTPUT_DIR / "bgm_temp.mp3")

            music_gen.generate_for_video(
                subtitle_segments=subtitle_segments or [],
                video_duration=video_duration,
                output_music_path=music_path,
                is_instrumental=True,
            )

            progress(0.93, desc="🎵 混音中...")

            # 混入输出视频
            mixed_path = output_path.replace(".mp4", "_with_bgm.mp4")
            music_gen.mix_into_video(
                video_path=output_path,
                music_path=music_path,
                output_path=mixed_path,
                video_duration=video_duration,
                music_volume=music_volume,
            )

            # 用混音版本替换原输出
            import os
            os.replace(mixed_path, output_path)
            music_report = f"\n🎵 背景音乐: 已混入（音量 {int(music_volume*100)}%）"

        except Exception as e:
            import traceback
            music_report = f"\n⚠️ 配乐生成失败（已跳过）:\n  {e}"

    progress(1.0, desc="✅ 完成！")

    size_mb = Path(output_path).stat().st_size / 1024 / 1024
    msg = (
        f"✅ 处理完成！\n"
        f"📦 输出: {Path(output_path).name} ({size_mb:.1f} MB)\n"
        f"🎙️ 字幕段数: {len(subtitle_segments)}\n"
        f"📋 信息卡数: {len(cards)}"
        f"{trigger_report}"
        f"{music_report}"
    )
    return output_path, msg


def preview_cards_json(cards_json: str) -> str:
    """解析 JSON，返回卡片摘要供预览"""
    try:
        data = json.loads(cards_json)
        cards = data.get("cards", [])
        lines = [f"共 {len(cards)} 张信息卡：", ""]
        for i, c in enumerate(cards, 1):
            t = c.get('type', 'info')
            title = c.get('big_title', c.get('title', '(无标题)')).replace('\n', ' / ')
            start = c.get('start_time', 0)
            end   = c.get('end_time', '∞')
            lines.append(f"{i}. [{t}] {title}  ⏱ {start}s → {end}s")
        return "\n".join(lines)
    except Exception as e:
        return f"❌ JSON 解析错误: {e}"


# ── UI 布局 ────────────────────────────────────────────────────────────
with gr.Blocks(
    title="AI 视频剪辑工具",
    theme=gr.themes.Base(
        primary_hue="cyan",
        neutral_hue="slate",
        font=["Noto Sans SC", "sans-serif"],
    ),
    css="""
    .title-text { font-size: 1.5rem; font-weight: bold; color: #00d4ff; }
    .card-editor textarea { font-family: monospace; font-size: 13px; }
    .ai-section { border: 1px solid #00d4ff33; border-radius: 8px; padding: 4px; }
    """,
) as demo:

    gr.Markdown("""
    # 🎬 AI 视频剪辑自动化工具
    **自动字幕 + 动态信息卡 + 人脸/手势智能定位 + AI 生成 + 自动配乐**
    """)

    with gr.Row():
        # ── 左列：输入 ──────────────────────────────────────────────
        with gr.Column(scale=1):
            gr.Markdown("### 📥 输入")

            video_input = gr.Video(label="上传视频", sources=["upload"])

            with gr.Accordion("🎙️ 字幕设置", open=True):
                srt_input = gr.File(
                    label="上传 SRT 字幕（可选，留空则自动转录）",
                    file_types=[".srt"],
                )
                with gr.Row():
                    whisper_model = gr.Dropdown(
                        ["tiny", "base", "small", "medium"],
                        value="base",
                        label="Whisper 模型",
                    )
                    whisper_lang = gr.Dropdown(
                        ["zh", "en", "ja", "ko", "auto"],
                        value="zh",
                        label="语言",
                    )

            # ── AI 生成信息卡 ──────────────────────────────────────
            with gr.Accordion("🤖 AI 自动生成信息卡", open=False, elem_classes=["ai-section"]):
                gr.Markdown("*根据字幕内容，调用大模型自动生成信息卡配置*")
                with gr.Row():
                    ai_provider = gr.Dropdown(
                        ["deepseek", "openai", "qwen"],
                        value="deepseek",
                        label="AI 服务商",
                    )
                ai_api_key = gr.Textbox(
                    label="API Key",
                    placeholder="sk-...",
                    type="password",
                    lines=1,
                )
                ai_extra = gr.Textbox(
                    label="额外指令（可选）",
                    placeholder="例如：重点突出技术方法，卡片风格偏教程感",
                    lines=2,
                )
                ai_gen_btn = gr.Button("🎯 AI 一键生成信息卡", variant="secondary")
                ai_status = gr.Textbox(label="生成状态", lines=4, interactive=False)

            # ── 信息卡编辑器 ──────────────────────────────────────
            with gr.Accordion("📋 信息卡配置（JSON）", open=True):
                cards_editor = gr.Code(
                    value=DEFAULT_CARDS_JSON,
                    language="json",
                    label="信息卡 JSON（直接编辑，或由 AI 自动填入）",
                    elem_classes=["card-editor"],
                )
                with gr.Row():
                    preview_btn = gr.Button("👁 预览卡片列表", size="sm")
                    clear_cards_btn = gr.Button("🗑 清空卡片", size="sm")
                cards_preview = gr.Textbox(
                    label="卡片预览", lines=5, interactive=False
                )
                preview_btn.click(preview_cards_json, cards_editor, cards_preview)
                clear_cards_btn.click(lambda: "{}", None, cards_editor)

            # ── 自动配乐 ──────────────────────────────────────────
            with gr.Accordion("🎵 自动配乐（MiniMax Music 2.6）", open=False, elem_classes=["ai-section"]):
                gr.Markdown("*根据字幕情绪自动生成背景音乐，混入输出视频*")
                enable_music = gr.Checkbox(label="启用自动配乐", value=False)
                music_api_key = gr.Textbox(
                    label="MiniMax API Key",
                    placeholder="sk-cp-...",
                    type="password",
                    lines=1,
                )
                music_volume = gr.Slider(
                    minimum=0.05,
                    maximum=0.5,
                    value=0.25,
                    step=0.05,
                    label="背景音乐音量（原声保留 100%）",
                )

            with gr.Accordion("⚙️ 高级选项", open=False):
                use_trigger_engine = gr.Checkbox(
                    label="启用语音触发引擎（检测「下一页」「重点」等指令词，自动切换卡片）",
                    value=False,
                )
                disable_face    = gr.Checkbox(label="禁用人脸检测（固定卡片位置）")
                disable_gesture = gr.Checkbox(label="禁用手势检测")

            process_btn = gr.Button("🚀 开始处理", variant="primary", size="lg")

        # ── 右列：输出 ──────────────────────────────────────────────
        with gr.Column(scale=1):
            gr.Markdown("### 📤 输出")
            video_output = gr.Video(label="处理结果", interactive=False)
            status_box   = gr.Textbox(
                label="处理状态", lines=8, interactive=False, value="等待处理..."
            )

    # ── 使用说明 ──────────────────────────────────────────────────────
    gr.Markdown("---")
    gr.Markdown("""
    ### 📖 使用说明

    **基础流程：**
    1. 上传视频（MP4 / MOV / AVI 等）
    2. 上传 SRT 字幕，或留空让 Whisper 自动转录
    3. 编辑信息卡 JSON，或用 🤖 AI 一键生成
    4. 点击 **开始处理**

    **信息卡 JSON 字段说明：**
    - `type: "title"` → 大标题卡（左侧全高型）
    - `type: "info"` → 小信息卡（可多张堆叠）
    - `side: "auto"` → 根据人脸位置自动左/右；`"left"` / `"right"` 固定位置
    - `fade_in` / `fade_out` → 淡入淡出秒数（建议 0.3~0.6）

    **AI 功能说明：**
    - 🤖 **AI 生成信息卡**：需要 DeepSeek / OpenAI / Qwen API Key，自动分析字幕生成信息卡配置
    - 🎯 **语音触发引擎**：识别字幕中的「下一页」「重点」「继续」等指令词，自动调整卡片切换时机
    - 🎵 **自动配乐**：需要 MiniMax API Key，根据字幕情绪生成背景音乐并混入视频
    """)

    # ── 事件绑定 ─────────────────────────────────────────────────────
    ai_gen_btn.click(
        fn=ai_generate_cards,
        inputs=[
            srt_input, video_input,
            ai_provider, ai_api_key, ai_extra,
            whisper_model, whisper_lang,
        ],
        outputs=[cards_editor, ai_status],
    )

    process_btn.click(
        fn=process_video,
        inputs=[
            video_input, srt_input, cards_editor,
            whisper_model, whisper_lang,
            disable_face, disable_gesture,
            use_trigger_engine,
            enable_music, music_api_key, music_volume,
        ],
        outputs=[video_output, status_box],
    )


if __name__ == "__main__":
    print("启动 AI 视频剪辑 Web UI...")
    print("浏览器访问: http://localhost:7860")
    demo.launch(
        server_name="0.0.0.0",
        server_port=7860,
        share=False,
        show_error=True,
    )
