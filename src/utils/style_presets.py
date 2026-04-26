"""
整片风格 preset 注册与应用

把模板 / 字体 / 动效 / 字幕高亮色 / 主题覆盖绑定成一套风格，
供 WebUI、CLI 与后续自动模板匹配共用。
"""
from __future__ import annotations

from copy import deepcopy
from pathlib import Path

import yaml

from src.infocard.card_data import InfoCard, TitleCard
from src.utils.config_loader import deep_merge
from src.utils.template_matcher import auto_match_templates


STYLE_PRESET_DIR = (
    Path(__file__).resolve().parents[2] / "assets" / "templates" / "styles"
)


def load_style_presets() -> dict[str, dict]:
    presets: dict[str, dict] = {}
    if not STYLE_PRESET_DIR.exists():
        return presets

    for path in sorted(STYLE_PRESET_DIR.glob("*.y*ml")):
        with open(path, "r", encoding="utf-8") as f:
            data = yaml.safe_load(f) or {}
        name = (data.get("name") or path.stem).strip()
        if not name:
            continue
        presets[name] = data
    return presets


def apply_style_preset(
    config: dict,
    cards: list | None,
    style_name: str,
) -> tuple[dict, list | None, dict | None]:
    if not style_name or style_name == "auto":
        return config, cards, None

    presets = load_style_presets()
    preset = presets.get(style_name)
    if not preset:
        return config, cards, None

    merged_config = deep_merge(deepcopy(config), preset.get("config_overrides", {}))
    styled_cards = _apply_style_to_cards(cards, preset) if cards else cards
    styled_cards = auto_match_templates(styled_cards, style_preset=preset)
    return merged_config, styled_cards, preset


def _apply_style_to_cards(cards: list, preset: dict) -> list:
    result = deepcopy(cards)
    template_map = preset.get("template_map", {})
    theme_cfg = preset.get("theme", {})
    force_theme = bool(preset.get("force_theme", False))

    for card in result:
        if isinstance(card, TitleCard):
            title_theme = theme_cfg.get("title", theme_cfg.get("default", "default"))
            if force_theme or getattr(card, "theme", "default") == "default":
                card.theme = title_theme
            continue

        layer = getattr(card, "layer", "structure")
        style = getattr(card, "style", "list")

        if not getattr(card, "template", ""):
            layer_map = template_map.get(layer, {})
            fallback_map = template_map.get("default", {})
            template = (
                layer_map.get(style)
                or layer_map.get("default")
                or fallback_map.get(style)
                or fallback_map.get("default")
            )
            if template:
                card.template = template

        target_theme = theme_cfg.get(layer, theme_cfg.get("default", "default"))
        if force_theme or getattr(card, "theme", "default") == "default":
            card.theme = target_theme

    return result
