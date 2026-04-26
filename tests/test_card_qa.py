import sys
from pathlib import Path

ROOT = Path(__file__).parent.parent
sys.path.insert(0, str(ROOT))

from src.infocard.card_data import InfoCard
from src.utils.card_qa import run_card_qa


def run_test():
    cards = [
        InfoCard(
            title="史蒂夫·乔布斯",
            template="person_card",
            layer="trigger",
            trigger_keyword="乔布斯",
            subtitle="苹果公司联合创始人",
            items=["推动个人电脑与智能手机革命"],
            start_time=10.0,
            end_time=16.0,
        ),
        InfoCard(
            title="张一鸣",
            template="person_card",
            layer="trigger",
            trigger_keyword="张一鸣",
            subtitle="",
            items=["抖音 / TikTok 创始人"],
            start_time=18.0,
            end_time=24.0,
        ),
        InfoCard(
            title="查理·芒格",
            template="person_card",
            layer="trigger",
            trigger_keyword="芒格",
            subtitle="伯克希尔董事长",
            items=["价值投资大师"],
            start_time=26.0,
            end_time=32.0,
        ),
    ]

    setattr(cards[0], "_answer_text", "追求极致与简洁")
    setattr(cards[0], "_answer_label", "理念")

    setattr(cards[1], "_answer_text", "")
    setattr(cards[1], "_answer_label", "")

    setattr(cards[2], "_answer_text", "芒格的性格是什么")
    setattr(cards[2], "_answer_label", "性格")

    config = {
        "subtitle": {
            "highlight_color": [242, 242, 244],
            "upcoming_color": [236, 236, 239],
        }
    }

    report = run_card_qa(cards, video_duration=40.0, config=config)
    codes = [issue.code for issue in report.issues]

    assert "TRIGGER_MISSING_ANSWER" in codes
    assert "QUESTION_LIKE_ANSWER" in codes
    assert "PERSON_MISSING_IDENTITY" in codes
    assert "SUBTITLE_COLORS_TOO_CLOSE" in codes
    assert "UPCOMING_TOO_BRIGHT" in codes
    assert "HIGHLIGHT_TOO_CLOSE_TO_WHITE" in codes

    print("✅ 卡片 QA 测试通过")


if __name__ == "__main__":
    run_test()
