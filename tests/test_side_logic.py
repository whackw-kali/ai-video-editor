"""
验证新卡片侧位锁定逻辑：
- 结构卡 / 列表卡在有手势时跟随手势侧
- 触发卡在有手势时始终跟随手势侧
- 无手势时统一退回人脸对侧
"""
import sys
from pathlib import Path

ROOT = Path(__file__).parent.parent
sys.path.insert(0, str(ROOT))

from src.infocard.card_data import InfoCard
from src.infocard.card_renderer import InfoCardRenderer
from src.face_detect.gesture_tracker import GestureTracker
from src.video_processor import VideoProcessor


def run_test():
    structure_card = InfoCard(
        title="结构卡",
        items=["段落主题"],
        side="auto",
        layer="structure",
    )
    trigger_card = InfoCard(
        title="触发卡",
        items=["实体解释"],
        side="auto",
        layer="trigger",
    )

    # 有手势时，两层卡片都应跟随手势
    assert VideoProcessor._resolve_new_card_side(
        structure_card, face_side="left", gesture_side="right"
    ) == "right"
    assert VideoProcessor._resolve_new_card_side(
        trigger_card, face_side="left", gesture_side="right"
    ) == "right"

    # 无手势时，统一退回人脸对侧
    assert VideoProcessor._resolve_new_card_side(
        structure_card, face_side="left", gesture_side=None
    ) == "right"
    assert VideoProcessor._resolve_new_card_side(
        trigger_card, face_side="right", gesture_side=None
    ) == "left"

    # 手动固定侧位依然优先
    manual_card = InfoCard(title="固定右侧", side="right")
    assert VideoProcessor._resolve_new_card_side(
        manual_card, face_side="right", gesture_side="left"
    ) == "right"

    processor = VideoProcessor({
        "gesture_detection": {
            "side_window_lookback": 3.0,
            "side_window_lookahead": 10.0,
            "trigger_side_window_lookback": 1.5,
            "trigger_side_window_lookahead": 2.0,
            "trigger_future_gesture_lookahead": 5.5,
            "trigger_post_end_gesture_lookahead": 4.0,
            "trigger_nearest_match_threshold": 1.0,
            "trigger_relock_grace_period": 1.5,
            "trigger_post_gesture_extension": 2.5,
            "trigger_max_duration": 12.0,
        }
    })
    history = [
        (8.5, "left"),   # 提前手势
        (10.2, "right"), # 卡片出现后不久
        (13.0, "right"), # 后续连续手势
    ]
    assert processor._resolve_window_gesture_side(structure_card, 10.0, history) == "right"

    # 触发卡优先采用出场后的稳定手势，即使更早曾有另一侧残留
    trigger_history = [
        (8.8, "left"),
        (10.1, "left"),
        (13.0, "right"),
        (13.2, "right"),
    ]
    assert processor._resolve_window_gesture_side(trigger_card, 10.0, trigger_history) == "right"

    # 触发卡若出场后很快出现稳定手势，应优先采用未来稳定侧位
    nearest_trigger_history = [
        (9.2, "left"),
        (10.05, "right"),
        (10.9, "left"),
        (11.05, "left"),
    ]
    assert processor._resolve_window_gesture_side(
        trigger_card, 10.0, nearest_trigger_history
    ) == "left"

    # 触发卡优先采用出场后的第一次稳定手势，而不是出场前残留方向
    future_preferred_history = [
        (9.8, "right"),
        (10.2, "left"),
        (10.4, "left"),
    ]
    assert processor._resolve_window_gesture_side(
        trigger_card, 10.0, future_preferred_history
    ) == "left"

    # 未来稳定手势允许稍晚出现，避免像“芒格”这种先提名、后指向的卡片锁错边
    delayed_future_history = [
        (9.8, "left"),
        (14.9, "right"),
        (15.1, "right"),
    ]
    assert processor._resolve_window_gesture_side(
        trigger_card, 10.0, delayed_future_history
    ) == "right"

    # 最近一帧刚检测到手时，应立即使用最新侧位，不必等待历史平均
    tracker = GestureTracker({"gesture_detection": {"enabled": False, "side_frames": 6}})
    tracker._last_visible_x = 0.8
    tracker._missing_side_frames = 0
    assert tracker.get_gesture_side() == "right"

    # 最近已连续丢失手势时，再退回历史窗口判断 / None
    tracker._last_visible_x = 0.2
    tracker._missing_side_frames = 3
    tracker._side_history.clear()
    tracker._side_history.extend([None, None, None])
    assert tracker.get_gesture_side() is None

    # 触发卡若首帧按 fallback 锁边，且宽限期内检测到手势，应补锁到手势侧
    relock_card = InfoCard(title="补锁触发卡", side="auto", layer="trigger", start_time=10.0)
    relock_sides = {id(relock_card): "left"}
    relock_sources = {id(relock_card): "fallback"}
    tracker._last_visible_x = 0.8
    tracker._missing_side_frames = 0
    processor._maybe_relock_trigger_side(
        relock_card,
        current_time=10.6,
        card_sides=relock_sides,
        card_side_sources=relock_sources,
        gesture_tracker=tracker,
    )
    assert relock_sides[id(relock_card)] == "right"
    assert relock_sources[id(relock_card)] == "gesture"

    # 超出宽限期后不再改边，避免卡片中途跳边
    late_card = InfoCard(title="晚到触发卡", side="auto", layer="trigger", start_time=10.0)
    late_sides = {id(late_card): "left"}
    late_sources = {id(late_card): "fallback"}
    processor._maybe_relock_trigger_side(
        late_card,
        current_time=12.0,
        card_sides=late_sides,
        card_side_sources=late_sources,
        gesture_tracker=tracker,
    )
    assert late_sides[id(late_card)] == "left"
    assert late_sources[id(late_card)] == "fallback"

    # 若首次稳定手势晚于原结束时间，触发卡应自动多保留 2~3 秒，避免“该指的时候消失”
    late_gesture_card = InfoCard(
        title="芒格",
        side="auto",
        layer="trigger",
        start_time=22.2,
        end_time=28.2,
    )
    processor._extend_trigger_cards_for_late_gesture(
        [late_gesture_card],
        gesture_history=[
            (28.94, "right"),
            (29.00, "right"),
            (29.07, "right"),
        ],
    )
    assert round(late_gesture_card.end_time, 2) == 31.44

    # 上下空间提示应影响 trigger 卡的纵向布局，不只停留在语义层
    renderer = InfoCardRenderer({"infocard": {}, "title_card": {}}, 1080, 608)
    top_card = InfoCard(title="头顶提示", items=["说明"], layer="trigger")
    bottom_card = InfoCard(title="底部提示", items=["说明"], layer="trigger")
    normal_card = InfoCard(title="普通提示", items=["说明"], layer="trigger")
    setattr(top_card, "_spatial_hint", "top")
    setattr(bottom_card, "_spatial_hint", "bottom")
    offsets = VideoProcessor._build_trigger_layout_offsets(
        [top_card, normal_card, bottom_card],
        gesture_offset=0,
        card_sides={id(top_card): "right", id(normal_card): "right", id(bottom_card): "right"},
        card_renderer=renderer,
        structure_cards=[],
    )
    assert offsets[id(top_card)] < offsets[id(normal_card)] < offsets[id(bottom_card)]

    print("✅ 侧位锁定逻辑测试通过")


if __name__ == "__main__":
    run_test()
