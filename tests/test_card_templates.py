import sys
from pathlib import Path

ROOT = Path(__file__).parent.parent
sys.path.insert(0, str(ROOT))

from src.infocard.card_config_loader import load_cards_from_json_str
from src.infocard.card_data import InfoCard
from src.infocard.card_renderer import InfoCardRenderer
from src.utils.font_helper import DualFont
from src.infocard.template_registry import load_card_templates
from src.utils.font_presets import load_font_presets


def run_test():
    templates = load_card_templates()
    font_presets = load_font_presets()
    assert "tech_glass" in templates
    assert "quote_editorial" in templates
    assert "tech" in font_presets
    assert "business" in font_presets
    assert templates["tech_glass"]["style"] == "highlight"
    assert templates["tech_glass"]["font_preset"] == "tech"

    cards, _ = load_cards_from_json_str(
        """
        {
          "cards": [
            {
              "title": "模板卡",
              "template": "stats_bold",
              "style": "list",
              "items": ["3亿", "日活用户"]
            }
          ]
        }
        """
    )
    assert len(cards) == 1
    assert isinstance(cards[0], InfoCard)
    assert cards[0].template == "stats_bold"

    renderer = InfoCardRenderer({"infocard": {}, "title_card": {}}, 1080, 608)
    metrics = renderer._metrics(cards[0])
    fonts = renderer._fonts(cards[0])
    assert metrics["style_override"] == "stats"
    assert metrics["radius"] == 16
    assert metrics["border_width"] == 2
    assert metrics["badge_prefix"] == "▲ "
    assert isinstance(fonts["title"], DualFont)
    assert fonts["title"].latin_family == "condensed"
    assert fonts["title"].cjk_family == "sans"

    print("✅ 卡片模板测试通过")


if __name__ == "__main__":
    run_test()
