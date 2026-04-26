import sys
from pathlib import Path

ROOT = Path(__file__).parent.parent
sys.path.insert(0, str(ROOT))

from src.utils.style_recommender import recommend_style_preset, apply_background_adaptive_style


def run_test():
    style, reason = recommend_style_preset(
        [{"text": "今天聊一下 GPT 模型 和 DeepSeek 产品"}],
        {"brightness": 72.0, "warmth": -0.18, "saturation": 0.24, "dominant_color": (22, 34, 68)},
    )
    assert style == "tech"
    assert "背景亮度" in reason

    style2, _ = recommend_style_preset(
        [{"text": "这家公司 的 增长 战略 和 投资 逻辑"}],
        {"brightness": 185.0, "warmth": 0.18, "saturation": 0.14, "dominant_color": (210, 185, 150)},
    )
    assert style2 == "business"

    config = {
        "subtitle": {
            "highlight_color": [92, 138, 204],
            "upcoming_color": [150, 165, 188],
            "bg_alpha": 0.82,
        },
        "infocard": {"bg_alpha": 0.86},
    }
    adapted, accent = apply_background_adaptive_style(
        config,
        "business",
        {"brightness": 210.0, "dominant_color": (200, 180, 150)},
    )
    assert adapted["subtitle"]["bg_alpha"] >= 0.92
    assert adapted["adaptive_brand_color"] == list(accent)
    assert tuple(adapted["subtitle"]["highlight_color"]) != (92, 138, 204)

    print("✅ 风格推荐与背景自适应测试通过")


if __name__ == "__main__":
    run_test()

