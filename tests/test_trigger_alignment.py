"""
验证触发卡时间对齐：
- 词级命中可回查到真实字幕时间
- 数字写法差异（3 / 三）也能命中
- 纯提名后紧接提示语时，应落在两者之间的过渡点，避免晚半拍
"""
import sys
from pathlib import Path

ROOT = Path(__file__).parent.parent
sys.path.insert(0, str(ROOT))

from src.ai_generator.trigger_time_aligner import align_trigger_cards, enrich_trigger_cards_with_context
from src.infocard.card_data import InfoCard


def run_test():
    subtitle_segments = [
        {
            "start": 10.0,
            "end": 11.0,
            "text": "今天聊一下字节跳动",
            "words": [
                {"word": "今天", "start": 10.0, "end": 10.2},
                {"word": "聊", "start": 10.2, "end": 10.3},
                {"word": "一下", "start": 10.3, "end": 10.5},
                {"word": "字节", "start": 10.5, "end": 10.7},
                {"word": "跳动", "start": 10.7, "end": 11.0},
            ],
        },
        {
            "start": 31.3,
            "end": 33.06,
            "text": "一张一名认识吗",
            "words": [
                {"word": "一", "start": 31.3, "end": 31.8},
                {"word": "张", "start": 31.8, "end": 32.28},
                {"word": "一", "start": 32.28, "end": 32.46},
                {"word": "名", "start": 32.46, "end": 32.6},
                {"word": "认", "start": 32.6, "end": 32.78},
                {"word": "识", "start": 32.78, "end": 32.9},
                {"word": "吗", "start": 32.9, "end": 33.06},
            ],
        },
        {
            "start": 33.2,
            "end": 34.3,
            "text": "他说过要延迟满足",
            "words": [
                {"word": "他", "start": 33.2, "end": 33.35},
                {"word": "说", "start": 33.35, "end": 33.55},
                {"word": "过", "start": 33.55, "end": 33.7},
                {"word": "要", "start": 33.7, "end": 33.82},
                {"word": "延迟", "start": 33.82, "end": 34.05},
                {"word": "满足", "start": 34.05, "end": 34.3},
            ],
        },
        {
            "start": 40.0,
            "end": 41.5,
            "text": "这款产品现在日活三亿",
            "words": [
                {"word": "这款", "start": 40.0, "end": 40.2},
                {"word": "产品", "start": 40.2, "end": 40.4},
                {"word": "现在", "start": 40.4, "end": 40.6},
                {"word": "日", "start": 40.6, "end": 40.75},
                {"word": "活", "start": 40.75, "end": 40.9},
                {"word": "三", "start": 40.9, "end": 41.05},
                {"word": "亿", "start": 41.05, "end": 41.2},
            ],
        },
        {
            "start": 50.0,
            "end": 50.8,
            "text": "乔布斯",
            "words": [
                {"word": "乔", "start": 50.0, "end": 50.22},
                {"word": "布", "start": 50.22, "end": 50.48},
                {"word": "斯", "start": 50.48, "end": 50.8},
            ],
        },
        {
            "start": 51.4,
            "end": 51.9,
            "text": "在这里",
            "words": [
                {"word": "在", "start": 51.4, "end": 51.58},
                {"word": "这里", "start": 51.58, "end": 51.9},
            ],
        },
        {
            "start": 60.0,
            "end": 60.8,
            "text": "右边这个是字节跳动",
            "words": [
                {"word": "右边", "start": 60.0, "end": 60.24},
                {"word": "这个", "start": 60.24, "end": 60.46},
                {"word": "是", "start": 60.46, "end": 60.56},
                {"word": "字节", "start": 60.56, "end": 60.68},
                {"word": "跳动", "start": 60.68, "end": 60.8},
            ],
        },
    ]

    cards = [
        InfoCard(
            title="张一鸣",
            trigger_keyword="张一鸣",
            trigger_aliases=["一张一名"],
            layer="trigger",
            start_time=25.0,
            end_time=31.0,
        ),
        InfoCard(
            title="日活数据",
            trigger_keyword="日活3亿",
            layer="trigger",
            start_time=20.0,
            end_time=26.0,
        ),
        InfoCard(
            title="不应猜测的人名",
            trigger_keyword="张小龙",
            layer="trigger",
            start_time=50.0,
            end_time=56.0,
        ),
        InfoCard(
            title="史蒂夫·乔布斯",
            trigger_keyword="乔布斯",
            layer="trigger",
            start_time=48.0,
            end_time=54.0,
        ),
        InfoCard(
            title="张一鸣",
            trigger_keyword="张一鸣",
            trigger_aliases=["一张一名"],
            template="person_card",
            items=["字节跳动创始人", "抖音 / TikTok 创始人"],
            layer="trigger",
            start_time=25.0,
            end_time=31.0,
        ),
        InfoCard(
            title="史蒂夫·乔布斯",
            trigger_keyword="乔布斯",
            template="person_card",
            items=["本次视频展示其理念：创新与极致追求", "苹果公司联合创始人"],
            layer="trigger",
            start_time=48.0,
            end_time=54.0,
        ),
        InfoCard(
            title="字节跳动",
            trigger_keyword="字节跳动",
            style="highlight",
            items=["本次视频提到它的定位：内容平台", "中国互联网公司"],
            layer="trigger",
            start_time=10.0,
            end_time=16.0,
        ),
        InfoCard(
            title="字节跳动",
            trigger_keyword="字节跳动",
            style="highlight",
            layer="trigger",
            start_time=58.0,
            end_time=64.0,
        ),
    ]

    align_trigger_cards(cards, subtitle_segments)
    enrich_trigger_cards_with_context(cards, subtitle_segments)

    assert abs(cards[0].start_time - 31.95) < 1e-6
    assert abs(cards[0].end_time - 37.95) < 1e-6
    assert abs(cards[1].start_time - 40.9) < 1e-6
    assert abs(cards[1].end_time - 46.9) < 1e-6
    assert cards[2].start_time == float("inf")
    assert cards[2].end_time == float("inf")
    assert abs(cards[3].start_time - 50.4) < 1e-6
    assert abs(cards[3].end_time - 56.4) < 1e-6
    assert cards[4].subtitle == "字节跳动创始人"
    assert cards[4].items[0] == "抖音 / TikTok 创始人"
    assert getattr(cards[4], "_answer_text", "") == "延迟满足"
    assert cards[5].subtitle == "苹果公司联合创始人"
    assert getattr(cards[5], "_answer_text", "") == "创新与极致追求"
    assert getattr(cards[6], "_answer_text", "") == "内容平台"
    assert cards[6].items[0] == "中国互联网公司"
    assert cards[7].start_time == 60.68
    assert getattr(cards[7], "_spatial_hint", "") == "right"

    dirty_segments = [
        {
            "start": 20.0,
            "end": 20.4,
            "text": "张一鸣",
        },
        {
            "start": 20.5,
            "end": 21.0,
            "text": "他的歌言就在这里",
        },
    ]
    dirty_card = InfoCard(
        title="张一鸣",
        trigger_keyword="张一鸣",
        template="person_card",
        items=["字节跳动创始人", "推崇延迟满足与长期主义"],
        layer="trigger",
        start_time=20.0,
        end_time=26.0,
    )
    enrich_trigger_cards_with_context([dirty_card], dirty_segments)
    assert getattr(dirty_card, "_answer_text", "") == "推崇延迟满足与长期主义"

    mao_segments = [
        {
            "start": 41.20,
            "end": 43.00,
            "text": "我们要说的是毛泽东",
            "words": [
                {"word": "我们", "start": 41.20, "end": 41.60},
                {"word": "要说", "start": 41.60, "end": 42.10},
                {"word": "的是", "start": 42.10, "end": 42.46},
                {"word": "毛", "start": 42.46, "end": 42.58},
                {"word": "泽", "start": 42.58, "end": 42.66},
                {"word": "东", "start": 42.66, "end": 42.73},
            ],
        },
        {
            "start": 43.84,
            "end": 45.06,
            "text": "他是什么样的人",
        },
        {
            "start": 45.06,
            "end": 46.50,
            "text": "然后他说过什么样的话",
        },
    ]
    mao_card = InfoCard(
        title="毛泽东",
        trigger_keyword="毛泽东",
        template="person_card",
        items=["中国革命家、思想家", "新中国主要缔造者", "著作影响深远"],
        layer="trigger",
        start_time=44.1,
        end_time=50.1,
    )
    align_trigger_cards([mao_card], mao_segments)
    assert 42.4 <= mao_card.start_time <= 42.8
    assert abs((mao_card.end_time - mao_card.start_time) - 6.0) < 1e-6

    print("✅ 触发卡时间对齐测试通过")


if __name__ == "__main__":
    run_test()
