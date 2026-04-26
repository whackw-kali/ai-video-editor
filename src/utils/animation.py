"""
动画引擎 - 信息卡淡入/淡出 + 滑入/弹出过渡

动画类型（card.animation 字段）：
  fade  : 纯淡入淡出（默认）
  slide : 从卡片所在侧滑入（右侧卡从右进，左侧卡从左进）
  pop   : 从下方弹出并淡入

过渡阶段：
  fade_in  期间：alpha 0→1，同时按动画类型应用位置偏移
  fade_out 期间：alpha 1→0
  中间稳定期：alpha=1，offset=0
"""
import math
from typing import Union


class AnimationEngine:
    """
    管理每张信息卡的 alpha + 位移偏移，供渲染器合成时使用。

    使用方式：
        engine = AnimationEngine()
        alpha   = engine.get_alpha(card, current_time)
        x_off   = engine.get_x_offset(card, current_time, side="right")
        y_off   = engine.get_y_offset(card, current_time)
    """

    def get_alpha(self, card, current_time: float) -> float:
        """返回当前时刻该卡片的 alpha 系数 [0.0, 1.0]"""
        start    = card.start_time
        end      = card.end_time
        fade_in  = getattr(card, "_fade_in",  0.3)
        fade_out = getattr(card, "_fade_out", 0.2)

        if current_time < start or current_time > end:
            return 0.0

        elapsed   = current_time - start
        remaining = end - current_time

        if elapsed < fade_in and fade_in > 0:
            return self._ease_out(elapsed / fade_in)
        if remaining < fade_out and fade_out > 0:
            return self._ease_in(remaining / fade_out)
        return 1.0

    def get_x_offset(self, card, current_time: float, side: str = "right") -> int:
        """
        返回 x 轴像素偏移（slide 动画）。
        side: 卡片当前所在侧（right/left），决定滑入方向。
        """
        anim = getattr(card, "_animation", "fade")
        if anim != "slide":
            return 0

        start   = card.start_time
        fade_in = getattr(card, "_fade_in", 0.3)
        elapsed = current_time - start

        if elapsed <= 0:
            return 320 if side == "right" else -320
        if fade_in <= 0 or elapsed >= fade_in:
            return 0

        progress   = self._ease_out(elapsed / fade_in)
        max_offset = 320
        # 右侧卡片：从右向左滑入（offset 从 +320 → 0）
        # 左侧卡片：从左向右滑入（offset 从 -320 → 0）
        direction = 1 if side == "right" else -1
        return int(max_offset * direction * (1.0 - progress))

    def get_y_offset(self, card, current_time: float) -> int:
        """返回 y 轴像素偏移（pop 动画：从下向上弹出）"""
        anim = getattr(card, "_animation", "fade")
        if anim != "pop":
            return 0

        start   = card.start_time
        fade_in = getattr(card, "_fade_in", 0.3)
        elapsed = current_time - start

        if elapsed <= 0:
            return 50
        if fade_in <= 0 or elapsed >= fade_in:
            return 0

        progress = self._ease_out(elapsed / fade_in)
        return int(50 * (1.0 - progress))

    # ── 字幕 alpha ──────────────────────────────────────────────────────────

    def get_subtitle_alpha(
        self,
        current_text: str,
        prev_text: str,
        time_since_change: float,
        fade_duration: float = 0.15,
    ) -> float:
        """字幕切换时的淡入 alpha"""
        if not current_text:
            return 0.0
        if time_since_change < fade_duration:
            return self._ease_out(time_since_change / fade_duration)
        return 1.0

    # ── Easing ──────────────────────────────────────────────────────────────

    @staticmethod
    def _ease_out(t: float) -> float:
        """ease-out：快进慢出（进入感）"""
        return 1.0 - (1.0 - t) ** 2

    @staticmethod
    def _ease_in(t: float) -> float:
        """ease-in：慢进快出（消失感）"""
        return t ** 2
