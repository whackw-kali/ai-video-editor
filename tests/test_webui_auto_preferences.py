import sys
from pathlib import Path

ROOT = Path(__file__).parent.parent
sys.path.insert(0, str(ROOT))

from webui import _build_auto_generation_direction, import_auto_cards_to_manual


def run_test():
    text = _build_auto_generation_direction(
        style_preset="tech",
        card_density="compact",
        expression_strength="bold",
        strategy_strength="conservative",
    )
    assert "科技感" in text
    assert "精简" in text
    assert "抓眼" in text
    assert "保守" in text

    balanced = _build_auto_generation_direction(
        style_preset="auto",
        card_density="balanced",
        expression_strength="balanced",
        strategy_strength="balanced",
    )
    assert "标准" in balanced
    assert "平衡" in balanced

    imported = import_auto_cards_to_manual(
        '{"highlight_keywords":["AI"],"cards":[{"type":"info","title":"测试卡"}]}',
        "{}",
    )
    assert '"title": "测试卡"' in imported

    # 重生成与首生成使用同一组偏好描述能力
    regenerated = _build_auto_generation_direction(
        style_preset="business",
        card_density="rich",
        expression_strength="steady",
        strategy_strength="aggressive",
    )
    assert "商业" in regenerated
    assert "丰富" in regenerated
    assert "稳重" in regenerated
    assert "积极" in regenerated

    print("✅ WebUI 自动偏好文案测试通过")


if __name__ == "__main__":
    run_test()
