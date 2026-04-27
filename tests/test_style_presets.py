import sys
from pathlib import Path

ROOT = Path(__file__).parent.parent
sys.path.insert(0, str(ROOT))

from src.infocard.card_data import InfoCard, TitleCard
from src.utils.style_presets import apply_style_preset, load_style_presets


def run_test():
    presets = load_style_presets()
    assert "tech" in presets
    assert "business" in presets
    assert "knowledge" in presets

    config = {
        "subtitle": {"highlight_color": [0, 212, 255]},
        "infocard": {
            "font_preset": "default",
            "structure_animation_preset": "directional_slide",
            "trigger_animation_preset": "pop_bounce",
        },
        "title_card": {
            "font_preset": "default",
            "animation_preset": "soft_fade",
        },
    }
    cards = [
        TitleCard(big_title="主题", theme="default"),
        InfoCard(title="结构卡", style="list", layer="structure", theme="default"),
        InfoCard(title="触发卡", style="stats", layer="trigger", theme="default"),
    ]

    styled_config, styled_cards, preset = apply_style_preset(config, cards, "business")
    assert preset["name"] == "business"
    assert styled_config["subtitle"]["highlight_color"] == [125, 188, 226]
    assert styled_config["subtitle"]["upcoming_color"] == [136, 146, 160]
    assert styled_config["subtitle"]["bar_height_ratio"] == 0.100
    assert styled_config["infocard"]["font_preset"] == "business"
    assert styled_config["infocard"]["border_radius"] == 12
    assert styled_config["infocard"]["structure_animation_preset"] == "business_glide"
    assert styled_config["title_card"]["font_preset"] == "business"
    assert styled_config["title_card"]["big_font_size"] == 76
    assert styled_config["title_card"]["animation_preset"] == "business_glide"

    assert styled_cards[0].theme == "business"
    assert styled_cards[1].theme == "business"
    assert styled_cards[2].theme == "business"
    assert styled_cards[1].template == "business_brief"
    assert styled_cards[2].template == "stats_bold"

    knowledge_config, knowledge_cards, knowledge_preset = apply_style_preset(config, cards, "knowledge")
    assert knowledge_preset["name"] == "knowledge"
    assert knowledge_config["infocard"]["width_ratio"] == 0.40
    assert knowledge_cards[1].template == "knowledge_slate"

    # auto 不应改动配置或卡片
    original_title = cards[0].theme
    untouched_config, untouched_cards, no_preset = apply_style_preset(config, cards, "auto")
    assert no_preset is None
    assert untouched_config["infocard"]["font_preset"] == "default"
    assert untouched_cards[0].theme == original_title

    print("✅ 风格 preset 测试通过")


if __name__ == "__main__":
    run_test()
