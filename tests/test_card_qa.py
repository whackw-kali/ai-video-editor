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

    # ── 视觉 QA 扩展：背景感知检查 ─────────────────────────────────────
    # 6-A: 高亮色与视频背景主色冲突（高亮色和背景主色相近）
    clash_config = {
        "subtitle": {"highlight_color": [92, 120, 140], "upcoming_color": [60, 80, 100], "bg_alpha": 0.90}
    }
    clash_bg = {"dominant_color": (88, 115, 135), "brightness": 110.0, "warmth": 0.0, "saturation": 0.2}
    report_clash = run_card_qa(
        [InfoCard(title="测试", layer="trigger", trigger_keyword="测试",
                  items=["内容"], start_time=1.0, end_time=7.0)],
        video_duration=40.0, config=clash_config, background_profile=clash_bg,
    )
    clash_codes = [i.code for i in report_clash.issues]
    assert "HIGHLIGHT_CLASHES_WITH_BG" in clash_codes, f"期待 HIGHLIGHT_CLASHES_WITH_BG，实际: {clash_codes}"

    # 6-B: 浅底视频字幕底条透明度不足
    bright_config = {
        "subtitle": {"highlight_color": [30, 120, 220], "upcoming_color": [80, 140, 200], "bg_alpha": 0.72}
    }
    bright_bg = {"dominant_color": (210, 200, 190), "brightness": 185.0, "warmth": 0.1, "saturation": 0.15}
    report_bright = run_card_qa(
        [InfoCard(title="测试", layer="trigger", trigger_keyword="测试",
                  items=["内容"], start_time=1.0, end_time=7.0)],
        video_duration=40.0, config=bright_config, background_profile=bright_bg,
    )
    bright_codes = [i.code for i in report_bright.issues]
    assert "SUBTITLE_BAR_TOO_TRANSPARENT" in bright_codes, f"期待 SUBTITLE_BAR_TOO_TRANSPARENT，实际: {bright_codes}"

    # 6-C: 浅底视频下高亮色对比度不足
    lowc_config = {
        "subtitle": {"highlight_color": [200, 210, 220], "upcoming_color": [180, 190, 200], "bg_alpha": 0.92}
    }
    report_lowc = run_card_qa(
        [InfoCard(title="测试", layer="trigger", trigger_keyword="测试",
                  items=["内容"], start_time=1.0, end_time=7.0)],
        video_duration=40.0, config=lowc_config, background_profile=bright_bg,
    )
    lowc_codes = [i.code for i in report_lowc.issues]
    assert "HIGHLIGHT_LOW_CONTRAST_ON_BRIGHT_BG" in lowc_codes, f"期待 HIGHLIGHT_LOW_CONTRAST_ON_BRIGHT_BG，实际: {lowc_codes}"

    print("✅ 卡片 QA 测试通过")


if __name__ == "__main__":
    run_test()
