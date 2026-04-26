"""
卡片质量自检模块

对 AI 生成（或手动配置）的信息卡列表进行静态分析，
输出可读的问题报告和质量评分，帮助用户判断是否需要手动微调。

用法：
    from src.utils.card_qa import run_card_qa
    report = run_card_qa(cards, video_duration=60.0)
    print(report.summary())
"""
from __future__ import annotations

from dataclasses import dataclass, field
from typing import List, Optional
import math


# ── 阈值常量 ─────────────────────────────────────────────────────────────────

TITLE_MAX_LEN          = 20    # 标题超过这个字数给出警告
ITEM_MAX_LEN           = 30    # 单条要点超过这个字数给出警告
TRIGGER_MIN_DURATION   = 4.0   # 触发卡持续时长低于此值视为过短
STRUCTURE_MIN_DURATION = 3.0   # 结构卡持续时长低于此值视为过短
OVERLAP_THRESHOLD      = 0.5   # 两卡重叠时间超过此值（秒）才报告
MAX_CARDS              = 18    # 总卡片数超过此值视为异常
MIN_CARDS              = 2     # 总卡片数（不含 TitleCard）低于此值视为过少
MAX_STRUCTURE_CARDS    = 8     # 结构卡超过此值视为过密
MAX_TRIGGER_CARDS      = 12    # 触发卡超过此值视为过多
LOW_QUALITY_ANSWER_LEN = 3
ENTITY_TEMPLATES       = {"person_card", "company_card", "concept_card", "book_card", "place_card"}
QUESTION_MARKERS       = ("什么", "哪些", "哪句", "为什么", "怎么样", "吗", "？", "?")
LOW_QUALITY_FRAGMENTS  = ("歌就言", "哪些话", "说什么", "是什么")
MIN_COLOR_DISTANCE     = 52.0
UPCOMING_BRIGHT_LIMIT  = 208.0
HIGHLIGHT_WHITE_LIMIT  = 72.0
SPOKEN_WHITE           = (245, 245, 245)

# 视觉 QA 扩展阈值
BG_HIGHLIGHT_CLASH_DIST   = 55.0   # 高亮色与视频背景主色色差低于此值视为冲突
BRIGHT_BG_THRESHOLD       = 155.0  # 视频背景亮度高于此值判定为"浅底视频"
MIN_SUBTITLE_ALPHA_BRIGHT  = 0.88   # 浅底视频下字幕底条最低透明度要求
CONTRAST_RATIO_AA          = 4.5    # WCAG AA 标准对比度要求（文字可读性）


@dataclass
class QAIssue:
    severity: str          # "error" | "warning" | "info"
    code:     str          # 短代码，便于过滤
    message:  str          # 人类可读描述


@dataclass
class QAReport:
    issues:         List[QAIssue] = field(default_factory=list)
    total_cards:    int = 0
    structure_cnt:  int = 0
    trigger_cnt:    int = 0
    score:          int = 100   # 0~100，越高越好

    def has_errors(self) -> bool:
        return any(i.severity == "error" for i in self.issues)

    def has_warnings(self) -> bool:
        return any(i.severity == "warning" for i in self.issues)

    def summary(self) -> str:
        """生成可直接展示给用户的文本摘要"""
        if not self.issues:
            return (
                f"✅ 质检通过（质量评分 {self.score}/100）\n"
                f"   结构卡 {self.structure_cnt} 张 / 触发卡 {self.trigger_cnt} 张"
            )

        lines = [
            f"📋 质检报告（质量评分 {self.score}/100）"
            f" | 结构卡 {self.structure_cnt} / 触发卡 {self.trigger_cnt}",
        ]
        errors   = [i for i in self.issues if i.severity == "error"]
        warnings = [i for i in self.issues if i.severity == "warning"]
        infos    = [i for i in self.issues if i.severity == "info"]

        if errors:
            lines.append(f"  ❌ 错误 ({len(errors)})：")
            for e in errors:
                lines.append(f"     • {e.message}")
        if warnings:
            lines.append(f"  ⚠️  警告 ({len(warnings)})：")
            for w in warnings:
                lines.append(f"     • {w.message}")
        if infos:
            lines.append(f"  ℹ️  提示 ({len(infos)})：")
            for i in infos:
                lines.append(f"     • {i.message}")

        return "\n".join(lines)


def run_card_qa(
    cards: list,
    video_duration: float = 0.0,
    config: Optional[dict] = None,
    background_profile: Optional[dict] = None,
) -> QAReport:
    """
    对信息卡列表做质量自检，返回 QAReport。

    Parameters
    ----------
    cards              : InfoCard / TitleCard 列表（通常来自 load_cards_from_json_str）
    video_duration     : 视频总时长（秒），0 表示未知
    config             : 当前渲染配置字典（含 subtitle / infocard 等）
    background_profile : analyze_video_background() 返回的背景画像，用于视觉对比度检查
    """
    from src.infocard.card_data import InfoCard, TitleCard

    report = QAReport()
    issues = report.issues

    info_cards = [c for c in (cards or []) if isinstance(c, InfoCard)]
    title_cards = [c for c in (cards or []) if isinstance(c, TitleCard)]
    structure_cards = [c for c in info_cards if getattr(c, "layer", "") == "structure"]
    trigger_cards   = [c for c in info_cards if getattr(c, "layer", "") == "trigger"]

    report.total_cards   = len(info_cards)
    report.structure_cnt = len(structure_cards)
    report.trigger_cnt   = len(trigger_cards)

    score_deduct = 0

    def _is_question_like(text: str) -> bool:
        normalized = (text or "").strip()
        if not normalized:
            return False
        return any(marker in normalized for marker in QUESTION_MARKERS)

    def _is_low_quality_fragment(text: str) -> bool:
        normalized = (text or "").strip()
        if not normalized:
            return False
        if any(fragment in normalized for fragment in LOW_QUALITY_FRAGMENTS):
            return True
        return len(normalized) <= LOW_QUALITY_ANSWER_LEN and all("\u4e00" <= ch <= "\u9fff" for ch in normalized)

    def _parse_color(value) -> tuple[int, int, int] | None:
        if isinstance(value, (list, tuple)) and len(value) >= 3:
            try:
                return tuple(max(0, min(255, int(v))) for v in value[:3])
            except (TypeError, ValueError):
                return None
        return None

    def _luminance(color: tuple[int, int, int]) -> float:
        r, g, b = [channel / 255.0 for channel in color]
        return 255.0 * (0.2126 * r + 0.7152 * g + 0.0722 * b)

    def _color_distance(a: tuple[int, int, int], b: tuple[int, int, int]) -> float:
        return math.sqrt(sum((x - y) ** 2 for x, y in zip(a, b)))

    # ── 1. 数量检查 ──────────────────────────────────────────────────────────
    if len(info_cards) == 0:
        issues.append(QAIssue("error", "NO_CARDS", "未生成任何信息卡，请检查 AI Key 或字幕内容"))
        score_deduct += 40
    elif len(info_cards) < MIN_CARDS:
        issues.append(QAIssue("warning", "TOO_FEW_CARDS",
                               f"信息卡数量偏少（{len(info_cards)} 张），可能内容过短或 AI 识别不足"))
        score_deduct += 10
    elif len(info_cards) > MAX_CARDS:
        issues.append(QAIssue("warning", "TOO_MANY_CARDS",
                               f"信息卡数量偏多（{len(info_cards)} 张），建议检查是否有重复或冗余卡片"))
        score_deduct += 8

    if len(structure_cards) > MAX_STRUCTURE_CARDS:
        issues.append(QAIssue("warning", "TOO_MANY_STRUCTURE",
                               f"结构卡数量较多（{len(structure_cards)} 张），视频段落划分可能过细"))
        score_deduct += 5

    if len(trigger_cards) > MAX_TRIGGER_CARDS:
        issues.append(QAIssue("warning", "TOO_MANY_TRIGGER",
                               f"触发卡数量较多（{len(trigger_cards)} 张），可能导致信息密度过高"))
        score_deduct += 5

    # ── 2. 单卡内容检查 ──────────────────────────────────────────────────────
    for card in info_cards:
        title = getattr(card, "title", "") or ""
        layer = getattr(card, "layer", "structure")
        t_kw  = getattr(card, "trigger_keyword", "") or ""
        items = getattr(card, "items", []) or []
        template_name = (getattr(card, "template", "") or "").strip()
        answer_text = str(getattr(card, "_answer_text", "") or "").strip()
        subtitle = str(getattr(card, "subtitle", "") or "").strip()

        # 标题过长
        if len(title) > TITLE_MAX_LEN:
            issues.append(QAIssue("warning", "TITLE_TOO_LONG",
                                   f"卡片「{title[:12]}…」标题过长（{len(title)} 字），建议控制在 {TITLE_MAX_LEN} 字内"))
            score_deduct += 3

        # 触发卡缺少 trigger_keyword
        if layer == "trigger" and not t_kw:
            issues.append(QAIssue("warning", "MISSING_TRIGGER_KW",
                                   f"触发卡「{title[:10]}」缺少 trigger_keyword，时间对齐可能不准确"))
            score_deduct += 4

        if layer == "trigger" and template_name in ENTITY_TEMPLATES and not answer_text:
            issues.append(QAIssue("warning", "TRIGGER_MISSING_ANSWER",
                                   f"提示卡「{title[:10]}」缺少答案行，可能只给了背景介绍，没有回应当前视频内容"))
            score_deduct += 4

        if layer == "trigger" and answer_text and _is_question_like(answer_text):
            issues.append(QAIssue("warning", "QUESTION_LIKE_ANSWER",
                                   f"提示卡「{title[:10]}」答案仍像提问句（{answer_text[:16]}），建议改成结论型内容"))
            score_deduct += 5

        if layer == "trigger" and answer_text and _is_low_quality_fragment(answer_text):
            issues.append(QAIssue("warning", "LOW_QUALITY_ANSWER",
                                   f"提示卡「{title[:10]}」答案像残片或低质量转录（{answer_text[:12]}），建议重新抽取"))
            score_deduct += 4

        if template_name == "person_card" and not subtitle:
            issues.append(QAIssue("info", "PERSON_MISSING_IDENTITY",
                                   f"人物卡「{title[:10]}」缺少身份副标题，建议补充“他是谁”的一行说明"))
            score_deduct += 2

        # 要点过长
        for item in items:
            if len(str(item)) > ITEM_MAX_LEN:
                issues.append(QAIssue("info", "ITEM_TOO_LONG",
                                       f"卡片「{title[:8]}」中有要点超过 {ITEM_MAX_LEN} 字，可能显示不全"))
                score_deduct += 1
                break  # 每张卡只报一次

        # 时间区间合法性
        start = getattr(card, "start_time", 0.0) or 0.0
        end   = getattr(card, "end_time",   0.0) or 0.0
        dur   = end - start

        if dur <= 0:
            issues.append(QAIssue("error", "INVALID_DURATION",
                                   f"卡片「{title[:10]}」时间区间无效（start={start:.1f} >= end={end:.1f}）"))
            score_deduct += 10
        elif layer == "trigger" and dur < TRIGGER_MIN_DURATION:
            issues.append(QAIssue("info", "TRIGGER_TOO_SHORT",
                                   f"触发卡「{title[:10]}」持续 {dur:.1f}s，稍短（建议 ≥ {TRIGGER_MIN_DURATION}s）"))
            score_deduct += 1
        elif layer == "structure" and dur < STRUCTURE_MIN_DURATION:
            issues.append(QAIssue("warning", "STRUCTURE_TOO_SHORT",
                                   f"结构卡「{title[:10]}」持续 {dur:.1f}s，可能转瞬即逝"))
            score_deduct += 4

        # 时间超出视频范围
        if video_duration > 0 and end > video_duration + 1.0:
            issues.append(QAIssue("warning", "BEYOND_VIDEO_END",
                                   f"卡片「{title[:10]}」结束时间 {end:.1f}s 超出视频时长 {video_duration:.1f}s"))
            score_deduct += 3

    # ── 3. 同层时间重叠检查 ──────────────────────────────────────────────────
    def _check_overlaps(card_list: list, layer_name: str):
        nonlocal score_deduct
        sorted_cards = sorted(card_list, key=lambda c: getattr(c, "start_time", 0))
        for i in range(len(sorted_cards) - 1):
            a = sorted_cards[i]
            b = sorted_cards[i + 1]
            a_end   = getattr(a, "end_time",   0.0)
            b_start = getattr(b, "start_time", 0.0)
            overlap = a_end - b_start
            if overlap > OVERLAP_THRESHOLD:
                issues.append(QAIssue("warning", f"{layer_name.upper()}_OVERLAP",
                                       f"{layer_name}卡「{getattr(a,'title','')[:8]}」与「{getattr(b,'title','')[:8]}」"
                                       f"重叠 {overlap:.1f}s，可能视觉干扰"))
                score_deduct += 5

    _check_overlaps(structure_cards, "结构")
    _check_overlaps(trigger_cards,   "触发")

    # ── 4. 无结构卡提示 ──────────────────────────────────────────────────────
    if len(info_cards) > 0 and len(structure_cards) == 0:
        issues.append(QAIssue("info", "NO_STRUCTURE_CARDS",
                               "本次未生成结构卡，所有卡片均为触发卡，视频整体框架可能缺失"))
        score_deduct += 5

    # ── 5. 配色 / 视觉层静态检查 ────────────────────────────────────────────
    subtitle_cfg = (config or {}).get("subtitle", {}) if isinstance(config, dict) else {}
    highlight_color = _parse_color(subtitle_cfg.get("highlight_color"))
    upcoming_color = _parse_color(subtitle_cfg.get("upcoming_color"))

    if highlight_color and upcoming_color:
        if _color_distance(highlight_color, upcoming_color) < MIN_COLOR_DISTANCE:
            issues.append(QAIssue(
                "warning",
                "SUBTITLE_COLORS_TOO_CLOSE",
                "字幕高亮色与 upcoming 色过于接近，观众不容易一眼区分“当前重点”和“即将出现”文本",
            ))
            score_deduct += 4

        if _luminance(upcoming_color) > UPCOMING_BRIGHT_LIMIT:
            issues.append(QAIssue(
                "info",
                "UPCOMING_TOO_BRIGHT",
                "upcoming 字幕颜色偏亮，可能在亮背景视频里过早抢走注意力",
            ))
            score_deduct += 2

    if highlight_color and _color_distance(highlight_color, SPOKEN_WHITE) < HIGHLIGHT_WHITE_LIMIT:
        issues.append(QAIssue(
            "info",
            "HIGHLIGHT_TOO_CLOSE_TO_WHITE",
            "字幕高亮色过于接近正文白色，重点词的强调感会偏弱",
        ))
        score_deduct += 2

    # ── 6. 视频背景自适应视觉风险检查 ────────────────────────────────────────
    if background_profile:
        bg_dominant = _parse_color(background_profile.get("dominant_color"))
        bg_brightness = float(background_profile.get("brightness", 110.0))
        bg_alpha = float(subtitle_cfg.get("bg_alpha", 0.84))

        # 6-A: 高亮色与视频背景主色冲突
        if highlight_color and bg_dominant:
            dist = _color_distance(highlight_color, bg_dominant)
            if dist < BG_HIGHLIGHT_CLASH_DIST:
                issues.append(QAIssue(
                    "warning",
                    "HIGHLIGHT_CLASHES_WITH_BG",
                    f"字幕高亮色 {list(highlight_color)} 与视频背景主色 {list(bg_dominant)} "
                    f"色差仅 {dist:.0f}（建议 ≥ {BG_HIGHLIGHT_CLASH_DIST:.0f}），关键词在画面上可能难以辨认",
                ))
                score_deduct += 6

        # 6-B: 浅底视频字幕底条透明度不足
        if bg_brightness > BRIGHT_BG_THRESHOLD and bg_alpha < MIN_SUBTITLE_ALPHA_BRIGHT:
            issues.append(QAIssue(
                "warning",
                "SUBTITLE_BAR_TOO_TRANSPARENT",
                f"视频背景亮度 {bg_brightness:.0f}（属于浅底视频），但字幕底条透明度仅 {bg_alpha:.2f}，"
                f"建议调至 {MIN_SUBTITLE_ALPHA_BRIGHT} 以上，避免字幕被亮背景淹没",
            ))
            score_deduct += 5

        # 6-C: 浅底视频下高亮色对比度不足（WCAG 相对亮度对比）
        if highlight_color and bg_brightness > BRIGHT_BG_THRESHOLD:
            hl_lum = _luminance(highlight_color) / 255.0
            bg_lum = bg_brightness / 255.0

            def _relative_lum(v: float) -> float:
                return v / 12.92 if v <= 0.03928 else ((v + 0.055) / 1.055) ** 2.4

            rl_hl = _relative_lum(hl_lum)
            rl_bg = _relative_lum(bg_lum)
            lighter = max(rl_hl, rl_bg)
            darker  = min(rl_hl, rl_bg)
            contrast = (lighter + 0.05) / (darker + 0.05) if darker + 0.05 > 0 else 1.0

            if contrast < CONTRAST_RATIO_AA:
                issues.append(QAIssue(
                    "warning",
                    "HIGHLIGHT_LOW_CONTRAST_ON_BRIGHT_BG",
                    f"浅底视频中字幕高亮色对比度约 {contrast:.1f}:1（WCAG AA 要求 ≥ {CONTRAST_RATIO_AA}:1），"
                    "关键词可能在高亮背景视频帧中不够醒目",
                ))
                score_deduct += 5

    report.score = max(0, 100 - score_deduct)
    return report
