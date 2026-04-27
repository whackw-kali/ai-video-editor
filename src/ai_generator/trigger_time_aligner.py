"""
触发卡时间对齐器

根据 trigger_keyword / title / alias 在字幕中回查真实提及时刻，
把 AI 估算时间或手工时间校正到更接近实际说出该词的位置。
"""
from __future__ import annotations

import math
import re


_DIGIT_MAP = str.maketrans({
    "零": "0",
    "一": "1",
    "二": "2",
    "两": "2",
    "三": "3",
    "四": "4",
    "五": "5",
    "六": "6",
    "七": "7",
    "八": "8",
    "九": "9",
})
_PUNCT_RE = re.compile(r"[\s\W_]+", re.UNICODE)
_CUE_WEIGHTS = {
    "在这里": 1.0,
    "这里": 0.9,
    "看一下": 0.85,
    "认识吗": 0.8,
    "认识一下": 0.8,
    "这是": 0.8,
    "这个是": 0.8,
}
_CONTEXT_STRIP_PHRASES = [
    "在这里",
    "这里",
    "看一下",
    "看一看",
    "认识吗",
    "认识一下",
    "这是",
    "这个是",
    "这个人",
    "这个",
    "大家",
]
_QUESTION_HINTS = [
    "什么", "为什么", "怎么", "怎样", "如何", "谁", "吗", "呢", "哪句", "哪一句",
    "是什么", "说什么", "性格是什么", "名言是什么", "观点是什么", "是什么意思",
]
_GENERIC_CONTEXT_HINTS = [
    "哪些话", "什么话", "什么理念", "什么名言", "什么观点", "什么性格",
    "的理念", "的名言", "的言论", "的个性", "的性格", "的观点", "的思维",
    "本次视频展示其个性与名言", "本次视频展示其名言与理念", "本次视频展示其言论与为人",
    "本次视频展示其名言与思维", "本次视频展示其理念", "本次视频展示其个性",
    "本次视频引用其名言与理念", "本次视频引用其名言", "本次视频引用其理念",
    "本次视频聚焦其个性与名言", "本次视频聚焦其名言", "本次视频聚焦其理念",
    "本次视频探讨其言论与影响", "本次视频探讨其言论", "本次视频探讨其影响",
    "本次视频介绍其名言与理念", "本次视频介绍其观点", "本次视频介绍其理念",
]
_IDENTITY_HINTS = [
    "创始人", "联合创始人", "ceo", "董事长", "副董事长", "总裁", "创办者", "创办人",
    "搭档", "巴菲特", "苹果公司", "字节跳动", "中华人民共和国", "军事家", "政治家",
    "诗人", "企业家", "投资大师", "发明家", "缔造者", "领导人",
]
_POINTER_HINTS = [
    "这里", "这边", "右边", "左边", "上边", "下边", "头顶", "看", "这个", "这个人",
    "这本书", "这个公司", "这个概念", "就在我手这里", "在我手这里",
]
_LEFT_HINTS = ["左边", "左侧", "我左边", "左手边"]
_RIGHT_HINTS = ["右边", "右侧", "我右边", "右手边"]
_UP_HINTS = ["上边", "上面", "头顶", "上方"]
_DOWN_HINTS = ["下边", "下面", "下方"]
_ANSWER_PREFIX_PATTERNS = [
    r"^(他|她|它)说过要",
    r"^(他|她|它)说过",
    r"^(他|她|它)常说",
    r"^(他|她|它)经常说",
    r"^(他|她|它)主张",
    r"^(他|她|它)强调",
    r"^(他|她|它)认为",
    r"^(他|她|它)的名言是",
    r"^(他|她|它)的性格是",
    r"^(他|她|它)的特点是",
    r"^名言是",
    r"^性格是",
    r"^特点是",
    r"^核心观点是",
    r"^核心思维是",
    r"^核心理念是",
]
_DIRTY_REPLACEMENTS = {
    "歌言": "格言",
    "歌颜": "格言",
    "歌就言": "格言",
    "歌就": "格言",
}
_LOW_QUALITY_ANSWER_HINTS = [
    "格言就",
    "名言就",
    "理念就",
    "观点就",
    "性格就",
    "个性就",
    "格言就在这里",
    "名言就在这里",
    "理念就在这里",
    "观点就在这里",
    "性格就在这里",
    "个性就在这里",
    "就在我手",
    "在我手",
    "我手这里",
    "就在这里",
    "在这里",
    "这边",
]


def _normalize_text(text: str) -> str:
    text = (text or "").strip().lower().translate(_DIGIT_MAP)
    return _PUNCT_RE.sub("", text)


def _repair_noisy_text(text: str) -> str:
    repaired = (text or "").strip()
    for source, target in _DIRTY_REPLACEMENTS.items():
        repaired = repaired.replace(source, target)
    repaired = re.sub(r"\s+", " ", repaired).strip()
    return repaired


def _iter_candidates(card) -> list[str]:
    raw = []
    raw.append(getattr(card, "trigger_keyword", "") or "")
    raw.append(getattr(card, "title", "") or "")
    raw.append(getattr(card, "subtitle", "") or "")
    raw.extend(getattr(card, "trigger_aliases", []) or [])
    raw.extend(getattr(card, "highlight_words", []) or [])

    seen = set()
    candidates = []
    for item in raw:
        item = (item or "").strip()
        key = _normalize_text(item)
        if len(key) < 2 or key in seen:
            continue
        seen.add(key)
        candidates.append(item)
    return candidates


def _has_trigger_cue(text: str) -> bool:
    text = (text or "").strip()
    return any(p in text for p in _CUE_WEIGHTS)


def _cue_weight(text: str) -> float:
    text = (text or "").strip()
    matched = [weight for phrase, weight in _CUE_WEIGHTS.items() if phrase in text]
    return max(matched) if matched else 0.0


def _find_segment_by_time(subtitle_segments: list[dict], anchor_time: float) -> dict | None:
    for seg in subtitle_segments:
        seg_start = float(seg.get("start", 0.0))
        seg_end = float(seg.get("end", seg_start))
        if seg_start <= anchor_time <= seg_end:
            return seg
    return None


def _prefer_mention_time(card, mention_seg: dict | None, mention_time: float, target_norm: str) -> bool:
    if mention_seg is None:
        return False
    seg_text = _normalize_text(mention_seg.get("text", ""))
    if target_norm and target_norm in seg_text:
        if getattr(card, "layer", "") == "trigger":
            return True
    return False


def _normalize_compare_key(text: str) -> str:
    return _normalize_text(text or "")


def _clean_context_text(text: str, remove_terms: list[str]) -> str:
    cleaned = _repair_noisy_text(text)
    for term in sorted(remove_terms, key=len, reverse=True):
        if term:
            cleaned = cleaned.replace(term, " ")
    for phrase in _CONTEXT_STRIP_PHRASES:
        cleaned = cleaned.replace(phrase, " ")
    cleaned = re.sub(r"[，。、“”‘’：:；;,.!?？！\-—~（）()\[\]【】]+", " ", cleaned)
    cleaned = re.sub(r"\s+", " ", cleaned).strip()
    return cleaned


def _is_question_like(text: str) -> bool:
    stripped = (text or "").strip()
    if not stripped:
        return False
    return any(token in stripped for token in _QUESTION_HINTS)


def _looks_like_identity(text: str) -> bool:
    lowered = (text or "").strip().lower()
    return any(token in lowered for token in _IDENTITY_HINTS)


def _is_generic_context(text: str) -> bool:
    stripped = _repair_noisy_text(text)
    if not stripped:
        return True
    if stripped.startswith("的") and len(stripped) <= 6:
        return True
    return any(token in stripped for token in _GENERIC_CONTEXT_HINTS)


def _is_low_quality_answer(text: str) -> bool:
    stripped = _repair_noisy_text(text)
    if not stripped:
        return True
    normalized = _normalize_compare_key(stripped)
    if len(normalized) < 3:
        return True
    if _is_question_like(stripped) or _is_generic_context(stripped):
        return True
    if any(token in stripped for token in _LOW_QUALITY_ANSWER_HINTS):
        return True
    if any(token in stripped for token in ("我手", "这里", "这边", "左边", "右边", "上边", "下边", "头顶")) and len(stripped) <= 10:
        return True
    if stripped.endswith(("就", "这里", "这边", "上边", "下边")) and len(stripped) <= 8:
        return True
    if re.fullmatch(r"[格名观理个性言点念就在这里]+", stripped):
        return True
    return False


def _simplify_context_snippet(card, text: str) -> str:
    snippet = _repair_noisy_text(text)
    if not snippet:
        return ""

    remove_terms = _iter_candidates(card) + [getattr(card, "title", ""), getattr(card, "subtitle", "")]
    for term in sorted(remove_terms, key=len, reverse=True):
        if term:
            snippet = re.sub(re.escape(term), " ", snippet, flags=re.IGNORECASE)
    for pattern in _ANSWER_PREFIX_PATTERNS:
        snippet = re.sub(pattern, "", snippet).strip()

    snippet = re.sub(r"^(关于|就是|其实|然后|那么|这个|这个人|他的|她的|它的)", "", snippet).strip()
    snippet = re.sub(r"[，。、“”‘’：:；;,.!?？！\-—~]+$", "", snippet).strip()
    snippet = re.sub(r"\s+", " ", snippet).strip()
    if _is_low_quality_answer(snippet):
        return ""
    return snippet


def _normalize_existing_context_item(text: str) -> str:
    item = _repair_noisy_text(text)
    if not item:
        return ""
    item = re.sub(r"^本次视频(?:展示|强调|提到|引用|聚焦|探讨|介绍)?其(?:名言|理念|言论|个性|性格|观点|思维|个性与名言|名言与理念|言论与为人)\s*$", "", item).strip()
    item = re.sub(r"^本次视频(?:展示|强调|提到|引用|聚焦|探讨|介绍)?它的?(?:定位|作用|特点|含义|价值|理念|观点|思维)\s*$", "", item).strip()
    item = re.sub(r"^本次视频(?:展示|强调|提到|引用|聚焦|探讨|介绍)?其(?:名言|理念|言论|个性|性格|观点|思维)[：:]\s*", "", item).strip()
    item = re.sub(r"^本次视频(?:展示|强调|提到|引用|聚焦|探讨|介绍)?它的?(?:定位|作用|特点|含义|价值|理念|观点|思维)[：:]\s*", "", item).strip()
    item = re.sub(r"^本次视频(?:展示|强调|提到|引用|聚焦|探讨|介绍)[：:]\s*", "", item).strip()
    item = re.sub(r"^(他说过|她说过|他强调|她强调|他说|她说)[：:]\s*", "", item).strip()
    item = re.sub(r"[，。、“”‘’：:；;,.!?？！\-—~]+$", "", item).strip()
    item = re.sub(r"\s+", " ", item).strip()
    return item


def _extract_answer_from_existing_items(items: list[str]) -> str:
    for raw in items or []:
        item = _normalize_existing_context_item(raw)
        if not item:
            continue
        if _looks_like_identity(item):
            continue
        if _is_low_quality_answer(item):
            continue
        return item
    return ""


def _infer_answer_label(text: str, fallback: str = "要点") -> str:
    raw = (text or "").strip()
    if any(token in raw for token in ("座右铭", "左右铭")):
        return "座右铭"
    if any(token in raw for token in ("名言", "格言", "说过", "常说", "经常说")):
        return "名言"
    if any(token in raw for token in ("做过", "经历", "事件", "故事", "案例", "成就", "贡献")):
        return "事件"
    if any(token in raw for token in ("性格", "个性", "特点")):
        return "性格"
    if any(token in raw for token in ("理念", "观点", "思维", "主张", "强调", "认为")):
        return "理念"
    if any(token in raw for token in ("做法", "方法", "路径", "策略", "打法")):
        return "做法"
    if any(token in raw for token in ("公司", "平台", "组织", "产品")):
        return "信息"
    if any(token in raw for token in ("是谁", "身份", "人物")):
        return "身份"
    return fallback


def _infer_spatial_hint(text: str) -> str:
    raw = (text or "").strip()
    if any(token in raw for token in _LEFT_HINTS):
        return "left"
    if any(token in raw for token in _RIGHT_HINTS):
        return "right"
    if any(token in raw for token in _UP_HINTS):
        return "top"
    if any(token in raw for token in _DOWN_HINTS):
        return "bottom"
    if any(token in raw for token in ("这里", "这边", "这个", "在我手这里", "就在我手这里")):
        return "follow_gesture"
    return ""


def _extract_context_snippet(card, subtitle_segments: list[dict], anchor_time: float) -> str:
    """
    从提及时刻附近提取“这次正在说的具体点”，用于补全人物卡。
    目标不是重写整张卡，而是在已有人物简介之外，再补一句当前语境。
    """
    window_start = max(0.0, anchor_time - 0.15)
    window_end = anchor_time + 3.5
    remove_terms = _iter_candidates(card) + [getattr(card, "title", ""), getattr(card, "subtitle", "")]
    existing = {_normalize_compare_key(getattr(card, "title", "")), _normalize_compare_key(getattr(card, "subtitle", ""))}
    existing.update(_normalize_compare_key(item) for item in (getattr(card, "items", []) or []))

    best = ""
    best_score = -1.0
    for seg in subtitle_segments or []:
        seg_start = float(seg.get("start", 0.0))
        if seg_start < window_start or seg_start > window_end:
            continue
        raw_text = (seg.get("text", "") or "").strip()
        if not raw_text:
            continue
        cleaned = _clean_context_text(raw_text, remove_terms)
        norm = _normalize_compare_key(cleaned)
        if len(norm) < 3:
            continue
        if _is_low_quality_answer(cleaned):
            continue
        if norm in existing:
            continue
        score = len(norm) * 0.1
        if _is_question_like(cleaned):
            continue
        if any(token in cleaned for token in _POINTER_HINTS):
            score += 0.5
        if any(token in cleaned for token in ("说", "名言", "观点", "性格", "特点", "核心", "理念", "意思", "原因")):
            score += 1.0
        if seg_start >= anchor_time:
            score += 0.4
        score -= abs(seg_start - anchor_time) * 0.08
        if score > best_score:
            best = cleaned
            best_score = score
    return _simplify_context_snippet(card, best)


def _extract_spatial_hint(card, subtitle_segments: list[dict], anchor_time: float) -> str:
    window_start = max(0.0, anchor_time - 0.9)
    window_end = anchor_time + 2.4
    best_hint = ""
    best_score = -1.0
    for seg in subtitle_segments or []:
        seg_start = float(seg.get("start", 0.0))
        if seg_start < window_start or seg_start > window_end:
            continue
        raw_text = (seg.get("text", "") or "").strip()
        if not raw_text:
            continue
        hint = _infer_spatial_hint(raw_text)
        if not hint:
            continue
        score = 1.0 - abs(seg_start - anchor_time) * 0.12
        if any(token in raw_text for token in ("这里", "这边", "看")):
            score += 0.2
        if score > best_score:
            best_hint = hint
            best_score = score
    return best_hint


def enrich_trigger_cards_with_context(cards: list, subtitle_segments: list[dict]) -> list:
    """
    给 trigger 卡补一条“当前这次提到的具体内容”。
    对人物卡，会额外整理成“副标题=身份，答案=底部高亮结论行”。
    """
    if not cards or not subtitle_segments:
        return cards

    for card in cards:
        if getattr(card, "layer", "structure") != "trigger":
            continue
        anchor_time = float(getattr(card, "start_time", float("inf")))
        if not math.isfinite(anchor_time):
            continue

        is_person_card = getattr(card, "template", "") == "person_card"
        raw_items = [str(item).strip() for item in (getattr(card, "items", []) or []) if str(item).strip()]
        snippet = _extract_context_snippet(card, subtitle_segments, anchor_time)
        if snippet and (_looks_like_identity(snippet) or _is_generic_context(snippet)):
            snippet = ""
        fallback_answer = _extract_answer_from_existing_items(raw_items)
        answer = snippet or fallback_answer
        if answer and _is_low_quality_answer(answer):
            answer = ""
        setattr(card, "_answer_text", "")
        setattr(card, "_answer_label", "")
        setattr(card, "_spatial_hint", "")

        subtitle = (getattr(card, "subtitle", "") or "").strip()
        identity_items = []
        other_items = []
        for raw in raw_items:
            normalized = _normalize_existing_context_item(raw)
            if not normalized:
                continue
            if _looks_like_identity(normalized):
                identity_items.append(normalized)
            elif not _is_question_like(normalized) and not _is_generic_context(normalized):
                other_items.append(normalized)

        if is_person_card and not subtitle and identity_items:
            subtitle = identity_items[0]
            identity_items = identity_items[1:]
            card.subtitle = subtitle

        if answer:
            label_source = " ".join(raw_items + [snippet, fallback_answer, getattr(card, "title", ""), getattr(card, "trigger_keyword", "")])
            setattr(card, "_answer_text", answer)
            setattr(card, "_answer_label", _infer_answer_label(label_source))
        spatial_hint = _extract_spatial_hint(card, subtitle_segments, anchor_time)
        if spatial_hint:
            setattr(card, "_spatial_hint", spatial_hint)

        dedup = []
        seen = set()
        body_items = (identity_items + other_items) if is_person_card else other_items + identity_items
        for item in body_items:
            norm = _normalize_compare_key(item)
            if not item or not norm or norm in seen:
                continue
            if subtitle and norm == _normalize_compare_key(subtitle):
                continue
            if answer and norm == _normalize_compare_key(answer):
                continue
            seen.add(norm)
            dedup.append(item)
        card.items = dedup[:3]

    return cards


def _resolve_semantic_anchor(
    card,
    subtitle_segments: list[dict],
    mention_time: float,
    mention_seg: dict | None,
    target_norm: str,
) -> float:
    """
    以“真正提到这个词”的时刻为起点，再往后看一小段语义窗口：
    - 如果后面出现“在这里 / 看一下 / 认识吗”这类展示提示语，
      则把卡片落在提名结束和提示语之间的过渡点，避免过早或过晚。
    - 如果没有明确提示语，就维持提及时刻。
    """
    semantic_lookahead = 3.2
    if mention_seg is None:
        return mention_time
    if _prefer_mention_time(card, mention_seg, mention_time, target_norm):
        return mention_time

    mention_end = float(mention_seg.get("end", mention_time))
    current_norm = _normalize_text(mention_seg.get("text", ""))
    is_bare_mention = current_norm == target_norm
    is_long_explanatory = len(current_norm) >= len(target_norm) + 4

    if _has_trigger_cue(mention_seg.get("text", "")):
        return mention_time

    best_cue_seg = None
    best_cue_score = -1.0
    for seg in subtitle_segments:
        seg_start = float(seg.get("start", 0.0))
        if seg_start < mention_time:
            continue
        delay = seg_start - mention_time
        if delay > semantic_lookahead:
            break
        cue_score = _cue_weight(seg.get("text", ""))
        if cue_score <= 0:
            continue
        # 越靠近提及时刻的提示语越优先，但强提示语可以覆盖轻微距离差。
        score = cue_score - delay * 0.08
        if score > best_cue_score:
            best_cue_seg = seg
            best_cue_score = score

    if best_cue_seg is None:
        return mention_time

    cue_start = float(best_cue_seg.get("start", mention_end))
    gap = max(0.0, cue_start - mention_end)
    if gap <= 0.18:
        return cue_start

    if is_bare_mention:
        # 纯提名后面跟提示语时，落在两者之间更像“说到这里就开始展示”。
        return mention_end + gap * 0.55

    if is_long_explanatory:
        # 说明型句子更适合贴近后面的提示语。
        return mention_end + gap * 0.8

    return mention_end + gap * 0.65


def _score_time(base_score: float, candidate_time: float, preferred_time: float | None) -> float:
    if preferred_time is None or math.isinf(preferred_time):
        return base_score
    distance = abs(candidate_time - preferred_time)
    return base_score - min(distance, 12.0) * 0.01


def _build_word_windows(words: list[dict], target_len: int) -> list[tuple[str, float, float]]:
    if not words:
        return []

    windows = []
    min_len = 1
    max_len = min(len(words), target_len + 1)
    for width in range(min_len, max_len + 1):
        for idx in range(0, len(words) - width + 1):
            chunk = words[idx: idx + width]
            chunk_text = "".join((w.get("word") or "") for w in chunk)
            norm = _normalize_text(chunk_text)
            if not norm:
                continue
            start_time = float(chunk[0].get("start", 0.0))
            end_time = float(chunk[-1].get("end", start_time))
            windows.append((norm, start_time, (start_time + end_time) / 2.0))
    return windows


def _find_best_match_time(
    candidate: str,
    subtitle_segments: list[dict],
    preferred_time: float | None = None,
) -> tuple[float | None, float]:
    target = _normalize_text(candidate)
    if len(target) < 2:
        return None, 0.0

    best_time = None
    best_score = 0.0

    for seg in subtitle_segments or []:
        seg_text = _normalize_text(seg.get("text", ""))
        seg_start = float(seg.get("start", 0.0))
        words = seg.get("words") or []

        for window_text, window_start, window_mid in _build_word_windows(words, len(target)):
            if target != window_text:
                continue
            score = _score_time(1.15, window_mid, preferred_time)
            if score > best_score:
                best_time, best_score = window_mid, score

        if target in seg_text:
            score = _score_time(1.0, seg_start, preferred_time)
            if score > best_score:
                best_time, best_score = seg_start, score

    return best_time, best_score


def align_trigger_cards(
    cards: list,
    subtitle_segments: list[dict],
    duration: float = 6.0,
) -> list:
    """
    根据字幕回查 trigger 卡真实提及时刻，并重写其 start_time/end_time。
    """
    if not cards or not subtitle_segments:
        return cards

    for card in cards:
        if getattr(card, "layer", "structure") != "trigger":
            continue

        setattr(card, "_subtitle_aligned", False)

        candidates = _iter_candidates(card)
        if not candidates:
            continue

        preferred_time = getattr(card, "start_time", None)
        best_time = None
        best_score = 0.0
        best_candidate = None

        for candidate in candidates:
            match_time, score = _find_best_match_time(
                candidate,
                subtitle_segments,
                preferred_time=preferred_time,
            )
            if match_time is not None and score > best_score:
                best_time = match_time
                best_score = score
                best_candidate = candidate

        if best_time is None:
            # 防剧透保护：没有可靠字幕锚点的触发卡，不继续沿用可能偏早的 AI 时间。
            # 对这类卡先隐藏，宁可少出，也不要在真正说到前提前泄露。
            card.start_time = float("inf")
            card.end_time = float("inf")
            continue

        old_start = float(getattr(card, "start_time", 0.0))
        old_end = float(getattr(card, "end_time", old_start + duration))
        old_span = old_end - old_start
        card_span = old_span if 0 < old_span <= 12.0 else duration

        target_norm = _normalize_text(best_candidate or "")
        mention_seg = _find_segment_by_time(subtitle_segments, best_time)
        anchor_time = _resolve_semantic_anchor(
            card,
            subtitle_segments,
            mention_time=best_time,
            mention_seg=mention_seg,
            target_norm=target_norm,
        )

        card.start_time = anchor_time
        card.end_time = anchor_time + card_span
        setattr(card, "_subtitle_aligned", True)
        if getattr(card, "trigger_keyword", "") == "" and best_candidate:
            card.trigger_keyword = best_candidate

        print(
            f"[TriggerAligner] {getattr(card, 'title', '')} -> {anchor_time:.2f}s "
            f"(match={best_candidate}, score={best_score:.2f})"
        )

    return cards
