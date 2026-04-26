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
) -> QAReport:
    """
    对信息卡列表做质量自检，返回 QAReport。

    Parameters
    ----------
    cards          : InfoCard / TitleCard 列表（通常来自 load_cards_from_json_str）
    video_duration : 视频总时长（秒），0 表示未知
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

    report.score = max(0, 100 - score_deduct)
    return report
