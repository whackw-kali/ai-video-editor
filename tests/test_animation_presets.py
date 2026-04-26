import sys
from pathlib import Path

ROOT = Path(__file__).parent.parent
sys.path.insert(0, str(ROOT))

from src.infocard.card_data import InfoCard, TitleCard
from src.utils.animation import AnimationEngine
from src.utils.animation_presets import load_animation_presets


def run_test():
    presets = load_animation_presets()
    assert "soft_fade" in presets
    assert "directional_slide" in presets
    assert "pop_bounce" in presets
    assert "tech_signal" in presets
    assert "business_glide" in presets
    assert "knowledge_unfold" in presets
    assert "emotional_bloom" in presets
    assert "podcast_drift" in presets

    engine = AnimationEngine(
        {
            "infocard": {
                "structure_animation_preset": "directional_slide",
                "trigger_animation_preset": "pop_bounce",
            },
            "title_card": {
                "animation_preset": "soft_fade",
            },
        }
    )

    structure = InfoCard(title="结构卡", layer="structure", start_time=10.0, end_time=16.0)
    trigger = InfoCard(title="触发卡", layer="trigger", start_time=10.0, end_time=16.0)
    title = TitleCard(big_title="标题", start_time=10.0, end_time=16.0)

    assert engine._resolve_preset_name(structure) == "directional_slide"
    assert engine._resolve_preset_name(trigger) == "pop_bounce"
    assert engine._resolve_preset_name(title) == "soft_fade"

    # 结构卡：默认走 slide，并带更短横向位移
    assert engine.get_x_offset(structure, 10.0, "right") == 240
    assert engine.get_y_offset(structure, 10.0) == 0

    # 触发卡：默认走 pop，更强调从下方弹入
    assert engine.get_x_offset(trigger, 10.0, "right") == 0
    assert engine.get_y_offset(trigger, 10.0) == 68

    # TitleCard 默认 soft_fade，不应带位移
    assert engine.get_x_offset(title, 10.0, "left") == 0
    assert engine.get_y_offset(title, 10.0) == 0

    # 显式 preset 仍然优先
    custom = InfoCard(
        title="引用卡",
        start_time=10.0,
        end_time=16.0,
        animation_preset="quote_drift",
    )
    custom._animation_preset = "quote_drift"
    assert engine._resolve_preset_name(custom) == "quote_drift"
    assert engine.get_x_offset(custom, 10.0, "left") == -140

    print("✅ 动效 preset 测试通过")


if __name__ == "__main__":
    run_test()
