import sys
from pathlib import Path

ROOT = Path(__file__).parent.parent
sys.path.insert(0, str(ROOT))

from src.utils.style_recommender import recommend_style_preset, apply_background_adaptive_style


def run_test():
    style, reason, top3 = recommend_style_preset(
        [{"text": "今天聊一下 GPT 模型 和 DeepSeek 产品"}],
        {"brightness": 72.0, "warmth": -0.18, "saturation": 0.24, "dominant_color": (22, 34, 68)},
    )
    assert style == "tech"
    assert "背景亮度" in reason
    # Top3 格式验证
    assert 1 <= len(top3) <= 3
    assert top3[0]["style"] == style
    assert all(k in top3[0] for k in ("style", "label", "score", "reason"))

    style2, _, top3b = recommend_style_preset(
        [{"text": "这家公司 的 增长 战略 和 投资 逻辑"}],
        {"brightness": 185.0, "warmth": 0.18, "saturation": 0.14, "dominant_color": (210, 185, 150)},
    )
    assert style2 == "business"
    assert top3b[0]["style"] == "business"

    style3, _, top3c = recommend_style_preset(
        [{"text": "今天我们分享一个文章 芒格 张一鸣 乔布斯 的 思维 名言 和 理念"}],
        {"brightness": 128.0, "warmth": 0.04, "saturation": 0.12, "dominant_color": (185, 176, 164)},
    )
    assert style3 == "knowledge"
    assert top3c[0]["style"] == "knowledge"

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
    assert "adaptive_palette" in adapted
    assert tuple(adapted["subtitle"]["highlight_color"]) != (92, 138, 204)

    print("✅ 风格推荐与背景自适应测试通过")


if __name__ == "__main__":
    run_test()
