import sys
from pathlib import Path
import numpy as np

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

    hinted_cards, _ = load_cards_from_json_str(
        """
        {
          "cards": [
            {
              "title": "查理·芒格",
              "style": "highlight",
              "card_template_hint": "person_card",
              "items": ["投资大师，巴菲特搭档", "倡导多元思维模型"]
            }
          ]
        }
        """
    )
    assert hinted_cards[0].template == "person_card"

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

    person_card = InfoCard(
        title="张一鸣",
        template="person_card",
        style="highlight",
        subtitle="字节跳动创始人",
        items=["抖音 / TikTok 创始人", "长期关注信息分发"],
    )
    person_metrics = renderer._metrics(person_card)
    assert person_metrics["template_name"] == "person_card"
    assert person_metrics["subtitle_show"] is True
    assert person_metrics["person_badge_shape"] == "pill"
    assert renderer._person_subtitle_and_items(person_card)[0] == "字节跳动创始人"
    assert renderer._card_height(person_card) > 120

    long_answer_person = InfoCard(
        title="查理·芒格",
        template="person_card",
        style="highlight",
        subtitle="投资大师，巴菲特搭档",
        items=["伯克希尔·哈撒韦副董事长"],
    )
    setattr(long_answer_person, "_answer_text", "强调“逆向思维”与“多元思维模型”，并长期坚持理性决策")
    setattr(long_answer_person, "_answer_label", "理念")
    assert renderer._card_height(long_answer_person) > renderer._card_height(person_card)

    compare_card = InfoCard(
        title="iPhone vs Android",
        template="compare_card",
        style="list",
        items=["iPhone", "Android"],
    )
    compare_metrics = renderer._metrics(compare_card)
    assert compare_metrics["template_name"] == "compare_card"
    assert compare_metrics["compare_divider_width"] == 1
    assert renderer._split_compare_content(compare_card) == ("iPhone", "Android")
    assert renderer._card_height(compare_card) > 70
    assert renderer._parse_compare_rows(compare_card) == ("iPhone", "Android", [])

    compare_table_card = InfoCard(
        title="iPhone vs Android",
        template="compare_card",
        style="list",
        items=[
            "iPhone",
            "Android",
            "生态：封闭一致 | 开放多样",
            "芯片：自研优化 | 多厂商方案",
        ],
    )
    left_title, right_title, rows = renderer._parse_compare_rows(compare_table_card)
    assert (left_title, right_title) == ("iPhone", "Android")
    assert rows[0] == ("生态", "封闭一致", "开放多样")
    assert rows[1] == ("芯片", "自研优化", "多厂商方案")
    assert renderer._card_height(compare_table_card) > renderer._card_height(compare_card)

    structure_card = InfoCard(
        title="这是一个比较长的结构卡标题用于验证不会和下面内容重叠",
        style="list",
        items=["第一条内容", "第二条内容"],
        layer="structure",
    )
    assert len(renderer._title_lines(structure_card, renderer._fonts(structure_card)["title"], 240)) >= 2
    assert renderer._card_height(structure_card) > 120

    frame = np.zeros((608, 1080, 3), dtype=np.uint8)
    rendered = renderer.render_frame_multi(frame, [person_card, compare_table_card, structure_card], face_side="right")
    assert rendered.shape == frame.shape
    assert int(rendered.sum()) > 0

    print("✅ 卡片模板测试通过")


if __name__ == "__main__":
    run_test()
