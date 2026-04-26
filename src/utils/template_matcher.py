"""
自动模板匹配策略

目标：
1. 用户不手选模板时，系统也能为卡片自动分配更合适的模板
2. 若已选择整片风格，则优先在该风格的模板族内做匹配
3. 保持显式 template 配置优先，不覆盖人工指定
"""
from __future__ import annotations

from copy import deepcopy

from src.infocard.card_data import InfoCard, TitleCard


PERSON_MARKERS = (
    "创始人", "ceo", "作者", "导演", "演员", "企业家", "投资人", "科学家",
    "作家", "老师", "教授", "记者", "首席", "之父", "创办",
)
COMPANY_MARKERS = (
    "公司", "平台", "集团", "品牌", "企业", "组织", "产品", "app", "应用",
)
BOOK_MARKERS = (
    "书", "本书", "这本书", "一书", "著作", "作品", "选集", "宝典", "传", "回忆录",
    "《", "》",
)
PLACE_MARKERS = (
    "北京", "上海", "深圳", "杭州", "广州", "美国", "中国", "欧洲", "亚洲",
    "硅谷", "城市", "国家", "地区", "地图", "地址", "地点", "现场",
)
CONCEPT_MARKERS = (
    "主义", "模型", "理论", "概念", "范式", "框架", "思维", "理念", "方法", "心法",
)
COMPARE_MARKERS = (
    "对比", "vs", "versus", "比较", "优劣", "区别", "差异", "相比",
    "前者", "后者", "一方面", "另一方面",
)
QUOTE_MARKERS = (
    "说过", "表示", "认为", "强调", "提到", "指出", "金句", "原话",
)
DATA_MARKERS = (
    "%", "％", "亿", "万", "千", "倍", "年", "月", "天", "小时", "分钟",
)
STEP_MARKERS = (
    "第一", "第二", "第三", "步骤", "先", "然后", "接着", "最后",
)


def auto_match_templates(cards: list | None, style_preset: dict | None = None) -> list | None:
    if not cards:
        return cards

    styled = deepcopy(cards)

    for card in styled:
        if isinstance(card, TitleCard):
            continue
        if getattr(card, "template", ""):
            continue
        card.template = choose_template_for_card(card, style_preset)

    return styled


def choose_template_for_card(card: InfoCard, style_preset: dict | None = None) -> str:
    style = getattr(card, "style", "list")
    layer = getattr(card, "layer", "structure")
    theme = getattr(card, "theme", "default")
    family = infer_card_family(card)

    if style_preset:
        template = _from_style_preset(style_preset, layer=layer, style=style, family=family)
        if template:
            return template

    if style == "stats":
        return "stats_bold"
    if style == "quote":
        return "quote_editorial"
    if style == "steps":
        return "knowledge_board" if layer == "structure" else "steps_minimal"

    if theme in ("tutorial",):
        return "knowledge_board"
    if theme in ("business",):
        return "business_dark"
    if family in ("quote",):
        return "quote_editorial"
    if family in ("data",):
        return "stats_bold"
    if family in ("step",):
        return "steps_minimal" if layer == "trigger" else "knowledge_board"
    if family in ("person",):
        return "person_card"
    if family in ("company",):
        return "company_card"
    if family in ("book",):
        return "book_card"
    if family in ("place",):
        return "place_card"
    if family in ("concept",):
        return "concept_card"
    if family in ("compare",):
        return "compare_card"

    if layer == "trigger":
        return "tech_glass"
    return "business_dark" if style == "list" else "tech_glass"


def infer_card_family(card: InfoCard) -> str:
    text = " ".join(
        [
            getattr(card, "title", "") or "",
            getattr(card, "subtitle", "") or "",
            getattr(card, "trigger_keyword", "") or "",
            " ".join(getattr(card, "items", []) or []),
        ]
    ).lower()

    if getattr(card, "style", "") == "stats" or _contains_any(text, DATA_MARKERS) or _looks_numeric_payload(card):
        return "data"
    if getattr(card, "style", "") == "quote" or _contains_any(text, QUOTE_MARKERS):
        return "quote"
    if getattr(card, "style", "") == "steps" or _contains_any(text, STEP_MARKERS):
        return "step"
    if _contains_any(text, BOOK_MARKERS):
        return "book"
    if _contains_any(text, COMPARE_MARKERS):
        return "compare"
    if _contains_any(text, PERSON_MARKERS):
        return "person"
    if _contains_any(text, COMPANY_MARKERS):
        return "company"
    if _contains_any(text, PLACE_MARKERS):
        return "place"
    if _contains_any(text, CONCEPT_MARKERS):
        return "concept"
    return "default"


def _from_style_preset(style_preset: dict, layer: str, style: str, family: str) -> str:
    template_map = style_preset.get("template_map", {})
    layer_map = template_map.get(layer, {})
    default_map = template_map.get("default", {})

    family_style_map = {
        "data": "stats",
        "quote": "quote",
        "step": "steps",
    }
    mapped_style = family_style_map.get(family, style)

    return (
        layer_map.get(mapped_style)
        or layer_map.get(style)
        or layer_map.get("default")
        or default_map.get(mapped_style)
        or default_map.get(style)
        or default_map.get("default")
        or ""
    )


def _looks_numeric_payload(card: InfoCard) -> bool:
    items = getattr(card, "items", []) or []
    if not items:
        return False
    head = str(items[0])
    digits = sum(ch.isdigit() for ch in head)
    return digits >= 2 or any(marker in head for marker in DATA_MARKERS)


def _contains_any(text: str, markers: tuple[str, ...]) -> bool:
    return any(marker.lower() in text for marker in markers)
