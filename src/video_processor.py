"""
视频处理核心引擎 v4
完整流水线：字幕 + 信息卡（累积列表/淡入淡出）+ 人脸/手势 + 美化 + 音频合并

卡片侧位优先级：
  1. 手势优先：有稳定举手手势时，新卡片跟随手势侧
  2. 人脸对侧：无手势时，卡片放在人脸对侧（空白区域）
  3. 默认右侧：两者均无法检测时

首帧动态锁定：卡片第一次出现时确定侧位并锁定，之后不再改变（防止跳动）。
"""
import cv2
import subprocess
import shutil
import numpy as np
from pathlib import Path
from typing import Optional, Union
from tqdm import tqdm

from src.subtitle.subtitle_renderer import SubtitleRenderer
from src.infocard.card_renderer import InfoCardRenderer
from src.infocard.card_data import InfoCard, TitleCard
from src.face_detect.face_tracker import FaceTracker
from src.face_detect.gesture_tracker import GestureTracker
from src.utils.animation import AnimationEngine
from src.utils.beauty_processor import BeautyProcessor


class VideoProcessor:
    """完整视频处理流水线"""

    def __init__(self, config: dict):
        self.config = config
        self.output_cfg = config.get("output", {})

    @staticmethod
    def _resolve_canvas_size(src_w: int, src_h: int, platform: str) -> tuple[int, int]:
        """
        根据平台计算实际渲染画布尺寸。
        youtube: 保持原尺寸
        douyin: 以原视频短边作为竖屏宽度，生成 9:16 画布
        wechat: 以原视频短边作为竖屏宽度，生成 6:7 画布（视频号常用）
        instagram: 以原视频短边生成 1:1 画布
        """
        if not platform or platform == "youtube":
            return src_w, src_h

        short_edge = min(src_w, src_h)
        if platform == "douyin":
            return short_edge, int(round(short_edge * 16 / 9))
        if platform == "wechat":
            return short_edge, int(round(short_edge * 7 / 6))
        if platform == "instagram":
            return short_edge, short_edge
        return src_w, src_h

    @staticmethod
    def _compose_platform_canvas(
        frame: np.ndarray,
        platform: str,
        target_w: int,
        target_h: int,
    ) -> np.ndarray:
        """
        先把原画面合成为目标平台画布，再在这个画布上渲染字幕和卡片。
        这样平台选择会真实影响布局，而不是最后再裁剪一次。
        """
        if not platform or platform == "youtube":
            return frame

        src_h, src_w = frame.shape[:2]

        # 背景层：放大到覆盖目标画布，再模糊
        bg_scale = max(target_w / src_w, target_h / src_h)
        bg_w = max(1, int(round(src_w * bg_scale)))
        bg_h = max(1, int(round(src_h * bg_scale)))
        bg = cv2.resize(frame, (bg_w, bg_h), interpolation=cv2.INTER_LINEAR)
        x0 = max(0, (bg_w - target_w) // 2)
        y0 = max(0, (bg_h - target_h) // 2)
        bg = bg[y0:y0 + target_h, x0:x0 + target_w]
        bg = cv2.GaussianBlur(bg, (0, 0), sigmaX=18, sigmaY=18)

        # 前景层：完整保留原画面，按比例缩放后居中
        fg_scale = min(target_w / src_w, target_h / src_h)
        fg_w = max(1, int(round(src_w * fg_scale)))
        fg_h = max(1, int(round(src_h * fg_scale)))
        fg = cv2.resize(frame, (fg_w, fg_h), interpolation=cv2.INTER_LINEAR)

        canvas = bg.copy()
        fx = (target_w - fg_w) // 2
        fy = (target_h - fg_h) // 2
        canvas[fy:fy + fg_h, fx:fx + fg_w] = fg
        return canvas

    @staticmethod
    def _resolve_new_card_side(card, face_side: str, gesture_side: str | None) -> str:
        """
        为首帧出现的新卡片决定侧位。

        规则：
        1. 只要当前存在有效手势，结构卡 / 列表卡 / 触发卡都优先跟随手势侧
        2. 无手势时，退回到人脸对侧（空白区域）
        3. 两层并存时允许同侧，触发卡不再为了错位而偏离手势
        """
        manual_side = getattr(card, "side", None)
        if manual_side and manual_side != "auto":
            return manual_side

        spatial_hint = getattr(card, "_spatial_hint", "")
        if spatial_hint in ("left", "right"):
            return spatial_hint
        if spatial_hint == "follow_gesture" and gesture_side:
            return gesture_side

        if gesture_side:
            return gesture_side

        return "right" if face_side == "left" else "left"

    def _collect_gesture_side_history(
        self,
        input_path: str,
        fps: float,
        total_frames: int,
        progress_callback=None,
    ) -> list[tuple[float, str]]:
        """
        预扫描整段视频，记录带时间戳的手势侧位历史。
        这样新卡片锁定侧位时，可以看 start_time 附近一整个时间窗口，
        而不是只看当前帧。
        """
        gesture_cfg = self.config.get("gesture_detection", {})
        if not gesture_cfg.get("enabled", True):
            return []

        cap = cv2.VideoCapture(input_path)
        if not cap.isOpened():
            return []

        tracker = GestureTracker(self.config)
        history: list[tuple[float, str]] = []
        sample_every = 2

        try:
            for frame_idx in range(total_frames):
                ret, frame = cap.read()
                if not ret:
                    break
                if frame_idx % sample_every != 0:
                    continue

                current_time = frame_idx / fps
                tracker.process_frame(frame)
                side = tracker.get_gesture_side()
                if side:
                    history.append((current_time, side))

                if progress_callback and frame_idx % 120 == 0:
                    progress_callback(
                        0.03 + (frame_idx / max(total_frames, 1)) * 0.02,
                        "预扫描手势方向中...",
                    )
        finally:
            cap.release()
            tracker.close()

        return history

    def _resolve_window_gesture_side(
        self,
        card,
        card_start_time: float,
        gesture_history: list[tuple[float, str]],
    ) -> Optional[str]:
        """
        根据卡片 start_time 附近的手势时间窗口，判断主导侧位。
        结构卡看较长窗口，触发卡看较短窗口，更贴近当前语义点。
        """
        if not gesture_history:
            return None

        gesture_cfg = self.config.get("gesture_detection", {})
        is_trigger = getattr(card, "layer", "structure") == "trigger"
        if is_trigger:
            nearest_threshold = float(
                gesture_cfg.get("trigger_nearest_match_threshold", 1.0)
            )
            future_lookahead = float(
                gesture_cfg.get("trigger_future_gesture_lookahead", 4.0)
            )
            lookback = float(
                gesture_cfg.get(
                    "trigger_side_window_lookback",
                    gesture_cfg.get("side_window_lookback", 1.5),
                )
            )
            lookahead = float(
                gesture_cfg.get(
                    "trigger_side_window_lookahead",
                    gesture_cfg.get("side_window_lookahead", 2.0),
                )
            )
        else:
            lookback = float(gesture_cfg.get("side_window_lookback", 3.0))
            lookahead = float(gesture_cfg.get("side_window_lookahead", 10.0))
            future_lookahead = 0.0

        window_start = card_start_time - lookback
        window_end = card_start_time + lookahead
        window_span = max(lookback, lookahead, 1.0)

        scores = {"left": 0.0, "right": 0.0}
        closest: Optional[tuple[float, str]] = None

        for event_time, side in gesture_history:
            if event_time < window_start or event_time > window_end:
                continue

            distance = abs(event_time - card_start_time)
            weight = max(0.2, 1.0 - (distance / window_span))
            scores[side] += weight

            if closest is None or distance < closest[0]:
                closest = (distance, side)

        # 触发卡优先采用 start_time 之后第一次稳定出现的手势。
        if is_trigger:
            first_stable = self._find_first_stable_future_gesture(
                card_start_time,
                gesture_history,
                future_lookahead,
            )
            if first_stable:
                return first_stable[1]

        # 触发卡优先贴最近一次手势，避免被窗口内的后续趋势带偏。
        if is_trigger and closest and closest[0] <= nearest_threshold:
            return closest[1]

        if scores["left"] == 0 and scores["right"] == 0:
            return None
        if abs(scores["left"] - scores["right"]) < 1e-6:
            return closest[1] if closest else None
        return "left" if scores["left"] > scores["right"] else "right"

    def _find_first_stable_future_gesture(
        self,
        card_start_time: float,
        gesture_history: list[tuple[float, str]],
        lookahead: float,
    ) -> Optional[tuple[float, str]]:
        future_samples = [
            (event_time, side)
            for event_time, side in gesture_history
            if card_start_time <= event_time <= card_start_time + lookahead
        ]
        for idx, (event_time, side) in enumerate(future_samples):
            next_samples = [s for _, s in future_samples[idx: idx + 3]]
            if next_samples.count(side) >= 2 or len(next_samples) == 1:
                return event_time, side
        return None

    def _extend_trigger_cards_for_late_gesture(
        self,
        cards: list[Union[InfoCard, TitleCard]] | None,
        gesture_history: list[tuple[float, str]],
    ) -> None:
        """
        某些 trigger 卡会先说到人物，再在几秒后做出明确指向手势。
        这类卡片如果在手势出来前就结束，会让观感像“该指的时候消失了”。

        规则：
        - 仅处理 trigger 卡
        - 若首次稳定未来手势出现在原 end_time 之后，则把卡片延长到
          “手势出现时刻 + 额外保留时长”
        - 保持总时长有上限，避免单张 trigger 卡挂太久
        """
        if not cards or not gesture_history:
            return

        gesture_cfg = self.config.get("gesture_detection", {})
        post_end_lookahead = float(
            gesture_cfg.get("trigger_post_end_gesture_lookahead", 4.0)
        )
        extra_hold = float(gesture_cfg.get("trigger_post_gesture_extension", 2.5))
        max_duration = float(gesture_cfg.get("trigger_max_duration", 12.0))

        for card in cards:
            if not isinstance(card, InfoCard):
                continue
            if getattr(card, "layer", "structure") != "trigger":
                continue

            start_time = float(getattr(card, "start_time", 0.0))
            end_time = float(getattr(card, "end_time", start_time))
            if not np.isfinite(start_time) or not np.isfinite(end_time):
                continue

            future_gesture = self._find_first_stable_future_gesture(
                end_time,
                gesture_history,
                post_end_lookahead,
            )
            if not future_gesture:
                continue

            gesture_time, _ = future_gesture
            if gesture_time <= end_time:
                continue

            card.end_time = min(start_time + max_duration, gesture_time + extra_hold)

    def _maybe_relock_trigger_side(
        self,
        card,
        current_time: float,
        card_sides: dict[int, str],
        card_side_sources: dict[int, str],
        gesture_tracker: GestureTracker,
    ) -> None:
        """
        触发卡在出场瞬间若没抓到稳定手势，允许在一个很短的宽限窗口内补锁一次侧位。
        卡片仍然按时出现，只是侧边可以在早期更正到真实手势侧。
        """
        if getattr(card, "layer", "structure") != "trigger":
            return
        if card_side_sources.get(id(card)) == "gesture":
            return

        grace_period = float(
            self.config.get("gesture_detection", {}).get(
                "trigger_relock_grace_period", 1.5
            )
        )
        if current_time - float(getattr(card, "start_time", current_time)) > grace_period:
            return

        gesture_side = gesture_tracker.get_gesture_side()
        if not gesture_side:
            return

        spatial_hint = getattr(card, "_spatial_hint", "")
        if spatial_hint in ("left", "right"):
            card_sides[id(card)] = spatial_hint
            card_side_sources[id(card)] = "spatial"
            return
        if spatial_hint not in ("", "follow_gesture"):
            return

        card_sides[id(card)] = gesture_side
        card_side_sources[id(card)] = "gesture"

    @staticmethod
    def _build_trigger_layout_offsets(
        trigger_cards: list[InfoCard],
        gesture_offset: int,
        card_sides: dict[int, str],
        card_renderer: InfoCardRenderer,
        structure_cards: Optional[list[InfoCard]] = None,
    ) -> dict[int, int]:
        """
        为触发卡计算额外的纵向布局偏移，避免与结构卡或其他触发卡重叠。
        触发卡使用独立的前景显示区，确保到 start_time 时就能出现在屏幕内，
        不会因为结构卡堆叠过深而看起来延后出现或完全看不到。
        """
        if not trigger_cards:
            return {}

        structure_bottoms = {
            "left": card_renderer.top_offset + gesture_offset,
            "right": card_renderer.top_offset + gesture_offset,
        }
        for card in structure_cards or []:
            side = card_sides.get(id(card), "right")
            structure_bottoms[side] += (
                card_renderer._card_height(card) + card_renderer.card_gap
            )

        # 触发卡优先出现在中上部的独立前景区，避免压住结构卡，
        # 也避免被挤到屏幕外造成“像是没有出现”。
        trigger_base_y = (
            card_renderer.top_offset
            + gesture_offset
            + int(card_renderer.h * 0.22)
        )
        top_zone_y = card_renderer.top_offset + gesture_offset + 10
        safe_bottom = card_renderer.h - int(card_renderer.h * 0.18)
        bottom_zone_y = card_renderer.top_offset + gesture_offset + int(card_renderer.h * 0.58)
        side_cursors = {
            side: max(trigger_base_y, structure_bottoms[side])
            for side in ("left", "right")
        }
        top_cursors = {
            side: top_zone_y
            for side in ("left", "right")
        }
        bottom_cursors = {
            side: max(bottom_zone_y, structure_bottoms[side])
            for side in ("left", "right")
        }

        offsets: dict[int, int] = {}
        for card in trigger_cards:
            side = card_sides.get(id(card), "right")
            card_h = card_renderer._card_height(card)
            max_y = max(
                card_renderer.top_offset + gesture_offset,
                safe_bottom - card_h,
            )
            spatial_hint = getattr(card, "_spatial_hint", "")
            if spatial_hint == "top":
                target_y = min(top_cursors[side], max_y)
                top_cursors[side] = min(
                    target_y + card_h + card_renderer.card_gap,
                    max_y,
                )
            elif spatial_hint == "bottom":
                target_y = min(bottom_cursors[side], max_y)
                bottom_cursors[side] = min(
                    target_y + card_h + card_renderer.card_gap,
                    max_y,
                )
            else:
                target_y = min(side_cursors[side], max_y)
                next_y = target_y + card_h + card_renderer.card_gap
                side_cursors[side] = min(next_y, max_y)
            offsets[id(card)] = target_y - (card_renderer.top_offset + gesture_offset)

        return offsets

    def process(
        self,
        input_path: str,
        output_path: str,
        subtitle_segments: list[dict] = None,
        cards: list[Union[InfoCard, TitleCard]] = None,
        highlight_keywords: list[str] = None,
        progress_callback=None,
        brand_color: tuple = None,       # (R,G,B) 品牌自定义主色
        output_platform: str = "youtube",  # youtube(16:9) / douyin(9:16) / wechat(6:7) / instagram(1:1)
    ):
        input_path  = str(input_path)
        output_path = str(output_path)
        Path(output_path).parent.mkdir(parents=True, exist_ok=True)

        cap = cv2.VideoCapture(input_path)
        if not cap.isOpened():
            raise RuntimeError(f"无法打开视频: {input_path}")

        fps          = cap.get(cv2.CAP_PROP_FPS) or 30.0
        total_frames = int(cap.get(cv2.CAP_PROP_FRAME_COUNT))
        w = int(cap.get(cv2.CAP_PROP_FRAME_WIDTH))
        h = int(cap.get(cv2.CAP_PROP_FRAME_HEIGHT))
        render_w, render_h = self._resolve_canvas_size(w, h, output_platform)
        print(
            f"[VideoProcessor] 源视频 {w}x{h} @ {fps:.1f}fps，共 {total_frames} 帧"
        )
        if (render_w, render_h) != (w, h):
            print(f"[VideoProcessor] 目标画布 {render_w}x{render_h} ({output_platform})")

        # ── 初始化各模块 ─────────────────────────────────────────────────
        subtitle_renderer = SubtitleRenderer(self.config, render_w, render_h)
        card_renderer     = InfoCardRenderer(self.config, render_w, render_h)
        face_tracker      = FaceTracker(self.config)
        gesture_tracker   = GestureTracker(self.config)
        anim_engine       = AnimationEngine(self.config)
        beauty_processor  = BeautyProcessor(self.config)
        gesture_side_history: list[tuple[float, str]] = []

        # 品牌自定义色注入
        adaptive_brand_color = self.config.get("adaptive_brand_color")
        if brand_color:
            card_renderer.brand_color = brand_color
            # 同步字幕高亮色
            self.config.setdefault("subtitle", {})["highlight_color"] = list(brand_color)
        elif adaptive_brand_color:
            card_renderer.brand_color = tuple(adaptive_brand_color)

        # card_sides: {id(card): "left"/"right"}
        # 首帧出现时动态锁定，之后不再改变（手势优先 > 人脸对侧 > 默认）
        card_sides = {}
        card_side_sources = {}
        # 预锁定手动指定侧位的卡（side 不为 None/auto 的卡）
        if cards:
            for card in cards:
                manual_side = getattr(card, "side", None)
                if manual_side and manual_side != "auto":
                    card_sides[id(card)] = manual_side
                    card_side_sources[id(card)] = "manual"

        if cards:
            gesture_side_history = self._collect_gesture_side_history(
                input_path=input_path,
                fps=fps,
                total_frames=total_frames,
                progress_callback=progress_callback,
            )
            if gesture_side_history:
                print(f"[VideoProcessor] 预扫描得到 {len(gesture_side_history)} 条手势侧位记录")
                self._extend_trigger_cards_for_late_gesture(cards, gesture_side_history)

        tmp_output = output_path.replace(".mp4", "_noaudio.mp4")
        fourcc     = cv2.VideoWriter_fourcc(*"mp4v")
        out_fps    = self.output_cfg.get("fps", fps)
        writer     = cv2.VideoWriter(tmp_output, fourcc, out_fps, (render_w, render_h))

        default_side   = self.config.get("face_detection", {}).get("default_side", "left")
        face_side      = default_side
        gesture_offset = 0
        prev_text      = ""
        text_change_t  = 0.0

        with tqdm(total=total_frames, desc="处理帧", unit="f") as pbar:
            for frame_idx in range(total_frames):
                ret, frame = cap.read()
                if not ret:
                    break

                current_time = frame_idx / fps

                # ── 1. 人脸检测（每5帧）+ 手势检测（每2帧，响应更快）──
                if frame_idx % 5 == 0:
                    face_side = face_tracker.process_frame(frame)
                if frame_idx % 2 == 0:
                    gesture_offset = gesture_tracker.process_frame(frame)

                # ── 1b. 美化处理（磨皮 + 背景光线，每帧）────────────────
                frame = beauty_processor.process(
                    frame, face_box=face_tracker.get_last_box()
                )

                render_frame = self._compose_platform_canvas(
                    frame,
                    output_platform,
                    render_w,
                    render_h,
                )

                # ── 1c. 新卡首帧动态锁定侧位 ────────────────────────────
                # 优先级：手势侧 > 人脸对侧 > 默认
                if cards:
                    for card in cards:
                        if (card.start_time <= current_time <= card.end_time
                                and id(card) not in card_sides):
                            gesture_side = self._resolve_window_gesture_side(
                                card,
                                card.start_time,
                                gesture_side_history,
                            ) or gesture_tracker.get_gesture_side()
                            card_sides[id(card)] = self._resolve_new_card_side(
                                card,
                                face_side=face_side,
                                gesture_side=gesture_side,
                            )
                            card_side_sources[id(card)] = (
                                "gesture" if gesture_side else "fallback"
                            )

                # ── 2. 字幕渲染 ──────────────────────────────────────────
                if subtitle_segments:
                    seg = subtitle_renderer.get_active_subtitle(
                        subtitle_segments, current_time
                    )
                    text = seg.get("text") if isinstance(seg, dict) else seg
                    if text != prev_text:
                        text_change_t = current_time
                        prev_text = text
                    if text:
                        sub_alpha = anim_engine.get_subtitle_alpha(
                            text, prev_text,
                            current_time - text_change_t,
                            fade_duration=0.15,
                        )
                        # 收集当前活跃信息卡的高亮词，合并到字幕高亮
                        active_kw = list(highlight_keywords or [])
                        if cards:
                            for c in cards:
                                if c.start_time <= current_time <= c.end_time:
                                    active_kw.extend(getattr(c, "highlight_words", []) or [])
                        render_frame = subtitle_renderer.render_frame(
                            render_frame, text,
                            extra_keywords=active_kw,
                            alpha=sub_alpha,
                            words=seg.get("words") if isinstance(seg, dict) else None,
                            current_time=current_time,
                        )

                # ── 3. 信息卡渲染 ────────────────────────────────────────
                if cards:
                    active = [c for c in cards if c.start_time <= current_time <= c.end_time]
                    alphas = {id(c): anim_engine.get_alpha(c, current_time) for c in active}

                    for c in active:
                        self._maybe_relock_trigger_side(
                            c,
                            current_time=current_time,
                            card_sides=card_sides,
                            card_side_sources=card_side_sources,
                            gesture_tracker=gesture_tracker,
                        )

                    # 计算每张卡的动画位移
                    x_offsets = {}
                    y_offsets = {}
                    for c in active:
                        locked_side = card_sides.get(id(c), "right")
                        x_offsets[id(c)] = anim_engine.get_x_offset(c, current_time, locked_side)
                        y_offsets[id(c)] = anim_engine.get_y_offset(c, current_time)

                    title_cards = [c for c in active if isinstance(c, TitleCard)]
                    info_cards  = [c for c in active if isinstance(c, InfoCard)]

                    # TitleCard：用预扫描锁定的侧位渲染
                    for tc in title_cards:
                        locked = card_sides.get(id(tc))
                        if locked:
                            tc.side = locked
                        render_frame = card_renderer.render_frame(
                            render_frame, [tc], face_side, alphas, gesture_offset,
                            x_offsets=x_offsets, y_offsets=y_offsets,
                            current_time=current_time,
                        )

                    # InfoCard 按层分开渲染
                    # 结构卡：累积列表模式（①②③，持续显示）
                    # 触发卡：各自独立渲染（短暂弹出，不参与列表累积）
                    if info_cards:
                        structure_cards = [c for c in info_cards
                                          if getattr(c, "layer", "structure") == "structure"]
                        trigger_cards   = [c for c in info_cards
                                          if getattr(c, "layer", "structure") == "trigger"]
                        trigger_layout_offsets = {}

                        if structure_cards:
                            render_frame = card_renderer.render_frame_multi(
                                render_frame, structure_cards, face_side, alphas,
                                gesture_offset, card_sides=card_sides,
                                x_offsets=x_offsets, y_offsets=y_offsets,
                                current_time=current_time,
                            )
                            ordered_triggers = sorted(trigger_cards, key=lambda c: c.start_time)
                            trigger_layout_offsets = self._build_trigger_layout_offsets(
                                ordered_triggers,
                                gesture_offset=gesture_offset,
                                card_sides=card_sides,
                                card_renderer=card_renderer,
                                structure_cards=structure_cards,
                            )
                        elif trigger_cards:
                            # 没有结构卡时，多个触发卡同侧也不要彼此重叠
                            ordered_triggers = sorted(trigger_cards, key=lambda c: c.start_time)
                            trigger_layout_offsets = self._build_trigger_layout_offsets(
                                ordered_triggers,
                                gesture_offset=gesture_offset,
                                card_sides=card_sides,
                                card_renderer=card_renderer,
                            )

                        # 触发卡各自单独渲染，不合并成列表
                        for tc in trigger_cards:
                            locked = card_sides.get(id(tc))
                            if locked:
                                tc.side = locked
                            trigger_y_offsets = dict(y_offsets)
                            trigger_y_offsets[id(tc)] = (
                                trigger_y_offsets.get(id(tc), 0)
                                + trigger_layout_offsets.get(id(tc), 0)
                            )
                            render_frame = card_renderer.render_frame(
                                render_frame, [tc], face_side, alphas, gesture_offset,
                                x_offsets=x_offsets, y_offsets=trigger_y_offsets,
                                current_time=current_time,
                            )

                writer.write(render_frame)
                pbar.update(1)

                if progress_callback and frame_idx % 30 == 0:
                    pct = 0.05 + (frame_idx / total_frames) * 0.85
                    progress_callback(pct, f"处理中 {current_time:.1f}s / {total_frames/fps:.1f}s")

        cap.release()
        writer.release()
        face_tracker.close()
        gesture_tracker.close()

        if progress_callback:
            progress_callback(0.93, "合并音频中...")
        self._merge_audio(input_path, tmp_output, output_path)
        Path(tmp_output).unlink(missing_ok=True)

        if progress_callback:
            progress_callback(1.0, "完成！")
        print(f"[VideoProcessor] ✅ 完成！输出: {output_path}")

    # ── 平台比例转换 ──────────────────────────────────────────────────────

    def _convert_aspect(self, input_path: str, output_path: str,
                        platform: str) -> bool:
        """
        用 ffmpeg 将视频转换为目标平台比例。
        platform:
          douyin   → 9:16 竖屏（模糊背景填充两侧）
          instagram→ 1:1 方形（模糊背景填充上下）
        Returns True on success.
        """
        if not shutil.which("ffmpeg"):
            print("[VideoProcessor] ⚠️ 未找到 ffmpeg，跳过比例转换")
            return False

        if platform == "douyin":
            # 原视频居中，两侧用模糊版本填充成 9:16
            vf = (
                "[0:v]split=2[bg][fg];"
                "[bg]scale=ih*9/16:ih,boxblur=25:6[blurred];"
                "[blurred][fg]overlay=(W-w)/2:0"
            )
        elif platform == "instagram":
            # 原视频居中，上下用模糊版本填充成 1:1
            vf = (
                "[0:v]split=2[bg][fg];"
                "[bg]scale=iw:iw,boxblur=25:6[blurred];"
                "[blurred][fg]overlay=0:(H-h)/2"
            )
        else:
            return False

        cmd = [
            "ffmpeg", "-y", "-i", input_path,
            "-filter_complex", vf,
            "-c:v", self.output_cfg.get("codec", "libx264"),
            "-crf", str(self.output_cfg.get("crf", 18)),
            "-preset", self.output_cfg.get("preset", "fast"),
            "-c:a", "copy",
            output_path,
        ]
        r = subprocess.run(cmd, capture_output=True, text=True)
        if r.returncode != 0:
            print(f"[ffmpeg 比例转换] 失败: {r.stderr[-300:]}")
            return False
        return True

    # ── 音频合并 ─────────────────────────────────────────────────────────

    def _merge_audio(self, original, video_noaudio, output):
        if not shutil.which("ffmpeg"):
            shutil.copy(video_noaudio, output)
            return
        cmd = [
            "ffmpeg", "-y",
            "-i", video_noaudio, "-i", original,
            "-c:v", "copy", "-c:a", self.output_cfg.get("audio_codec", "aac"),
            "-map", "0:v:0", "-map", "1:a:0",
            "-shortest", output,
        ]
        r = subprocess.run(cmd, capture_output=True, text=True)
        if r.returncode != 0:
            print(f"[ffmpeg] 警告: {r.stderr[-300:]}")
            shutil.copy(video_noaudio, output)
