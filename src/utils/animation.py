"""
动画引擎 - 信息卡淡入/淡出过渡
原理：在卡片出现/消失阶段，用 alpha 系数缩放整张卡的透明度
      fade_in  期间：alpha 从 0 → 1（线性 / ease-out）
      fade_out 期间：alpha 从 1 → 0（线性 / ease-in）
      中间稳定期：alpha = 1
"""
import math
from typing import Union


class AnimationEngine:
    """
    管理每张信息卡的 alpha 系数，供渲染器在合成时缩放透明度。

    使用方式：
        engine = AnimationEngine()
        alpha = engine.get_alpha(card, current_time)
        # 将 alpha 传给 card_renderer，缩放卡片的 bg_alpha
    """

    def get_alpha(self, card, current_time: float) -> float:
        """
        返回当前时刻该卡片应有的 alpha 系数 [0.0, 1.0]。
        card 需要有 start_time, end_time，以及可选的 _fade_in / _fade_out 属性。
        """
        start    = card.start_time
        end      = card.end_time
        fade_in  = getattr(card, "_fade_in",  0.3)
        fade_out = getattr(card, "_fade_out", 0.2)

        if current_time < start or current_time > end:
            return 0.0

        elapsed   = current_time - start
        remaining = end - current_time

        # 淡入阶段
        if elapsed < fade_in and fade_in > 0:
            raw = elapsed / fade_in
            return self._ease_out(raw)

        # 淡出阶段
        if remaining < fade_out and fade_out > 0:
            raw = remaining / fade_out
            return self._ease_in(raw)

        return 1.0

    @staticmethod
    def _ease_out(t: float) -> float:
        """ease-out：快进慢出（卡片滑入感）"""
        return 1.0 - (1.0 - t) ** 2

    @staticmethod
    def _ease_in(t: float) -> float:
        """ease-in：慢进快出（卡片消失感）"""
        return t ** 2

    def get_subtitle_alpha(
        self,
        current_text: str,
        prev_text: str,
        time_since_change: float,
        fade_duration: float = 0.15,
    ) -> float:
        """字幕切换时的淡入 alpha（字幕文字刚变化后的过渡期）"""
        if not current_text:
            return 0.0
        if time_since_change < fade_duration:
            return self._ease_out(time_since_change / fade_duration)
        return 1.0
