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
import os
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))

def _missing_dependency_exit(module_name: str):
    print(f"❌ 缺少 Python 依赖：{module_name}")
    print("当前很可能没有使用项目虚拟环境启动。")
    print("")
    print("请改用以下任一方式启动：")
    print("1. source venv/bin/activate && python webui.py")
    print("2. ./venv/bin/python webui.py")
    print("3. 双击运行 start_webui.command")
    print("")
    print("如果 venv 还没安装依赖，请先执行：")
    print("  ./setup_venv.command")
    sys.exit(1)


try:
    import yaml
except ModuleNotFoundError:
    _missing_dependency_exit("pyyaml")

try:
    import gradio as gr
except ModuleNotFoundError:
    _missing_dependency_exit("gradio")

from src.utils.config_loader import load_config
from src.infocard.card_config_loader import load_cards_from_file, load_cards_from_json_str
from src.subtitle.whisper_transcriber import load_subtitles_from_srt, correct_subtitles_with_terms, load_known_terms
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

OUTPUT_DIR = Path(__file__).parent / "output"
OUTPUT_DIR.mkdir(exist_ok=True)

# ── 默认信息卡 JSON（UI 编辑器初始值）──────────────────────────────────
DEFAULT_CARDS_JSON = json.dumps({
    "highlight_keywords": ["关键词1", "关键词2"],
    "cards": [
        {
            "type": "title",
            "big_title": "视频主题\n一句话概括",
            "highlight_words": ["一句话概括"],
            "description": "在这里输入视频简介",
            "start_time": 0,
            "end_time": 6,
            "side": "left",
            "theme": "default",
            "fade_in": 0.5,
            "fade_out": 0.3
        },
        {
            "type": "info",
            "title": "核心要点标题",
            "items": [
                "具体要点一（15字以内）",
                "具体要点二（15字以内）",
                "具体要点三（可选）"
            ],
            "start_time": 6,
            "end_time": 999,
            "side": "auto",
            "theme": "default",
            "fade_in": 0.4,
            "fade_out": 0.3
        }
    ]
}, ensure_ascii=False, indent=2)


# ── 主题 → 字幕高亮颜色映射 ──────────────────────────────────────────
THEME_SUBTITLE_COLOR = {
    "tech":          [76, 170, 255],
    "tutorial":      [86, 196, 136],
    "inspirational": [227, 158, 77],
    "emotional":     [224, 116, 124],
    "celebration":   [255, 113, 147],
    "business":      [92, 138, 204],
    "default":       [92, 183, 232],
}

def _dominant_theme(cards_data: dict) -> str:
    """从卡片列表中提取出现最多的主题"""
    from collections import Counter
    themes = [c.get("theme", "default") for c in cards_data.get("cards", [])]
    return Counter(themes).most_common(1)[0][0] if themes else "default"


def _resolve_effective_style(
    requested_style: str,
    subtitle_segments: list[dict],
    video_path: str,
) -> tuple[str, str, dict, list[dict]]:
    """解析实际生效的风格，并返回推荐原因、背景画像、Top3候选列表。"""
    background_profile = analyze_video_background(video_path)
    if requested_style == "auto":
        style_name, style_reason, top3 = recommend_style_preset(
            subtitle_segments,
            background_profile=background_profile,
        )
        return style_name, style_reason, background_profile, top3

    return requested_style, f"手动选择 {requested_style}", background_profile, []


# ── AI 生成信息卡 ─────────────────────────────────────────────────────
def _get_path(f) -> str:
    """兼容 Gradio 新旧版本：新版返回字符串路径，旧版返回文件对象"""
    if f is None:
        return None
    return f if isinstance(f, str) else f.name


def _whisper_transcribe_kwargs(config: dict, whisper_model: str, whisper_lang: str, cache_dir: str) -> dict:
    whisper_cfg = (config or {}).get("whisper", {})
    return {
        "model_size": whisper_model or whisper_cfg.get("model_size", "base"),
        "language": whisper_lang if whisper_lang != "auto" else None,
        "cache_dir": cache_dir,
        "word_timestamps": bool(whisper_cfg.get("word_timestamps", True)),
        "merge_short_segments": bool(whisper_cfg.get("merge_short_segments", True)),
        "min_segment_duration": float(whisper_cfg.get("min_segment_duration", 0.6)),
        "max_merge_gap": float(whisper_cfg.get("max_merge_gap", 0.18)),
    }


def _maybe_preprocess_video(
    video_path: str,
    subtitle_segments: list[dict],
    config: dict,
    preprocess_mode: str,
    preprocess_transition: str,
    whisper_model: str,
    whisper_lang: str,
    progress_base: float,
    progress_span: float,
    progress=gr.Progress(),
) -> tuple[str, list[dict], str]:
    if preprocess_mode == "off" or not video_path:
        return video_path, subtitle_segments, ""

    precut_dir = OUTPUT_DIR / ".precut"
    precut_dir.mkdir(exist_ok=True)
    precut_path = str(precut_dir / f"{Path(video_path).stem}_precut.mp4")

    def _cb(pct: float, msg: str):
        progress(progress_base + progress_span * pct, desc=msg)

    result = preprocess_video_for_pacing(
        video_path,
        subtitle_segments,
        precut_path,
        mode=preprocess_mode,
        transition_mode=preprocess_transition,
        progress_callback=_cb,
    )
    if not result.edited:
        return video_path, subtitle_segments, result.report

    progress(progress_base + progress_span * 0.70, desc="✂️ 节奏优化完成，重新转录剪后视频...")
    from src.subtitle.whisper_transcriber import transcribe_video
    cache_dir = str(OUTPUT_DIR / ".subtitle_cache")
    new_segments = transcribe_video(
        result.video_path,
        **_whisper_transcribe_kwargs(config, whisper_model, whisper_lang, cache_dir),
    )
    return result.video_path, new_segments, result.report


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
            config = load_config()
            cache_dir = str(OUTPUT_DIR / ".subtitle_cache")
            progress(0.2, desc="Whisper 转录中...")
            subtitle_segments = transcribe_video(video_path, **_whisper_transcribe_kwargs(config, whisper_model, whisper_lang, cache_dir))
        except Exception as e:
            return DEFAULT_CARDS_JSON, f"❌ Whisper 转录失败: {e}"
    else:
        return DEFAULT_CARDS_JSON, "❌ 请先上传视频或 SRT 文件"

    if not subtitle_segments:
        return DEFAULT_CARDS_JSON, "❌ 未获取到字幕内容"

    progress(0.5, desc=f"调用 {ai_provider} 生成信息卡...")

    try:
        import cv2 as _cv2
        _cap = _cv2.VideoCapture(video_path) if video_path else None
        if _cap and _cap.isOpened():
            _fps = _cap.get(_cv2.CAP_PROP_FPS) or 30.0
            _total = int(_cap.get(_cv2.CAP_PROP_FRAME_COUNT))
            _cap.release()
            video_duration = _total / _fps
        else:
            video_duration = subtitle_segments[-1]["end"] if subtitle_segments else 60.0

        from src.ai_generator.card_generator import AICardGenerator
        gen = AICardGenerator(
            provider=ai_provider,
            api_key=ai_api_key.strip(),
        )
        yaml_save_path = str(OUTPUT_DIR / "ai_generated_cards.yaml")
        # 与全自动模式使用相同的 AUTO_SYSTEM_PROMPT，保证卡片格式/样式一致
        cards, keywords, yaml_text = gen.auto_generate_all(
            subtitle_segments,
            video_duration=video_duration,
            save_yaml_to=yaml_save_path,
        )
        subtitle_segments = correct_subtitles_with_terms(
            subtitle_segments,
            _collect_term_candidates_with_dictionary(config, cards, keywords),
        )

        # 附加用户额外指令时，再做一次精调
        if ai_extra_instruction.strip():
            try:
                cards2, kw2, yaml2 = gen.generate_and_parse(
                    subtitle_segments,
                    extra_instruction=ai_extra_instruction.strip(),
                )
                cards, keywords, yaml_text = cards2, kw2, yaml2
            except Exception:
                pass  # 额外指令精调失败，保留自动生成结果

        align_trigger_cards(cards, subtitle_segments)
        enrich_trigger_cards_with_context(cards, subtitle_segments)

        data = yaml.safe_load(yaml_text)
        raw_cards = data.get("cards", [])
        for idx, card in enumerate(cards):
            if idx >= len(raw_cards):
                break
            raw_cards[idx]["start_time"] = round(float(card.start_time), 2)
            raw_cards[idx]["end_time"] = round(float(card.end_time), 2)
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


# ── 结果摘要 HTML 卡 ──────────────────────────────────────────────────
_STYLE_COLORS = {
    "tech":      "#0088ff",
    "business":  "#5577bb",
    "knowledge": "#22aa55",
    "emotional": "#9966dd",
    "podcast":   "#ee8822",
    "auto":      "#555",
}
_STYLE_LABELS  = {"tech":"科技","business":"商业","knowledge":"知识",
                  "emotional":"情绪","podcast":"播客","auto":"自动"}
_PLATFORM_LABELS = {"youtube":"YouTube 16:9","douyin":"抖音 9:16",
                    "wechat":"微信视频号 6:7","instagram":"Instagram 1:1"}

def _build_result_html(
    output_path: str,
    num_cards: int,
    num_subtitles: int,
    style: str,
    platform: str,
    cards: list | None = None,
    duration: float = 0.0,
    is_regen: bool = False,
    style_top3: list | None = None,
    style_reason: str = "",
    preprocess_report: str = "",
) -> str:
    """构建结果区域的摘要 HTML 卡片"""
    try:
        size_mb = Path(output_path).stat().st_size / 1024 / 1024
        size_str = f"{size_mb:.1f} MB"
    except Exception:
        size_str = "—"

    col  = _STYLE_COLORS.get(style, "#555")
    sl   = _STYLE_LABELS.get(style, style)
    pl   = _PLATFORM_LABELS.get(platform, platform)
    regen_tag = (
        '<span style="background:#00c853;color:#fff;padding:1px 8px;'
        'border-radius:10px;font-size:11px;margin-left:6px">⚡ 快速重渲染</span>'
        if is_regen else ""
    )
    duration = max(float(duration or 0.0), 1.0)

    timeline_html = ""
    if cards:
        layer_rows = {
            "title": [],
            "structure": [],
            "trigger": [],
        }
        color_map = {
            "title": "#7ad7ff",
            "structure": "#6aa9ff",
            "trigger": "#ffb454",
        }
        label_map = {
            "title": "标题卡",
            "structure": "结构卡",
            "trigger": "提示卡",
        }

        for card in cards:
            if hasattr(card, "big_title"):
                layer = "title"
                card_title = getattr(card, "big_title", "") or "标题卡"
            else:
                layer = getattr(card, "layer", "structure") or "structure"
                card_title = getattr(card, "title", "") or "未命名卡片"

            start = max(0.0, float(getattr(card, "start_time", 0.0) or 0.0))
            end = max(start + 0.1, float(getattr(card, "end_time", start + 0.1) or (start + 0.1)))
            left_pct = max(0.0, min(100.0, start / duration * 100.0))
            width_pct = max(1.2, min(100.0 - left_pct, (end - start) / duration * 100.0))
            bar_title = f"{card_title}  {start:.1f}s → {end:.1f}s".replace('"', "&quot;")
            short_label = card_title.replace("<", "‹").replace(">", "›").split("\n")[0][:14]
            layer_rows.setdefault(layer, []).append(
                f'<div title="{bar_title}" style="position:absolute;left:{left_pct:.2f}%;'
                f'width:{width_pct:.2f}%;top:5px;bottom:5px;border-radius:999px;'
                f'background:{color_map.get(layer, "#888")};opacity:.92;overflow:hidden;'
                f'border:1px solid rgba(255,255,255,.16);">'
                f'<span style="display:block;padding:2px 8px;font-size:10px;color:#08111d;'
                f'font-weight:700;white-space:nowrap;text-overflow:ellipsis;overflow:hidden;">{short_label}</span>'
                f'</div>'
            )

        row_html = []
        for layer in ("title", "structure", "trigger"):
            bars = "".join(layer_rows.get(layer, [])) or (
                '<div style="position:absolute;left:0;right:0;top:0;bottom:0;'
                'display:flex;align-items:center;color:#536076;font-size:11px;padding-left:8px;">—</div>'
            )
            row_html.append(
                f'<div style="display:grid;grid-template-columns:72px 1fr;gap:10px;align-items:center;margin-top:8px;">'
                f'<div style="font-size:11px;color:#8fa0b9;">{label_map[layer]}</div>'
                f'<div style="position:relative;height:28px;background:#171d29;border-radius:8px;overflow:hidden;'
                f'border:1px solid rgba(255,255,255,.05);">{bars}</div>'
                f'</div>'
            )

        tick_step = max(5, int(duration / 6 / 5) * 5 or 5)
        ticks = []
        t = 0
        while t <= duration + 0.001:
            left = min(100.0, t / duration * 100.0)
            ticks.append(
                f'<div style="position:absolute;left:{left:.2f}%;top:0;bottom:0;width:1px;'
                f'background:rgba(255,255,255,.06);"></div>'
                f'<div style="position:absolute;left:{left:.2f}%;top:-15px;transform:translateX(-50%);'
                f'font-size:10px;color:#66748b;">{int(t)}s</div>'
            )
            t += tick_step

        timeline_html = (
            '<div style="margin-top:14px;padding-top:14px;border-top:1px solid rgba(255,255,255,.06);">'
            '<div style="display:flex;justify-content:space-between;align-items:center;margin-bottom:4px;">'
            '<span style="font-size:12px;color:#d6dfec;font-weight:600;">⏱ 卡片时间线预览</span>'
            f'<span style="font-size:11px;color:#7f8ca3;">总时长 {duration:.0f}s</span>'
            '</div>'
            '<div style="position:relative;margin:18px 0 2px 82px;height:0;">'
            + "".join(ticks) +
            '</div>'
            + "".join(row_html) +
            '</div>'
        )

    preprocess_html = ""
    if preprocess_report:
        preprocess_html = (
            '<div style="margin-top:12px;padding-top:12px;border-top:1px solid rgba(255,255,255,.06);">'
            '<div style="font-size:12px;color:#d6dfec;font-weight:600;margin-bottom:6px;">✂️ 智能节奏优化结果</div>'
            f'<div style="background:#171d29;border:1px solid rgba(255,255,255,.05);border-radius:8px;'
            f'padding:10px 12px;color:#9fb0c9;font-size:12px;line-height:1.6;">{preprocess_report}</div>'
            '</div>'
        )

    # ── Top3 候选推荐区域 ─────────────────────────────────────────────
    top3_html = ""
    if style_top3:
        _badge_colors = {
            "tech": "#1a7ecf", "business": "#b8860b", "knowledge": "#1a8a4a",
            "emotional": "#a0313a", "podcast": "#4a82a0",
        }
        badge_items = []
        for i, cand in enumerate(style_top3):
            s_name = cand.get("style", "")
            s_label = cand.get("label", s_name)
            s_score = cand.get("score", 0.0)
            s_reason = cand.get("reason", "")
            badge_col = _badge_colors.get(s_name, "#555")
            rank_mark = ("🥇 " if i == 0 else "🥈 " if i == 1 else "🥉 ")
            is_active = (s_name == style)
            border_style = (
                f"border:1.5px solid {badge_col};" if is_active
                else "border:1px solid #2a2a4a;"
            )
            badge_items.append(
                f'<div style="flex:1;min-width:0;background:#1a1a2e;{border_style}'
                f'border-radius:8px;padding:8px 10px;overflow:hidden;">'
                f'<div style="display:flex;align-items:center;gap:6px;margin-bottom:4px;">'
                f'<span style="font-size:12px">{rank_mark}</span>'
                f'<span style="background:{badge_col};color:#fff;padding:1px 8px;'
                f'border-radius:8px;font-size:11px;white-space:nowrap">{s_label}</span>'
                f'<span style="color:#67748a;font-size:11px;margin-left:auto">得分 {s_score}</span>'
                f'</div>'
                f'<div style="color:#8090a8;font-size:11px;line-height:1.4;'
                f'white-space:nowrap;overflow:hidden;text-overflow:ellipsis;">{s_reason}</div>'
                f'</div>'
            )
        reason_note = (
            f'<div style="color:#67748a;font-size:11px;margin-bottom:6px;">'
            f'🤖 {style_reason or "基于字幕语义 + 视频背景自动推荐"}</div>'
            if style_reason else ""
        )
        top3_html = (
            '<div style="margin-top:12px;padding-top:12px;border-top:1px solid rgba(255,255,255,.06);">'
            '<div style="font-size:12px;color:#d6dfec;font-weight:600;margin-bottom:6px;">🎨 风格推荐分析</div>'
            + reason_note +
            '<div style="display:flex;gap:8px;flex-wrap:wrap;">'
            + "".join(badge_items) +
            '</div>'
            '<div style="color:#555;font-size:10px;margin-top:6px;">💡 可用上方快切按钮对比不同风格效果</div>'
            '</div>'
        )

    return f"""
<div style="background:#12121e;border:1px solid #2a2a4a;border-radius:10px;
            padding:12px 16px;margin:4px 0 8px;font-family:sans-serif;font-size:13px">
  <div style="display:flex;align-items:center;gap:8px;flex-wrap:wrap">
    <span style="color:#eee;font-weight:600">✅ 处理完成</span>
    {regen_tag}
    <span style="background:{col};color:#fff;padding:1px 10px;
                 border-radius:10px;font-size:12px">{sl}</span>
    <span style="color:#888">{pl}</span>
  </div>
  <div style="display:flex;gap:20px;margin-top:8px;color:#bbb">
    <span>📋 {num_cards} 张卡片</span>
    <span>🎙 {num_subtitles} 段字幕</span>
    <span>📦 {size_str}</span>
  </div>
  {preprocess_html}
  {top3_html}
  {timeline_html}
</div>"""

_EMPTY_RESULT_HTML = (
    '<div style="background:#12121e;border:1px solid #2a2a4a;border-radius:10px;'
    'padding:12px 16px;margin:4px 0 8px;color:#555;font-size:13px;font-family:sans-serif">'
    '⏳ 等待处理…</div>'
)


# ── 全自动一键处理 ────────────────────────────────────────────────────
def _parse_brand_color(hex_str: str):
    """把 #RRGGBB 字符串转为 (R,G,B) tuple，失败返回 None"""
    if not hex_str or not hex_str.strip():
        return None
    h = hex_str.strip().lstrip("#")
    if len(h) != 6:
        return None
    try:
        return tuple(int(h[i:i+2], 16) for i in (0, 2, 4))
    except ValueError:
        return None


def _collect_term_candidates(cards, keywords):
    terms = list(keywords or [])
    for card in cards or []:
        terms.extend(getattr(card, "highlight_words", []) or [])
        terms.append(getattr(card, "trigger_keyword", "") or "")
        terms.append(getattr(card, "title", "") or "")
    return terms


def _collect_term_candidates_with_dictionary(config: dict, cards, keywords):
    terms = _collect_term_candidates(cards, keywords)
    whisper_cfg = (config or {}).get("whisper", {})
    if whisper_cfg.get("known_terms_enabled", True):
        terms.extend(load_known_terms(whisper_cfg.get("known_terms_dict")))
    return terms


def _sync_preprocess_transition(mode: str):
    enabled = (mode or "off") != "off"
    return gr.update(interactive=enabled)


def _color_distance(a, b) -> float:
    if not a or not b:
        return 0.0
    return sum((int(a[i]) - int(b[i])) ** 2 for i in range(3)) ** 0.5


def _mix_color(a, b, amount: float):
    amount = max(0.0, min(1.0, float(amount)))
    return [int(round(a[i] + (b[i] - a[i]) * amount)) for i in range(3)]


def _auto_fix_cards_and_config(cards, config: dict, video_duration: float):
    from src.ai_generator.trigger_time_aligner import (
        _extract_answer_from_existing_items,
        _infer_answer_label,
        _is_generic_context,
        _is_low_quality_answer,
        _is_question_like,
        _looks_like_identity,
        _normalize_existing_context_item,
    )

    video_duration = max(0.0, float(video_duration or 0.0))
    subtitle_cfg = config.setdefault("subtitle", {})
    highlight = subtitle_cfg.get("highlight_color")
    upcoming = subtitle_cfg.get("upcoming_color")
    if isinstance(highlight, (list, tuple)) and isinstance(upcoming, (list, tuple)) and len(highlight) >= 3 and len(upcoming) >= 3:
        hl = [int(v) for v in highlight[:3]]
        up = [int(v) for v in upcoming[:3]]
        if _color_distance(hl, up) < 72.0:
            bg_alpha = float(subtitle_cfg.get("bg_alpha", 0.84))
            neutral = [134, 144, 156] if bg_alpha >= 0.9 else [160, 170, 184]
            subtitle_cfg["upcoming_color"] = _mix_color(hl, neutral, 0.82 if bg_alpha >= 0.9 else 0.74)

    for card in cards or []:
        if getattr(card, "layer", "structure") != "trigger":
            continue

        raw_items = [str(item).strip() for item in (getattr(card, "items", []) or []) if str(item).strip()]
        cleaned_items = []
        for raw in raw_items:
            item = _normalize_existing_context_item(raw)
            if not item or _is_question_like(item) or _is_generic_context(item):
                continue
            cleaned_items.append(item)
        if cleaned_items:
            card.items = cleaned_items[:3]

        if getattr(card, "template", "") == "person_card" and not (getattr(card, "subtitle", "") or "").strip():
            for item in cleaned_items:
                if _looks_like_identity(item):
                    card.subtitle = item
                    card.items = [v for v in card.items if v != item]
                    break

        answer_text = (getattr(card, "_answer_text", "") or "").strip()
        if not answer_text or _is_low_quality_answer(answer_text):
            fallback_answer = _extract_answer_from_existing_items(cleaned_items)
            if not fallback_answer:
                for item in cleaned_items:
                    if _looks_like_identity(item):
                        continue
                    if _is_low_quality_answer(item):
                        continue
                    fallback_answer = item
                    break
            if fallback_answer and not _is_low_quality_answer(fallback_answer):
                setattr(card, "_answer_text", fallback_answer)
                source = " ".join(cleaned_items + [getattr(card, "title", ""), getattr(card, "trigger_keyword", "")])
                setattr(card, "_answer_label", _infer_answer_label(source))

        duration = float(getattr(card, "end_time", 0.0)) - float(getattr(card, "start_time", 0.0))
        if video_duration > 0.0 and duration < 4.0:
            card.end_time = min(video_duration, float(getattr(card, "start_time", 0.0)) + 4.0)

    return cards, config


def _build_auto_generation_direction(
    style_preset: str,
    card_density: str,
    expression_strength: str,
    strategy_strength: str,
) -> str:
    parts = []

    if style_preset != "auto":
        style_labels = {
            "tech": "整体视觉偏科技感",
            "business": "整体视觉偏商业分析感",
            "knowledge": "整体视觉偏知识讲解感",
            "emotional": "整体视觉偏情绪表达感",
            "podcast": "整体视觉偏播客口播感",
        }
        if style_preset in style_labels:
            parts.append(style_labels[style_preset])

    density_labels = {
        "compact": "卡片密度偏精简，只保留最有价值的结构卡和触发卡",
        "balanced": "卡片密度保持标准，不要过多也不要过少",
        "rich": "卡片密度可以更丰富，但仍避免重复和堆砌",
    }
    parts.append(density_labels.get(card_density, density_labels["balanced"]))

    expression_labels = {
        "steady": "表达强度偏稳重，少用过强视觉冲击",
        "balanced": "表达强度保持平衡，信息清晰且有一定节奏感",
        "bold": "表达强度可以更抓眼，重点卡片更突出",
    }
    parts.append(expression_labels.get(expression_strength, expression_labels["balanced"]))

    strategy_labels = {
        "conservative": "自动策略偏保守，宁可少出卡，也不要误触发或提前剧透",
        "balanced": "自动策略保持平衡，优先稳定和自然",
        "aggressive": "自动策略可更积极一些，适当提高触发卡覆盖率，但仍避免明显剧透",
    }
    parts.append(strategy_labels.get(strategy_strength, strategy_labels["balanced"]))

    return "；".join(parts)


def auto_process_video(
    video_file,
    ai_provider: str,
    ai_api_key: str,
    whisper_model: str,
    whisper_lang: str,
    preprocess_mode: str,
    preprocess_transition: str,
    style_preset: str,
    card_density: str,
    expression_strength: str,
    strategy_strength: str,
    enable_music: bool,
    music_api_key: str,
    music_volume: float,
    brand_color_hex: str = "",
    output_platform: str = "youtube",
    custom_vocab_file=None,
    progress=gr.Progress(),
):
    """全自动流水线：上传视频 → Whisper 转录 → AI 分析生成信息卡 → 视频处理"""
    if video_file is None:
        return None, "❌ 请先上传视频文件"
    if not ai_api_key.strip():
        return None, "❌ 请填写 AI API Key（用于自动生成信息卡）"

    video_path = _get_path(video_file)
    source_stem = Path(video_path).stem
    config = load_config()
    config["style_preset"] = style_preset

    # ── 加载自定义词库 ────────────────────────────────────────────────
    if custom_vocab_file:
        vocab_path = _get_path(custom_vocab_file) if not isinstance(custom_vocab_file, str) else custom_vocab_file
        if vocab_path:
            config.setdefault("whisper", {})["known_terms_dict"] = vocab_path
            config["whisper"]["known_terms_enabled"] = True
            print(f"[Vocab] 加载自定义词库: {vocab_path}")

    # ── 1. 转录字幕 ──────────────────────────────────────────────────────
    progress(0.05, desc="🎙️ Whisper 转录中...")
    try:
        from src.subtitle.whisper_transcriber import transcribe_video
        cache_dir = str(OUTPUT_DIR / ".subtitle_cache")
        subtitle_segments = transcribe_video(video_path, **_whisper_transcribe_kwargs(config, whisper_model, whisper_lang, cache_dir))
    except Exception as e:
        return None, f"❌ Whisper 转录失败: {e}"

    if not subtitle_segments:
        return None, "❌ 未获取到字幕内容，请检查视频是否有语音"

    video_path, subtitle_segments, preprocess_report = _maybe_preprocess_video(
        video_path,
        subtitle_segments,
        config,
        preprocess_mode,
        preprocess_transition,
        whisper_model,
        whisper_lang,
        0.12,
        0.10,
        progress,
    )

    progress(0.28, desc=f"✅ 转录完成（{len(subtitle_segments)} 段），AI 分析中...")
    effective_style_preset, style_reason, background_profile, style_top3 = _resolve_effective_style(
        style_preset,
        subtitle_segments,
        video_path,
    )

    # ── 2. 获取视频时长 ───────────────────────────────────────────────────
    try:
        import cv2
        cap = cv2.VideoCapture(video_path)
        fps_v      = cap.get(cv2.CAP_PROP_FPS) or 30.0
        total_f    = int(cap.get(cv2.CAP_PROP_FRAME_COUNT))
        cap.release()
        video_duration = total_f / fps_v
    except Exception:
        video_duration = subtitle_segments[-1]["end"]

    # ── 3. AI 全自动生成信息卡 ────────────────────────────────────────────
    progress(0.32, desc=f"🤖 {ai_provider} 分析字幕、生成信息卡...")
    try:
        from src.ai_generator.card_generator import AICardGenerator
        gen = AICardGenerator(provider=ai_provider, api_key=ai_api_key.strip())
        yaml_save_path = str(OUTPUT_DIR / "auto_generated_cards.yaml")
        auto_direction = _build_auto_generation_direction(
            style_preset=effective_style_preset,
            card_density=card_density,
            expression_strength=expression_strength,
            strategy_strength=strategy_strength,
        )
        cards, keywords, yaml_text = gen.auto_generate_all(
            subtitle_segments,
            video_duration=video_duration,
            save_yaml_to=yaml_save_path,
            extra_instruction=auto_direction,
        )
        subtitle_segments = correct_subtitles_with_terms(
            subtitle_segments,
            _collect_term_candidates_with_dictionary(config, cards, keywords),
        )
        align_trigger_cards(cards, subtitle_segments)
        enrich_trigger_cards_with_context(cards, subtitle_segments)
    except Exception as e:
        import traceback
        return None, f"❌ AI 生成信息卡失败:\n{traceback.format_exc()}"

    # ── 字幕高亮颜色随主题同步 ────────────────────────────────────────────
    if cards:
        try:
            data  = yaml.safe_load(yaml_text)
            theme = _dominant_theme(data)
            hl_color = THEME_SUBTITLE_COLOR.get(theme, THEME_SUBTITLE_COLOR["default"])
            config.setdefault("subtitle", {})["highlight_color"] = hl_color
        except Exception:
            theme = "default"
    else:
        theme = "default"

    # ── 3b. 语音触发引擎（默认开启）────────────────────────────────────────
    trigger_report = ""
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

    config, cards, preset = apply_style_preset(config, cards, effective_style_preset)
    if effective_style_preset == "auto":
        cards = auto_match_templates(cards)
    config, adaptive_color = apply_background_adaptive_style(
        config,
        effective_style_preset,
        background_profile,
    )
    cards, config = _auto_fix_cards_and_config(cards, config, video_duration)
    applied_style = preset.get("name") if preset else effective_style_preset

    progress(0.42, desc=f"🎴 已生成 {len(cards)} 张信息卡（{theme} 主题 / {applied_style} 风格），开始渲染...")

    # ── 4. 处理视频 ───────────────────────────────────────────────────────
    output_path = str(OUTPUT_DIR / f"auto_{source_stem}.mp4")

    def on_progress(pct, msg):
        progress(0.42 + pct * 0.45, desc=msg)

    try:
        processor = VideoProcessor(config)
        processor.process(
            input_path=video_path,
            output_path=output_path,
            subtitle_segments=subtitle_segments,
            cards=cards,
            highlight_keywords=keywords or None,
            progress_callback=on_progress,
            brand_color=_parse_brand_color(brand_color_hex),
            output_platform=output_platform,
        )
    except Exception as e:
        import traceback
        return None, f"❌ 视频处理失败:\n{traceback.format_exc()}"

    # ── 5. 自动配乐（可选）───────────────────────────────────────────────
    music_report = ""
    if enable_music and music_api_key.strip():
        try:
            from src.ai_generator.music_generator import MusicGenerator
            progress(0.90, desc="🎵 生成背景音乐中...")
            music_gen  = MusicGenerator(api_key=music_api_key.strip())
            music_path = str(OUTPUT_DIR / "bgm_auto_temp.mp3")
            music_gen.generate_for_video(
                subtitle_segments=subtitle_segments,
                video_duration=video_duration,
                output_music_path=music_path,
                is_instrumental=True,
            )
            progress(0.95, desc="🎵 混音中...")
            mixed_path = output_path.replace(".mp4", "_with_bgm.mp4")
            music_gen.mix_into_video(
                video_path=output_path,
                music_path=music_path,
                output_path=mixed_path,
                video_duration=video_duration,
                music_volume=music_volume,
            )
            import os
            os.replace(mixed_path, output_path)
            music_report = f"\n🎵 背景音乐: 已混入（音量 {int(music_volume*100)}%）"
        except Exception as e:
            err_str = str(e)
            tip = ("（网络超时）" if "timed out" in err_str.lower()
                   else "（API Key 无效）" if "401" in err_str
                   else "")
            music_report = f"\n⚠️ 配乐失败（已跳过）{tip}: {err_str[:120]}"

    progress(1.0, desc="✅ 完成！")

    size_mb = Path(output_path).stat().st_size / 1024 / 1024
    kw_str  = "、".join(keywords[:6]) if keywords else "（无）"
    auto_cards_json = json.dumps(
        {
            "highlight_keywords": keywords or [],
            "cards": yaml.safe_load(yaml_text).get("cards", []),
        },
        ensure_ascii=False,
        indent=2,
    )
    auto_cards_preview = preview_cards_json(auto_cards_json)

    # 质量自检
    from src.utils.card_qa import run_card_qa
    qa = run_card_qa(cards, video_duration=video_duration, config=config, background_profile=background_profile)
    qa_line = "\n" + qa.summary()

    msg = (
        f"✅ 全自动处理完成！\n"
        f"📦 输出文件: {Path(output_path).name}  ({size_mb:.1f} MB)\n"
        f"🎙️ 字幕段数: {len(subtitle_segments)}\n"
        f"📋 信息卡数: {len(cards)}（主题: {theme} / 风格: {applied_style}）\n"
        f"🧠 风格推荐: {style_reason}\n"
        f"🎨 背景自适应高亮: rgb{tuple(adaptive_color)}\n"
        f"⚙️ 偏好: 密度={card_density} / 表达={expression_strength} / 策略={strategy_strength}\n"
        f"🔑 关键词: {kw_str}"
        f"{f'\\n{preprocess_report}' if preprocess_report else ''}"
        f"{trigger_report}"
        f"{music_report}\n"
        f"💾 卡片配置已保存: {yaml_save_path}"
        f"{qa_line}"
    )
    result_html = _build_result_html(
        output_path, len(cards), len(subtitle_segments),
        style=applied_style, platform=output_platform,
        cards=cards, duration=video_duration, is_regen=False,
        style_top3=style_top3, style_reason=style_reason,
        preprocess_report=preprocess_report,
    )
    return (
        output_path, msg, auto_cards_json, auto_cards_preview,
        json.dumps(subtitle_segments, ensure_ascii=False),  # cache: subtitles
        yaml_text,                                           # cache: yaml
        result_html,
    )


# ── 快速重渲染（跳过 Whisper + AI，只重跑渲染层）──────────────────────────
def auto_rerender_video(
    video_file,
    style_preset: str,
    brand_color_hex: str,
    output_platform: str,
    enable_music: bool,
    music_api_key: str,
    music_volume: float,
    state_subtitles_json: str,
    state_yaml_text: str,
    progress=gr.Progress(),
):
    """重渲染：复用缓存的字幕+卡片，只重跑风格应用与视频渲染，跳过 Whisper/AI。"""
    if not state_subtitles_json or not state_yaml_text:
        return (
            None,
            "⚠️ 没有缓存数据，请先点击「一键全自动处理」完整运行一遍。",
            gr.update(), gr.update(), _EMPTY_RESULT_HTML,
        )
    if video_file is None:
        return None, "❌ 请先上传视频文件", gr.update(), gr.update(), _EMPTY_RESULT_HTML

    video_path = _get_path(video_file)
    config = load_config()
    config["style_preset"] = style_preset

    # ── 从缓存恢复字幕 ───────────────────────────────────────────────────
    progress(0.03, desc="📂 恢复缓存字幕...")
    try:
        subtitle_segments = json.loads(state_subtitles_json)
    except Exception as e:
        return None, f"❌ 字幕缓存解析失败（{e}），请重新全量处理。", gr.update(), gr.update(), _EMPTY_RESULT_HTML
    effective_style_preset, style_reason, background_profile, style_top3 = _resolve_effective_style(
        style_preset,
        subtitle_segments,
        video_path,
    )

    # ── 从缓存恢复卡片 ───────────────────────────────────────────────────
    progress(0.07, desc="🃏 恢复缓存信息卡...")
    try:
        from src.infocard.card_config_loader import load_cards_from_json_str
        cached_data = yaml.safe_load(state_yaml_text)
        keywords = cached_data.get("highlight_keywords", [])
        cards, _ = load_cards_from_json_str(json.dumps(cached_data, ensure_ascii=False))
        align_trigger_cards(cards, subtitle_segments)
        enrich_trigger_cards_with_context(cards, subtitle_segments)
    except Exception as e:
        import traceback
        return None, f"❌ 卡片缓存解析失败:\n{traceback.format_exc()}", gr.update(), gr.update(), _EMPTY_RESULT_HTML

    # ── 字幕高亮色随主题同步 ─────────────────────────────────────────────
    try:
        theme = _dominant_theme(cached_data)
        hl_color = THEME_SUBTITLE_COLOR.get(theme, THEME_SUBTITLE_COLOR["default"])
        config.setdefault("subtitle", {})["highlight_color"] = hl_color
    except Exception:
        theme = "default"

    # ── 应用新风格 ───────────────────────────────────────────────────────
    progress(0.12, desc=f"🎨 应用风格 [{effective_style_preset}]...")
    config, cards, preset = apply_style_preset(config, cards, effective_style_preset)
    if effective_style_preset == "auto":
        cards = auto_match_templates(cards)
    config, adaptive_color = apply_background_adaptive_style(
        config,
        effective_style_preset,
        background_profile,
    )
    video_duration = subtitle_segments[-1]["end"] if subtitle_segments else 60.0
    cards, config = _auto_fix_cards_and_config(cards, config, video_duration)
    applied_style = preset.get("name") if preset else effective_style_preset

    progress(0.18, desc=f"🎬 开始渲染（{len(cards)} 张卡片 / {applied_style} 风格）...")

    # ── 渲染视频 ─────────────────────────────────────────────────────────
    output_path = str(OUTPUT_DIR / f"regen_{Path(video_path).stem}.mp4")

    def on_progress(pct, msg):
        progress(0.18 + pct * 0.68, desc=msg)

    try:
        processor = VideoProcessor(config)
        processor.process(
            input_path=video_path,
            output_path=output_path,
            subtitle_segments=subtitle_segments,
            cards=cards,
            highlight_keywords=keywords or None,
            progress_callback=on_progress,
            brand_color=_parse_brand_color(brand_color_hex),
            output_platform=output_platform,
        )
    except Exception:
        import traceback
        return None, f"❌ 渲染失败:\n{traceback.format_exc()}", gr.update(), gr.update(), _EMPTY_RESULT_HTML

    # ── 可选配乐 ─────────────────────────────────────────────────────────
    music_report = ""
    if enable_music and music_api_key.strip():
        try:
            from src.ai_generator.music_generator import MusicGenerator
            progress(0.90, desc="🎵 生成背景音乐中...")
            video_duration = subtitle_segments[-1]["end"] if subtitle_segments else 60
            music_gen  = MusicGenerator(api_key=music_api_key.strip())
            music_path = str(OUTPUT_DIR / "bgm_regen_temp.mp3")
            music_gen.generate_for_video(
                subtitle_segments=subtitle_segments,
                video_duration=video_duration,
                output_music_path=music_path,
                is_instrumental=True,
            )
            progress(0.95, desc="🎵 混音中...")
            mixed_path = output_path.replace(".mp4", "_with_bgm.mp4")
            music_gen.mix_into_video(
                video_path=output_path,
                music_path=music_path,
                output_path=mixed_path,
                video_duration=video_duration,
                music_volume=music_volume,
            )
            import os
            os.replace(mixed_path, output_path)
            music_report = f"\n🎵 背景音乐: 已混入（音量 {int(music_volume*100)}%）"
        except Exception as e:
            music_report = f"\n⚠️ 配乐失败（已跳过）: {str(e)[:100]}"

    progress(1.0, desc="✅ 重渲染完成！")

    size_mb = Path(output_path).stat().st_size / 1024 / 1024
    auto_cards_json = json.dumps(cached_data, ensure_ascii=False, indent=2)
    auto_cards_preview = preview_cards_json(auto_cards_json)

    from src.utils.card_qa import run_card_qa
    qa = run_card_qa(cards, config=config, background_profile=background_profile)
    qa_line = "\n" + qa.summary()

    msg = (
        f"✅ 重渲染完成！（已跳过 Whisper + AI，节省约 60~120 秒）\n"
        f"📦 输出: {Path(output_path).name}  ({size_mb:.1f} MB)\n"
        f"🎙️ 字幕段数: {len(subtitle_segments)}\n"
        f"📋 信息卡: {len(cards)} 张（主题: {theme} / 风格: {applied_style}）\n"
        f"🎨 风格: {applied_style} / 平台: {output_platform}\n"
        f"🧠 风格推荐: {style_reason}\n"
        f"🎨 背景自适应高亮: rgb{tuple(adaptive_color)}"
        f"{music_report}"
        f"{qa_line}"
    )
    result_html = _build_result_html(
        output_path, len(cards), len(subtitle_segments),
        style=applied_style, platform=output_platform,
        cards=cards, duration=video_duration,
        is_regen=True,
        style_top3=style_top3, style_reason=style_reason,
    )
    return output_path, msg, auto_cards_json, auto_cards_preview, result_html


# ── 主视频处理函数 ─────────────────────────────────────────────────────
def process_video(
    video_file,
    srt_file,
    cards_json,
    whisper_model: str,
    whisper_lang: str,
    preprocess_mode: str,
    preprocess_transition: str,
    style_preset: str,
    disable_face: bool,
    disable_gesture: bool,
    use_trigger_engine: bool,
    enable_music: bool,
    music_api_key: str,
    music_volume: float,
    enable_correction: bool,
    correction_hint: str,
    correction_provider: str,
    correction_api_key: str,
    disable_beauty: bool = False,
    beauty_smooth: float = 0.65,
    beauty_brighten: float = 0.30,
    beauty_bg: float = 0.55,
    beauty_warmth: float = 0.18,
    brand_color_hex: str = "",
    output_platform: str = "youtube",
    progress=gr.Progress(),
):
    """Gradio 主处理函数"""
    if video_file is None:
        return None, "❌ 请先上传视频文件"

    # 兼容 Gradio 新版（返回字符串路径）和旧版（返回文件对象）
    video_path = _get_path(video_file)
    srt_path   = _get_path(srt_file)
    source_stem = Path(video_path).stem

    # 兼容新版 Gradio（gr.Code 可能返回 dict）
    cards_json = _coerce_str(cards_json)

    config = load_config()
    config["style_preset"] = style_preset
    if disable_face:
        config["face_detection"]["enabled"] = False
    if disable_gesture:
        config["gesture_detection"]["enabled"] = False
    # 美化参数写入 config
    config["beauty"] = {
        "enabled":          not disable_beauty,
        "smooth_strength":  beauty_smooth,
        "brighten_strength": beauty_brighten,
        "bg_strength":      beauty_bg,
        "bg_enhance":       beauty_bg > 0,
        "warmth":           beauty_warmth,
    }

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
            subtitle_segments = transcribe_video(video_path, **_whisper_transcribe_kwargs(config, whisper_model, whisper_lang, cache_dir))
            progress(0.25, desc=f"转录完成，{len(subtitle_segments)} 段")
        except Exception as e:
            return None, f"⚠️ Whisper 转录失败（{e}），将跳过字幕继续处理"

    video_path, subtitle_segments, preprocess_report = _maybe_preprocess_video(
        video_path,
        subtitle_segments,
        config,
        preprocess_mode,
        preprocess_transition,
        whisper_model,
        whisper_lang,
        0.18,
        0.10,
        progress,
    )

    # ── AI 字幕校正（可选）──────────────────────────────────────────────
    if enable_correction and subtitle_segments and correction_api_key.strip():
        try:
            from src.subtitle.whisper_transcriber import correct_subtitles
            progress(0.28, desc="🤖 AI 字幕校正中...")
            subtitle_segments = correct_subtitles(
                subtitle_segments,
                api_key=correction_api_key.strip(),
                provider=correction_provider,
                context_hint=correction_hint.strip(),
            )
        except Exception as e:
            print(f"[WebUI] AI 字幕校正失败（已跳过）: {e}")

    effective_style_preset, style_reason, background_profile, style_top3 = _resolve_effective_style(
        style_preset,
        subtitle_segments,
        video_path,
    )

    # ── 加载信息卡 ───────────────────────────────────────────────────────
    cards = []
    keywords = []
    try:
        if cards_json.strip():
            cards, keywords = load_cards_from_json_str(cards_json)
            subtitle_segments = correct_subtitles_with_terms(
                subtitle_segments,
                _collect_term_candidates_with_dictionary(config, cards, keywords),
            )
            align_trigger_cards(cards, subtitle_segments)
            enrich_trigger_cards_with_context(cards, subtitle_segments)
    except Exception as e:
        return None, f"❌ 信息卡 JSON 解析失败: {e}"

    # ── 字幕颜色随卡片主题自动同步 ──────────────────────────────────────
    if cards:
        try:
            data = json.loads(cards_json) if cards_json.strip() else {}
            theme = _dominant_theme(data)
            hl_color = THEME_SUBTITLE_COLOR.get(theme, THEME_SUBTITLE_COLOR["default"])
            config.setdefault("subtitle", {})["highlight_color"] = hl_color
        except Exception:
            pass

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

    config, cards, preset = apply_style_preset(config, cards, effective_style_preset)
    if effective_style_preset == "auto":
        cards = auto_match_templates(cards)
    config, adaptive_color = apply_background_adaptive_style(
        config,
        effective_style_preset,
        background_profile,
    )
    video_duration = subtitle_segments[-1]["end"] if subtitle_segments else 60.0
    cards, config = _auto_fix_cards_and_config(cards, config, video_duration)
    applied_style = preset.get("name") if preset else effective_style_preset

    progress(0.30, desc="开始处理视频帧...")

    # ── 处理视频 ─────────────────────────────────────────────────────────
    output_path = str(OUTPUT_DIR / f"output_{source_stem}.mp4")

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
            brand_color=_parse_brand_color(brand_color_hex),
            output_platform=output_platform,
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
            err_str = str(e)
            if "timed out" in err_str.lower() or "timeout" in err_str.lower():
                tip = "（网络超时：MiniMax 服务器响应慢，可稍后重试或检查网络/API Key）"
            elif "401" in err_str or "unauthorized" in err_str.lower():
                tip = "（API Key 无效，请检查 MiniMax API Key 是否正确）"
            elif "429" in err_str:
                tip = "（请求过于频繁，请稍后重试）"
            else:
                tip = ""
            music_report = f"\n⚠️ 配乐生成失败（已跳过）{tip}:\n  {err_str}"

    progress(1.0, desc="✅ 完成！")

    size_mb = Path(output_path).stat().st_size / 1024 / 1024
    msg = (
        f"✅ 处理完成！\n"
        f"📦 输出: {Path(output_path).name} ({size_mb:.1f} MB)\n"
        f"🎙️ 字幕段数: {len(subtitle_segments)}\n"
        f"📋 信息卡数: {len(cards)}\n"
        f"🎨 风格: {applied_style}\n"
        f"🧠 风格推荐: {style_reason}\n"
        f"🎨 背景自适应高亮: rgb{tuple(adaptive_color)}"
        f"{f'\\n{preprocess_report}' if preprocess_report else ''}"
        f"{trigger_report}"
        f"{music_report}"
    )
    return output_path, msg


def _coerce_str(v) -> str:
    """兼容新版 Gradio：gr.Code 可能返回 dict {'value': ..., 'language': ...}"""
    if isinstance(v, dict):
        return v.get("value") or v.get("code") or "{}"
    return str(v) if v else "{}"


def _coerce_float(v, default: float = 60.0) -> float:
    """兼容新版 Gradio：gr.Number 可能返回 dict 或 None"""
    if isinstance(v, dict):
        v = v.get("value", default)
    try:
        return float(v) if v is not None else default
    except (TypeError, ValueError):
        return default


def build_timeline_html(cards_json, duration) -> str:
    """生成可交互时间轴 HTML，支持拖拽调整信息卡时间"""
    cards_json = _coerce_str(cards_json)
    duration   = _coerce_float(duration, 60.0)

    try:
        data = json.loads(cards_json) if cards_json.strip() else {}
        cards = data.get("cards", [])
    except Exception:
        cards = []

    duration = max(duration, 10.0)
    cards_json_escaped = json.dumps(cards).replace("'", "\\'").replace("</", "<\\/")

    CARD_COLORS = {
        "title": "#00d4ff",
        "info":  "#4a9eff",
    }

    card_blocks_html = ""
    for i, c in enumerate(cards):
        ctype  = c.get("type", "info")
        start  = float(c.get("start_time", 0))
        end    = float(c.get("end_time", start + 5))
        color  = CARD_COLORS.get(ctype, "#4a9eff")
        title  = c.get("big_title", c.get("title", f"卡片 {i+1}")).replace('"', '&quot;').split("\n")[0]
        left_pct  = start / duration * 100
        width_pct = max((end - start) / duration * 100, 0.5)
        card_blocks_html += f"""
        <div class="tl-card" data-idx="{i}" data-start="{start}" data-end="{end}"
             style="left:{left_pct:.3f}%;width:{width_pct:.3f}%;background:{color};"
             title="{title}  {start}s → {end}s">
          <div class="tl-card-label">{title}</div>
          <div class="tl-handle tl-handle-l" data-idx="{i}" data-side="left"></div>
          <div class="tl-handle tl-handle-r" data-idx="{i}" data-side="right"></div>
        </div>"""

    # 时间刻度
    tick_step = max(5, int(duration / 10 / 5) * 5)
    ticks_html = ""
    t = 0
    while t <= duration:
        pct = t / duration * 100
        ticks_html += f'<div class="tl-tick" style="left:{pct:.2f}%"><span>{int(t)}s</span></div>'
        t += tick_step

    html = f"""
<div id="tl-root" style="font-family:sans-serif;background:#0f0f14;border-radius:10px;padding:14px;color:#eee;">
  <div style="display:flex;align-items:center;justify-content:space-between;margin-bottom:10px;">
    <span style="font-size:13px;color:#888;">⏱ 拖拽卡片边缘调整时间，拖拽主体移动位置</span>
    <span style="font-size:12px;color:#00d4ff;">总时长 {duration:.0f}s</span>
  </div>

  <div id="tl-bar" style="position:relative;height:54px;background:#1a1a24;border-radius:6px;overflow:visible;cursor:default;">
    {ticks_html}
    {card_blocks_html}
    <div id="tl-cursor" style="position:absolute;top:0;bottom:0;width:2px;background:#ff4466;pointer-events:none;display:none;"></div>
  </div>

  <div id="tl-info" style="margin-top:8px;font-size:12px;color:#aaa;min-height:18px;"></div>
</div>

<style>
.tl-tick{{position:absolute;top:0;bottom:0;border-left:1px solid #333;pointer-events:none;}}
.tl-tick span{{position:absolute;bottom:2px;left:3px;font-size:10px;color:#555;white-space:nowrap;}}
.tl-card{{position:absolute;top:8px;height:38px;border-radius:4px;opacity:.85;transition:opacity .1s;
  box-sizing:border-box;border:1px solid rgba(255,255,255,.2);overflow:hidden;cursor:grab;user-select:none;min-width:6px;}}
.tl-card:hover{{opacity:1;z-index:10;}}
.tl-card-label{{font-size:11px;color:#fff;padding:3px 18px 0 6px;overflow:hidden;white-space:nowrap;text-overflow:ellipsis;}}
.tl-handle{{position:absolute;top:0;bottom:0;width:8px;background:rgba(255,255,255,.25);cursor:ew-resize;}}
.tl-handle-l{{left:0;border-radius:4px 0 0 4px;}}
.tl-handle-r{{right:0;border-radius:0 4px 4px 0;}}
</style>

<script>
(function(){{
  const duration = {duration};
  let cards = {cards_json_escaped};
  const bar = document.getElementById('tl-bar');
  const info = document.getElementById('tl-info');
  if (!bar) return;

  let drag = null;   // {{idx, side, startX, origStart, origEnd, barW}}

  function pxToSec(px, barW){{ return px / barW * duration; }}

  function clamp(v, lo, hi){{ return Math.max(lo, Math.min(hi, v)); }}

  function formatTime(s){{ return s.toFixed(1) + 's'; }}

  function syncToGradio(){{
    // 写入隐藏 textbox（供 Python 读取）
    const selector = '#tl-sync-box textarea, #tl-sync-box input';
    const el = document.querySelector(selector);
    if (el){{
      el.value = JSON.stringify(cards);
      el.dispatchEvent(new Event('input', {{bubbles:true}}));
    }}
    info.textContent = '✅ 已更新 — 点击「↑ 同步到编辑器」写回 JSON';
  }}

  bar.addEventListener('mousedown', function(e){{
    const card = e.target.closest('.tl-card');
    if (!card) return;
    const idx = parseInt(card.dataset.idx);
    const isHandle = e.target.classList.contains('tl-handle');
    const side = isHandle ? e.target.dataset.side : 'move';
    const barW = bar.getBoundingClientRect().width;
    drag = {{
      idx, side,
      startX: e.clientX,
      origStart: cards[idx].start_time,
      origEnd:   cards[idx].end_time,
      barW,
    }};
    bar.style.cursor = side === 'move' ? 'grabbing' : 'ew-resize';
    e.preventDefault();
  }});

  document.addEventListener('mousemove', function(e){{
    if (!drag) return;
    const dx = e.clientX - drag.startX;
    const dSec = pxToSec(dx, drag.barW);
    const c = cards[drag.idx];
    const minDur = 0.5;

    if (drag.side === 'left'){{
      c.start_time = clamp(drag.origStart + dSec, 0, drag.origEnd - minDur);
    }} else if (drag.side === 'right'){{
      c.end_time = clamp(drag.origEnd + dSec, drag.origStart + minDur, duration);
    }} else {{
      const dur = drag.origEnd - drag.origStart;
      c.start_time = clamp(drag.origStart + dSec, 0, duration - dur);
      c.end_time   = c.start_time + dur;
    }}

    // 实时更新卡片位置
    const el = bar.querySelector('[data-idx="' + drag.idx + '"].tl-card');
    if (el){{
      el.style.left  = (c.start_time / duration * 100) + '%';
      el.style.width = Math.max((c.end_time - c.start_time) / duration * 100, 0.5) + '%';
      el.title = (el.querySelector('.tl-card-label').textContent) + '  ' +
                 formatTime(c.start_time) + ' → ' + formatTime(c.end_time);
    }}
    info.textContent = '卡片 ' + (drag.idx+1) + ': ' + formatTime(c.start_time) + ' → ' + formatTime(c.end_time);
  }});

  document.addEventListener('mouseup', function(){{
    if (drag){{
      bar.style.cursor = 'default';
      // 四舍五入到0.1s
      const c = cards[drag.idx];
      c.start_time = Math.round(c.start_time * 10) / 10;
      c.end_time   = Math.round(c.end_time   * 10) / 10;
      syncToGradio();
      drag = null;
    }}
  }});
}})();
</script>
"""
    return html


def timeline_sync_to_editor(sync_value, cards_json) -> str:
    """将时间轴拖拽结果同步回 JSON 编辑器"""
    sync_value = _coerce_str(sync_value)
    cards_json = _coerce_str(cards_json)
    if not sync_value or not sync_value.strip():
        return cards_json
    try:
        new_cards = json.loads(sync_value)
        try:
            existing = json.loads(cards_json)
        except Exception:
            existing = {}
        existing["cards"] = new_cards
        return json.dumps(existing, ensure_ascii=False, indent=2)
    except Exception:
        return cards_json


def preview_cards_json(cards_json) -> str:
    cards_json = _coerce_str(cards_json)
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


def import_auto_cards_to_manual(auto_cards_json: str, current_manual_json: str) -> str:
    """把全自动生成的卡片配置导入到手动编辑区"""
    auto_cards_json = _coerce_str(auto_cards_json)
    current_manual_json = _coerce_str(current_manual_json)
    if not auto_cards_json or not auto_cards_json.strip():
        return current_manual_json
    try:
        data = json.loads(auto_cards_json)
        return json.dumps(data, ensure_ascii=False, indent=2)
    except Exception:
        return current_manual_json


# ── UI 布局 ────────────────────────────────────────────────────────────
APP_THEME = gr.themes.Base(
    primary_hue="cyan",
    neutral_hue="slate",
    font=["Noto Sans SC", "sans-serif"],
)

APP_CSS = """
.title-text { font-size: 1.5rem; font-weight: bold; color: #00d4ff; }
.card-editor textarea { font-family: monospace; font-size: 13px; }
.ai-section { border: 1px solid #00d4ff33; border-radius: 8px; padding: 4px; }
"""

with gr.Blocks(title="AI 视频剪辑工具") as demo:

    gr.Markdown("""
    # 🎬 AI 视频剪辑自动化工具
    **自动字幕 + 动态信息卡 + 人脸/手势智能定位 + AI 生成 + 自动配乐**
    """)

    with gr.Tabs():

     with gr.TabItem("⚡ 全自动模式（推荐）"):
      gr.Markdown("上传视频 + 填写 AI Key，其余全部自动完成：转录字幕 → AI 分析内容 → 生成信息卡 → 人脸定位 → 渲染输出")
      with gr.Row():
        with gr.Column(scale=1):
            auto_video_input = gr.Video(label="上传视频", sources=["upload"])

            # ── 核心参数（始终可见）────────────────────────────────
            with gr.Group():
                with gr.Row():
                    auto_output_platform = gr.Dropdown(
                        choices=[
                            ("YouTube 横屏 16:9（默认）", "youtube"),
                            ("抖音 / Reels / Shorts 竖屏 9:16", "douyin"),
                            ("微信视频号 竖版 6:7", "wechat"),
                            ("Instagram 方形 1:1", "instagram"),
                        ],
                        value="youtube",
                        label="输出平台",
                    )
                    auto_style_preset = gr.Dropdown(
                        choices=[
                            ("自动保持内容主题", "auto"),
                            ("科技", "tech"),
                            ("商业", "business"),
                            ("知识", "knowledge"),
                            ("情绪", "emotional"),
                            ("播客", "podcast"),
                        ],
                        value="auto",
                        label="视觉风格",
                    )
                with gr.Row():
                    auto_brand_color = gr.Textbox(
                        label="品牌主色（HEX，可选）",
                        placeholder="留空时自动适配视频与风格",
                        lines=1,
                    )
                    auto_strategy_strength = gr.Dropdown(
                        choices=[
                            ("平衡（推荐）", "balanced"),
                            ("保守", "conservative"),
                            ("积极", "aggressive"),
                        ],
                        value="balanced",
                        label="自动策略",
                    )
                auto_ai_key = gr.Textbox(
                    label="AI API Key（DeepSeek / OpenAI / Qwen）",
                    placeholder="sk-...",
                    type="password",
                    lines=1,
                )

            # ── 高级设置（折叠）──────────────────────────────────
            with gr.Accordion("⚙️ 高级设置", open=False):
                gr.Markdown("<small style='color:#888'>以下参数保持默认即可，有需要时再调整。</small>")
                with gr.Row():
                    auto_ai_provider = gr.Dropdown(
                        ["deepseek", "openai", "qwen"],
                        value="deepseek",
                        label="AI 服务商",
                    )
                    auto_whisper_model = gr.Dropdown(
                        ["tiny", "base", "small", "medium", "large-v3"],
                        value="medium",
                        label="Whisper 模型",
                    )
                    auto_whisper_lang = gr.Dropdown(
                        ["zh", "en", "ja", "ko", "auto"],
                        value="zh",
                        label="语言",
                    )
                with gr.Row():
                    auto_preprocess_mode = gr.Dropdown(
                        choices=[
                            ("关闭", "off"),
                            ("自然（推荐）", "natural"),
                            ("紧凑", "tight"),
                        ],
                        value="off",
                        label="智能节奏优化",
                    )
                    auto_preprocess_transition = gr.Dropdown(
                        choices=[
                            ("自动补转场（推荐）", "auto"),
                            ("关闭", "off"),
                        ],
                        value="auto",
                        label="切口转场修复",
                        interactive=False,
                    )
                with gr.Row():
                    auto_card_density = gr.Dropdown(
                        choices=[
                            ("标准（推荐）", "balanced"),
                            ("精简", "compact"),
                            ("丰富", "rich"),
                        ],
                        value="balanced",
                        label="卡片密度",
                    )
                    auto_expression_strength = gr.Dropdown(
                        choices=[
                            ("平衡（推荐）", "balanced"),
                            ("稳重", "steady"),
                            ("抓眼", "bold"),
                        ],
                        value="balanced",
                        label="表达强度",
                    )
                gr.Markdown(
                    "<small style='color:#888'>品牌色会覆盖卡片主题色和字幕高亮色。竖屏模式需要 ffmpeg。</small>"
                )
                gr.Markdown(
                    "<small style='color:#888'>智能节奏优化会先删长停顿/长静音/明显重说，再重新转录剪后视频；自然更稳，紧凑更利落。</small>"
                )
                with gr.Row():
                    auto_custom_vocab = gr.File(
                        label="📚 自定义词库（可选，.txt 或 .yaml）",
                        file_types=[".txt", ".yaml", ".yml"],
                        file_count="single",
                    )
                gr.Markdown(
                    "<small style='color:#888'>"
                    "词库格式：每行一个词，或 YAML 列表。上传后自动修正转录中的专有名词/行业术语。"
                    "</small>"
                )

            # ── 自动配乐（折叠）──────────────────────────────────
            with gr.Accordion("🎵 自动配乐（可选）", open=False):
                auto_enable_music = gr.Checkbox(label="启用自动配乐", value=False)
                auto_music_key = gr.Textbox(
                    label="MiniMax API Key",
                    placeholder="sk-cp-...",
                    type="password",
                    lines=1,
                )
                auto_music_vol = gr.Slider(
                    minimum=0.05, maximum=0.5, value=0.25, step=0.05,
                    label="背景音乐音量",
                )

            with gr.Row():
                auto_btn = gr.Button("⚡ 一键全自动处理", variant="primary", size="lg")
                auto_regen_btn = gr.Button("🔁 按当前偏好重生成", variant="secondary", size="lg")

        with gr.Column(scale=1):
            auto_video_output = gr.Video(label="处理结果", interactive=False)

            # ── 结果摘要卡 ──────────────────────────────────────────────
            auto_result_html = gr.HTML(value=_EMPTY_RESULT_HTML)

            # ── 风格一键快切 ────────────────────────────────────────────
            gr.Markdown(
                "<small style='color:#888'>🎨 **风格快切**：有缓存时直接重渲染，无需重新 AI 生成</small>"
            )
            with gr.Row():
                btn_style_tech = gr.Button("🔬 科技", size="sm", variant="secondary")
                btn_style_biz  = gr.Button("💼 商业", size="sm", variant="secondary")
                btn_style_know = gr.Button("📚 知识", size="sm", variant="secondary")
                btn_style_emo  = gr.Button("💭 情绪", size="sm", variant="secondary")
                btn_style_pod  = gr.Button("🎙 播客", size="sm", variant="secondary")

            auto_status = gr.Textbox(
                label="处理详情", lines=5, interactive=False, value="等待处理..."
            )
            with gr.Accordion("🪄 本次自动生成的卡片配置", open=False):
                auto_cards_editor = gr.Code(
                    value=DEFAULT_CARDS_JSON,
                    language="json",
                    label="自动生成卡片 JSON",
                    elem_classes=["card-editor"],
                )
                auto_cards_preview = gr.Textbox(
                    label="自动卡片预览", lines=5, interactive=False
                )
                import_auto_cards_btn = gr.Button(
                    "⬇ 导入到手动编辑区", variant="secondary", size="sm"
                )

      # 缓存状态：首次全量处理后存入，重生成时直接复用（跳过 Whisper + AI）
      state_subtitles = gr.State(value="")
      state_yaml      = gr.State(value="")

      auto_preprocess_mode.change(
          fn=_sync_preprocess_transition,
          inputs=[auto_preprocess_mode],
          outputs=[auto_preprocess_transition],
      )

      auto_inputs = [
          auto_video_input, auto_ai_provider, auto_ai_key,
          auto_whisper_model, auto_whisper_lang,
          auto_preprocess_mode, auto_preprocess_transition,
          auto_style_preset,
          auto_card_density, auto_expression_strength, auto_strategy_strength,
          auto_enable_music, auto_music_key, auto_music_vol,
          auto_brand_color, auto_output_platform,
          auto_custom_vocab,
      ]
      # 全量处理：输出含缓存 State + 结果卡
      auto_outputs = [
          auto_video_output, auto_status,
          auto_cards_editor, auto_cards_preview,
          state_subtitles, state_yaml,
          auto_result_html,
      ]
      # 重渲染输入：只需视觉相关参数 + 两个缓存 State
      regen_inputs = [
          auto_video_input,
          auto_style_preset, auto_brand_color, auto_output_platform,
          auto_enable_music, auto_music_key, auto_music_vol,
          state_subtitles, state_yaml,
      ]
      regen_outputs = [
          auto_video_output, auto_status,
          auto_cards_editor, auto_cards_preview,
          auto_result_html,
      ]

      auto_btn.click(
        fn=auto_process_video,
        inputs=auto_inputs,
        outputs=auto_outputs,
      )
      auto_regen_btn.click(
        fn=auto_rerender_video,
        inputs=regen_inputs,
        outputs=regen_outputs,
      )

      # 风格快切按钮：用当前缓存重渲染，只换风格
      _style_quick_inputs = [
          auto_video_input,
          auto_brand_color, auto_output_platform,
          auto_enable_music, auto_music_key, auto_music_vol,
          state_subtitles, state_yaml,
      ]
      _style_quick_outputs = [
          auto_video_output, auto_status,
          auto_cards_editor, auto_cards_preview,
          auto_result_html,
      ]
      for _btn, _sname in [
          (btn_style_tech,  "tech"),
          (btn_style_biz,   "business"),
          (btn_style_know,  "knowledge"),
          (btn_style_emo,   "emotional"),
          (btn_style_pod,   "podcast"),
      ]:
          _btn.click(
              fn=lambda *a, _s=_sname: auto_rerender_video(a[0], _s, *a[1:]),
              inputs=_style_quick_inputs,
              outputs=_style_quick_outputs,
          )

     with gr.TabItem("⚙️ 手动 / 高级模式"):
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
                        ["tiny", "base", "small", "medium", "large-v3"],
                        value="medium",
                        label="Whisper 模型",
                    )
                    whisper_lang = gr.Dropdown(
                        ["zh", "en", "ja", "ko", "auto"],
                        value="zh",
                        label="语言",
                    )
                    style_preset = gr.Dropdown(
                        choices=[
                            ("自动/不覆盖", "auto"),
                            ("科技", "tech"),
                            ("商业", "business"),
                            ("知识", "knowledge"),
                            ("情绪", "emotional"),
                            ("播客", "podcast"),
                        ],
                        value="auto",
                        label="视觉风格",
                    )
                with gr.Row():
                    preprocess_mode = gr.Dropdown(
                        choices=[
                            ("关闭", "off"),
                            ("自然（推荐）", "natural"),
                            ("紧凑", "tight"),
                        ],
                        value="off",
                        label="智能节奏优化",
                    )
                    preprocess_transition = gr.Dropdown(
                        choices=[
                            ("自动补转场（推荐）", "auto"),
                            ("关闭", "off"),
                        ],
                        value="auto",
                        label="切口转场修复",
                        interactive=False,
                    )
                with gr.Row():
                    enable_correction = gr.Checkbox(
                        label="🤖 AI 字幕校正（修正错别字/专有名词）",
                        value=False,
                    )
                correction_hint = gr.Textbox(
                    label="视频背景提示（可选，提升专有名词准确率）",
                    placeholder="例如：这是一个 AI 工具教程，涉及 GPT、Whisper、MediaPipe 等技术",
                    lines=1,
                    visible=False,
                )
                correction_provider = gr.Dropdown(
                    ["deepseek", "openai", "qwen"],
                    value="deepseek",
                    label="校正 AI 服务商",
                    visible=False,
                )
                correction_api_key = gr.Textbox(
                    label="校正 API Key",
                    placeholder="sk-...",
                    type="password",
                    lines=1,
                    visible=False,
                )
                # 勾选后展开校正设置
                enable_correction.change(
                    fn=lambda x: [gr.update(visible=x)] * 3,
                    inputs=[enable_correction],
                    outputs=[correction_hint, correction_provider, correction_api_key],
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
                    preview_btn     = gr.Button("👁 预览卡片列表", size="sm")
                    clear_cards_btn = gr.Button("🗑 清空卡片", size="sm")
                cards_preview = gr.Textbox(
                    label="卡片预览", lines=4, interactive=False
                )
                preview_btn.click(preview_cards_json, cards_editor, cards_preview)
                clear_cards_btn.click(lambda: "{}", None, cards_editor)

            # ── 可视化时间轴 ──────────────────────────────────────
            with gr.Accordion("🎞 可视化时间轴（拖拽调整卡片时间）", open=False):
                gr.Markdown("*填写视频总时长后点击「渲染时间轴」，拖拽卡片边缘或主体调整时间，完成后点击「同步到编辑器」*")
                with gr.Row():
                    timeline_duration = gr.Number(
                        value=60, label="视频总时长（秒）", precision=1
                    )
                    render_tl_btn = gr.Button("🎞 渲染时间轴", size="sm")
                    apply_tl_btn  = gr.Button("↑ 同步到编辑器", size="sm", variant="primary")

                timeline_html = gr.HTML(
                    value="<div style='color:#666;padding:10px;'>点击「渲染时间轴」加载</div>"
                )
                # 隐藏 textbox：JS 拖拽结果写入此处，Python 读取后同步到 cards_editor
                tl_sync_box = gr.Textbox(value="", visible=False, elem_id="tl-sync-box")

                render_tl_btn.click(
                    fn=build_timeline_html,
                    inputs=[cards_editor, timeline_duration],
                    outputs=[timeline_html],
                )
                apply_tl_btn.click(
                    fn=timeline_sync_to_editor,
                    inputs=[tl_sync_box, cards_editor],
                    outputs=[cards_editor],
                )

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

            with gr.Accordion("⚙️ 高级选项", open=True):

                gr.Markdown("**🎯 卡片定位**")
                with gr.Row():
                    disable_face    = gr.Checkbox(label="禁用人脸检测（固定卡片位置）", value=False)
                    disable_gesture = gr.Checkbox(label="禁用手势检测", value=False)
                gr.Markdown(
                    "<small style='color:#888'>有手势时卡片优先跟随手势侧；无手势时跟随人脸对侧</small>",
                    visible=True,
                )

                gr.Markdown("**🎯 语音触发引擎**")
                use_trigger_engine = gr.Checkbox(
                    label="启用语音触发引擎（检测「下一页」「重点」等指令词，自动切换卡片）",
                    value=True,
                )

                gr.Markdown("**✨ 人物美化 & 背景光线**")
                with gr.Row():
                    disable_beauty  = gr.Checkbox(label="禁用美化", value=False)
                with gr.Row():
                    beauty_smooth   = gr.Slider(0, 1, value=0.65, step=0.05, label="磨皮强度")
                    beauty_brighten = gr.Slider(0, 1, value=0.30, step=0.05, label="亮肤强度")
                with gr.Row():
                    beauty_bg       = gr.Slider(0, 1, value=0.55, step=0.05, label="背景光线增强")
                    beauty_warmth   = gr.Slider(0, 1, value=0.18, step=0.05, label="色温暖化")

                gr.Markdown("**🎨 品牌 & 输出平台**")
                with gr.Row():
                    output_platform = gr.Dropdown(
                        choices=[
                            ("YouTube 横屏 16:9（默认）", "youtube"),
                            ("抖音 / Reels / Shorts 竖屏 9:16", "douyin"),
                            ("微信视频号 竖版 6:7", "wechat"),
                            ("Instagram 方形 1:1", "instagram"),
                        ],
                        value="youtube",
                        label="输出平台",
                    )
                    brand_color_hex = gr.Textbox(
                        label="品牌主色（HEX，可选）",
                        placeholder="留空时自动适配视频与风格",
                        lines=1,
                    )
                gr.Markdown(
                    "<small style='color:#888'>品牌色覆盖所有卡片强调色 + 字幕高亮色。竖屏/方形输出需要 ffmpeg。</small>"
                )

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

    #### ⚡ 全自动模式（推荐）
    1. 切换到「⚡ 全自动模式」标签页
    2. 上传视频，填入 AI API Key（DeepSeek / OpenAI / Qwen 任选）
    3. 按需展开高级设置，选择“智能节奏优化”先去停顿 / 去重说
    4. 选择平台比例或填入品牌色
    5. 点击「一键全自动处理」— 自动完成：节奏优化 → 转录字幕 → AI 分析内容 → 生成信息卡（含样式/动画）→ 人脸/手势定位 → 美化渲染 → 输出

    #### ⚙️ 手动 / 高级模式
    1. 上传视频（MP4 / MOV / AVI 等）
    2. 可先开启“智能节奏优化”，自动删长静音 / 卡顿 / 明显重说
    3. 上传 SRT 字幕，或留空让 Whisper 自动转录
    4. 信息卡（三选一）：直接编辑 JSON / 展开「🤖 AI 自动生成信息卡」填 Key 生成 / 留空只保留字幕
    5. 按需配置高级选项（美化、平台、品牌色等）
    6. 点击「🚀 开始处理」

    #### 📋 信息卡 JSON 格式（完整版）
    ```json
    {
      "highlight_keywords": ["关键词1", "关键词2"],
      "cards": [
        {
          "type": "title",
          "big_title": "视频主题\\n一句话概括",
          "highlight_words": ["一句话概括"],
          "description": "视频简介",
          "start_time": 0, "end_time": 6,
          "side": "left", "theme": "tech",
          "animation": "fade",
          "fade_in": 0.5, "fade_out": 0.3
        },
        {
          "type": "info",
          "title": "核心要点",
          "style": "list",
          "animation": "slide",
          "items": ["要点一（15字内）", "要点二", "要点三（可选）"],
          "start_time": 6, "end_time": 999,
          "side": "auto", "theme": "tech",
          "fade_in": 0.4, "fade_out": 0.3
        },
        {
          "type": "info",
          "title": "关键数据",
          "style": "stats",
          "animation": "pop",
          "items": ["83%", "用户满意度提升"],
          "start_time": 20, "end_time": 999,
          "side": "auto", "theme": "inspirational"
        }
      ]
    }
    ```

    #### 🎨 卡片样式（style 字段）
    | style | 适用场景 | 特点 |
    |---|---|---|
    | `list` | 多条并列要点 | 标题 + · 列表，多卡时自动加 ①②③ |
    | `quote` | 名言/金句/核心观点 | 大号引言 + 左侧竖线 + 来源署名（subtitle） |
    | `stats` | 数字/百分比/数据 | 超大数字居中（items[0]）+ 说明（items[1]）|
    | `highlight` | 单条重点/结论 | 粗彩色左边框 + 简洁要点，无项目符号 |
    | `steps` | 操作步骤/流程 | 圆形序号 ①②③ + 竖线连接，强调顺序感 |

    #### 🎬 进场动画（animation 字段）
    - `fade`：淡入淡出（默认，适合所有场景）
    - `slide`：从卡片所在侧滑入（右侧卡从右进，左侧卡从左进）
    - `pop`：从下方弹出（适合 stats / quote 等需视觉冲击的卡片）

    #### ⚙️ 高级选项说明
    - **卡片定位优先级**：手势侧 > 人脸对侧 > 默认右侧；每张卡在首帧独立判断
    - **语音触发引擎**：检测「下一页」「重点」「继续」等指令词，自动调整卡片时机
    - **人物美化**：磨皮 + 亮肤，仅作用于人脸区域，边缘羽化融合
    - **背景光线**：CLAHE 自适应对比度 + 色温暖化，改善曝光不均
    - **品牌主色**：填入 HEX 颜色（如 `#FF6B00`），覆盖全部卡片强调色和字幕高亮色
    - **输出平台**：抖音/Shorts/Reels 选 9:16；微信视频号选 6:7；Instagram 选 1:1
    - **🎵 自动配乐**：MiniMax API Key，根据字幕情绪生成背景音乐并混入
    - **🤖 AI 字幕校正**：用 AI 修正 Whisper 错别字和专有名词（勾选后展开设置）
    - **✂️ 智能节奏优化**：先删长停顿、长静音和明显重说，再对剪后视频重新转录；`自然` 更稳，`紧凑` 更利落
    - **🔁 切口转场修复**：节奏优化后自动补轻微淡切，减少口播硬跳感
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

    import_auto_cards_btn.click(
        fn=import_auto_cards_to_manual,
        inputs=[auto_cards_editor, cards_editor],
        outputs=[cards_editor],
    )

    process_btn.click(
        fn=process_video,
        inputs=[
            video_input, srt_input, cards_editor,
            whisper_model, whisper_lang, preprocess_mode, preprocess_transition, style_preset,
            disable_face, disable_gesture,
            use_trigger_engine,
            enable_music, music_api_key, music_volume,
            enable_correction, correction_hint,
            correction_provider, correction_api_key,
            disable_beauty, beauty_smooth, beauty_brighten,
            beauty_bg, beauty_warmth,
            brand_color_hex, output_platform,
        ],
        outputs=[video_output, status_box],
    )

    preprocess_mode.change(
        fn=_sync_preprocess_transition,
        inputs=[preprocess_mode],
        outputs=[preprocess_transition],
    )


if __name__ == "__main__":
    server_name = os.getenv("GRADIO_SERVER_NAME", "0.0.0.0")
    server_port = int(os.getenv("GRADIO_SERVER_PORT", "7860"))
    browser_host = "localhost" if server_name == "0.0.0.0" else server_name

    print("启动 AI 视频剪辑 Web UI...")
    print(f"浏览器访问: http://{browser_host}:{server_port}")
    demo.launch(
        server_name=server_name,
        server_port=server_port,
        share=False,
        show_error=True,
        theme=APP_THEME,
        css=APP_CSS,
    )
