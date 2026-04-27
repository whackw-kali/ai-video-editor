"""
自动风格推荐 + 背景自适应
"""
from __future__ import annotations

from copy import deepcopy
from typing import Optional

import cv2
import numpy as np


STYLE_KEYWORDS = {
    "tech": ["ai", "gpt", "模型", "算法", "芯片", "deepseek", "产品", "科技", "字节跳动"],
    "business": ["商业", "公司", "增长", "战略", "市场", "投资", "管理", "利润", "品牌", "创始人", "联合创始人"],
    "knowledge": ["方法", "步骤", "教程", "原理", "定义", "怎么", "为什么", "知识", "理解", "思维", "理念", "名言", "人物", "文章", "启示"],
    "emotional": ["情绪", "人生", "痛苦", "热爱", "孤独", "关系", "焦虑", "遗憾", "勇气"],
    "podcast": ["今天", "分享", "聊聊", "我们来", "朋友们", "播客", "这期", "故事", "观点"],
}

CONTRAST_PALETTES = {
    "tech": [(76, 170, 255), (0, 214, 255), (112, 234, 255)],
    "business": [(200, 165, 60), (92, 138, 204), (42, 125, 255), (255, 221, 132)],
    "knowledge": [(86, 196, 136), (118, 214, 160), (48, 170, 118)],
    "emotional": [(224, 116, 124), (245, 144, 155), (255, 174, 184)],
    "podcast": [(92, 183, 232), (255, 154, 92), (244, 201, 111)],
}


def analyze_video_background(video_path: str, sample_frames: int = 8) -> dict:
    cap = cv2.VideoCapture(video_path)
    if not cap.isOpened():
        return _fallback_profile()

    total_frames = int(cap.get(cv2.CAP_PROP_FRAME_COUNT) or 0)
    sample_indices = []
    if total_frames > 0:
        for idx in range(sample_frames):
            sample_indices.append(int((idx + 1) * total_frames / (sample_frames + 1)))

    colors = []
    try:
        for frame_idx in sample_indices or [0]:
            cap.set(cv2.CAP_PROP_POS_FRAMES, frame_idx)
            ok, frame = cap.read()
            if not ok or frame is None:
                continue
            small = cv2.resize(frame, (48, 27), interpolation=cv2.INTER_AREA)
            rgb = cv2.cvtColor(small, cv2.COLOR_BGR2RGB)
            colors.append(rgb.reshape(-1, 3).mean(axis=0))
    finally:
        cap.release()

    if not colors:
        return _fallback_profile()

    dominant = np.mean(colors, axis=0)
    r, g, b = dominant.tolist()
    brightness = 0.2126 * r + 0.7152 * g + 0.0722 * b
    warmth = (r - b) / 255.0
    max_c, min_c = max(r, g, b), min(r, g, b)
    saturation = 0.0 if max_c <= 0 else (max_c - min_c) / max_c

    return {
        "dominant_color": tuple(int(round(v)) for v in dominant.tolist()),
        "brightness": float(brightness),
        "warmth": float(warmth),
        "saturation": float(saturation),
    }


_STYLE_LABELS_ZH = {
    "tech": "科技",
    "business": "商业",
    "knowledge": "知识",
    "emotional": "情感",
    "podcast": "播客",
}


def recommend_style_preset(
    subtitle_segments: list[dict],
    background_profile: Optional[dict] = None,
) -> tuple[str, str, list[dict]]:
    """
    分析字幕语义 + 视频背景，推荐最合适的风格。

    返回：
        (best_style, reason_str, top3_candidates)

    top3_candidates 格式：
        [{"style": "tech", "label": "科技", "score": 3.5, "reason": "命中：ai、模型"}, ...]
    """
    full_text = " ".join((seg.get("text") or "") for seg in (subtitle_segments or [])).lower()
    scores = {name: 0.0 for name in STYLE_KEYWORDS}

    for style, keywords in STYLE_KEYWORDS.items():
        for kw in keywords:
            if kw.lower() in full_text:
                scores[style] += 1.0

    if "第一" in full_text or "步骤" in full_text:
        scores["knowledge"] += 0.7
    if "今天" in full_text or "分享" in full_text or "聊" in full_text:
        scores["podcast"] += 0.18
    if any(token in full_text for token in ["名言", "理念", "思维", "文章", "人物", "毛泽东", "乔布斯", "张一鸣", "芒格"]):
        scores["knowledge"] += 0.9
    if sum(1 for token in ["毛泽东", "乔布斯", "张一鸣", "芒格", "查理"] if token in full_text) >= 2:
        scores["knowledge"] += 0.5

    bg = background_profile or _fallback_profile()
    brightness = float(bg.get("brightness", 110.0))
    warmth = float(bg.get("warmth", 0.0))
    saturation = float(bg.get("saturation", 0.22))

    if brightness > 170:
        scores["business"] += 0.25
        scores["knowledge"] += 0.2
    elif brightness < 85:
        scores["tech"] += 0.25
        scores["emotional"] += 0.15

    if warmth > 0.15:
        scores["business"] += 0.12
        scores["emotional"] += 0.10
    elif warmth < -0.15:
        scores["tech"] += 0.16

    if saturation < 0.18:
        scores["podcast"] += 0.18

    ranked = sorted(scores.items(), key=lambda item: item[1], reverse=True)
    style, score = ranked[0]
    if score <= 0.2:
        style = "podcast" if brightness < 150 else "business"

    bg_desc = (
        f"背景亮度 {brightness:.0f}，"
        f"色温{'偏暖' if warmth > 0.1 else '偏冷' if warmth < -0.1 else '中性'}"
    )
    reason = f"内容更贴近 {_STYLE_LABELS_ZH.get(style, style)}，{bg_desc}"

    # ── 构建 Top3 候选列表 ────────────────────────────────────────────
    top3: list[dict] = []
    for s, sc in ranked[:3]:
        keyword_hits = [kw for kw in STYLE_KEYWORDS.get(s, []) if kw.lower() in full_text]
        kw_desc = ("命中：" + "、".join(keyword_hits[:3])) if keyword_hits else bg_desc
        top3.append({
            "style": s,
            "label": _STYLE_LABELS_ZH.get(s, s),
            "score": round(sc, 2),
            "reason": kw_desc,
        })

    return style, reason, top3


def apply_background_adaptive_style(config: dict, style_name: str, background_profile: Optional[dict]) -> tuple[dict, tuple[int, int, int]]:
    result = deepcopy(config)
    subtitle_cfg = result.setdefault("subtitle", {})
    infocard_cfg = result.setdefault("infocard", {})

    bg = background_profile or _fallback_profile()
    dominant = tuple(bg.get("dominant_color", (34, 42, 56)))
    brightness = float(bg.get("brightness", 110.0))

    highlight = _parse_rgb(subtitle_cfg.get("highlight_color"), CONTRAST_PALETTES.get(style_name, CONTRAST_PALETTES["podcast"])[0])
    accent = _ensure_contrast(highlight, dominant, style_name)
    upcoming = _build_upcoming_color(accent, brightness)

    subtitle_cfg["highlight_color"] = list(accent)
    subtitle_cfg["upcoming_color"] = list(upcoming)

    if brightness > 175:
        subtitle_cfg["bg_color"] = [8, 12, 18]
        subtitle_cfg["bg_alpha"] = max(float(subtitle_cfg.get("bg_alpha", 0.84)), 0.92)
        infocard_cfg["bg_alpha"] = max(float(infocard_cfg.get("bg_alpha", 0.88)), 0.93)
    elif brightness < 80:
        subtitle_cfg["bg_color"] = [16, 20, 28]
        subtitle_cfg["bg_alpha"] = max(float(subtitle_cfg.get("bg_alpha", 0.80)), 0.80)
        infocard_cfg["bg_alpha"] = min(max(float(infocard_cfg.get("bg_alpha", 0.82)), 0.78), 0.86)
    else:
        subtitle_cfg["bg_alpha"] = max(float(subtitle_cfg.get("bg_alpha", 0.84)), 0.84)

    bg_deepen = 0.0
    text_lift = 0.0
    sub_lift = 0.0
    if brightness > 150:
        bg_deepen = min(0.28, (brightness - 150.0) / 220.0)
        text_lift = min(0.22, (brightness - 145.0) / 260.0)
        sub_lift = min(0.26, (brightness - 145.0) / 220.0)
    elif brightness < 85:
        bg_deepen = 0.06
        text_lift = 0.05
        sub_lift = 0.04

    result["adaptive_palette"] = {
        "bg_deepen": round(bg_deepen, 3),
        "text_lift": round(text_lift, 3),
        "sub_lift": round(sub_lift, 3),
    }

    result["adaptive_brand_color"] = list(accent)
    return result, accent


def _fallback_profile() -> dict:
    return {
        "dominant_color": (34, 42, 56),
        "brightness": 96.0,
        "warmth": 0.0,
        "saturation": 0.22,
    }


def _parse_rgb(value, fallback: tuple[int, int, int]) -> tuple[int, int, int]:
    if isinstance(value, (list, tuple)) and len(value) >= 3:
        return tuple(int(v) for v in value[:3])
    return fallback


def _mix(a: tuple[int, int, int], b: tuple[int, int, int], amount: float) -> tuple[int, int, int]:
    amount = max(0.0, min(1.0, amount))
    return tuple(int(round(a[i] + (b[i] - a[i]) * amount)) for i in range(3))


def _distance(a: tuple[int, int, int], b: tuple[int, int, int]) -> float:
    return float(np.linalg.norm(np.array(a, dtype=np.float32) - np.array(b, dtype=np.float32)))


def _luminance(color: tuple[int, int, int]) -> float:
    r, g, b = color
    return 0.2126 * r + 0.7152 * g + 0.0722 * b


def _ensure_contrast(color: tuple[int, int, int], dominant: tuple[int, int, int], style_name: str) -> tuple[int, int, int]:
    if _distance(color, dominant) >= 110.0 and abs(_luminance(color) - _luminance(dominant)) >= 55.0:
        return color

    palette = CONTRAST_PALETTES.get(style_name, CONTRAST_PALETTES["podcast"])
    best = color
    best_dist = _distance(color, dominant)
    for candidate in palette:
        dist = _distance(candidate, dominant)
        if dist > best_dist:
            best = candidate
            best_dist = dist
    return best


def _build_upcoming_color(accent: tuple[int, int, int], brightness: float) -> tuple[int, int, int]:
    neutral = (134, 144, 156) if brightness > 150 else (160, 170, 184)
    upcoming = _mix(accent, neutral, 0.84 if brightness > 150 else 0.76)
    if _distance(accent, upcoming) < 72.0:
        upcoming = neutral
    return upcoming
