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

from src.infocard.template_registry import load_card_templates
from src.utils.animation_presets import load_animation_presets


class AnimationEngine:
    """
    管理每张信息卡的 alpha + 位移偏移，供渲染器合成时使用。

    使用方式：
        engine = AnimationEngine()
        alpha   = engine.get_alpha(card, current_time)
        x_off   = engine.get_x_offset(card, current_time, side="right")
        y_off   = engine.get_y_offset(card, current_time)
    """

    def __init__(self, config: dict | None = None):
        self.config = config or {}
        self.presets = load_animation_presets()
        self.card_templates = load_card_templates()

    def _template_preset_name(self, card) -> str:
        template_name = (getattr(card, "template", "") or "").strip()
        if not template_name:
            return ""
        template = self.card_templates.get(template_name, {})
        return str(template.get("animation_preset", "") or "").strip()

    def _resolve_preset_name(self, card) -> str:
        explicit = (getattr(card, "_animation_preset", "") or "").strip()
        if explicit:
            return explicit
        attr = (getattr(card, "animation_preset", "") or "").strip()
        if attr:
            return attr
        template_preset = self._template_preset_name(card)
        if template_preset:
            return template_preset

        if card.__class__.__name__ == "TitleCard":
            return str(
                self.config.get("title_card", {}).get("animation_preset", "soft_fade")
            )

        layer = getattr(card, "layer", "structure")
        infocard_cfg = self.config.get("infocard", {})
        if layer == "trigger":
            return str(infocard_cfg.get("trigger_animation_preset", "pop_bounce"))
        return str(infocard_cfg.get("structure_animation_preset", "directional_slide"))

    def _resolve_preset(self, card) -> dict:
        name = self._resolve_preset_name(card)
        return dict(self.presets.get(name, {}))

    def _resolve_animation_type(self, card) -> str:
        preset = self._resolve_preset(card)
        return str(preset.get("animation") or getattr(card, "_animation", "fade"))

    def _resolve_fade_in(self, card) -> float:
        preset = self._resolve_preset(card)
        explicit = getattr(card, "_fade_in", None)
        if explicit is not None and explicit != 0.3:
            return float(explicit)
        return float(preset.get("fade_in", explicit if explicit is not None else 0.3))

    def _resolve_fade_out(self, card) -> float:
        preset = self._resolve_preset(card)
        explicit = getattr(card, "_fade_out", None)
        if explicit is not None and explicit != 0.2:
            return float(explicit)
        return float(preset.get("fade_out", explicit if explicit is not None else 0.2))

    def _resolve_offset(self, card, axis: str, default: int) -> int:
        preset = self._resolve_preset(card)
        offset_cfg = preset.get("offset", {})
        return int(offset_cfg.get(axis, default))

    def _resolve_easing(self, card, phase: str) -> str:
        preset = self._resolve_preset(card)
        key = "easing_in" if phase == "in" else "easing_out"
        return str(preset.get(key, "ease_out" if phase == "in" else "ease_in"))

    def get_alpha(self, card, current_time: float) -> float:
        """返回当前时刻该卡片的 alpha 系数 [0.0, 1.0]"""
        start    = card.start_time
        end      = card.end_time
        fade_in  = self._resolve_fade_in(card)
        fade_out = self._resolve_fade_out(card)

        if current_time < start or current_time > end:
            return 0.0

        elapsed   = current_time - start
        remaining = end - current_time

        if elapsed < fade_in and fade_in > 0:
            return self._apply_easing(self._resolve_easing(card, "in"), elapsed / fade_in)
        if remaining < fade_out and fade_out > 0:
            return self._apply_easing(self._resolve_easing(card, "out"), remaining / fade_out)
        return 1.0

    def get_x_offset(self, card, current_time: float, side: str = "right") -> int:
        """
        返回 x 轴像素偏移（slide 动画）。
        side: 卡片当前所在侧（right/left），决定滑入方向。
        """
        anim = self._resolve_animation_type(card)
        if anim != "slide":
            return 0

        start   = card.start_time
        fade_in = self._resolve_fade_in(card)
        elapsed = current_time - start

        if elapsed <= 0:
            distance = self._resolve_offset(card, "x", 320)
            return distance if side == "right" else -distance
        if fade_in <= 0 or elapsed >= fade_in:
            return 0

        progress   = self._apply_easing(self._resolve_easing(card, "in"), elapsed / fade_in)
        max_offset = self._resolve_offset(card, "x", 320)
        # 右侧卡片：从右向左滑入（offset 从 +320 → 0）
        # 左侧卡片：从左向右滑入（offset 从 -320 → 0）
        direction = 1 if side == "right" else -1
        return int(max_offset * direction * (1.0 - progress))

    def get_y_offset(self, card, current_time: float) -> int:
        """返回 y 轴像素偏移（pop 动画：从下向上弹出）"""
        anim = self._resolve_animation_type(card)
        if anim != "pop":
            return 0

        start   = card.start_time
        fade_in = self._resolve_fade_in(card)
        elapsed = current_time - start

        if elapsed <= 0:
            return self._resolve_offset(card, "y", 50)
        if fade_in <= 0 or elapsed >= fade_in:
            return 0

        progress = self._apply_easing(self._resolve_easing(card, "in"), elapsed / fade_in)
        max_offset = self._resolve_offset(card, "y", 50)
        return int(max_offset * (1.0 - progress))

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

    @staticmethod
    def _ease_out_back(t: float) -> float:
        """带一点回弹的入场 easing，用于 trigger/pop 更有弹性。"""
        c1 = 1.70158
        c3 = c1 + 1
        return 1 + c3 * (t - 1) ** 3 + c1 * (t - 1) ** 2

    def _apply_easing(self, easing: str, t: float) -> float:
        t = max(0.0, min(1.0, t))
        if easing == "ease_in":
            return self._ease_in(t)
        if easing == "ease_out_back":
            return self._ease_out_back(t)
        return self._ease_out(t)
