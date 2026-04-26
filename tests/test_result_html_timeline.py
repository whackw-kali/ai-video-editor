import sys
from pathlib import Path

ROOT = Path(__file__).parent.parent
sys.path.insert(0, str(ROOT))

from webui import _build_result_html
from src.infocard.card_data import InfoCard, TitleCard


def run_test():
    cards = [
        TitleCard(big_title="四位大师的思维精华", start_time=0.0, end_time=6.0),
        InfoCard(title="乔布斯的理念", layer="structure", start_time=8.0, end_time=20.0),
        InfoCard(title="史蒂夫·乔布斯", layer="trigger", start_time=12.0, end_time=18.0),
    ]

    html = _build_result_html(
        output_path="/tmp/non-existent.mp4",
        num_cards=2,
        num_subtitles=12,
        style="tech",
        platform="youtube",
        cards=cards,
        duration=60.0,
    )

    assert "卡片时间线预览" in html
    assert "标题卡" in html
    assert "结构卡" in html
    assert "提示卡" in html
    assert "乔布斯的理念" in html
    assert "史蒂夫·乔布斯" in html

    print("✅ 结果页时间线预览测试通过")


if __name__ == "__main__":
    run_test()

