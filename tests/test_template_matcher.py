import sys
from pathlib import Path

ROOT = Path(__file__).parent.parent
sys.path.insert(0, str(ROOT))

from src.infocard.card_data import InfoCard
from src.utils.style_presets import load_style_presets
from src.utils.template_matcher import auto_match_templates, choose_template_for_card


def run_test():
    cards = [
        InfoCard(title="季度营收", style="stats", layer="trigger", items=["3.2亿", "同比增长 40%"]),
        InfoCard(title="张一鸣", style="highlight", layer="trigger", items=["字节跳动创始人"]),
        InfoCard(title="三步拆解", style="steps", layer="structure", items=["先定位", "再切分", "最后收尾"]),
        InfoCard(title="核心观点", style="quote", layer="trigger", subtitle="乔布斯"),
    ]

    matched = auto_match_templates(cards)
    assert matched[0].template == "stats_bold"
    assert matched[1].template == "person_card"   # 含"创始人"关键词，路由至人物卡模板
    assert matched[2].template == "knowledge_board"
    assert matched[3].template == "quote_editorial"

    # 对比卡路由测试
    compare_card = InfoCard(title="两者对比", style="list", layer="structure", items=["iPhone vs Android"])
    assert auto_match_templates([compare_card])[0].template == "compare_card"

    company_card = InfoCard(title="字节跳动", style="highlight", layer="trigger", items=["中国互联网公司", "短视频平台"])
    assert auto_match_templates([company_card])[0].template == "company_card"

    concept_card = InfoCard(title="延迟满足", style="highlight", layer="trigger", items=["一种长期主义理念"])
    assert auto_match_templates([concept_card])[0].template == "concept_card"

    book_card = InfoCard(title="《穷查理宝典》", style="highlight", layer="trigger", items=["查理·芒格思想集"])
    assert auto_match_templates([book_card])[0].template == "book_card"

    place_card = InfoCard(title="硅谷", style="highlight", layer="trigger", items=["美国科技创新中心"])
    assert auto_match_templates([place_card])[0].template == "place_card"

    presets = load_style_presets()
    business = presets["business"]
    business_card = InfoCard(title="经营策略", style="list", layer="structure", theme="default")
    assert choose_template_for_card(business_card, business) == "business_brief"

    tech = presets["tech"]
    tech_card = InfoCard(title="用户增长", style="stats", layer="trigger", theme="default", items=["250万"])
    assert choose_template_for_card(tech_card, tech) == "stats_bold"

    print("✅ 自动模板匹配测试通过")


if __name__ == "__main__":
    run_test()
