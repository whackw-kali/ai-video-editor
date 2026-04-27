#!/usr/bin/env python3
"""
AI 视频剪辑自动化工具 - 主入口
用法：
    python main.py --input video.mp4 --output output/result.mp4
    python main.py --input video.mp4 --output output/result.mp4 --srt subtitles.srt
    python main.py --input video.mp4 --output output/result.mp4 --cards-file config/cards.yaml
    python main.py --input video.mp4 --output output/result.mp4 \\
                   --ai-provider deepseek --ai-key sk-xxx
    python main.py --input video.mp4 --output output/result.mp4 \\
                   --music-key sk-cp-xxx --music-volume 0.25
"""
import argparse
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))

def _missing_dependency_exit(module_name: str):
    print(f"❌ 缺少 Python 依赖：{module_name}")
    print("当前很可能没有使用项目虚拟环境启动。")
    print("")
    print("请改用以下任一方式运行：")
    print("1. source venv/bin/activate && python main.py --help")
    print("2. ./venv/bin/python main.py --help")
    print("")
    print("如果 venv 还没安装依赖，请先执行：")
    print("  ./setup_venv.command")
    sys.exit(1)


try:
    import yaml  # noqa: F401
except ModuleNotFoundError:
    _missing_dependency_exit("pyyaml")

from src.utils.config_loader import load_config
from src.subtitle.whisper_transcriber import (
    transcribe_video,
    load_subtitles_from_srt,
    export_srt,
    correct_subtitles_with_terms,
    load_known_terms,
)
from src.infocard.card_data import InfoCard, TitleCard
from src.infocard.card_config_loader import load_cards_from_file
from src.video_processor import VideoProcessor
from src.ai_generator.trigger_time_aligner import align_trigger_cards, enrich_trigger_cards_with_context
from src.utils.style_presets import apply_style_preset
from src.utils.template_matcher import auto_match_templates
from src.utils.style_recommender import (
    analyze_video_background,
    recommend_style_preset,
    apply_background_adaptive_style,
)
from src.utils.video_preprocessor import preprocess_video_for_pacing


def build_demo_cards() -> list:
    """演示用信息卡"""
    return [
        TitleCard(
            big_title="看看 GPT\n怎么成为\n剪辑师",
            highlight_words=["剪辑师"],
            label="Tutorial starts here",
            description="从自然语言到完整时间线，下一段直接进入方法。",
            start_time=0.0,
            end_time=5.0,
            side="left",
        ),
        InfoCard(
            title="第一层：字幕节奏",
            subtitle="精准贴合讲述内容",
            start_time=5.0,
            end_time=12.0,
            side=None,
        ),
        InfoCard(
            title="第二层：重点标题",
            subtitle="只服务关键理解点",
            start_time=5.0,
            end_time=12.0,
            side=None,
        ),
        InfoCard(
            title="第三层：画面调度",
            subtitle="人物与信息形成平衡",
            start_time=5.0,
            end_time=12.0,
            side=None,
        ),
        InfoCard(
            title="准备好你的 GPT",
            subtitle="从这一刻开始，进入真正的操作演示。",
            label="NEXT",
            highlight_words=["GPT"],
            start_time=12.0,
            end_time=18.0,
            side="left",
        ),
    ]


def main():
    parser = argparse.ArgumentParser(description="AI 视频剪辑自动化工具")
    # ── 基础参数 ──
    parser.add_argument("--input",  "-i", required=True, help="输入视频路径")
    parser.add_argument("--output", "-o", required=True, help="输出视频路径")
    parser.add_argument("--config", "-c", default=None, help="自定义全局配置文件路径")
    parser.add_argument("--srt", default=None, help="直接加载 SRT 字幕（跳过 Whisper）")
    parser.add_argument("--whisper-model", default=None, help="Whisper 模型大小")
    parser.add_argument("--no-face", action="store_true", help="禁用人脸检测")
    parser.add_argument("--keywords", nargs="+", default=[], help="字幕高亮关键词列表")
    parser.add_argument(
        "--preprocess",
        default="off",
        choices=["off", "natural", "tight"],
        help="视频前置节奏优化：off/natural/tight",
    )
    parser.add_argument(
        "--preprocess-transition",
        default="auto",
        choices=["auto", "off"],
        help="节奏优化后的切口转场：auto/off",
    )
    parser.add_argument(
        "--style-preset",
        dest="style_preset",
        default="auto",
        choices=["auto", "tech", "business", "knowledge", "emotional", "podcast"],
        help="整片视觉风格 preset",
    )

    # ── 信息卡 ──
    parser.add_argument("--cards-file", dest="cards_file", default=None,
                        help="信息卡 YAML/JSON 配置文件路径")
    parser.add_argument("--demo-cards", action="store_true", help="使用内置演示信息卡")

    # ── AI 自动生成信息卡 ──
    parser.add_argument("--ai-provider", dest="ai_provider", default=None,
                        choices=["openai", "deepseek", "qwen"],
                        help="AI 服务商（自动生成信息卡）")
    parser.add_argument("--ai-key", dest="ai_key", default=None, help="AI API Key")
    parser.add_argument("--ai-instruction", dest="ai_instruction", default="",
                        help="AI 生成额外指令")
    parser.add_argument("--save-yaml", dest="save_yaml", default=None,
                        help="保存 AI 生成的 YAML 到指定路径")

    # ── 触发引擎 ──
    parser.add_argument("--use-triggers", action="store_true",
                        help="启用语音触发引擎（根据字幕关键词自动切换卡片）")

    # ── 自动配乐 ──
    parser.add_argument("--music-key", dest="music_key", default=None,
                        help="MiniMax API Key（启用自动配乐）")
    parser.add_argument("--music-volume", dest="music_volume", type=float, default=0.25,
                        help="背景音乐音量 0~1（默认 0.25）")

    args = parser.parse_args()

    # ── 加载配置 ──────────────────────────────────────────────────────
    config = load_config(args.config)
    if args.no_face:
        config["face_detection"]["enabled"] = False
    if args.whisper_model:
        config["whisper"]["model_size"] = args.whisper_model
    config["style_preset"] = args.style_preset
    config.setdefault("video_preprocess", {})
    config["video_preprocess"]["mode"] = args.preprocess
    config["video_preprocess"]["transition"] = args.preprocess_transition

    # ── 获取字幕 ──────────────────────────────────────────────────────
    subtitle_segments = []
    if args.srt:
        print(f"[Main] 从 SRT 加载字幕: {args.srt}")
        subtitle_segments = load_subtitles_from_srt(args.srt)
    else:
        whisper_cfg = config.get("whisper", {})
        cache_dir = str(Path(args.output).parent / ".subtitle_cache")
        subtitle_segments = transcribe_video(
            args.input,
            model_size=whisper_cfg.get("model_size", "base"),
            language=whisper_cfg.get("language", "zh"),
            cache_dir=cache_dir,
            word_timestamps=bool(whisper_cfg.get("word_timestamps", True)),
            merge_short_segments=bool(whisper_cfg.get("merge_short_segments", True)),
            min_segment_duration=float(whisper_cfg.get("min_segment_duration", 0.6)),
            max_merge_gap=float(whisper_cfg.get("max_merge_gap", 0.18)),
        )
    print(f"[Main] 字幕段数: {len(subtitle_segments)}")

    source_video_path = args.input
    if args.preprocess != "off":
        preprocess_output = str(Path(args.output).parent / f"{Path(args.input).stem}_precut.mp4")
        preprocess_result = preprocess_video_for_pacing(
            args.input,
            subtitle_segments,
            preprocess_output,
            mode=args.preprocess,
            transition_mode=args.preprocess_transition,
        )
        if preprocess_result.report:
            print(f"[Main] {preprocess_result.report}")
        if preprocess_result.edited:
            source_video_path = preprocess_result.video_path
            subtitle_segments = transcribe_video(
                source_video_path,
                model_size=whisper_cfg.get("model_size", "base"),
                language=whisper_cfg.get("language", "zh"),
                cache_dir=cache_dir,
                word_timestamps=bool(whisper_cfg.get("word_timestamps", True)),
                merge_short_segments=bool(whisper_cfg.get("merge_short_segments", True)),
                min_segment_duration=float(whisper_cfg.get("min_segment_duration", 0.6)),
                max_merge_gap=float(whisper_cfg.get("max_merge_gap", 0.18)),
            )
            print(f"[Main] 预剪后字幕段数: {len(subtitle_segments)}")

    background_profile = analyze_video_background(source_video_path)
    if args.style_preset == "auto":
        effective_style_preset, style_reason, _ = recommend_style_preset(
            subtitle_segments,
            background_profile=background_profile,
        )
    else:
        effective_style_preset = args.style_preset
        style_reason = f"手动选择 {args.style_preset}"
    print(f"[Main] 风格选择: {effective_style_preset}（{style_reason}）")

    # ── 获取信息卡 ────────────────────────────────────────────────────
    extra_keywords = list(args.keywords)
    cards = []

    if args.ai_provider and args.ai_key:
        # AI 自动生成
        print(f"[Main] AI 自动生成信息卡（{args.ai_provider}）...")
        from src.ai_generator.card_generator import AICardGenerator
        gen = AICardGenerator(provider=args.ai_provider, api_key=args.ai_key)
        cards, kw, yaml_text = gen.generate_and_parse(
            subtitle_segments,
            extra_instruction=args.ai_instruction,
            save_yaml_to=args.save_yaml,
        )
        extra_keywords += kw
        print(f"[Main] AI 生成了 {len(cards)} 张信息卡，关键词: {kw}")

    elif args.demo_cards:
        cards = build_demo_cards()

    elif args.cards_file:
        cards, file_kw = load_cards_from_file(args.cards_file)
        extra_keywords += file_kw

    if subtitle_segments and cards:
        terms = list(extra_keywords)
        whisper_cfg = config.get("whisper", {})
        if whisper_cfg.get("known_terms_enabled", True):
            terms.extend(load_known_terms(whisper_cfg.get("known_terms_dict")))
        for card in cards:
            if isinstance(card, InfoCard):
                terms.extend(getattr(card, "highlight_words", []) or [])
                terms.append(getattr(card, "trigger_keyword", "") or "")
                terms.append(getattr(card, "title", "") or "")
        subtitle_segments = correct_subtitles_with_terms(subtitle_segments, terms)
        align_trigger_cards(cards, subtitle_segments)
        enrich_trigger_cards_with_context(cards, subtitle_segments)

    # ── 触发引擎 ──────────────────────────────────────────────────────
    if args.use_triggers and subtitle_segments and cards:
        from src.ai_generator.trigger_engine import TriggerEngine
        engine = TriggerEngine()
        events = engine.scan(subtitle_segments)
        engine.print_report(events)
        if events:
            cards = engine.apply_triggers(events, cards, subtitle_segments)

    config, cards, _ = apply_style_preset(config, cards, effective_style_preset)
    if effective_style_preset == "auto":
        cards = auto_match_templates(cards)
    config, adaptive_color = apply_background_adaptive_style(
        config,
        effective_style_preset,
        background_profile,
    )
    print(f"[Main] 背景自适应高亮: rgb{tuple(adaptive_color)}")

    # ── 处理视频 ──────────────────────────────────────────────────────
    processor = VideoProcessor(config)
    processor.process(
        input_path=source_video_path,
        output_path=args.output,
        subtitle_segments=subtitle_segments,
        cards=cards,
        highlight_keywords=extra_keywords if extra_keywords else None,
    )

    # ── 自动配乐（可选）──────────────────────────────────────────────
    if args.music_key:
        print("\n[Main] 🎵 生成背景音乐...")
        try:
            import cv2
            from src.ai_generator.music_generator import MusicGenerator

            cap = cv2.VideoCapture(source_video_path)
            fps     = cap.get(cv2.CAP_PROP_FPS) or 30.0
            total_f = int(cap.get(cv2.CAP_PROP_FRAME_COUNT))
            cap.release()
            video_duration = total_f / fps

            music_gen  = MusicGenerator(api_key=args.music_key)
            music_path = str(Path(args.output).parent / "bgm_temp.mp3")

            music_gen.generate_for_video(
                subtitle_segments=subtitle_segments,
                video_duration=video_duration,
                output_music_path=music_path,
                is_instrumental=True,
            )

            mixed = args.output.replace(".mp4", "_bgm.mp4")
            music_gen.mix_into_video(
                video_path=args.output,
                music_path=music_path,
                output_path=mixed,
                video_duration=video_duration,
                music_volume=args.music_volume,
            )
            import os
            os.replace(mixed, args.output)
            print(f"[Main] 🎵 配乐混入完成！音量 {int(args.music_volume*100)}%")
        except Exception as e:
            print(f"[Main] ⚠️ 配乐生成失败（已跳过）: {e}")


if __name__ == "__main__":
    main()
